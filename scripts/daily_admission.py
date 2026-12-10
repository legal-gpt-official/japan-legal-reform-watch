"""Daily worker admission; existing workflow concurrency plus an atomic date claim.

No paid calls, publication, mail or workflow dispatch here. A claim is an
attempt, not evidence of success. Never delete or recycle it automatically.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

REPO = "legal-gpt-official/japan-legal-reform-watch"
JST = timezone(timedelta(hours=9))
WORKFLOW = "daily-update.yml"
PREFIX = "refs/tags/jlrw-daily-admission/"


def api(path, *, data=None):
    cmd = ["gh", "api", "--method", "GET" if data is None else "POST", path]
    if data is not None:
        cmd.extend(["--input", "-"])
    return json.loads(subprocess.check_output(
        cmd, input=json.dumps(data) if data is not None else None,
        text=True, timeout=20, stderr=subprocess.DEVNULL))


def decide(env, now, read, claim):
    """Returns (allowed, reason). API/schema uncertainty must raise, not allow."""
    if env.get("GITHUB_REPOSITORY") != REPO or env.get("GITHUB_REF") != "refs/heads/main":
        return False, "WRONG_CONTEXT"
    event = env.get("GITHUB_EVENT_NAME")
    recovery = env.get("RECOVERY_DATE", "")
    if event not in ("schedule", "workflow_dispatch") or (recovery and event != "workflow_dispatch"):
        return False, "WRONG_EVENT"
    if recovery and (env.get("JLRW_DAILY_CLAIM_ENABLED") != "true"
                     or env.get("JLRW_DAILY_RECOVERY_ENABLED") != "true"):
        return False, "RECOVERY_DISABLED"
    if env.get("JLRW_DAILY_CLAIM_ENABLED") != "true":
        return True, "LEGACY_UNCHANGED"
    if env.get("GITHUB_RUN_ATTEMPT") != "1":
        return False, "RERUN_BLOCKED"
    local = now.astimezone(JST)
    day = local.date().isoformat()
    if recovery and (recovery != day or local.hour < 8):
        return False, "WRONG_RECOVERY_DATE_OR_TOO_EARLY"
    run_id = int(env["GITHUB_RUN_ID"])
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    root = f"repos/{REPO}"
    current = read(f"{root}/actions/runs/{run_id}")
    if current["id"] != run_id or current["head_branch"] != "main" or current["event"] != event:
        return False, "RUN_MISMATCH"
    created = datetime.fromisoformat(current["created_at"].replace("Z", "+00:00"))
    if created.astimezone(JST).date() != local.date():
        return False, "STALE_RUN_DATE"

    # Protect the transition from legacy runs which have no date tag yet.
    # The enclosing workflow concurrency serializes real writers. Merely queued
    # siblings are NOT evidence that the update has started.
    query = urlencode({"branch": "main", "created": ">=" + start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "per_page": 100})
    history = read(f"{root}/actions/workflows/{WORKFLOW}/runs?{query}")
    rows = history["workflow_runs"]
    if type(history["total_count"]) is not int or history["total_count"] != len(rows) or len(rows) >= 100:
        return False, "HISTORY_INCOMPLETE"
    if not any(row["id"] == run_id for row in rows):
        return False, "CURRENT_RUN_NOT_VISIBLE"
    for row in rows:
        if row["id"] == run_id:
            continue
        jobs = read(f"{root}/actions/runs/{row['id']}/jobs?per_page=100")
        if jobs["total_count"] != len(jobs["jobs"]) or len(jobs["jobs"]) >= 100:
            return False, "JOBS_INCOMPLETE"
        for job in jobs["jobs"]:
            if job["name"] == "update" and job.get("started_at") and job.get("conclusion") != "skipped":
                return False, "PRIOR_UPDATE_ATTEMPT"
    sha = read(f"{root}/git/ref/heads/main")["object"]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return False, "INVALID_MAIN"
    # GitHub create-ref is an atomic create, NOT an update. A conflict or
    # uncertain response blocks the worker; there is no automatic retry.
    ref = PREFIX + day
    result = claim(f"{root}/git/refs", {"ref": ref, "sha": sha})
    if result.get("ref") != ref or result.get("object", {}).get("sha") != sha:
        return False, "CLAIM_UNCONFIRMED"
    return True, "CLAIM_CREATED"


def main():
    try:
        allowed, reason = decide(os.environ, datetime.now(timezone.utc), api,
                                 lambda path, body: api(path, data=body))
    except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError):
        print("JLRW_DAILY_ADMISSION_UNCONFIRMED")
        return 1
    print("JLRW_DAILY_ADMISSION " + json.dumps({"allowed": allowed, "reason": reason}))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        out.write("allowed=" + ("true" if allowed else "false") + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
