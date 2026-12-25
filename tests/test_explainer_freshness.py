"""Offline regressions for summary text that time or the Diet record has overtaken (audit 2026-12-25)."""

from __future__ import annotations

import copy
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
for path in (REPO_ROOT / "scripts", Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import editorial_pages as ed  # noqa: E402
import explainer_pipeline as ep  # noqa: E402
import explainer_state as es  # noqa: E402
import explainers as ex  # noqa: E402
import review_updates as ru  # noqa: E402
from test_explainers import explainer, stamped  # noqa: E402
from test_law_timeline import bill, comment, corpus  # noqa: E402

STATUTE = "就業者負担軽減法律案"


def bill_explainer(stage="bill_submitted", **overrides):
    data = explainer(
        dossier_id="relief-bill", related=("raw-relief",), instrument_type="statute", current_stage=stage,
        instruments=[{"number": "昭和四十年法律第三十三号", "name_ja": "所得税法", "name_en": "Income Tax Act"}],
        key_dates=[{"kind": "bill_submitted", "date": "2026-10-01", "label": "Submitted", "source_ids": ["s1"]}],
        next_steps={"confirmed": [], "expected": [], "uncertainties": ["Passage is not established."]},
        official_sources=[{"id": "s1", "kind": "primary", "publisher": "House of Representatives",
                           "title": "Progress", "url": "https://www.shugiin.go.jp/x.htm",
                           "accessed_at": "2026-10-20"}],
    )
    data.update(overrides)
    return data


class Base(unittest.TestCase):
    def build(self, *extra):
        self.index = ex.OfficialIndex.build(corpus() + list(extra))

    def report(self, data, today=date(2026, 10, 20)):
        return ex.validate_all({data["dossier_id"]: data}, self.index, today)[data["dossier_id"]]


class TestRejectedStage(Base):
    def test_rejected_is_a_settled_statute_stage_everywhere(self):
        self.assertIn("rejected", ex.STATUTE_STAGES)
        self.assertIn("rejected", ex.SETTLED_STAGES)
        self.assertIn("rejected", ex.ENDED_BILL)
        self.assertIn("rejected", es.FORM_STAGES["bill"])
        self.assertIn("rejected", ed.STAGES)
        self.assertIn("rejected", ex.STAGE_LABELS)

    def test_rejected_bill_validates_and_is_not_rechecked_every_fortnight(self):
        self.build(bill("raw-relief", STATUTE, status="参議院議了", kind="参法"))
        data = stamped(self.index, bill_explainer(stage="rejected"))
        report = self.report(data, today=date(2026, 12, 25))
        self.assertEqual(report.errors, [])
        self.assertNotIn("scheduled_recheck", report.warnings)

    def test_rejected_stage_still_contradicts_an_enactment(self):
        self.build(bill("raw-relief", STATUTE, status="成立"))
        data = stamped(self.index, bill_explainer(stage="rejected"))
        self.assertTrue(any("contradicts the official records" in e for e in self.report(data).errors))


class TestDietConcluded(Base):
    def test_pending_stage_with_a_concluded_record_asks_for_a_check(self):
        for status in ("参議院議了", "本院議了", "未了", "撤回"):
            with self.subTest(status):
                self.build(bill("raw-relief", STATUTE, status=status, kind="参法"))
                report = self.report(stamped(self.index, bill_explainer()))
                self.assertEqual(report.errors, [])
                self.assertIn("stage_overtaken:diet_concluded", report.warnings)
                self.assertTrue(any(status in n for n in report.notices))

    def test_pending_record_or_enactment_does_not_trigger_it(self):
        for status in ("衆議院で審議中", "衆議院で閉会中審査"):
            with self.subTest(status):
                self.build(bill("raw-relief", STATUTE, status=status))
                self.assertNotIn("stage_overtaken:diet_concluded",
                                 self.report(stamped(self.index, bill_explainer())).warnings)
        self.build(bill("raw-relief", STATUTE, status="参議院議了"), bill("raw-relief-2", STATUTE, status="成立"))
        data = stamped(self.index, bill_explainer(related_item_ids=["raw-relief", "raw-relief-2"]))
        self.assertNotIn("stage_overtaken:diet_concluded", self.report(data).warnings)

    def test_diet_concluded_is_queued_and_urgent(self):
        self.build(bill("raw-relief", STATUTE, status="参議院議了", kind="参法"))
        data = stamped(self.index, bill_explainer())
        with mock.patch.dict("os.environ", {ex.POLICY_ENV: ""}):
            queue = ex.build_queue(self.index, {}, {data["dossier_id"]: data}, date(2026, 10, 20))
        row = next(r for r in queue["entries"] if r.get("explainer_id") == data["dossier_id"])
        self.assertIn("stage_overtaken:diet_concluded", row["reasons"])


class TestQuickTakeDeadline(Base):
    def consultation(self, verified="2026-11-01"):
        return explainer(
            dossier_id="draft-order", related=("raw-pc-solo",), current_stage="public_comment_open",
            instruments=[{"number": "昭和二十四年政令第三百七十八号", "name_ja": "輸出貿易管理令",
                          "name_en": "Export Trade Control Order"}],
            quick_take={"what_changed": "A draft was published.", "who_is_affected": "Exporters.",
                        "what_to_do_now": "Comments are due by 18 November 2026 at 17:00 JST."},
            key_dates=[{"kind": "other", "date": "2026-11-18", "label": "Public comment deadline",
                        "source_ids": ["s1"]}],
            next_steps={"confirmed": [{"date": "2026-11-18", "text": "Comments must be received by then.",
                                       "source_ids": ["s1"]}], "expected": [], "uncertainties": ["x"]},
            verified_at=verified,
            official_sources=[{"id": "s1", "kind": "primary", "publisher": "e-Gov", "title": "Consultation",
                               "url": "https://public-comment.e-gov.go.jp/x", "accessed_at": verified}],
        )

    def build(self, *extra):
        solo = comment("raw-pc-solo", "「試験命令（案）」に対する意見募集について", deadline="2026/11/18 17:00")
        super().build(solo, *extra)

    def test_boundary_is_the_day_after_the_deadline_in_jst(self):
        self.build()
        data = stamped(self.index, self.consultation())
        on_day = self.report(data, today=date(2026, 11, 18))
        self.assertNotIn("quick_take_deadline_passed", on_day.warnings)
        after = self.report(data, today=date(2026, 11, 19))
        self.assertIn("quick_take_deadline_passed", after.warnings)
        self.assertEqual(after.errors, [])

    def test_a_deadline_already_past_when_verified_is_history_not_an_instruction(self):
        self.build()
        data = stamped(self.index, self.consultation(verified="2026-11-20"))
        self.assertNotIn("quick_take_deadline_passed", self.report(data, today=date(2026, 12, 25)).warnings)

    def test_english_date_house_style(self):
        self.assertEqual(ex.english_date(date(2026, 11, 8)), "8 November 2026")


class TestRetiredCorrection(Base):
    NOTE = {"source": "https://www.shugiin.go.jp/x.htm", "title": "t", "ja": "j", "zh-Hans": "z",
            "en": "Councillors rejected Bill No. 3 on 14 December 2026. Act No. 102 was promulgated on 18 December."}

    def test_correction_dates_take_the_year_forward(self):
        self.assertEqual(ru.correction_dates(self.NOTE["en"]), [date(2026, 12, 14), date(2026, 12, 18)])

    def test_active_correction_is_not_retired(self):
        data = {"verified_at": "2026-11-30"}
        with mock.patch.dict(ru.CORRECTIONS, {("relief-bill", "2026-11-30"): self.NOTE}, clear=True):
            self.assertEqual(ru.retired_corrections("relief-bill", data), [])
            self.assertIsNotNone(ru.correction("relief-bill", data))

    def test_reverified_body_must_carry_the_corrected_facts(self):
        self.build(bill("raw-relief", STATUTE, status="衆議院で審議中"))
        with mock.patch.dict(ru.CORRECTIONS, {("relief-bill", "2026-10-01"): self.NOTE}, clear=True):
            stale = stamped(self.index, bill_explainer())  # re-verified 2026-10-20, body silent
            self.assertIn("correction_not_in_body:2026-10-01", self.report(stale).warnings)
            fixed = copy.deepcopy(stale)
            fixed["history"]["paragraphs"].append(
                "Rejected on 14 December 2026; a separate Act was promulgated on 2026-12-18.")
            self.assertNotIn("correction_not_in_body:2026-10-01", self.report(fixed).warnings)

    def test_correction_not_in_body_is_an_urgent_existing_article(self):
        article = {"status": "published", "verified_at": "2026-12-25"}
        queue = {"entries": [{"kind": "update", "explainer_id": "relief-bill", "verified_at": "2026-12-25",
                              "reasons": ["correction_not_in_body:2026-11-30"]}]}
        ledger = {"dossiers": {"relief-bill": {"stage": "LIVE_VERIFIED"}}}
        plan = ep.update_plan(ledger, queue, date(2026, 12, 25), {"relief-bill": article})
        self.assertEqual(plan[0]["reason"], "urgent")
        self.assertIn("correction_not_in_body:2026-11-30", plan[0]["triggers"])


class TestCiHeadBinding(unittest.TestCase):
    def test_success_on_an_older_head_is_not_the_current_heads_result(self):
        pr = {"number": 7, "head_sha": "b" * 40}
        runs = [{"id": 1, "head_sha": "a" * 40, "pull_requests": [7], "status": "completed",
                 "conclusion": "success", "created_at": "2026-12-24T00:00:00Z"}]
        facts = ep.ci_facts(pr, runs)
        self.assertNotIn("run_id", facts)
        runs.append({"id": 2, "head_sha": "b" * 40, "pull_requests": [7], "status": "in_progress",
                     "conclusion": None, "created_at": "2026-12-23T00:00:00Z"})
        facts = ep.ci_facts(pr, runs)
        self.assertEqual((facts["run_id"], facts["conclusion"]), (2, None))


if __name__ == "__main__":
    unittest.main()


class TestHouseConclusionWording(Base):
    """One House finishing a bill is not the end of the bill (follow-up item 2)."""

    def test_house_conclusion_says_the_overall_outcome_is_open(self):
        for status in ("本院議了", "参議院議了"):
            with self.subTest(status):
                self.build(bill("raw-relief", STATUTE, status=status, kind="参法"))
                notices = self.report(stamped(self.index, bill_explainer())).notices
                text = " ".join(notices)
                self.assertIn("one House has finished", text)
                self.assertIn("does not show whether the bill was passed, rejected or dropped overall", text)
                self.assertNotIn("not concluded or was withdrawn", text)

    def test_lapse_or_withdrawal_is_described_as_the_bill_ending(self):
        for status in ("未了", "撤回"):
            with self.subTest(status):
                self.build(bill("raw-relief", STATUTE, status=status, kind="参法"))
                text = " ".join(self.report(stamped(self.index, bill_explainer())).notices)
                self.assertIn("not concluded or was withdrawn", text)
                self.assertNotIn("one House has finished", text)


class TestDateForms(unittest.TestCase):
    """Deadlines are found however EN, JA and ZH text writes them (follow-up item 4)."""

    WHEN = date(2026, 11, 20)

    def test_written_forms_are_recognised(self):
        for text in ("by 20 November 2026", "by November 20, 2026", "until 2026-11-20", "2026/11/20 16:00",
                     "2026年11月20日16時まで", "令和8年11月20日", "令和八年11月20日",
                     "２０２６年１１月２０日まで", "截止于2026年11月20日"):
            with self.subTest(text):
                self.assertTrue(ex.date_mentioned(text, self.WHEN))

    def test_month_day_without_year_only_when_allowed_and_not_another_year(self):
        self.assertFalse(ex.date_mentioned("11月20日まで", self.WHEN))
        self.assertTrue(ex.date_mentioned("意見は11月20日まで", self.WHEN, allow_without_year=True))
        self.assertTrue(ex.date_mentioned("意见须在１１月２０日前提交", self.WHEN, allow_without_year=True))
        self.assertFalse(ex.date_mentioned("2025年11月20日", self.WHEN, allow_without_year=True))
        self.assertFalse(ex.date_mentioned("11月2日", self.WHEN, allow_without_year=True))
        self.assertFalse(ex.date_mentioned("21月20日", date(2026, 1, 20), allow_without_year=True))

    def test_other_dates_are_not_mistaken_for_the_deadline(self):
        self.assertFalse(ex.date_mentioned("by 2 November 2026", date(2026, 11, 20)))
        self.assertFalse(ex.date_mentioned("2026年12月20日", date(2026, 11, 20)))

    def test_deadline_labels_in_japanese_and_chinese_count(self):
        data = {"key_dates": [{"kind": "other", "date": "2026-11-20", "label": "意見募集の締切"},
                              {"kind": "other", "date": "2026-12-01", "label": "意见截止"},
                              {"kind": "other", "date": "2026-12-09", "label": "公布"}]}
        self.assertEqual(ex.deadline_dates(data), {date(2026, 11, 20), date(2026, 12, 1)})


class TestLocaleDeadline(unittest.TestCase):
    def test_translated_summary_with_a_passed_deadline_is_noticed(self):
        import explainer_locales as el

        data = {"dossier_id": "draft-order", "verified_at": "2026-11-01",
                "key_dates": [{"kind": "comment_deadline", "date": "2026-11-20", "label": "Deadline"}]}
        bundle = {"translations": {
            "ja": {"quick_take": {"what_to_do_now": "意見は１１月２０日１６時までに提出する。"},
                   "key_dates": ["意見募集の締切"]},
            "zh-Hans": {"quick_take": {"what_to_do_now": "意见征集已于11月20日结束。"}, "key_dates": ["截止"]}}}
        out = el.passed_deadline_warnings(data, bundle, date(2026, 11, 21))
        self.assertEqual(len(out), 2)
        self.assertIn("(ja)", out[0])
        self.assertEqual(el.passed_deadline_warnings(data, bundle, date(2026, 11, 20)), [])
        data["verified_at"] = "2026-11-25"  # verified after the deadline: the text is history
        self.assertEqual(el.passed_deadline_warnings(data, bundle, date(2026, 12, 25)), [])


class TestCorrectionStates(unittest.TestCase):
    """Addenda are checked for legal states, not only dates (follow-up item 3)."""

    def note(self, en, ja="", zh=""):
        return {"en": en, "ja": ja, "zh-Hans": zh, "source": "https://example.go.jp/", "title": "t"}

    def test_promulgation_against_a_bill_stage_is_a_conflict(self):
        n = self.note("Act No. 93 was promulgated on 9 December 2026.", "12月9日に法律第93号として公布された。",
                      "已于2026年12月9日作为第93号法律公布。")
        self.assertEqual(ex.correction_conflicts(n, "bill_submitted", "x"), (["promulgated"], []))
        self.assertEqual(ex.correction_conflicts(n, "promulgated", "x"), ([], []))

    def test_summary_that_still_says_not_enacted_is_flagged(self):
        n = self.note("The order was promulgated on 18 December 2026.", "公布された。", "已公布。")
        conflicts, _ = ex.correction_conflicts(n, "promulgated", "These are proposals, not yet enacted.")
        self.assertEqual(conflicts, ["summary_wording"])

    def test_each_state_has_its_stage(self):
        cases = [("The bill was rejected on 14 December 2026.", "否決された。", "被否决。", "bill_submitted",
                  ["rejected"]),
                 ("The bill was withdrawn.", "撤回された。", "已撤回。", "bill_submitted", ["withdrawn"]),
                 ("The Act took effect on 1 December 2026.", "施行された。", "已施行。", "promulgated", ["in_force"]),
                 ("The consultation closed on 20 November 2026.", "終了した。", "已结束。", "public_comment_open",
                  ["comment_closed"])]
        for en, ja, zh, stage, expected in cases:
            with self.subTest(en):
                self.assertEqual(ex.correction_conflicts(self.note(en, ja, zh), stage, "x")[0], expected)

    def test_languages_that_disagree_go_to_a_person(self):
        n = self.note("The bill was rejected on 14 December 2026.", "成立した。", "被否决。")
        self.assertIn("languages_disagree", ex.correction_conflicts(n, "rejected", "x")[1])

    def test_chinese_gongbu_alone_is_not_read_as_promulgation(self):
        n = self.note("Results were published on 18 December 2026.", "結果が公示された。", "结果已于12月18日公布。")
        self.assertEqual(ex.correction_conflicts(n, "public_comment_closed", "x")[1], [])

    def test_another_instruments_state_is_a_human_decision_unless_the_stage_fits(self):
        n = self.note("Bill No. 3 was rejected; a separate Act No. 102 was promulgated on 18 December 2026.",
                      "否決された。別の法律第102号が公布された。", "被否决，另一部第102号法律已公布。")
        self.assertEqual(ex.correction_conflicts(n, "bill_submitted", "x"), ([], ["mixed_or_other_instrument"]))
        self.assertEqual(ex.correction_conflicts(n, "rejected", "x"), ([], []))


class TestCommencementUnconfirmed(Base):
    """Promulgated with commencement left to a Cabinet Order is neither in force nor 'not in force' (item 1)."""

    def test_stage_label_separates_promulgation_from_commencement(self):
        data = {"current_stage": "promulgated", "key_dates": [{"kind": "promulgated", "date": "2026-12-09"}]}
        self.assertEqual(ex.stage_display_key(data), "promulgated_commencement_unconfirmed")
        self.assertIn("promulgated_commencement_unconfirmed", ex.STAGE_LABELS)
        self.assertEqual(ed.STAGES["promulgated_commencement_unconfirmed"][0], "公布済み・施行日未確認")
        data["key_dates"].append({"kind": "effective", "date": "2027-03-01"})
        self.assertEqual(ex.stage_display_key(data), "promulgated")
        self.assertEqual(ex.stage_display_key({"current_stage": "in_force", "key_dates": []}), "in_force")

    def test_promulgated_without_an_effective_date_is_warned_not_errored(self):
        self.build(bill("raw-relief", STATUTE, status="成立"))
        data = stamped(self.index, bill_explainer(
            stage="promulgated",
            key_dates=[{"kind": "bill_submitted", "date": "2026-10-01", "label": "Submitted", "source_ids": ["s1"]}]))
        report = self.report(data, today=date(2026, 12, 25))
        self.assertIn("commencement_unconfirmed", report.warnings)
        self.assertFalse(any("commencement" in e for e in report.errors))


class TestCasePageDeadline(unittest.TestCase):
    """A deadline read on the e-Gov case page, with source and check date, beats a stale feed record."""

    CASE = {"id": "s2", "kind": "primary", "publisher": "e-Gov", "title": "Consultation case page",
            "url": "https://public-comment.e-gov.go.jp/pcm/detail?CLASSNAME=PCMMSTDETAIL&Mode=0&id=595000001",
            "accessed_at": "2026-10-20"}

    def setUp(self):
        self.index = ex.OfficialIndex.build(corpus())

    def data(self, check=None, source=None, kind="comment_deadline", source_ids=("s1", "s2")):
        d = explainer()
        d["official_sources"].append(dict(source or self.CASE))
        entry = {"kind": kind, "date": "2026-08-01", "label": "Deadline", "source_ids": list(source_ids)}
        if check is not None:
            entry["case_page_check"] = check
        d["key_dates"].append(entry)
        return stamped(self.index, d)

    def report(self, d):
        return ex.validate_all({d["dossier_id"]: d}, self.index, date(2026, 10, 20))[d["dossier_id"]]

    def test_recorded_case_page_check_takes_precedence_and_stays_visible(self):
        report = self.report(self.data({"source_id": "s2", "checked_on": "2026-10-20"}))
        self.assertEqual(report.errors, [])
        self.assertIn("comment_deadline_differs_from_records_case_page_checked:2026-08-01", report.warnings)

    def test_unrecorded_difference_is_still_an_error(self):
        report = self.report(self.data())
        self.assertTrue(any("differs from the e-Gov public comment record" in e for e in report.errors))

    def test_incomplete_or_wrong_records_do_not_count(self):
        cases = {
            "not an object": "2026-10-20",
            "missing check date": {"source_id": "s2"},
            "check date differs from the source's access date": {"source_id": "s2", "checked_on": "2026-10-19"},
            "check date after verification": {"source_id": "s2", "checked_on": "2026-10-21"},
            "source not cited by the date": {"source_id": "s3", "checked_on": "2026-10-20"},
            "law page, not a consultation case page": {"source_id": "s1", "checked_on": "2026-10-20"},
        }
        for name, check in cases.items():
            with self.subTest(name):
                report = self.report(self.data(check))
                self.assertTrue(any("case_page_check" in e for e in report.errors), report.errors)
                self.assertTrue(any("differs from the e-Gov public comment record" in e for e in report.errors))

    def test_other_site_or_non_primary_source_is_refused(self):
        for source in (dict(self.CASE, url="https://www.mhlw.go.jp/x.html"), dict(self.CASE, kind="secondary")):
            with self.subTest(source["url"], kind=source["kind"]):
                report = self.report(self.data({"source_id": "s2", "checked_on": "2026-10-20"}, source=source))
                self.assertTrue(any("case_page_check" in e for e in report.errors), report.errors)

    def test_only_a_comment_deadline_may_carry_it(self):
        report = self.report(self.data({"source_id": "s2", "checked_on": "2026-10-20"}, kind="other"))
        self.assertTrue(any("only allowed on a comment_deadline" in e for e in report.errors))

    def test_matching_deadline_needs_no_check(self):
        d = explainer()
        deadlines = sorted(self.index.comment_deadlines(d["related_item_ids"]))
        self.assertTrue(deadlines)
        d["key_dates"].append({"kind": "comment_deadline", "date": deadlines[0].isoformat(), "label": "Deadline",
                               "source_ids": ["s1"]})
        report = self.report(stamped(self.index, d))
        self.assertFalse(any("comment deadline" in e for e in report.errors), report.errors)
