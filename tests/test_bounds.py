import unittest
from cre_foundry.bounds_lab import run
from cre_foundry.bounds import decide


class BoundsTests(unittest.TestCase):
    def test_recovery(self):
        for row in run("recovery")["results"].values():
            self.assertEqual((row["baseline_wrong"], row["correct"]), (12, 12))

    def test_deadline(self):
        rows = run("windows")["results"]
        self.assertEqual(sum(r["unknown"] for r in rows.values()), 36)

    def test_loss(self):
        rows = run("recorder")["results"]
        self.assertEqual(rows["alias"]["reads"], 0)
        self.assertEqual(rows["biased"]["wrong"], 12)

    def test_independent_selection(self):
        key = (5, 1)
        for domain in (3, 5):
            menu = [(1, domain, 0), (2, 8-domain, 1)]
            def read(handle):
                self.assertEqual(handle, 2)
                return key, 10, (1, 2), (7, 8)
            self.assertEqual(decide((key, domain, (1, 2)), menu, read), "delayed")
