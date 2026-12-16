import unittest

from cre_foundry.compose import assemble, prepare
from cre_foundry.precision import ORDER, calibrate, choose, report


class MeasurementTests(unittest.TestCase):
    def test_adjacent_thresholds_minimize_misclassification(self):
        groups = [[-9, -5, -4], [4, 7, 9], [-5, -2, 0], [-1, 2, 3]]
        cuts = calibrate(groups)
        for i, cut in enumerate(cuts):
            a, b = [groups[k] for k in ORDER[i:i+2]]
            def count(x):
                return sum(y >= x for y in a) + sum(y < x for y in b)
            self.assertEqual(count(cut), min(count(x/2) for x in range(-20, 21)))
        with self.assertRaises(ValueError):
            calibrate([[0]]*4)

    def test_extra_feature_only_routes(self):
        host, _, a, b, _ = prepare(33)
        net = assemble(host, [a, b])
        cuts = [-.33, 0, .33]
        for cue in (-.7, -.1, .1, .7):
            y, i = choose(net, .17, cue, cue, cuts)
            self.assertEqual(choose(net, .17, cue, cue+.01, cuts), (y, i))
            ref = [host, host, assemble(host, [a]), assemble(host, [b])][i]
            self.assertAlmostEqual(ref.forward(.17, cue)[0], y, places=12)
        _, i = choose(net, .17, -.1, .1, cuts)
        self.assertEqual(i, 3)

    def test_screen_gates_on_all_regions_and_seeds(self):
        r = report()
        self.assertTrue(r['structural'])
        self.assertEqual(len(r['trials']), 5)
        for name, result in r['quality'].items():
            passed = []
            for t in r['trials']:
                arm = t['arms'][name]
                self.assertEqual(len(arm['mse']), 4)
                self.assertTrue(all(0 <= n <= 256 for n in arm['off_slot']))
                limits = [x+.01 for x in t['warm'][:2]+t['standalone']]
                passed.append(all(x <= y for x, y in zip(arm['mse'], limits, strict=True))
                              and all(arm['mse'][i] <= t['warm'][i]-.05 for i in (2, 3)))
                self.assertEqual(passed[-1], arm['quality'])
            self.assertEqual(result, all(passed))
