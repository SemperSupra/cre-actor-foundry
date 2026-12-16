import unittest

from cre_foundry.precision import paired
from cre_foundry.scenarios import PANELS, SEEDS, schedule


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = SEEDS[0]
        cls.groups = paired(10*cls.seed + 8, 256)
        cls.rows = {k: schedule(cls.seed, k, cls.groups)
                    for cases in PANELS.values() for k in cases}

    def test_paired_permutation_without_mutation(self):
        clean = self.rows["clean"]
        pristine = paired(10*self.seed + 8, 256)
        self.assertEqual(self.groups, pristine)
        original = [item for group in pristine for item in group]
        ordered = [(row.token, row.fine) for row in clean]
        self.assertCountEqual(ordered, original)
        self.assertNotEqual(ordered, original)
        self.assertEqual(schedule(self.seed, "clean", self.groups), clean)
        self.assertTrue(all(r.lost == (False, False) and r.cue == r.token.cue
                            and abs(r.reference[0]) <= .002 and abs(r.reference[1]) <= .001
                            for r in clean))
        for rows in self.rows.values():
            self.assertEqual([r.token for r in rows], [r.token for r in clean])

    def test_matched_failures_and_burst_clustering(self):
        masks = {k: [r.lost for r in rows] for k, rows in self.rows.items()}
        iid = [a for a, _ in masks["iid"]]
        self.assertEqual(masks["persistent"], [(m, m) for m in iid])
        # Fixed, pre-query fixture counts. Do not equate these with failed reads.
        for case, expected in (("iid", (106, 6, 8)), ("burst", (96, 76, 74)),
                               ("mixed", (118, 41, 76))):
            first = [a for a, _ in masks[case]]
            self.assertEqual((sum(first), sum(a and b for a, b in zip(first, first[1:])),
                              sum(a and b for a, b in masks[case])), expected)
        for start in range(0, 1024, 64):
            block = slice(start, start + 64)
            self.assertIn(masks["mixed"][block], [masks[k][block] for k in
                                                   ("iid", "persistent", "burst")])

    def test_step_sign_ramp_and_no_premature_change(self):
        for seed, sign in ((SEEDS[0], 1), (SEEDS[1], -1)):
            clean = schedule(seed, "clean", self.groups)
            shared = schedule(seed, "shared_step", self.groups)
            fine = schedule(seed, "fine_step", self.groups)
            ramp = schedule(seed, "shared_ramp", self.groups)
            for shifted in (shared, fine):
                self.assertEqual(shifted[:467], clean[:467])
            for i, t in enumerate(clean):
                step = sign*.025 if i >= 467 else 0.
                self.assertEqual(shared[i].cue, t.cue + step)
                self.assertEqual(fine[i].cue, t.cue)
                self.assertEqual(fine[i].fine, t.fine + step)
                self.assertEqual(shared[i].fine, fine[i].fine)
                self.assertEqual(fine[i].reference, (t.reference[0], t.reference[1] + step))
                self.assertEqual(shared[i].reference, tuple(v + step for v in t.reference))
                bias = sign*.04*i/1023
                self.assertEqual(ramp[i].cue, t.cue + bias)
                self.assertEqual(ramp[i].fine, t.fine + bias)
                self.assertEqual(ramp[i].reference, tuple(v + bias for v in t.reference))

    def test_compound_factors_reuse_parent_draws(self):
        for case, loss, drift in (("mixed_ramp", "mixed", "shared_ramp"),
                                  ("mixed_step", "mixed", "fine_step"),
                                  ("burst_step", "burst", "shared_step")):
            for a, b, c in zip(self.rows[case], self.rows[loss], self.rows[drift], strict=True):
                self.assertEqual(a.lost, b.lost)
                self.assertEqual((a.cue, a.fine, a.reference), (c.cue, c.fine, c.reference))

    def test_reject_unknown_or_unbalanced_inputs(self):
        for seed, case, groups in ((1, "clean", self.groups), (self.seed, "typo", self.groups),
                                   (self.seed, "burst", self.groups[1:]),
                                   (self.seed, "iid", self.groups[::-1]),
                                   (self.seed, "mixed", [g[:-1] for g in self.groups])):
            with self.assertRaises(ValueError):
                schedule(seed, case, groups)
