import unittest
from cre_foundry.mechanics import Expert, DOMAINS, samples, train_affine, experiment

class MechanicsTests(unittest.TestCase):
    def test_two_independent_seeds(self):
        for seed in (23, 71):
            with self.subTest(seed=seed):
                result = experiment(seed)
                self.assertEqual('PASS',result['status'])
                self.assertTrue(all(result['checks'].values()))
                self.assertEqual(result['parameter_counts']['dense_control'],result['parameter_counts']['three_experts'])

    def test_unknown_domain_and_empty_training_fail_closed(self):
        with self.assertRaises(ValueError):
            samples('private-device',23)
        with self.assertRaises(ValueError):
            train_affine(Expert(0,0),())

    def test_substitution_direction_is_task_conditioned(self):
        result=experiment(23)
        matrix=result['substitution_mse_directed']
        self.assertEqual(set(matrix),set(DOMAINS))
        self.assertLess(matrix['sensor']['sensor'],matrix['sensor']['baseline'])
        self.assertLess(matrix['actuator']['actuator'],matrix['actuator']['baseline'])
        self.assertNotEqual(matrix['sensor']['actuator'],matrix['actuator']['sensor'])

if __name__ == '__main__':
    unittest.main()
