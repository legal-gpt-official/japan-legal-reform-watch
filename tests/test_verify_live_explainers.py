"""Offline regression tests for the networked read-only explainer verification."""
import html
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_live_explainers as live


class LiveExplainerTests(unittest.TestCase):
    def test_page_checks_require_full_three_language_prose(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            locales = root / "locales"
            docs = root / "docs"
            locales.mkdir()
            dossier = "example-reform"
            item_id = "raw-0123456789abcdef"
            en = {
                "dossier_id": dossier, "status": "published", "title_en": "English law & rule",
                "verified_at": "2026-11-09", "related_item_ids": [item_id],
                "quick_take": {
                    "what_changed": "Change in legal scope.", "who_is_affected": "Affected employers.",
                    "what_to_do_now": "Check compliance."
                },
                "background": {"paragraphs": ["Evidence-based policy background & limits."]},
                "history": {"paragraphs": ["Council examined alternatives."]},
                "next_steps": {
                    "confirmed": [{"text": "Gazette published."}], "expected": ["Review final rule."],
                    "uncertainties": ["Commencement unresolved."]
                },
                "business_impact": {
                    "paragraphs": ["Contracts may change."], "checklist": ["Check applicable scope."]
                },
                "key_dates": [{"label": "Consultation closed."}]
            }
            tr = {
                "ja": {
                    "title": "法律の解説", "quick_take": {
                        "what_changed": "重要な改正", "who_is_affected": "対象事業者",
                        "what_to_do_now": "適用範囲を確認"
                    },
                    "background": ["政策背景と旧制度の限界"], "history": ["審議会の検討"],
                    "next_steps": {
                        "confirmed": ["官報で公表"], "expected": ["最終省令を確認"],
                        "uncertainties": ["施行期日未確定"]
                    },
                    "business_impact": ["委託契約への影響"], "checklist": ["対象を確認"],
                    "key_dates": ["意見募集終了"]
                },
                "zh-Hans": {
                    "title": "法律解读", "quick_take": {
                        "what_changed": "重要修订", "who_is_affected": "适用企业",
                        "what_to_do_now": "确认适用范围"
                    },
                    "background": ["政策背景和旧法限制"], "history": ["专家审议"],
                    "next_steps": {
                        "confirmed": ["官报公布"], "expected": ["核对最终规则"],
                        "uncertainties": ["施行日未定"]
                    },
                    "business_impact": ["合同或受影响"], "checklist": ["确认范围"],
                    "key_dates": ["征求意见结束"]
                },
            }
            (locales / f"{dossier}.json").write_text(
                json.dumps({"translations": tr}, ensure_ascii=False), encoding="utf-8"
            )
            for lang in ("en", "ja", "zh"):
                path = docs / item_id / ("" if lang == "en" else lang) / "index.html"
                path.parent.mkdir(parents=True, exist_ok=True)
                phrases = live.content_fragments(en, None if lang == "en" else tr["ja" if lang == "ja" else "zh-Hans"])
                path.write_text("<html>" + " ".join(phrases) + "</html>", encoding="utf-8")
            with mock.patch.object(live, "LOCALE_DIR", locales), mock.patch.object(live, "DOCS_DIR", docs):
                # The renderer collapses whitespace in JSON before escaping.
                # Keep generated HTML fixed and alter only canonical whitespace.
                en["title_en"] = "  English law  & rule "
                en["quick_take"]["what_changed"] = "Change\t in legal scope."
                en["background"]["paragraphs"][0] = "Evidence-based policy  background & limits.\n"
                en["business_impact"]["paragraphs"][0] = "Contracts may\u00a0change."
                tr["ja"]["history"][0] = " 審議会の検討 "
                (locales / f"{dossier}.json").write_text(
                    json.dumps({"translations": tr}, ensure_ascii=False), encoding="utf-8"
                )
                targets, errors = live.page_checks([en])
                self.assertEqual((len(targets), errors), (3, []))
                # A real English word change is still rejected, even when whitespace differs.
                en["background"]["paragraphs"][0] = "Evidence-based policy  background & exceptions."
                bad_targets, bad_errors = live.page_checks([en])
                self.assertEqual(len(bad_targets), 2)
                self.assertEqual(len(bad_errors), 1)
                self.assertIn("stale", bad_errors[0])
                en["background"]["paragraphs"][0] = "Evidence-based policy  background & limits.\n"
                self.assertGreater(len(targets[0][1]), 10)
                # A stale history paragraph must fail despite unchanged title and quick take.
                ja_path = docs / item_id / "ja" / "index.html"
                ja_path.write_text(
                    ja_path.read_text(encoding="utf-8").replace("審議会の検討", "旧審議会の記載"),
                    encoding="utf-8",
                )
                targets, errors = live.page_checks([en])
                self.assertEqual(len(targets), 2)
                self.assertEqual(len(errors), 1)
                self.assertIn("stale", errors[0])


    def test_verify_never_accepts_http_200_with_wrong_article(self):
        with mock.patch.object(live, "fetch_and_match", side_effect=lambda item: (item[0], "HTTP 200 but expected title missing")):
            errors = live.verify([("https://example.test/a", "expected-title")], attempts=1, delay=0)
        self.assertEqual(set(errors), {"https://example.test/a"})

    def test_http_200_rejects_stale_body_even_if_title_and_quick_take_match(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, n):
                return b"<html>current title current quick_take OLD legal history</html>"

        with mock.patch.object(live.urllib.request, "urlopen", return_value=Response()):
            url, error = live.fetch_and_match((
                "https://example.test/u/raw-0123456789abcdef/",
                ("current title", "current quick_take", "NEW legal history"),
            ))
        self.assertEqual(url, "https://example.test/u/raw-0123456789abcdef/")
        self.assertIn("full canonical explainer prose", error)


    def test_version_digest_covers_both_translations(self):
        self.assertEqual(live.dossier_version({"a": 1, "b": 2}, {"ja": "a", "zh": "b"}),
                         live.dossier_version({"b": 2, "a": 1}, {"zh": "b", "ja": "a"}))
        self.assertNotEqual(live.dossier_version({"a": 1}, {"ja": "a", "zh": "b"}),
                            live.dossier_version({"a": 1}, {"ja": "a", "zh": "c"}))

    def test_no_work_is_success_but_verifies_no_dossiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            with mock.patch.object(live, "EN_DIR", Path(tmp)):
                self.assertEqual(live.main(["--report", str(report)]), 1)
                self.assertEqual(json.loads(report.read_text())["outcome"], "FAILED")
                self.assertEqual(live.main(["--allow-no-work", "--report", str(report)]), 0)
                data = json.loads(report.read_text())
                self.assertEqual(data["outcome"], "NO_WORK")
                self.assertEqual(data["dossiers_verified"], [])
                with self.assertRaises(ValueError):
                    live.main(["--dossiers", "missing", "--report", str(report)])

    def test_existing_dossier_without_targets_is_failure(self):
        with mock.patch.object(live, "recent_dossiers", return_value=[{"dossier_id": "a"}]), \
                mock.patch.object(live, "page_checks", return_value=([], ["a: no generated pages"])):
            self.assertEqual(live.main([]), 1)

    def test_recent_dossier_selection_uses_jst_verification_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "yes.json").write_text(json.dumps({
                "dossier_id": "yes", "status": "published", "verified_at": "2026-11-09"
            }), encoding="utf-8")
            (path / "draft.json").write_text(json.dumps({
                "dossier_id": "draft", "status": "draft", "verified_at": "2026-11-09"
            }), encoding="utf-8")
            with mock.patch.object(live, "EN_DIR", path):
                self.assertEqual([x["dossier_id"] for x in live.recent_dossiers(3, {"yes"})], ["yes"])
                with self.assertRaises(ValueError):
                    live.recent_dossiers(3, {"draft"})


