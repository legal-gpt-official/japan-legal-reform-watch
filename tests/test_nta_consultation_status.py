"""Offline checks for supplemental collection and public consultation status."""
import json
import shutil
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import alert_common as ac
import fetch_updates as fu


class TestCoverage(unittest.TestCase):
    nta = next(s for s in fu.SOURCES if s["key"] == "nta")
    home = """<table class="index_news">
    <tr><th>令和8年12月11日</th><td><a href="law/a.htm">法令解釈通達</a></td></tr>
    <tr><th>令和8年12月11日</th><td><a href="//example.org/x">外部</a></td></tr>
    <tr><th>令和8年1月1日</th><td><a href="/old">過去</a></td></tr></table>"""

    def collect(self, page, previous):
        denied = urllib.error.HTTPError(self.nta["url"], 403, "Forbidden", {}, None)
        with (mock.patch.object(fu, "SOURCES", [self.nta]),
              mock.patch.object(fu, "load_existing", return_value=previous),
              mock.patch.object(fu, "save_json") as save,
              mock.patch.object(fu, "save_json_document") as report,
              mock.patch.object(fu, "current_jst_date", return_value="2026-12-14"),
              mock.patch.object(fu, "_http_get_once", side_effect=[denied, page]) as get):
            fu.run(timeout=30, dry_run=False)
            self.assertEqual([c.args[0] for c in get.call_args_list], [self.nta["url"], fu.NTA_HOME])
            return save.call_args.args[1], report.call_args.args[1]["sources"][0]

    def test_partial_keeps_alert_and_deduplicates(self):
        items, row = self.collect(self.home.encode("cp932"), [])
        self.assertEqual([i["source_url"] for i in items], [fu.NTA_HOME + "law/a.htm"])
        self.assertEqual((row["status"], row["error_type"], row["new_count"]), ("error", "PartialCoverage", 1))
        again, row = self.collect(self.home.encode(), items)
        self.assertEqual(again, items)
        self.assertEqual(row["new_count"], 0)

    def test_no_recovery_on_empty_or_unavailable_homepage(self):
        for page in (b"<html></html>", TimeoutError()):
            items, row = self.collect(page, [])
            self.assertEqual(items, [])
            self.assertEqual(row["status"], "error")
            self.assertIn("403", row["error_message"])

    def test_display_does_not_rewrite_history(self):
        record = {"stage": "Public Comment Open", "published_at": "2026-12-01"}
        for deadline in (None, "", "2026-02-30"):
            self.assertEqual(ac.public_stage(dict(record, comment_deadline=deadline)),
                             "Public Comment Deadline Unverified")
        self.assertEqual(ac.public_stage(dict(record, comment_deadline="2026-12-31")), record["stage"])
        self.assertEqual(ac.public_stage({"stage": "Public Comment Closed"}), "Public Comment Closed")

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_dashboard_cutoffs(self):
        js = (ROOT / "docs/app.js").read_text(encoding="utf-8")
        code = js[js.index("  const UNVERIFIED ="):js.index("  function installConsultations(")]
        code += """
        const dates = [null, '2026-02-30', '2026-12-14', '2026-12-14T23:59:00+09:00',
                       '2026-12-14T15:00:00Z', '2026-12-15T00:00:00'];
        const data = dates.map(comment_deadline => ({stage:'Public Comment Open',comment_deadline}));
        data.push({stage:'Public Comment Results Published'});
        const view = t => consultationView(data, Date.parse(t)).rows.map(r=>r.stage);
        console.log(JSON.stringify([view('2026-12-14T14:59:00Z'), view('2026-12-14T15:00:00Z')]));
        """
        before, after = json.loads(subprocess.check_output(["node", "-e", code], text=True))
        unknown, opened, closed = ("Public Comment " + s for s in ("Deadline Unverified", "Open", "Closed"))
        self.assertEqual(before, [unknown, unknown, opened, closed, opened, opened, "Public Comment Results Published"])
        self.assertEqual(after, [unknown, unknown, closed, closed, closed, closed, "Public Comment Results Published"])
