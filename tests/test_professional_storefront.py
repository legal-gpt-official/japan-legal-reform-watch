"""Storefront launch-scope guards (offline)."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class TestProfessionalStorefront(unittest.TestCase):
    def test_default_off_and_hidden_entry_points(self):
        config=(ROOT/"docs/alerts-config.js").read_text()
        html=(ROOT/"docs/index.html").read_text()
        app=(ROOT/"docs/app.js").read_text()
        self.assertIn("professionalEnabled: false",config)
        self.assertIn('id="professional-banner" class="professional-banner" hidden',html)
        self.assertIn('id="professional-plan-details" hidden',html)
        self.assertIn("ALERTS_CONFIG.professionalEnabled === true",app)
        self.assertIn("node.hidden = !professional",app)
    def test_staged_page_has_no_active_checkout_or_samples(self):
        html=(ROOT/"docs/professional/index.html").read_text()
        self.assertIn('content="noindex,nofollow"',html)
        self.assertIn("REVIEW ONLY",html)
        self.assertNotIn("buy.stripe.com",html)
        self.assertIn('src="offer.js?',html)
        self.assertNotIn('href="samples/',html)
        self.assertNotIn('href="https://buy.stripe.com',html)
        script=(ROOT/"docs/professional/offer.js").read_text()
        self.assertIn("config.professionalEnabled!==true",script)
        self.assertIn('fetch("./samples/sample-index.json"',script)
        self.assertIn('url.host!=="buy.stripe.com"',script)
        for lang in ("en","ja","zh-Hans"):
            self.assertIn(f'section lang="{lang}"',html)
    def test_distinct_canonical_payment_links_and_live_only_analytics(self):
        html=(ROOT/"docs/professional/index.html").read_text()
        script=(ROOT/"docs/professional/offer.js").read_text()
        self.assertIn('if(url.search||url.hash)return "";',script)
        self.assertIn('new Set(links.map(([,url])=>new URL(url).pathname)).size!==6',script)
        self.assertNotIn('src="../analytics.js',html)
        self.assertIn('analytics.src="../analytics.js?v=analytics-20261006"',script)
        self.assertLess(script.index('if(config.professionalEnabled!==true)return;'),
                        script.index('document.head.appendChild(analytics)'))
        self.assertLess(script.index('if(links.length!==6'),
                        script.index('document.head.appendChild(analytics)'))

    def test_every_language_requires_two_plans_and_five_samples(self):
        script=(ROOT/"docs/professional/offer.js").read_text()
        self.assertIn('seenLanguages.has(lang)',script)
        self.assertIn('plans.has(plan)',script)
        self.assertIn('names.has(name)',script)
        self.assertIn('if(plans.size!==2||names.size!==allowed.length)return;',script)
        self.assertIn('if(seenLanguages.size!==3)return;',script)
        self.assertIn('samples.length!==3*allowed.length',script)
        self.assertLess(script.index('if(samples.length!==3*allowed.length'),
                        script.index('for(const [link,url] of links){link.href=url'))

    def test_professional_chinese_terms_and_legacy_fallback(self):
        html=(ROOT/"docs/professional/index.html").read_text()
        i18n=(ROOT/"docs/i18n.js").read_text()
        self.assertIn('#jlrw-terms-zh">服务条款（中文参考译文）',html)
        self.assertIn('window.JLRW_ALERTS_CONFIG.professionalEnabled === true',i18n)
        self.assertIn('if (professionalChineseTermsEnabled()) return SUBSCRIPTION_TERMS_URL + "#jlrw-terms-zh";',i18n)
        self.assertIn('SUBSCRIPTION_TERMS_URL + "#jlrw-terms-en"',i18n)
    def test_completion_is_not_payment_or_subscription_verification(self):
        html=(ROOT/"docs/alerts/thank-you.html").read_text()
        i18n=(ROOT/"docs/i18n.js").read_text()
        for content in (html,i18n):
            self.assertIn("Selected plan (unverified)",content)
            self.assertIn("This page does not verify your subscription.",content)
            self.assertIn("starting with the first eligible month-start subscription check after payment. No back issues.",content)
        self.assertIn("選択プラン（未確認）",i18n)
        self.assertIn("所选方案（未验证）",i18n)
    def test_entry_copy_all_languages(self):
        content=(ROOT/"docs/i18n.js").read_text()
        for key in ("professional_details","professional_banner_title","professional_banner_body","professional_banner_cta"):
            self.assertEqual(content.count(key+":"),3)

    def test_professional_css_is_separate_from_shared_pages(self):
        html=(ROOT/"docs/index.html").read_text()
        css=(ROOT/"docs/professional-dashboard.css").read_text()
        shared=(ROOT/"docs/style.css").read_text()
        self.assertIn("style.css?v=trilingual-20261021",html)
        self.assertIn("professional-dashboard.css?v=professional-20261130",html)
        self.assertIn(".professional-banner[hidden]",css)
        self.assertIn(".alert-plan-details[hidden]",css)
        self.assertNotIn(".professional-banner[hidden]",shared)

    def test_fallback_copy_does_not_claim_sales_are_closed(self):
        html=(ROOT/"docs/index.html").read_text()
        i18n=(ROOT/"docs/i18n.js").read_text()
        neutral="Subscription options are shown when available. The free feeds below are available now."
        for content in (html,i18n):
            self.assertIn(neutral,content)
            self.assertNotIn("Email subscriptions are not open yet.",content)
        self.assertNotIn("メール配信のお申し込みはまだ受け付けていません。",i18n)
        self.assertNotIn("邮件订阅尚未开放。",i18n)
        offer="https://legal-gpt.com/japan-legal-reform-watch-professional/#en"
        for key in ("professional_details","professional_banner_cta"):
            self.assertIn(f'href="{offer}" data-i18n="{key}"',html)
        self.assertIn('id="professional-banner" class="professional-banner" hidden',html)
        self.assertIn('id="professional-plan-details" hidden',html)
        self.assertIn("i18n.js?v=professional-20261208",html)
