"""Evaluator only. Use synthetic ticks, including observations after the deadline."""
import json
import random
import sys
from .bounds import decide
from .event_lab import trial

# Expected verdicts fixed before handle permutation.
WINDOWS = {
    "short": ((1, 2), (4, 5), "normal"),
    "long": ((1, 2), (7, 8), "delayed"),
    "threshold": ((1, 2), (6, 6), "unknown"),
    "late": ((11, 12), (13, 14), "missing-response"),
    "edge": ((10, 11), (12, 12), "unknown"),
    "after": ((7, 8), (11, 12), "missing-delivery"),
    "straddle": ((6, 7), (10, 11), "unknown"),
    "exact": ((6, 6), (10, 10), "normal"),
}


def run(panel):
    if panel == "windows":
        modes = WINDOWS
    elif panel == "recorder":
        modes = ("lost", "stale", "partial", "alias", "wide", "inverted", "biased")
    elif panel == "recovery":
        modes = ("normal", "delayed")
    else:
        raise ValueError(panel)
    results = {}
    for mode in modes:
        row = dict(reads=0, correct=0, unknown=0, wrong=0, baseline_wrong=0)
        for seed in range(12):
            rng = random.Random(seed)
            g, op = rng.randrange(2, 500), rng.randrange(1, 500)
            start = rng.randrange(3)
            key = (g, op)
            x, y, z = rng.sample(range(10000), 3)
            menu = [(x, 0, 0), (y, 1, 1), (z, 2, 4)]
            rng.shuffle(menu)
            observed = (1, 6)
            packet = (key, 14, (1, 1), (5, 5))
            expected = "unknown"
            if panel == "recovery":
                (_, _), (old, _) = trial("drift", "all", mode, seed)
                row["baseline_wrong"] += old != mode
                observed = (start+1, start+(5 if old == "normal" else 6))
                t = start+(5 if mode == "normal" else 6)
                packet = (key, 14, (start+1, start+1), (t, t))
                expected = mode
            elif panel == "windows":
                r, d, expected = WINDOWS[mode]
                packet = (key, 14, r, d)
            elif mode == "lost":
                packet = None
            elif mode == "stale":
                packet = ((g-1, op), *packet[1:])
            elif mode == "partial":
                packet = (key, 9, *packet[2:])
            elif mode == "alias":
                menu = [(x, 0, 0)]
            elif mode == "wide":
                packet = (key, 14, (1, 3), (6, 6))
            elif mode == "inverted":
                packet = (key, 14, (5, 5), (1, 1))
            elif mode == "biased":
                # True latency five. A mislabeled clock supplies a plausible four.
                expected = "delayed"

            calls = []

            def read(handle):
                calls.append(handle)
                if len(calls) > 1:
                    raise ValueError("budget")
                return {x: (key, 14, (1, 1), (6, 6)), y: packet,
                        z: (key, 14, (1, 3), (5, 8))}[handle]

            verdict = decide((key, 0, observed), menu, read)
            if calls != ([] if mode == "alias" else [y]):
                raise ValueError("selection")
            row["reads"] += len(calls)
            row["unknown" if verdict == "unknown" else
                "correct" if verdict == expected else "wrong"] += 1
            if verdict != ("normal" if mode == "biased" else expected):
                raise ValueError((mode, seed, verdict))
        results[mode] = row
    return dict(panel=panel, results=results)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
