import unittest
from cre_foundry.live_actor import step, propose
from cre_foundry.live_lab import admit, worker


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"a":{"b":"disk1"}, "c":"/bus/p/node"},
                     {"a":{"b":"disk2"}, "c":"/bus/p-copy/node"}]
        self.p = dict(goal="p", ids=["disk2","disk1"], session=[1,0], replies={})

    def test_isolated(self):
        p = self.p
        for request, value in (("table", self.rows), ("launch","disk1"), ("property","disk1")):
            self.assertEqual(worker(p)["ask"], request)
            p["replies"][request] = dict(session=[1,0], value=value)
        self.assertEqual(worker(p)["backend"], "disk1")
        p["replies"]["property"]["session"] = [0,0]
        self.assertIsNone(step(p))

    def test_independent_admission(self):
        plan = propose(self.rows, "p", self.p["ids"])
        admit(plan, self.rows, [["a","b"],["c"]], "p")
        plan["candidate"] = "disk2"
        with self.assertRaises(ValueError):
            admit(plan, self.rows, [["a","b"],["c"]], "p")

    def test_ambiguity(self):
        self.rows[1]["c"] = "/bus/p/node"
        self.assertIsNone(propose(self.rows, "p", self.p["ids"]))
