import unittest
from cre_foundry.oracle import (execute, create_sensor, observe, qualify,
                                EXPECTED_MEMORY16, EXPECTED_PORT1, experiment)

class InstrumentationTests(unittest.TestCase):
    def test_independent_fixture_and_negative_controls(self):
        receipt=experiment()
        self.assertEqual('PASS',receipt['status'])
        self.assertEqual(6,receipt['trace_events'])
        self.assertTrue(all(receipt['checks'].values()))

    def test_wrong_sensor_and_untrusted_claim_rejected(self):
        trace=execute()
        sensor=create_sensor('memory-write','16')
        self.assertEqual(EXPECTED_MEMORY16,observe(sensor,trace))
        self.assertFalse(qualify(sensor,trace,EXPECTED_PORT1))
        self.assertFalse(qualify(sensor,tuple(),EXPECTED_MEMORY16))
        self.assertFalse(qualify(sensor,trace,tuple()))

    def test_invalid_sensor_and_opcode_fail_closed(self):
        with self.assertRaises(ValueError):
            create_sensor('network-scanner','localhost')
        with self.assertRaises(ValueError):
            create_sensor('memory-write','')
        with self.assertRaises(ValueError):
            execute((('network','scan'),))

if __name__ == '__main__':
    unittest.main()
