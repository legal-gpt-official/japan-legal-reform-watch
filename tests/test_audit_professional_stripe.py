"""Offline structural audit: synthetic Stripe responses, no credentials or network."""
import copy
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import audit_professional_stripe as a
import setup_alert_billing as b


class Fake:
    def __init__(self):
        self.links,self.portal=a.configured_links()
        self.product={"id":a.EXPECTED_PRODUCT,"active":True,"livemode":True}
        self.prices=[{"id":"price_"+role,"product":a.EXPECTED_PRODUCT,"active":True,
                      "livemode":True,"currency":"usd","type":"recurring","unit_amount":amount,
                      "recurring":{"interval":interval,"interval_count":1}}
                     for role,(interval,amount) in a.AMOUNTS.items()]
        self.rows=[]
        self.items={}
        for i,((lang,role),url) in enumerate(self.links.items()):
            p="price_"+role
            row=b.payment_link_params(role,p,lang)
            ident="plink_"+str(i)
            row.update({"id":ident,"url":url,"active":True,"livemode":True})
            self.rows.append(row)
            self.items[ident]=[{"id":"li_"+str(i),"price":{"id":p},"quantity":1}]
        self.portals=[{**b.portal_params(a.EXPECTED_PRODUCT,[p["id"] for p in self.prices]),
                       "id":"bpc_test","active":True,"livemode":True}]
        self.portals[0]["login_page"]["url"]=self.portal
        self.calls=[]
    def __call__(self,method,url,**kwargs):
        assert method=="GET"
        path=urlsplit(url).path
        self.calls.append(path)
        if path=="/v1/products/"+a.EXPECTED_PRODUCT:
            return 200,self.product
        if path=="/v1/prices":
            rows=self.prices
        elif path=="/v1/payment_links":
            rows=self.rows
        elif path=="/v1/billing_portal/configurations":
            rows=self.portals
        elif path.endswith("/line_items"):
            rows=self.items[path.split("/")[-2]]
        else:
            raise AssertionError(path)
        return 200,{"data":rows,"has_more":False}
    def run(self):
        return a.audit(self,"rk_live_fake",self.links,self.portal)


class TestAudit(unittest.TestCase):
    def test_matching_structural_snapshot_does_not_authorize_release(self):
        fake=Fake()
        result=fake.run()
        self.assertTrue(result["structural_pass"])
        self.assertFalse(result["release_authorized"])
        self.assertEqual(len(result["checkout"]),6)
        self.assertTrue(result["manual_review"])
    def test_wrong_product_stops_before_other_reads(self):
        fake=Fake();fake.product["id"]="prod_wrong"
        self.assertFalse(fake.run()["structural_pass"])
        self.assertEqual(len(fake.calls),1)
    def test_wrong_price_or_checkout_or_portal_fails(self):
        for mutate in (
            lambda f:f.prices[0].update(unit_amount=2900),
            lambda f:f.rows.pop(),
            lambda f:f.rows[0]["metadata"].update(jlrw_language="ja"),
            lambda f:f.rows[0]["custom_fields"][0].update(optional=True),
            lambda f:f.rows[0]["consent_collection"].update(terms_of_service="none"),
            lambda f:f.items["plink_0"][0].update(quantity=2),
            lambda f:f.portals[0]["features"]["subscription_cancel"].update(mode="immediately"),
        ):
            with self.subTest(mutate=mutate):
                fake=Fake();mutate(fake)
                self.assertFalse(fake.run()["structural_pass"])
    def test_provider_failure_does_not_disclose_raw_error(self):
        fake=Fake()
        result=a.audit(lambda *args,**kw:(403,{"error":"private detail"}),"rk_live_fake",fake.links,fake.portal)
        self.assertFalse(result["structural_pass"])
        self.assertNotIn("private detail",str(result))
