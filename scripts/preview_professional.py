"""Build review-only Professional samples from one current checkout, offline.

Never calls Stripe, Resend, AI or a web service. No generated files enter the
repository. This is a demonstration of current snapshot data, not mail history.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from alert_common import ALL_AREAS, CHANNELS_BY_VALUE, JST, strict_iso_date
import send_alert_digests as sad
from alert_explainers import for_channel, select_features
from regulatory_milestones import build_monitor
from monthly_regulatory_report import build_report, render_attachments

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "ja", "zh-Hans")
SAMPLE_NOTE = {
    "en": "REVIEW SAMPLE — current snapshot, not an email previously delivered. Three-day detection window; delivery history intentionally ignored. Subscription management disabled.",
    "ja": "確認用サンプル — 現時点のデータによる見本であり、過去に配信したメールではありません。直近3日の検出情報を使用し、配信履歴は考慮しません。契約管理リンクは無効です。",
    "zh-Hans": "审核样本 — 基于当前数据快照，并非以往实际发送的邮件。采用最近三天的监测记录，不考虑发送历史。订阅管理链接已禁用。",
}


def load_array(path: Path) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
        raise ValueError("expected JSON object array")
    ids = [r.get("id") for r in value]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("missing/duplicate IDs in source data")
    return value


def mark_html(body: str, lang: str) -> str:
    from html import escape
    # Insert before the first container without depending on its CSS.
    pos = body.find(">", body.find("<body"))
    if "<body" not in body or pos == -1:
        raise ValueError("unexpected rendered HTML")
    banner = '<p role="note" style="padding:16px;background:#fff4d7;color:#593f13;font-weight:bold">' + escape(SAMPLE_NOTE[lang]) + "</p>"
    return body[:pos+1] + banner + body[pos+1:]


def preview_daily(items, raw, as_of: date, channel=ALL_AREAS, *, root: Path = ROOT):
    # Ignore live delivery state deliberately, without modifying it.
    fresh = sad.select_new_items(items, set(), as_of)
    deadlines = sad.select_deadlines(items, as_of)
    index = {r["id"]: r for r in items}
    monitor = build_monitor(raw, items, fresh, as_of)
    digest = sad.build_digest(channel, fresh, deadlines)
    digest.milestones = monitor.for_channel(channel, index)
    features = select_features(items, as_of, raw_items=raw, root=root)
    digest.features = for_channel(features, channel, index)
    files = {}
    for lang in LANGS:
        if lang == "en":
            body = sad.render_html(digest, as_of, "")
            plain = sad.render_text(digest, as_of, "")
        else:
            _, body, plain = sad.render_localized(
                digest, as_of, "", lang, sad.prioritized_items,
                sad.impact_bucket, sad.IMPACT_BUCKETS,
                sad.MAX_NEW_ITEMS_PER_EMAIL, sad.MAX_DEADLINES_PER_EMAIL)
        files[f"daily-{lang}.html"] = mark_html(body, lang).encode("utf-8")
        files[f"daily-{lang}.txt"] = (SAMPLE_NOTE[lang] + "\n\n" + plain).encode("utf-8")
    return files, {"daily_items":len(digest.new_items), "consultations":len(digest.deadlines),
                   "milestones":len(digest.milestones), "features":len(digest.features)}


def validate_documents(files: Mapping[str, bytes], report) -> dict[str, Any]:
    import io
    import zipfile
    from xml.etree import ElementTree as ET
    from pypdf import PdfReader
    pdf = next(v for k,v in files.items() if k.endswith(".pdf"))
    xlsx = next(v for k,v in files.items() if k.endswith(".xlsx"))
    pages = PdfReader(io.BytesIO(pdf)).pages
    if not pages:
        raise ValueError("empty PDF")
    text = "\n".join(p.extract_text() or "" for p in pages)
    if report.month not in text or "Monthly regulatory intelligence" not in text:
        raise ValueError("PDF identity mismatch")
    ns = {"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        if z.testzip() is not None:
            raise ValueError("corrupt workbook")
        workbook = ET.fromstring(z.read("xl/workbook.xml"))
        names = [n.get("name") for n in workbook.findall(".//s:sheet", ns)]
        if names != ["Overview","Action Register","Consultation Calendar","Effective Dates"]:
            raise ValueError("unexpected workbook sheets")
        for sheet_no, expected in ((2, len(report.rows)), (3, len(report.deadlines))):
            sheet = ET.fromstring(z.read(f"xl/worksheets/sheet{sheet_no}.xml"))
            rows = sheet.findall(".//s:sheetData/s:row", ns)
            if len(rows) != expected + 1 or sheet.findall(".//s:f", ns):
                raise ValueError("worksheet count/formula mismatch")
        effective = ET.fromstring(z.read("xl/worksheets/sheet4.xml"))
        rows = effective.findall(".//s:sheetData/s:row",ns)
        count = len(report.effective_dates or ())
        record_rows = [row for row in rows if 2 <= int(row.get("r","0")) <= count+1]
        if len(record_rows) != count or effective.findall(".//s:f",ns):
            raise ValueError("effective-date worksheet mismatch")
    return {"pdf_pages":len(pages),"xlsx_sheets":names,"document_structure":"PASS",
            "visual_review":"NOT_RUN"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", required=True, help="Current checkout snapshot date (JST)")
    parser.add_argument("--channel", choices=CHANNELS_BY_VALUE, default="all")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    today = strict_iso_date(args.as_of)
    if today != datetime.now(JST).date():
        parser.error("use current JST date; the input is a current snapshot, not a historical reconstruction")
    out = args.out_dir.resolve()
    if out == ROOT or ROOT in out.parents or out.exists():
        parser.error("use a new, nonexistent directory outside the repository")
    items = load_array(ROOT/"docs/data/legal_updates.json")
    raw = load_array(ROOT/"data/raw_items.json")
    channel = CHANNELS_BY_VALUE[args.channel]
    files, daily = preview_daily(items, raw, today, channel)
    report = build_report(items, today, channel, raw_items=raw)
    monthly = dict(render_attachments(report))
    validation = validate_documents(monthly,report)
    files.update(monthly)
    result = {"as_of":today.isoformat(),"channel":channel.value,
              "published_count":len(items),"raw_count":len(raw),
              "daily":daily,"report_month":report.month,"report_records":len(report.rows),
              "report_consultations":len(report.deadlines),"report_effective_dates":len(report.effective_dates or ()),
              **validation,"production_ready":False,"published":False,"sent":False,
              "files":{k:{"bytes":len(v),"sha256":hashlib.sha256(v).hexdigest()} for k,v in sorted(files.items())}}
    # No customer addresses, subscription state or private data read.
    out.mkdir(parents=True,mode=0o700)
    for name,value in files.items():
        with (out/name).open("xb") as f:
            f.write(value)
    with (out/"review-manifest.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="files"},ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
