"""Offline coverage of the dashboard release gate across year changes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_public_archives as archives
import work_live_gate as gate


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "data").mkdir()

    def build(self, year, count):
        rows = [{"id": str(i), "published_at": f"{year}-01-01"} for i in range(count)]
        rows.append({"id": "previous", "published_at": f"{year-1}-12-31"})
        (self.root / gate.CANONICAL).write_text(json.dumps(rows), encoding="utf-8")
        archives.write_archives(*archives.build_archive_payload(rows),
                                manifest_path=self.root / gate.MANIFEST,
                                archive_dir=self.root / "data/archive")

    def test_rollover_and_threshold(self):
        for year, count, name in [(2026, 101, "preview"), (2027, 1, "2027"),
                                  (2027, 100, "2027"), (2027, 101, "preview")]:
            with self.subTest(year=year, count=count):
                self.build(year, count)
                self.assertEqual(gate.release_files(self.root),
                                 (gate.MANIFEST, f"data/archive/{name}.json", gate.CANONICAL))

    def test_missing_or_stale_first_load_fails(self):
        for count, name in [(1, "2027"), (101, "preview")]:
            self.build(2027, count)
            path = self.root / f"data/archive/{name}.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                gate.release_files(self.root)
            path.unlink()
            with self.assertRaises(ValueError):
                gate.release_files(self.root)

    def test_missing_preview_declaration_is_not_a_fallback(self):
        self.build(2027, 101)
        path = self.root / gate.MANIFEST
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["preview"]
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            gate.release_files(self.root)

    def test_local_only_and_live_mismatch(self):
        self.build(2027, 1)
        files = gate.release_files(self.root)
        with patch.object(gate, "release_files", return_value=files), \
                patch.object(gate, "matches", return_value=True) as match, \
                patch.object(gate.time, "sleep"):
            gate.main(["--local-only"])
            match.assert_not_called()
            gate.main([])
            self.assertEqual(match.call_args_list, [call(path) for path in files])
            match.side_effect = lambda path: path != files[1]
            with self.assertRaises(SystemExit):
                gate.main([])
