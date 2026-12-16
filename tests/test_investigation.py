import os
import unittest
from unittest.mock import patch, Mock

from cre_foundry.investigation import SENSORS, ask, check, investigate, measure, run


class Fake:
    version = "fixture"

    def __init__(self, cpu, ram):
        self.cpu, self.ram, self.retired = cpu, ram, False

    def __enter__(self):
        return self

    def query(self, q):
        if q == "query-cpus-fast":
            return [{"cpu-index": i} for i in range(self.cpu)]
        if q == "query-memory-size-summary":
            return {"base-memory": self.ram << 20}
        raise AssertionError(q)

    def witness(self):
        return {"cpu": self.cpu, "ram_mib": self.ram}

    def __exit__(self, *exc):
        self.retired = True


class Integration(unittest.TestCase):
    def test_blind_panels(self):
        for panel in ("alpha", "beta"):
            data = run(panel, Fake)
            observed = data["trials"]
            self.assertEqual(len(observed), 5)
            self.assertEqual(sum(len(x["requests"]) for x in observed), 8)
            self.assertEqual([x["finding"]["verdict"] for x in observed].count("shortfall"), 3)
            self.assertEqual(observed[-1]["finding"]["verdict"], "satisfied")
            self.assertEqual(list(data["controls"].values()), ["unknown"] * 3)

    def test_checked_programs_and_units(self):
        q = Mock()
        for bad in (dict(SENSORS["cpu"], args=[]), dict(SENSORS["cpu"], query="quit"),
                    dict(SENSORS["ram_mib"], op="count")):
            with self.assertRaises(ValueError):
                measure(bad, q)
        q.assert_not_called()
        for metric, bad in (("ram_mib", {"base-memory": 1025}), ("cpu", []),
                            ("cpu", [{"cpu-index": 0}]*2), ("cpu", [{"cpu-index": False}])):
            self.assertFalse(measure(SENSORS[metric], lambda _: bad)["valid"])

    def test_duplicate_request_not_executed(self):
        q = Mock(return_value=[{"cpu-index": 0}])
        with self.assertRaises(ValueError):
            investigate({}, [], q, lambda _: {"request": SENSORS["cpu"]})
        q.assert_called_once()

    def test_bad_witness_still_retires(self):
        m = Fake(2, 128)
        m.witness = lambda: {"cpu": 1, "ram_mib": 128}
        with self.assertRaisesRegex(ValueError, "fixture mismatch"):
            run("alpha", lambda *_: m)
        self.assertTrue(m.retired)

    def test_blind_inputs_and_independent_misreport_rejection(self):
        goal = {"cpu": 4, "ram_mib": 128}
        packet = {"goal": goal, "evidence": []}
        with patch.dict(os.environ, {"CASE": "healthy", "SECRET_SEED": "333"}):
            result = ask(packet)
        self.assertEqual(result, ask(packet))
        m = Fake(2, 64)
        out = investigate(goal, [], m.query)
        check(out, goal, m.witness())
        out["finding"]["deficits"]["cpu"] = 1
        with self.assertRaises(ValueError):
            check(out, goal, m.witness())
