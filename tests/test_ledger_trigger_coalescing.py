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

    def test_coalescing_matrix(self):
        # Exercise the actual boolean job conditions with trusted test fixtures.
        import subprocess
        def condition(name):
            text = (ROOT / f".github/workflows/{name}.yml").read_text()
            return text.split("    if: >-", 1)[1].split("    runs-on:", 1)[0].strip()

        script = """
        const assert = require('node:assert/strict');
        const repo = "legal-gpt-official/japan-legal-reform-watch";
        const startsWith = (s, p) => String(s || '').startsWith(p);
        const ledger = (github, vars={}) => (LEDGER_CONDITION);
        const merge = (github, vars={}) => (MERGE_CONDITION);
        const event = (r={}, name='workflow_run') => ({
          event_name:name, repository:repo, ref:'refs/heads/main',
          event:{workflow_run:{event:'pull_request', conclusion:'success',
            head_repository:{full_name:repo}, head_branch:'main',
            path:'.github/workflows/pr-checks.yml', ...r}}});
        const pub = {path:'.github/workflows/publish-explainer-pages.yml',
                     display_title:'Publish evidence v2',event:'push'};
        assert(!ledger(event(pub)));
        assert(ledger(event(pub),{JLRW_COALESCE_PUBLISH_LEDGER:'false'}));
        assert(!ledger(event()));
        assert(ledger(event(),{JLRW_COALESCE_GREEN_CI_LEDGER:'false'}));
        for (const r of [{display_title:''},{head_branch:'test'},{path:''},
                         {path:'.github/workflows/verify-live-explainers.yml'},
                         {conclusion:'failure'},{conclusion:'cancelled'}])
          assert(ledger(event({...pub,...r})));
        for (const branch of ['ops/test','feat/demo']) {
          const ev = event({head_branch:branch});
          assert(!merge(ev));
          assert(merge(ev,{JLRW_SCAN_OPS_CI:'true'}));
        }
        for (const branch of ['explainer/x','fix/x','update/x',''])
          assert(merge(event({head_branch:branch})));
        for (const name of ['schedule','workflow_dispatch']) {
          assert(merge(event({},name)));
          assert(ledger(event(pub,name)));
        }
        assert(!merge(event({conclusion:'failure'})));
        assert(ledger(event({conclusion:'failure'})));
        """
        script = script.replace("LEDGER_CONDITION", condition("explainer-pipeline"))
        script = script.replace("MERGE_CONDITION", condition("explainer-safe-automerge"))
        subprocess.run(["node", "-e", script], check=True)
