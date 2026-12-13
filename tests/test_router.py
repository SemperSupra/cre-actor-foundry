import unittest
import os
from unittest.mock import patch
from cre_foundry.mechanics import Expert
from cre_foundry.router import experiment, softmax, calibrate

class RouterTests(unittest.TestCase):
    def test_outcome_learning_with_independent_seeds(self):
        for seed in (23,71):
            with self.subTest(seed=seed):
                receipt=experiment(seed)
                self.assertEqual('PASS',receipt['status'])
                self.assertTrue(all(receipt['checks'].values()))
                self.assertEqual(set(receipt['router_probabilities']),{'baseline','sensor','actuator'})

    def test_candidate_head_is_not_pull_request_merge_sha(self):
        with patch.dict(os.environ, {'SOURCE_HEAD_SHA':'head123','GITHUB_SHA':'merge456'}):
            receipt=experiment(23)
        self.assertEqual('head123',receipt['source_sha'])
        self.assertEqual('merge456',receipt['checkout_sha'])

    def test_softmax_shift_and_normalization(self):
        self.assertAlmostEqual(sum(softmax((1000.0,999.0,-1000.0))),1.0,places=14)
        self.assertEqual(softmax((0.0,0.0)),(.5,.5))

    def test_missing_training_examples_refused(self):
        with self.assertRaises(ValueError):
            calibrate((Expert(0,0),Expert(1,1)),tuple())
        with self.assertRaises(ValueError):
            calibrate((Expert(0,0),),tuple([1]))

if __name__ == '__main__':
    unittest.main()
