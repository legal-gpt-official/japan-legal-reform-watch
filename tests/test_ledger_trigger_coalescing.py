import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LedgerTriggerTests(unittest.TestCase):
    def test_only_known_green_ci_is_coalesced(self):
        w = (ROOT / ".github/workflows/explainer-pipeline.yml").read_text()
        gate = w.split("  ledger:\n", 1)[1].split("    runs-on:", 1)[0]
        self.assertIn("github.event_name != 'workflow_run' ||", gate)
        self.assertIn("github.event.workflow_run.path != '.github/workflows/pr-checks.yml' ||", gate)
        self.assertIn("github.event.workflow_run.conclusion != 'success' ||", gate)
        self.assertIn("vars.JLRW_COALESCE_GREEN_CI_LEDGER == 'false'", gate)
        for trigger in ('"Pull request checks"', '"Publish reform explainer pages"',
                        '"Verify live reform explainers"', '  workflow_dispatch:',
                        '40 23 * * *', '55 0 * * *', '35 1,3,5 * * *', '20 12 * * *'):
            self.assertIn(trigger, w)

    def test_real_merge_and_recovery_paths_retained(self):
        merge = (ROOT / ".github/workflows/explainer-safe-automerge.yml").read_text()
        self.assertIn('workflows: ["Pull request checks"]', merge)
        self.assertIn("legal-content-verified", merge)
        self.assertIn("explainer-pipeline.yml", merge)
        ledger = (ROOT / ".github/workflows/explainer-pipeline.yml").read_text()
        self.assertIn("Re-run a failed publication step (bounded per dossier)", ledger)
        self.assertIn("Recover exact LIVE reports", ledger)

    def test_ledger_imports_without_site_packages(self):
        import subprocess
        import sys
        subprocess.run([sys.executable, "-S", "-c",
                        "import sys; sys.path.insert(0, 'scripts'); "
                        "import explainer_pipeline, explainer_evidence, verify_live_explainers; "
                        "from scripts.live_report_evidence import validated_names, validated_v3"],
                       cwd=ROOT, check=True)
        ledger = (ROOT / ".github/workflows/explainer-pipeline.yml").read_text()
        self.assertNotIn("pip install", ledger)
        self.assertIn("rows.slice(i, i + 2)", ledger)
        evidence = (ROOT / ".github/workflows/explainer-evidence.yml").read_text()
        self.assertIn("-c requirements.txt requests beautifulsoup4 pypdf", evidence)
