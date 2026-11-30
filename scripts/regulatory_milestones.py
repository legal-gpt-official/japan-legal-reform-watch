"""Conservative regulatory milestones from already-collected official records.

No AI, scraping or reconstructed legal deadlines. A notice describes a date
recorded by e-Gov, not a conclusion about the whole instrument or any company.
Progress notices identify newly detected linked promulgation records and
conservative comparisons of retained official Diet status observations.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

from alert_common import Channel, clean_text, item_in_channel, safe_http_url, strict_iso_date
from law_timeline import build_dossiers

REMINDER_DAYS = (90, 60, 30, 7, 0)
LAW_SOURCE = "e-Gov Law Search (法令更新一覧)"
LAW_HOSTS = frozenset({"laws.e-gov.go.jp", "elaws.e-gov.go.jp", "lawsearch.e-gov.go.jp"})
EARLIER_HOSTS = frozenset({"public-comment.e-gov.go.jp", "www.shugiin.go.jp", "shugiin.go.jp"})
DIET_SOURCE = "House of Representatives (衆議院) 議案情報"
DIET_HOSTS = frozenset({"www.shugiin.go.jp", "shugiin.go.jp"})
STATUS_NOTE = ("Diet status comparisons use retained observations of the official House of "
               "Representatives list. Detection dates are not dates of parliamentary action. "
               "Blank list status may be normalized to Submitted by the existing collector. "
               "Check the official progress page; corrections and missing intermediate states are possible.")
# Exact known labels only. Do not infer enactment from a substring.
DIET_STATUSES = {
    "提出": "Submitted (collector label)",
    "審議中": "Under deliberation",
    "審査中": "Under examination",
    "継続審査": "Continued examination",
    "成立": "Enacted",
    "未了": "Not concluded",
    "審査未了": "Examination not concluded",
    "否決": "Rejected",
    "撤回": "Withdrawn",
    "廃案": "Dropped",
}
NOTE = ("Dates are e-Gov recorded dates for the specified target law and amendment, "
        "not independently verified commencement of every provision. Confirm the "
        "official text, supplementary provisions and applicability. Coverage is partial.")
PROGRESS_NOTE = ("A newly detected promulgation record was linked to an earlier bill or "
                 "consultation by the existing conservative timeline rules. This is not "
                 "a comprehensive status-change history or a claim that every draft provision was adopted.")


def official_url(value: Any, hosts: frozenset[str]) -> str:
    url = safe_http_url(value)
    if not url:
        return ""
    try:
        p = urlsplit(url)
        return url if p.scheme == "https" and p.hostname in hosts and p.port in (None, 443) else ""
    except ValueError:
        return ""


def metadata(raw: Mapping[str, Any]) -> dict[str, str]:
    text = raw.get("raw_summary")
    if not isinstance(text, str):
        return {}
    out: dict[str, str] = {}
    for part in text.split(";"):
        k, sep, v = part.partition(":")
        k = k.strip()
        if sep and k:
            if k in out:
                return {}
            out[k] = v.strip()
    return out


@dataclass(frozen=True)
class Notice:
    kind: str
    record_ids: tuple[str, ...]
    day: date
    title: str
    instrument: str
    target: str
    url: str
    related_url: str = ""
    previous_status: str = ""
    current_status: str = ""
    previous_observed: date | None = None


@dataclass(frozen=True)
class Monitor:
    notices: tuple[Notice, ...] = ()
    ambiguous_targets: int = 0

    def for_channel(self, channel: Channel, published: Mapping[str, Mapping[str, Any]]) -> tuple[Notice, ...]:
        return tuple(n for n in self.notices
                     if any(i in published and item_in_channel(published[i], channel)
                            for i in n.record_ids))


def diet_status_notices(raw_items: Sequence[Mapping[str, Any]],
                        published: Mapping[str, Mapping[str, Any]],
                        new_ids: set[str], today: date) -> list[Notice]:
    # The existing collector includes status in the raw ID; do not compare IDs.
    # Use session, bill category, number, exact title and specific progress URL.
    groups = defaultdict(list)
    for rec in raw_items:
        if rec.get("source_name") != DIET_SOURCE:
            continue
        rid = rec.get("id")
        url = official_url(rec.get("source_url"), DIET_HOSTS)
        title = clean_text(rec.get("title_ja"))
        raw_summary = rec.get("raw_summary")
        f = metadata(rec)
        kind = raw_summary.split(";", 1)[0].strip() if isinstance(raw_summary, str) else ""
        session, number = f.get("提出回次", ""), f.get("番号", "")
        status = f.get("審議状況", "")
        seen = strict_iso_date(rec.get("first_seen_at"))
        if not isinstance(rid, str) or not url or not title or not seen or seen > today:
            continue
        # The generic bill-list URL is not proof of a bill-specific identity.
        if "/gian/keika/" not in urlsplit(url).path.lower():
            continue
        if kind not in {"閣法", "衆法", "参法"} or not session.isascii() or not session.isdigit() or not number.isascii() or not number.isdigit():
            continue
        # Keep unknown status observations in the group, so they can block a
        # comparison rather than creating a misleading jump over unknown states.
        groups[(kind, session, number, title, url)].append((seen, status, rid))
    notices = []
    for (kind, session, number, title, url), rows in groups.items():
        days = sorted({seen for seen, _, _ in rows}, reverse=True)
        if len(days) < 2:
            continue
        latest, earlier = days[:2]
        current = {status for seen, status, _ in rows if seen == latest}
        previous = {status for seen, status, _ in rows if seen == earlier}
        if len(current) != 1 or len(previous) != 1:
            continue
        after, before = next(iter(current)), next(iter(previous))
        if after == before or after == "提出" or after not in DIET_STATUSES or before not in DIET_STATUSES:
            continue
        candidates = tuple(sorted(rid for seen, status, rid in rows
                                  if seen == latest and status == after
                                  and rid in new_ids and rid in published))
        if not candidates:
            continue
        name = clean_text(published[candidates[0]].get("title_en")) or title
        notices.append(Notice("diet_status", candidates, latest, name,
                              f"{kind} | Diet session {session} | Bill {number}", title, url,
                              previous_status=f"{DIET_STATUSES[before]} ({before})",
                              current_status=f"{DIET_STATUSES[after]} ({after})",
                              previous_observed=earlier))
    return notices


def build_monitor(raw_items: Sequence[Mapping[str, Any]],
                  published: Sequence[Mapping[str, Any]],
                  new_items: Sequence[Mapping[str, Any]], today: date,
                  *, calendar_days: int | None = None) -> Monitor:
    pub = {r["id"]: r for r in published if isinstance(r.get("id"), str)}
    raw = {r["id"]: r for r in raw_items if isinstance(r, Mapping) and isinstance(r.get("id"), str)}
    new_ids = {r["id"] for r in new_items if isinstance(r.get("id"), str)}
    # Same instrument/target with multiple recorded dates may be staged
    # commencement or inconsistent metadata. Do not select a single date.
    groups: dict[tuple[str, str, str], list[tuple[str, date, str]]] = defaultdict(list)
    law_rows = {}
    for rid, rec in raw.items():
        if rec.get("source_name") != LAW_SOURCE:
            continue
        url = official_url(rec.get("source_url"), LAW_HOSTS)
        f = metadata(rec)
        instrument = f.get("改正法令番号") or f.get("法令番号")
        target = f.get("対象法令")
        target_no = f.get("法令番号")
        prom = strict_iso_date(f.get("公布日"))
        effect = strict_iso_date(f.get("施行日"))
        if not url or not instrument or not target or not target_no or not prom or prom > today:
            continue
        # An amending name without an amendment number cannot establish identity.
        if f.get("改正法令") and not f.get("改正法令番号"):
            continue
        law_rows[rid] = (instrument, target, target_no, prom, url)
        if effect is not None and effect >= prom:
            groups[(instrument, target_no, target)].append((rid, effect, url))

    notices = []
    ambiguous = 0
    for (instrument, _, target), rows in groups.items():
        dates = {d for _, d, _ in rows}
        if len(dates) != 1:
            ambiguous += 1
            continue
        day = next(iter(dates))
        days_left = (day - today).days
        if calendar_days is None:
            if days_left not in REMINDER_DAYS:
                continue
        elif not 0 <= days_left <= calendar_days:
            continue
        eligible = sorted((rid, url) for rid, _, url in rows if rid in pub)
        if not eligible:
            continue
        rid, url = eligible[0]
        title = clean_text(pub[rid].get("title_en")) or clean_text(pub[rid].get("title_ja")) or target
        notices.append(Notice("effective", tuple(i for i, _ in eligible), day,
                              title, instrument, target, url))

    # Reuse the existing exact-match dossier logic. Require an actual older
    # official bill/consultation record, not a predicted next step.
    if calendar_days is None and new_ids & law_rows.keys():
        dossiers = build_dossiers(list(raw.values()))
        emitted = set()
        for rid in sorted(new_ids & law_rows.keys() & pub.keys()):
            dossier = dossiers.get(rid)
            if dossier is None or not dossier.cross_source:
                continue
            instrument, target, _, prom, url = law_rows[rid]
            seen = strict_iso_date(raw[rid].get("first_seen_at"))
            if not seen or seen > today:
                continue
            previous = []
            for event in dossier.events:
                if event.rank not in (0, 1):
                    continue
                for earlier in event.item_ids:
                    old = raw.get(earlier, {})
                    old_seen = strict_iso_date(old.get("first_seen_at"))
                    old_url = official_url(old.get("source_url"), EARLIER_HOSTS)
                    if old_seen and old_seen < seen and old_url:
                        previous.append((old_seen, old_url))
            if not previous:
                continue
            key = (dossier.key, prom)
            if key in emitted:
                continue
            emitted.add(key)
            members = tuple(sorted(i for i in dossier.member_ids
                                   if i in new_ids and i in pub and i in law_rows
                                   and law_rows[i][3] == prom))
            title = clean_text(pub[rid].get("title_en")) or clean_text(pub[rid].get("title_ja")) or target
            notices.append(Notice("progress", members, prom, title,
                                  instrument, target, url, sorted(previous)[0][1]))
    if calendar_days is None:
        notices.extend(diet_status_notices(list(raw.values()), pub, new_ids, today))
    notices.sort(key=lambda n: (n.kind != "effective", n.day, n.instrument, n.target))
    return Monitor(tuple(notices), ambiguous)
