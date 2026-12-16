"""Paired counterfactuals on solved examples. Conditions stay with the evaluator."""
from collections import Counter
import json
import sys
from cre_foundry.active import ask
from cre_foundry.active_cases import solve
from cre_foundry.capacity import BOTH, examples

PANELS = {"A": ("clean", "first_wrong"), "B": ("outside", "outside_missing"),
          "C": ("clean", "second_missing", "shared", "shared_probe_loss", "all_shared")}
MODES = ("one", "two", "witness")
FIRST = dict(cpu=12, ram_mib=64, unit_cpu=1, unit_ram_mib=8)
SECOND = dict(cpu=80, ram_mib=64, unit_cpu=1, unit_ram_mib=1)


def grade(mode, finding, check, usable, ram):
    """No condition labels or expected answers. Missing checks never count as agreement."""
    claim = finding["reserve_mib"]
    if claim is None:
        return None
    if mode != "one" and check != max(0, SECOND["ram_mib"] - claim):
        return None
    if mode == "witness" and usable != max(0, ram - claim):
        return None
    return claim, finding["capacity"]


def run_case(condition):
    outside = condition.startswith("outside")
    rows = []
    for i in range(12):
        actual = ((4, 12, 14) if outside else (0, 8, 16))[i % 3]
        substitute = (actual+8) % 24
        shared = condition in ("shared", "shared_probe_loss", "all_shared")
        first = substitute if shared or condition == "first_wrong" else actual
        second = substitute if shared else actual
        unit = 8 + i % 4
        host = dict(cpu=16+i, ram_mib=96+4*i, unit_cpu=1, unit_ram_mib=unit)
        packet = dict(examples=examples(BOTH), menu=[FIRST], evidence=[],
                      unit_cpu=1, unit_ram_mib=unit)
        if ask(packet) != {"example": 0}:
            raise ValueError("unexpected question")
        packet["examples"].append(dict(FIRST, capacity=solve(FIRST, first)))
        packet["menu"] = []
        packet["evidence"] = [dict(metric=k, valid=True, value=host[k]) for k in BOTH]
        finding = ask(packet)
        check = None if condition in ("second_missing", "outside_missing") else solve(SECOND, second)
        # A simulated independent accounting observation. No real kernel counter is assumed.
        usable = None if condition == "shared_probe_loss" else host["ram_mib"] - (
            substitute if condition == "all_shared" else actual)
        truth = (actual, solve(host, actual))
        outcomes = {}
        for mode in MODES:
            prediction = grade(mode, finding, check, usable, host["ram_mib"])
            outcomes[mode] = ("unknown" if prediction is None else
                              "correct" if prediction == truth else "wrong")
        rows.append([actual, truth[1], finding["reserve_mib"], finding["capacity"],
                     check, usable, *outcomes.values()])
    totals = {}
    for j, mode in enumerate(MODES):
        stats = Counter(row[6+j] for row in rows)
        extra = sum(row[2] is not None for row in rows) if j else 0
        probes = sum(row[2] is not None and row[4] == 64-row[2] for row in rows) if j == 2 else 0
        totals[mode] = dict(correct=stats["correct"], wrong=stats["wrong"],
                            unknown=stats["unknown"], questions=len(rows)+extra, probes=probes)
    return dict(rows=rows, totals=totals)


if __name__ == "__main__":
    panel = sys.argv[1]
    print(json.dumps(dict(panel=panel, cases={c: run_case(c) for c in PANELS[panel]}),
                     sort_keys=True, separators=(",", ":")))
