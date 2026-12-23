import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import explainer_pipeline as ep


class DailyReviewTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 23)
        self.queue = {"entries": [
            dict(kind="update", explainer_id=k, verified_at="2026-12-01", reasons=[r])
            for k, r in zip("abcd", ["official_records_changed"] * 2 +
                            ["stage_overtaken:comment_closed", "scheduled_recheck"])]}
        self.articles = {k: dict(status="published", verified_at="2026-12-01") for k in "abcd"}

    def plan(self, day, states=None):
        return ep.update_plan({"dossiers": states or {}}, self.queue, day, self.articles)

    def test_rotation_and_weekly_check(self):
        first = self.plan(self.today)
        self.assertEqual([r["reason"] for r in first[:2]], ["records", "stage"])
        self.assertNotEqual(first[0], self.plan(self.today + timedelta(days=1))[0])
        self.assertEqual(self.plan(date(2026, 12, 28))[1]["reason"], "review")
        self.assertEqual(first, self.plan(self.today))
        self.assertEqual(sum("Review:" in s for s in ep.update_lines(first)), 2)

    def test_exclusions_and_duplicates(self):
        self.queue["entries"] *= 2
        self.assertEqual(len(self.plan(self.today)), 4)
        self.articles["a"]["verified_at"] = "2026-12-22"
        self.assertFalse(self.plan(self.today, {"b": {"stage": "LIVE_VERIFIED", "pr_state": "open"},
                                                "c": {"hold": {"active": True}},
                                                "d": {"stage": "PAGES_DEPLOYED"}}))
        self.queue["entries"][1]["errors"] = ["repair"]
        self.articles["c"]["status"] = "draft"
        self.assertEqual([r["dossier_id"] for r in self.plan(self.today)], ["d"])

    def test_urgent_does_not_take_regular_slots_or_hide_below_reserves(self):
        for n in range(7):
            key = f"urgent-{n}"
            self.articles[key] = self.articles["a"].copy()
            self.queue["entries"].append(dict(kind="update", explainer_id=key, verified_at="2026-12-01",
                                              reasons=["official_records_changed", "stage_overtaken:promulgated",
                                                       "stage_overtaken:effective_date_passed"]))
        result = self.plan(self.today, {"urgent-0": {"hold": {"active": True}}})
        lines = ep.update_lines(result)
        self.assertEqual([row["reason"] for row in result[:6]], ["urgent"] * 6)
        self.assertEqual(sum("Urgent:" in line for line in lines), 6)
        self.assertEqual(sum("Review:" in line for line in lines), 2)
        self.assertNotIn("urgent-0", str(lines))
        self.assertIn("effective_date_passed", str(lines))

    def test_old_verification_and_two_weekly_slots(self):
        self.queue["entries"][1]["reasons"] = ["verification_old"]
        first = self.plan(date(2026, 12, 24))[1]
        second = self.plan(date(2026, 12, 28))[1]
        self.assertEqual({first["dossier_id"], second["dossier_id"]}, {"b", "d"})

    def test_weekly_reservations_do_not_strand_stage_reviews(self):
        for n in range(6):
            key = f"closed-{n}"
            self.articles[key] = self.articles["c"].copy()
            self.queue["entries"].append(dict(self.queue["entries"][2], explainer_id=key))
        seen = {row["dossier_id"] for i in range(11)
                for row in self.plan(self.today + timedelta(days=i))[:2] if row["reason"] == "stage"}
        self.assertEqual(len(seen), 7)
