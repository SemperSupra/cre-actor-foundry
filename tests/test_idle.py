import unittest

from cre_foundry.idle_actor import step


class TestIdle(unittest.TestCase):
    def setUp(self):
        self.p = dict(key=["x", 1], seen={}, limit=4,
                      domains=dict(status="monitor", work="ram", scheduler="host", timer="ram"))

    def put(self, name, value):
        self.assertEqual(step(self.p), {"ask": name})
        self.p["seen"][name] = None if value is None else dict(key=[self.p["key"], name], value=value)

    def silent(self):
        self.put("status", True)
        self.put("work", False)
        self.put("scheduler", None)

    def test_idle(self):
        self.silent()
        self.put("timer", [True, True])
        self.assertEqual(step(self.p)["state"], "idle")

    def test_no_progress(self):
        self.silent()
        self.put("timer", [True, False])
        self.assertIn("unknown", step(self.p))

    def test_stale(self):
        self.silent()
        self.put("timer", [True, True])
        self.p["key"] = ["x", 2]
        self.assertEqual(step(self.p), {"unknown": "stale"})

    def test_shared(self):
        self.silent()
        self.p["domains"]["timer"] = "monitor"
        self.assertEqual(step(self.p), {"unknown": "shared"})

    def test_cap(self):
        self.silent()
        self.p["limit"] = 3
        self.assertEqual(step(self.p), {"unknown": "budget"})
