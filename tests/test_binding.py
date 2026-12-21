import unittest
from cre_foundry.binding_lab import actor, investigate


class BindingTests(unittest.TestCase):
    def test_intervention(self):
        rows = [[{"x":"a", "y":"a"}, "a"]]
        self.assertIsNone(actor(dict(controls=rows, available=[])))
        self.assertEqual(actor(dict(controls=rows, available=["rename"])), {"ask":"rename"})
        rows.append([{"x":"b", "y":"a"}, "b"])
        self.assertEqual(actor(dict(controls=rows, available=[])), {"op":"equal", "field":"x"})

    def test_swapped(self):
        common = dict(session=[1, 0], complete=True)
        views = dict(block=dict(**common, domain="b", rows={"a":{"x":"d"}, "b":{"x":"e"}}),
                     pci=dict(**common, domain="p", ids=["d", "e"]),
                     host=dict(**common, domain="h", bindings={"d":"b","e":"a"}))
        packet = ([1, 0], "d", {"field":"x"}, views)
        self.assertEqual(investigate(*packet, False, 3)[0]["backend"], "a")
        self.assertIsNone(investigate(*packet, True, 3)[0])
        views["host"]["bindings"]["d"] = "a"
        self.assertIsNone(investigate(*packet, True, 2)[0])
        self.assertEqual(investigate(*packet, True, 3)[0]["backend"], "a")
        views["host"]["session"] = [0, 0]
        self.assertIsNone(investigate(*packet, True, 3)[0])
