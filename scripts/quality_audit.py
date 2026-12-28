#!/usr/bin/env python3
"""
quality_audit.py — Japan Legal Reform Watch by LegalOS

Deterministic, offline quality audit of the published corpus, run by the daily
workflow after Stage 4 and before the commit. No API calls, no writes to the
published data or caches.

It re-checks, on EVERY published item, the defect classes the 2026-10-16
multilingual audit found and fixed, so a recurrence is caught the day it is
introduced instead of in the next manual audit:

HIGH (expected 0; each is reported by item id with a ::warning annotation and a
ready-to-paste data/requeue.json section):
- en_japanese            Japanese characters in a displayed English field
- en_title_truncated     English title cut with an ellipsis
- en_main_law_number     the item's own (amending) law number dropped
- en_law_number_year     "No. N of YYYY" whose year contradicts the source
- en_case_code           a court case code romanized differently from the rule
- en_field_names         internal input field names shown to readers
- en_wrong_bureau        a known wrong or former bureau name
- zh_missing             an AI-summarized item with no Chinese (English fallback)
- zh_kana_or_ja_forms    kana or Japanese-only character forms in Chinese
- zh_era                 a Chinese era year the source does not state
- zh_truncated           a Chinese field cut off mid-sentence
- zh_title_gate          a published Chinese title the Stage 4 gate rejects
- zh_stage_prefix        a Chinese title whose open/closed prefix contradicts the stage
- zh_cache_mismatch      published Chinese differs from its current cache entry
                         (the 2026-10-16 field-cache rewind class)
- pc_stage_results       an e-Gov call for comments labelled as results
- ja_law_number_dropped  an instrument number the source states, left out of
                         the Japanese summary (amending, amended or mentioned)
- en/ja/zh_iso_datetime  a raw ISO date-time (…T23:59:00+09:00) shown to readers
- en/ja/zh_stale_open    a closed consultation whose text still says comments are
                         being accepted (written while it was open)

MEDIUM (counted, ids listed): en_target_law_number, en_key_date,
ja_main_law_number, confidence_over_evidence.

Checks known to be noisy on this corpus (numbers added/dropped in Chinese,
instrument names, generic party wording) stay in the model-evaluation harness,
where a person reads the side-by-side output.

    python scripts/quality_audit.py [--json out.json] [--fail-on-high]
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

import authored_summaries
import evaluate_summary_model as ev
import evaluate_translation_model as et
import summarize_updates as su
import translate_updates as tu

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLISHED_PATH = REPO_ROOT / "docs" / "data" / "legal_updates.json"
RAW_PATH = REPO_ROOT / "data" / "raw_items.json"
CACHE_PATH = REPO_ROOT / "data" / "translation_cache.json"
LOCALE = "zh-Hans"

HIGH = ("en_japanese", "en_title_truncated", "en_main_law_number", "en_law_number_year",
        "en_case_code", "en_field_names", "en_wrong_bureau", "zh_missing",
        "zh_kana_or_ja_forms", "zh_era", "zh_truncated", "zh_title_gate", "zh_stage_prefix",
        "zh_cache_mismatch", "pc_stage_results", "en_stale_open", "ja_stale_open", "zh_stale_open",
        "ja_law_number_dropped", "en_iso_datetime", "ja_iso_datetime", "zh_iso_datetime")
MEDIUM = ("en_target_law_number", "en_key_date", "ja_main_law_number", "confidence_over_evidence",
          "en_transitional_omitted", "en_draft_status_missing", "en_enactment_overstated",
          "zh_obligation_added")
# Which requeue section fixes each HIGH check (see scripts/requeue.py).
REMEDY = {
    "en_japanese": "english", "en_main_law_number": "english", "en_law_number_year": "english",
    "en_case_code": "english", "en_field_names": "english", "en_wrong_bureau": "english",
    "en_title_truncated": "english_title",
    "zh_missing": "zh-Hans", "zh_kana_or_ja_forms": "zh-Hans", "zh_era": "zh-Hans",
    "zh_truncated": "zh-Hans", "zh_title_gate": "zh-Hans", "zh_stage_prefix": "zh-Hans",
    "zh_cache_mismatch": "zh-Hans", "pc_stage_results": "stage rule (scripts/build_public_data.py)",
    "en_stale_open": "english", "ja_stale_open": "japanese", "zh_stale_open": "zh-Hans",
    "ja_law_number_dropped": "japanese", "en_iso_datetime": "english", "ja_iso_datetime": "japanese",
    "zh_iso_datetime": "zh-Hans",
}

JP_RE = re.compile(r"[぀-ヿ一-鿿]")
FIELD_NAME_RE = re.compile(
    r"\b(?:source_evidence|legal_identifiers|court_case_numbers|official_office_names|raw_summary|"
    r"published_at|title_only|structured_metadata|descriptive_text)\b")
# Wrong or former bureau names seen in the audit. The MHLW pre-2023 name is only
# wrong for notices published after the September 2023 reorganization.
WRONG_BUREAU = (
    # "Health and Welfare Bureau for the Elderly" (老健局) and "...for Persons with
    # Disabilities" are MHLW's own English names, so only the bare form is wrong.
    (re.compile(r"Health and Welfare Bureau(?! for )"), None),
    (re.compile(r"City Planning Bureau"), None),
    (re.compile(r"Consumer Safety Bureau|Consumer and Consumer Affairs Bureau"), None),
    (re.compile(r"Pharmaceutical Safety and Environmental Health Bureau"), "2023-09-01"),
)
KANA_RE = re.compile(r"[぀-ゟ゠-ヺー-ヿ]")
ERA_RE = re.compile(r"(明治|大正|昭和|平成|令和)(元|\d+|[〇一二三四五六七八九十百]+)年")
ERA_EN = {"meiji": "明治", "taisho": "大正", "showa": "昭和", "heisei": "平成", "reiwa": "令和"}
END_PUNCT = tuple("。．.！？!?）)」”\"》】")
PC_RESULT_MARKERS = ("結果について", "結果の公示", "意見募集の結果", "意見募集結果", "の結果")

# Deterministic proxies for the semantic errors a sampled review looks for.
# They are cheap first-pass signals (medium), not verdicts.
TRANSITIONAL_JA = ("経過措置",)
DRAFT_JA = ("（案）", "(案)", "法律案", "改正案", "省令案", "政令案", "告示案", "府令案", "規則案", "指針案", "ガイドライン案")
NOT_ADOPTED_STAGES = ("Public Comment Open", "Public Comment Closed", "Bill Submitted", "Draft Guideline")
DRAFT_EN_RE = re.compile(r"\b(draft|proposed|proposal|bills?|consultation|public comment|comments)\b", re.I)
ENACTED_EN_RE = re.compile(r"\b(has been enacted|was enacted|has entered into force|entered into force|is now in force|took effect)\b", re.I)
NEGATION_RE = re.compile(r"\b(not|no|never|whether|rather than|yet to|before)\b", re.I)
OBLIGATION_ZH_RE = re.compile(r"必须|应当|务必")
# A consultation summary is written while it is open and stays published after
# it closes; on a closed or results stage these say comments are still taken.
CLOSED_PC_STAGES = ("Public Comment Closed", "Public Comment Results Published")
STALE_OPEN_EN_RE = re.compile(
    r"\b(?:is|are)\s+(?:currently\s+|now\s+)?(?:seeking|inviting|soliciting|accepting|requesting|calling for)\b"
    r"[^.]{0,60}?\b(?:comments?|opinions?|input|information|views)\b"
    r"|\b(?:is|are|remains?)\s+(?:currently\s+|now\s+|still\s+)?(?:open|out)\s+for\s+(?:public\s+)?(?:comments?|consultation)"
    r"|\bcurrently\s+(?:open|out|under|in|at)\b[^.]{0,30}?\b(?:comments?|consultation)"
    # "comments are accepted until <date>" states the period with its date; not flagged.
    r"|\bcomments?\s+(?:and\s+information\s+)?(?:are|is)\s+(?:being\s+)?(?:invited|accepted|sought|welcome|solicited)"
    r"(?!\s+(?:until|through|by)\b)"
    r"|\b(?:a|the)\s+(?:public\s+)?comment\s+period\s+is\s+(?:currently\s+|now\s+|still\s+)?open\b"
    r"|\b(?:is|are)\s+(?:currently\s+|now\s+)?conducting\s+(?:a\s+|the\s+)?(?:public\s+comment|consultation)"
    # "is still at the draft/public-comment stage" (6 closed items until 2026-10-23, whose
    # faithful Chinese 处于…征求意见阶段 was requeued and parked); "at the draft stage" stays true.
    r"|\b(?:is|are|remains?)\s+(?:(?:currently|now|still|only)\s+)*(?:at|in)\s+(?:the|a)\s+"
    r"(?:draft[\s/-]*(?:and\s+)?)?(?:proposal[\s/-]*(?:and\s+)?)?(?:public[\s-]+comment|consultation|comment)\b"
    r"[^.]{0,20}?\b(?:stage|phase|period)", re.I)
# A raw ISO date-time shown to readers (2026-09-29T23:59:00+09:00). The English
# and Chinese stages rewrite these deterministically; this catches a regression.
ISO_DATETIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
# 実施しています / 行っている旨 were missed until 2026-10-19 (157 closed items);
# a past form (行っていた) is correct and never matches.
# Japanese phrasing varies too much to enumerate (two rounds of listed phrasings
# still missed 309 closed items by 2026-10-19), so this is a rule rather than a
# list: a consultation noun, optionally a parenthetical, を/が, a conducting verb
# in a present (not past) progressive form; or 現時点 ... consultation stage.
_PC_NOUN = r"(?:意見募集|意見・情報の募集|募集|意見公募手続|意見公募|公募|パブリックコメント|手続)"
STALE_OPEN_JA_RE = re.compile(
    _PC_NOUN + r"[）」』]?(?:（[^）。]{0,24}）)?(?:を|が)(?:実施|行|受け付け|受付|募集)(?:し|され|われ|っ|れ)?て(?:い(?!た|まし)|おり(?!まし))"
    r"|現時点(?:では|は|で)?[^。]{0,12}" + _PC_NOUN + r"[^。結]{0,4}段階"
    r"|募集しています|受け付けています|受付中|意見募集中|実施中|募集中(?:の|であり|です|で)")
# "当前状态及公开征求意见结果" (current status and the results) is a faithful
# "current status", not an open-tense claim: list separators and results are excluded.
STALE_OPEN_ZH_RE = re.compile(r"(?:正在|目前|现正|当前|现在)(?!状态|情况)[^。；，、及和]{0,12}?(?:征求|征询)(?!意见结果|结果)"
                              r"|(?:正在|现正)就[^。；]{0,60}?(?:征求|征询|征集)"
                              r"|处于[^。；，]{0,10}?(?:征求意见|意见征询|意见征集)(?:阶段|期间|期)")


def stale_open_en(text: str) -> bool:
    """Open-tense wording, ignoring sentences that only ask the reader to check (whether ...)."""
    return any(STALE_OPEN_EN_RE.search(s) and "whether" not in s.lower()
               for s in re.split(r"(?<=[.;])\s+", text))


OBLIGATION_EN_RE = re.compile(r"\b(must|shall|required|requires|obliged|obligation|obligations|mandatory)\b", re.I)


def enactment_overstated(text: str) -> bool:
    """An unnegated claim of enactment / entry into force."""
    for sentence in re.split(r"(?<=[.;])\s+", text):
        if ENACTED_EN_RE.search(sentence) and not NEGATION_RE.search(sentence):
            return True
    return False


# In the Japanese source an era year is also written without 年 inside a court
# case number (令和6(受)2169), which a correct translation renders 令和6年（受）.
ERA_SOURCE_RE = re.compile(r"(明治|大正|昭和|平成|令和)(元|\d+|[〇一二三四五六七八九十百]+)(?:年|[(（])")
ERA_START = {"明治": 1868, "大正": 1912, "昭和": 1926, "平成": 1989, "令和": 2019}
ERA_END = {"明治": 1912, "大正": 1926, "昭和": 1989, "平成": 2019, "令和": 9999}


def era_pairs(text: str, pattern: re.Pattern = ERA_RE) -> set[tuple[str, int]]:
    out = set()
    for era, year in pattern.findall(unicodedata.normalize("NFKC", text)):
        value = 1 if year == "元" else su.kanji_numeral_value(year)
        if value:
            out.add((era, value))
    return out


def ja_number_kept(identifier: dict, text: str) -> bool:
    """The Japanese summary keeps the number in arabic or kanji form."""
    t = unicodedata.normalize("NFKC", text)
    n = identifier["number"]
    if f"第{n}号" in t or identifier["as_written"] in text:
        return True
    for kanji in re.findall(r"第([〇一二三四五六七八九十百千]+)号", text):
        if su.kanji_numeral_value(kanji) == n:
            return True
    return False


def audit(items: list[dict], raw_by_id: dict, cache: dict) -> dict:
    entries = ((cache or {}).get("entries") or {}).get(LOCALE, {})
    found: dict[str, list[str]] = collections.defaultdict(list)
    for item in items:
        iid = item.get("id") or ""
        raw = raw_by_id.get(iid, {})
        ai = item.get("summary_source") == "claude"
        zh = (item.get("translations") or {}).get(LOCALE)
        hit = lambda check: found[check].append(iid)  # noqa: E731

        if ai:
            displayed = " ".join(item.get(k) or "" for k in su.AI_TEXT_FIELDS)
            if JP_RE.search(displayed):
                hit("en_japanese")
            if (item.get("title_en") or "").endswith(("...", "…")):
                hit("en_title_truncated")
            if FIELD_NAME_RE.search(displayed):
                hit("en_field_names")
            for pattern, after in WRONG_BUREAU:
                if pattern.search(displayed) and (after is None or (item.get("published_at") or "") >= after):
                    hit("en_wrong_bureau")
                    break
            entry = {"id": iid, "source": su.source_payload(item, raw)}
            s = ev.score_english({k: item.get(k) for k in su.AI_FIELDS}, entry)
            if s["primary_identifier_expected"] and not s["primary_identifier_kept"]:
                hit("en_main_law_number")
            elif s["identifiers_kept"] < s["identifiers_expected"]:
                hit("en_target_law_number")
            if s["key_dates_kept"] < s["key_dates_expected"]:
                hit("en_key_date")
            # An authored text was written from the official document, not the metadata.
            if s["model_overconfident"] and item.get("summary_model") != authored_summaries.AUTHORED_MODEL:
                hit("confidence_over_evidence")
            by_number = collections.defaultdict(set)
            for ident in su.legal_identifiers(item, raw):
                by_number[ident["number"]].add(ident["gregorian_year"])
            for num, year in re.findall(r"No\.\s*(\d+)\s+of\s+(\d{4})", displayed):
                if int(num) in by_number and int(year) not in by_number[int(num)]:
                    hit("en_law_number_year")
                    break
            if "Court" in (item.get("source_name") or ""):
                expected = {c["code_romanized"].lower() for c in su.court_case_numbers(item, raw)}
                written = {c.lower() for c in re.findall(
                    r"\(([A-Z][a-z]{0,3}(?:-[A-Z][a-z]{0,3})?)\)\s*(?:No\.\s*)?\d+", displayed)}
                if expected and written - expected:
                    hit("en_case_code")

        if ai:
            source_ja = (item.get("title_ja") or "") + " " + (raw.get("raw_summary") or "")
            en_all = " ".join(item.get(k) or "" for k in su.AI_TEXT_FIELDS)
            if any(m in source_ja for m in TRANSITIONAL_JA) and "transitional" not in en_all.lower():
                hit("en_transitional_omitted")
            stage = item.get("stage") or ""
            if stage in NOT_ADOPTED_STAGES:
                if any(m in (item.get("title_ja") or "") for m in DRAFT_JA) and not DRAFT_EN_RE.search(en_all):
                    hit("en_draft_status_missing")
                if enactment_overstated(item.get("summary_en") or ""):
                    hit("en_enactment_overstated")
            if zh and OBLIGATION_ZH_RE.search(" ".join(str(v) for v in zh.values())) \
                    and not OBLIGATION_EN_RE.search(en_all):
                hit("zh_obligation_added")

        if item.get("summary_ja_source") == "claude":
            ja = " ".join(item.get(k) or "" for k in su.JA_AI_FIELDS)
            ids = su.legal_identifiers(item, raw)
            primary = next((i for i in ids if i["role"] == "amending_instrument"), ids[0] if ids else None)
            if primary and not ja_number_kept(primary, ja):
                hit("ja_main_law_number")
            # Any instrument number the source states, amending or amended, that
            # the Japanese summary replaced with 関連告示 / 同省令 or left out.
            if any(not ja_number_kept(i, ja) for i in ids):
                hit("ja_law_number_dropped")
            if ISO_DATETIME_RE.search(ja):
                hit("ja_iso_datetime")
        if zh and ISO_DATETIME_RE.search(" ".join(str(v) for v in zh.values())):
            hit("zh_iso_datetime")
        if ai and ISO_DATETIME_RE.search(" ".join(item.get(k) or "" for k in su.AI_TEXT_FIELDS)):
            hit("en_iso_datetime")

        if (item.get("stage") or "") in CLOSED_PC_STAGES:
            if ai and stale_open_en(" ".join(item.get(k) or "" for k in su.AI_TEXT_FIELDS[1:])):
                hit("en_stale_open")
            if item.get("summary_ja_source") == "claude" and STALE_OPEN_JA_RE.search(
                    " ".join(item.get(k) or "" for k in su.JA_AI_FIELDS)):
                hit("ja_stale_open")
            if zh and STALE_OPEN_ZH_RE.search(" ".join(str(zh.get(k) or "") for k in
                                                        ("summary", "business_impact", "recommended_action"))):
                hit("zh_stale_open")

        if ai and not zh:
            hit("zh_missing")
        if zh:
            text = " ".join(str(v) for v in zh.values())
            if KANA_RE.search(tu._QUOTED_SPAN_RE.sub("", text)) or any(ch in et.NON_SIMPLIFIED_CHARS for ch in text):
                hit("zh_kana_or_ja_forms")
            source_text = (item.get("title_ja") or "") + " " + (raw.get("raw_summary") or "")
            allowed = era_pairs(source_text, ERA_SOURCE_RE)
            en_text = " ".join(item.get(k) or "" for k in su.AI_TEXT_FIELDS)
            allowed |= {(ERA_EN[e.lower()], int(y)) for e, y in
                        re.findall(r"\b(Meiji|Taisho|Showa|Heisei|Reiwa)\s+(\d+)", en_text)}
            # A correct conversion of a Western year the source or English states is not an error.
            for year in {int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", source_text + " " + en_text)}:
                allowed |= {(era, year - start + 1) for era, start in ERA_START.items()
                            if start <= year <= ERA_END[era]}
            if era_pairs(text) - allowed:
                hit("zh_era")
            for f_en, f_zh in (("summary_en", "summary"), ("business_impact_en", "business_impact"),
                               ("recommended_action_en", "recommended_action")):
                if len(item.get(f_en) or "") > 60 and not (zh.get(f_zh) or "").strip().endswith(END_PUNCT):
                    hit("zh_truncated")
                    break
            if tu.title_quality_errors(zh.get("title")):
                hit("zh_title_gate")
            title = zh.get("title") or ""
            stage = item.get("stage") or ""
            # Only a contradiction counts; 公开征求意见（已结束）： is a notational
            # variant with the right meaning (new titles are normalized on save).
            if (stage == "Public Comment Closed" and title.startswith(tu._OPEN_PREFIX)) or                     (stage == "Public Comment Open" and "已结束" in title):
                hit("zh_stage_prefix")
            cached = entries.get(iid)
            if not isinstance(cached, dict) or any(cached.get(f) != zh.get(f) for f in tu.TRANSLATION_FIELDS):
                hit("zh_cache_mismatch")

        if (item.get("source_name") or "").startswith("e-Gov Public Comment") \
                and item.get("stage") == "Public Comment Results Published":
            title = item.get("title_ja") or ""
            if not any(m in title for m in PC_RESULT_MARKERS):
                hit("pc_stage_results")

    return {"items": len(items), "found": {k: sorted(set(v)) for k, v in found.items()}}


def report(result: dict) -> tuple[str, int]:
    found = result["found"]
    high_total = sum(len(found.get(k, [])) for k in HIGH)
    lines = [f"Quality audit: {result['items']} published items; HIGH findings: {high_total}", ""]
    lines.append("| check | severity | items | remedy |")
    lines.append("|---|---|---|---|")
    for check in HIGH + MEDIUM:
        ids = found.get(check, [])
        sev = "HIGH" if check in HIGH else "medium"
        lines.append(f"| {check} | {sev} | {len(ids)} | {REMEDY.get(check, 'review')} |")
    sections = collections.defaultdict(set)
    for check in HIGH:
        for iid in found.get(check, []):
            sections[REMEDY[check]].add(iid)
    requeue_sections = {k: sorted(v) for k, v in sections.items() if not k.startswith("stage rule")}
    if requeue_sections:
        lines += ["", "Ready-to-paste data/requeue.json sections (set a new created_at):", "```json",
                  json.dumps(requeue_sections, ensure_ascii=False, indent=1), "```"]
    return "\n".join(lines), high_total


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Offline quality audit of the published corpus")
    parser.add_argument("--json", help="also write the findings to this path")
    parser.add_argument("--fail-on-high", action="store_true", help="exit 1 when any HIGH finding exists")
    args = parser.parse_args(argv)
    items = json.loads(PUBLISHED_PATH.read_text(encoding="utf-8"))
    raw_by_id = {r.get("id"): r for r in json.loads(RAW_PATH.read_text(encoding="utf-8")) if isinstance(r, dict)}
    su.attach_official_documents(raw_by_id, su.load_json(su.EVIDENCE_PATH, {}))
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    result = audit(items, raw_by_id, cache)
    text, high = report(result)
    print(text)
    for check in HIGH:
        ids = result["found"].get(check, [])
        if ids:
            print(f"::warning::Quality audit {check}: {len(ids)} item(s), e.g. {', '.join(ids[:5])}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if (args.fail_on_high and high) else 0


if __name__ == "__main__":
    raise SystemExit(main())
