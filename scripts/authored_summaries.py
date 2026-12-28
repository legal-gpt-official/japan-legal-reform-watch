"""Summaries written ahead of time against the official text (no API calls).

data/authored_summaries.json maps an item id to English, Japanese and Simplified
Chinese texts that were written and checked against the official source:

    {
      "raw-...": {
        "raw_content_hash": "...",   # the source record the text was written for
        "title_ja": "...法律",         # optional, enacted bills only: the source title without 案
        "written_at": "2026-12-28",
        "sources": ["https://..."], "provisions": "...", "unverified": "...",
        "confidence": "high",
        "en": {title_en, summary_en, business_impact_en, recommended_action_en},
        "ja": {summary_ja, business_impact_ja, recommended_action_ja},
        "zh": {title, summary, business_impact, recommended_action}
      }
    }

Stage 3 and Stage 4 copy these entries into their own caches at the start of
every run, so each item is an ordinary free cache hit: no model is called for
it, and no later run can overwrite it with generated text. An entry applies only
while the item's raw_content_hash is the one it was written for. When the source
record changes, the entry is ignored with a warning and normal generation takes
over, because the text may no longer describe the source.

The Diet page keeps the bill name (…法律案) after enactment. `title_ja` shows the
enacted name instead; it can only drop that final 案. data/raw_items.json keeps
the source title, which the law timeline and the explainers match on.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

AUTHORED_PATH = Path(__file__).resolve().parent.parent / "data" / "authored_summaries.json"
# Recorded where a model id normally goes: no API model produced the text.
AUTHORED_MODEL = "authored"

EN_FIELDS = ("title_en", "summary_en", "business_impact_en", "recommended_action_en")
JA_FIELDS = ("summary_ja", "business_impact_ja", "recommended_action_ja")
ENACTED_STAGES = ("Enacted", "Promulgated", "Scheduled to Take Effect", "In Force")
ZH_FIELDS = ("title", "summary", "business_impact", "recommended_action")

logger = logging.getLogger("summarize")


def load(path: Path | None = None) -> dict:
    """Well-formed entries by item id; empty when the file is absent or malformed."""
    try:
        data = json.loads(Path(path or AUTHORED_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {i: e for i, e in data.items() if isinstance(i, str) and _well_formed(e)}


def _well_formed(entry) -> bool:
    if not isinstance(entry, dict):
        return False
    if not entry.get("raw_content_hash") or not entry.get("written_at"):
        return False
    if entry.get("confidence") not in ("high", "medium", "low"):
        return False
    if "title_ja" in entry and not str(entry["title_ja"]).endswith("法律"):
        return False
    return all(
        isinstance(entry.get(block), dict)
        and all(isinstance(entry[block].get(f), str) and entry[block][f].strip() for f in fields)
        for block, fields in (("en", EN_FIELDS), ("ja", JA_FIELDS), ("zh", ZH_FIELDS))
    )


def written_at(entry: dict) -> str:
    """A date-only written_at as the start of that day, like the other cache times."""
    value = entry["written_at"]
    return value if "T" in value else f"{value}T00:00:00Z"


def seed_summary_cache(items: list[dict], raw_by_id: dict, cache: dict, key_for, authored: dict | None = None) -> set:
    """Put every applicable authored text into the Stage 3 cache; return their ids."""
    authored = load() if authored is None else authored
    active = set()
    for item in items:
        item_id = item.get("id") or ""
        entry = authored.get(item_id)
        if entry is None:
            continue
        if (raw_by_id.get(item_id) or {}).get("raw_content_hash") != entry["raw_content_hash"]:
            print(f"::warning::Authored summary for {item_id} was written for an earlier version of its source; "
                  "not applied. Rewrite or remove it in data/authored_summaries.json.")
            continue
        if item.get("stage") in ENACTED_STAGES and item.get("title_ja") == f"{entry.get('title_ja')}案":
            item["title_ja"] = entry["title_ja"]
        when = written_at(entry)
        cache[key_for(item)] = {
            **{f: entry["en"][f].strip() for f in EN_FIELDS},
            "confidence": entry["confidence"],
            "ai_notes": "",
            "summarized_at": when,
            "summary_model": AUTHORED_MODEL,
            **{f: entry["ja"][f].strip() for f in JA_FIELDS},
            "summary_ja_source": "claude",
            "ja_summarized_at": when,
            "ja_summary_model": AUTHORED_MODEL,
        }
        active.add(item_id)
    if active:
        logger.info("AUTHORED %d summaries applied from %s", len(active), AUTHORED_PATH.name)
    return active


def chinese_for(item: dict, authored: dict) -> dict | None:
    """The authored Chinese, only while the item still shows the authored English."""
    entry = authored.get(item.get("id") or "")
    if entry is None or any((item.get(f) or "").strip() != entry["en"][f].strip() for f in EN_FIELDS):
        return None
    return {f: entry["zh"][f] for f in ZH_FIELDS}


def without(request: dict, active: set) -> dict:
    """A regeneration request (requeue.load) minus the items that carry authored text."""
    return {section: {i: t for i, t in ids.items() if i not in active} for section, ids in request.items()}
