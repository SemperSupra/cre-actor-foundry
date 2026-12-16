import math
import unittest
from unittest.mock import Mock, patch

from cre_foundry.compose import assemble, prepare
from cre_foundry.selective import (COARSE_BAND, FINE_BAND, Observation, Outcome,
                                   dispatch, grade, summarize, trial)
from cre_foundry.sparse import Token


class SelectiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        host, _, a, b, _ = prepare(1103)
        cls.net = assemble(host, [a, b])
        cls.cuts = (-.33, 0., .33)

    def call(self, policy, cue, read):
        return dispatch(policy, self.net, .35, cue, self.cuts, self.cuts, read)

    def test_outside_band_never_uses_alternate_input(self):
        for policy in ("coarse", "refuse", "query", "guard"):
            for cue in (-.99, .17, math.nextafter(COARSE_BAND, 1.)):
                read = Mock(side_effect=AssertionError("unexpected read"))
                self.assertIsNotNone(self.call(policy, cue, read).value)
                read.assert_not_called()

    def test_closed_bands_and_tie(self):
        for sign in (-1, 1):
            read = Observation(sign*.07, 7)
            self.assertIsNotNone(self.call("query", sign*COARSE_BAND, read).slot)
            self.assertEqual(read.calls, 1)
            self.assertEqual(self.call("guard", 0., lambda: sign*FINE_BAND).reason, "fine_band")
            self.assertIsNotNone(self.call("guard", 0., lambda: sign*.00801).slot)
        self.assertEqual(self.call("guard", 0., lambda: 0.).shadow, 3)
        self.assertEqual(self.call("query", 0., lambda: -.0001).slot, 2)

    def test_failed_or_inconsistent_fine_read_cannot_route(self):
        for read in (Mock(side_effect=OSError()), Mock(side_effect=ValueError()),
                     Mock(return_value=None), Mock(return_value=math.nan),
                     Mock(return_value=.085), Mock(return_value=True)):
            self.assertEqual(self.call("guard", 0., read).slot, None)
            read.assert_called_once_with()
        self.assertEqual(self.call("query", math.inf, None).reason, "invalid_input")
        with self.assertRaises(ValueError):
            self.call("bad_policy", 0., None)

    def test_cost_and_refusal_accounting(self):
        group = [(Token(0., 0., 1., 0), None)]*3
        replies = [Outcome(None, None, shadow=1), Outcome(None, None, shadow=0),
                   Outcome(None, None, reason='read_failed')]
        r = summarize(replies, group, [Outcome(.5, 0)]*3, 3)
        self.assertIsNone(r["mse"])
        self.assertEqual((r["avoided"], r["withheld"], r["unavailable"]), (1, 1, 1))
        self.assertAlmostEqual(r["risk"], .1)
        self.assertEqual(r["fallback"], .25)
        self.assertFalse(grade([r]*4, [1.]*4, [1.]*4)["selective"])

    def test_coverage_per_region_and_read_cap(self):
        base = dict(n=100, answered=90, reads=50, risk=.005, fallback=.5)
        rows = [base.copy() for _ in range(4)]
        def evaluate():
            return grade(rows, [.01, .01, .5, .5], [.01]*4)
        self.assertTrue(evaluate()['selective'])
        self.assertFalse(evaluate()['full'])
        self.assertFalse(evaluate()['coarse_fallback'])
        rows[0]['answered'] = 89
        rows[1]['answered'] = 100
        self.assertFalse(evaluate()['selective'])
        rows[0]['answered'] = 100
        rows[2]['reads'] = 51
        self.assertFalse(evaluate()['selective'])

    def test_independent_requests_and_loss_masks(self):
        with patch.dict("os.environ", SOURCE_HEAD_SHA="head", GITHUB_SHA="tree"):
            rec = trial(1601, 256, stress=True)
        self.assertEqual((rec["source"], rec["checkout"]), ("head", "tree"))
        self.assertTrue(all(rec['checks'].values()))
        arms = rec['arms']
        for i in range(4):
            q, g, lo, hi = [arms[k]['rows'][i] for k in
                             ("query", "guard", "missing_01", "missing_10")]
            self.assertEqual(q["mse"], arms["fine"]["rows"][i]["mse"])
            self.assertEqual(q["wrong"], g["wrong"] + g["avoided"])
            self.assertLessEqual(lo["unavailable"], hi["unavailable"])
            self.assertGreaterEqual(lo["answered"], hi["answered"])
            for row in (g, lo, hi):
                self.assertEqual(row["reads"], q["reads"])
                self.assertAlmostEqual(row["risk"]*row["n"],
                                       row["answered"]*row["mse"] + .1*row["refused"])
