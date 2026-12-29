"""Offline release of reviewed Work editions. No provider or network client.

Run after build_public_data and before quality_gate. Its backup is the last
published cohort. Only a reviewed matching edition may add an ID to it.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import authored_summaries as au
import build_public_data as build
import work_reviews as reviews

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
QUEUE = DATA / "work_queue.json"
EDITIONS = DATA / "work_editions"
LOCALE = "zh-Hans"
JST = ZoneInfo("Asia/Tokyo")
ID = re.compile(r"raw-[a-f0-9]{16}")


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k}")
        out[k] = v
    return out


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def index(rows):
    return unique((x["id"], x) for x in rows)


def edition_files(folder=EDITIONS):
    out = {}
    for p in sorted(folder.glob("*.json")):
        if not re.fullmatch(r"\d{4}-\d\d-\d\d-[a-z0-9-]{1,48}\.json", p.name):
            raise ValueError(f"bad edition filename {p.name}")
        batch = read(p)
        if not isinstance(batch, dict) or not 1 <= len(batch) <= 150:
            raise ValueError(f"bad batch size {p.name}")
        for i, e in batch.items():
            if not ID.fullmatch(i) or i in out:
                raise ValueError(f"duplicate or invalid Work id {i}")
            out[i] = e
    return out


def eligible(raw, entry, today):
    seen = raw.get("first_seen_at", "")
    if not seen or not entry or not raw.get("raw_content_hash"):
        return False
    if entry.get("raw_content_hash") != raw["raw_content_hash"]:
        return False
    return date.fromisoformat(seen) < date.fromisoformat(entry["written_at"]) <= today


def validate(i, e, raw):
    import official_source_evidence as evidence
    import summarize_updates as su
    import translate_updates as tu
    if not au._well_formed(e) or not re.fullmatch("[a-f0-9]{64}", e["raw_content_hash"]):
        raise ValueError(f"{i}: incomplete text/hash")
    if not isinstance(e.get("sources"), list) or not e["sources"] or not all(
            evidence.safe_official_url(u) for u in e["sources"]):
        raise ValueError(f"{i}: official HTTPS sources required")
    for field in ("provisions", "impact_reason", "review_note"):
        if not isinstance(e.get(field), str) or len(e[field].strip()) < 5:
            raise ValueError(f"{i}: missing {field}")
    if not isinstance(e.get("unverified"), str) or not e["unverified"].strip():
        raise ValueError(f"{i}: state residual uncertainties explicitly")
    if e.get("impact_level") not in ("High", "Medium", "Low") or e["confidence"] == "low":
        raise ValueError(f"{i}: invalid impact or inadequate evidence")
    if e["impact_level"] == "High" and e["confidence"] != "high":
        raise ValueError(f"{i}: High needs high confidence")
    if e.get("evidence") not in ("official_text", "official_attachment", "old_new"):
        raise ValueError(f"{i}: missing primary evidence")
    if raw.get("source_type") == "law_api" and e["evidence"] != "old_new":
        raise ValueError(f"{i}: check old and new text")
    if not su.valid_result(dict(e["en"], confidence=e["confidence"], ai_notes="")) or not su.valid_japanese_result(e["ja"]):
        raise ValueError(f"{i}: invalid summary")
    if len(e["en"]["title_en"]) > 110 or tu.title_quality_errors(tu.normalized_fields(e["zh"])["title"]):
        raise ValueError(f"{i}: invalid title")
    if "title_ja" in e and (e["title_ja"]+"案" != raw["title_ja"] or raw.get("stage_hint") not in au.ENACTED_STAGES):
        raise ValueError(f"{i}: title override refused")
    for lang in ("en", "ja", "zh"):
        if any(not isinstance(v, str) or len(v) > 3000 or re.search(r"[<>\x00-\x08]", v) for v in e[lang].values()):
            raise ValueError(f"{i}: invalid text")


def packet(row, raw, reason):
    info = {k: row.get(k, "") for k in (
        "id", "first_seen_at", "source_url", "title_ja", "stage", "published_at",
        "area", "comment_deadline", "relevance_score")}
    info.update(raw_content_hash=raw["raw_content_hash"], source_type=raw.get("source_type"),
                raw_summary=(raw.get("raw_summary") or "")[:1200], reason=reason)
    return info


def assemble(rows, old, raw, legacy, editions, today, summary, translations, strict=False, historical=()):
    import quality_audit as qa
    import summarize_updates as su
    import translate_updates as tu
    # The historical, independently supplied set must never be shadowed.
    if set(legacy) & set(editions):
        raise ValueError("Work overlaps authored_summaries.json")
    by_id = index(rows)
    missing = set(old) - set(by_id)
    if missing:
        raise ValueError(f"would drop {len(missing)} existing public IDs")
    # Existing, time-expired editions go into quarantine, without breaking
    # unrelated PRs. A newly submitted edition must pass every check.
    required = set(editions) if strict is True else set(strict or ())
    if required - set(by_id):
        raise ValueError("unknown or excluded item in edition")
    pending, published, applied = [], [], set()
    zh_cache = translations["entries"][LOCALE]
    for item in rows:
        i = item["id"]
        r, existing = raw[i], old.get(i)
        work = editions.get(i)
        entry = work if work is not None else legacy.get(i)
        reason = "awaiting_review"
        if work is not None:
            if existing and i not in historical and not existing.get("work_published_at"):
                raise ValueError(f"{i}: cannot replace legacy content")
            # Historical IDs have already passed source, date and publication checks.
            if i not in historical and not eligible(r, work, today):
                if i in required:
                    raise ValueError(f"{i}: source or edition date mismatch")
                reason = "source_or_date_mismatch"
                entry = None
            else:
                validate(i, work, r)
        if entry is not None:
            seeded = {}
            key = su.cache_key(item, raw)
            if au.seed_summary_cache([item], raw, seeded, lambda _: key, {i: entry}):
                c = seeded[key]
                su.apply_result(item, c, c["summarized_at"], au.AUTHORED_MODEL)
                su.apply_cached_japanese_result(item, c, c["summarized_at"], au.AUTHORED_MODEL)
                fields = tu.align_stage_prefix(tu.normalized_fields(au.chinese_for(item, {i: entry})), item["stage"])
                if tu.title_quality_errors(fields["title"]):
                    raise ValueError(f"{i}: invalid localized title")
                tu.apply_translation(item, fields, LOCALE)
                zh = tu.cache_entry(tu.compute_source_hash(item, LOCALE, tu.PROMPT_VERSION),
                                    tu.PROMPT_VERSION, au.written_at(entry), au.AUTHORED_MODEL, fields)
                if work is not None:
                    item["impact_level"] = work["impact_level"]
                    if i not in historical:
                        item["work_published_at"] = (existing or {}).get("work_published_at") or today.isoformat()
                    findings = qa.audit([item], raw, {"entries": {LOCALE: {i: zh}}})["found"]
                    errors = sorted(k for k in qa.HIGH if findings.get(k))
                    if errors:
                        if i in required:
                            raise ValueError(f"{i}: {errors}")
                        pending.append(packet(item, r, "audit:" + ",".join(errors)))
                        if existing:
                            # Do not republish advice that has become misleading,
                            # e.g. an invitation to submit after a comment period.
                            su.restore_rule_based_english_preview(item)
                            su.remove_japanese_result(item)
                            tu.remove_translation(item, LOCALE)
                            item["work_withheld"] = True
                            published.append(item)
                        continue
                summary[key] = c
                zh_cache[i] = zh
                published.append(item)
                applied.add(i)
                continue
            reason = "source_mismatch"
        if existing:
            # A mismatched or removed override must not propagate stale advice.
            if existing.get("summary_model") == au.AUTHORED_MODEL or existing.get("work_published_at"):
                su.restore_rule_based_english_preview(item)
                su.remove_japanese_result(item)
                tu.remove_translation(item, LOCALE)
                if existing.get("work_published_at"):
                    item["work_published_at"] = existing["work_published_at"]
                    item["work_withheld"] = True
                reason = "stale_override"
                pending.append(packet(item, r, reason))
            published.append(item)
        else:
            pending.append(packet(item, r, reason))
    pending.sort(key=lambda p: (p["first_seen_at"], p["comment_deadline"] or "9999", -float(p["relevance_score"] or 0), p["id"]))
    n = len(applied & set(legacy))
    print(f"AUTHORED {n} summaries applied from authored_summaries.json")
    print(f"AUTHORED {n} Chinese texts applied without an API call")
    print(f"Historical rewrites applied={len(applied.intersection(historical))}")
    print(f"WORK accepted={len(applied-set(historical))-n} queued={len(pending)} published={len(published)} api_calls=0")
    return published, pending


def verify(rows, legacy, editions, raw, queue):
    """Fail closed if a subsequent quality gate removed a reviewed field."""
    import translate_updates as tu
    public = index(rows)
    waiting = {r["id"] for r in queue}
    checked = 0
    for i, e in (legacy | editions).items():
        if i in waiting or raw.get(i, {}).get("raw_content_hash") != e["raw_content_hash"]:
            continue
        if i not in public:
            raise ValueError(f"{i}: missing after quality gate")
        item = public[i]
        fields = tu.align_stage_prefix(tu.normalized_fields(e["zh"]), item["stage"])
        if (any(item.get(k) != v.strip() for k, v in (e["en"] | e["ja"]).items())
                or item.get("translations", {}).get(LOCALE) != fields
                or ("title_ja" in e and item["stage"] in au.ENACTED_STAGES and item["title_ja"] != e["title_ja"])
                or (i in editions and item["impact_level"] != e["impact_level"])):
            raise ValueError(f"{i}: reviewed content differs after quality gate")
        checked += 1
    print(f"Verified {checked} reviewed EN/JA/ZH records after quality gate")


def main():
    import summarize_updates as su
    import translate_updates as tu
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--pr-changes", action="store_true")
    args = parser.parse_args()
    today = datetime.now(JST).date()
    raw = index(read(build.RAW_PATH))
    old = index(read(build.BACKUP_PATH))
    if not old:
        raise ValueError("refuse to initialize from empty publication")
    entries = edition_files()
    legacy = read(au.AUTHORED_PATH)
    if not legacy or any(not au._well_formed(e) for e in legacy.values()):
        raise ValueError("invalid authored content")
    historical = edition_files(reviews.REVIEWS)
    changed = set(entries) | set(historical) if args.rehearse else set()
    if args.pr_changes:
        paths = subprocess.check_output(
            ["git", "diff", "--name-only", "-z", "--diff-filter=AM", "HEAD^1", "HEAD", "--",
             "data/work_editions", "data/work_reviews"], cwd=ROOT).decode().split("\x00")
        changed = {i for path in paths if path.endswith(".json") for i in read(ROOT / path)}
        if not changed <= set(entries) | set(historical):
            raise ValueError("edition not loaded")
    metadata, rewrites = reviews.screen(historical, old, raw, legacy, entries, today, changed)
    approved = entries | rewrites
    su.attach_official_documents(raw, read(su.EVIDENCE_PATH))
    translations = tu.ensure_cache_shape(read(tu.CACHE_PATH), LOCALE)
    rows = read(build.OUTPUT_PATH)
    if args.verify:
        import quality_audit as qa
        queue = read(QUEUE)["items"]
        public = index(rows)
        waiting = set(index(queue))
        verify(rows, legacy, approved, raw, queue)
        reviews.verify_reviews(public, metadata, {i:e for i,e in rewrites.items() if i not in waiting})
        screen, handoff = reviews.build_lists(public, raw, legacy, entries, metadata, rewrites,
                                              qa.audit(rows, raw, translations)["found"], waiting, today)
        su.save_json(reviews.REVIEW_QUEUE, screen)
        su.save_json(reviews.HANDOFF, handoff)
        return
    cache = read(su.CACHE_PATH)
    for row in rows:
        review = metadata.get(row["id"])
        if review:
            row["impact_level"] = review["impact_level"]
            if "stage_override" in review:
                row["stage"] = review["stage_override"]
    public, queue = assemble(rows, old, raw, legacy, approved, today, cache, translations,
                             changed - set(metadata), set(rewrites))
    if args.rehearse:
        # Offline regression on the actual checkout, no network or writes to main.
        assert set(old) <= set(index(public))
        assert set(index(public)) - set(old) <= set(entries) | set(legacy)
        assert all(i in old or eligible(raw[i], entries.get(i), today) for i in index(public))
        print("Offline Work release rehearsal OK")
    su.save_json(build.OUTPUT_PATH, public)
    su.save_json(su.CACHE_PATH, cache)
    tu.save_json(tu.CACHE_PATH, translations)
    su.save_json(QUEUE, {"as_of_jst": today.isoformat(), "count": len(queue), "items": queue})
    late = [p["id"] for p in queue if p["first_seen_at"] < today.isoformat()]
    if late:
        print(f"::warning::Work backlog {len(late)}: {', '.join(late[:12])}")


if __name__ == "__main__":
    main()
