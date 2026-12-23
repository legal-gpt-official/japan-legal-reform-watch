import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import explainer_evidence as ev


class RefillTests(unittest.TestCase):
    def setUp(self):
        self.seeds = [f"raw-{i:016x}" for i in range(50)]
        self.queue = {"entries": [dict(kind="new", suggested_seed_item_id=s) for s in self.seeds]}
        self.index = SimpleNamespace(raw_by_id=dict.fromkeys(self.seeds),
                                     closure=lambda ids: ids, fingerprint=lambda ids: "fresh")
        self.packs = {s: dict(status="ready" if i < 16 else "draft_only", source_fingerprint="fresh")
                      for i, s in enumerate(self.seeds)}

    def plan(self, top=25, **kwargs):
        with patch.object(ev, "load_pack", side_effect=lambda seed, _: self.packs.get(seed)):
            rows = ev.wanted_seeds(self.queue, kwargs.get("ledger"), top, True,
                                   rotation_day=date(2026, 12, 18), index=self.index,
                                   pack_dir=Path("."), canonical=kwargs.get("canonical"))
        return [s for s, _ in rows]

    def test_fill_gap_within_cap_and_preserve_core(self):
        del self.packs[self.seeds[49]]
        self.packs[self.seeds[48]]["source_fingerprint"] = "old"
        for i in range(41, 48):
            self.packs[self.seeds[i]]["status"] = "partial"
        rows = self.plan()
        self.assertEqual(set(rows[:2]), set(self.seeds[-2:]))
        self.assertTrue(set(rows[2:4]) <= set(self.seeds[41:48]))
        self.assertEqual(len(set(rows)), 25)
        self.assertEqual(len(rows), 25)
        self.assertTrue(set(self.seeds[:10]) <= set(rows))
        self.assertEqual(self.plan(None), self.seeds)
        self.assertEqual(self.plan(0), [])

    def test_sufficient_stock_keeps_rotation(self):
        for i in range(16, 20):
            self.packs[self.seeds[i]]["status"] = "ready"
        del self.packs[self.seeds[-1]]
        expected = ev.wanted_seeds(self.queue, None, 25, True, rotation_day=date(2026, 12, 18))
        self.assertEqual(self.plan(), [s for s, _ in expected])

    def test_reservations_small_queue_and_low_stock(self):
        self.packs.clear()
        self.queue["entries"] = self.queue["entries"][:6]
        rows = self.plan(ledger={"dossiers": {"w": {"seed_item_id": self.seeds[1]}}},
                         canonical={"x": {"related_item_ids": self.seeds[:1]}})
        self.assertEqual(rows[0], self.seeds[1])
        self.assertEqual(len(rows), 5)
        self.assertEqual(set(rows), set(self.seeds[1:6]))

    def test_low_stock_cannot_displace_the_whole_rotation(self):
        self.packs.clear()
        for top in range(1, 55):
            rows = self.plan(top)
            self.assertEqual(len(rows), min(50, top))
            self.assertEqual(len(set(rows)), len(rows))
            if top >= 20:
                self.assertTrue(set(self.seeds[:10]) <= set(rows))

    def test_revision_window_keeps_rank_and_uses_linked_text(self):
        rows = [{"suggested_seed_item_id": str(i)} for i in range(90)]
        url = "https://laws.e-gov.go.jp/law/?lawid=335M50000100012_20261001_508M60000100121"
        idx = SimpleNamespace(raw_by_id={str(i): {"source_url": url} for i in range(51, 90)},
                              closure=lambda ids: ids + (["linked"] if ids == ["50"] else []))
        idx.raw_by_id["linked"] = {"source_url": url}
        self.assertEqual(ev.ex.candidate_window(rows, idx), rows[:75])
        idx.raw_by_id.update({str(i): {"source_url": url} for i in range(21)})
        self.assertEqual(ev.ex.candidate_window(rows, idx), rows[:69])
        idx.raw_by_id.clear()
        self.assertEqual(ev.ex.candidate_window(rows, idx), rows[:50])

    def test_direct_missing_before_drafts_with_bounded_rotation(self):
        self.packs.clear()
        for seed in self.seeds[-15:]:
            self.index.raw_by_id[seed] = {"source_url": "https://laws.e-gov.go.jp/?lawid=A_20260101_B"}
        rows = self.plan()
        self.assertTrue(set(rows[:10]) <= set(self.seeds[-15:]))
        self.assertTrue(set(self.seeds[:10]) <= set(rows))
        self.assertEqual(len(set(rows)), 25)
        for seed in self.seeds[:24]:
            self.packs[seed] = dict(status="ready", source_fingerprint="fresh")
        self.assertIn(self.plan()[0], self.seeds[-15:])
        self.packs[self.seeds[24]] = dict(status="ready", source_fingerprint="fresh")
        self.assertEqual(self.plan()[0], self.seeds[0])

    def test_fixed_refill_does_not_starve_other_candidates(self):
        for seed in self.seeds:
            self.packs[seed]["status"] = "draft_only"
        for seed in self.seeds[-10:]:
            del self.packs[seed]
        seen = set()
        with patch.object(ev, "load_pack", side_effect=lambda seed, _: self.packs.get(seed)):
            for n in range(6):
                rows = ev.wanted_seeds(self.queue, None, 25, True, rotation_day=date(2026, 12, 1 + n),
                                       index=self.index, pack_dir=Path("."))
                seen.update(seed for seed, _ in rows)
        self.assertEqual(seen, set(self.seeds))
