"""Back-catalogue screening and the read-only handoff to long-form editors."""
from collections import Counter
from datetime import date
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "data"
REVIEWS = DATA / "work_reviews"
REVIEW_QUEUE = DATA / "work_review_queue.json"
HANDOFF = DATA / "work_handoff.json"
META = {"kind", "raw_content_hash", "written_at", "sources", "provisions", "confidence",
        "impact_level", "impact_reason", "review_note", "unverified", "evidence", "stage_override"}


def screen(entries, old, raw, legacy, editions, today, required):
    """Separate historical changes from new releases. No announcement date is created."""
    import official_source_evidence as source
    metadata, texts = {}, {}
    for i, e in entries.items():
        if i not in old or i in editions or old[i].get("work_published_at"):
            raise ValueError(f"{i}: review requires a previously published legacy record")
        r = raw.get(i, {})
        day = date.fromisoformat(e["written_at"])
        if (not re.fullmatch("[a-f0-9]{64}", e["raw_content_hash"]) or day > today
                or (r.get("first_seen_at") or "") >= day.isoformat()
                or r.get("raw_content_hash") != e["raw_content_hash"]
                or (i in legacy and legacy[i]["raw_content_hash"] != e["raw_content_hash"])):
            if i in required:
                raise ValueError(f"{i}: stale or premature review")
            print(f"::warning::Historical review {i} not applied due to a source or date change")
            continue
        if e["kind"] == "rewrite" and i not in legacy:
            if "stage_override" in e:
                raise ValueError(f"{i}: rewrite cannot override stage")
            texts[i] = e
            continue
        if e["kind"] != "impact" or set(e) - META or META - {"stage_override"} - set(e):
            raise ValueError(f"{i}: unexpected metadata change")
        if (not isinstance(e["sources"], list) or not e["sources"]
                or not all(source.safe_official_url(u) for u in e["sources"])
                or any(not isinstance(e[k], str) or len(e[k].strip()) < 5
                       for k in ("provisions", "impact_reason", "review_note"))
                or not isinstance(e["unverified"], str) or not e["unverified"].strip()
                or e["confidence"] != "high" or e["impact_level"] not in ("High", "Medium", "Low")
                or e["evidence"] not in ("old_new", "official_text", "official_attachment")
                or (r.get("source_type") == "law_api" and e["evidence"] != "old_new")):
            raise ValueError(f"{i}: impact requires primary evidence and a reason")
        # Stage changes also invalidate translation cache keys. Only allow this
        # tightly scoped correction on a protected, re-seeded JFTC record.
        if "stage_override" in e and not (
                i in legacy and e["stage_override"] == "Enforcement Action"
                and r.get("source_url","").startswith("https://www.jftc.go.jp/")
                and r["source_url"] in e["sources"] and "に対する勧告" in r["title_ja"]):
            raise ValueError(f"{i}: stage change outside scope")
        metadata[i] = e
    return metadata, texts


def verify_reviews(public, metadata, texts):
    for i, e in (metadata | texts).items():
        item = public[i]
        if item.get("work_published_at") or item["impact_level"] != e["impact_level"]:
            raise ValueError(f"{i}: unexpected release date or rating")
        if "stage_override" in e and item["stage"] != e["stage_override"]:
            raise ValueError(f"{i}: incorrect stage")
    print(f"Verified {len(metadata)} impact reviews and {len(texts)} archived rewrites")


def build_lists(public, raw, legacy, editions, metadata, texts, findings, waiting, today):
    import quality_audit as qa
    flags = {}
    for key, ids in findings.items():
        for i in ids:
            flags.setdefault(i, []).append(key)
    work, handoff = [], []
    counts = Counter()
    for i, item in public.items():
        if i in waiting:
            counts["held"] += 1
            continue
        if i in editions or i in metadata or i in texts:
            counts["reviewed"] += 1
            e = editions.get(i) or metadata.get(i) or texts[i]
            handoff.append({"id":i, "title_ja":item["title_ja"], "impact_level":item["impact_level"],
                            "written_at":e["written_at"], "sources":e["sources"], "provisions":e["provisions"],
                            "impact_reason":e["impact_reason"], "raw_content_hash":e["raw_content_hash"]})
            continue
        r = raw[i]
        title = item.get("title_ja","")
        issues = sorted(flags.get(i, []))
        priority = 100 if set(issues).intersection(qa.HIGH) else 0
        if re.search("勧告|命令|行政処分|義務|違反|罰則|届出|リコール",title):
            priority += 35
        if item.get("stage") in ("Enacted","Promulgated","Enforcement Action","In Force"):
            priority += 22
        if issues:
            priority += 12
        if i in legacy:
            priority += 10
        if not r.get("official_documents") and i not in legacy:
            priority += 5
        counts["pending"] += 1
        work.append(dict(id=i, priority=priority, flags=issues, title_ja=title,
                         source_url=r.get("source_url"), raw_content_hash=r.get("raw_content_hash"),
                         source_type=r.get("source_type"), stage=item["stage"], impact_level=item["impact_level"],
                         first_seen_at=r.get("first_seen_at",""), protected=i in legacy))
    # Scores order verification only. They never assign an impact level.
    work.sort(key=lambda x:(x["priority"], x["first_seen_at"] or "", x["id"]),reverse=True)
    handoff.sort(key=lambda x:(x["written_at"],x["id"]),reverse=True)
    candidates = handoff[:100]
    candidates.sort(key=lambda x:{"High":0,"Medium":1,"Low":2}[x["impact_level"]])
    print(f"{len(public)} records assessed for review. {dict(counts)}")
    return (dict(as_of_jst=str(today), total=len(public), counts=dict(counts), items=work[:50]),
            dict(as_of_jst=str(today), recent_reviewed=candidates))