class DossierResultTests(unittest.TestCase):
    def test_dossier_verified_only_when_every_language_url_passed(self):
        dossiers = [{"dossier_id": "a", "related_item_ids": ["raw-0000000000000001"]},
                    {"dossier_id": "b", "related_item_ids": ["raw-0000000000000002"]}]
        targets = [(f"{live.HOST}/u/raw-000000000000000{n}/{s}", ()) for n in (1, 2) for s in ("", "ja/", "zh/")]
        errors = {f"{live.HOST}/u/raw-0000000000000002/zh/": "HTTP 404"}
        self.assertEqual(live.dossier_results(dossiers, targets, errors, []),
                         {"dossiers_verified": ["a"], "dossiers_failed": ["b"]})
        self.assertEqual(live.dossier_results(dossiers, targets, {}, ["a: missing locale bundle"])["dossiers_failed"], ["a"])
        self.assertEqual(live.dossier_results(dossiers, targets[:-1], {}, [])["dossiers_verified"], ["a"])
        duplicate = [{"dossier_id": "a", "related_item_ids": ["raw-0000000000000001"]},
                     {"dossier_id": "b", "related_item_ids": ["raw-0000000000000001"]}]
        self.assertEqual(live.dossier_results(duplicate, targets, {}, [])["dossiers_verified"], [])

    def test_main_fails_when_a_language_target_is_absent(self):
        dossier = {"dossier_id": "a", "related_item_ids": ["raw-0000000000000001"]}
        targets = [(f"{live.HOST}/u/raw-0000000000000001/{suffix}", ()) for suffix in ("", "ja/")]
        with mock.patch.object(live, "recent_dossiers", return_value=[dossier]), \
                mock.patch.object(live, "page_checks", return_value=(targets, [])), \
                mock.patch.object(live, "verify", return_value={}):
            self.assertEqual(live.main(["--allow-no-work"]), 1)


if __name__ == "__main__":
    unittest.main()
