import unittest
from cre_foundry.path_evidence import resolve, unpack
from cre_foundry.path_lab import run


class PathTests(unittest.TestCase):
    def test_identity(self):
        for packet in [((0, 3), 1), ((1, 3), True), ((1, 4), 1), None]:
            self.assertIsNone(unpack(packet, (1, 3)))

    def test_domains(self):
        menu = {1: 0, 2: 0, 3: 1, 4: 2}
        read = lambda h: ((0, h), 1)
        self.assertIsNone(resolve(0, menu, read, 2, 2))
        self.assertIsNone(resolve(0, menu, self.fail, 5, None))
        self.assertEqual(resolve(0, menu, read, 3, 2), 1)

    def test_enumeration(self):
        self.assertEqual(run("residual")["results"]["resolved"], 112)
        self.assertEqual(run("witness")["results"]["resolved"], 102)

    def test_coupled(self):
        r = run("coupled")["results"]
        self.assertEqual(r["jitter-monitored"]["correct"], 256)
        self.assertEqual(r["jitter-blind-monitor"]["wrong"], 256)
        self.assertEqual(r["jitter-stale"]["unknown"], 256)
