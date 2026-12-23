"""Offline tests for conservative regulatory milestone selection."""
from datetime import date
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import regulatory_milestones as m
from alert_common import Channel, ALL_AREAS

TODAY = date(2026, 11, 30)


def law(rid="a", effect="2026-12-07", **extra):
    row = dict(id=rid, source_name=m.LAW_SOURCE, source_url="https://laws.e-gov.go.jp/law/123",
               first_seen_at="2026-11-28",
               raw_summary="対象法令: 対象法; 法令番号: 令和元年法律第一号; 改正法令: 対象法の一部を改正する法律; 改正法令番号: 令和八年法律第二号; 公布日: 2026-11-01; 施行日: " + effect)
    row.update(extra)
    return row


def public(rid="a", area="Energy"):
    return dict(id=rid, title_en="Amendment " + rid, area=area)


class TestMilestones(unittest.TestCase):
    def test_reminders_exact_days_and_source_record(self):
        for day in ("2026-11-30", "2026-12-07", "2026-12-30", "2027-01-29", "2027-02-28"):
            result = m.build_monitor([law(effect=day)], [public()], [], TODAY)
            self.assertEqual(len(result.notices), 1)
            self.assertEqual(result.notices[0].day.isoformat(), day)
            self.assertEqual(result.notices[0].target, "対象法")
        for day in ("2026-11-29", "2026-12-01", "2027-03-01", "2026-12-07 tentative", "未定"):
            self.assertFalse(m.build_monitor([law(effect=day)], [public()], [], TODAY).notices)

    def test_reject_nonofficial_unpublished_and_draft(self):
        for rec in (law(source_url="https://laws.e-gov.go.jp.example.com/law"),
                    law(source_url="http://laws.e-gov.go.jp/law"),
                    law(source_name="e-Gov Public Comment (意見募集案件一覧)"),
                    law(raw_summary=law()["raw_summary"] + "; 施行日: 2026-12-07")):
            self.assertFalse(m.build_monitor([rec], [public()], [], TODAY).notices)
        self.assertFalse(m.build_monitor([law()], [], [], TODAY).notices)

    def test_conflicting_dates_not_collapsed_into_one(self):
        result = m.build_monitor([law(), law("b", "2026-12-30")], [public(), public("b")], [], TODAY)
        self.assertEqual(result.ambiguous_targets, 1)
        self.assertFalse(result.notices)

    def test_same_date_deduplicated_and_channel_scope(self):
        rows = [public(), public("b", "Finance")]
        result = m.build_monitor([law(), law("b")], rows, [], TODAY)
        self.assertEqual(len(result.notices), 1)
        index = {r["id"]: r for r in rows}
        self.assertEqual(len(result.for_channel(Channel("finance", "Finance", "Finance"), index)), 1)
        self.assertEqual(len(result.for_channel(ALL_AREAS, index)), 1)
        self.assertFalse(result.for_channel(Channel("other", "Other", "Other"), index))

    def test_exact_link_to_earlier_bill_not_hypothetical_status(self):
        bill = dict(id="old", source_name="House of Representatives (衆議院) 議案情報",
                    title_ja="対象法の一部を改正する法律案",
                    raw_summary="閣法; 審議状況: 成立; 提出回次: 221; 番号: 4",
                    first_seen_at="2026-10-01", source_url="https://www.shugiin.go.jp/old")
        rec = law()
        rows = [public()]
        result = m.build_monitor([rec, bill], rows, rows, TODAY)
        progress = [n for n in result.notices if n.kind == "progress"]
        self.assertEqual(len(progress), 1)
        self.assertEqual(progress[0].related_url, bill["source_url"])
        self.assertFalse([n for n in m.build_monitor([rec, bill], rows, [], TODAY).notices if n.kind == "progress"])
        bill["title_ja"] = "別の法律案"
        self.assertFalse([n for n in m.build_monitor([rec, bill], rows, rows, TODAY).notices if n.kind == "progress"])


    def test_calendar_includes_non_reminder_dates_and_excludes_progress(self):
        result = m.build_monitor([law(effect="2026-12-01")], [public()], [public()], TODAY, calendar_days=90)
        self.assertEqual([n.kind for n in result.notices], ["effective"])
        self.assertEqual(result.notices[0].day.isoformat(), "2026-12-01")

    def test_diet_status_comparison_requires_exact_identity_and_distinct_days(self):
        url = "https://www.shugiin.go.jp/internet/itdb_gian.nsf/html/gian/keika/bill.htm"
        def bill(rid, status, seen, **extra):
            row = dict(id=rid, source_name=m.DIET_SOURCE, title_ja="対象法案", source_url=url,
                       first_seen_at=seen, raw_summary=f"閣法; 審議状況: {status}; 提出回次: 221; 番号: 4")
            row.update(extra)
            return row
        a = bill("a", "審議中", "2026-11-20")
        b = bill("b", "成立", "2026-11-30")
        published = [public("a"), public("b")]
        def notices(raw, new=None):
            return m.build_monitor(raw, published, [public("b")] if new is None else new, TODAY).notices
        result = notices([a, b])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].kind, "diet_status")
        self.assertIn("Enacted", result[0].current_status)
        self.assertIn("Under deliberation", result[0].previous_status)
        self.assertEqual(result[0].previous_observed.isoformat(), "2026-11-20")
        self.assertFalse(notices([a, b], []))
        self.assertFalse(notices([a, dict(b, first_seen_at="2026-11-20")]))
        self.assertFalse(notices([a, dict(b, title_ja="別法案")]))
        self.assertFalse(notices([a, dict(b, source_url="https://www.shugiin.go.jp/list")]))
        self.assertFalse(notices([a, b, bill("c", "撤回", "2026-11-30")]))
        self.assertFalse(notices([a, b, bill("c", "不明", "2026-11-29")]))
        self.assertFalse(notices([a, bill("b", "提出", "2026-11-30")]))
