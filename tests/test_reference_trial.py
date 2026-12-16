from dataclasses import replace
import os
import unittest
from unittest.mock import patch

from cre_foundry.blind import run_actor as run_periodic
from cre_foundry.precision import paired
from cre_foundry.reference_trial import SEEDS, run_actor, schedule, trials
from cre_foundry.scenarios import Sample
from cre_foundry.sparse import Token

CUTS = [-.33, 0., .33]
NEAR = Sample(Token(0., .02, 0., 3), .02, .02, (False, False), (0., 0.))
FAR = replace(NEAR, cue=.6, fine=.6)


class ReferenceTrialTests(unittest.TestCase):
    def test_stratified_shared_shift(self):
        phases = []
        groups = paired(42, 256)
        for seed in SEEDS:
            onset, rows = schedule(seed, groups)
            self.assertTrue(256 <= onset < 768)
            phases.append((onset % 32) // 4)
            self.assertEqual(rows[onset-1].cue, rows[onset-1].token.cue)
            self.assertAlmostEqual(abs(rows[onset].cue - rows[onset].token.cue), .025)
        self.assertCountEqual(phases, range(8))

    def test_hidden_data_and_environment_do_not_reach_worker(self):
        other = replace(FAR, token=Token(.5, .99, 123., 1), fine=.8)
        a = run_actor("boundary", CUTS, [FAR, FAR], "available")
        with patch.dict(os.environ, {"PANEL": "correlated", "SEED": "6211"}):
            b = run_actor("boundary", CUTS, [other, replace(other, reference=(.1, .1))],
                          "correlated")
        self.assertEqual(a, b)

    def test_fixed_reproduces_r7_when_reference_available(self):
        _, samples = schedule(SEEDS[0], paired(42, 256))
        prior, _ = run_periodic("fixed", CUTS, samples)
        current, _ = run_actor("fixed", CUTS, samples, "available")
        self.assertEqual([(r.slot, r.cue, r.attempts, r.losses, r.references) for r in prior],
                         [(r.slot, r.cue, r.fine, r.lost, 2*r.reference) for r in current])

    def test_immediate_refresh_and_correlated_absence(self):
        shift = replace(NEAR, reference=(.025, .025))
        samples = [FAR]*7 + [replace(FAR, lost=(True, False)), shift]
        fixed, _ = run_actor("fixed", CUTS, samples, "available")
        fresh, _ = run_actor("boundary", CUTS, samples, "available")
        absent, _ = run_actor("boundary", CUTS, samples, "correlated")
        self.assertEqual(fixed[-1].slot, 3)
        self.assertEqual(fresh[-1].reason, "ambiguous")
        self.assertAlmostEqual(fresh[-1].cue, -.005)
        self.assertEqual(absent[-1].reason, "no_reference")
        self.assertIsNone(absent[-1].slot)
        self.assertTrue(absent[-1].reference and absent[-1].unavailable)

    def test_budget_reserves_periodic_pairs_even_under_full_loss(self):
        samples = [replace(NEAR, lost=(True, True))]*1024
        decisions, _ = run_actor("boundary", CUTS, samples, "available")
        self.assertEqual(sum(r.fine + 2*r.reference for r in decisions), 512)
        self.assertEqual(sum(r.reference for r in decisions), 32)
        self.assertTrue(all(r.slot is None for r in decisions))
        self.assertEqual(decisions[-1].reason, "budget")

    def test_cost_and_wrong_timing_accounting(self):
        available, correlated = trials(SEEDS[0])
        self.assertEqual(available["schedule"], correlated["schedule"])
        for rec in (available, correlated):
            for arm in rec["arms"].values():
                rows = arm["rows"]
                self.assertEqual(sum(r["wrong"] for r in rows),
                                 sum(arm[k] for k in ("before_step", "lag_errors", "after_refresh")))
                self.assertLessEqual(sum(r["reads"] for r in rows), 512)
                for row in rows:
                    self.assertEqual(row["reads"], row["references"] + row["fine"])
                    self.assertEqual(row["answered"] + row["refused"], 256)
                    self.assertEqual(row["refused"], sum(row[k] for k in
                                     ("missing", "ambiguous", "invalid", "budget", "no_reference")))
