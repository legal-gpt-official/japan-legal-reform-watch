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
