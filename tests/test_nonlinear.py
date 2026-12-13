import unittest
from cre_foundry.nonlinear import FFN, Token, calibrate, experiment, make_tokens

class NonlinearTests(unittest.TestCase):
    def test_feature_conditioned_routing_on_independent_seeds(self):
        for seed in (23, 71, 103):
            with self.subTest(seed=seed):
                receipt=experiment(seed)
                self.assertEqual('PASS',receipt['status'])
                self.assertTrue(all(receipt['checks'].values()))
                self.assertLess(receipt['hard_top1_mse'],.015)
                self.assertGreater(receipt['flipped_context_mse'],receipt['uniform_mse'])
                self.assertEqual(receipt['parameters']['each_ffn'],25)
    def test_router_only_sees_x_and_context(self):
        from cre_foundry.nonlinear import route
        self.assertEqual(route.__code__.co_varnames[:6],('sensor','actuator','x','context','a','b'))
    def test_empty_training_rejected(self):
        model=FFN(23)
        with self.assertRaises(ValueError):
            model.train(tuple())
        with self.assertRaises(ValueError):
            calibrate(tuple(),model,model)
    def test_disjoint_data_and_context_correlation(self):
        a=make_tokens(23);b=make_tokens(100023)
        self.assertEqual(len(a),192)
        self.assertNotEqual(a,b)
        self.assertTrue(all(t.context > 0 for t in a if t.family=='sensor'))
        self.assertTrue(all(t.context < 0 for t in a if t.family=='actuator'))

if __name__ == '__main__':
    unittest.main()
