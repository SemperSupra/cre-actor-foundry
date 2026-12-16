import json
import subprocess
import sys
import unittest

from cre_foundry import capacity_actor as actor


def observe(metric, value, valid=True):
    return dict(metric=metric, value=value, valid=valid)


CPU, RAM = observe("cpu", 3), observe("ram_mib", 160)


def packet(outputs=(2, 2), evidence=()):
    return dict(unit_cpu=2, unit_ram_mib=64, evidence=list(evidence), examples=[
        dict(cpu=5, ram_mib=240, unit_cpu=2, unit_ram_mib=32, capacity=outputs[0]),
        dict(cpu=15, ram_mib=80, unit_cpu=2, unit_ram_mib=32, capacity=outputs[1]),
    ])


class CapacityTests(unittest.TestCase):
    def unknown(self, answer):
        self.assertEqual(set(answer), {"program", "capacity", "explanation"})
        self.assertIsNone(answer["program"])
        self.assertIsNone(answer["capacity"])
        self.assertTrue(answer["explanation"])

    def test_learn_all_expressions_on_changed_units(self):
        # Demonstrations use (2.5, 7.5) and (7.5, 2.5). Test uses (1.5, 2.5).
        table = (
            ((2, 7), ["cpu", "floor"], 1), ((3, 8), ["cpu", "ceil"], 2),
            ((7, 2), ["ram_mib", "floor"], 2), ((8, 3), ["ram_mib", "ceil"], 3),
            ((2, 2), ["min", "floor", "floor"], 1),
            ((2, 3), ["min", "floor", "ceil"], 1),
            ((3, 2), ["min", "ceil", "floor"], 2),
            ((3, 3), ["min", "ceil", "ceil"], 2),
            ((7, 7), ["max", "floor", "floor"], 2),
            ((8, 7), ["max", "floor", "ceil"], 3),
            ((7, 8), ["max", "ceil", "floor"], 2),
            ((8, 8), ["max", "ceil", "ceil"], 3),
        )
        for labels, program, value in table:
            p = packet(labels, [RAM, CPU])
            got = actor.decide(p)
            self.assertEqual((got["program"], got["capacity"]), (program, value))
            self.assertIn(str(value), got["explanation"])
            p["examples"].reverse()
            p["evidence"].reverse()
            self.assertEqual(got, actor.decide(p))

    def test_query_only_required_evidence(self):
        cpu = {"request": {"metric": "cpu", "query": "query-cpus-fast", "op": "count"}}
        ram = {"request": {"metric": "ram_mib", "query": "query-memory-size-summary",
                           "op": "base-memory-mib"}}
        self.assertEqual(actor.decide(packet()), cpu)
        self.assertEqual(actor.decide(packet(evidence=[CPU])), ram)
        self.assertEqual(actor.decide(packet(evidence=[RAM])), cpu)
        self.assertEqual(actor.decide(packet((7, 2))), ram)
        self.assertEqual(actor.decide(packet((7, 2), [RAM]))["capacity"], 2)
        self.assertEqual(actor.decide(packet((2, 7), [CPU]))["capacity"], 1)
        for single in (observe("cpu", 1), observe("ram_mib", 32)):
            self.assertEqual(actor.decide(packet(evidence=[single]))["capacity"], 0)
            self.assertIn("request", actor.decide(packet((7, 7), [single])))

    def test_exact_integer_ceiling(self):
        for amount, expected in ((4, 2), (2**60+1, 2**59+1)):
            out = actor.decide(packet((3, 8), [observe("cpu", amount)]))
            self.assertEqual(out["capacity"], expected)

    def test_underdefined_or_conflicting_examples_never_request(self):
        a = packet()["examples"][0]
        for rows in ([], [a], [a, a], [a, dict(a, capacity=9)], [dict(a, capacity=False)]):
            self.unknown(actor.decide(dict(packet(), examples=rows)))

    def test_bad_evidence_and_unexpected_hints_fail_closed(self):
        for p in (None, {}, dict(packet(), case="cpu"), dict(packet(), unit_ram_mib=0),
                  dict(packet(), unit_cpu=True), dict(packet(), evidence=None)):
            self.unknown(actor.decide(p))
        for rows in ([RAM, RAM], [CPU, observe("cpu", 2)], [observe("cpu", None)],
                     [observe([], 5)], [dict(CPU, valid=1)], [dict(CPU, label="ok")],
                     [observe("ram_mib", 64, False)], [observe("cpu", 1.5)]):
            self.unknown(actor.decide(packet((2, 7), rows)))

    def test_worker_wire_format(self):
        def call(data):
            return json.loads(subprocess.run(
                [sys.executable, "-I", "-S", "-B", actor.__file__], env={},
                input=data, capture_output=True, timeout=5, check=True).stdout)
        valid = json.dumps(packet()).encode()
        self.assertEqual(call(valid), actor.decide(packet()))
        for raw in (b'{"unit_cpu":1,' + valid[1:], valid * 2, b"\xff", b" " * 65537):
            self.unknown(call(raw))
