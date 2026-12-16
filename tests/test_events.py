import unittest
from cre_foundry.event_actor import investigate
from cre_foundry.event_lab import experiment


class EventTests(unittest.TestCase):
    def test_timing(self):
        self.assertEqual(experiment("timing")["results"]["clean"]["correct"], 60)

    def test_generation(self):
        for row in experiment("reset")["results"].values():
            self.assertEqual(row["correct"], 60)

    def test_reference(self):
        rows = experiment("drift")["results"]
        self.assertEqual(rows["shared"]["pair_wrong"], 24)
        self.assertEqual(rows["shared"]["unknown"], 24)
        self.assertEqual(rows["all"]["wrong"], 24)
        self.assertEqual(rows["partial"]["unknown"], 24)

    def test_invalid(self):
        for events in [[(3,"delivery")], [(1,"response"), (2,"response")],
                       [(1,"response"), (1,"delivery")], [(11,"response")]]:
            rows = [(1, 7, t, s) for t, s in events]
            self.assertEqual(investigate((1, 7), 10, lambda _: (10, rows)), "unknown")
        self.assertEqual(investigate((1, 7), 9, None), "unknown")
