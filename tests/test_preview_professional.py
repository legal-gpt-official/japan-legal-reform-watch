"""Offline sample builder tests."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import preview_professional as p

class TestPreview(unittest.TestCase):
    def test_no_duplicate_ids(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/"data.json"
            f.write_text(json.dumps([{"id":"x"},{"id":"x"}]))
            with self.assertRaises(ValueError):
                p.load_array(f)
            f.write_text(json.dumps([{"id":"x"}]))
            self.assertEqual(p.load_array(f),[{"id":"x"}])

    def test_html_banner_and_invalid_body(self):
        for lang in p.LANGS:
            html=p.mark_html("<html><body>data</body></html>",lang)
            self.assertIn(p.SAMPLE_NOTE[lang],html)
            self.assertIn("<body><p role=",html)
        with self.assertRaises(ValueError):
            p.mark_html("<html>invalid</html>","en")

    def test_review_page_has_no_checkout_or_scripts(self):
        page=(p.ROOT/"operations/professional-preview.html").read_text()
        self.assertIn('content="noindex,nofollow"',page)
        self.assertNotIn("buy.stripe.com",page)
        self.assertNotIn("<script",page)
        for lang in p.LANGS:
            self.assertIn(f'section lang="{lang}"',page)


    def test_preview_does_not_render_empty_management_link(self):
        import send_alert_digests as sad
        from alert_common import ALL_AREAS
        from localized_briefing import COPY
        digest = sad.Digest(ALL_AREAS)
        today = date(2026,11,30)
        self.assertNotIn("Manage or cancel your subscription", sad.render_text(digest,today,""))
        self.assertNotIn("Manage or cancel your subscription", sad.render_html(digest,today,""))
        for lang in ("ja","zh-Hans"):
            _,body,text = sad.render_localized(digest,today,"",lang,sad.prioritized_items,
                sad.impact_bucket,sad.IMPACT_BUCKETS,25,20)
            self.assertNotIn(COPY[lang]["manage"],body+text)
