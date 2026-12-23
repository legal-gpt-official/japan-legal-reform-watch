import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import explainer_preflight as pf


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.index = SimpleNamespace(raw_by_id=dict.fromkeys("abcd"), closure=lambda ids: ids)
        links = {"bad": "a", "one": "ab", "two": "bc", "good": "d"}
        self.en = {k: dict(status="published", related_item_ids=list(v)) for k, v in links.items()}
        self.rows = [dict(dossier_id=k, errors=["bad"] if k == "bad" else [], warnings=[]) for k in links]
        self.states = {k: dict(seed_item_id=v[0]) for k, v in links.items()}
        self.bundles = {k: {"translations": {"ja": {"a": 1}, "zh-Hans": {"a": 1}}} for k in links}

    def split(self):
        return pf.split_candidates(self.rows, self.en, self.states, self.bundles, self.index)

    def test_transitive_hold(self):
        self.assertEqual(self.split(), ["good"])
        self.assertTrue(self.rows[0]["errors"])
        self.states["good"]["hold"] = {"state": "RETRY_WAIT"}
        self.assertEqual(self.split(), [])

    def test_unknown_scope(self):
        del self.en["bad"]
        self.assertEqual(self.split(), [])

    def test_missing_translation(self):
        del self.bundles["good"]["translations"]["ja"]
        self.assertEqual(self.split(), [])

    def test_extract_preserves_bytes_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            out = Path(tmp) / "split"
            for folder, data in zip(("explainers", "explainer_state", "explainer_locales"),
                                    (self.en, self.states, self.bundles)):
                file = root / "data" / folder / "good.json"
                file.parent.mkdir(parents=True)
                file.write_bytes(json.dumps(data["good"], indent=4).encode() + b"\n")
            args = (self.split(), self.en, self.states, self.bundles, root)
            pf.export_subset(out, *args)
            self.assertEqual(len(list(out.rglob("*.json"))), 3)
            for f in out.rglob("*.json"):
                self.assertEqual(f.read_bytes(), (root / f.relative_to(out)).read_bytes())
            with self.assertRaises(FileExistsError):
                pf.export_subset(out, *args)
            with self.assertRaises(ValueError):
                pf.export_subset(root / "split", *args)
