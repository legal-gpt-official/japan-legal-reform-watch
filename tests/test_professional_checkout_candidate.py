import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import professional_checkout_candidate as p
class TestProfessionalCheckoutCandidate(unittest.TestCase):
    def test_all_six_combinations(self):
        for lang,prices in (("en",("USD 19/month","USD 190/year")),("ja",("月額19米ドル","年額190米ドル")),("zh-Hans",("每月19美元","每年190美元"))):
            for plan,price in zip(("monthly","yearly"),prices):
                result=p.checkout_candidate(lang,plan)
                self.assertEqual(result["consent_collection"]["terms_of_service"],"required")
                self.assertIn(price,result["custom_text"]["submit"]["message"])
                self.assertIn("Professional",result["custom_text"]["terms_of_service_acceptance"]["message"])
                for text in result["custom_text"].values():
                    self.assertLessEqual(len(text["message"]),1200)
    def test_checkout_scope_quantity_and_renewal_estimate(self):
        for lang in ("en","ja","zh-Hans"):
            for plan in ("monthly","yearly"):
                msg=p.checkout_candidate(lang,plan)["custom_text"]["submit"]["message"]
                for token in ("25","20","90","PDF","Excel","info@legal-gpt.com"):
                    self.assertIn(token,msg)
                self.assertEqual("228" in msg,plan=="monthly")
                self.assertLessEqual(len(msg),1200)

    def test_chinese_consent_links_to_chinese_reference_translation(self):
        for plan in ("monthly", "yearly"):
            text=p.checkout_candidate("zh-Hans",plan)["custom_text"]["terms_of_service_acceptance"]["message"]
            self.assertIn("#jlrw-terms-zh",text)
            self.assertIn("中文参考译文，以日文为准",text)
        self.assertIn("#jlrw-terms-en",p.checkout_candidate("en","monthly")["custom_text"]["terms_of_service_acceptance"]["message"])
    def test_invalid_values(self):
        with self.assertRaises(ValueError):
            p.checkout_candidate("en","trial")
        with self.assertRaises(ValueError):
            p.checkout_candidate("fr","monthly")
    def test_live_billing_setup_unchanged(self):
        source=(Path(__file__).resolve().parents[1]/"scripts/setup_alert_billing.py").read_text()
        self.assertNotIn("import professional_checkout_candidate",source)
