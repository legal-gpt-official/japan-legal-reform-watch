"""Offline regression checks for editorial updates and search navigation."""
import sys
import unittest
from datetime import date
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_pages as pages
import explainer_pipeline as ep
from review_updates import CORRECTIONS


class EditorialTests(unittest.TestCase):
    def test_notice_before_old_copy_and_revision_expiry(self):
        for (key, verified), update in CORRECTIONS.items():
            data = dict(title_en="original", verified_at=verified, status="published")
            row = dict(id="raw-example", title_en="record", source_url="https://www.meti.go.jp/")
            entry = pages.ex.Published(key, data, pages.ex.Report(key))
            for lang in ("ja", "en", "zh-Hans"):
                page = pages.render_item_page(row, explainer=entry, locale=lang)
                self.assertIn(f'content="{escape(update[lang])}"', page)
                self.assertIn(escape(update["source"]), page)
                self.assertIn("data-nosnippet", page)
                self.assertEqual(page.count("<div"), page.count("</div>"))
                if lang == "ja":
                    self.assertIn(f'<title>{update["title"]}</title>', page)
            queue = {"entries": [dict(kind="update", explainer_id=key, verified_at=verified,
                                      reasons=["scheduled_recheck"])]}
            today = date(2026, 12, 23)
            self.assertEqual(ep.update_plan({}, queue, today, {key: data})[0]["reason"], "urgent")
            self.assertFalse(ep.update_plan({"dossiers": {key: {"pr_state": "open"}}}, queue, today, {key: data}))
            data["verified_at"] = "2026-12-24"
            self.assertFalse(pages.freshness_note(entry, "ja"))

    def test_guide_needs_breadth_and_escapes_titles(self):
        entries = [(f"u/{i}/ja/", "", pages.ex.Published(str(i), {"title_en": title}, pages.ex.Report(str(i))))
                   for i, title in enumerate(["営農型<太陽光>", "電気事業", "太陽電池廃棄物"])]
        self.assertFalse(list(pages.guide_pages(entries[:2])))
        guides = list(pages.guide_pages(entries + entries))
        self.assertEqual(len(guides), 1)
        path, name, page = guides[0]
        self.assertIn("営農型&lt;太陽光&gt;", page)
        self.assertEqual(page.count('href="../../u/0/ja/"'), 1)
        self.assertIn(f'href="../../{path}"', pages.render_japanese_directory(entries, guides))
        self.assertIn(f'href="{pages.SITE_URL}{path}"', page)

    def test_only_fresh_matched_unanswered_demand_in_ready_pool(self):
        today = date(2026, 12, 23)
        report = dict(site="https://updates.legal-gpt.com/", start="2026-11-23", end="2026-12-20",
                      final=True, matches=[dict(seed=k, impressions=n, clicks=1, matched=True, new_topic=k!="c")
                                           for k, n in zip("abcd", [2, 12, 30, 22])])
        ranked = ep.demand_priority(report, today)
        self.assertEqual(ranked, ["d", "b", "a"])
        pool = [dict(seed_item_id=k, evidence_status="ready" if k != "d" else "stale") for k in "abcd"]
        self.assertEqual(ep.editorial_order(pool, 5, ranked)[0]["seed_item_id"], "b")
        for invalid in (dict(site="other"), dict(final=False), dict(start="2026-11-01")):
            with self.assertRaises(ValueError):
                ep.demand_priority({**report, **invalid}, today)
        with self.assertRaises(ValueError):
            ep.demand_priority(report, date(2027, 1, 6))
