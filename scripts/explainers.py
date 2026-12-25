#!/usr/bin/env python3
"""Hand-written reform explainers: storage, validation, queue, and operator CLI.

An explainer is a short plain-English account of ONE reform -- why it is
being made, how it got here, what is confirmed to come next, and what a
company may need to check -- written by a person or by a chat assistant
working from official sources, never by the daily pipeline's API stages.
Each lives in ``data/explainers/<dossier_id>.json``. No stage writes these
files, so the summary and translation stages can never overwrite one.

The facts the pipeline already knows are used as a check, not as content:

* ``related_item_ids`` tie an explainer to the raw records it covers. The
  **source fingerprint** is a hash over those records plus every record the
  conservative timeline (``law_timeline.py``) links to them and every
  lifecycle record sharing their official URL. A new related record -- a
  promulgation, a Diet status change, a new e-Gov entry -- changes the
  fingerprint, and the explainer is queued for re-verification.
* **Consistency checks** compare the explainer's stated stage and key dates
  with the official records: a promulgation date that differs from e-Gov, a
  pre-enactment stage on a bill the House lists as enacted, a pre-promulgation
  stage on a draft that e-Gov shows as promulgated, "in force" while a stated
  effective date is still ahead. Any contradiction withholds the explainer.

Publication is decided per content category (``PUBLISH_POLICY``): objective
facts from official sources, the general legislative procedure, the
reform-specific outlook, and the assessment of business impact may each
require a different review state. An explainer is shown only when its
``status`` is ``published``, validation finds no error, and its facts meet
the policy; any other category that does not meet the policy is left out of
the page. Everything else stays in the repository and is never rendered.
Rendering (``build_public_pages.py``) escapes every value; nothing here
emits HTML.

Subcommands (all offline, no API calls)::

    python scripts/explainers.py queue [--build] [--top N]
    python scripts/explainers.py context <item-id | dossier-id>
    python scripts/explainers.py scaffold <item-id> --id <dossier-id>
    python scripts/explainers.py validate [paths ...]
    python scripts/explainers.py stamp <dossier-id> --verified-on YYYY-MM-DD
    python scripts/explainers.py preview <dossier-id> --out page.html
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import parse_qs, urlsplit

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from alert_common import JST, safe_http_url, strict_iso_date, write_text_atomic  # noqa: E402
from public_comment_deadlines import explainer_deadline_dates  # noqa: E402
import law_timeline as lt  # noqa: E402
from review_updates import correction, correction_dates, retired_corrections  # noqa: E402

REPO_ROOT = SCRIPTS_DIR.parent
EXPLAINERS_DIR = REPO_ROOT / "data" / "explainers"
QUEUE_PATH = REPO_ROOT / "data" / "explainer_queue.json"
RAW_PATH = REPO_ROOT / "data" / "raw_items.json"
PUBLISHED_PATH = REPO_ROOT / "docs" / "data" / "legal_updates.json"

SCHEMA_VERSION = 1
DOSSIER_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{2,79}$")
INSTRUMENT_NUMBER_PATTERN = re.compile(
    r"^(令和|平成|昭和)(元|[〇一二三四五六七八九十百]+)年[^\s]{1,60}第[〇一二三四五六七八九十百千]+号$"
)
SOURCE_ID_PATTERN = re.compile(r"^s[0-9]{1,3}$")

STATUSES = ("draft", "published", "withdrawn", "skipped", "blocked")
# ``skipped``: judged not worth an explainer; ``blocked``: research was not
# possible. Both are decisions recorded against a fingerprint, so the queue
# stops offering the reform until its official records change.
DECISION_STATUSES = ("skipped", "blocked")
REVIEW_STATES = ("unreviewed", "ai_checked", "human_reviewed")
# Content categories, each published under its own minimum review state:
#   facts       -- background, history, key dates: what official sources state
#   procedure   -- "Expected procedural steps": the general procedure for the
#                  instrument type, not a forecast
#   outlook     -- "Confirmed next steps" and "Outstanding uncertainties" for
#                  this reform
#   assessment  -- "Business impact": who may be affected and what to check
# ``ai_checked`` means the writer completed the checklist in
# operations/EXPLAINER_OPERATIONS.md; ``human_reviewed`` needs a dated
# ``human_review`` record by a named reviewer, made no earlier than the
# explainer's ``verified_at``. Owner decision 2026-10-21: publish all
# categories after AI verification against official primary sources, without
# mandatory pre-publication human review. Invalid or unreviewed explainers
# remain withheld. EXPLAINER_PUBLISH_POLICY may impose stricter per-category
# requirements as an explicit repository-level override.
CATEGORIES = ("facts", "procedure", "outlook", "assessment")
PUBLISH_POLICY = {
    "facts": "ai_checked",
    "procedure": "ai_checked",
    "outlook": "ai_checked",
    "assessment": "ai_checked",
}
POLICY_ENV = "EXPLAINER_PUBLISH_POLICY"

INSTRUMENT_TYPES = ("statute", "cabinet_order", "ministerial_ordinance", "notice", "guideline", "other")
STATUTE_STAGES = (
    "under_consideration",
    "bill_submitted",
    "diet_deliberation",
    "lapsed",
    "rejected",
    "withdrawn",
    "enacted",
    "promulgated",
    "partially_in_force",
    "in_force",
)
SUBORDINATE_STAGES = (
    "under_consideration",
    "public_comment_open",
    "public_comment_closed",
    "comment_results_published",
    "promulgated",
    "partially_in_force",
    "in_force",
    "not_adopted",
)
GUIDELINE_STAGES = (
    "under_consideration",
    "public_comment_open",
    "public_comment_closed",
    "comment_results_published",
    "published",
    "in_effect",
    "not_adopted",
)
STAGES_BY_TYPE = {
    "statute": STATUTE_STAGES,
    "cabinet_order": SUBORDINATE_STAGES,
    "ministerial_ordinance": SUBORDINATE_STAGES,
    "notice": SUBORDINATE_STAGES,
    "guideline": GUIDELINE_STAGES,
    "other": tuple(dict.fromkeys(STATUTE_STAGES + SUBORDINATE_STAGES + GUIDELINE_STAGES)),
}
STAGE_LABELS = {
    "under_consideration": "Under consideration by the government",
    "bill_submitted": "Bill submitted to the Diet",
    "diet_deliberation": "Under Diet deliberation",
    "lapsed": "Bill not concluded (lapsed) in the Diet",
    "rejected": "Bill rejected by the Diet",
    # Display only (never a current_stage): promulgated with no effective date stated.
    "promulgated_commencement_unconfirmed": "Promulgated; commencement date not confirmed",
    "withdrawn": "Bill withdrawn",
    "enacted": "Enacted by the Diet, not yet promulgated",
    "promulgated": "Promulgated, not yet in force",
    "partially_in_force": "Partially in force",
    "in_force": "In force",
    "public_comment_open": "Draft open for public comment",
    "public_comment_closed": "Public comment period closed",
    "comment_results_published": "Public comment results published",
    "not_adopted": "Not adopted",
    "published": "Published, not yet in effect",
    "in_effect": "In effect",
}
PRE_ENACTMENT = frozenset({"under_consideration", "bill_submitted", "diet_deliberation"})
# Diet bill-list statuses that end consideration in a House without enactment.
DIET_CONCLUDED_STATUSES = frozenset({"未了", "撤回", "本院議了", "参議院議了"})
# Of those, the statuses that end the bill as a whole (not just one House's proceedings).
DIET_BILL_ENDED_STATUSES = frozenset({"未了", "撤回"})
ENDED_BILL = frozenset({"lapsed", "rejected", "withdrawn"})
PRE_PROMULGATION = frozenset(
    {"under_consideration", "public_comment_open", "public_comment_closed", "comment_results_published"}
)

KEY_DATE_KINDS = (
    "bill_submitted",
    "passed_house_of_representatives",
    "passed_house_of_councillors",
    "enacted",
    "promulgated",
    "effective",
    "partially_effective",
    "comment_opened",
    "comment_deadline",
    "comment_results_published",
    "other",
)

# Source kinds. ``primary``: government, Diet, Official Gazette and e-Gov
# (any *.go.jp host) -- the only kind that can support facts about a statute,
# Cabinet Order or ministerial ordinance being enacted, promulgated or in
# force. ``self_regulatory``: JPX and JSDA, primary for their own rules only.
# ``secondary``: anything else (commentary, news); never enough on its own.
GOVERNMENT_HOST_SUFFIXES = (".go.jp",)
SELF_REGULATORY_HOSTS = ("jpx.co.jp", "jsda.or.jp")
SOURCE_KINDS = ("primary", "self_regulatory", "secondary")
# Key-date kinds that state a legal fact about a state instrument: each must
# cite at least one ``primary`` source.
LEGAL_FACT_DATE_KINDS = frozenset(
    {"bill_submitted", "passed_house_of_representatives", "passed_house_of_councillors", "enacted",
     "promulgated", "effective", "partially_effective"}
)

SECTION_KEYS = ("background", "history", "business_impact")
MAX_PARAGRAPH_CHARS = 1200
MAX_PARAGRAPHS = 8
MAX_LIST_ITEM_CHARS = 600
MAX_LIST_ITEMS = 10
MAX_TITLE_CHARS = 140
STALE_VERIFICATION_DAYS = 180
# A reform still moving through the procedure is re-checked on a schedule,
# whether or not a linked record arrived: much of what moves a reform forward
# (council reports, draft orders, comment results, a Cabinet Order fixing a
# date, guidance) is published on ministry pages this dashboard does not
# ingest, and absence of a record is never evidence that nothing happened.
# The explainer's ``watch_pages`` name the official pages to re-check.
MOVING_STAGE_VERIFICATION_DAYS = 14
SETTLED_STAGES = frozenset({"in_force", "in_effect", "lapsed", "rejected", "withdrawn", "not_adopted"})
_MARKUP_RE = re.compile(r"<\s*[A-Za-z/!]|```|\]\(")

QUEUE_NEW_LIMIT = 50  # general ranking, including bills and consultations
QUEUE_REVISION_TARGET = 40  # allow for holds, incomplete texts and daily consumption
QUEUE_EXTRA_LIMIT = 25
QUEUE_ITEM_IDS_SHOWN = 12  # the full list comes from ``context``; this keeps the queue file small
PRIORITY_AREAS = (
    "Economic Security / FDI",
    "Energy / Environment",
    "Corporate Governance",
    "Labor / Employment",
    "Data / Privacy / AI",
    "Finance / AML",
    "Antitrust / Fair Trade",
)


# ------------------------------------------------------------------ loading


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_explainers(directory: Path = EXPLAINERS_DIR) -> dict[str, dict]:
    """Every ``*.json`` under ``directory`` keyed by its file stem (unparseable files keep a marker)."""
    out: dict[str, dict] = {}
    if not directory.is_dir():
        return out
    for path in sorted(directory.glob("*.json")):
        try:
            data = load_json(path)
        except (OSError, ValueError) as exc:
            data = {"__load_error__": f"{type(exc).__name__}"}
        out[path.stem] = data if isinstance(data, dict) else {"__load_error__": "not an object"}
    return out


@dataclass
class OfficialIndex:
    """Raw history indexed for fingerprints and consistency checks."""

    raw_by_id: dict[str, Mapping[str, Any]]
    by_url: dict[str, list[str]]
    timeline: dict[str, lt.Dossier]
    by_bill: dict[tuple[str, str, str], list[str]] = field(default_factory=dict)

    @classmethod
    def build(cls, raw_items: Sequence[Mapping[str, Any]]) -> "OfficialIndex":
        raw_by_id = {r["id"]: r for r in raw_items if isinstance(r, Mapping) and isinstance(r.get("id"), str)}
        by_url: dict[str, list[str]] = defaultdict(list)
        by_bill: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        for item_id, raw in raw_by_id.items():
            if isinstance(raw.get("source_url"), str):
                by_url[raw["source_url"]].append(item_id)
            key = bill_key(raw)
            if key:
                by_bill[key].append(item_id)
        return cls(raw_by_id, dict(by_url), lt.build_dossiers(list(raw_by_id.values())), dict(by_bill))

    def closure(self, item_ids: Iterable[str]) -> list[str]:
        """The given records plus every record of the same reform this dashboard can link exactly.

        Timeline members (the same instrument, the bill it came from, the
        consultation on its draft), lifecycle records sharing an official URL
        (a Diet status change, an e-Gov stage change), and the same bill under
        another House page (a bill carried over into the next session keeps its
        category, session and number but gets a new URL).
        """
        seen: set[str] = set()
        frontier = [i for i in item_ids if i in self.raw_by_id]
        while frontier:
            item_id = frontier.pop()
            if item_id in seen:
                continue
            seen.add(item_id)
            raw = self.raw_by_id[item_id]
            dossier = self.timeline.get(item_id)
            if dossier is not None:
                frontier += [m for m in dossier.member_ids if m not in seen]
            frontier += [m for m in self.by_url.get(raw.get("source_url"), ()) if m not in seen]
            frontier += [m for m in self.by_bill.get(bill_key(raw), ()) if m not in seen]
        return sorted(seen)

    def fingerprint(self, item_ids: Iterable[str]) -> str:
        """Hash of every fact-bearing field of every record in the closure.

        A new related record (promulgation, Diet status change, new e-Gov
        entry with an effective date) and any change to an existing record's
        title, summary metadata, dates, stage hint, URL or deadline both change
        the hash. The raw history is append-only, but hashing the content
        rather than trusting that keeps the check honest.
        """
        rows = [
            [item_id, *(str(self.raw_by_id[item_id].get(key) or "") for key in FINGERPRINT_FIELDS)]
            for item_id in self.closure(item_ids)
        ]
        digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()
        return "sha256:" + digest[:32]

    def page_status(self, item_id: str) -> dict[str, Any] | None:
        """The legal status of the single instrument behind one e-Gov Law record, for its own page.

        A reform explainer is shared by several pages; this keeps each page
        from implying that its own instrument shares the reform's stage.
        """
        raw = self.raw_by_id.get(item_id)
        if raw is None or not str(raw.get("source_name", "")).startswith(lt.EGOV_LAW_PREFIX):
            return None
        fields = lt.egov_law_fields(raw.get("raw_summary"))
        number = fields.get("改正法令番号") or fields.get("法令番号")
        if not number:
            return None
        records = [
            self.raw_by_id[m]
            for m in self.closure([item_id])
            if str(self.raw_by_id[m].get("source_name", "")).startswith(lt.EGOV_LAW_PREFIX)
            and (lt.egov_law_fields(self.raw_by_id[m].get("raw_summary")).get("改正法令番号")
                 or lt.egov_law_fields(self.raw_by_id[m].get("raw_summary")).get("法令番号")) == number
        ]
        target = fields.get("対象法令", "")
        own = [r for r in records if lt.egov_law_fields(r.get("raw_summary")).get("対象法令", "") == target]
        dates = sorted({d for r in own if (d := lt.parse_date(lt.egov_law_fields(r.get("raw_summary")).get("施行日")))})
        return {
            "instrument": fields.get("改正法令") or fields.get("対象法令") or "",
            "number": number,
            "target": target,
            "promulgated": lt.parse_date(fields.get("公布日")),
            "effective_dates": dates,
            "pending": any(not lt.egov_law_fields(r.get("raw_summary")).get("施行日") for r in own),
        }

    # --- facts read from the official records ---------------------------

    def diet_statuses(self, item_ids: Iterable[str]) -> set[str]:
        out = set()
        for item_id in self.closure(item_ids):
            raw = self.raw_by_id[item_id]
            if str(raw.get("source_name", "")).startswith(lt.DIET_PREFIX):
                status = lt.diet_fields(raw.get("raw_summary")).get("審議状況")
                if status:
                    out.add(status)
        return out

    def instruments(self, item_ids: Iterable[str]) -> dict[str, dict[str, set]]:
        """number -> {"promulgated": {dates}, "effective": {dates}, "pending": {bool}} from e-Gov Law records.

        The fetcher stores no 施行日 when e-Gov has not fixed one (a provision
        whose date is still to be set by Cabinet Order), so a record without it
        marks an effective date that is still pending.
        """
        out: dict[str, dict[str, set]] = {}
        for item_id in self.closure(item_ids):
            raw = self.raw_by_id[item_id]
            if not str(raw.get("source_name", "")).startswith(lt.EGOV_LAW_PREFIX):
                continue
            fields = lt.egov_law_fields(raw.get("raw_summary"))
            number = fields.get("改正法令番号") or fields.get("法令番号")
            if not number:
                continue
            facts = out.setdefault(
                number,
                {"promulgated": set(), "effective": set(), "pending": set(), "placeholder": set(), "names": set()},
            )
            name = fields.get("改正法令") or fields.get("対象法令")
            if name:
                facts["names"].add(lt.normalize_title(name))
            if not fields.get("施行日"):
                facts["pending"].add(True)
                # The e-Gov revision id still carries a date: the latest date
                # the Act allows, used as a placeholder until a Cabinet Order
                # fixes the real one. It must never be presented as fixed.
                placeholder = _lawid_date(raw.get("source_url"))
                if placeholder:
                    facts["placeholder"].add(placeholder)
            for key, bucket in (("公布日", "promulgated"), ("施行日", "effective")):
                parsed = lt.parse_date(fields.get(key))
                if parsed:
                    facts[bucket].add(parsed)
        return out

    def comment_deadlines(self, item_ids: Iterable[str]) -> set[date]:
        out = set()
        for item_id in self.closure(item_ids):
            raw = self.raw_by_id[item_id]
            if not str(raw.get("source_name", "")).startswith(lt.EGOV_PUBLIC_COMMENT_PREFIX):
                continue
            out.update(explainer_deadline_dates(raw))
        return out


FINGERPRINT_FIELDS = (
    "title_ja", "raw_summary", "published_at", "source_url", "stage_hint", "comment_deadline", "raw_content_hash",
)


def bill_key(raw: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """(category, session, number) of a House of Representatives bill record."""
    if not str(raw.get("source_name", "")).startswith(lt.DIET_PREFIX):
        return None
    fields = lt.diet_fields(raw.get("raw_summary"))
    key = (fields.get("種別", ""), fields.get("提出回次", ""), fields.get("番号", ""))
    return key if all(key) else None


def lawid_parts(url: Any) -> tuple[str, str] | None:
    """('335M50000100012', '335M50000100012_20261001_508M60000100121') from an e-Gov record URL."""
    if not isinstance(url, str):
        return None
    query = parse_qs(urlsplit(url).query)
    rid = (query.get("lawid") or [""])[0]
    match = re.fullmatch(r"([0-9A-Za-z]+)_(\d{8})_([0-9A-Za-z]+)", rid)
    if match:
        return match.group(1), rid
    return None


def _lawid_date(url: Any) -> date | None:
    match = re.search(r"lawid=[0-9A-Za-z]+_(\d{8})_", url if isinstance(url, str) else "")
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def publish_policy(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """``PUBLISH_POLICY`` with any per-category override from ``EXPLAINER_PUBLISH_POLICY``.

    An unknown category or review state in the override raises, so a typo in
    the repository variable stops the run instead of silently publishing.
    """
    import os

    policy = dict(PUBLISH_POLICY)
    raw = (env if env is not None else os.environ).get(POLICY_ENV, "").strip()
    for part in filter(None, (p.strip() for p in raw.split(","))):
        category, sep, state = part.partition("=")
        if not sep or category.strip() not in CATEGORIES or state.strip() not in REVIEW_STATES[1:]:
            raise ValueError(f"{POLICY_ENV}: invalid entry {part!r}")
        policy[category.strip()] = state.strip()
    return policy


# ------------------------------------------------------------------ validation


@dataclass
class Report:
    dossier_id: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)  # never block; drive the queue and page notices
    notices: list[str] = field(default_factory=list)  # reader-facing English sentences
    current_fingerprint: str = ""
    review: dict[str, str] = field(default_factory=dict)  # effective review state per category

    @property
    def ok(self) -> bool:
        return not self.errors

    def dedupe(self) -> "Report":
        self.errors[:] = list(dict.fromkeys(self.errors))
        self.warnings[:] = list(dict.fromkeys(self.warnings))
        self.notices[:] = list(dict.fromkeys(self.notices))
        return self


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _is_government(url: str) -> bool:
    host = _host(url)
    return any(host.endswith(suffix) for suffix in GOVERNMENT_HOST_SUFFIXES)


def _is_self_regulatory(url: str) -> bool:
    host = _host(url)
    return any(host == h or host.endswith("." + h) for h in SELF_REGULATORY_HOSTS)


def _check_text(value: Any, where: str, limit: int, errors: list[str]) -> str:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{where}: must be a non-empty string")
        return ""
    if len(value) > limit:
        errors.append(f"{where}: longer than {limit} characters")
    if _MARKUP_RE.search(value):
        errors.append(f"{where}: plain text only (no HTML, Markdown links or code fences)")
    return value


def _check_list(value: Any, where: str, errors: list[str], *, required: bool, limit: int, items: int) -> list[str]:
    if value is None and not required:
        return []
    if not isinstance(value, list) or (required and not value):
        errors.append(f"{where}: must be a {'non-empty ' if required else ''}list of strings")
        return []
    if len(value) > items:
        errors.append(f"{where}: more than {items} entries")
    return [_check_text(v, f"{where}[{i}]", limit, errors) for i, v in enumerate(value)]


def _check_source_ids(value: Any, where: str, known: set[str], errors: list[str], *, required: bool) -> None:
    if value is None and not required:
        return
    if not isinstance(value, list) or (required and not value):
        errors.append(f"{where}: must list the supporting official source ids")
        return
    for source_id in value:
        if source_id not in known:
            errors.append(f"{where}: unknown source id {source_id!r}")


def _review_rank(state: Any) -> int:
    return REVIEW_STATES.index(state) if state in REVIEW_STATES else -1


def validate(
    dossier_id: str,
    data: Mapping[str, Any],
    index: OfficialIndex,
    today: date,
    *,
    claimed: Mapping[str, str] | None = None,
) -> Report:
    """Check one explainer. ``claimed`` maps item ids to the published explainer already covering them."""
    report = Report(dossier_id)
    errors, warnings = report.errors, report.warnings
    if "__load_error__" in data:
        errors.append(f"file could not be read as a JSON object ({data['__load_error__']})")
        return report

    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    if data.get("dossier_id") != dossier_id or not DOSSIER_ID_PATTERN.match(dossier_id):
        errors.append("dossier_id must equal the file name and use lowercase letters, digits and hyphens")
    status = data.get("status")
    if status not in STATUSES:
        errors.append(f"status must be one of {', '.join(STATUSES)}")
    if data.get("review_state") not in REVIEW_STATES:
        errors.append(f"review_state must be one of {', '.join(REVIEW_STATES)}")
    _check_review(data, report)

    related = data.get("related_item_ids")
    if not isinstance(related, list) or not related or not all(isinstance(i, str) for i in related):
        errors.append("related_item_ids must be a non-empty list of raw item ids")
        related = []
    unknown = [i for i in related if i not in index.raw_by_id]
    if unknown:
        errors.append(f"related_item_ids not found in data/raw_items.json: {', '.join(sorted(unknown))}")
    if len(set(related)) != len(related):
        errors.append("related_item_ids contains duplicates")
    report.current_fingerprint = index.fingerprint(related)

    verified = strict_iso_date(data.get("verified_at"))
    if verified is None:
        errors.append("verified_at must be a YYYY-MM-DD date")
    elif verified > today:
        errors.append("verified_at is in the future")

    if data.get("source_fingerprint") != report.current_fingerprint:
        warnings.append("official_records_changed")
        report.notices.append(
            "New or changed official records related to this reform have been detected since this explainer "
            "was last verified. Check the timeline below and the original sources."
        )
    if verified:
        stage_now = data.get("current_stage")
        limit = STALE_VERIFICATION_DAYS if stage_now in SETTLED_STAGES else MOVING_STAGE_VERIFICATION_DAYS
        if (today - verified).days > limit:
            warnings.append("verification_old" if stage_now in SETTLED_STAGES else "scheduled_recheck")
    _effective_review(data, report, verified)

    for item_id in index.closure(related):
        owner = (claimed or {}).get(item_id)
        if owner and owner != dossier_id:
            errors.append(f"{item_id} is already covered by explainer {owner} (one reform, one explainer)")

    if status in DECISION_STATUSES or status == "withdrawn":
        _check_text(data.get("review_notes"), "review_notes", 2000, errors)
        return report

    _check_text(data.get("title_en"), "title_en", MAX_TITLE_CHARS, errors)
    quick_take = data.get("quick_take")
    if status == "published" and not isinstance(quick_take, Mapping):
        errors.append("quick_take: published explainers must provide an at-a-glance summary")
    elif quick_take is not None:
        if not isinstance(quick_take, Mapping):
            errors.append("quick_take must be an object")
        else:
            for key in ("what_changed", "who_is_affected", "what_to_do_now"):
                if status == "published" or key in quick_take:
                    _check_text(quick_take.get(key), f"quick_take.{key}", 360, errors)
    instrument_type = data.get("instrument_type")
    if instrument_type not in INSTRUMENT_TYPES:
        errors.append(f"instrument_type must be one of {', '.join(INSTRUMENT_TYPES)}")
        instrument_type = "other"
    stage = data.get("current_stage")
    if stage not in STAGES_BY_TYPE[instrument_type]:
        errors.append(f"current_stage {stage!r} is not a valid stage for {instrument_type}")

    instruments = data.get("instruments")
    if not isinstance(instruments, list) or not instruments:
        errors.append("instruments must list each instrument's number and formal Japanese name")
        instruments = []
    for i, entry in enumerate(instruments):
        where = f"instruments[{i}]"
        if not isinstance(entry, Mapping):
            errors.append(f"{where}: must be an object")
            continue
        number = entry.get("number")
        if not isinstance(number, str) or not INSTRUMENT_NUMBER_PATTERN.match(number):
            errors.append(f"{where}.number must be a Japanese instrument number such as 令和八年法律第三十号")
        _check_text(entry.get("name_ja"), f"{where}.name_ja", 300, errors)
        _check_text(entry.get("name_en"), f"{where}.name_en", 300, errors)

    watch = data.get("watch_pages", [])
    if not isinstance(watch, list):
        errors.append("watch_pages must be a list of {label, url}")
        watch = []
    for i, page in enumerate(watch):
        where = f"watch_pages[{i}]"
        if not isinstance(page, Mapping):
            errors.append(f"{where}: must be an object")
            continue
        _check_text(page.get("label"), f"{where}.label", 200, errors)
        url = safe_http_url(page.get("url"))
        if not url or not (_is_government(url) or _is_self_regulatory(url)):
            errors.append(f"{where}.url must be an official page (*.go.jp, JPX or JSDA)")
    if not watch and data.get("current_stage") not in SETTLED_STAGES and status == "published":
        warnings.append("no_watch_pages")

    sources = data.get("official_sources")
    known: set[str] = set()
    if not isinstance(sources, list) or not sources:
        errors.append("official_sources must be a non-empty list")
        sources = []
    primary = 0
    kinds: dict[str, str] = {}
    for i, source in enumerate(sources):
        where = f"official_sources[{i}]"
        if not isinstance(source, Mapping):
            errors.append(f"{where}: must be an object")
            continue
        source_id = source.get("id")
        if not isinstance(source_id, str) or not SOURCE_ID_PATTERN.match(source_id) or source_id in known:
            errors.append(f"{where}: id must be a unique value like s1")
        else:
            known.add(source_id)
        _check_text(source.get("title"), f"{where}.title", 300, errors)
        _check_text(source.get("publisher"), f"{where}.publisher", 120, errors)
        url = safe_http_url(source.get("url"))
        if not url:
            errors.append(f"{where}.url must be an absolute http(s) URL")
        kind = source.get("kind")
        if kind not in SOURCE_KINDS:
            errors.append(f"{where}.kind must be one of {', '.join(SOURCE_KINDS)}")
        elif kind == "primary":
            if url and not _is_government(url):
                errors.append(
                    f"{where}: a primary source must be a government, Diet, Official Gazette or e-Gov page "
                    "(*.go.jp); cite JPX or JSDA as self_regulatory"
                )
            else:
                primary += 1
        elif kind == "self_regulatory" and url and not _is_self_regulatory(url):
            errors.append(f"{where}: self_regulatory sources are JPX or JSDA pages")
        if isinstance(source_id, str) and isinstance(kind, str):
            kinds[source_id] = kind
        accessed = strict_iso_date(source.get("accessed_at"))
        if accessed is None:
            errors.append(f"{where}.accessed_at must be a YYYY-MM-DD date")
        elif verified and accessed > verified:
            errors.append(f"{where}.accessed_at is after verified_at")
    if sources and not primary and instrument_type != "guideline":
        errors.append("at least one primary government source (*.go.jp) is required")
    if sources and instrument_type == "guideline" and not any(k in ("primary", "self_regulatory") for k in kinds.values()):
        errors.append("at least one primary or self_regulatory source is required")

    for key in SECTION_KEYS:
        section = data.get(key)
        if not isinstance(section, Mapping):
            errors.append(f"{key}: must be an object with paragraphs and source_ids")
            continue
        _check_list(section.get("paragraphs"), f"{key}.paragraphs", errors, required=True,
                    limit=MAX_PARAGRAPH_CHARS, items=MAX_PARAGRAPHS)
        _check_source_ids(section.get("source_ids"), f"{key}.source_ids", known, errors, required=True)
    business = data.get("business_impact")
    if isinstance(business, Mapping):
        _check_list(business.get("checklist"), "business_impact.checklist", errors, required=False,
                    limit=MAX_LIST_ITEM_CHARS, items=MAX_LIST_ITEMS)

    next_steps = data.get("next_steps")
    if not isinstance(next_steps, Mapping):
        errors.append("next_steps must be an object with confirmed, expected and uncertainties")
        next_steps = {}
    confirmed = next_steps.get("confirmed")
    if not isinstance(confirmed, list):
        errors.append("next_steps.confirmed must be a list (it may be empty)")
        confirmed = []
    for i, step in enumerate(confirmed):
        where = f"next_steps.confirmed[{i}]"
        if not isinstance(step, Mapping):
            errors.append(f"{where}: must be an object")
            continue
        _check_text(step.get("text"), f"{where}.text", MAX_LIST_ITEM_CHARS, errors)
        _check_source_ids(step.get("source_ids"), f"{where}.source_ids", known, errors, required=True)
        if step.get("date") is not None and strict_iso_date(step.get("date")) is None:
            errors.append(f"{where}.date must be YYYY-MM-DD when present")
    _check_list(next_steps.get("expected"), "next_steps.expected", errors, required=False,
                limit=MAX_LIST_ITEM_CHARS, items=MAX_LIST_ITEMS)
    _check_list(next_steps.get("uncertainties"), "next_steps.uncertainties", errors, required=True,
                limit=MAX_LIST_ITEM_CHARS, items=MAX_LIST_ITEMS)

    key_dates = data.get("key_dates")
    if not isinstance(key_dates, list):
        errors.append("key_dates must be a list")
        key_dates = []
    parsed_dates: list[tuple[str, date, str]] = []
    case_page_deadlines: set[date] = set()
    for i, entry in enumerate(key_dates):
        where = f"key_dates[{i}]"
        if not isinstance(entry, Mapping):
            errors.append(f"{where}: must be an object")
            continue
        kind = entry.get("kind")
        if kind not in KEY_DATE_KINDS:
            errors.append(f"{where}.kind must be one of {', '.join(KEY_DATE_KINDS)}")
        when = strict_iso_date(entry.get("date"))
        if when is None:
            errors.append(f"{where}.date must be YYYY-MM-DD")
            continue
        _check_text(entry.get("label"), f"{where}.label", 200, errors)
        _check_source_ids(entry.get("source_ids"), f"{where}.source_ids", known, errors, required=True)
        number = entry.get("instrument_number") if isinstance(entry.get("instrument_number"), str) else ""
        if kind in LEGAL_FACT_DATE_KINDS and not any(
            kinds.get(i) == "primary" for i in entry.get("source_ids") or [] if isinstance(i, str)
        ):
            errors.append(f"{where}: a {kind} date must cite a primary government source")
        # A comment deadline is fixed when the consultation opens, so an open
        # consultation legitimately states one after verified_at.
        if kind in ("bill_submitted", "passed_house_of_representatives", "passed_house_of_councillors",
                    "enacted", "promulgated", "comment_opened",
                    "comment_results_published") and verified and when > verified:
            errors.append(f"{where}: a past-event date ({kind}) cannot be after verified_at")
        parsed_dates.append((str(kind), when, number))
        if "case_page_check" in entry:
            checked = _case_page_check(entry, where, kind, when, sources, verified, errors)
            if checked:
                case_page_deadlines.add(checked)

    _consistency(report, stage, related, parsed_dates, index, today, verified, case_page_deadlines)
    _freshness(report, data, stage, parsed_dates, today, verified)
    recorded = index.instruments(related)
    for entry in instruments:
        if not isinstance(entry, Mapping) or not isinstance(entry.get("number"), str):
            continue
        facts = recorded.get(entry["number"])
        if facts is None:
            warnings.append(f"instrument_not_in_records:{entry['number']}")
        elif facts["names"] and lt.normalize_title(entry.get("name_ja")) not in facts["names"]:
            errors.append(f"instruments: name of {entry['number']} differs from e-Gov Law Search")
    return report.dedupe()


CASE_PAGE_HOST = "public-comment.e-gov.go.jp"


def _case_page_check(
    entry: Mapping[str, Any],
    where: str,
    kind: Any,
    when: date,
    sources: Sequence[Any],
    verified: date | None,
    errors: list[str],
) -> date | None:
    """A comment deadline read on the e-Gov case page, with its source and check date recorded.

    Returns the deadline when the record is complete; otherwise adds an error and returns None,
    so an unrecorded difference from the ingested records still fails as before.
    """
    check = entry.get("case_page_check")
    if not isinstance(check, Mapping):
        errors.append(f"{where}.case_page_check must be an object with source_id and checked_on")
        return None
    if kind != "comment_deadline":
        errors.append(f"{where}.case_page_check is only allowed on a comment_deadline date")
        return None
    source_id = check.get("source_id")
    checked_on = strict_iso_date(check.get("checked_on"))
    if not isinstance(source_id, str) or source_id not in (entry.get("source_ids") or []):
        errors.append(f"{where}.case_page_check.source_id must be one of this date's source_ids")
        return None
    source = next((s for s in sources if isinstance(s, Mapping) and s.get("id") == source_id), None)
    if source is None:
        errors.append(f"{where}.case_page_check.source_id {source_id} is not an official source")
        return None
    if source.get("kind") != "primary" or urlsplit(str(source.get("url") or "")).hostname != CASE_PAGE_HOST:
        errors.append(f"{where}.case_page_check must cite a primary e-Gov public comment case page")
        return None
    if checked_on is None:
        errors.append(f"{where}.case_page_check.checked_on must be a YYYY-MM-DD date")
        return None
    if verified is not None and checked_on > verified:
        errors.append(f"{where}.case_page_check.checked_on is after verified_at")
        return None
    if strict_iso_date(source.get("accessed_at")) != checked_on:
        errors.append(f"{where}.case_page_check.checked_on must equal the accessed_at of {source_id}")
        return None
    return when


def _consistency(
    report: Report,
    stage: Any,
    related: Sequence[str],
    key_dates: Sequence[tuple[str, date, str]],
    index: OfficialIndex,
    today: date,
    verified: date | None,
    case_page_deadlines: set[date] = frozenset(),
) -> None:
    """Contradictions with the official records are errors; dates overtaken since verification are warnings."""
    errors, warnings = report.errors, report.warnings
    instruments = index.instruments(related)
    statuses = index.diet_statuses(related)
    deadlines = index.comment_deadlines(related)
    statute_promulgated = any(lt.is_statute(n) and f["promulgated"] for n, f in instruments.items())
    any_promulgated = any(f["promulgated"] for f in instruments.values())

    for kind, when, number in key_dates:
        facts = instruments.get(number)
        if kind == "promulgated" and facts and facts["promulgated"] and when not in facts["promulgated"]:
            shown = ", ".join(sorted(d.isoformat() for d in facts["promulgated"]))
            errors.append(f"promulgation date {when} for {number} differs from e-Gov Law Search ({shown})")
        if kind == "comment_deadline" and deadlines and when not in deadlines:
            shown = ", ".join(sorted(d.isoformat() for d in deadlines))
            if when in case_page_deadlines:
                # The ingested RSS record can lag the case page. A deadline read on the e-Gov
                # case page, with its source and check date recorded, takes precedence; the
                # difference stays visible as a warning for the next reviewer.
                warnings.append(f"comment_deadline_differs_from_records_case_page_checked:{when.isoformat()}")
            else:
                errors.append(f"comment deadline {when} differs from the e-Gov public comment record ({shown})")
        if number and not facts and kind in ("promulgated", "effective", "partially_effective"):
            warnings.append(f"instrument_not_in_records:{number}")
        if (
            kind in ("effective", "partially_effective")
            and facts
            and when in facts["placeholder"]
            and when not in facts["effective"]
        ):
            errors.append(
                f"{when} for {number} is e-Gov's placeholder (the latest date the Act allows, pending a Cabinet "
                "Order), not a fixed effective date; describe it as an outer limit under uncertainties"
            )

    if stage in PRE_ENACTMENT and ("成立" in statuses or statute_promulgated):
        errors.append(f"stage {stage} contradicts the official records (the bill is enacted or promulgated)")
    if stage in ENDED_BILL and ("成立" in statuses or statute_promulgated):
        errors.append(f"stage {stage} contradicts the official records (the bill is enacted or promulgated)")
    if stage in PRE_PROMULGATION and any_promulgated:
        errors.append(f"stage {stage} contradicts e-Gov Law Search, which records a promulgation")
    if stage == "enacted" and any_promulgated:
        warnings.append("stage_overtaken:promulgated")
        report.notices.append("e-Gov Law Search now records the promulgation of this reform.")

    future_effective = sorted(
        {when for kind, when, _ in key_dates if kind in ("effective", "partially_effective") and when > today}
        | {d for facts in instruments.values() for d in facts["effective"] if d > today}
    )
    pending = any(facts["pending"] for facts in instruments.values())
    if stage == "in_force" and future_effective:
        errors.append(f"stage in_force but an effective date is still ahead ({future_effective[0]})")
    elif stage == "in_force" and pending:
        errors.append("stage in_force but e-Gov Law Search lists a provision whose effective date is not yet fixed")
    stated_effective = sorted(when for kind, when, _ in key_dates if kind in ("effective", "partially_effective"))
    passed = [d for d in stated_effective if d <= today]
    # A partially effective reform can legitimately remain in that stage after
    # its first commencement (for example, treaty-dependent remaining duties).
    # Do not keep re-queuing it merely because the *already reviewed* partial
    # effective date is in the past. Only flag a date that passed after review.
    overtaken = (stage == "promulgated" and passed) or (
        stage in ("partially_in_force", "published")
        and passed and not future_effective and not pending
        and (verified is None or any(d > verified for d in passed))
    )
    if overtaken:
        warnings.append("stage_overtaken:effective_date_passed")
        report.notices.append(
            f"An effective date listed below ({passed[-1].isoformat()}) has passed since this explainer "
            "was last verified; the current stage may have advanced."
        )
    concluded = sorted(statuses & DIET_CONCLUDED_STATUSES)
    if stage in PRE_ENACTMENT and concluded and "成立" not in statuses:
        # 未了 and 撤回 end the bill. 本院議了 and 参議院議了 only say that one
        # House has finished with it (passed and sent on, or rejected), so the
        # record alone never decides the stage: a person checks the Diet record.
        warnings.append("stage_overtaken:diet_concluded")
        whole = [s for s in concluded if s in DIET_BILL_ENDED_STATUSES]
        house = [s for s in concluded if s not in DIET_BILL_ENDED_STATUSES]
        if whole:
            report.notices.append(
                "The Diet's bill records show that a related bill was not concluded or was withdrawn ("
                + ", ".join(whole) + "), which the stage shown here does not reflect. Check the Diet record."
            )
        if house:
            report.notices.append(
                "The Diet's bill records show that one House has finished its proceedings on a related bill ("
                + ", ".join(house) + "). This alone does not show whether the bill was passed, rejected or "
                "dropped overall; check the Diet record. The stage shown here may be out of date."
            )
    if stage == "public_comment_open":
        closing = sorted(d for k, d, _ in key_dates if k == "comment_deadline") or sorted(deadlines)
        if closing and closing[-1] < today:
            warnings.append("stage_overtaken:comment_closed")
            report.notices.append(
                f"The public comment period closed on {closing[-1].isoformat()}, after this explainer was verified."
            )


_DEADLINE_WORDS = re.compile(r"\b(deadline|closes?|due|must be received)\b|締切|期限|必着|截止", re.I)
_EN_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December")
_WAREKI_REIWA = 2018  # 令和元年 = 2019


def english_date(when: date) -> str:
    """The house style for dates in English prose, e.g. 18 November 2026."""
    return f"{when.day} {_EN_MONTHS[when.month - 1]} {when.year}"


def date_forms(when: date) -> list[str]:
    """Ways the same calendar date is written in EN, JA and ZH text (after NFKC normalisation)."""
    month = _EN_MONTHS[when.month - 1]
    reiwa = when.year - _WAREKI_REIWA
    return [
        english_date(when), f"{month} {when.day}, {when.year}", f"{when.day} {month[:3]} {when.year}",
        f"{month[:3]} {when.day}, {when.year}", when.isoformat(), f"{when.year}/{when.month}/{when.day}",
        f"{when.year}/{when.month:02d}/{when.day:02d}", f"{when.year}年{when.month}月{when.day}日",
        f"令和{reiwa}年{when.month}月{when.day}日", f"令和{_KANJI_NUMBERS.get(reiwa, reiwa)}年{when.month}月{when.day}日",
    ]


_KANJI_NUMBERS = {1: "元", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}


def date_mentioned(text: str, when: date, *, allow_without_year: bool = False) -> bool:
    """True when ``text`` states ``when`` in any recognised EN/JA/ZH form (full-width digits included)."""
    import unicodedata

    norm = unicodedata.normalize("NFKC", text or "")
    if any(form in norm for form in date_forms(when)):
        return True
    if allow_without_year:
        # 「11月18日」 in a Japanese or Chinese sentence, not preceded by a different year.
        for m in re.finditer(rf"(?<!\d){when.month}月{when.day}日", norm):
            before = norm[max(0, m.start() - 6):m.start()]
            if not re.search(r"\d{4}年$|令和.{1,2}年$", before):
                return True
    return False


def deadline_dates(data: Mapping[str, Any], key_dates: Sequence[tuple[str, date, str]] = ()) -> set[date]:
    """Comment or submission deadlines this explainer states, from structured dates and their labels."""
    deadlines = {when for kind, when, _ in key_dates if kind == "comment_deadline"}
    labelled = [(e.get("kind"), e.get("date"), e.get("label")) for e in data.get("key_dates") or []
                if isinstance(e, Mapping)]
    steps = (data.get("next_steps") or {}).get("confirmed") if isinstance(data.get("next_steps"), Mapping) else []
    labelled += [(None, e.get("date"), e.get("text")) for e in steps or [] if isinstance(e, Mapping)]
    for kind, raw, text in labelled:
        when = strict_iso_date(raw)
        if when and (kind == "comment_deadline" or (isinstance(text, str) and _DEADLINE_WORDS.search(text))):
            deadlines.add(when)
    return deadlines


def passed_deadline_in(text: str, deadlines: Iterable[date], today: date, verified: date | None,
                       *, allow_without_year: bool = False) -> date | None:
    """The latest deadline written in ``text`` that has passed since verification, if any."""
    for when in sorted(deadlines, reverse=True):
        if when < today and (verified is None or when >= verified) and date_mentioned(
                text, when, allow_without_year=allow_without_year):
            return when
    return None


# Legal states a dated correction can assert, and the stages consistent with each.
# Order matters only for reporting. Patterns are matched on the EN, JA and ZH notes.
CORRECTION_STATES = (
    ("in_force", re.compile(r"\b(took effect|in force|came into force|commenced)\b|施行され|施行済|已施行|生效", re.I),
     frozenset({"partially_in_force", "in_force", "in_effect"})),
    ("promulgated", re.compile(r"\bpromulgated\b|公布|颁布", re.I),
     frozenset({"promulgated", "partially_in_force", "in_force", "published", "in_effect"})),
    ("enacted", re.compile(r"\b(enacted|passed)\b|成立|可決|通过", re.I),
     frozenset({"enacted", "promulgated", "partially_in_force", "in_force"})),
    ("rejected", re.compile(r"\brejected\b|否決|否决", re.I), frozenset({"rejected", "not_adopted"})),
    ("withdrawn", re.compile(r"\bwithdrawn\b|撤回", re.I), frozenset({"withdrawn"})),
    ("lapsed", re.compile(r"\b(lapsed|not concluded)\b|審議未了|廃案|未审结", re.I), frozenset({"lapsed"})),
    ("comment_closed", re.compile(r"\b(closed|ended)\b|終了|结束", re.I),
     frozenset(STAGES_BY_TYPE["other"]) - {"public_comment_open"}),
)
# Words that say the stated state belongs to some other instrument (another Act, a separate order).
_OTHER_INSTRUMENT = re.compile(r"\b(separate|another|other)\b|別の|別法|另一|另含|另外", re.I)
# Body wording that a promulgated or in-force correction contradicts.
_PRE_ENACTMENT_WORDING = re.compile(
    r"not yet (?:enacted|promulgated|adopted)|remains? (?:a bill|open)|still a bill|has not become law|"
    r"proposals?,? not (?:yet )?enacted|are proposals|comments? (?:are|is) due|consultation remains open",
    re.I)


def correction_states(entry: Mapping[str, Any]) -> dict[str, set[str]]:
    """Legal states asserted by each language of a correction note."""
    out: dict[str, set[str]] = {}
    for lang in ("en", "ja", "zh-Hans"):
        text = str(entry.get(lang) or "")
        out[lang] = {name for name, pattern, _ in CORRECTION_STATES if pattern.search(text)}
    return out


def correction_conflicts(entry: Mapping[str, Any], stage: Any, quick_take_text: str) -> tuple[list[str], list[str]]:
    """(conflicts, review) for one correction against the article's stage and summary.

    A conflict is a state the note asserts that the stage cannot have. Anything
    the rules cannot decide (several states, a state of another instrument, the
    languages disagreeing) goes to ``review`` for a person, never to a pass.
    """
    states = correction_states(entry)
    en = states["en"]
    allowed = {name: ok for name, _, ok in CORRECTION_STATES}
    review: list[str] = []
    for lang in ("ja", "zh-Hans"):
        # In Chinese 公布 also means "published", so it cannot show a promulgation by itself.
        local = states[lang] - ({"promulgated"} if lang == "zh-Hans" else set())
        theirs = en - ({"promulgated"} if lang == "zh-Hans" else set())
        if entry.get(lang) and local != theirs:
            review.append("languages_disagree")
            break
    if _OTHER_INSTRUMENT.search(str(entry.get("en") or "")) or len(en - {"comment_closed"}) > 1:
        # Several states, or a state of another instrument: settled only when the
        # stage already fits one of them; otherwise a person decides.
        if not any(stage in allowed[name] for name in en):
            review.append("mixed_or_other_instrument")
        return [], review
    conflicts = sorted(name for name in en if stage not in allowed[name])
    if en & {"promulgated", "in_force", "enacted"} and _PRE_ENACTMENT_WORDING.search(quick_take_text):
        conflicts.append("summary_wording")
    return conflicts, review


def _freshness(
    report: Report,
    data: Mapping[str, Any],
    stage: Any,
    key_dates: Sequence[tuple[str, date, str]],
    today: date,
    verified: date | None,
) -> None:
    """Warnings for summary text that time has overtaken. Never errors: a person decides the correction."""
    quick_take = data.get("quick_take") if isinstance(data.get("quick_take"), Mapping) else {}
    summary = " ".join(str(v) for v in quick_take.values() if isinstance(v, str))
    passed = passed_deadline_in(summary, deadline_dates(data, key_dates), today, verified)
    if passed:
        report.warnings.append("quick_take_deadline_passed")
        if "stage_overtaken:comment_closed" not in report.warnings:
            report.notices.append(
                f"The comment deadline given in the summary ({passed.isoformat()}) has passed since this "
                "explainer was last verified."
            )
    dossier_id = str(data.get("dossier_id"))
    body = json.dumps({k: data.get(k) for k in ("quick_take", "background", "history", "next_steps",
                                                  "business_impact", "key_dates")}, ensure_ascii=False)
    # A dated correction retires when the article is re-verified. The new body
    # must then carry the corrected facts; otherwise the page silently loses them.
    for old_verified, entry in retired_corrections(dossier_id, data):
        missing = [d for d in correction_dates(entry["en"]) if not date_mentioned(body, d)]
        if missing:
            report.warnings.append(f"correction_not_in_body:{old_verified}")
        conflicts, review = correction_conflicts(entry, stage, summary)
        for name in conflicts:
            report.warnings.append(f"correction_state_conflict:{name}")
        if review:
            report.warnings.append("correction_needs_human_review")
    # An active correction is shown above an older body. Say which legal state
    # the body still lacks, so the update slot can fix it rather than re-date it.
    active = correction(dossier_id, data)
    if active:
        conflicts, review = correction_conflicts(active, stage, summary)
        for name in conflicts:
            report.warnings.append(f"correction_state_conflict:{name}")
        if review:
            report.warnings.append("correction_needs_human_review")
    if stage == "promulgated" and not any(kind in ("effective", "partially_effective") for kind, _, _ in key_dates):
        # Promulgated, commencement left to a Cabinet Order: whether that order is made, and whether its
        # date has arrived, are separate facts the explainer has not stated.
        report.warnings.append("commencement_unconfirmed")


def stage_display_key(data: Mapping[str, Any]) -> str:
    """The stage label key for pages. Promulgated without a stated effective date is not called 'not in force'."""
    stage = str(data.get("current_stage"))
    if stage == "promulgated" and not any(
        isinstance(k, Mapping) and k.get("kind") in ("effective", "partially_effective")
        for k in data.get("key_dates") or []
    ):
        return "promulgated_commencement_unconfirmed"
    return stage

def _check_review(data: Mapping[str, Any], report: Report) -> None:
    section_review = data.get("section_review", {})
    if not isinstance(section_review, Mapping):
        report.errors.append("section_review must be an object keyed by category")
        return
    for category, state in section_review.items():
        if category not in CATEGORIES or state not in REVIEW_STATES:
            report.errors.append(f"section_review.{category}: unknown category or review state {state!r}")
    states = [data.get("review_state"), *section_review.values()]
    if "human_reviewed" in states:
        review = data.get("human_review")
        if not isinstance(review, Mapping):
            report.errors.append("human_reviewed requires a human_review object with reviewer and reviewed_at")
            return
        _check_text(review.get("reviewer"), "human_review.reviewer", 80, report.errors)
        if strict_iso_date(review.get("reviewed_at")) is None:
            report.errors.append("human_review.reviewed_at must be a YYYY-MM-DD date")


def _effective_review(data: Mapping[str, Any], report: Report, verified: date | None) -> None:
    """Effective review state per category.

    A human review counts only while it is at least as recent as the last
    verification: rewriting or re-verifying the explainer moves
    ``verified_at`` forward and sends it back for review.
    """
    base = data.get("review_state") if data.get("review_state") in REVIEW_STATES else "unreviewed"
    section_review = data.get("section_review") if isinstance(data.get("section_review"), Mapping) else {}
    review = data.get("human_review") if isinstance(data.get("human_review"), Mapping) else {}
    reviewed_at = strict_iso_date(review.get("reviewed_at"))
    current = bool(reviewed_at and verified and reviewed_at >= verified)
    for category in CATEGORIES:
        state = section_review.get(category, base)
        state = state if state in REVIEW_STATES else "unreviewed"
        if state == "human_reviewed" and not current:
            state = "ai_checked"
            if "human_review_outdated" not in report.warnings:
                report.warnings.append("human_review_outdated")
        report.review[category] = state


def visible_categories(report: Report, policy: Mapping[str, str] | None = None) -> set[str]:
    policy = policy or publish_policy()
    return {
        category
        for category in CATEGORIES
        if _review_rank(report.review.get(category)) >= _review_rank(policy.get(category, "human_reviewed"))
    }


def publishable(data: Mapping[str, Any], report: Report, policy: Mapping[str, str] | None = None) -> bool:
    """Shown at all only when valid, published, and its facts meet the policy."""
    return report.ok and data.get("status") == "published" and "facts" in visible_categories(report, policy)


def awaiting_review(data: Mapping[str, Any], report: Report, policy: Mapping[str, str] | None = None) -> list[str]:
    """Categories of a valid published explainer held back by the review policy."""
    if not report.ok or data.get("status") != "published":
        return []
    return [c for c in CATEGORIES if c not in visible_categories(report, policy)]


@dataclass
class Published:
    dossier_id: str
    data: Mapping[str, Any]
    report: Report
    visible: frozenset[str] = frozenset(CATEGORIES)


def validate_all(
    explainers: Mapping[str, Mapping[str, Any]],
    index: OfficialIndex,
    today: date,
    case_files: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Report]:
    """Validate every explainer; an item may be covered by one non-decision explainer only.

    With ``case_files`` (``data/explainer_state``), a dossier created after case
    files existed is also held to its publication gate: its critical legal facts
    must be confirmed from official sources (``explainer_state.publication_gate``).
    The gate only adds errors; it can never make an explainer publishable.
    """
    claimed: dict[str, str] = {}
    for dossier_id in sorted(explainers):
        data = explainers[dossier_id]
        if data.get("status") in ("draft", "published") and isinstance(data.get("related_item_ids"), list):
            for item_id in index.closure(i for i in data["related_item_ids"] if isinstance(i, str)):
                claimed.setdefault(item_id, dossier_id)
    reports = {
        dossier_id: validate(dossier_id, explainers[dossier_id], index, today, claimed=claimed)
        for dossier_id in sorted(explainers)
    }
    if case_files is not None:
        import explainer_state  # local import: explainer_state imports this module

        for dossier_id, report in reports.items():
            report.errors.extend(
                explainer_state.publication_gate(dossier_id, explainers[dossier_id], case_files.get(dossier_id))
            )
    return reports


def published_by_item(
    explainers: Mapping[str, Mapping[str, Any]],
    index: OfficialIndex,
    today: date,
    policy: Mapping[str, str] | None = None,
    case_files: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[dict[str, Published], dict[str, Report]]:
    """Item id -> publishable explainer, plus every validation report.

    An explainer is mapped to its records' closure, so a record the timeline
    later links to the same instrument shows it too -- together with the
    "official records changed" notice until the explainer is re-verified.
    """
    policy = policy or publish_policy()
    reports = validate_all(explainers, index, today, case_files)
    by_item: dict[str, Published] = {}
    for dossier_id, report in reports.items():
        data = explainers[dossier_id]
        if publishable(data, report, policy):
            entry = Published(dossier_id, data, report, frozenset(visible_categories(report, policy)))
            # Shown on every record the fingerprint covers: the listed records
            # plus those the conservative timeline links to the same instrument.
            for item_id in index.closure(data["related_item_ids"]):
                by_item[item_id] = entry
    return by_item, reports


# ------------------------------------------------------------------ queue


def _published_items(path: Path) -> dict[str, Mapping[str, Any]]:
    if not path.exists():
        return {}
    data = load_json(path)
    return {i["id"]: i for i in data if isinstance(i, Mapping) and isinstance(i.get("id"), str)}


def has_revision(index: OfficialIndex, seed: str) -> bool:
    """A fetch opportunity only. A revision URL never certifies evidence."""
    return any(lawid_parts((index.raw_by_id.get(key) or {}).get("source_url"))
               for key in index.closure([seed]) or [seed])


def candidate_window(ranked, index):
    """Keep the original ranking and supplement only with direct revision records."""
    window = ranked[:QUEUE_NEW_LIMIT]
    count = sum(has_revision(index, row["suggested_seed_item_id"]) for row in window)
    for row in ranked[QUEUE_NEW_LIMIT:]:
        if count >= QUEUE_REVISION_TARGET or len(window) >= QUEUE_NEW_LIMIT + QUEUE_EXTRA_LIMIT:
            break
        if has_revision(index, row["suggested_seed_item_id"]):
            window.append(row)
            count += 1
    return window


def build_queue(
    index: OfficialIndex,
    published: Mapping[str, Mapping[str, Any]],
    explainers: Mapping[str, Mapping[str, Any]],
    today: date,
    previous: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic list of reforms to explain or re-verify. No API calls.

    Update entries come from explainers whose official records changed, whose
    stated stage was overtaken by a listed date, whose verification is old, or
    which now contradict the records. New entries are timeline dossiers with
    published members in a monitored area, not yet covered by any explainer or
    recorded decision. A queue id keeps its ``first_queued_on`` across runs.
    """
    policy = publish_policy()
    reports = validate_all(explainers, index, today)
    previous_first = {
        e.get("queue_id"): e.get("first_queued_on")
        for e in (previous or {}).get("entries", [])
        if isinstance(e, Mapping)
    }
    entries: list[dict[str, Any]] = []

    covered: set[str] = set()
    for dossier_id, data in sorted(explainers.items()):
        related = [i for i in data.get("related_item_ids") or [] if isinstance(i, str)]
        report = reports[dossier_id]
        closure = index.closure(related)
        if data.get("status") != "withdrawn":
            covered.update(closure)
        reasons = []
        if report.errors and data.get("status") in ("published", "draft"):
            reasons.append("validation_errors")
        reasons += [w for w in report.warnings
                    if w in ("official_records_changed", "quick_take_deadline_passed", "commencement_unconfirmed",
                             "correction_needs_human_review")
                    or w.startswith(("stage_overtaken", "correction_not_in_body:", "correction_state_conflict:"))]
        for reason in ("verification_old", "scheduled_recheck"):
            if reason in report.warnings and data.get("status") in ("published", "draft"):
                reasons.append(reason)
        held = awaiting_review(data, report, policy)
        if held:
            reasons.append("awaiting_review:" + "+".join(held))
        if data.get("status") in DECISION_STATUSES and "official_records_changed" not in reasons:
            continue
        if not reasons or data.get("status") == "withdrawn":
            continue
        priority = 0
        priority += 60 if "validation_errors" in reasons else 0
        priority += 40 if "official_records_changed" in reasons else 0
        priority += 30 if any(r.startswith("stage_overtaken") for r in reasons) else 0
        priority += 30 if any(r.startswith(("correction_not_in_body:", "correction_state_conflict:"))
                              for r in reasons) else 0
        priority += 10 if "quick_take_deadline_passed" in reasons else 0
        priority += 5 if "verification_old" in reasons else 0
        priority += 20 if "scheduled_recheck" in reasons else 0
        priority += 10 if held else 0
        new_records = sorted(set(closure) - set(related))
        entries.append(
            {
                "queue_id": f"explainer:{dossier_id}",
                "kind": "update",
                "explainer_id": dossier_id,
                "explainer_status": data.get("status"),
                "priority": priority,
                "reasons": sorted(set(reasons)),
                "errors": report.errors[:10],
                "review": dict(report.review),
                "verified_at": data.get("verified_at"),
                "watch_pages": [
                    p.get("url") for p in data.get("watch_pages") or [] if isinstance(p, Mapping) and p.get("url")
                ],
                "record_count": len(closure),
                "item_ids": closure[:QUEUE_ITEM_IDS_SHOWN],
                "new_related_item_ids": new_records[:QUEUE_ITEM_IDS_SHOWN],
                "current_fingerprint": report.current_fingerprint,
            }
        )

    candidates = []
    seen_dossiers: set[int] = set()
    for item_id, dossier in index.timeline.items():
        if id(dossier) in seen_dossiers:
            continue
        seen_dossiers.add(id(dossier))
        members = [m for m in dossier.member_ids if m in published]
        if not members or set(dossier.member_ids) & covered:
            continue
        areas = sorted({str(published[m].get("area", "")) for m in members})
        if not set(areas) & set(PRIORITY_AREAS):
            continue
        kinds = set()
        for m in dossier.member_ids:
            source = str(index.raw_by_id[m].get("source_name", ""))
            kinds.add(
                "bill" if source.startswith(lt.DIET_PREFIX)
                else "comment" if source.startswith(lt.EGOV_PUBLIC_COMMENT_PREFIX)
                else "instrument"
            )
        statute = dossier.key.startswith("bill:") or lt.is_statute(dossier.key.partition(":")[2])
        reasons = []
        if "bill" in kinds:
            reasons.append("diet_bill")
        if "comment" in kinds:
            reasons.append("public_comment_on_draft")
        if "instrument" in kinds:
            reasons.append("statute_promulgated" if statute else "instrument_promulgated")
        if dossier.cross_source:
            reasons.append("linked_across_sources")
        newest = max((str(index.raw_by_id[m].get("first_seen_at") or "") for m in dossier.member_ids), default="")
        promulgated = [e.when for e in dossier.events if e.rank == 2 and e.when]
        newest_date = lt.parse_date(newest)
        # An instrument promulgated long before its newest record is an older
        # reform reaching a later effective date: worth a note, not first in line.
        older = bool(promulgated and newest_date and (newest_date - min(promulgated)).days > 365)
        if older:
            reasons.append("older_instrument_taking_effect")
        priority = (
            20 * statute
            + 10 * dossier.cross_source
            + 10 * ("comment" in kinds and dossier.next_step != "")
            + 5 * any(published[m].get("impact_level") == "Medium" for m in members)
            - 20 * older
        )
        first_member = min(members)
        candidates.append(
            (
                priority,
                newest,
                dossier.key,
                {
                    "queue_id": dossier.key,
                    "kind": "new",
                    "explainer_id": None,
                    "priority": priority,
                    "reasons": reasons,
                    "record_count": len(index.closure(dossier.member_ids)),
                    "item_ids": index.closure(dossier.member_ids)[:QUEUE_ITEM_IDS_SHOWN],
                    "areas": areas,
                    "title_ja": lt._text(index.raw_by_id[first_member].get("title_ja")),
                    "stage": published[first_member].get("stage"),
                    "newest_record_first_seen": newest or None,
                    "suggested_seed_item_id": first_member,
                },
            )
        )
    candidates.sort(key=lambda c: c[2])  # stable tie-break, then newest first, then priority
    candidates.sort(key=lambda c: c[1], reverse=True)
    candidates.sort(key=lambda c: c[0], reverse=True)
    entries += candidate_window([c[3] for c in candidates], index)

    for entry in entries:
        entry["first_queued_on"] = previous_first.get(entry["queue_id"]) or today.isoformat()
    # Preserve the priority/newest/id ordering of new candidates above.
    # Sorting by raw queue ID here previously discarded the recency tie-break.
    entries.sort(key=lambda e: (-e["priority"], e["kind"] != "update",
                                e["queue_id"] if e["kind"] == "update" else ""))
    return {
        "schema_version": SCHEMA_VERSION,
        "note": (
            "Generated by scripts/explainers.py queue --build. Reforms to explain or re-verify; "
            "nothing here is published. See operations/EXPLAINER_OPERATIONS.md."
        ),
        "entries": entries,
    }


