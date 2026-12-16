import unittest
from unittest.mock import Mock, patch

from cre_foundry import capacity as c


def fake(cpu, ram):
    m = Mock(version="mock", retired=True)
    m.__enter__ = Mock(return_value=m)
    m.__exit__ = Mock(return_value=False)
    m.witness.return_value = {"cpu": cpu, "ram_mib": ram}
    values = {"query-cpus-fast": [{"cpu-index": i} for i in range(cpu)],
              "query-memory-size-summary": {"base-memory": ram << 20}}
    m.query.side_effect = values.__getitem__
    return m


class DerivedMeasurement(unittest.TestCase):
    def test_blind_programs_and_reuse(self):
        for panel, expected, reads in (("gamma", [1, 1, 2, 0, 1], [1, 2, 1, 1, 1]),
                                       ("delta", [0, 5, 2, 0, 2], [0, 1, 2, 1, 1])):
            out = c.run(panel, fake)
            self.assertEqual([x["finding"]["capacity"] for x in out["trials"]], expected)
            self.assertEqual([len(x["requests"]) for x in out["trials"]], reads)
            self.assertEqual(len(out["reuse"]["results"]), 3)
            self.assertEqual(len(out["controls"]), 3)

    def test_reuse_distinguishes_one_sided_substitutes(self):
        for panel, bad_key in (("gamma", "cpu"), ("delta", "ram_mib")):
            original = c.transfer

            def substitute(*args):
                result = original(*args)
                if len(result["evidence"]) == 2:
                    result["capacity"] = result["evidence"][bad_key] // args[2][bad_key]
                return result

            with patch.object(c, "transfer", side_effect=substitute):
                with self.assertRaisesRegex(ValueError, "transfer failure"):
                    c.run(panel, fake)

    def test_ambiguous_demo_cannot_authorize_transfer(self):
        with self.assertRaises(ValueError):
            c.admit(["min", "floor", "floor"], c.examples(c.BOTH)[:1])

    def test_disagreeing_program_and_wrong_answer(self):
        m = fake(3, 64)
        rows = c.examples(c.CPU)
        unit = dict(cpu=2, ram_mib=80)
        evidence = []
        answer, requests = c.discover(rows, unit, evidence, m.query)
        for key, wrong in (("program", ["ram_mib", "floor"]), ("capacity", 2),
                           ("explanation", "Everything fits.")):
            with self.assertRaises(ValueError):
                c.verify(c.CPU, m.witness(), unit, evidence, 0, {**answer, key: wrong}, requests)

    def test_transfer_needs_no_worker_and_rejects_bad_program_before_query(self):
        m = fake(2, 64)
        unit = dict(cpu=3, ram_mib=80)
        with patch.object(c, "ask", side_effect=AssertionError):
            for bad in (["min", "ceil", "floor"], ["cpu", "floor"], ["unknown"]):
                with self.assertRaises(ValueError):
                    c.transfer(bad, c.examples(c.BOTH), unit, m.query)
            m.query.assert_not_called()
            self.assertEqual(c.transfer(["min", "floor", "floor"], c.examples(c.BOTH),
                                        unit, m.query)["capacity"], 0)
            m.query.assert_called_once_with("query-cpus-fast")

    def test_invalid_prior_and_unpriced_requests(self):
        with patch.object(c, "ask", return_value={"request": {"query": "quit"}}):
            q = Mock()
            with self.assertRaises(ValueError):
                c.discover([], {}, [], q)
            q.assert_not_called()
        m = fake(2, 64)
        unit = dict(cpu=3, ram_mib=80)
        with self.assertRaises(ValueError):
            c.discover(c.examples(c.BOTH), unit,
                       [dict(metric="cpu", valid=False, value=2)], m.query)
        m.query.assert_not_called()
