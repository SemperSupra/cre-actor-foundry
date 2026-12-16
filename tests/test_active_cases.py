"""Independent checks for the resource oracle and held-out challenge panels."""
from collections import Counter
import unittest

from cre_foundry.active_cases import cases, solve


class CaseTests(unittest.TestCase):
    def test_oracle_joint_constraints_single_reservation(self):
        item = dict(cpu=4, ram_mib=96, unit_cpu=1, unit_ram_mib=40)
        self.assertEqual(solve(item, 16), 2)
        self.assertEqual(solve(dict(item, ram_mib=95), 16), 1)
        self.assertEqual(solve(dict(item, unit_cpu=3), 0), 1)
        self.assertEqual(solve(dict(item, ram_mib=8), 16), 0)
        for key in item:
            with self.assertRaises(ValueError):
                solve({**item, key: 0}, 0)
        for reserve in (-8, True, 8.0):
            with self.assertRaises(ValueError):
                solve(item, reserve)

    def test_panels_are_disjoint_and_held_out(self):
        # Gamma and delta primary and transfer allocations with their unit demands.
        seen = {(3, 64, 2, 80), (4, 96, 1, 64), (1, 192, 2, 80), (1, 256, 2, 64),
                (3, 256, 2, 48), (2, 64, 1, 96), (3, 256, 1, 48), (4, 192, 2, 80),
                (1, 128, 2, 48), (3, 128, 1, 64), (4, 128, 1, 48), (2, 256, 1, 80)}
        for panel, expected in (("epsilon", [2, 1, 1, 2, 4]), ("zeta", [1, 3, 2, 2, 3])):
            rows = cases(panel)
            self.assertEqual(Counter(r["condition"] for r in rows),
                             dict(normal=4, restored=1, unavailable=1, ambiguous=1,
                                  contradiction=1, lost_sensor=1))
            for row in rows:
                key = tuple(row[k] for k in ("cpu", "ram_mib", "unit_cpu", "unit_ram_mib"))
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertIn(key[0], range(1, 5))
                self.assertIn(key[1], {64, 96, 128, 192, 256})
                self.assertIn(row["prior"], (None, "cpu", "ram_mib"))
                self.assertGreater(solve(row, row["reserve_mib"]), 0)
            self.assertEqual({r["reserve_mib"] for r in rows[:4]}, {0, 8, 16})
            self.assertEqual([solve(r, r["reserve_mib"]) for r in rows[:5]], expected)
            self.assertEqual(sum(solve(r, 0) > solve(r, r["reserve_mib"]) for r in rows[:4]), 2)
            for k in ("cpu", "unit_cpu", "unit_ram_mib", "reserve_mib", "prior"):
                self.assertEqual(rows[0][k], rows[4][k])
            self.assertGreater(rows[4]["ram_mib"], rows[0]["ram_mib"])

    def test_menus_and_nonidentifiability(self):
        for panel in ("epsilon", "zeta"):
            positions = set()
            for row in cases(panel):
                for example in row["menu"]:
                    self.assertEqual(set(example), {"cpu", "ram_mib", "unit_cpu", "unit_ram_mib"})
                sizes = [len({solve(ex, r) for r in (0, 8, 16)}) for ex in row["menu"]]
                if row["condition"] == "ambiguous":
                    self.assertEqual(sizes, [1, 1, 1])
                else:
                    self.assertEqual(sorted(sizes), [2, 2, 3])
                    positions.add(sizes.index(3))
            self.assertEqual(positions, {0, 1, 2})

    def test_no_shared_mutable_state(self):
        one = cases("epsilon")
        one[0]["menu"][0]["capacity"] = 42
        self.assertNotIn("capacity", cases("epsilon")[0]["menu"][0])
        with self.assertRaises(ValueError):
            cases("other")
