"""data/authored_summaries.json: applied free of charge, never overwritten.

No network: every provider entry point is patched to fail the test when used.
"""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import authored_summaries as au  # noqa: E402
import quality_audit as qa  # noqa: E402
import requeue  # noqa: E402
import summarize_updates as su  # noqa: E402
import translate_updates as tu  # noqa: E402

ITEM_ID = "raw-0000000000000001"
RAW = {"id": ITEM_ID, "title_ja": "試験法の一部を改正する法律案", "source_url": "https://www.example.go.jp/a",
       "source_name": "House of Representatives (衆議院) 議案情報", "raw_summary": "審議状況：成立",
       "raw_content_hash": "a" * 64}
ENTRY = {
    "raw_content_hash": "a" * 64, "written_at": "2026-12-28", "sources": ["https://www.example.go.jp/law"],
    "provisions": "1条", "unverified": "なし", "confidence": "high",
    "en": {"title_en": "Act Amending the Test Act", "summary_en": "Authored summary.",
           "business_impact_en": "Authored impact.", "recommended_action_en": "Authored action."},
    "ja": {"summary_ja": "用意した要約。", "business_impact_ja": "用意した影響。", "recommended_action_ja": "用意した対応。"},
    "zh": {"title": "公开征求意见：修订《测试法》的草案", "summary": "预先撰写的摘要。",
           "business_impact": "预先撰写的影响。", "recommended_action": "预先撰写的建议。"},
}


def published_item(**changes) -> dict:
    item = {
        "id": ITEM_ID, "title_en": "Old title", "title_ja": RAW["title_ja"], "area": "Other",
        "stage": "Public Comment Open", "impact_level": "Low", "summary_en": "Old.", "business_impact_en": "Old.",
        "recommended_action_en": "Old.", "source_name": RAW["source_name"], "source_url": RAW["source_url"],
        "published_at": "2026-12-01", "last_checked": "2026-12-28", "relevance_score": 10,
        "summary_source": "claude", "confidence": "medium", "ai_notes": "", "summarized_at": "2026-12-02T00:00:00Z",
        "summary_model": "old-model", "summary_ja": "旧。", "business_impact_ja": "旧。",
        "recommended_action_ja": "旧。", "summary_ja_source": "claude",
        "ja_summarized_at": "2026-12-02T00:00:00Z", "ja_summary_model": "old-model",
    }
    item.update(changes)
    return item


