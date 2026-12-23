import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_updates as fu


class JftcSupplementTests(unittest.TestCase):
    def setUp(self):
        self.source = next(s for s in fu.SOURCES if s["key"] == "jftc")
        self.today = "2026-12-10"
        self.doc = {"schema_version": 1, "entries": [
            {"title": "試験用公表", "link": f"https://www.jftc.go.jp/houdou/pressrelease/2026/dec/test_{i}.html",
             "summary": "試験用概要", "published_iso": "2026-12-09", "verified_on": self.today}
            for i in range(2)
        ]}

    def load(self, document):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "supplement.json"
            p.write_text(json.dumps(document), encoding="utf-8")
            return fu.load_jftc_supplement(p, self.today)

    def test_reviewed_manifest_is_valid(self):
        entries = fu.load_jftc_supplement(ROOT / "data/jftc_supplement.json", fu.current_jst_date())
        self.assertIsInstance(entries, list)
        self.assertTrue(all(set(x) == {"title", "link", "summary", "published_iso"} for x in entries))

    def test_reject_nonofficial_url_future_and_duplicate(self):
        for key, value in (("link", "https://example.com/houdou/pressrelease/2026/dec/x.html"),
                           ("link", self.doc["entries"][0]["link"] + "?x=1"),
                           ("verified_on", "2026-12-11"), ("published_iso", "2026-02-30"),
                           ("summary", "<script>bad</script>")):
            with self.subTest(key=key, value=value):
                doc = json.loads(json.dumps(self.doc))
                doc["entries"][0][key] = value
                with self.assertRaises(ValueError):
                    self.load(doc)
        self.doc["entries"].append(self.doc["entries"][0])
        with self.assertRaises(ValueError):
            self.load(self.doc)

    def test_ordinary_id_and_url_preservation_and_repeat(self):
        entries = self.load(self.doc)
        original = fu.build_item(entries[0], self.source, "2026-12-09T00:00:00Z")
        ids, urls = {original["id"]}, {original["source_url"]}
        new = fu.append_jftc_supplement(entries, self.source, ids, urls, "2026-12-10T00:00:00Z", self.today)
        self.assertEqual(len(new), len(entries)-1)
        self.assertNotIn(original["id"], {x["id"] for x in new})
        self.assertTrue(all(x["first_seen_at"] == self.today for x in new))
        self.assertEqual(fu.append_jftc_supplement(entries, self.source, ids, urls,
                                                  "2026-12-11T00:00:00Z", "2026-12-11"), [])

    def test_failed_automatic_source_remains_error_in_report(self):
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder) / "raw.json"
            report = Path(folder) / "report.json"
            supplement = Path(folder) / "supplement.json"
            supplement.write_text(json.dumps(self.doc), encoding="utf-8")
            with mock.patch.object(fu, "SOURCES", [self.source]), \
                    mock.patch.object(fu, "RAW_ITEMS_PATH", raw), \
                    mock.patch.object(fu, "SOURCE_FETCH_REPORT_PATH", report), \
                    mock.patch.object(fu, "current_jst_date", return_value=self.today), \
                    mock.patch.object(fu, "fetch_source_entries", side_effect=OSError("blocked")):
                self.assertEqual(fu.run(1, False, jftc_supplement=supplement), 1)
            result = json.loads(report.read_text())
            self.assertEqual(result["sources"][0]["status"], "error")
            self.assertEqual(result["sources"][0]["new_count"], 0)
            self.assertEqual(result["supplemental_ingestion"]["new_count"], len(self.doc["entries"]))
            self.assertEqual(len(json.loads(raw.read_text())), len(self.doc["entries"]))

    def test_invalid_batch_isolated_from_normal_collection(self):
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder) / "raw.json"
            report = Path(folder) / "report.json"
            supplement = Path(folder) / "supplement.json"
            supplement.write_text("not json", encoding="utf-8")
            normal = self.load(self.doc)[0]
            with mock.patch.object(fu, "SOURCES", [self.source]), \
                    mock.patch.object(fu, "RAW_ITEMS_PATH", raw), \
                    mock.patch.object(fu, "SOURCE_FETCH_REPORT_PATH", report), \
                    mock.patch.object(fu, "current_jst_date", return_value=self.today), \
                    mock.patch.object(fu, "fetch_source_entries", return_value=([normal], self.source["url"])):
                self.assertEqual(fu.run(1, False, jftc_supplement=supplement), 0)
            result = json.loads(report.read_text())
            self.assertEqual(result["sources"][0]["status"], "success")
            self.assertEqual(result["supplemental_ingestion"]["status"], "error")
            self.assertEqual(result["supplemental_ingestion"]["new_count"], 0)
            self.assertEqual(len(json.loads(raw.read_text())), 1)
