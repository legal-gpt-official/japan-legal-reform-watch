"""Private monthly recovery tests; no real mail."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import recover_monthly_report as r
import send_alert_digests as s
from alert_common import ALL_AREAS

TODAY=date(2026,12,3)
CONFIG=s.Config("rk_fake","re_fake","prod_test","from@example.org","https://billing.stripe.com/p/login/test")
SUB=s.Subscriber("sub_test","test@example.org",ALL_AREAS,True)
def plan(**overrides):
    p={"schema_version":1,"month":"2026-11","reviewed_on":"2026-12-03","targets":[
        {"subscription_id":"sub_test","email":"test@example.org","channel":ALL_AREAS.value,
         "evidence":"owner_verified_never_accepted"}]}
    p.update(overrides)
    return p

class TestRecovery(unittest.TestCase):
    def test_dates_and_evidence(self):
        self.assertEqual(r.validate_plan(plan(),TODAY)[0],"2026-11")
        for p,d in ((plan(),date(2026,12,1)),(plan(),date(2026,12,8)),
                    (plan(month="2026-10"),TODAY),(plan(reviewed_on="2026-12-02"),TODAY),
                    (plan(targets=plan()["targets"]*2),TODAY)):
            with self.assertRaises(ValueError):
                r.validate_plan(p,d)
        p=plan()
        p["targets"][0]["evidence"]="unknown"
        with self.assertRaises(ValueError):
            r.validate_plan(p,TODAY)

    def test_claim_blocks_second_attempt_even_after_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal=Path(tmp)
            with mock.patch.object(s,"list_subscribers",return_value=([SUB],0)), \
                 mock.patch.object(s,"make_monthly_attachments",return_value=(("sample.pdf",b"%PDF"),)), \
                 mock.patch.object(s,"send_email",return_value="failed") as send:
                args=dict(plan=plan(),today=TODAY,journal=journal,config=CONFIG,items=[],raw_items=[],sleep=lambda _:None)
                self.assertEqual(r.recover(**args)["needs_review"],1)
                self.assertEqual(r.recover(**args)["blocked"],1)
                self.assertEqual(send.call_count,1)

    def test_stale_recipient_blocks_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            other=s.Subscriber("sub_test","changed@example.org",ALL_AREAS,True)
            with mock.patch.object(s,"list_subscribers",return_value=([other],0)), \
                 mock.patch.object(s,"send_email") as send:
                with self.assertRaises(ValueError):
                    r.recover(plan=plan(),today=TODAY,journal=Path(tmp),config=CONFIG,items=[],raw_items=[])
                send.assert_not_called()
