"""Explainer feature gates, no real email or website requests."""
from datetime import date
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alert_explainers as a
from alert_common import ALL_AREAS, Channel
TODAY = date(2026, 11, 30)
RID = "raw-0123456789abcdef"

class TestFeature(unittest.TestCase):
    def proof(self, **overrides):
        row = {"stage":"LIVE_VERIFIED", "live":{"version":"a"*64, "run_id":123,
               "completed_at":"2026-11-29T02:00:00Z"}}
        row.update(overrides)
        return {"schema_version":1, "dossiers":{"valid-dossier":row}}

    def test_requires_prior_jst_day_and_current_version_proof(self):
        self.assertIn("valid-dossier",a.candidate_proofs(self.proof(),TODAY))
        for row in (self.proof(stage="MERGED"),self.proof(hold={"active":True}),
                    self.proof(live={"run_id":123,"completed_at":"2026-11-29T02:00:00Z"}),
                    self.proof(live={"run_id":123,"version":"a"*64,"completed_at":"2026-11-29T16:00:00Z"}),
                    self.proof(live={"run_id":123,"version":"a"*64,"completed_at":"2026-11-29T02:00:00"})):
            self.assertFalse(a.candidate_proofs(row,TODAY))

    def test_channel_scope_and_url(self):
        f=a.Feature("valid-dossier",date(2026,11,29),(RID,),("English","日本語","中文"))
        index={RID:{"area":"Energy"}}
        self.assertEqual(a.for_channel([f],ALL_AREAS,index),((f,RID),))
        self.assertFalse(a.for_channel([f],Channel("other","Other","Other"),index))
        self.assertEqual(f.url("zh-Hans",RID),"https://updates.legal-gpt.com/u/"+RID+"/zh/")
        self.assertEqual(f.title("ja"),"日本語")
        with self.assertRaises(ValueError):
            f.url("en","../wrong")