# ------------------------------------------------------------------ context / scaffold


def _law_ids(url: Any) -> list[str]:
    """e-Gov law ids in an elaws URL (target law and amending instrument), for the Law API."""
    match = re.search(r"lawid=([0-9A-Za-z_]+)", url if isinstance(url, str) else "")
    if not match:
        return []
    parts = match.group(1).split("_")
    return [p for p in (parts[0], parts[-1] if len(parts) == 3 else "") if p]


def context(index: OfficialIndex, item_or_dossier: str, explainers: Mapping[str, Mapping[str, Any]]) -> dict:
    """Everything the official records say about one reform, for the writer."""
    if item_or_dossier in explainers:
        existing = explainers[item_or_dossier]
        seed = [i for i in existing.get("related_item_ids") or [] if isinstance(i, str)]
    else:
        existing = None
        seed = [item_or_dossier]
        for dossier_id, data in explainers.items():
            if item_or_dossier in (data.get("related_item_ids") or []):
                existing = data
    closure = index.closure(seed)
    if not closure:
        raise SystemExit(f"unknown item or explainer: {item_or_dossier}")
    records = []
    api = set()
    for item_id in closure:
        raw = index.raw_by_id[item_id]
        records.append(
            {
                "id": item_id,
                "source_name": raw.get("source_name"),
                "title_ja": raw.get("title_ja"),
                "published_at": raw.get("published_at"),
                "first_seen_at": raw.get("first_seen_at"),
                "stage_hint": raw.get("stage_hint"),
                "source_url": raw.get("source_url"),
                "raw_summary": raw.get("raw_summary"),
            }
        )
        for law_id in _law_ids(raw.get("source_url")):
            api.add(f"https://laws.e-gov.go.jp/api/2/law_revisions/{law_id}")
    timelines = []
    seen: set[int] = set()
    for item_id in closure:
        dossier = index.timeline.get(item_id)
        if dossier is None or id(dossier) in seen:
            continue
        seen.add(id(dossier))
        timelines.append(
            {
                "key": dossier.key,
                "events": [
                    {
                        "date": e.when.isoformat() if e.when else None,
                        "label": e.label,
                        "detail_ja": e.detail_ja,
                        "item_ids": list(e.item_ids),
                        "source_url": e.source_url,
                    }
                    for e in dossier.events
                ],
                "general_next_step": dossier.next_step or None,
            }
        )
    return {
        "item_ids": closure,
        "current_fingerprint": index.fingerprint(seed),
        "existing_explainer": existing,
        "records": records,
        "timelines": timelines,
        "e_gov_law_api": sorted(api),
        "reminder": (
            "These are the records this dashboard holds, not the whole history. Confirm every fact in the "
            "official sources before writing; absence here does not mean a step did not happen."
        ),
    }


