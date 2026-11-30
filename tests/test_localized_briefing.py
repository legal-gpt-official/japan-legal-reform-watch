"""Offline localized daily briefing tests."""
from datetime import date
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import localized_briefing as l
import send_alert_digests as s
from alert_common import ALL_AREAS

class TestLocalized(unittest.TestCase):
    def test_session_language_explicit_only(self):
        for lang in l.LANGUAGES:
            self.assertEqual(l.session_language({"metadata":{"jlrw_language":lang}}), lang)
        for session in (None, {"locale":"ja"}, {"metadata":{"jlrw_language":[]}}, {"metadata":{"jlrw_language":"zh"}}):
            self.assertEqual(l.session_language(session), "en")

    def test_source_and_translation_gating(self):
        row = {"title_ja":"法令", "title_en":"Law", "summary_en":"Summary",
               "summary_source":"claude", "business_impact_en":"Impact", "recommended_action_en":"Review"}
        self.assertEqual(l.localized_fields(row, "ja")[2], "fallback")
        self.assertEqual(l.localized_fields(row, "zh-Hans")[2:], ("fallback", True))
        row.update(summary_ja="概要", business_impact_ja="影響", recommended_action_ja="確認",
                   summary_ja_source="claude",
                   translations={"zh-Hans":{"title":"法规","summary":"摘要","business_impact":"影响","recommended_action":"核查"}})
        self.assertEqual(l.localized_fields(row, "ja")[1:], (("概要","影響","確認"),"local",False))
        self.assertEqual(l.localized_fields(row, "zh-Hans")[1:], (("摘要","影响","核查"),"local",False))
        row["summary_source"] = "rule_based"
        self.assertEqual(l.localized_fields(row, "zh-Hans")[2], "missing")

    def test_html_escaped_and_unsafe_links_removed(self):
        row = dict(id="x", title_ja="<script>x</script>", title_en="Law",
                   source_url="javascript:alert(1)", impact_level="High")
        digest = s.Digest(ALL_AREAS, [row], [])
        for lang in ("ja", "zh-Hans"):
            subject, body, text = l.render_localized(digest, date(2026,11,30),
                "https://billing.stripe.com/p/login/test", lang, s.prioritized_items,
                s.impact_bucket,s.IMPACT_BUCKETS,25,20)
            self.assertIn(l.COPY[lang]["brief"],subject)
            self.assertIn("&lt;script&gt;",body)
            self.assertNotIn("<script>",body)
            self.assertNotIn("javascript:",body+text)
            self.assertIn(l.COPY[lang]["disclaimer"],text)
            self.assertIn(l.COPY[lang]["missing"],text)
