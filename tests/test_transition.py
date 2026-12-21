import unittest
from cre_foundry.transition_lab import actor, firmware
from cre_foundry.transition_actor import step


class TransitionTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(session=[1, 0], seen={}, limit=3,
                      menu=dict(status="a", memory="b", scheduler="c"))

    def add(self, name, value):
        self.p["seen"][name] = dict(key=[[1, 0], name], active=value)

    def test_isolated(self):
        for kind, value in [("status", True), ("memory", False), ("scheduler", True)]:
            self.assertEqual(actor(self.p), {"ask":kind})
            self.add(kind, value)
        self.assertTrue(actor(self.p)["active"])

    def test_session(self):
        self.add("status", True)
        self.add("memory", True)
        self.p["session"] = [2, 0]
        self.assertEqual(step(self.p), {"ask":"scheduler"})
        self.p["limit"] = 2
        self.assertEqual(step(self.p), {"unknown":"budget"})

    def test_alias(self):
        self.p["menu"]["memory"] = "a"
        self.add("status", False)
        self.assertEqual(step(self.p), {"ask":"scheduler"})

    def test_rom(self):
        rom = firmware()
        self.assertEqual(len(rom), 65536)
        self.assertEqual(rom[-16:-11], bytes.fromhex("ea000000f0"))
        for offset in (11, 18):
            self.assertEqual(offset+1+rom[offset]-256, 5)
