"""Rendering and end-to-end checks for record briefs beside detailed analysis."""
import json
from html import escape
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_public_pages as pages


class TestBrief(unittest.TestCase):
    def test_complete_local_text_only(self):
        record = dict(summary_ja="要約 <script>", business_impact_ja="対象", recommended_action_ja="対応",
                      translations={"zh-Hans":dict(title="标题", summary="摘要 &", business_impact="影响",
                                                   recommended_action="建议")})
        ja = "".join(pages.translated_record_brief(record, "ja"))
        self.assertIn("要約 &lt;script&gt;", ja)
        self.assertNotIn("摘要", ja)
        self.assertIn("摘要 &amp;", "".join(pages.translated_record_brief(record,"zh-Hans")))
        self.assertFalse(pages.translated_record_brief(record, "en"))
        self.assertFalse(pages.translated_record_brief(dict(record, summary_ja=""), "ja"))
        self.assertFalse(pages.translated_record_brief(dict(record, work_withheld=True), "ja"))
        self.assertFalse(pages.translated_record_brief(dict(record, translations={}), "zh-Hans"))


def verify_rendered():
    """CI post-build acceptance. Match all three fields on each correct language path."""
    data = ROOT/"docs/data/legal_updates.json"
    checked = split = 0
    for item in json.loads(data.read_text(encoding="utf-8")):
        if item.get("summary_model") != "authored" or item.get("work_withheld"):
            continue
        base = ROOT/"docs/u"/item["id"]
        en = (base/"index.html").read_text(encoding="utf-8")
        for code, suffix, folder, record in [
            ("en", "_en", "", item), ("ja", "_ja", "ja", item),
            ("zh-Hans", "", "zh", item["translations"]["zh-Hans"])]:
            target = base/folder/"index.html"
            body = en
            if folder and (target.exists() or f'hreflang="{code}"' in en):
                body = target.read_text(encoding="utf-8")
                assert f'id="record-brief-{code}"' in body and 'id="explainer-title"' in body, target
                split += 1
            for field in ("summary", "business_impact", "recommended_action"):
                text = pages.clean_text(record[field + suffix])
                if not text or escape(text) not in body:
                    raise ValueError((item["id"], code, field))
        checked += 1
    print(f"Verified {checked} EN/JA/ZH briefs, including {split} separate localized pages")


if __name__ == "__main__":
    verify_rendered()
