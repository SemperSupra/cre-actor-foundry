"""Synthetic event timelines. Labels and perturbations stay on the evaluator side."""
import json
import random
import sys
from .event_actor import investigate

CASES = {
    "normal": (1, 5, 6), "delayed": (1, 6, 7),
    "missing-response": (), "missing-delivery": (1,), "missing-ack": (1, 3),
}
PANELS = {"timing": ["clean"], "reset": ["before", "pending", "after"],
          "drift": ["clean", "loss", "partial", "single", "shared", "all"]}


def trial(panel, mode, label, seed):
    rng = random.Random(seed)
    gen, op = rng.randrange(2, 500), rng.randrange(1, 500)
    start = rng.randrange(3)
    stages = ("response", "delivery", "ack")

    def make(g, o, ticks):
        return [(g, o, start+t, s) for t, s in zip(ticks, stages)]

    noise = make(gen, op+1, (1, 2, 3))
    if panel == "reset":
        # Old request was reset before response, before ack, or after ack.
        # Negative ticks occurred before the new submission.
        old = {"before": (2, 3, 4), "pending": (-6, -5, 4), "after": (-7, -6, -5)}
        noise += make(gen-1, op, old[mode])
    packets = {}
    for name in ("local", "mirror", "reference"):
        biased = (mode == "single" and name == "mirror" or
                  mode == "shared" and name != "reference" or mode == "all")
        ticks = CASES[label]
        if biased:
            ticks = CASES["normal" if label == "delayed" else "delayed"]
        rows = noise + make(gen, op, ticks)
        rng.shuffle(rows)
        packets[name] = (10, rows)
    if mode == "loss":
        packets["reference"] = None
    if mode == "partial":
        packets["local"] = (8, packets["local"][1])

    def run(independent):
        requested = set()

        def read(name):
            if name in requested or len(requested) == 3:
                raise ValueError("budget")
            requested.add(name)
            return packets[name]

        result = investigate((gen, op), 10, read, independent)
        return result, len(requested)

    return run(False), run(True)


def experiment(panel):
    counts = {}
    for mode in PANELS[panel]:
        row = dict(cases=0, pair_wrong=0, wrong=0, correct=0, unknown=0, reads=0)
        for label in CASES:
            if panel == "drift" and label not in ("normal", "delayed"):
                continue
            for seed in range(12):
                (baseline, _), (actual, cost) = trial(panel, mode, label, seed)
                row["cases"] += 1
                row["pair_wrong"] += baseline not in ("unknown", label)
                row["reads"] += cost
                row["unknown" if actual == "unknown" else
                    "correct" if actual == label else "wrong"] += 1
                expected = label
                if mode in ("loss", "partial", "single", "shared"):
                    expected = "unknown"
                if mode == "all":
                    expected = "normal" if label == "delayed" else "delayed"
                if actual != expected:
                    raise ValueError((mode, seed, label, actual))
        counts[mode] = row
    return dict(panel=panel, results=counts)


if __name__ == "__main__":
    print(json.dumps(experiment(sys.argv[1]), sort_keys=True))
