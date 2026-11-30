"""Monthly report regression tests; no external service or real email."""
from __future__ import annotations
import importlib.util
import io
import sys
import unittest
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import monthly_regulatory_report as m
from alert_common import ALL_AREAS, Channel

AS_OF = date(2026, 11, 30)


def item(id, **kwargs):
    row = dict(id=id, title_en="Title " + id, title_ja="日本語の表題",
               area="Energy / Environment", impact_level="Medium",
               stage="Draft", published_at="2026-09-01", first_seen_at="2026-10-01",
               summary_source="claude", summary_en="Summary", business_impact_en="Impact",
               recommended_action_en="Consider scope", source_url="https://example.org/law")
    row.update(kwargs)
    return row


class TestSelection(unittest.TestCase):
    def test_calendar_month_and_year_boundary(self):
        self.assertEqual(m.previous_month(date(2027, 1, 1)),
                         (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(m.previous_month(date(2024, 3, 1))[1], date(2024, 2, 29))

    def test_selection_uses_detection_and_not_publication_date(self):
        rows = [item("a"), item("b", first_seen_at="2026-10-31"),
                item("old", first_seen_at="2026-09-30", published_at="2026-10-01"),
                item("new", first_seen_at="2026-11-01"), item("missing", first_seen_at=None)]
        self.assertEqual([r.record_id for r in m.build_report(rows, AS_OF).rows], ["a", "b"])

    def test_priority_and_channel(self):
        rows = [item("low", impact_level="Low"), item("unknown", impact_level=["High"]),
                item("high", impact_level="High"), item("other", area="Other")]
        report = m.build_report(rows, AS_OF, Channel("energy", "Energy", "Energy / Environment"))
        self.assertEqual([r.record_id for r in report.rows], ["high", "low", "unknown"])
        self.assertEqual(report.impact_counts, {"High":1, "Medium":0, "Low":1, "Unclassified":1})

    def test_only_trusted_open_consultation_dates_and_current_snapshot(self):
        base = {"stage": "Public Comment Open", "first_seen_at": "2026-11-01"}
        rows = [item("open", **base, comment_deadline="2027-02-28"),
                item("today", **base, comment_deadline="2026-11-30"),
                item("late", **base, comment_deadline="2027-03-01"),
                item("past", **base, comment_deadline="2026-11-29"),
                item("closed", stage="Public Comment Closed", comment_deadline="2026-12-01"),
                item("commencement", stage="Enacted", comment_deadline="2026-12-01")]
        report = m.build_report(rows, AS_OF)
        self.assertEqual([d.row.record_id for d in report.deadlines], ["today", "open"])
        self.assertEqual(report.deadlines[-1].days_left, 90)

    def test_effective_calendar_optional_and_separate_from_consultations(self):
        row = item("a")
        raw = dict(id="a", source_name="e-Gov Law Search (法令更新一覧)",
                   source_url="https://laws.e-gov.go.jp/law/123",
                   raw_summary="対象法令: 対象法; 法令番号: 令和元年法律第一号; 公布日: 2026-10-01; 施行日: 2026-12-01")
        self.assertIsNone(m.build_report([row], AS_OF).effective_dates)
        report = m.build_report([row], AS_OF, raw_items=[raw])
        self.assertEqual(len(report.effective_dates), 1)
        self.assertEqual(report.effective_dates[0].day.isoformat(), "2026-12-01")
        self.assertFalse(report.deadlines)
        self.assertEqual(m.build_report([row], AS_OF, raw_items=[]).effective_dates, ())
        self.assertEqual(m.build_report([row], AS_OF, Channel("other", "Other", "Other"),
                                        raw_items=[raw]).effective_dates, ())

    def test_duplicate_rejected_and_row_can_appear_in_both_sections(self):
        x = item("a", stage="Public Comment Open", comment_deadline="2026-12-01")
        report = m.build_report([x], AS_OF)
        self.assertEqual(len(report.rows), 1)
        self.assertEqual(len(report.deadlines), 1)
        with self.assertRaises(ValueError):
            m.build_report([x, x], AS_OF)

    def test_unsafe_url_and_rule_based_analysis_removed(self):
        row = m.build_report([item("a", summary_source="rule_based",
                             source_url="javascript:alert(1)")], AS_OF).rows[0]
        self.assertEqual((row.url, row.summary, row.business_impact, row.suggested_action),
                         ("", "", "", ""))


@unittest.skipUnless(all(importlib.util.find_spec(p) for p in ("reportlab", "xlsxwriter", "pypdf")),
                     "install requirements-reports.txt for document-rendering tests")
class TestDocuments(unittest.TestCase):
    def test_pdf_valid_and_no_unconfirmed_calendar_claim(self):
        from pypdf import PdfReader
        report = m.build_report([item("a", title_en="Title & <test>")], AS_OF)
        data = m.render_pdf(report)
        self.assertTrue(data.startswith(b"%PDF-"))
        text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
        self.assertIn("Monthly regulatory intelligence", text)
        self.assertIn("Title & <test>", text)
        self.assertIn("not a statutory commencement", text)
        self.assertIn("Consider scope", text)

    def test_xlsx_no_untrusted_formulas_and_has_all_rows(self):
        rows = [item(str(i), title_en="=HYPERLINK(\"bad\")") for i in range(30)]
        report = m.build_report(rows, AS_OF)
        data = m.render_xlsx(report)
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            sheet = ElementTree.fromstring(z.read("xl/worksheets/sheet2.xml"))
            self.assertEqual(len(sheet.findall(".//s:row", ns)), 31)
            self.assertFalse(sheet.findall(".//s:f", ns))
            self.assertIn("HYPERLINK", z.read("xl/sharedStrings.xml").decode())
            self.assertTrue(sheet.findall(".//s:dataValidation", ns))

    def test_same_snapshot_produces_identical_attachment_bytes(self):
        report = m.build_report([item("a")], AS_OF)
        self.assertEqual(m.render_attachments(report), m.render_attachments(report))

    def test_effective_calendar_sheet_and_unavailable_disclosure(self):
        report = m.build_report([], AS_OF)
        with zipfile.ZipFile(io.BytesIO(m.render_xlsx(report))) as z:
            self.assertIn("Effective Dates", z.read("xl/workbook.xml").decode())
            self.assertIn("Source data not evaluated", z.read("xl/sharedStrings.xml").decode())
        from pypdf import PdfReader
        text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(m.render_pdf(report))).pages)
        self.assertIn("Effective-date source data not evaluated", text)

    def test_print_settings_bound_horizontal_pages_and_repeat_header(self):
        report = m.build_report([item("a")], AS_OF)
        with zipfile.ZipFile(io.BytesIO(m.render_xlsx(report))) as z:
            ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            wb = ElementTree.fromstring(z.read("xl/workbook.xml"))
            names = wb.findall(".//s:definedName", ns)
            areas = {int(n.get("localSheetId")):n.text for n in names if n.get("name") == "_xlnm.Print_Area"}
            self.assertEqual(set(areas), {0,1,2,3})
            self.assertIn("$A$1:$H$2", areas[1])
            titles = [n for n in names if n.get("name") == "_xlnm.Print_Titles"]
            self.assertEqual(len(titles), 3)
            for i in range(1,5):
                sheet = ElementTree.fromstring(z.read(f"xl/worksheets/sheet{i}.xml"))
                setup = sheet.find("s:pageSetup",ns)
                self.assertEqual(setup.get("orientation"), "landscape")
                self.assertEqual(setup.get("fitToWidth", "1"), "1")
                if i > 1:
                    self.assertEqual(setup.get("fitToHeight"), "0")

    def test_empty_month_still_has_valid_attachments(self):
        from pypdf import PdfReader
        attachments = m.render_attachments(m.build_report([], AS_OF))
        self.assertEqual(len(attachments), 2)
        self.assertTrue(PdfReader(io.BytesIO(attachments[0][1])).pages)
        with zipfile.ZipFile(io.BytesIO(attachments[1][1])) as z:
            self.assertIsNone(z.testzip())
