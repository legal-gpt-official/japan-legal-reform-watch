"""Offline checks for the read-only, fail-closed Dots ingress."""
import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dots_auth_check as check


class TestDotsAuthCheck(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.now = datetime(2026, 12, 8, 6, 10, tzinfo=timezone.utc)
        self.grant = dict(version=1, operation="CHECK", epoch=1, repository=check.REPO,
                          head=self.sha, request_id="b"*32, issued_at="2026-12-08T06:00:00Z",
                          expires_at="2026-12-08T06:30:00Z")
        bot = {"type": "Bot", "id": 123}
        self.issue = dict(id=456, number=12, user=bot, title=check.TITLE, state="open",
                          body=json.dumps(self.grant), created_at="2026-12-08T06:05:00Z")
        self.event = {"action":"opened", "repository":{"full_name":check.REPO},
                      "sender":copy.deepcopy(bot), "issue":copy.deepcopy(self.issue)}
        self.env = dict(JLRW_DOTS_CHECK_ENABLED="true", JLRW_DOTS_BOT_ID="123",
                        GITHUB_REPOSITORY=check.REPO, GITHUB_REF="refs/heads/main",
                        GITHUB_EVENT_NAME="issues", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_SHA=self.sha, GITHUB_RUN_ID="999")

    def admit(self):
        return check.admitted(self.event, self.issue, self.grant, self.env, self.sha, self.now)

    def test_receipt_never_authorizes_write_or_dispatch(self):
        result = self.admit()
        self.assertEqual(result["result"], "AUTH_CHECK_PASSED")
        self.assertFalse(result["dispatch_allowed"])
        self.assertFalse(result["write_allowed"])
        self.assertEqual(result["mode"], "SHADOW")
        self.assertEqual(result["head"], self.sha)

    def test_env_gate_fail_closed(self):
        for key, value in (("JLRW_DOTS_CHECK_ENABLED","false"), ("JLRW_DOTS_BOT_ID",""),
                           ("GITHUB_RUN_ATTEMPT","2"), ("GITHUB_REF","refs/heads/test"),
                           ("GITHUB_REPOSITORY","other/repo"), ("GITHUB_EVENT_NAME","push"),
                           ("GITHUB_SHA","c"*40)):
            with self.subTest(key=key):
                old = self.env[key]
                self.env[key] = value
                with self.assertRaises(ValueError):
                    self.admit()
                self.env[key] = old

    def test_wrong_sender_or_edited_issue(self):
        self.event["sender"]["id"] = 124
        with self.assertRaises(ValueError):
            self.admit()
        self.event["sender"]["id"] = 123
        self.issue["body"] += " "
        with self.assertRaises(ValueError):
            self.admit()

    def test_grant_rejects_operations_extra_fields_and_expiry(self):
        for key, value in (("operation","PUBLISH"), ("epoch",2), ("head","c"*40),
                           ("expires_at","2026-12-08T06:09:00Z"),
                           ("expires_at","2026-12-08T07:00:00Z"),
                           ("issued_at","2026-12-08T06:15:00Z"), ("extra",True)):
            with self.subTest(key=key):
                old = self.grant.copy()
                self.grant[key] = value
                self.issue["body"] = self.event["issue"]["body"] = json.dumps(self.grant)
                with self.assertRaises(ValueError):
                    self.admit()
                self.grant = old

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(ValueError):
            check.parse_json('{"operation":"CHECK","operation":"PUBLISH"}')

    def test_workflow_only_read_permissions_no_schedule_or_dispatch(self):
        w = (ROOT / ".github/workflows/dots-auth-check.yml").read_text()
        for expected in ("contents: read", "issues: read", "github.run_attempt == 1",
                         "JLRW_DOTS_CHECK_ENABLED == 'true'", "persist-credentials: false"):
            self.assertIn(expected, w)
        for forbidden in ("schedule:", "workflow_dispatch:", "contents: write", "actions: write",
                          "issues: write", "secrets.", "gh workflow run"):
            self.assertNotIn(forbidden, w)


if __name__ == "__main__":
    unittest.main()
