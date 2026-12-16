"""Synthetic evaluation. The investigator sees only dependencies and requested bits."""
import json
import random
import sys
from collections import Counter
from .select_sensor import investigate

SEED = 1440376973
PANELS = ("shared", "withheld", "concealed")


def cases(panel):
    rng = random.Random(SEED + PANELS.index(panel))
    for _ in range(120):
        groups = rng.sample(range(1000), 6)
        handles = rng.sample(range(10000), 6)
        menu = [(handles[i], (groups[i//2], groups[3 + ((i+1)//2) % 3]))
                for i in range(6)]
        rng.shuffle(menu)
        missing = set(rng.sample(handles, rng.randint(1, 4))) if panel == "withheld" else set()
        faults = [set(), *[{h for h, deps in menu if g in deps} for g in groups]]
        if panel == "concealed":
            bad = set(rng.sample(handles, 3))
            faults = [bad, set(handles) - bad]
        for flip in faults:
            for truth in (0, 1):
                yield menu, truth, {h: None if h in missing else truth ^ int(h in flip)
                                    for h in handles}


def evaluate(panel):
    results = {}
    fixtures = list(cases(panel))
    for budget in (2, 3, 4):
        for strategy in ("adaptive", "fixed", "vote"):
            totals = Counter(correct=0, unknown=0, wrong=0, reads=0, lost=0)
            for menu, truth, values in fixtures:
                calls = []

                def read(h):
                    if h in calls or len(calls) >= budget:
                        raise ValueError("invalid request")
                    calls.append(h)
                    totals["lost"] += values[h] is None
                    return values[h]

                answer = investigate(menu, read, budget, strategy)
                totals["reads"] += len(calls)
                totals["unknown" if answer is None else
                       "correct" if answer == truth else "wrong"] += 1
                if strategy != "vote" and panel != "concealed":
                    # Independent oracle: opposite observations must share a cause.
                    feasible = []
                    deps = dict(menu)
                    for bit in (0, 1):
                        conflicts = [set(deps[h]) for h in calls if values[h] == 1-bit]
                        if not conflicts or set.intersection(*conflicts):
                            feasible.append(bit)
                    if answer != (feasible[0] if len(feasible) == 1 else None):
                        raise ValueError("inference mismatch")
            if panel == "concealed" and totals["wrong"] != totals["correct"]:
                raise ValueError("matched histories diverged")
            if panel != "concealed" and strategy != "vote" and totals["wrong"]:
                raise ValueError("unsupported verdict")
            results[f"{strategy}-{budget}"] = totals
    return dict(panel=panel, seed=SEED, trials=len(fixtures), results=results)


if __name__ == "__main__":
    print(json.dumps(evaluate(sys.argv[1]), sort_keys=True))
