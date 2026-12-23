"""Owner-approved monthly recovery; local/private execution only.

Default is an offline plan check. A live send requires explicit approval, a
reviewed private plan, a persistent private journal, and live Stripe matching.
This is not automatic provider reconciliation and cannot establish non-delivery.
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import os
import re
import stat
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence

import send_alert_digests as sad
from alert_common import CHANNELS_BY_VALUE, DISCLAIMER_TEXT, JST, strict_iso_date

SUB_ID = re.compile(r"sub_[A-Za-z0-9_]{1,120}")
MAX_RECOVERY_DAYS = 7
MAX_TARGETS = 100


def validate_plan(plan: Mapping[str, Any], today: date) -> tuple[str, tuple[dict, ...]]:
    if not isinstance(plan, dict) or set(plan) != {"schema_version","month","reviewed_on","targets"}:
        raise ValueError("invalid plan schema")
    month = (today.replace(day=1)-timedelta(days=1)).strftime("%Y-%m")
    if plan["schema_version"] != 1 or plan["month"] != month or not 2 <= today.day <= MAX_RECOVERY_DAYS:
        raise ValueError("recovery outside previous-month window")
    if strict_iso_date(plan["reviewed_on"]) != today:
        raise ValueError("plan requires same-day provider review")
    targets = plan["targets"]
    if not isinstance(targets,list) or not 1 <= len(targets) <= MAX_TARGETS:
        raise ValueError("invalid target count")
    seen = set()
    for row in targets:
        if not isinstance(row,dict) or set(row) != {"subscription_id","email","channel","evidence"}:
            raise ValueError("invalid target schema")
        sid, email, channel = row["subscription_id"],row["email"],row["channel"]
        if (not isinstance(sid,str) or not SUB_ID.fullmatch(sid) or sid in seen
            or not isinstance(email,str) or not sad.EMAIL_RE.fullmatch(email)
            or not isinstance(channel,str) or channel not in CHANNELS_BY_VALUE
            or row["evidence"] != "owner_verified_never_accepted"):
            raise ValueError("invalid or unverified target")
        seen.add(sid)
    return month,tuple(targets)


def private_path(path: Path, *, directory: bool) -> Path:
    # Resolve symlinks before checking the repository boundary and mode.
    resolved = path.resolve(strict=True)
    if resolved == sad.REPO_ROOT or sad.REPO_ROOT in resolved.parents:
        raise ValueError("private recovery files must be outside repository")
    st = resolved.stat()
    if directory and not stat.S_ISDIR(st.st_mode):
        raise ValueError("journal is not a directory")
    if not directory and not stat.S_ISREG(st.st_mode):
        raise ValueError("plan is not a regular file")
    if os.name != "posix" or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError("private recovery requires owner-only POSIX permissions")
    return resolved


def claim(journal: Path, month: str, sub_id: str) -> bool:
    # Exclusive, durable intent recorded BEFORE sending. A crash after claiming
    # is intentionally ambiguous: do not automatically remove the claim.
    name = hashlib.sha256((month+"|"+sub_id).encode()).hexdigest()+".json"
    path = journal/name
    try:
        fd = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump({"month":month,"status":"claimed_before_send"},f)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(journal, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return True


def recover(*, plan, today: date, journal: Path, config: sad.Config,
            items: Sequence[Mapping[str, Any]], raw_items: Sequence[Mapping[str, Any]],
            http=sad.default_http, sleep=time.sleep) -> dict:
    month, targets = validate_plan(plan,today)
    journal = private_path(journal,directory=True)
    if config.missing():
        raise ValueError("missing delivery configuration")
    subscribers,_ = sad.list_subscribers(http,config)
    current = {s.subscription_id:s for s in subscribers}
    result = {"targets":len(targets),"accepted":0,"needs_review":0,"blocked":0}
    # Validate all recipients before any attempt. Never route to a new address
    # or different scope based on stale evidence.
    for row in targets:
        sub = current.get(row["subscription_id"])
        if (sub is None or not sub.channel_recognized or sub.email != row["email"]
            or sub.channel.value != row["channel"]):
            raise ValueError("current subscription no longer matches approved plan")
    cache = {}
    for row in targets:
        sub = current[row["subscription_id"]]
        channel = sub.channel
        if channel.value not in cache:
            try:
                cache[channel.value] = sad.make_monthly_attachments(items,today,channel,raw_items=raw_items)
            except Exception:
                cache[channel.value] = None
        attachments = cache[channel.value]
        if not attachments:
            result["needs_review"] += 1
            continue
        if not claim(journal,month,sub.subscription_id):
            result["blocked"] += 1
            continue
        subject = f"Japan Legal Reform Watch — Monthly report — {month} — {channel.label}"
        message = (f"Delayed monthly report for {month}. Scope: {channel.label}. "
                   f"Regenerated using snapshot {today} JST; current stages and calendars "
                   "reflect this later snapshot, not the original scheduled day. "
                   "Confirm applicability against official Japanese sources.")
        text = f"{message}\n\nManage or cancel: {config.manage_url}\n\n{DISCLAIMER_TEXT}"
        body = (f"<p>{html.escape(message)}</p><p>"
                + sad._link(config.manage_url,"Manage or cancel your subscription")
                + f"</p><p>{html.escape(DISCLAIMER_TEXT)}</p>")
        sleep(sad.SEND_INTERVAL_SECONDS)
        outcome = sad.send_email(http,config,to=sub.email,subject=subject,html_body=body,
            text_body=text,idempotency_key=f"jlrw-monthly-{month}-{sub.subscription_id}",
            channel=channel,sleep=sleep,attachments=attachments)
        result["accepted" if outcome=="sent" else "needs_review"] += 1
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--journal",type=Path)
    parser.add_argument("--approve-send",action="store_true",
                        help="Owner confirms private provider review and authorizes these live sends")
    args = parser.parse_args(argv)
    # Never run on public Actions or an ephemeral CI runner, even with flag.
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        print("Recovery is local/private only.")
        return 2
    today = datetime.now(JST).date()
    try:
        plan = json.loads(private_path(args.plan,directory=False).read_text(encoding="utf-8"))
        month,targets = validate_plan(plan,today)
        if not args.approve_send:
            print(json.dumps({"month":month,"targets":len(targets),"mode":"offline_plan_check","sent":False}))
            return 0
        if args.journal is None:
            raise ValueError("persistent private journal required")
        config = sad.Config.from_env(os.environ)
        result = recover(plan=plan,today=today,journal=args.journal,config=config,
                         items=sad.load_items(sad.DATA_PATH),raw_items=sad.load_items(sad.RAW_PATH))
        print(json.dumps({"month":month,**result}))
        return 1 if result["needs_review"] or result["blocked"] else 0
    except Exception:
        # No traceback/plan contents/recipient identifiers in console output.
        print("Recovery blocked or incomplete. Review privately; do not replay blindly.")
        return 2


if __name__=="__main__":
    raise SystemExit(main())
