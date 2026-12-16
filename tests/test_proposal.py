import os
import unittest
from unittest.mock import patch

from cre_foundry.proposal import (
    CONFIRMATION, EXPLORATORY, Proposer, experiment, observe, smoke, training_rows, vm_traces,
)


class ProposalTests(unittest.TestCase):
    def test_partitions_and_execution(self):
        with patch.dict(os.environ, SOURCE_HEAD_SHA="candidate", GITHUB_SHA="checkout"):
            result = experiment()
        self.assertEqual((result["source_sha"], result["checkout_sha"]), ("candidate", "checkout"))
        self.assertTrue(EXPLORATORY.keys().isdisjoint(CONFIRMATION))
        for split, name in enumerate(("exploratory", "confirmation")):
            fold = result[name]
            training = {" ".join(words) for words, _ in training_rows(split)}
            self.assertEqual(len(training), 18)
            self.assertTrue(training.isdisjoint(fold["results"]))
            self.assertEqual((fold["heldout_correct"], fold["heldout_total"]), (9, 9))
            self.assertEqual((fold["refusals"], fold["invalid_total"]), (5, 5))
            self.assertTrue(all(fold["checks"].values()), fold["checks"])
            for candidate in fold["results"].values():
                self.assertTrue(candidate["misroute_passed_smoke"])
                self.assertTrue(candidate["misroute_detected"])
        self.assertEqual(result["status"], "PASS")

    def test_port_witness_and_missing_evidence(self):
        events, = vm_traces(((2, 2, 1, 8, 6),))
        writes = [(e.pc, e.after) for e in events if (e.kind, e.target) == ("port-write", "1")]
        self.assertEqual(writes, [(4, 22), (12, 22), (20, 21), (28, 28), (36, 26)])
        self.assertEqual(EXPLORATORY["indicator falls positions"][1], (20, 36))
        source, check = Proposer(training_rows(0)).propose("indicator falls positions")
        self.assertTrue(smoke(source, check))
        self.assertFalse(smoke(source, (check[0], (8, 3, 99))))
        self.assertEqual(observe(source, tuple(e for e in events if e.pc != 20)), (36,))

    def test_altered_instructions_never_run(self):
        source, _ = Proposer(training_rows(1)).propose("cell rises positions")
        for changed in (source + "\n", source.replace("16", "17"), source.replace("gt", "any"),
                        source.replace("emit pc", "write 0"), "X" * 81):
            with self.assertRaises(ValueError):
                observe(changed, ())

    def test_ambiguity_fails_closed(self):
        words, labels = next(training_rows(0))
        competing = ("select port-write 1", *labels[1:])
        ambiguous = Proposer([(words, labels), (words, competing)])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            ambiguous.propose(" ".join(words))
