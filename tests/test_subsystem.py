from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from cre_foundry import block_lab, corroborate, projection as p, scale


class ProjectionTests(unittest.TestCase):
    def test_examples_are_needed_and_order_invariant(self):
        recipe = p.learn()
        rows = p.examples()
        self.assertEqual(p.ask({"examples": rows[::-1]})["program"], recipe)
        self.assertIsNone(p.ask({"examples": rows[:1]})["program"])
        rows[0]["answer"]["bytes"] = 1
        self.assertIsNone(p.ask({"examples": rows})["program"])

    def test_admission_rejects_spurious_fields_and_invalid_type(self):
        recipe = p.learn()
        spoof = deepcopy(recipe)
        spoof["bytes"][-1] = "actual-size"
        with self.assertRaises(ValueError):
            p.admit(spoof)
        with self.assertRaises(ValueError):
            p.admit(dict(recipe, readonly=["quit", "x"]))
        row = p.sample(13, True)
        row["query-block"]["inserted"]["ro"] = 1
        self.assertIsNone(p.project(recipe, row))
        self.assertIsNone(p.project(recipe, {}))

    def test_no_guess_on_wrong_device(self):
        devices = [{"device": "other"}, {"device": "specimen"}]
        for rows in ([], devices[:1], devices*2):
            with self.assertRaises(ValueError):
                block_lab.select(rows)
        self.assertEqual(block_lab.select(devices[::-1]), {"query-block": devices[1]})

    def test_outcome_and_independent_witness(self):
        devices = []
        def fixture(n, ro):
            m = Mock(version="mock", retired=True)
            m.__enter__ = Mock(return_value=m)
            m.__exit__ = Mock(return_value=False)
            m.observe.return_value = p.sample(n, ro)
            m.verify_host.return_value = dict(bytes=n*p.MIB, readonly=ro)
            devices.append(m)
            return m
        with patch.object(block_lab, "BlockLab", fixture), patch.object(block_lab, "NoConsumer", fixture):
            result = block_lab.run()
        self.assertEqual([x["answer"]["reasons"] for x in result["trials"]],
                         [["read-only"], ["undersized"], ["undersized", "read-only"], [], []])
        for dev in devices:
            dev.observe.assert_called_once()
            dev.__exit__.assert_called_once()
        with self.assertRaises(ValueError):
            block_lab.score(result["trials"][-1]["answer"], dict(bytes=1, readonly=False), 5)

    def test_disagreeing_access_is_blocked(self):
        machine = Mock()
        machine.observe.return_value = p.sample(3, False)
        machine.verify_host.return_value = dict(bytes=3*p.MIB, readonly=True)
        record = block_lab.observe(machine, p.learn(), 3, False)
        self.assertFalse(record["agreement"])

    def test_stale_identity_and_ambiguous_path(self):
        self.assertEqual(p.exercise("D")["ambiguous"], "unknown")
        self.assertEqual(p.exercise("H")["changed"], "rejected")


class ReliabilityTests(unittest.TestCase):
    def test_shared_provider_failure(self):
        claim = dict(capacity=5, reserve_mib=8)
        self.assertEqual(corroborate.grade("two", claim, 56, 80, 96), (8, 5))
        self.assertIsNone(corroborate.grade("witness", claim, 56, 80, 96))
        self.assertIsNone(corroborate.grade("two", claim, None, 88, 96))
        self.assertEqual(corroborate.grade("witness", claim, 56, 88, 96), (8, 5))

    def test_clean_and_bad_first_answer(self):
        clean = corroborate.run_case("clean")
        self.assertEqual(clean["totals"]["two"]["correct"], 12)
        bad = corroborate.run_case("first_wrong")
        self.assertEqual(bad["totals"]["one"]["wrong"], 12)
        self.assertEqual(bad["totals"]["two"]["unknown"], 12)


class ModelTests(unittest.TestCase):
    def test_lookup_and_disjoint_streams(self):
        self.assertEqual(scale.accuracy(None), [768, 384])
        for storage in (True, False):
            self.assertFalse(set(scale.dataset(False, storage)) & set(scale.dataset(True, storage)))

    def test_zero_initial_residual_and_frozen_parameters(self):
        m = scale.start(23, True)
        seq, _ = next(scale.dataset(True, False))
        original = m.forward(seq, 3)
        w = m.width
        before = scale.frozen_view(m, w)
        scale.widen(m, 2, 1, True)
        self.assertEqual(m.forward(seq, 3), original)
        self.assertEqual(scale.frozen_view(m, w), before)
        m.weights["read"][0][0] += 1
        self.assertNotEqual(scale.frozen_view(m, w), before)
