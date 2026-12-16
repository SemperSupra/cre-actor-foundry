import unittest
from cre_foundry.reference_selector import Selector


class ReferenceTests(unittest.TestCase):
    def test_domain_and_epoch(self):
        menu = {1: None, 2: 8, 3: 8, 4: 9, 5: 10}
        actor = Selector(spread=True)
        calls = []

        def read(h):
            calls.append(h)
            return (7, h, int(h == 2))

        self.assertEqual(actor.decide(7, menu, read, 3, 1), 0)
        self.assertEqual(calls, [2, 4, 5])
        self.assertIsNone(actor.decide(8, menu, read, 4, 1))
        self.assertEqual(actor.decide(9, menu, lambda h: (9, h, 1), 2, 1), 1)

    def test_missing_assurance(self):
        for bound in (None, True, 2):
            self.assertIsNone(Selector().decide(1, {1: 0, 2: 1}, self.fail, 4, bound))

    def test_unusable(self):
        menu = {1: 0, 2: 0, 3: 1}
        for packet in (None, (1, 4, 0), (1, 3, True), (1,), (0, 3, 0)):
            def read(h):
                return packet if h == 3 else (1, h, 0)
            self.assertIsNone(Selector().decide(1, menu, read, 3, 1))

    def test_false_assurance(self):
        # Both apparent witnesses share a hidden cause. True bit is zero.
        self.assertEqual(Selector().decide(1, {1: 0, 2: 1}, lambda h: (1, h, 1), 2, 1), 1)
