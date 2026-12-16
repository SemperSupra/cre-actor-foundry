import copy
import unittest
from unittest.mock import patch

from cre_foundry.sparse import (Network, controls, expert, fit, insert, run,
                                sample, score)


class SparseTests(unittest.TestCase):
    def setUp(self):
        self.host = Network([expert(1), expert(2)], [[6., .03]])
        self.model = insert(self.host, 3, 'expand', 'random')

    def test_exactly_one_block_read_and_updated(self):
        class Trap(list):
            def __iter__(self):
                raise AssertionError("unselected FFN evaluated")

        for cue, index in [(-.9, 0), (.9, 1), (.05, 2)]:
            m = copy.deepcopy(self.model)
            for i, block in enumerate(m.blocks):
                if i != index:
                    m.blocks[i] = Trap(block)
            self.assertEqual(m.step(.3, cue, .42), index)
            changed = [a != b for a, b in zip(m.blocks, self.model.blocks)]
            self.assertEqual(changed, [i == index for i in range(3)])

    def test_gradient_by_central_difference(self):
        # Check all scalars, including inactive experts, away from top-1 ties.
        m = self.model
        for cue in (-.81, .78, .07):
            out = copy.deepcopy(m)
            out.step(.4, cue, .1, rate=1.)
            def rows(net):
                return net.gate + sum(net.blocks, [])
            def loss():
                return .5 * (m.forward(.4, cue)[0] - .1)**2
            for before, after in zip(rows(m), rows(out)):
                for i, v in enumerate(before):
                    before[i] = v + 1e-6
                    high = loss()
                    before[i] = v - 1e-6
                    low = loss()
                    before[i] = v
                    self.assertAlmostEqual(v - after[i], (high-low)/2e-6, places=7)

    def test_router_freeze_and_delayed_schedule(self):
        data = sample(71, 3)
        for schedule, first in [('frozen', 4), ('delayed', 2), ('live', 0)]:
            m = copy.deepcopy(self.model)
            with patch.object(m, 'step', wraps=m.step) as step:
                report = fit(m, data, schedule, 4)
                self.assertEqual([call.args[-1] for call in step.call_args_list],
                                 [False]*(first*len(data)) + [True]*((4-first)*len(data)))
            self.assertEqual(report['gate_changed'], schedule != 'frozen')

    def test_clone_is_isolated_and_adapter_host_is_frozen(self):
        initial = copy.deepcopy(self.host.blocks)
        clone = insert(self.host, 3, 'expand', 'clone')
        self.assertEqual(clone.blocks[0], clone.blocks[2])
        clone.step(.2, 0., 1.)
        self.assertNotEqual(clone.blocks[0], clone.blocks[2])
        adapter = Network([expert(i, zero_output=True) for i in range(3)],
                          copy.deepcopy(self.model.gate), self.host)
        self.assertEqual(adapter.forward(.2, .5)[0], self.host.forward(.2, .5)[0])
        fit(adapter, sample(1, 3), 'live')
        self.assertEqual(self.host.blocks, initial)
        self.assertEqual(self.host.gate, [[6., .03]])
        self.assertEqual(insert(self.host, 5, 'replace', 'clone').parameters(), 42)

    def test_nonmutating_interventions_and_bad_measurement(self):
        initial = copy.deepcopy(self.model.blocks)
        data = sample(11, 6)
        self.assertEqual(set(controls(self.model, data)), {'ablate', 'collision', 'swap'})
        self.assertEqual(initial, self.model.blocks)
        with self.assertRaises(ArithmeticError):
            score(lambda x, cue: float('nan'), data)

    def test_replay(self):
        a, b = run(23), run(23)
        self.assertTrue(all(a['checks'].values()))
        self.assertEqual(len(a['results']), 15)
        self.assertEqual(a['data_sha256'], b['data_sha256'])
        for k, v in a['results'].items():
            for field in ('mse', 'new', 'old', 'route_counts'):
                self.assertEqual(v[field], b['results'][k][field])
