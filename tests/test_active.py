import json
from unittest import TestCase
from unittest.mock import Mock
from cre_foundry import active
from cre_foundry.active_actor import decide


def fixture(cpu, ram):
    m = Mock(version="mock", retired=True)
    m.__enter__ = Mock(return_value=m)
    m.__exit__ = Mock(return_value=False)
    m.witness.return_value = {"cpu": cpu, "ram_mib": ram}
    values = {"query-cpus-fast": [{"cpu-index": i} for i in range(cpu)],
              "query-memory-size-summary": {"base-memory": ram << 20}}
    m.query.side_effect = values.__getitem__
    return m


class ActiveIntegration(TestCase):
    def test_blind_investigations(self):
        for panel, attempts in (("epsilon", 9), ("zeta", 8)):
            data = active.run(panel, fixture)
            self.assertEqual(data["counts"], dict(supported=5, baseline_errors=2, unknown=4,
                                                  questions=8, readings=attempts, supplied=4 if
                                                  panel == "epsilon" else 5))

    def test_hide_labels_and_change_only_answer(self):
        row = active.cases("epsilon")[0]
        tapes = []
        for reserve in (0, 8, 16):
            tape = []

            def observed(packet):
                self.assertEqual(set(packet), {"unit_cpu", "unit_ram_mib", "examples",
                                              "evidence", "menu"})
                tape.append(json.dumps(packet, sort_keys=True))
                return decide(packet)

            m = fixture(row["cpu"], row["ram_mib"])
            out = active.interview(dict(row, reserve_mib=reserve), [], m.query, observed)
            self.assertEqual(out["finding"]["reserve_mib"], reserve)
            tapes.append(tape)
        self.assertEqual(len(set(t[0] for t in tapes)), 1)
        self.assertEqual(len(set(t[1] for t in tapes)), 3)

    def test_no_read_before_rule_or_second_question(self):
        row = active.cases("epsilon")[0]
        for msg in ({"request": active.SENSORS["cpu"]}, {"example": 1}, {"example": 0}):
            query = Mock()
            with self.assertRaises(ValueError):
                active.interview(row, [], query, lambda _: msg)
            query.assert_not_called()

    def test_reject_incorrect_explanations_and_false_abstention(self):
        row = active.cases("epsilon")[0]
        m = fixture(row["cpu"], row["ram_mib"])
        out = active.interview(row, [], m.query, decide)
        for key, value in (("explanation", "Guess"), ("reserve_mib", 0), ("capacity", None)):
            altered = dict(out, finding={**out["finding"], key: value})
            with self.assertRaises(ValueError):
                active.score(row, m.witness(), altered)
