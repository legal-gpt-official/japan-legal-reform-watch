"""JLRW dedicated operations broker. SHADOW is read-only; ACTIVE is opt-in.
No App permission expansion; the authenticated Issue carries non-secret data.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from dots_auth_check import parse_json, require, utc
from daily_admission import REPO, JST, WORKFLOW

BOT = "366357047"
PREFIX = "refs/tags/jlrw-dots-recovery/"
TITLES = {"JLRW_DOTS_VERIFY_V1": "VERIFY",
          "JLRW_DOTS_RECOVER_DAILY_V1": "RECOVER_DAILY"}
ROOT = f"repos/{REPO}"


def api(path, *, body=None):
    cmd = ["gh", "api", "--method", "GET" if body is None else "POST", path]
    if body is not None:
        cmd.extend(["--input", "-"])
    raw = subprocess.check_output(cmd, input=json.dumps(body) if body is not None else None,
                                  text=True, timeout=25, stderr=subprocess.DEVNULL)
    if body is not None and not raw.strip():
        return None
    return parse_json(raw)


def authenticate(event, issue, env, current_head, now):
    require(env.get("JLRW_DOTS_OPERATIONS_ENABLED") == "true"
            and env.get("JLRW_DOTS_OPERATIONS_EPOCH") == "2", "DISABLED")
    mode = env.get("JLRW_DOTS_OPERATIONS_MODE")
    require(mode in ("SHADOW", "ACTIVE"), "INVALID_MODE")
    require(env.get("GITHUB_REPOSITORY") == REPO
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") == "issues"
            and env.get("GITHUB_RUN_ATTEMPT") == "1", "WRONG_CONTEXT")
    require(event.get("action") == "opened"
            and event.get("repository", {}).get("full_name") == REPO, "WRONG_EVENT")
    require(env.get("JLRW_DOTS_BOT_ID") == BOT, "WRONG_CONFIGURED_BOT")
    sha = env.get("GITHUB_SHA", "")
    require(re.fullmatch(r"[a-f0-9]{40}", sha) and current_head == sha, "STALE_HEAD")
    original = event["issue"]
    for user in (event.get("sender", {}), original.get("user", {}), issue.get("user", {})):
        require(user.get("type") == "Bot" and str(user.get("id")) == BOT, "WRONG_BOT")
    require(type(original.get("number")) is int and original["number"] > 0
            and original.get("id") == issue.get("id") and original["number"] == issue.get("number")
            and original.get("title") == issue.get("title")
            and original.get("body") == issue.get("body")
            and original.get("created_at") == issue.get("created_at")
            and issue.get("state") == "open" and "pull_request" not in issue, "ISSUE_CHANGED")
    operation = TITLES.get(issue.get("title"))
    require(operation is not None, "UNKNOWN_OPERATION")
    body = issue.get("body")
    require(isinstance(body, str) and len(body) <= 2048, "INVALID_BODY")
    request = parse_json(body)
    require(isinstance(request, dict) and set(request) == {
        "version", "operation", "epoch", "repository", "head", "request_id",
        "issued_at", "expires_at", "date_jst", "mode"
    }, "INVALID_SCHEMA")
    require(type(request["version"]) is int and request["version"] == 1
            and type(request["epoch"]) is int and request["epoch"] == 2
            and request["operation"] == operation and request["repository"] == REPO
            and request["mode"] == mode
            and request["head"] == sha and isinstance(request["request_id"], str)
            and re.fullmatch(r"[a-f0-9]{32}", request["request_id"]), "INVALID_SCOPE")
    start, end, created = utc(request["issued_at"]), utc(request["expires_at"]), utc(issue["created_at"])
    require(0 < (end - start).total_seconds() <= 1800 and start <= created <= now < end,
            "EXPIRED_OR_FUTURE")
    require(request["date_jst"] == now.astimezone(JST).date().isoformat(), "WRONG_DATE")
    return mode, request


def read_runs(read, **params):
    query = urlencode({"branch": "main", "per_page": 100, **params})
    result = read(f"{ROOT}/actions/workflows/{WORKFLOW}/runs?{query}")
    rows = result["workflow_runs"]
    require(isinstance(rows, list) and type(result["total_count"]) is int
            and result["total_count"] == len(rows) and len(rows) < 100, "HISTORY_INCOMPLETE")
    for row in rows:
        require(type(row.get("id")) is int and row["id"] > 0
                and row.get("head_branch") == "main" and isinstance(row.get("status"), str),
                "INVALID_RUN_RECORD")
    return rows


def inspect_daily(read, now):
    local = now.astimezone(JST)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    today = read_runs(read, created=">=" + start.strftime("%Y-%m-%dT%H:%M:%SZ"))
    # A current-date queued run or a completed run (even failed) is enough
    # to deny recovery. Do not mistake a source-health failure for no update.
    if today:
        return "DAILY_RUN_PRESENT", [row["id"] for row in today]
    for status in ("queued", "in_progress", "waiting", "requested", "pending"):
        active = read_runs(read, status=status)
        if active:
            return "DAILY_ACTIVE", [row["id"] for row in active]
    return ("TOO_EARLY" if local.hour < 8 else "NO_DAILY_RUN"), []


def verify_run_jobs(read, run_ids):
    """Read actual worker and gate conclusions, never equate run failure with update failure."""
    require(len(run_ids) <= 10 and len(set(run_ids)) == len(run_ids), "VERIFY_HISTORY_TOO_LARGE")
    observations = []
    for run_id in run_ids:
        path = f"{ROOT}/actions/runs/{run_id}"
        run = read(path)
        require(run.get("id") == run_id and run.get("head_branch") == "main"
                and run.get("path") == ".github/workflows/" + WORKFLOW
                and isinstance(run.get("status"), str)
                and type(run.get("run_attempt")) is int and run["run_attempt"] >= 1,
                "VERIFY_RUN_MISMATCH")
        result = read(path + "/jobs?filter=latest&per_page=100")
        jobs = result["jobs"]
        require(isinstance(jobs, list) and type(result["total_count"]) is int
                and result["total_count"] == len(jobs) and len(jobs) < 100,
                "VERIFY_JOBS_INCOMPLETE")
        expected = ("admission", "update", "Source health gate", "AI provider health gate")
        by_name = {}
        for job in jobs:
            name = job.get("name")
            if name not in expected:
                continue
            require(name not in by_name and type(job.get("id")) is int
                    and job.get("run_id") == run_id
                    and isinstance(job.get("status"), str)
                    and (job.get("conclusion") is None or isinstance(job["conclusion"], str)),
                    "VERIFY_JOB_MISMATCH")
            by_name[name] = {key: job.get(key) for key in ("id", "status", "conclusion")}
        latest = read(path)
        require(latest.get("run_attempt") == run["run_attempt"] and latest.get("id") == run_id
                and latest.get("status") == run["status"] and latest.get("conclusion") == run.get("conclusion"),
                "VERIFY_RUN_CHANGED")
        update = by_name.get("update")
        if update and update["status"] == "completed" and update["conclusion"] == "success":
            worker_state = "UPDATE_JOB_SUCCEEDED"
        elif update and update["status"] == "completed" and update["conclusion"] == "skipped":
            worker_state = "UPDATE_SKIPPED"
        elif update and update["status"] == "completed":
            worker_state = "UPDATE_NOT_SUCCESSFUL"
        elif update:
            worker_state = "UPDATE_NOT_COMPLETED"
        else:
            worker_state = "UPDATE_JOB_NOT_OBSERVED"
        observations.append({"run_id": run_id, "run_attempt": run["run_attempt"],
                             "status": run["status"], "conclusion": run.get("conclusion"),
                             "worker_state": worker_state,
                             "jobs": {name: by_name.get(name) for name in expected}})
    return observations


def operate(event, issue, env, now, read, write, clock=None):
    clock = clock or (lambda: now)
    head_path = f"{ROOT}/git/ref/heads/main"
    mode, req = authenticate(event, issue, env, read(head_path)["object"]["sha"], now)
    reason, ids = inspect_daily(read, now)
    receipt = {"schema_version": 1, "operation": req["operation"], "mode": mode,
               "epoch": 2, "repository": REPO, "head": req["head"], "issue": issue["number"],
               "request_id": req["request_id"], "date_jst": req["date_jst"],
               "run_id": env.get("GITHUB_RUN_ID"), "daily_state": reason, "daily_run_ids": ids,
               "dispatch_attempted": False, "dispatch_accepted": False,
               "write_allowed": False}
    if req["operation"] == "VERIFY":
        return dict(receipt, result="VERIFIED_RUN_HISTORY", daily_observations=verify_run_jobs(read, ids))
    if reason != "NO_DAILY_RUN":
        return dict(receipt, result="RECOVERY_NOT_NEEDED_OR_NOT_ALLOWED")
    if mode == "SHADOW":
        return dict(receipt, result="SHADOW_ELIGIBLE_NO_DISPATCH")
    require(env.get("JLRW_DAILY_CLAIM_ENABLED") == "true"
            and env.get("JLRW_DAILY_RECOVERY_ENABLED") == "true", "WORKER_GUARD_DISABLED")
    # Reserve the whole JST date, not just a request ID. A duplicate, ambiguous
    # result, or later guard failure never permits automatic retry.
    ref = PREFIX + req["date_jst"]
    created = write(f"{ROOT}/git/refs", {"ref": ref, "sha": req["head"]})
    require(isinstance(created, dict) and created.get("ref") == ref
            and created.get("object", {}).get("sha") == req["head"], "CLAIM_UNCONFIRMED")
    require(read(head_path)["object"]["sha"] == req["head"], "HEAD_CHANGED_AFTER_CLAIM")
    reason, ids = inspect_daily(read, clock())
    if reason != "NO_DAILY_RUN":
        return dict(receipt, result="RUN_APPEARED_AFTER_CLAIM", daily_state=reason, daily_run_ids=ids)
    # GitHub may return 204 or an explicit workflow-run response. Neither is
    # proof of successful collection/publication. The worker itself still
    # requires its independent atomic date claim before any paid operation.
    # A delayed broker must not act on a request that expired while checking.
    number = issue["number"]
    authenticate(event, read(f"{ROOT}/issues/{number}"), env,
                 read(head_path)["object"]["sha"], clock())
    response = write(f"{ROOT}/actions/workflows/{WORKFLOW}/dispatches",
                     {"ref": "main", "inputs": {"recovery_date": req["date_jst"]}})
    if response is not None:
        require(isinstance(response, dict) and type(response.get("workflow_run_id")) is int,
                "DISPATCH_RESPONSE_UNCONFIRMED")
    return dict(receipt, result="DISPATCH_ACCEPTED_VERIFY_WORKER",
                dispatch_attempted=True, dispatch_accepted=True, write_allowed=True)


def main():
    try:
        event = parse_json(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        number = event["issue"]["number"]
        require(type(number) is int and number > 0, "INVALID_ISSUE")
        issue = api(f"{ROOT}/issues/{number}")
        receipt = operate(event, issue, os.environ, datetime.now(timezone.utc), api,
                          lambda path, body: api(path, body=body),
                          clock=lambda: datetime.now(timezone.utc))
        print("JLRW_DOTS_OPERATION_RECEIPT_V1 " + json.dumps(receipt, sort_keys=True))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        # No untrusted bodies, credentials, or raw response. If a claim or
        # dispatch may have happened, reconcile GitHub records, never resend.
        raise SystemExit("JLRW_OPERATION_REJECTED_OR_UNCONFIRMED_RECONCILE")


if __name__ == "__main__":
    main()
