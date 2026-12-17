"""Synthetic hidden dependencies. Every measurement and calibration costs one."""
import json
import random
import sys
from collections import Counter
from .challenge import coupling, decide
from .reference_selector import Selector

SEED = 99729032
PANELS = ("common", "uneven", "transition", "tandem", "untrusted", "toggle")


def toggle():
    rng = random.Random(SEED)
    result = {}
    for mode in ("quiet", "masked", "moving"):
        row = Counter()
        for i in range(256):
            handles = rng.sample(range(10000), 4)
            affected = set(rng.sample(handles, 1 + i % 2))
            baseline = {h: rng.randrange(2) for h in handles}
            drift = rng.choice(handles)
            state = [False]
            key = (i//4, i%4)

            def perturb(on):
                state[0] = on
                row["actions"] += 1

            def read(h, phase):
                row["reads"] += 1
                if mode == "masked" and h == drift:
                    return None
                change = (h in affected) ^ (mode == "moving" and h == drift)
                return key, h, phase, baseline[h] ^ int(state[0] and change)

            found = coupling(key, handles, perturb, read)
            if state[0] or (mode == "quiet" and found != affected):
                raise ValueError("restoration or controlled response")
            row["exact"] += found == affected
            row["false_links"] += len(found - affected)
            row["missed_links"] += len(affected - found)
            row["shared_detected"] += len(found) > 1 and len(affected) > 1
            row["false_shared"] += len(found) > 1 and len(affected) == 1
        result[mode] = row
    return result


def trials(panel):
    rng = random.Random(SEED)
    rows = {}
    for stream in range(48):
        domains = rng.sample(range(1000), 5)
        handles = rng.sample(range(10000), 10)
        pairs = [(h, domains[i//2]) for i, h in enumerate(handles)]
        rng.shuffle(pairs)
        menu = dict(pairs)
        controls = {cap: Selector(spread=True) for cap in (4, 5)}
        for epoch in range(12):
            key = (stream, epoch//4, epoch%4)
            truth = rng.randrange(2)
            start = epoch//2 % 5
            bad = {domains[(start+j) % 5] for j in range(epoch % 3)}
            changed = set(rng.sample(domains, 1))
            if panel == "tandem":
                changed = set(domains)
            elif panel != "transition":
                changed = set()
            loss = {h for h in menu if rng.random() < (0.6 if menu[h] == domains[start] else 0.1)}
            blackout = panel == "uneven" and epoch in (3, 8)
            for cap in (4, 5):
                for mode in ("prior", "passive", "paired"):
                    row = rows.setdefault(f"{mode}-{cap}", Counter(
                        correct=0, wrong=0, unknown=0, reads=0, correct_reads=0,
                        flags=0, false_flags=0, restored=0, stale=0))
                    calls = set()

                    def ask(h, kind):
                        if (h, kind) in calls or len(calls) >= cap:
                            raise ValueError("request")
                        calls.add((h, kind))
                        d = menu[h]
                        if blackout:
                            return None
                        value = (truth if kind == "read" else int(d in changed)) ^ int(d in bad)
                        if panel == "uneven" and h in loss and epoch not in (4, 9):
                            if epoch < 4:
                                return None
                            row["stale"] += 1
                            return (stream, epoch//4-1, epoch%4), h, kind, value
                        return key, h, kind, value

                    def prior(h):
                        packet = ask(h, "read")
                        return None if packet is None else (packet[0], h, packet[3])

                    if mode == "prior":
                        verdict = controls[cap].decide(key, menu, prior, cap, 1)
                        flag = False
                    else:
                        verdict, flag = decide(key, menu, ask, cap, mode == "paired",
                                               panel != "untrusted")
                    # An intervention tests the calibration instant, not the earlier read.
                    actual = bad ^ changed if mode == "paired" else bad
                    row["flags"] += flag
                    row["false_flags"] += flag and len(actual) <= 1
                    row["reads"] += len(calls)
                    row["unknown" if verdict is None else
                        "correct" if verdict == truth else "wrong"] += 1
                    if verdict == truth:
                        row["correct_reads"] += len(calls)
                        row["restored"] += panel == "uneven" and epoch in (4, 9)
                    if mode != "prior" and (panel == "untrusted" or blackout) and verdict is not None:
                        raise ValueError("abstention")
                    if mode == "paired" and len(changed) <= 1 and verdict not in (truth, None):
                        raise ValueError("pair error")
                    if row["false_flags"]:
                        raise ValueError("false contradiction")
    return rows


def run(panel):
    if panel not in PANELS:
        raise ValueError(panel)
    return dict(seed=SEED, panel=panel, results=toggle() if panel == "toggle" else trials(panel))


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
