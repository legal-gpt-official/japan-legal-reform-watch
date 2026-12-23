"""A running Pages job is never proof of publication."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import request_pages_deployment as pages


class PagesOverlapTests(unittest.TestCase):
    sha = "a" * 40
    active = dict(id=71, head_branch="main", head_sha=sha, status="in_progress",
                  path=".github/workflows/deploy-static-pages.yml")
    done = dict(active, status="completed", conclusion="success")

    def lookup(self, rows, waits):
        with patch.object(pages, "_api", side_effect=rows), patch.object(pages.time, "sleep") as sleep:
            result = pages.reusable_deployment("owner/repo", "workflow", self.sha)
            self.assertEqual(sleep.call_count, waits)
            if waits:
                sleep.assert_called_once_with(15)
            return result

    def test_same_revision_finishes(self):
        jobs = {"jobs": [{"name": "deploy", "conclusion": "success", "steps": [
            {"name": "Deploy to GitHub Pages", "conclusion": "success"}]}]}
        rows = [{"workflow_runs": [self.active]}, {"workflow_runs": [self.done]}]
        self.assertEqual(self.lookup(rows + [jobs], 1), 71)
        self.assertIsNone(self.lookup(rows + [{"jobs": []}], 1))

    def test_no_credit_for_pending_failed_or_superseded(self):
        for after in ([self.active], [dict(self.done, conclusion="failure")],
                      [self.done, dict(self.active, id=72)]):
            self.assertIsNone(self.lookup([{"workflow_runs": [self.active]},
                                           {"workflow_runs": after}], 1))
        self.assertIsNone(self.lookup([{"workflow_runs": [self.active]}, OSError()], 1))

    def test_other_revision_or_queued_never_waits(self):
        for row in (dict(self.active, head_sha="b" * 40), dict(self.active, status="queued")):
            self.assertIsNone(self.lookup([{"workflow_runs": [row]}], 0))
