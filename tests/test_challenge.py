import unittest

from cre_foundry.challenge import sample, decide
from cre_foundry.challenge_lab import run
from cre_foundry.reversal import identify
from cre_foundry.reversal_lab import run as repeat


class ChallengeTests(unittest.TestCase):
    def test_identity(self):
        for pkt in [((0, 0), 3, "read", 1), ((1, 0), 3, "zero", 1),
                    ((1, 0), 4, "read", 1), ((1, 0), 3, "read", True)]:
            self.assertIsNone(sample(pkt, (1, 0), 3, "read"))

    def test_aliased_votes(self):
        self.assertEqual(decide(1, {1: 2, 2: 2}, lambda h, k: (1, h, k, 1),
                                5, False, True), (None, False))

    def test_exit(self):
        states = []
        def read(h, i):
            if i == 1:
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            identify(0, [1], states.append, read)
        self.assertEqual(states, [True, False])

    def test_negative_controls(self):
        self.assertEqual(run("tandem")["results"]["paired-5"]["wrong"], 576)
        self.assertEqual(repeat()["results"]["synchronous"]["repeat_wrong"], 256)

    def test_conflict(self):
        self.assertEqual(run("common")["results"]["passive-5"]["flags"], 192)
        self.assertEqual(run("untrusted")["results"]["paired-5"]["unknown"], 576)
