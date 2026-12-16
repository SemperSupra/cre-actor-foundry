import unittest

from cre_foundry.select_sensor import investigate
from cre_foundry.paired_sensor import investigate as paired
from cre_foundry.selection_lab import evaluate
from cre_foundry.paired_lab import run


class SelectionTests(unittest.TestCase):
    def test_choice_depends_on_reply(self):
        menu = [(i, (i//2, 3 + ((i+1)//2) % 3)) for i in range(6)]
        paths = []
        for value in (0, 1, None):
            path = []

            def read(h):
                path.append(h)
                return value if len(path) == 1 else 0

            investigate(menu, read, 3)
            paths.append(path)
        self.assertEqual(len(paths[0]), 2)
        self.assertEqual(len(paths[1]), 3)
        self.assertEqual(len(paths[2]), 3)
        self.assertNotEqual(paths[0][0]//2, paths[0][1]//2)

    def test_no_evidence(self):
        for actor in (paired, investigate):
            self.assertIsNone(actor([(1, (0,))], lambda *args: self.fail(), 0))
            self.assertIsNone(actor([(1, (0,))], lambda *args: None, 2))

    def test_concealed_negative(self):
        result = evaluate("concealed")["results"]["adaptive-4"]
        self.assertEqual((result["correct"], result["wrong"]), (240, 240))

    def test_calibration_failure(self):
        self.assertEqual(run("switching")["results"]["paired-2"]["wrong"], 480)
        self.assertEqual(run("stable")["results"]["paired-2"]["correct"], 480)
