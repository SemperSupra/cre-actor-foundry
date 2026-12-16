import copy
import math
import unittest
from dataclasses import replace
from statistics import fmean

from cre_foundry.compose import (SEEDS, assemble, decision, host_id, middle,
                                 prediction, report, train_one)
from cre_foundry.sparse import Network, expert


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.host = Network([expert(1), expert(2)], [[6., 0.]])

    def train(self, i):
        return train_one(self.host, (-.67, .67), middle(i, i, 32), 13+i, i)

    def test_isolated_fit_and_reversible_views(self):
        before = host_id(self.host)
        a = self.train(2)
        b = self.train(3)
        self.assertEqual(self.train(2), a)
        self.assertEqual(host_id(self.host), before)
        both = assemble(self.host, [a, b])
        self.assertEqual(host_id(both), host_id(assemble(self.host, [b, a])))
        old = copy.deepcopy(both)
        old.blocks.pop()
        old.gate.pop()
        self.assertEqual(host_id(old), host_id(assemble(self.host, [a])))
        self.assertEqual(host_id(assemble(self.host, [])), before)

    def test_reject_incompatible_inputs(self):
        a = self.train(2)
        with self.assertRaisesRegex(ValueError, "collision"):
            assemble(self.host, [a, a])
        with self.assertRaises(ValueError):
            assemble(self.host, [replace(a, slot=0)])
        self.host.gate[0][0] += .01
        with self.assertRaisesRegex(ValueError, "mismatch"):
            assemble(self.host, [a])

    def test_preservation_by_independent_singleton_replay(self):
        a, b = self.train(2), self.train(3)
        model = assemble(self.host, [a, b])
        refs = [self.host, self.host, assemble(self.host, [a]), assemble(self.host, [b])]
        seen = set()
        for i in range(-100, 101):
            cue = i/100
            winner = model.route(cue)[0]
            seen.add(winner)
            self.assertAlmostEqual(prediction(model, .33, cue, True),
                                   refs[winner].forward(.33, cue)[0], places=12)
        self.assertEqual(seen, set(range(4)))

    def test_limits_and_nonfinite_observations(self):
        base, solo = [.02, .02, .5, .5], [.02, .02, .03, .03]
        good = [.03, .03, .04, .04]
        self.assertTrue(all(all(v) for v in decision(base, solo, good).values()))
        self.assertFalse(decision(base, solo, [.04, .02, .05, .46])['retain'][0])
        self.assertFalse(decision(base, solo, [.04, .02, .05, .46])['compose'][0])
        self.assertFalse(decision(base, solo, [.04, .02, .05, .46])['gain'][1])
        for bad in ([1], [1, 1, 1, -1], [1, 1, 1, math.nan], [1, 1, 1, math.inf]):
            with self.assertRaises(ValueError):
                decision(base, solo, bad)

    def test_independent_gate_and_accounting(self):
        result = report()
        self.assertTrue(result['structural'])
        self.assertEqual(tuple(t['seed'] for t in result['trials']), SEEDS)
        for t in result['trials']:
            diag = t['diagnostic']
            self.assertEqual([sum(row) for row in diag['counts']], [256]*4)
            for name, method in t['methods'].items():
                error = diag['squared_error_by_match_then_mismatch'][name]
                self.assertAlmostEqual(sum(error)/1024, fmean(method['mse']), places=12)
                limits = [t['warm'][0]+.01, t['warm'][1]+.01,
                          min(t['single_a'][2]+.01, t['warm'][2]-.05),
                          min(t['single_b'][3]+.01, t['warm'][3]-.05)]
                self.assertEqual(method['quality'], all(v <= lim for v, lim in
                                                        zip(method['mse'], limits, strict=True)))
        for name, status in result['quality'].items():
            self.assertEqual(status, all(t['methods'][name]['quality'] for t in result['trials']))
