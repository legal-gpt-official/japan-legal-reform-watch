"""Regression checks for editorial attribution, language routing and guides."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_pages as pages
import editorial_pages as ed
from review_updates import CORRECTIONS


def entry(key="example", title="Test"):
    report = pages.ex.Report(key, review={k: "ai_checked" for k in pages.ex.CATEGORIES})
    return pages.ex.Published(key, {"verified_at": "2026-12-01", "title_en": title}, report)


class EditorialPageTests(unittest.TestCase):
    def test_effective_review_only_and_no_private_notes(self):
        article = entry()
        article.data.update(author="<script>", review_state="human_reviewed", review_notes="private")
        for lang, copy in ed.COPY.items():
            body = ed.provenance(article, lang)
            self.assertIn(copy["ai"], body)
            self.assertNotIn(copy["human"], body)
            self.assertNotIn("private", body)
            self.assertNotIn("script", body)
            self.assertIn("commits/main/data/explainers/example.json", body)
            self.assertEqual("explainer_locales/" in body, lang != "en")
            self.assertIn(ed.DIRECTORIES[lang] + "#editorial-policy", body)
        article.report.review["facts"] = "human_reviewed"
        self.assertIn(ed.COPY["en"]["mixed"], ed.provenance(article, "en"))
        self.assertNotIn("github.com", ed.provenance(entry("../foo"), "ja"))

    def test_no_stale_headlines(self):
        for (key, verified), record in CORRECTIONS.items():
            article = entry(key)
            article.data["verified_at"] = verified
            for lang in ed.DIRECTORIES:
                self.assertNotEqual(ed.headline(article, lang), "Test")
            article.data["verified_at"] = "2026-12-24"
            self.assertEqual(ed.headline(article, "en"), "Test")

    def test_reciprocal_language_links_and_sparse_guide(self):
        titles = ["営農型太陽光", "電気事業", "太陽電池廃棄物"]
        rows = {lang: [(f"u/item-{i}/{lang}/", "Other", entry(f"item-{i}", t if lang == "ja" else lang + str(i)))
                       for i, t in enumerate(titles)] for lang in ed.DIRECTORIES}
        docs = pages.collection_pages(rows)
        self.assertEqual(len(docs), 6)
        for path, html in docs.items():
            self.assertIn(f'rel="canonical" href="{pages.SITE_URL}{path}"', html)
            self.assertEqual(html.count("hreflang="), 3)
            for target in re.findall('hreflang="[^"]+" href="([^"]+)"', html):
                self.assertIn(pages.SITE_URL + path, docs[target.removeprefix(pages.SITE_URL)])
            if path in ed.DIRECTORIES.values():
                self.assertIn('id="editorial-policy"', html)
        rows["zh-Hans"].pop()
        reduced = pages.collection_pages(rows)
        self.assertNotIn("areas/energy-zh/", reduced)
        self.assertNotIn("energy-zh/", "".join(reduced.values()))
        self.assertIn("zh-Hans0", reduced[ed.DIRECTORIES["zh-Hans"]])
        self.assertNotIn("営農型太陽光", reduced[ed.DIRECTORIES["zh-Hans"]])
        self.assertNotIn("zh-Hans2", "".join(reduced.values()))
        self.assertFalse(pages.collection_pages({}))

    def test_lead_and_record_are_distinct(self):
        article = entry(title="Japan electricity reform")
        article.data["quick_take"] = {"what_changed": "Current text"}
        row = {"id": "raw-b", "title_en": "Historical record"}
        lead = pages.render_item_page(row, explainer=article)
        self.assertIn("<title>Japan electricity reform", lead)
        self.assertIn('name="description" content="Current text"', lead)
        other = pages.render_item_page(row, explainer=article, record=("u/raw-a/", "u/raw-b/", ""))
        self.assertIn("<title>Historical record", other)
