import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import stage_professional_samples as s
class TestStageProfessional(unittest.TestCase):
    def test_checked_in_samples_match_pinned_bytes_and_index(self):
        source=Path(__file__).resolve().parents[1]/"docs/professional/samples"
        expected=s.stage(source,source,apply=False)
        actual=json.loads((source/"sample-index.json").read_text(encoding="utf-8"))
        self.assertEqual(actual,expected)

    def test_verify_stage_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); source=root/"source";source.mkdir(); dest=root/"samples"
            data=b"sample";(source/"a.pdf").write_bytes(data)
            with mock.patch.object(s,"FILES",{"a.pdf":(len(data),hashlib.sha256(data).hexdigest())}):
                s.stage(source,dest)
                self.assertFalse(dest.exists())
                s.stage(source,dest,True)
                self.assertEqual((dest/"a.pdf").read_bytes(),data)
                with self.assertRaises(ValueError):s.stage(source,dest,True)
    def test_tamper_blocks_before_write(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/"a.pdf").write_bytes(b"tampered")
            with mock.patch.object(s,"FILES",{"a.pdf":(6,hashlib.sha256(b"sample").hexdigest())}):
                with self.assertRaises(ValueError):s.stage(root,root/"dest",True)
                self.assertFalse((root/"dest").exists())
