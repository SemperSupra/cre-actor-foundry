"""Mechanism checks independent of whether the learned model scores well."""
from copy import deepcopy
import math
import unittest

from cre_foundry.transformer_pilot import Block, examples, lookup


class PilotTests(unittest.TestCase):
    def test_split_is_disjoint_and_balanced(self):
        splits = []
        for held_out in (False, True):
            rows = list(examples(held_out))
            contexts = {tokens for tokens, _ in rows}
            self.assertEqual(len(contexts), 384)
            self.assertEqual(len(rows), len(contexts))
            self.assertTrue(all(lookup(t) == label for t, label in rows))
            for ch in (0, 1):
                self.assertEqual(sum(label for t, label in rows if t[-1][-1] == ch), 96)
            splits.append(contexts)
        self.assertTrue(splits[0].isdisjoint(splits[1]))

    def test_mask_hides_future_from_prediction_and_gradients(self):
        tokens, label = next(examples(False))
        for sparse in (False, True):
            model = Block(71, sparse)
            expected = model.forward(tokens, 3, label)
            for margin in (-20, 20):
                suffix = ((1, 0, 0, margin, 0, 0),)
                self.assertEqual(expected, model.forward(tokens + suffix, 3, label))
            changed = ((1, 0, 0, 1, 0, 0),) + tokens[1:]
            self.assertNotEqual(expected[0], model.forward(changed, 3, label)[0])
            with self.assertRaises(ValueError):
                model.forward(tokens, -1)

    def test_matched_initialization_and_forward_cost(self):
        dense, sparse = Block(23, False), Block(23, True)
        a, b = dense.weights, sparse.weights
        for key in ('q', 'k', 'v', 'o', 'read'):
            self.assertEqual(a[key], b[key])
        self.assertEqual(a['up0'], b['up0'] + b['up1'])
        self.assertEqual(a['down0'], [x+y for x, y in zip(b['down0'], b['down1'])])
        self.assertEqual(dense.cost(4), dict(parameters=150, active_parameters=150,
                                             forward_macs=282))
        self.assertEqual(sparse.cost(4), dict(parameters=156, active_parameters=120,
                                              forward_macs=252))

    def test_sparse_updates_only_selected_expert(self):
        routes = set()
        for tokens, label in list(examples(False))[:2]:
            model = Block(71, True)
            before = deepcopy(model.weights)
            active = model.step(tokens, label)
            routes.add(active)
            unchanged = {name for name, old in before.items() if old == model.weights[name]}
            self.assertEqual(unchanged, {f'up{1-active}', f'down{1-active}'})
        self.assertEqual(routes, {0, 1})

    def test_gradients_against_central_differences(self):
        eps = 1e-5
        for sparse in (False, True):
            model = Block(71, sparse)
            for tokens, label in list(examples(False))[:2]:
                _, active, gradients = model.forward(tokens, 3, label)

                def loss():
                    p, branch, _ = model.forward(tokens, 3)
                    self.assertEqual(active, branch)
                    return -math.log(p if label else 1-p)

                for name, matrix in model.weights.items():
                    for i, row in enumerate(matrix):
                        for j, old in enumerate(row):
                            row[j] = old+eps
                            high = loss()
                            row[j] = old-eps
                            low = loss()
                            row[j] = old
                            analytic = gradients[name][i][j] if name in gradients else 0.
                            self.assertAlmostEqual(analytic, (high-low)/(2*eps), delta=1e-7,
                                                   msg=(sparse, active, name, i, j))
