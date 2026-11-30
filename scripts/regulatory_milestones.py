"""Conservative regulatory milestones from already-collected official records.

No AI, scraping or reconstructed legal deadlines. A notice describes a date
recorded by e-Gov, not a conclusion about the whole instrument or any company.
Progress notices identify newly detected linked promulgation records only;
they do not claim to observe every in-place Diet status change.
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


@dataclass(frozen=True)
class Monitor:
    notices: tuple[Notice, ...] = ()
    ambiguous_targets: int = 0

    def for_channel(self, channel: Channel, published: Mapping[str, Mapping[str, Any]]) -> tuple[Notice, ...]:
        return tuple(n for n in self.notices
                     if any(i in published and item_in_channel(published[i], channel)
                            for i in n.record_ids))


def build_monitor(raw_items: Sequence[Mapping[str, Any]],
                  published: Sequence[Mapping[str, Any]],
                  new_items: Sequence[Mapping[str, Any]], today: date) -> Monitor:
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
        if (day - today).days not in REMINDER_DAYS:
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
    if new_ids & law_rows.keys():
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
    notices.sort(key=lambda n: (n.kind != "effective", n.day, n.instrument, n.target))
    return Monitor(tuple(notices), ambiguous)