def scaffold(index: OfficialIndex, item_id: str, dossier_id: str, today: date) -> dict:
    if not DOSSIER_ID_PATTERN.match(dossier_id):
        raise SystemExit("dossier id: lowercase letters, digits and hyphens, 3-80 characters")
    related = index.closure([item_id])
    if not related:
        raise SystemExit(f"unknown item id: {item_id}")
    return {
        "schema_version": SCHEMA_VERSION,
        "dossier_id": dossier_id,
        "status": "draft",
        "review_state": "unreviewed",
        "title_en": "",
        "instrument_type": "statute",
        "current_stage": "",
        "related_item_ids": related,
        "quick_take": {"what_changed": "", "who_is_affected": "", "what_to_do_now": ""},
        "background": {"paragraphs": [], "source_ids": []},
        "history": {"paragraphs": [], "source_ids": []},
        "next_steps": {"confirmed": [], "expected": [], "uncertainties": []},
        "business_impact": {"paragraphs": [], "checklist": [], "source_ids": []},
        "key_dates": [],
        "official_sources": [],
        "verified_at": today.isoformat(),
        "source_fingerprint": index.fingerprint(related),
        "review_notes": "",
    }


def dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write_if_changed(path: Path, text: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, text)
    return True


# ------------------------------------------------------------------ CLI