class PipelineTests(unittest.TestCase):
    """The real Stage 3 and Stage 4 entry points, with an API key present."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.published = self.dir / "legal_updates.json"
        self.write("raw.json", [RAW])
        self.write("authored.json", {ITEM_ID: ENTRY})
        self.write("requeue.json", {
            "created_at": "2099-01-01T00:00:00Z", "english": [ITEM_ID], "english_title": [ITEM_ID],
            "japanese": [ITEM_ID], "zh-Hans": [ITEM_ID]})
        self.write("legal_updates.json", [published_item()])
        forbidden = mock.Mock(side_effect=AssertionError("a model was called"))
        patches = [
            mock.patch.object(au, "AUTHORED_PATH", self.dir / "authored.json"),
            mock.patch.object(requeue, "REQUEUE_PATH", self.dir / "requeue.json"),
            mock.patch.object(requeue, "AUTO_REQUEUE_PATH", self.dir / "none.json"),
            mock.patch.multiple(su, INPUT_PATH=self.published, OUTPUT_PATH=self.published,
                                RAW_PATH=self.dir / "raw.json", EVIDENCE_PATH=self.dir / "none.json",
                                CACHE_PATH=self.dir / "summary_cache.json", BEFORE_AI_PATH=self.dir / "before.json",
                                provider_client=forbidden, provider_api_key_available=lambda model: True),
            mock.patch.multiple(tu, INPUT_PATH=self.published, OUTPUT_PATH=self.published,
                                CACHE_PATH=self.dir / "translation_cache.json",
                                provider_client=forbidden, provider_api_key_available=lambda model: True),
            mock.patch.object(su, "setup_logging"), mock.patch.object(tu, "setup_logging"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.forbidden = forbidden

    def write(self, name, data):
        (self.dir / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def item(self) -> dict:
        return json.loads(self.published.read_text(encoding="utf-8"))[0]

    def run_daily(self) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(su.main(["--all-items", "--english-only", "--parallel", "4"]), 0)
            self.assertEqual(su.main(["--all-items", "--japanese-only", "--parallel", "4"]), 0)
            self.assertEqual(tu.main(["--locale", "zh-Hans", "--parallel", "4"]), 0)
        return out.getvalue()

    def assert_authored(self, item, title=None):
        for field, text in {**ENTRY["en"], **ENTRY["ja"]}.items():
            self.assertEqual(item[field], text)
        self.assertEqual(item["translations"]["zh-Hans"], {**ENTRY["zh"], "title": title or ENTRY["zh"]["title"]})
        self.assertEqual((item["confidence"], item["summary_model"]), ("high", au.AUTHORED_MODEL))

    def test_applied_in_three_languages_without_a_call_even_when_requeued(self):
        self.run_daily()
        self.assert_authored(self.item())
        self.forbidden.assert_not_called()

    def test_second_run_changes_nothing(self):
        self.run_daily()
        first = self.published.read_bytes()
        self.run_daily()
        self.assertEqual(self.published.read_bytes(), first)
        self.forbidden.assert_not_called()

    def test_survives_new_evidence_and_a_stage_change(self):
        """Both move the ordinary cache keys, which would otherwise regenerate the item."""
        self.run_daily()
        item = self.item()
        item["stage"] = "Public Comment Closed"
        self.write("legal_updates.json", [item])
        with mock.patch.object(su, "attach_official_documents", side_effect=lambda raw_by_id, _e: raw_by_id[ITEM_ID].update(
                official_document={"title": "t", "text": "x", "url": "https://www.example.go.jp/d", "digest": "d"})):
            self.run_daily()
        self.assert_authored(self.item(), title="（已结束）公开征求意见：修订《测试法》的草案")
        self.forbidden.assert_not_called()

    def test_changed_source_stops_the_authored_text_and_warns(self):
        self.write("raw.json", [{**RAW, "raw_content_hash": "b" * 64}])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            su.main(["--all-items", "--english-only", "--api-limit", "0"])
        self.assertIn(f"::warning::Authored summary for {ITEM_ID}", out.getvalue())
        self.assertNotEqual(self.item()["summary_en"], ENTRY["en"]["summary_en"])

    def test_chinese_waits_for_the_matching_english(self):
        item = published_item()
        entries = {}
        self.assertEqual(tu.seed_authored_entries([item], entries, "zh-Hans"), set())
        item.update(ENTRY["en"])
        self.assertEqual(tu.seed_authored_entries([item], entries, "zh-Hans"), {ITEM_ID})
        self.assertIsNone(tu.candidate_reason(
            entries[ITEM_ID], tu.compute_source_hash(item, "zh-Hans", tu.PROMPT_VERSION), tu.PROMPT_VERSION))

    def test_an_enacted_bill_shows_the_name_of_the_law(self):
        self.write("authored.json", {ITEM_ID: {**ENTRY, "title_ja": "試験法の一部を改正する法律"}})
        self.run_daily()
        self.assertEqual(self.item()["title_ja"], RAW["title_ja"], "a bill that has not passed keeps its name")
        self.write("legal_updates.json", [published_item(stage="Enacted")])
        self.run_daily()
        self.assertEqual(self.item()["title_ja"], "試験法の一部を改正する法律")
        self.assertEqual(self.item()["summary_ja"], ENTRY["ja"]["summary_ja"])
        self.assertIn("zh-Hans", self.item()["translations"])
        # Stage 2 rebuilds the item from the source title every day.
        self.write("legal_updates.json", [published_item(stage="Enacted")])
        self.run_daily()
        self.assertEqual(self.item()["title_ja"], "試験法の一部を改正する法律")
        self.forbidden.assert_not_called()

    def test_malformed_entries_are_ignored(self):
        broken = copy.deepcopy(ENTRY)
        del broken["zh"]["title"]
        self.write("authored.json", {ITEM_ID: broken})
        self.assertEqual(au.load(), {})
        self.write("authored.json", ["not", "a", "map"])
        self.assertEqual(au.load(), {})


class CommittedTextTests(unittest.TestCase):
    """The committed file itself."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "data" / "authored_summaries.json").read_text(encoding="utf-8"))
        cls.source_titles = {r["id"]: r["title_ja"] for r in json.loads(
            (ROOT / "data" / "raw_items.json").read_text(encoding="utf-8"))}

    def test_every_entry_is_well_formed_and_within_the_limits(self):
        self.assertEqual(set(au.load()), set(self.data))
        for item_id, entry in self.data.items():
            with self.subTest(item_id):
                if "title_ja" in entry:
                    self.assertEqual(entry["title_ja"] + "案", self.source_titles[item_id])
                self.assertTrue(entry["sources"])
                self.assertTrue(all(u.startswith("https://") for u in entry["sources"]))
                self.assertTrue(su.valid_result({**entry["en"], "confidence": entry["confidence"], "ai_notes": ""}))
                self.assertLessEqual(len(entry["en"]["title_en"]), 110)
                self.assertFalse(any(qa.JP_RE.search(v) for v in entry["en"].values()))
                self.assertTrue(su.valid_japanese_result(entry["ja"]))
                self.assertLessEqual(len(entry["ja"]["summary_ja"]), 300)
                self.assertLessEqual(len(entry["ja"]["business_impact_ja"]), 200)
                self.assertLessEqual(len(entry["ja"]["recommended_action_ja"]), 200)
                zh = tu.normalized_fields(entry["zh"])
                self.assertEqual(tu.title_quality_errors(zh["title"]), [])
                self.assertFalse(any(qa.KANA_RE.search(v) for v in zh.values()))

    def test_consultation_texts_stay_true_after_the_deadline(self):
        for item_id, entry in self.data.items():
            with self.subTest(item_id):
                self.assertFalse(qa.stale_open_en(" ".join(entry["en"].values())))
                self.assertIsNone(qa.STALE_OPEN_JA_RE.search(" ".join(entry["ja"].values())))
                self.assertIsNone(qa.STALE_OPEN_ZH_RE.search(" ".join(entry["zh"].values())))


if __name__ == "__main__":
    unittest.main()
