#!/usr/bin/env python3
"""Send the paid daily email digest (optional, runs after the public data build).

Self-serve by design: nobody activates, reviews, or reconciles a subscription.

* Subscribers are the Stripe subscriptions for ALERT_STRIPE_PRODUCT_ID that are
  ``active``, ``trialing`` or ``past_due``. The monitoring channel is the value
  the customer chose in the Checkout dropdown (custom field ``area``); the
  recipient is the Stripe customer's email, which the customer can change in the
  Stripe customer portal. Cancelling there removes them on the next run.
* Content is only what the public dashboard already publishes: items first
  detected in the last few days, plus open public comments whose structured
  deadline is 7 days, 3 days, or 0 days away. No new AI output is generated and
  no record is changed.
* Mail goes out through the Resend API, one recipient per request, with an
  Idempotency-Key per subscription per JST day; identical retries within
  the provider retention window are deduplicated.

Privacy: subscriber email addresses are read from Stripe at run time and exist
only in memory. They are never written to the repository, the state file, the
preview files, or the logs -- this repository and its Actions logs are public.

State: ``data/alert_digest_state.json`` records only published item ids that
have already been considered. Failed-channel items remain eligible within
the ordinary lookback; previously successful subscribers in overlapping
channels may see an item again. No recipient-specific data is stored.

Exit status is 0 for every external condition (not configured, Stripe or Resend
unavailable, individual send failures) so the daily data commit is never blocked
by mail delivery; problems surface as ``::warning::`` annotations.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.parse import urlencode, urlsplit

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from alert_common import (  # noqa: E402
    public_stage,
    ALL_AREAS,
    CHANNELS,
    CHANNELS_BY_VALUE,
    DASHBOARD_URL,
    DISCLAIMER_TEXT,
    JST,
    NEWLY_DETECTED_NOTE,
    Channel,
    clean_text,
    comment_deadline_display,
    dashboard_channel_url,
    item_in_channel,
    open_comment_deadline,
    safe_http_url,
    source_display_name,
    strict_iso_date,
    summary_is_ai,
    write_text_atomic,
)

from regulatory_milestones import Monitor, Notice, NOTE as MILESTONE_NOTE, PROGRESS_NOTE, STATUS_NOTE, build_monitor
from localized_briefing import session_language, render_localized
from alert_explainers import Feature, for_channel as features_for_channel, select_features

REPO_ROOT = SCRIPTS_DIR.parent
DATA_PATH = REPO_ROOT / "docs" / "data" / "legal_updates.json"
RAW_PATH = REPO_ROOT / "data" / "raw_items.json"
STATE_PATH = REPO_ROOT / "data" / "alert_digest_state.json"
STATE_SCHEMA_VERSION = 1

STRIPE_API = "https://api.stripe.com"
RESEND_API = "https://api.resend.com"
USER_AGENT = "jlrw-alert-digest/1"
HTTP_TIMEOUT_SECONDS = 30

# Items first detected within this many days (inclusive of today) are eligible,
# so a skipped or failed run is caught up by the next one. The state file keeps
# them from being announced twice.
LOOKBACK_DAYS = 3
# Processed ids older than this are pruned; it must exceed LOOKBACK_DAYS.
STATE_RETENTION_DAYS = 14
DEADLINE_HORIZON_DAYS = 7
# A consultation triggers an email on these days-remaining values only; on other
# days it is listed if an email is being sent anyway, but never causes one.
REMINDER_DAYS = (7, 3, 0)
MAX_NEW_ITEMS_PER_EMAIL = 25
MAX_DEADLINES_PER_EMAIL = 20
DELIVERABLE_STATUSES = ("active", "trialing", "past_due")
AREA_FIELD_KEY = "area"
# Resend's default limit is a few requests per second per team.
SEND_INTERVAL_SECONDS = 0.6
MAX_SEND_ATTEMPTS = 3

EMAIL_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+$")

HttpFunc = Callable[..., tuple[int, Any]]


class StripeUnavailable(Exception):
    """Stripe could not be read; nothing may be sent or recorded this run."""


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    stripe_api_key: str
    resend_api_key: str
    product_id: str
    from_email: str
    manage_url: str
    reply_to: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        return cls(
            stripe_api_key=env.get("STRIPE_ALERTS_API_KEY", "").strip(),
            resend_api_key=env.get("RESEND_API_KEY", "").strip(),
            product_id=env.get("ALERT_STRIPE_PRODUCT_ID", "").strip(),
            from_email=env.get("ALERT_FROM_EMAIL", "").strip(),
            manage_url=env.get("ALERT_MANAGE_URL", "").strip(),
            reply_to=env.get("ALERT_REPLY_TO", "").strip(),
        )

    def missing(self) -> list[str]:
        """Names of absent or malformed settings (names only, never values)."""
        problems = []
        if not self.stripe_api_key:
            problems.append("STRIPE_ALERTS_API_KEY")
        if not self.resend_api_key:
            problems.append("RESEND_API_KEY")
        if not re.fullmatch(r"prod_[A-Za-z0-9]+", self.product_id):
            problems.append("ALERT_STRIPE_PRODUCT_ID")
        if not self.from_email or "@" not in self.from_email:
            problems.append("ALERT_FROM_EMAIL")
        if not valid_manage_url(self.manage_url):
            problems.append("ALERT_MANAGE_URL")
        return problems


def valid_manage_url(value: str) -> bool:
    url = safe_http_url(value)
    if not url:
        return False
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.hostname == "billing.stripe.com" and parsed.port is None


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


def default_http(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str],
    body: bytes | None = None,
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> tuple[int, Any]:
    """Minimal JSON HTTP call. Error bodies are returned, never printed."""
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read() if hasattr(exc, "read") else b""
        status = exc.code
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = None
    return status, payload


# --------------------------------------------------------------------------
# Stripe (read-only)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Subscriber:
    subscription_id: str
    email: str
    channel: Channel
    channel_recognized: bool
    language: str = "en"


def _stripe_get(http: HttpFunc, api_key: str, path: str, params: Sequence[tuple[str, str]]) -> Mapping[str, Any]:
    url = f"{STRIPE_API}{path}?{urlencode(list(params))}"
    try:
        status, payload = http(
            "GET",
            url,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": USER_AGENT},
        )
    except (OSError, ValueError) as exc:
        raise StripeUnavailable(type(exc).__name__) from exc
    if status != 200 or not isinstance(payload, dict):
        raise StripeUnavailable(f"http_{status}")
    return payload


def _stripe_list(
    http: HttpFunc, api_key: str, path: str, params: Sequence[tuple[str, str]]
) -> Iterable[Mapping[str, Any]]:
    starting_after = ""
    cursors: set[str] = set()
    for _ in range(1000):  # hard stop: 100k objects
        page_params = list(params) + [("limit", "100")]
        if starting_after:
            page_params.append(("starting_after", starting_after))
        payload = _stripe_get(http, api_key, path, page_params)
        data = payload.get("data")
        has_more = payload.get("has_more")
        if not isinstance(data, list) or type(has_more) is not bool:
            raise StripeUnavailable("unexpected_list_shape")
        if any(not isinstance(obj, dict) or not isinstance(obj.get("id"), str)
               or not obj["id"] for obj in data):
            raise StripeUnavailable("unexpected_list_shape")
        if has_more and not data:
            raise StripeUnavailable("unexpected_list_shape")
        if has_more:
            next_cursor = data[-1]["id"]
            if next_cursor in cursors:
                raise StripeUnavailable("pagination_cycle")
            cursors.add(next_cursor)
        yield from data
        if not has_more:
            return
        starting_after = next_cursor
    raise StripeUnavailable("pagination_limit")


def _subscription_has_product(subscription: Mapping[str, Any], product_id: str) -> bool:
    items = subscription.get("items")
    data = items.get("data") if isinstance(items, dict) else None
    if not isinstance(data, list):
        return False
    for item in data:
        price = item.get("price") if isinstance(item, dict) else None
        product = price.get("product") if isinstance(price, dict) else None
        if isinstance(product, dict):
            product = product.get("id")
        if product == product_id:
            return True
    return False


def channel_from_session(session: Mapping[str, Any] | None) -> tuple[Channel, bool]:
    fields = session.get("custom_fields") if isinstance(session, dict) else None
    if isinstance(fields, list):
        for entry in fields:
            if not isinstance(entry, dict) or entry.get("key") != AREA_FIELD_KEY:
                continue
            dropdown = entry.get("dropdown")
            value = dropdown.get("value") if isinstance(dropdown, dict) else None
            if isinstance(value, str) and value in CHANNELS_BY_VALUE:
                return CHANNELS_BY_VALUE[value], True
    # A subscription without a recognizable choice still receives mail rather
    # than silently nothing; the run reports how many fell back.
    return ALL_AREAS, False


def _customer_email(subscription: Mapping[str, Any], session: Mapping[str, Any] | None) -> str:
    # Only the current expanded Stripe Customer is authoritative for delivery.
    # Checkout customer_details is historical and may contain a former address.
    customer = subscription.get("customer")
    if not isinstance(customer, dict) or customer.get("deleted"):
        return ""
    email = clean_text(customer.get("email"))
    return email if EMAIL_RE.fullmatch(email) else ""


def list_subscribers(http: HttpFunc, config: Config) -> tuple[list[Subscriber], int]:
    """Return deliverable subscribers and the number skipped for having no usable email."""
    subscribers: list[Subscriber] = []
    seen: set[str] = set()
    no_email = 0
    for status in DELIVERABLE_STATUSES:
        for subscription in _stripe_list(
            http,
            config.stripe_api_key,
            "/v1/subscriptions",
            [("status", status), ("expand[]", "data.customer")],
        ):
            sub_id = subscription.get("id")
            if not isinstance(sub_id, str) or sub_id in seen:
                continue
            if not _subscription_has_product(subscription, config.product_id):
                continue
            seen.add(sub_id)
            sessions = _stripe_get(
                http,
                config.stripe_api_key,
                "/v1/checkout/sessions",
                [("subscription", sub_id), ("limit", "1")],
            ).get("data")
            session = sessions[0] if isinstance(sessions, list) and sessions else None
            email = _customer_email(subscription, session)
            if not email:
                no_email += 1
                continue
            channel, recognized = channel_from_session(session)
            subscribers.append(Subscriber(sub_id, email, channel, recognized, session_language(session)))
    return subscribers, no_email


# --------------------------------------------------------------------------
# Selection
# --------------------------------------------------------------------------


def load_items(path: Path = DATA_PATH) -> list[Mapping[str, Any]]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise ValueError("published data must be a JSON array")
    return [item for item in items if isinstance(item, dict)]


def load_state(path: Path = STATE_PATH) -> set[str]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    if not isinstance(raw, dict) or raw.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError("alert digest state has an unexpected shape")
    ids = raw.get("processed_item_ids")
    if not isinstance(ids, list) or not all(isinstance(value, str) for value in ids):
        raise ValueError("alert digest state has an unexpected shape")
    return set(ids)


def digest_date(item: Mapping[str, Any]) -> date | None:
    # Keep detection chronology for the dashboard. A pending Work draft has
    # never been announced, even if its collection date is outside lookback.
    return strict_iso_date(item.get("work_published_at")) or strict_iso_date(item.get("first_seen_at"))


def next_state(
    items: Sequence[Mapping[str, Any]], processed: set[str], newly_processed: Iterable[str], today: date
) -> list[str]:
    """Keep only ids that can still fall inside a future lookback window."""
    cutoff = today - timedelta(days=STATE_RETENTION_DAYS)
    first_seen = {
        item.get("id"): digest_date(item)
        for item in items
        if isinstance(item.get("id"), str)
    }
    keep = set()
    for item_id in processed | set(newly_processed):
        seen = first_seen.get(item_id)
        if seen is not None and seen >= cutoff:
            keep.add(item_id)
    return sorted(keep)


def write_state(ids: list[str], path: Path = STATE_PATH) -> None:
    payload = {"schema_version": STATE_SCHEMA_VERSION, "processed_item_ids": ids}
    write_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def select_new_items(
    items: Sequence[Mapping[str, Any]], processed: set[str], today: date
) -> list[Mapping[str, Any]]:
    earliest = today - timedelta(days=LOOKBACK_DAYS - 1)
    selected = []
    for item in items:
        item_id = item.get("id")
        seen = digest_date(item)
        if not isinstance(item_id, str) or item_id in processed or seen is None or item.get("work_withheld"):
            continue
        cutoff = today - timedelta(days=6) if item.get("work_published_at") else earliest
        if cutoff <= seen <= today:
            selected.append(item)
    return selected  # published array order = the build's relevance ranking


def select_deadlines(items: Sequence[Mapping[str, Any]], today: date) -> list[tuple[Mapping[str, Any], date, int]]:
    upcoming = []
    for item in items:
        deadline = open_comment_deadline(item, today)
        if deadline and deadline[1] <= DEADLINE_HORIZON_DAYS:
            upcoming.append((item, deadline[0], deadline[1]))
    upcoming.sort(key=lambda entry: (entry[2], clean_text(entry[0].get("title_en"))))
    return upcoming


@dataclass
class Digest:
    channel: Channel
    new_items: list[Mapping[str, Any]] = field(default_factory=list)
    deadlines: list[tuple[Mapping[str, Any], date, int]] = field(default_factory=list)
    milestones: tuple[Notice, ...] = ()
    features: tuple[tuple[Feature, str], ...] = ()

    @property
    def should_send(self) -> bool:
        return bool(self.new_items or self.milestones or self.features) or any(days in REMINDER_DAYS for _, _, days in self.deadlines)


def build_digest(
    channel: Channel,
    new_items: Sequence[Mapping[str, Any]],
    deadlines: Sequence[tuple[Mapping[str, Any], date, int]],
) -> Digest:
    return Digest(
        channel=channel,
        new_items=[item for item in new_items if item_in_channel(item, channel)],
        deadlines=[entry for entry in deadlines if item_in_channel(entry[0], channel)],
    )


# --------------------------------------------------------------------------
# Rendering (every record field is untrusted)
# --------------------------------------------------------------------------


def _days_label(days: int) -> str:
    if days == 0:
        return "closes today"
    if days == 1:
        return "1 day left"
    return f"{days} days left"


# Editorial screening, not a determination of legal applicability.
IMPACT_BUCKETS = ("High", "Medium", "Low", "Unclassified")
IMPACT_NOTE = (
    "Preliminary impact categories are screening aids, not determinations of legal "
    "obligations or applicability to your business. Check the stage and official source."
)


def impact_bucket(item: Mapping[str, Any]) -> str:
    value = item.get("impact_level")
    return value if isinstance(value, str) and value in IMPACT_BUCKETS[:3] else "Unclassified"


def impact_overview(items: Sequence[Mapping[str, Any]]) -> str:
    counts = {label: 0 for label in IMPACT_BUCKETS}
    for item in items:
        counts[impact_bucket(item)] += 1
    return " | ".join(f"{label}: {counts[label]}" for label in IMPACT_BUCKETS)


def prioritized_items(items: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    # Python sorting is stable: preserve the build's ranking within each category.
    return sorted(items, key=lambda item: IMPACT_BUCKETS.index(impact_bucket(item)))


def practical_fields(item: Mapping[str, Any]) -> list[tuple[str, str]]:
    # Do not market rule-based placeholder text as substantive AI analysis.
    if not summary_is_ai(item):
        return []
    fields = (
        ("AI business impact", "business_impact_en"),
        ("AI suggested review / action", "recommended_action_en"),
    )
    return [(label, value) for label, key in fields if (value := clean_text(item.get(key)))]


def render_subject(digest: Digest, today: date) -> str:
    return f"Japan Legal Reform Watch — Regulatory briefing — {digest.channel.label} — {today.strftime('%d %b %Y')}"


def render_text(digest: Digest, today: date, manage_url: str) -> str:
    lines = [
        "Japan Legal Reform Watch by LegalOS — daily regulatory briefing",
        f"Channel: {digest.channel.label}",
        f"Date: {today.isoformat()} (JST)",
        "",
    ]
    shown = prioritized_items(digest.new_items)[:MAX_NEW_ITEMS_PER_EMAIL]
    lines.append(f"NEWLY DETECTED ({len(digest.new_items)})")
    lines.append(NEWLY_DETECTED_NOTE)
    lines.append("Preliminary impact — " + impact_overview(digest.new_items))
    lines.append(IMPACT_NOTE)
    lines.append("")
    if not shown:
        lines.extend(("No newly detected updates in this channel since the last digest.", ""))
    previous_bucket = None
    for item in shown:
        bucket = impact_bucket(item)
        if bucket != previous_bucket:
            lines.append(f"--- {bucket.upper()} PRELIMINARY IMPACT ---")
            previous_bucket = bucket
        lines.append(f"- {clean_text(item.get('title_en')) or 'Untitled update'}")
        title_ja = clean_text(item.get("title_ja"))
        if title_ja:
            lines.append(f"  Original title: {title_ja}")
        meta = " | ".join(
            part
            for part in (
                public_stage(item),
                source_display_name(item.get("source_name")),
                f"Published {clean_text(item.get('published_at'))}" if strict_iso_date(item.get("published_at")) else "",
            )
            if part
        )
        if meta:
            lines.append(f"  {meta}")
        if summary_is_ai(item):
            lines.append(f"  AI summary: {clean_text(item.get('summary_en'))}")
            for label, value in practical_fields(item):
                lines.append(f"  {label}: {value}")
        else:
            lines.append("  Rule-based preview only — review the original Japanese source.")
        source_url = safe_http_url(item.get("source_url"))
        lines.append(f"  Official source: {source_url or 'URL unavailable'}")
        lines.append("")
    if len(digest.new_items) > len(shown):
        lines.append(f"{len(digest.new_items) - len(shown)} more on the dashboard: {dashboard_channel_url(digest.channel, newly_detected=True)}")
        lines.append("")

    lines.append(f"PUBLIC COMMENT DEADLINES — NEXT {DEADLINE_HORIZON_DAYS} DAYS ({len(digest.deadlines)})")
    if not digest.deadlines:
        lines.append("No open public comments with a structured deadline in this window.")
    for item, _, days in digest.deadlines[:MAX_DEADLINES_PER_EMAIL]:
        lines.append(f"- {clean_text(item.get('title_en')) or 'Untitled consultation'}")
        lines.append(f"  Closes {comment_deadline_display(item.get('comment_deadline'))} — {_days_label(days)}")
        source_url = safe_http_url(item.get("source_url"))
        lines.append(f"  Official source: {source_url or 'URL unavailable'}")
    if digest.milestones:
        lines.extend(("", "REGULATORY MILESTONES", MILESTONE_NOTE, PROGRESS_NOTE))
        if any(n.kind == "diet_status" for n in digest.milestones):
            lines.append(STATUS_NOTE)
        for notice in digest.milestones[:20]:
            label = milestone_label(notice)
            lines.extend((f"- {label}: {notice.day} | {notice.title}",
                          f"  Instrument: {notice.instrument} | Target: {notice.target}",
                          f"  Official source: {notice.url}"))
            if notice.kind == "diet_status":
                lines.append(f"  Earlier observed {notice.previous_observed}: {notice.previous_status}")
                lines.append(f"  Newly observed {notice.day}: {notice.current_status}")
            if notice.related_url:
                lines.append(f"  Earlier official record: {notice.related_url}")
        if len(digest.milestones) > 20:
            lines.append(f"{len(digest.milestones) - 20} additional milestones; review official sources via dashboard.")
    if digest.features:
        lines.extend(("", "DETAILED LEGAL ANALYSIS — verified live on the previous JST day",
                      "AI-assisted analysis; review the cited official sources and applicability."))
        for feature, rid in digest.features:
            lines.append(f"- {feature.title('en')} | Live verification: {feature.verified_on}")
            lines.append(f"  {feature.url('en', rid)}")
    lines.extend(
        (
            "",
            f"Dashboard: {dashboard_channel_url(digest.channel)}",
            *([f"Manage or cancel your subscription: {manage_url}"] if valid_manage_url(manage_url) else []),
            "",
            DISCLAIMER_TEXT,
            "",
        )
    )
    return "\n".join(lines)


_E = html.escape


def _link(url: str, label: str) -> str:
    safe = safe_http_url(url)
    if not safe:
        return _E(label + " (URL unavailable)")
    return f'<a href="{_E(safe, quote=True)}" style="color:#174f78;">{_E(label)}</a>'


def milestone_label(notice: Notice) -> str:
    return {"effective": "Recorded effective date",
            "progress": "Newly linked promulgation record",
            "diet_status": "Diet status observation changed (detection date)"}[notice.kind]


def render_milestones_html(digest: Digest) -> str:
    if not digest.milestones:
        return ""
    parts = ['<h2 style="color:#0a2540;font-size:17px;">Regulatory milestones</h2>',
             f'<p>{_E(MILESTONE_NOTE)}</p><p>{_E(PROGRESS_NOTE)}</p>']
    if any(n.kind == "diet_status" for n in digest.milestones):
        parts.append(f"<p>{_E(STATUS_NOTE)}</p>")
    for notice in digest.milestones[:20]:
        label = milestone_label(notice)
        status_details = ""
        if notice.kind == "diet_status":
            status_details = (f"Earlier observed {_E(str(notice.previous_observed))}: {_E(notice.previous_status)}<br>"
                              f"Newly observed {_E(str(notice.day))}: {_E(notice.current_status)}<br>")
        parts.append(f'<p><strong>{_E(label)}: {_E(str(notice.day))} | {_E(notice.title)}</strong><br>'
                     f'{_E(notice.instrument)} | {_E(notice.target)}<br>'
                     + status_details + _link(notice.url, "Official source")
                     + (" &middot; " + _link(notice.related_url, "Earlier official record")
                        if notice.related_url else "") + "</p>")
    if len(digest.milestones) > 20:
        parts.append(f"<p>{len(digest.milestones) - 20} additional milestones; review official sources via dashboard.</p>")
    return "".join(parts)


def render_features_html(digest: Digest) -> str:
    if not digest.features:
        return ""
    parts = ['<h2 style="color:#0a2540;font-size:17px;">Detailed legal analysis</h2>',
             '<p>Verified live on the previous JST day. AI-assisted analysis; review official sources and applicability.</p>']
    for feature, rid in digest.features:
        parts.append("<p>" + _link(feature.url("en", rid), feature.title("en"))
                     + f" | Live verification: {_E(str(feature.verified_on))}</p>")
    return "".join(parts)


def render_html(digest: Digest, today: date, manage_url: str) -> str:
    shown = prioritized_items(digest.new_items)[:MAX_NEW_ITEMS_PER_EMAIL]
    blocks = []
    previous_bucket = None
    for item in shown:
        bucket = impact_bucket(item)
        if bucket != previous_bucket:
            blocks.append(
                f'<h3 style="margin:18px 0 4px;color:#174f78;font-size:15px;">'
                f'{_E(bucket)} preliminary impact</h3>'
            )
            previous_bucket = bucket
        title = _E(clean_text(item.get("title_en")) or "Untitled update")
        title_ja = clean_text(item.get("title_ja"))
        meta = " &middot; ".join(
            _E(part)
            for part in (
                public_stage(item),
                source_display_name(item.get("source_name")),
                f"Published {clean_text(item.get('published_at'))}" if strict_iso_date(item.get("published_at")) else "",
            )
            if part
        )
        summary = (
            f'<p style="margin:6px 0;"><strong>AI summary:</strong> {_E(clean_text(item.get("summary_en")))}</p>'
            if summary_is_ai(item)
            else '<p style="margin:6px 0;color:#5e6b76;">Rule-based preview only &mdash; review the original Japanese source.</p>'
        )
        blocks.append(
            '<div style="padding:14px 0;border-top:1px solid #d8dee4;">'
            f'<p style="margin:0 0 4px;font-weight:700;color:#0a2540;">{title}</p>'
            + (f'<p style="margin:0 0 4px;color:#5e6b76;font-size:13px;">{_E(title_ja)}</p>' if title_ja else "")
            + (f'<p style="margin:0 0 4px;color:#5e6b76;font-size:12px;">{meta}</p>' if meta else "")
            + summary
            + "".join(
                f'<p style="margin:6px 0;"><strong>{_E(label)}:</strong> {_E(value)}</p>'
                for label, value in practical_fields(item)
            )
            + f'<p style="margin:6px 0 0;font-size:13px;">{_link(item.get("source_url"), "Open original Japanese official source")}</p>'
            "</div>"
        )
    if not shown:
        blocks.append('<p style="color:#5e6b76;">No newly detected updates in this channel since the last digest.</p>')
    if len(digest.new_items) > len(shown):
        blocks.append(
            f'<p>{_link(dashboard_channel_url(digest.channel, newly_detected=True), f"{len(digest.new_items) - len(shown)} more on the dashboard")}</p>'
        )

    deadline_rows = []
    for item, _, days in digest.deadlines[:MAX_DEADLINES_PER_EMAIL]:
        deadline_rows.append(
            '<div style="padding:10px 0;border-top:1px solid #d8dee4;">'
            f'<p style="margin:0 0 4px;font-weight:700;color:#0a2540;">{_E(clean_text(item.get("title_en")) or "Untitled consultation")}</p>'
            f'<p style="margin:0 0 4px;font-size:13px;">Closes {_E(comment_deadline_display(item.get("comment_deadline")))} &mdash; <strong>{_E(_days_label(days))}</strong></p>'
            f'<p style="margin:0;font-size:13px;">{_link(item.get("source_url"), "Open original Japanese official source")}</p>'
            "</div>"
        )
    if not deadline_rows:
        deadline_rows.append('<p style="color:#5e6b76;">No open public comments with a structured deadline in this window.</p>')

    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_E(render_subject(digest, today))}</title></head>"
        '<body style="margin:0;background:#f1f3f5;color:#243241;font-family:Arial,sans-serif;line-height:1.5;">'
        '<div style="max-width:680px;margin:0 auto;padding:24px;background:#ffffff;border-top:4px solid #b08a3e;">'
        '<p style="margin:0;color:#8a6a2f;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;">Daily regulatory briefing</p>'
        '<h1 style="margin:4px 0 4px;color:#0a2540;font-family:Georgia,serif;font-size:22px;">Japan Legal Reform Watch</h1>'
        f'<p style="margin:0 0 16px;color:#5e6b76;font-size:13px;">{_E(digest.channel.label)} &middot; {_E(today.isoformat())} (JST)</p>'
        f'<h2 style="margin:18px 0 4px;color:#0a2540;font-size:17px;">Newly detected ({len(digest.new_items)})</h2>'
        f'<p style="margin:0 0 8px;color:#5e6b76;font-size:12px;">{_E(NEWLY_DETECTED_NOTE)}</p>'
        f'<p style="margin:8px 0;font-weight:700;">Preliminary impact &mdash; {_E(impact_overview(digest.new_items))}</p>'
        f'<p style="margin:0 0 8px;color:#5e6b76;font-size:12px;">{_E(IMPACT_NOTE)}</p>'
        + "".join(blocks)
        + f'<h2 style="margin:24px 0 4px;color:#0a2540;font-size:17px;">Public comment deadlines &mdash; next {DEADLINE_HORIZON_DAYS} days ({len(digest.deadlines)})</h2>'
        + "".join(deadline_rows)
        + render_milestones_html(digest)
        + render_features_html(digest)
        + '<p style="margin:24px 0 6px;font-size:13px;">'
        + _link(dashboard_channel_url(digest.channel), "Open this channel on the dashboard")
        + (" &middot; " + _link(manage_url, "Manage or cancel your subscription")
           if valid_manage_url(manage_url) else "")
        + "</p>"
        f'<p style="margin:16px 0 0;padding-top:12px;border-top:1px solid #d8dee4;color:#5e6b76;font-size:11px;">{_E(DISCLAIMER_TEXT)}</p>'
        "</div></body></html>\n"
    )


# --------------------------------------------------------------------------
# Resend
# --------------------------------------------------------------------------


def send_email(
    http: HttpFunc,
    config: Config,
    *,
    to: str,
    subject: str,
    html_body: str,
    text_body: str,
    idempotency_key: str,
    channel: Channel,
    sleep: Callable[[float], None],
    attachments: tuple[tuple[str, bytes], ...] = (),
) -> str:
    """Send one email; a provider conflict is never proof of acceptance."""
    payload: dict[str, Any] = {
        "from": config.from_email,
        "to": [to],  # exactly one recipient: subscribers never see each other
        "subject": subject,
        "html": html_body,
        "text": text_body,
        "tags": [{"name": "channel", "value": channel.value}],
    }
    if config.reply_to:
        payload["reply_to"] = config.reply_to
    if attachments:
        payload["attachments"] = [
            {"filename": name, "content": base64.b64encode(content).decode("ascii")}
            for name, content in attachments
        ]
        payload["tags"].append({"name": "kind", "value": "monthly"})
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {config.resend_api_key}",
        "Content-Type": "application/json",
        "Idempotency-Key": idempotency_key,
        "User-Agent": USER_AGENT,
    }
    for attempt in range(1, MAX_SEND_ATTEMPTS + 1):
        try:
            status, response = http("POST", f"{RESEND_API}/emails", headers=headers, body=body)
        except (OSError, ValueError):
            status, response = 0, None
        if 200 <= status < 300:
            return "sent"
        concurrent = False
        if status == 409:
            concurrent = (isinstance(response, dict) and
                          response.get("name") == "concurrent_idempotent_requests")
            # A different payload or unknown conflict does not prove acceptance.
            if not concurrent:
                return "failed"
        if concurrent or status in (0, 429) or status >= 500:
            if attempt < MAX_SEND_ATTEMPTS:
                sleep(2.0 * attempt)
                continue
        return "failed"
    return "failed"


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def _print_summary(summary: Mapping[str, Any]) -> None:
    for key, value in summary.items():
        print(f"{key}: {value}")


def write_previews(
    preview_dir: Path, digests: Sequence[Digest], today: date, manage_url: str
) -> list[Path]:
    preview_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for digest in digests:
        path = preview_dir / f"digest-{today.isoformat()}-{digest.channel.value}.html"
        path.write_text(render_html(digest, today, manage_url), encoding="utf-8")
        written.append(path)
    return written


def make_monthly_attachments(items: Sequence[Mapping[str, Any]], today: date,
                             channel: Channel, *, raw_items: Sequence[Mapping[str, Any]] | None = None) -> tuple[tuple[str, bytes], ...]:
    # No import/render when there is no eligible recipient or delivery is disabled.
    from monthly_regulatory_report import build_report, render_attachments
    return render_attachments(build_report(items, today, channel, raw_items=raw_items))


def deliver_monthly(
    *, config: Config, items: Sequence[Mapping[str, Any]], subscribers: Sequence[Subscriber],
    today: date, http: HttpFunc, sleep: Callable[[float], None], dry_run: bool,
    enabled: bool,
    raw_items: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "monthly_status": "disabled", "monthly_channels_rendered": 0,
        "monthly_emails_sent": 0, "monthly_emails_failed": 0,
        "monthly_emails_skipped": 0,
    }
    if not enabled:
        return result
    # Resend retains idempotency keys for 24h only. Do not blindly retry on
    # later calendar days or persist subscriber identifiers in a public repo.
    if today.day != 1:
        result["monthly_status"] = "not_due"
        return result
    if not subscribers:
        result["monthly_status"] = "no_subscribers"
        return result
    if dry_run:
        result["monthly_status"] = "dry_run"
        return result
    month = (today - timedelta(days=1)).strftime("%Y-%m")
    cache: dict[str, tuple[tuple[str, bytes], ...] | None] = {}
    for subscriber in subscribers:
        channel = subscriber.channel
        if channel.value not in cache:
            try:
                cache[channel.value] = make_monthly_attachments(items, today, channel, raw_items=raw_items)
                result["monthly_channels_rendered"] += 1
            except Exception:
                # No exception details: renderer errors may contain record text
                # or filesystem paths. A failed report must not block daily mail.
                cache[channel.value] = None
        attachments = cache[channel.value]
        if not attachments:
            result["monthly_emails_skipped"] += 1
            continue
        subject = f"Japan Legal Reform Watch — Monthly report — {month} — {channel.label}"
        message = (
            f"Your {month} monthly regulatory intelligence report and Excel action "
            f"register are attached. Scope: {channel.label}. Snapshot: {today} (JST). "
            "The report covers records first detected in the previous calendar month; "
            "current stages and open consultation dates reflect the snapshot. "
            "Confirm legal applicability against official sources."
        )
        text_body = f"{message}\n\nManage or cancel: {config.manage_url}\n\n{DISCLAIMER_TEXT}"
        html_body = (f"<p>{html.escape(message)}</p><p>"
                     + _link(config.manage_url, "Manage or cancel your subscription")
                     + f"</p><p>{html.escape(DISCLAIMER_TEXT)}</p>")
        sleep(SEND_INTERVAL_SECONDS)
        outcome = send_email(
            http, config, to=subscriber.email, subject=subject, html_body=html_body,
            text_body=text_body, idempotency_key=f"jlrw-monthly-{month}-{subscriber.subscription_id}",
            channel=channel, sleep=sleep, attachments=attachments,
        )
        result["monthly_emails_sent" if outcome == "sent" else "monthly_emails_failed"] += 1
    result["monthly_status"] = (
        "needs_review" if result["monthly_emails_failed"] or result["monthly_emails_skipped"] else "accepted"
    )
    return result


def run(
    *,
    config: Config,
    items: Sequence[Mapping[str, Any]],
    processed: set[str],
    now: datetime,
    http: HttpFunc = default_http,
    sleep: Callable[[float], None] = time.sleep,
    dry_run: bool = False,
    state_writer: Callable[[list[str]], None] | None = None,
    monthly_enabled: bool = False,
    milestone_loader: Callable[[], Sequence[Mapping[str, Any]]] | None = None,
    localized_enabled: bool = False,
    explainer_enabled: bool = False,
) -> dict[str, Any]:
    today = now.astimezone(JST).date()
    new_items = select_new_items(items, processed, today)
    deadlines = select_deadlines(items, today)
    summary: dict[str, Any] = {
        "status": "",
        "new_items": len(new_items),
        "upcoming_deadlines": len(deadlines),
        "subscribers": 0,
        "subscribers_unrecognized_channel": 0,
        "subscribers_without_email": 0,
        "emails_sent": 0,
        "emails_duplicate": 0,
        "emails_failed": 0,
        "emails_skipped_nothing_to_report": 0,
        "state_updated": False,
    }

    missing = config.missing()
    if missing:
        summary["status"] = "not_configured"
        summary["missing_settings"] = ",".join(missing)
        return summary

    try:
        subscribers, no_email = list_subscribers(http, config)
    except StripeUnavailable as exc:
        summary["status"] = "stripe_unavailable"
        summary["stripe_error"] = str(exc)
        return summary

    summary["subscribers"] = len(subscribers)
    summary["subscribers_without_email"] = no_email
    summary["subscribers_unrecognized_channel"] = sum(1 for sub in subscribers if not sub.channel_recognized)

    monitor = Monitor()
    milestone_raw = None
    published_index = {}
    summary["milestone_status"] = "disabled" if milestone_loader is None else "no_subscribers"
    if milestone_loader is not None and subscribers and not dry_run:
        try:
            milestone_raw = milestone_loader()
            monitor = build_monitor(milestone_raw, items, new_items, today)
            published_index = {item["id"]: item for item in items if isinstance(item.get("id"), str)}
            summary["milestone_status"] = "ok"
            summary["milestone_notices"] = len(monitor.notices)
            summary["milestone_ambiguous_targets"] = monitor.ambiguous_targets
        except Exception:
            # Do not expose source data or subscriber details in public logs.
            milestone_raw = None
            summary["milestone_status"] = "needs_review"
    elif milestone_loader is not None and dry_run:
        summary["milestone_status"] = "dry_run"

    features = ()
    summary["explainer_status"] = "disabled" if not explainer_enabled else "no_subscribers"
    if explainer_enabled and subscribers and not dry_run:
        try:
            features = select_features(items, today, raw_items=milestone_raw)
            if not published_index:
                published_index = {r["id"]: r for r in items if isinstance(r.get("id"), str)}
            summary["explainer_status"] = "ok"
            summary["explainer_features"] = len(features)
        except Exception:
            summary["explainer_status"] = "needs_review"
    elif explainer_enabled and dry_run:
        summary["explainer_status"] = "dry_run"

    digests: dict[str, Digest] = {}
    rendered: dict[tuple[str, str], tuple[str, str, str]] = {}
    failed_channels: dict[str, Channel] = {}
    for index, subscriber in enumerate(subscribers):
        channel = subscriber.channel
        if channel.value not in digests:
            digests[channel.value] = build_digest(channel, new_items, deadlines)
            digest = digests[channel.value]
            digest.milestones = monitor.for_channel(channel, published_index)
            digest.features = features_for_channel(features, channel, published_index)
        digest = digests[channel.value]
        language = subscriber.language if localized_enabled else "en"
        key = (channel.value, language)
        if not digest.should_send:
            summary["emails_skipped_nothing_to_report"] += 1
            continue
        if dry_run:
            continue
        if key not in rendered:
            if language in {"ja", "zh-Hans"}:
                rendered[key] = render_localized(
                    digest, today, config.manage_url, language, prioritized_items,
                    impact_bucket, IMPACT_BUCKETS, MAX_NEW_ITEMS_PER_EMAIL,
                    MAX_DEADLINES_PER_EMAIL,
                )
            else:
                rendered[key] = (
                    render_subject(digest, today),
                    render_html(digest, today, config.manage_url),
                    render_text(digest, today, config.manage_url),
                )
        subject, html_body, text_body = rendered[key]
        if index:
            sleep(SEND_INTERVAL_SECONDS)
        outcome = send_email(
            http,
            config,
            to=subscriber.email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            idempotency_key=f"jlrw-digest-{today.isoformat()}-{subscriber.subscription_id}",
            channel=channel,
            sleep=sleep,
        )
        summary[f"emails_{outcome}"] += 1
        if outcome == "failed":
            failed_channels[channel.value] = channel

    # Reuse the subscriber lookup; monthly delivery is independent of whether
    # there were any daily news items or the daily delivery succeeded.
    summary.update(deliver_monthly(
        config=config, items=items, subscribers=subscribers, today=today,
        http=http, sleep=sleep, dry_run=dry_run, enabled=monthly_enabled, raw_items=milestone_raw,
    ))
    if dry_run:
        summary["status"] = "dry_run"
        return summary
    if no_email and monthly_enabled and today.day == 1:
        summary["monthly_emails_skipped"] += no_email
        summary["monthly_status"] = "needs_review"
    if summary["emails_failed"] and not (summary["emails_sent"] or summary["emails_duplicate"]):
        # Every attempt failed (e.g. a revoked Resend key or an unverified
        # sending domain). Keep the items queued so the next run can deliver
        # them instead of recording them as announced.
        summary["status"] = "resend_unavailable"
        return summary
    # A successful message in another channel does not prove that a failed
    # channel's recipients received its records. Keep such items eligible.
    # This is a public-record queue, NOT a per-recipient delivery ledger.
    # Unknown current recipient: retain the public-record queue within its
    # normal lookback instead of claiming complete delivery for that record.
    completed = [] if no_email else [item["id"] for item in new_items
                 if not any(item_in_channel(item, channel) for channel in failed_channels.values())]
    summary["daily_records_deferred"] = len(new_items) - len(completed)
    if state_writer is not None:
        state_writer(next_state(items, processed, completed, today))
        summary["state_updated"] = True
    summary["status"] = ("resend_partial_failure" if failed_channels else
                         "recipient_needs_review" if no_email else "ok")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read Stripe and count what would be sent; send nothing and keep the state file unchanged.",
    )
    parser.add_argument(
        "--preview-dir",
        type=Path,
        help="Render one HTML preview per channel into this directory (outside docs/) and exit. No network access.",
    )
    parser.add_argument(
        "--as-of",
        help="Preview only: render as if today (JST) were this YYYY-MM-DD date.",
    )
    args = parser.parse_args(argv)

    now = datetime.now(JST)
    items = load_items(DATA_PATH)
    processed = load_state(STATE_PATH)

    if args.as_of and not args.preview_dir:
        print("error: --as-of is only valid with --preview-dir.", file=sys.stderr)
        return 2
    if args.preview_dir:
        resolved = args.preview_dir.resolve()
        docs_root = (REPO_ROOT / "docs").resolve()
        if resolved == docs_root or docs_root in resolved.parents:
            print("error: previews must not be written inside the public docs directory.", file=sys.stderr)
            return 2
        today = strict_iso_date(args.as_of) if args.as_of else now.date()
        if today is None:
            print("error: --as-of must be a YYYY-MM-DD date.", file=sys.stderr)
            return 2
        new_items = select_new_items(items, processed, today)
        deadlines = select_deadlines(items, today)
        digests = [build_digest(channel, new_items, deadlines) for channel in CHANNELS]
        paths = write_previews(resolved, digests, today, "https://billing.stripe.com/p/login/preview")
        print(f"previews_written: {len(paths)}")
        print(f"preview_dir: {resolved}")
        return 0

    summary = run(
        config=Config.from_env(os.environ),
        items=items,
        processed=processed,
        now=now,
        http=default_http,
        dry_run=args.dry_run,
        state_writer=lambda ids: write_state(ids, STATE_PATH),
        monthly_enabled=os.environ.get("ALERT_MONTHLY_REPORTS_ENABLED", "").strip() == "true",
        milestone_loader=(lambda: load_items(RAW_PATH))
        if os.environ.get("ALERT_MILESTONES_ENABLED", "").strip() == "true" else None,
        localized_enabled=os.environ.get("ALERT_LOCALIZED_DAILY_ENABLED", "").strip() == "true",
        explainer_enabled=os.environ.get("ALERT_EXPLAINERS_ENABLED", "").strip() == "true",
    )
    _print_summary(summary)
    if summary["status"] == "not_configured":
        print(f"::notice::Email alerts are not configured (missing: {summary['missing_settings']}); nothing was sent.")
    elif summary["status"] == "stripe_unavailable":
        print(f"::warning::Email alerts skipped: Stripe could not be read ({summary['stripe_error']}). Items stay queued for the next run.")
    elif summary["status"] == "resend_unavailable":
        print("::warning::Email alerts could not be sent (every Resend request failed). Items stay queued for the next run.")
    if summary.get("emails_failed"):
        print(f"::warning::{summary['emails_failed']} alert email(s) were not confirmed accepted. "
              "Affected records remain eligible within the normal lookback; "
              "review private delivery records before any manual replay.")
    if summary.get("explainer_status") == "needs_review":
        print("::warning::Detailed analysis selection unavailable; daily digest continued.")
    if summary.get("milestone_status") == "needs_review":
        print("::warning::Regulatory milestones unavailable; inspect local source data. Daily digest continued.")
    if summary.get("monthly_status") == "needs_review":
        print("::warning::Monthly reports incomplete; inspect private Resend delivery records. "
              "Do not blindly resend outside the original JST day.")
    if summary.get("subscribers_without_email"):
        print(f"::warning::{summary['subscribers_without_email']} subscription(s) have no verified current delivery address. "
              "No historical checkout address was used. Review privately; records stay eligible within the normal lookback.")
    if summary.get("subscribers_unrecognized_channel"):
        print(
            f"::warning::{summary['subscribers_unrecognized_channel']} subscription(s) had no recognizable area choice and received the All areas digest."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