def _today(value: str | None) -> date:
    return date.fromisoformat(value) if value else datetime.now(JST).date()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=RAW_PATH)
    parser.add_argument("--published", type=Path, default=PUBLISHED_PATH)
    parser.add_argument("--dir", type=Path, default=EXPLAINERS_DIR)
    parser.add_argument("--today", default=None, help="JST date (YYYY-MM-DD)")
    sub = parser.add_subparsers(dest="command", required=True)
    q = sub.add_parser("queue", help="print (and with --build, write) the explainer queue")
    q.add_argument("--build", action="store_true")
    q.add_argument("--queue", type=Path, default=QUEUE_PATH)
    q.add_argument("--top", type=int, default=10)
    c = sub.add_parser("context", help="official records for an item or explainer")
    c.add_argument("target")
    s = sub.add_parser("scaffold", help="write a draft explainer for an item")
    s.add_argument("item_id")
    s.add_argument("--id", required=True)
    v = sub.add_parser("validate", help="validate explainers (all when no path is given)")
    v.add_argument("paths", nargs="*", type=Path)
    st = sub.add_parser("stamp", help="record re-verification: set verified_at and the current fingerprint")
    st.add_argument("dossier_id")
    st.add_argument("--verified-on", required=True)
    p = sub.add_parser("preview", help="render one item page with its explainer to a local file")
    p.add_argument("dossier_id")
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    today = _today(args.today)
    index = OfficialIndex.build(load_json(args.raw))
    explainers = load_explainers(args.dir)

    if args.command == "queue":
        previous = load_json(args.queue) if args.queue.exists() else None
        queue = build_queue(index, _published_items(args.published), explainers, today, previous)
        if args.build:
            changed = write_if_changed(args.queue, dump(queue))
            print(f"queue entries={len(queue['entries'])} changed={str(changed).lower()}")
        print(dump(queue["entries"][: args.top]), end="")
        return 0
    if args.command == "context":
        print(dump(context(index, args.target, explainers)), end="")
        return 0
    if args.command == "scaffold":
        path = args.dir / f"{args.id}.json"
        if path.exists():
            raise SystemExit(f"{path} already exists; edit it instead")
        write_if_changed(path, dump(scaffold(index, args.item_id, args.id, today)))
        print(path)
        return 0
    if args.command == "validate":
        import explainer_state

        reports = validate_all(explainers, index, today, explainer_state.load_states(args.dir.parent / "explainer_state"))
        policy = publish_policy()
        print("policy: " + ", ".join(f"{c}>={policy[c]}" for c in CATEGORIES))
        wanted = {p.stem for p in args.paths} if args.paths else set(reports)
        failed = 0
        for dossier_id in sorted(wanted):
            if dossier_id not in reports:
                print(f"{dossier_id}: not found under {args.dir}")
                failed += 1
                continue
            report = reports[dossier_id]
            data = explainers[dossier_id]
            if publishable(data, report, policy):
                held = awaiting_review(data, report, policy)
                state = "PUBLISHED" + (f" without {', '.join(held)} (awaiting review)" if held else "")
            elif report.ok and data.get("status") == "published":
                state = "WITHHELD: facts awaiting review"
            else:
                state = "not published"
            review = ", ".join(f"{c}={report.review.get(c)}" for c in CATEGORIES)
            print(f"{dossier_id}: {'OK' if report.ok else 'ERROR'} ({state}; status={data.get('status')}; {review})")
            for message in report.errors:
                print(f"  error: {message}")
            for message in report.warnings:
                print(f"  warning: {message}")
            failed += not report.ok
        return 1 if failed else 0
    if args.command == "stamp":
        path = args.dir / f"{args.dossier_id}.json"
        data = load_json(path)
        verified = date.fromisoformat(args.verified_on)
        if verified > today:
            raise SystemExit("--verified-on cannot be in the future")
        data["verified_at"] = verified.isoformat()
        data["source_fingerprint"] = index.fingerprint(data.get("related_item_ids") or [])
        write_if_changed(path, dump(data))
        print(f"{path}: verified_at={data['verified_at']} fingerprint={data['source_fingerprint']}")
        return 0
    if args.command == "preview":
        import build_public_pages as bpp

        reports = validate_all(explainers, index, today)
        data = explainers.get(args.dossier_id)
        if data is None:
            raise SystemExit(f"unknown explainer: {args.dossier_id}")
        published = _published_items(args.published)
        item_id = next((i for i in data.get("related_item_ids", []) if i in published), None)
        if item_id is None:
            raise SystemExit("none of the related items is in the published file")
        entry = Published(args.dossier_id, data, reports[args.dossier_id])
        html = bpp.render_item_page(published[item_id], index.timeline.get(item_id), set(published), entry)
        write_if_changed(args.out, html)
        print(f"{args.out} ({'publishable' if publishable(data, entry.report) else 'NOT publishable under the current policy; preview shows every section'})")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
