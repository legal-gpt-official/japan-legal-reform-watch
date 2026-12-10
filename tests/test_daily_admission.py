import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import daily_admission as d


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 10, 0, 5, tzinfo=timezone.utc)
        self.env = {"GITHUB_REPOSITORY": d.REPO, "GITHUB_REF": "refs/heads/main",
                    "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ID": "20",
                    "GITHUB_RUN_ATTEMPT": "1", "RECOVERY_DATE": "2026-12-10",
                    "JLRW_DAILY_CLAIM_ENABLED": "true", "JLRW_DAILY_RECOVERY_ENABLED": "true"}
        self.current = {"id": 20, "head_branch": "main", "event": "workflow_dispatch",
                        "created_at": "2026-12-09T23:59:00Z"}
        self.sha = "a" * 40
        self.read = Mock(side_effect=[self.current, {"total_count": 1, "workflow_runs": [{"id": 20}]},
                                      {"object": {"sha": self.sha}}])
        self.claim = Mock(return_value={"ref": d.PREFIX + "2026-12-10", "object": {"sha": self.sha}})

    def decide(self):
        return d.decide(self.env, self.now, self.read, self.claim)

    def test_enabled_recovery_claims_current_day(self):
        self.assertEqual(self.decide(), (True, "CLAIM_CREATED"))
        self.claim.assert_called_once_with(f"repos/{d.REPO}/git/refs",
                                           {"ref": d.PREFIX + "2026-12-10", "sha": self.sha})

    def test_disabled_legacy_and_recovery(self):
        self.env["JLRW_DAILY_CLAIM_ENABLED"] = "false"
        self.assertEqual(self.decide(), (False, "RECOVERY_DISABLED"))
        self.env["RECOVERY_DATE"] = ""
        self.assertEqual(self.decide(), (True, "LEGACY_UNCHANGED"))
        self.claim.assert_not_called()
        self.read.assert_not_called()

    def test_wrong_date_and_rerun(self):
        self.env["RECOVERY_DATE"] = "2026-12-09"
        self.assertEqual(self.decide(), (False, "WRONG_RECOVERY_DATE_OR_TOO_EARLY"))
        self.env["RECOVERY_DATE"] = "2026-12-10"
        self.env["GITHUB_RUN_ATTEMPT"] = "2"
        self.assertEqual(self.decide(), (False, "RERUN_BLOCKED"))
        self.claim.assert_not_called()

    def test_before_eight_jst(self):
        self.now = datetime(2026, 12, 9, 22, 59, tzinfo=timezone.utc)
        self.assertEqual(self.decide(), (False, "WRONG_RECOVERY_DATE_OR_TOO_EARLY"))
        self.read.assert_not_called()

    def test_prior_update_success_even_if_workflow_failed(self):
        self.read.side_effect = [self.current, {"total_count": 2, "workflow_runs": [{"id": 20}, {"id": 19}]},
                                 {"total_count": 1, "jobs": [{"name": "update", "started_at": "2026-12-09T22:00:00Z",
                                                               "conclusion": "success"}]}]
        self.assertEqual(self.decide(), (False, "PRIOR_UPDATE_ATTEMPT"))
        self.claim.assert_not_called()

    def test_queued_sibling_does_not_block_atomic_claim(self):
        self.read.side_effect = [self.current, {"total_count": 2, "workflow_runs": [{"id": 20}, {"id": 19}]},
                                 {"total_count": 0, "jobs": []}, {"object": {"sha": self.sha}}]
        self.assertEqual(self.decide(), (True, "CLAIM_CREATED"))

    def test_incomplete_history_fails_closed(self):
        self.read.side_effect = [self.current, {"total_count": 2, "workflow_runs": [{"id": 20}]}]
        self.assertEqual(self.decide(), (False, "HISTORY_INCOMPLETE"))
        self.claim.assert_not_called()

    def test_claim_uncertain_does_not_allow(self):
        self.claim.return_value = {}
        self.assertEqual(self.decide(), (False, "CLAIM_UNCONFIRMED"))
        self.claim.assert_called_once()

    def test_workflow_admission_precedes_existing_worker(self):
        w = (ROOT / ".github/workflows/daily-update.yml").read_text()
        self.assertIn("needs: admission", w)
        self.assertIn("needs.admission.outputs.allowed == 'true' && github.run_attempt == 1", w)
        self.assertIn("needs.admission.result == 'skipped' && vars.JLRW_DAILY_CLAIM_ENABLED != 'true'", w)
        self.assertIn("vars.JLRW_DAILY_CLAIM_ENABLED == 'true' || (inputs.recovery_date || '') != ''", w)
        self.assertIn("group: japan-legal-reform-data-writer", w)
        self.assertIn("github.event_name == 'schedule' && github.run_attempt == 1", w)
        self.assertNotIn("  push:", w)
