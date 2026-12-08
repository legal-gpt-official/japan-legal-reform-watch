"""Isolated Dots CHECK authentication evidence; never dispatch a worker."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

REPO = "legal-gpt-official/japan-legal-reform-watch"
TITLE = "JLRW_DOTS_CHECK_V1"


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("DUPLICATE_KEY")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def utc(value):
    require(isinstance(value, str) and re.fullmatch(
        r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value), "INVALID_TIME")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def admitted(event, issue, grant, env, current_head, now):
    require(env.get("JLRW_DOTS_CHECK_ENABLED") == "true", "DISABLED")
    require(env.get("GITHUB_REPOSITORY") == REPO and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") == "issues" and env.get("GITHUB_RUN_ATTEMPT") == "1",
            "WRONG_CONTEXT")
    require(event.get("action") == "opened" and event.get("repository", {}).get("full_name") == REPO,
            "WRONG_EVENT")
    sha = env.get("GITHUB_SHA", "")
    require(re.fullmatch(r"[0-9a-f]{40}", sha) and current_head == sha, "STALE_HEAD")
    bot = env.get("JLRW_DOTS_BOT_ID", "")
    require(re.fullmatch(r"[1-9][0-9]{0,15}", bot), "BOT_NOT_CONFIGURED")
    for user in (event.get("sender", {}), event.get("issue", {}).get("user", {}), issue.get("user", {})):
        require(user.get("type") == "Bot" and str(user.get("id")) == bot, "WRONG_BOT")
    original = event["issue"]
    require(type(original.get("number")) is int and original["number"] > 0
            and original.get("id") == issue.get("id") and original["number"] == issue.get("number")
            and original.get("title") == issue.get("title") == TITLE
            and original.get("body") == issue.get("body")
            and issue.get("state") == "open" and "pull_request" not in issue, "ISSUE_CHANGED")
    require(isinstance(grant, dict) and set(grant) == {
        "version", "operation", "epoch", "repository", "head", "request_id", "issued_at", "expires_at"
    }, "INVALID_GRANT")
    require(type(grant["version"]) is int and grant["version"] == 1
            and grant["operation"] == "CHECK" and type(grant["epoch"]) is int and grant["epoch"] == 1
            and grant["repository"] == REPO and grant["head"] == sha
            and isinstance(grant["request_id"], str)
            and re.fullmatch(r"[a-f0-9]{32}", grant["request_id"]), "INVALID_SCOPE")
    start, end = utc(grant["issued_at"]), utc(grant["expires_at"])
    created = utc(issue["created_at"])
    require(original.get("created_at") == issue["created_at"] and
            0 < (end - start).total_seconds() <= 1800 and start <= created <= now < end,
            "EXPIRED_OR_FUTURE")
    body = issue.get("body")
    require(isinstance(body, str) and len(body) <= 2048, "INVALID_BODY")
    require(parse_json(body) == grant and all(type(parse_json(body)[k]) is type(v) for k,v in grant.items()),
            "GRANT_MISMATCH")
    return {"schema_version": 1, "operation": "CHECK", "mode": "SHADOW",
            "epoch": 1, "repository": REPO, "head": sha, "issue": issue["number"],
            "request_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "run_id": env.get("GITHUB_RUN_ID"), "checked_at": now.isoformat(),
            "dispatch_allowed": False, "write_allowed": False,
            "result": "AUTH_CHECK_PASSED"}


def api(path):
    return parse_json(subprocess.check_output(["gh", "api", path], text=True, timeout=20))


def main():
    try:
        env = os.environ
        event = parse_json(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        grant = parse_json(env.get("JLRW_DOTS_CHECK_GRANT", ""))
        number = event["issue"]["number"]
        require(type(number) is int and number > 0, "INVALID_ISSUE")
        issue = api(f"repos/{REPO}/issues/{number}")
        head = api(f"repos/{REPO}/git/ref/heads/main")["object"]["sha"]
        receipt = admitted(event, issue, grant, env, head, datetime.now(timezone.utc))
        print("JLRW_DOTS_CHECK_RECEIPT_V1 " + json.dumps(receipt, sort_keys=True))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        # Never print the untrusted issue body or environment variables.
        raise SystemExit("AUTH_CHECK_REJECTED_OR_UNCONFIRMED")


if __name__ == "__main__":
    main()
