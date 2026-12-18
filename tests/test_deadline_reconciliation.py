import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from public_comment_deadlines import explainer_deadline_dates, record_deadline


class DeadlineReconciliation(unittest.TestCase):
    def test_exact_midnight_only(self):
        raw = {"comment_deadline": "2026-07-19T00:00:00+09:00"}
        day = date(2026, 7, 19)
        self.assertEqual(explainer_deadline_dates(raw), {day, date(2026, 7, 18)})
        for stamp in ("2026-07-19", "2026-07-19T00:01", "2026-07-19T13:00"):
            self.assertEqual(explainer_deadline_dates({"comment_deadline": stamp}), {day})

    def test_reviewed_result_is_scoped(self):
        raw = dict(source_url="https://public-comment.e-gov.go.jp/servlet/Public?id=195260038",
                   source_type="public_comment_rss", comment_deadline="2026-08-02T13:00")
        self.assertEqual(explainer_deadline_dates(raw), {date(2026, 8, 8)})
        self.assertEqual(record_deadline(raw), "2026-08-08T13:00:00+09:00")
        for change in (dict(source_url="https://example.org/?id=195260038"),
                       dict(source_url=raw["source_url"] + "1"), dict(source_type="other")):
            self.assertEqual(explainer_deadline_dates({**raw, **change}), {date(2026, 8, 2)})
        raw["comment_deadline"] = "2026-08-09T13:00"
        self.assertEqual(explainer_deadline_dates(raw), {date(2026, 8, 9)})
