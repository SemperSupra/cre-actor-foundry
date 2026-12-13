import unittest
from cre_foundry.synthesizer import SensorSpec, admit, create_source, run_source, experiment
from cre_foundry.oracle import execute,EXPECTED_MEMORY16

class SynthesizerTests(unittest.TestCase):
    def test_instrumentation_compiles_and_executes_with_independent_oracle(self):
        receipt=experiment()
        self.assertEqual('PASS',receipt['status'])
        self.assertTrue(all(receipt['checks'].values()))
        self.assertEqual(3,receipt['generated_distinct_sensors'])

    def test_restricted_template_does_not_execute_injected_source(self):
        spec=SensorSpec('memory-write','16')
        trace=execute()
        generated=create_source(spec)
        self.assertEqual(run_source(spec,trace),EXPECTED_MEMORY16)
        for bad in (generated+'\nimport os\n', 'import os\n'+generated,
                    generated.replace('== "16"', '== "17"')):
            with self.subTest(source=bad[-30:]):
                with self.assertRaises(ValueError):
                    run_source(spec,trace,bad)

    def test_fail_closed_input_classes(self):
        invalid=(('memory-write','0001'),('memory-write','4097'),
                 ('port-write','16'),('register-write','r16'),
                 ('memory-write','16;import os'),('syscall','exec'))
        for kind,target in invalid:
            with self.subTest(kind=kind,target=target):
                with self.assertRaises(ValueError):
                    admit(SensorSpec(kind,target))

    def test_reproducibility(self):
        spec=SensorSpec('memory-write','16')
        self.assertEqual(create_source(spec),create_source(spec))

if __name__ == '__main__':
    unittest.main()
