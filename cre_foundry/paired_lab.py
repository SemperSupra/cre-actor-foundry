"""Paired calibration versus passive selection on the same fresh cases."""
import json
import random
import sys
from collections import Counter
from .paired_sensor import investigate
from .select_sensor import investigate as passive


def run(panel):
    if panel not in ("stable", "unavailable", "switching"):
        raise ValueError(panel)
    rng = random.Random(3671118394)
    results = {}
    for _ in range(120):
        handles = rng.sample(range(10000), 6)
        menu = [(h, (i//2, 3 + ((i+1)//2) % 3)) for i, h in enumerate(handles)]
        rng.shuffle(menu)
        first = set(rng.sample(handles, 3))
        lost = set(rng.sample(handles, rng.randrange(7)))
        for bad in (first, set(handles) - first):
            for truth in (0, 1):
                for budget in (2, 3, 4):
                    for mode in ("paired", "passive"):
                        row = results.setdefault(f"{mode}-{budget}", Counter(
                            correct=0, wrong=0, unknown=0, reads=0))
                        calls = set()

                        def read(h, kind="measure"):
                            if len(calls) >= budget or (h, kind) in calls:
                                raise ValueError("budget")
                            calls.add((h, kind))
                            bias = int(h in bad)
                            if kind == "measure":
                                return truth ^ bias
                            if kind != "known-zero" or (h, "measure") not in calls:
                                raise ValueError("invalid calibration")
                            if panel == "unavailable" and h in lost:
                                return None
                            return bias ^ int(panel == "switching")

                        actor = investigate if mode == "paired" else passive
                        value = actor(menu, read, budget)
                        row["reads"] += len(calls)
                        row["unknown" if value is None else
                            "correct" if value == truth else "wrong"] += 1
                        if mode == "paired":
                            expected = (None if panel == "unavailable" and
                                        all(h in lost for h, _ in menu[:budget//2])
                                        else truth ^ int(panel == "switching"))
                            if value != expected:
                                raise ValueError("unexpected control result")
    return dict(panel=panel, seed=3671118394, trials=480, results=results)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
