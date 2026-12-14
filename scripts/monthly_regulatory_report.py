"""Offline monthly regulatory briefing and action register.

No API requests, no recipient data, no delivery. Render only on explicit request.
The reporting month is based on first_seen_at, not promulgation or commencement.
Dates and stages reflect the current snapshot; never reconstruct past legal status.
"""
from __future__ import annotations

import argparse
import io
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence
from xml.sax.saxutils import escape

from alert_common import (
    public_stage,
    ALL_AREAS, CHANNELS_BY_VALUE, DISCLAIMER_TEXT, JST, Channel, clean_text,
    comment_deadline_display, item_in_channel, open_comment_deadline,
    safe_http_url, source_display_name, strict_iso_date, summary_is_ai,
)

from regulatory_milestones import Notice, NOTE as EFFECTIVE_NOTE, build_monitor

ROOT = Path(__file__).resolve().parents[1]
IMPACTS = ("High", "Medium", "Low", "Unclassified")
PDF_HIGHLIGHTS = 12
PDF_DEADLINES = 15
DEADLINE_HORIZON = 90
MAX_ATTACHMENTS_BYTES = 7 * 1024 * 1024
SCOPE_NOTE = (
    "Records first detected during the preceding calendar month (JST); not a list "
    "of all laws enacted or in force. Status and analysis reflect the snapshot "
    "date, not necessarily their status at month-end. Coverage is limited to "
    "monitored sources. Preliminary impact is a screening aid, not a legal conclusion."
)
CALENDAR_NOTE = (
    "Only open public consultations with a structured deadline in the next 90 "
    "days, including the snapshot date. Times follow the source data. "
    "This is not a statutory commencement or compliance deadline calendar."
)
ACTION_NOTE = (
    "AI summaries, business impact and suggested reviews are screening material. "
    "Confirm official sources and actual applicability before assigning obligations. "
    "Blank analysis fields mean substantive AI analysis was unavailable."
)


def previous_month(as_of: date) -> tuple[date, date]:
    end = as_of.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def impact(item: Mapping[str, Any]) -> str:
    value = item.get("impact_level")
    return value if isinstance(value, str) and value in IMPACTS[:3] else "Unclassified"


@dataclass(frozen=True)
class Row:
    record_id: str
    title: str
    original_title: str
    area: str
    stage: str
    impact: str
    detected: date | None
    published: date | None
    source: str
    url: str
    summary: str
    business_impact: str
    suggested_action: str

    @classmethod
    def from_item(cls, item: Mapping[str, Any]) -> Row:
        eligible = summary_is_ai(item)
        return cls(
            record_id=clean_text(item.get("id")),
            title=clean_text(item.get("title_en")) or "Untitled record",
            original_title=clean_text(item.get("title_ja")),
            area=clean_text(item.get("area")) or "Unclassified",
            stage=public_stage(item) or "Not specified",
            impact=impact(item),
            detected=strict_iso_date(item.get("first_seen_at")),
            published=strict_iso_date(item.get("published_at")),
            source=source_display_name(item.get("source_name")),
            url=safe_http_url(item.get("source_url")),
            summary=clean_text(item.get("summary_en")) if eligible else "",
            business_impact=clean_text(item.get("business_impact_en")) if eligible else "",
            suggested_action=clean_text(item.get("recommended_action_en")) if eligible else "",
        )


@dataclass(frozen=True)
class Deadline:
    row: Row
    day: date
    display: str
    days_left: int


@dataclass(frozen=True)
class Report:
    start: date
    end: date
    as_of: date
    channel: Channel
    rows: tuple[Row, ...]
    deadlines: tuple[Deadline, ...]
    effective_dates: tuple[Notice, ...] | None = None
    ambiguous_targets: int = 0

    @property
    def month(self) -> str:
        return self.start.strftime("%Y-%m")

    @property
    def impact_counts(self) -> dict[str, int]:
        counts = Counter(row.impact for row in self.rows)
        return {key: counts[key] for key in IMPACTS}


