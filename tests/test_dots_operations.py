import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dots_operations as d


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 10, 7, 15, tzinfo=timezone.utc)
        self.sha = "a" * 40
        self.env = {"JLRW_DOTS_OPERATIONS_ENABLED": "true", "JLRW_DOTS_OPERATIONS_EPOCH": "2",
                    "JLRW_DOTS_OPERATIONS_MODE": "SHADOW", "JLRW_DOTS_BOT_ID": d.BOT,
                    "GITHUB_REPOSITORY": d.REPO, "GITHUB_REF": "refs/heads/main",
                    "GITHUB_EVENT_NAME": "issues", "GITHUB_RUN_ATTEMPT": "1",
                    "GITHUB_SHA": self.sha, "GITHUB_RUN_ID": "41"}
        self.bot = {"id": int(d.BOT), "type": "Bot"}
        self.req = {"version": 1, "operation": "RECOVER_DAILY", "epoch": 2,
                    "repository": d.REPO, "head": self.sha, "request_id": "b" * 32,
                    "issued_at": "2026-12-10T07:10:00Z", "expires_at": "2026-12-10T07:40:00Z",
                    "date_jst": "2026-12-10", "mode": "SHADOW"}
        self.issue = {"number": 12, "id": 100, "title": "JLRW_DOTS_RECOVER_DAILY_V1",
                      "user": self.bot, "state": "open", "created_at": "2026-12-10T07:11:00Z"}
        self.event = {"action": "opened", "repository": {"full_name": d.REPO}, "sender": self.bot}
        self.history = {"total_count": 0, "workflow_runs": []}
        self.read = Mock(side_effect=self.read_result)
        self.write = Mock(side_effect=[{"ref": d.PREFIX + self.req["date_jst"],
                                        "object": {"sha": self.sha}}, None])

    def read_result(self, path):
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": self.sha}}
        if path.endswith("/issues/12"):
            return self.issue
        return self.history

    def sync(self):
        self.issue["body"] = json.dumps(self.req)
        self.event["issue"] = copy.deepcopy(self.issue)

    def operate(self):
        self.sync()
        return d.operate(self.event, self.issue, self.env, self.now, self.read, self.write)

    def active(self):
        self.req["mode"] = "ACTIVE"
        self.env.update(JLRW_DOTS_OPERATIONS_MODE="ACTIVE", JLRW_DAILY_CLAIM_ENABLED="true",
                        JLRW_DAILY_RECOVERY_ENABLED="true")

    def test_shadow_eligible_never_writes(self):
        self.assertEqual(self.operate()["result"], "SHADOW_ELIGIBLE_NO_DISPATCH")
        self.write.assert_not_called()

    def test_verify_never_writes_even_active(self):
        self.active()
        self.req["operation"] = "VERIFY"
        self.issue["title"] = "JLRW_DOTS_VERIFY_V1"
        self.assertEqual(self.operate()["result"], "VERIFIED_RUN_HISTORY")
        self.write.assert_not_called()

    def test_active_dispatch_only_after_claim(self):
        self.active()
        receipt = self.operate()
        self.assertTrue(receipt["dispatch_accepted"])
        self.assertEqual(self.write.call_args_list[0].args[0], f"{d.ROOT}/git/refs")
        self.assertEqual(self.write.call_args_list[1].args[1],
                         {"ref": "main", "inputs": {"recovery_date": "2026-12-10"}})

    def test_existing_run_even_failure_stops_recovery(self):
        self.active()
        self.history = {"total_count": 1, "workflow_runs": [{"id": 7, "head_branch": "main",
                         "status": "completed", "conclusion": "failure"}]}
        self.assertEqual(self.operate()["result"], "RECOVERY_NOT_NEEDED_OR_NOT_ALLOWED")
        self.write.assert_not_called()

    def test_old_active_run_stops_recovery(self):
        self.active()
        self.read.side_effect = lambda path: (
            {"object": {"sha": self.sha}} if "/git/ref/" in path else
            {"total_count": 1, "workflow_runs": [{"id": 9, "head_branch": "main",
             "status": "in_progress"}]} if "status=in_progress" in path else self.history)
        self.assertEqual(self.operate()["daily_state"], "DAILY_ACTIVE")
        self.write.assert_not_called()

    def test_bad_config_and_wrong_bot(self):
        self.env["JLRW_DOTS_OPERATIONS_ENABLED"] = "false"
        with self.assertRaises(ValueError):
            self.operate()
        self.env["JLRW_DOTS_OPERATIONS_ENABLED"] = "true"
        self.event["sender"] = {"id": 1, "type": "Bot"}
        with self.assertRaises(ValueError):
            self.operate()
        self.write.assert_not_called()

    def test_wrong_head_epoch_date_and_expiry(self):
        original = self.req.copy()
        for key, value in (("head", "c" * 40), ("epoch", 1), ("date_jst", "2026-12-09"),
                           ("expires_at", "2026-12-10T07:14:00Z")):
            self.req = dict(original, **{key: value})
            with self.assertRaises(ValueError):
                self.operate()
        self.write.assert_not_called()

    def test_shadow_request_cannot_be_promoted_to_active(self):
        self.active()
        self.req["mode"] = "SHADOW"
        with self.assertRaises(ValueError):
            self.operate()
        self.write.assert_not_called()

    def test_expiry_during_claim_blocks_dispatch(self):
        self.active()
        self.sync()
        expired = datetime(2026, 12, 10, 7, 41, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            d.operate(self.event, self.issue, self.env, self.now, self.read, self.write,
                      clock=lambda: expired)
        self.assertEqual(self.write.call_count, 1)

    def test_worker_disabled_blocks_active(self):
        self.active()
        self.env["JLRW_DAILY_CLAIM_ENABLED"] = "false"
        with self.assertRaises(ValueError):
            self.operate()
        self.write.assert_not_called()

    def test_claim_conflict_or_ambiguous_stops(self):
        self.active()
        self.write.side_effect = [{}, None]
        with self.assertRaises(ValueError):
            self.operate()
        self.assertEqual(self.write.call_count, 1)

    def test_incomplete_history_stops(self):
        self.active()
        self.history["total_count"] = 1
        with self.assertRaises(ValueError):
            self.operate()
        self.write.assert_not_called()

    def test_shadow_job_cannot_write(self):
        w = (ROOT / ".github/workflows/dots-operations.yml").read_text()
        observe, recover = w.split("\n  recover:")
        self.assertNotIn("actions: write", observe)
        self.assertNotIn("contents: write", observe)
        self.assertIn("vars.JLRW_DOTS_OPERATIONS_MODE == 'ACTIVE'", recover)
        self.assertIn("vars.JLRW_DAILY_CLAIM_ENABLED == 'true'", recover)
        self.assertNotIn("  schedule:", w)
