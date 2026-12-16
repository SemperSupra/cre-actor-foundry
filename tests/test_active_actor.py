from itertools import permutations
import json
import subprocess
import sys
import unittest

from cre_foundry import active_actor as actor


FLAT = dict(cpu=1, ram_mib=96, unit_cpu=1, unit_ram_mib=16)
PARTIAL = dict(cpu=4, ram_mib=64, unit_cpu=1, unit_ram_mib=32)
SPLIT = dict(cpu=8, ram_mib=40, unit_cpu=1, unit_ram_mib=8)
CPU = dict(metric="cpu", valid=True, value=3)
RAM = dict(metric="ram_mib", valid=True, value=128)


def start():
    return dict(unit_cpu=1, unit_ram_mib=64, evidence=[], menu=[FLAT, PARTIAL, SPLIT],
                examples=[dict(cpu=5, ram_mib=240, unit_cpu=2, unit_ram_mib=32, capacity=2),
                          dict(cpu=15, ram_mib=80, unit_cpu=2, unit_ram_mib=32, capacity=2)])


def answered(capacity, *observations):
    p = start()
    p["menu"] = []
    p["examples"].append(dict(SPLIT, capacity=capacity))
    p["evidence"] = list(observations)
    return p


class ActiveActorTests(unittest.TestCase):
    def assert_unknown(self, result):
        self.assertEqual(set(result), {"capacity", "reserve_mib", "explanation"})
        self.assertIsNone(result["capacity"])
        self.assertIsNone(result["reserve_mib"])
        self.assertTrue(result["explanation"])

    def test_selects_singleton_partition_independently_of_order_and_live_values(self):
        for menu in permutations((FLAT, PARTIAL, SPLIT)):
            for observations in ([], [RAM], [CPU, RAM]):
                result = actor.decide(dict(start(), menu=list(menu), evidence=observations))
                self.assertEqual(result, {"example": menu.index(SPLIT)})

    def test_ambiguity_budget_and_inconsistency(self):
        for menu in ([], [FLAT], [PARTIAL, FLAT]):
            self.assert_unknown(actor.decide(dict(start(), menu=menu)))
        for response in (None, 42, False, 4.0, -1):
            self.assert_unknown(actor.decide(answered(response, CPU, RAM)))
        p = answered(4)
        p["examples"][2] = dict(FLAT, capacity=1)
        self.assert_unknown(actor.decide(p))
        self.assert_unknown(actor.decide(dict(p, menu=[SPLIT])))
        p["examples"][0]["capacity"] = 0
        self.assert_unknown(actor.decide(dict(p, examples=p["examples"][:2], menu=[SPLIT])))

    def test_only_then_measure_in_order(self):
        cpu = {"request": {"query": "query-cpus-fast", "op": "count", "metric": "cpu"}}
        ram = {"request": {"query": "query-memory-size-summary", "op": "base-memory-mib",
                           "metric": "ram_mib"}}
        for answer in (3, 4, 5):
            self.assertEqual(actor.decide(answered(answer)), cpu)
            self.assertEqual(actor.decide(answered(answer, CPU)), ram)
            self.assertEqual(actor.decide(answered(answer, RAM)), cpu)

    def test_solved_live_capacity_matches_known_examples(self):
        for answer, reserve, expected in ((5, 0, 2), (4, 8, 1), (3, 16, 1)):
            result = actor.decide(answered(answer, CPU, RAM))
            self.assertEqual((result["capacity"], result["reserve_mib"]), (expected, reserve))
            self.assertIn(f"{reserve} MiB", result["explanation"])
            self.assertEqual(result, actor.decide(answered(answer, RAM, CPU)))
        # A known zero on either resource is conclusive regardless of the other.
        for p in (answered(3, dict(RAM, value=8)), dict(answered(5, CPU), unit_cpu=4)):
            self.assertEqual(actor.decide(p)["capacity"], 0)

    def test_malformed_evidence_or_hint_abstains_even_before_question(self):
        for values in ([RAM, RAM], [dict(RAM, value=None)], [dict(CPU, valid=False)],
                       [dict(CPU, metric=[])], [dict(CPU, value=True)], [dict(RAM, label="ok")]):
            self.assert_unknown(actor.decide(dict(start(), evidence=values)))
        for p in (None, {}, dict(start(), examples=[]), dict(start(), unit_cpu=0),
                  dict(start(), reserve_mib=0), dict(start(), menu=[dict(SPLIT, capacity=3)])):
            self.assert_unknown(actor.decide(p))

    def test_isolated_json_protocol(self):
        def call(data):
            return json.loads(subprocess.run(
                [sys.executable, "-I", "-S", "-B", actor.__file__], env={},
                input=data, capture_output=True, timeout=5, check=True).stdout)
        valid = json.dumps(start()).encode()
        self.assertEqual(call(valid), {"example": 2})
        for raw in (b'{"menu":[],' + valid[1:], valid * 2, b"\xff", b" " * 65537):
            self.assert_unknown(call(raw))