def build_report(items: Sequence[Mapping[str, Any]], as_of: date,
                 channel: Channel = ALL_AREAS, *,
                 raw_items: Sequence[Mapping[str, Any]] | None = None) -> Report:
    start, end = previous_month(as_of)
    rows: list[Row] = []
    deadlines: list[Deadline] = []
    seen: set[str] = set()
    for item in items:
        if not item_in_channel(item, channel):
            continue
        detected = strict_iso_date(item.get("first_seen_at"))
        monthly = detected is not None and start <= detected <= end
        deadline = open_comment_deadline(item, as_of)
        upcoming = deadline is not None and deadline[1] <= DEADLINE_HORIZON
        if not monthly and not upcoming:
            continue
        row = Row.from_item(item)
        if not row.record_id or row.record_id in seen:
            raise ValueError("Missing or duplicate record ID in monthly report input")
        seen.add(row.record_id)
        if monthly:
            rows.append(row)
        if upcoming and deadline is not None:
            deadlines.append(Deadline(row, deadline[0],
                                      comment_deadline_display(item.get("comment_deadline")),
                                      deadline[1]))
    # Stable within priority: preserve canonical relevance rank.
    rows.sort(key=lambda row: IMPACTS.index(row.impact))
    deadlines.sort(key=lambda d: (d.day, d.row.title, d.row.record_id))
    effective = None
    ambiguous = 0
    if raw_items is not None:
        monitor = build_monitor(raw_items, items, [], as_of, calendar_days=DEADLINE_HORIZON)
        index = {r["id"]: r for r in items if isinstance(r.get("id"), str)}
        effective = monitor.for_channel(channel, index)
        ambiguous = monitor.ambiguous_targets
    return Report(start, end, as_of, channel, tuple(rows), tuple(deadlines), effective, ambiguous)


def _pdf_text(value: str, limit: int = 0) -> str:
    # The first version uses standard PDF fonts for portability. Do not render
    # unsupported characters as misleading empty squares or substitute names.
    # Full Unicode strings remain in the accompanying Excel register.
    if not value:
        return ""
    if limit and len(value) > limit:
        value = value[:limit].rstrip() + " ... [full text in register]"
    try:
        value.encode("cp1252")
    except UnicodeEncodeError:
        return "[Contains non-Latin or unsupported text; see full Excel register]"
    return escape(value)


