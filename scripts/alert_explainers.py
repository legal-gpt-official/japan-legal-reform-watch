"""Select yesterday's independently LIVE_VERIFIED explainer publications.

Read existing public ledger, source files and generated pages; no network or
AI. Prior live proof is not a promise of current HTTP availability.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence

from alert_common import JST, SITE_URL, Channel, clean_text, item_in_channel

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "ja", "zh-Hans")
SLUGS = {"en": "", "ja": "ja/", "zh-Hans": "zh/"}
MAX_FEATURES = 5
DOSSIER = re.compile(r"[a-z0-9][a-z0-9-]{2,79}")
RAW_ID = re.compile(r"raw-[a-f0-9]{16}")
SHA256 = re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True)
class Feature:
    dossier_id: str
    verified_on: date
    record_ids: tuple[str, ...]
    titles: tuple[str, str, str]

    def title(self, lang: str) -> str:
        return self.titles[LANGS.index(lang)]

    def url(self, lang: str, record_id: str) -> str:
        if record_id not in self.record_ids or not RAW_ID.fullmatch(record_id):
            raise ValueError("invalid explainer record")
        return SITE_URL + "u/" + record_id + "/" + SLUGS[lang]


def candidate_proofs(ledger: Mapping[str, Any], today: date) -> dict[str, Mapping[str, Any]]:
    """Use actual prior-day live evidence, not last-success stage or draft dates."""
    if ledger.get("schema_version") != 1 or not isinstance(ledger.get("dossiers"), Mapping):
        raise ValueError("invalid explainer ledger")
    wanted = today - timedelta(days=1)
    result = {}
    for key, entry in ledger["dossiers"].items():
        if not isinstance(key, str) or not DOSSIER.fullmatch(key) or not isinstance(entry, Mapping):
            continue
        hold = entry.get("hold")
        if entry.get("stage") != "LIVE_VERIFIED" or (isinstance(hold, Mapping) and hold.get("active")):
            continue
        live = entry.get("live")
        if not isinstance(live, Mapping):
            continue
        ver, run = live.get("version"), live.get("run_id")
        if not isinstance(ver, str) or not SHA256.fullmatch(ver) or type(run) is not int or run <= 0:
            continue
        try:
            dt = datetime.fromisoformat(live.get("completed_at", "").replace("Z", "+00:00"))
            if dt.tzinfo is None or dt.astimezone(JST).date() != wanted:
                continue
        except (AttributeError, TypeError, ValueError):
            continue
        result[key] = live
    return result


def select_features(items: Sequence[Mapping[str, Any]], today: date, *,
                    raw_items: Sequence[Mapping[str, Any]] | None = None,
                    root: Path = ROOT) -> tuple[Feature, ...]:
    import explainers as ex
    import explainer_locales as el
    import explainer_state as es
    from verify_live_explainers import content_fragments, dossier_version

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    proofs = candidate_proofs(read(root / "data/explainer_pipeline.json"), today)
    if not proofs:
        return ()
    if raw_items is None:
        raw_items = read(root / "data/raw_items.json")
    if not isinstance(raw_items, Sequence) or isinstance(raw_items, (str, bytes)):
        raise ValueError("invalid raw history")
    index = ex.OfficialIndex.build(raw_items)
    explainers = ex.load_explainers(root / "data/explainers")
    states = es.load_states(root / "data/explainer_state")
    by_item, reports = ex.published_by_item(explainers, index, today, case_files=states)
    published = {r["id"] for r in items if isinstance(r.get("id"), str)}
    features = []
    for key, live in sorted(proofs.items()):
        en = explainers.get(key, {})
        report = reports.get(key)
        if not report or not report.ok or en.get("status") != "published":
            continue
        if not report.current_fingerprint or report.current_fingerprint != en.get("source_fingerprint"):
            continue
        # Full reviewed content only; do not rely on a mere title or stage.
        ids = en.get("related_item_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and RAW_ID.fullmatch(i) for i in ids):
            continue
        if len(set(ids)) != len(ids) or not set(ids) <= published:
            continue
        if any(i not in by_item or by_item[i].dossier_id != key or
               not set(ex.CATEGORIES) <= by_item[i].visible for i in ids):
            continue
        try:
            en_path = root / "data/explainers" / (key + ".json")
            bundle = read(root / "data/explainer_locales" / (key + ".json"))
            if dossier_version(en, bundle) != live["version"]:
                continue
            if any(el.translation_problems(en, bundle, lang, english_sha=el.blob_sha(en_path.read_bytes()))
                   for lang in ("ja", "zh-Hans")):
                continue
            localized = bundle["translations"]
            titles = (clean_text(en.get("title_en")), clean_text(localized["ja"].get("title")),
                      clean_text(localized["zh-Hans"].get("title")))
            if not all(titles):
                continue
            for lang in LANGS:
                fragments = content_fragments(en, None if lang == "en" else localized[lang])
                for rid in ids:
                    path = root / "docs/u" / rid / SLUGS[lang] / "index.html"
                    page = path.read_text(encoding="utf-8")
                    if not all(fragment in page for fragment in fragments):
                        raise ValueError("generated content mismatch")
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
        features.append(Feature(key, today - timedelta(days=1), tuple(sorted(ids)), titles))
    return tuple(features)


def for_channel(features: Sequence[Feature], channel: Channel,
                index: Mapping[str, Mapping[str, Any]]) -> tuple[tuple[Feature, str], ...]:
    out = []
    for feature in features:
        match = next((rid for rid in feature.record_ids
                      if rid in index and item_in_channel(index[rid], channel)), None)
        if match:
            out.append((feature, match))
    return tuple(out[:MAX_FEATURES])
