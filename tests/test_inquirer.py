import json
import subprocess
import sys
import unittest

from cre_foundry import inquirer


def observation(metric, value, valid=True):
    return {"metric": metric, "value": value, "valid": valid}


def packet(*rows):
    return {"goal": {"cpu": 3, "ram_mib": 192}, "evidence": list(rows)}


def isolated(raw, env):
    run = subprocess.run(
        [sys.executable, "-I", "-S", inquirer.__file__],
        input=raw, env=env, capture_output=True, timeout=5, check=True,
    )
    return json.loads(run.stdout)


class InquirerTests(unittest.TestCase):
    def assert_unknown(self, result):
        self.assertEqual(set(result), {"verdict", "deficits", "explanation"})
        self.assertEqual((result["verdict"], result["deficits"]), ("unknown", {}))
        self.assertTrue(result["explanation"])

    def test_only_request_missing_observations(self):
        cpu = {"request": {"query": "query-cpus-fast", "op": "count", "metric": "cpu"}}
        ram = {"request": {"query": "query-memory-size-summary",
                           "op": "base-memory-mib", "metric": "ram_mib"}}
        self.assertEqual(inquirer.decide(packet()), cpu)
        self.assertEqual(inquirer.decide(packet(observation("ram_mib", 160))), cpu)
        self.assertEqual(inquirer.decide(packet(observation("cpu", 2))), ram)

    def test_account_for_both_resources_in_either_order(self):
        for count, mib, expected in [
            (3, 192, {}), (5, 256, {}), (2, 256, {"cpu": 1}),
            (5, 96, {"ram_mib": 96}), (1, 128, {"cpu": 2, "ram_mib": 64}),
        ]:
            with self.subTest(count=count, mib=mib):
                a, b = observation("cpu", count), observation("ram_mib", mib)
                answer = inquirer.decide(packet(a, b))
                self.assertEqual(answer, inquirer.decide(packet(b, a)))
                self.assertEqual(answer["verdict"], "shortfall" if expected else "satisfied")
                self.assertEqual(answer["deficits"], expected)
                for n in (count, mib, 3, 192):
                    self.assertIn(str(n), answer["explanation"])

    def test_no_guessing_or_additional_queries_after_unusable_evidence(self):
        cpu = observation("cpu", 3)
        for invalid in [
            None, {}, {**packet(), "label": "healthy"}, {**packet(), "goal": {"cpu": 3}},
            {**packet(), "evidence": None}, packet(cpu, cpu), packet(cpu, observation("cpu", 2)),
            packet(observation("ram_mib", 256, False)), packet(observation("cpu", 3, 1)),
            packet(observation([], 2)), packet(observation("extra", 2)),
            packet({"metric": "cpu", "valid": True}), packet({**cpu, "hint": "healthy"}),
        ]:
            self.assert_unknown(inquirer.decide(invalid))
        for value in (None, -1, 0, "2", 3.0, True, [], {}):
            self.assert_unknown(inquirer.decide(packet(observation("ram_mib", value))))
            self.assert_unknown(inquirer.decide({**packet(), "goal": {"cpu": value, "ram_mib": 8}}))

    def test_worker_depends_only_on_packet(self):
        data = packet(observation("cpu", 2), observation("ram_mib", 224))
        for env in ({}, {"CASE": "healthy", "SEED": "99"}):
            self.assertEqual(isolated(json.dumps(data).encode(), env), inquirer.decide(data))

    def test_reject_ambiguous_or_malformed_json(self):
        for raw in (b"", b"\xff", b" " * 8193, b"{}{}",
                    b'{"goal":{"cpu":1,"cpu":3,"ram_mib":12},"evidence":[]}'):
            self.assert_unknown(isolated(raw, {}))