def render_pdf(report: Report) -> bytes:
    # Lazy dependencies: core daily digest has no new import requirement.
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm,
                            topMargin=19*mm, bottomMargin=19*mm,
                            title=f"Japan Regulatory Intelligence | {report.month}",
                            author="Japan Legal Reform Watch", invariant=1)
    navy = colors.HexColor("#17334D")
    muted = colors.HexColor("#526575")
    gold = colors.HexColor("#9C7535")
    styles = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=24,
                                 leading=29, textColor=navy, spaceAfter=7),
        "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=11,
                               leading=15, textColor=muted, spaceAfter=12),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=15,
                              leading=20, textColor=navy, spaceBefore=14, spaceAfter=6,
                              keepWithNext=True),
        "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11,
                              leading=15, textColor=navy, spaceBefore=9, spaceAfter=4,
                              keepWithNext=True),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10,
                                leading=14, textColor=navy, spaceAfter=5),
        "note": ParagraphStyle("note", fontName="Helvetica", fontSize=9,
                                leading=12, textColor=muted, spaceAfter=6),
    }
    story = []

    def para(text: str, style: str = "body", limit: int = 0) -> None:
        story.append(Paragraph(_pdf_text(text, limit), styles[style]))

    para("JAPAN LEGAL REFORM WATCH", "note")
    para("Monthly regulatory intelligence", "title")
    para(f"{report.month} | {report.channel.label} | Snapshot {report.as_of.isoformat()} JST", "sub")
    para(SCOPE_NOTE, "note")
    metrics = [["Detected", *IMPACTS], [str(len(report.rows)), *
               (str(report.impact_counts[key]) for key in IMPACTS)]]
    table = Table(metrics, colWidths=[doc.width / 5] * 5, rowHeights=[30, 45])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F0F4F7")),
        ("TEXTCOLOR", (0, 1), (-1, 1), navy),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 19), ("LEADING", (0, 1), (-1, 1), 24),
        ("LEADING", (0, 0), (-1, 0), 12), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    para("Monitoring by legal area", "h2")
    area_counts = Counter(row.area for row in report.rows)
    para("; ".join(f"{area}: {n}" for area, n in sorted(area_counts.items())) or "No records in this period.")
    para(f"Priority review | first {min(PDF_HIGHLIGHTS, len(report.rows))} of {len(report.rows)} records", "h2")
    para("Ordered by preliminary impact, then source dataset relevance. Full register attached.", "note")
    para(ACTION_NOTE, "note")
    if not report.rows:
        para("No newly detected records for this reporting scope.")
    for row in report.rows[:PDF_HIGHLIGHTS]:
        para(f"{row.impact} | {row.title}", "h3", 220)
        para(f"{row.stage} | {row.area} | Published {row.published or 'not recorded'} | ID {row.record_id}", "note")
        if row.summary:
            para("AI summary: " + row.summary, limit=720)
            if row.business_impact:
                para("Business impact: " + row.business_impact, limit=500)
            if row.suggested_action:
                para("Suggested review: " + row.suggested_action, limit=500)
        else:
            para("Substantive AI analysis unavailable; refer to the official source.", "note")
        if row.url:
            href = escape(row.url, {'"': "&quot;", "'": "&apos;"})
            # Non-ASCII hrefs are kept as plain text in Excel, not malformed PDF annotations.
            if row.url.isascii():
                story.append(Paragraph(f'<link href="{href}" color="#174f78">Official source</link> - '
                                       + _pdf_text(row.source), styles["note"]))
            else:
                para("Official source URL: see Excel register", "note")
        else:
            para("Official source URL unavailable in dataset", "note")
    para(f"Consultation calendar | {len(report.deadlines)} open deadlines", "h2")
    para(CALENDAR_NOTE, "note")
    if not report.deadlines:
        para("No eligible structured deadlines found.")
    for d in report.deadlines[:PDF_DEADLINES]:
        para(f"{d.display} | {d.days_left} days | {d.row.title} | ID {d.row.record_id}", limit=380)
    if len(report.deadlines) > PDF_DEADLINES:
        para("See Excel for the complete eligible consultation list.", "note")
    para("Recorded effective dates | next 90 days", "h2")
    para(EFFECTIVE_NOTE, "note")
    if report.effective_dates is None:
        para("Effective-date source data not evaluated in this report. No coverage claim.", "note")
    else:
        para(f"{len(report.effective_dates)} eligible records in scope. "
             f"{report.ambiguous_targets} conflicting date groups across monitored data excluded.", "note")
        for n in report.effective_dates[:PDF_DEADLINES]:
            para(f"{n.day.isoformat()} | {(n.day - report.as_of).days} days")
            para(n.title, limit=220)
            para("See the Effective Dates worksheet for Japanese instrument numbers, targets and sources.", "note")
        if len(report.effective_dates) > PDF_DEADLINES:
            para("See Excel for the complete eligible effective-date list.", "note")
    story.append(Spacer(1, 8))
    para(DISCLAIMER_TEXT, "note")

    def footer(canvas, current_doc):
        canvas.saveState()
        canvas.setStrokeColor(gold)
        canvas.line(20*mm, 15*mm, A4[0]-20*mm, 15*mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(muted)
        canvas.drawString(20*mm, 10*mm, f"JLRW | {report.month} | Screening material")
        canvas.drawRightString(A4[0]-20*mm, 10*mm, str(current_doc.page))
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def render_xlsx(report: Report) -> bytes:
    import xlsxwriter

    out = io.BytesIO()
    # Never interpret external titles, summaries or URLs as Excel formulas.
    wb = xlsxwriter.Workbook(out, {"in_memory": True, "strings_to_formulas": False,
                                   "strings_to_urls": False, "strings_to_numbers": False})
    wb.set_properties({"created": datetime.combine(report.as_of, datetime.min.time())})
    header = wb.add_format({"bold": True, "bg_color": "#17334D", "font_color": "#FFFFFF",
                            "text_wrap": True, "valign": "vcenter"})
    title = wb.add_format({"bold": True, "font_size": 18, "font_color": "#17334D"})
    note = wb.add_format({"font_color": "#526575", "text_wrap": True, "valign": "top"})
    body = wb.add_format({"text_wrap": True, "valign": "top"})
    edit = wb.add_format({"bg_color": "#FFF2D6", "text_wrap": True, "valign": "top"})
    dates = wb.add_format({"num_format": "yyyy-mm-dd", "valign": "top"})
    number = wb.add_format({"num_format": "0", "valign": "top"})
    high = wb.add_format({"bg_color": "#FBE3E1", "font_color": "#962A28"})
    medium = wb.add_format({"bg_color": "#FFF2D6", "font_color": "#805B18"})

    def strings(sheet, row, values, fmt=body):
        for col, value in enumerate(values):
            sheet.write_string(row, col, str(value or ""), fmt)

    def day(sheet, row, col, value):
        if value is not None:
            sheet.write_datetime(row, col, value, dates)
        else:
            sheet.write_blank(row, col, None, dates)

    summary = wb.add_worksheet("Overview")
    summary.hide_gridlines(2)
    summary.set_column("A:A", 28)
    summary.set_column("B:F", 18)
    summary.merge_range("A1:F1", "Monthly regulatory intelligence", title)
    summary.merge_range("A2:F2", f"{report.month} | {report.channel.label} | snapshot {report.as_of} JST", note)
    strings(summary, 3, ["Detected records", *IMPACTS], header)
    for col, value in enumerate([len(report.rows), *(report.impact_counts[k] for k in IMPACTS)]):
        summary.write_number(4, col, value, number)
    summary.merge_range("A7:F8", SCOPE_NOTE, note)
    summary.merge_range("A10:F11", ACTION_NOTE, note)
    summary.merge_range("A13:F14", CALENDAR_NOTE, note)
    summary.merge_range("A16:F17", "Action Register: yellow fields are for internal tracking. "
                        "Status is a workflow label, not a conclusion of legal applicability. "
                        "Use the source link and original Japanese title for verification.", note)
    summary.merge_range("A19:F20", DISCLAIMER_TEXT, note)
    summary.merge_range("A22:F24", "Printing: Overview is a one-page summary. Action Register defaults to columns A:H (identity, priority, titles, area, stage and dates); analysis, official URLs and internal tracking remain available in the digital workbook. Use filters before printing. Calendar sheets print across one A3 landscape page width; full lists may still span multiple pages.", note)
    summary.set_row(0, 28)
    summary.set_row(1, 24)

    register = wb.add_worksheet("Action Register")
    register.hide_gridlines(2)
    columns = ["Record ID", "Preliminary impact", "English title", "Original Japanese title",
               "Legal area", "Current stage", "First detected", "Published", "AI summary",
               "AI business impact", "AI suggested review", "Official source", "Official URL",
               "Applicability (internal)", "Owner (internal)", "Review status (internal)",
               "Internal notes"]
    strings(register, 0, columns, header)
    register.set_row(0, 32)
    widths = [23, 17, 42, 40, 24, 24, 14, 14, 44, 44, 44, 25, 40, 23, 22, 24, 36]
    for col, width in enumerate(widths):
        register.set_column(col, col, width)
    for i, row in enumerate(report.rows, 1):
        strings(register, i, [row.record_id, row.impact, row.title, row.original_title, row.area, row.stage])
        day(register, i, 6, row.detected)
        day(register, i, 7, row.published)
        for col, value in enumerate([row.summary, row.business_impact, row.suggested_action,
                                     row.source, row.url], 8):
            register.write_string(i, col, value, body)
        for col, value in enumerate(["Not assessed", "", "Not reviewed", ""], 13):
            register.write_string(i, col, value, edit)
        register.set_row(i, 76)
    last = max(1, len(report.rows))
    register.autofilter(0, 0, last, len(columns)-1)
    register.freeze_panes(1, 3)
    register.data_validation(1, 13, last, 13, {"validate": "list",
        "source": ["Not assessed", "Potentially applicable", "Applicable", "Not applicable"]})
    register.data_validation(1, 15, last, 15, {"validate": "list",
        "source": ["Not reviewed", "In review", "Action planned", "Closed"]})
    for value, fmt in (("High", high), ("Medium", medium)):
        register.conditional_format(1, 1, last, 1, {"type": "cell", "criteria": "==",
                                    "value": '"' + value + '"', "format": fmt})

    calendar = wb.add_worksheet("Consultation Calendar")
    calendar.hide_gridlines(2)
    columns = ["Deadline date", "Official deadline text", "Days remaining at snapshot",
               "Record ID", "English title", "Original Japanese title", "Legal area", "Official URL"]
    strings(calendar, 0, columns, header)
    calendar.set_row(0, 32)
    for col, width in enumerate([15, 30, 20, 23, 46, 40, 25, 42]):
        calendar.set_column(col, col, width)
    for i, d in enumerate(report.deadlines, 1):
        day(calendar, i, 0, d.day)
        calendar.write_string(i, 1, d.display, body)
        calendar.write_number(i, 2, d.days_left, number)
        for col, value in enumerate([d.row.record_id, d.row.title, d.row.original_title,
                                     d.row.area, d.row.url], 3):
            calendar.write_string(i, col, value, body)
        calendar.set_row(i, 60)
    calendar.freeze_panes(1, 3)
    calendar.autofilter(0, 0, max(1, len(report.deadlines)), len(columns)-1)
    effective = wb.add_worksheet("Effective Dates")
    effective.hide_gridlines(2)
    columns = ["Recorded effective date", "Days from snapshot", "English title",
               "Instrument number", "Target law (Japanese)", "Record IDs", "Official URL"]
    strings(effective, 0, columns, header)
    effective.set_row(0, 32)
    for col, width in enumerate([20, 18, 46, 36, 42, 36, 48]):
        effective.set_column(col, col, width)
    for i, n in enumerate(report.effective_dates or (), 1):
        day(effective, i, 0, n.day)
        effective.write_number(i, 1, (n.day - report.as_of).days, number)
        for col, value in enumerate([n.title, n.instrument, n.target, ", ".join(n.record_ids), n.url], 2):
            effective.write_string(i, col, value, body)
        effective.set_row(i, 60)
    last = max(1, len(report.effective_dates or ()))
    effective.autofilter(0, 0, last, len(columns)-1)
    effective.freeze_panes(1, 2)
    effective.merge_range(last + 2, 0, last + 3, 6, EFFECTIVE_NOTE, note)
    scope = ("Source data not evaluated; no coverage claim." if report.effective_dates is None else
             f"{len(report.effective_dates)} eligible records in scope; "
             f"{report.ambiguous_targets} conflicting date groups across monitored data excluded.")
    effective.merge_range(last + 5, 0, last + 6, 6, scope, note)
    # Digital workbook is the full deliverable. Avoid 17-column horizontal
    # tiling and unreadably small type in the default print layout.
    def print_setup(sheet, last_row, last_col, *, overview=False):
        sheet.set_landscape()
        sheet.set_paper(9 if overview else 8)  # A4 / A3
        sheet.set_margins(0.35, 0.35, 0.45, 0.45)
        sheet.fit_to_pages(1, 1 if overview else 0)
        sheet.print_area(0, 0, last_row, last_col)
        if not overview:
            sheet.repeat_rows(0)
        sheet.set_footer("&LJapan Legal Reform Watch&RPage &P of &N")
    print_setup(summary, 23, 5, overview=True)
    print_setup(register, max(1, len(report.rows)), 7)
    print_setup(calendar, max(1, len(report.deadlines)), 7)
    print_setup(effective, last + 6, 6)
    wb.close()
    return out.getvalue()


def render_attachments(report: Report) -> tuple[tuple[str, bytes], ...]:
    stem = f"jlrw-{report.month}-{report.channel.value}"
    result = ((stem + "-briefing.pdf", render_pdf(report)),
              (stem + "-action-register.xlsx", render_xlsx(report)))
    if sum(len(content) for _, content in result) > MAX_ATTACHMENTS_BYTES:
        raise ValueError("Monthly attachment size limit exceeded")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "docs/data/legal_updates.json")
    parser.add_argument("--raw", type=Path, help="Matching raw official-source history for effective dates")
    parser.add_argument("--as-of", required=True, help="Snapshot date in JST, YYYY-MM-DD")
    parser.add_argument("--channel", choices=CHANNELS_BY_VALUE, default="all")
    parser.add_argument("--out-dir", type=Path, required=True, help="Outside repository")
    args = parser.parse_args(argv)
    as_of = strict_iso_date(args.as_of)
    target = args.out_dir.resolve()
    if as_of is None or as_of > datetime.now(JST).date():
        parser.error("invalid or future snapshot date")
    if target == ROOT or ROOT in target.parents:
        parser.error("report previews must be outside the repository")
    items = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        parser.error("expected canonical JSON array")
    raw = json.loads(args.raw.read_text(encoding="utf-8")) if args.raw else None
    if args.raw and not isinstance(raw, list):
        parser.error("expected raw history JSON array")
    report = build_report(items, as_of, CHANNELS_BY_VALUE[args.channel], raw_items=raw)
    attachments = render_attachments(report)
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Preview only; refuse overwrite and do not log the record contents.
    if any((target / name).exists() for name, _ in attachments):
        parser.error("preview output already exists")
    for name, content in attachments:
        with (target / name).open("xb") as handle:
            handle.write(content)
    print(f"month={report.month} records={len(report.rows)} deadlines={len(report.deadlines)} files=2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
