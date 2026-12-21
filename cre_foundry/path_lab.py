"""Independent enumeration and blinded synthetic stream controls."""
import itertools
import json
import random
import sys
from collections import Counter, defaultdict
from .path_evidence import infer, observe, resolve
from .reversal import identify

SEED = 581418261
PANELS = ("residual", "witness", "timing", "identity", "coupled")


def residual():
    worlds = defaultdict(set)
    for linked, baseline, edge, mask in itertools.product(range(2), range(2), range(1, 6), range(32)):
        trace = tuple(None if mask >> t & 1 else baseline ^ (linked & (t % 2)) ^ int(t >= edge)
                      for t in range(5))
        worlds[trace].add(linked)
    row = Counter()
    for trace, plausible in worlds.items():
        old = identify(1, [7], lambda _: None, lambda h, i: (1, h, i, trace[i]))[7]
        new = infer([(t % 2, b) for t, b in enumerate(trace) if b is not None])
        if new != (next(iter(plausible)) if len(plausible) == 1 else None):
            raise ValueError("oracle mismatch")
        if old is not None and old != new:
            raise ValueError("regression")
        row["earlier"] += old is not None
        row["resolved"] += new is not None
        row["ambiguous"] += new is None
    return row


def witness():
    row = Counter()
    for bits in itertools.product((0, 1, None), repeat=5):
        allowed = {b for b in (0, 1) if bits.count(1-b) <= 2}
        calls = []

        def read(h):
            calls.append(h)
            return (8, h), bits[h]

        value = resolve(8, dict(enumerate(range(5))), read, 5, 2)
        if value != (next(iter(allowed)) if len(allowed) == 1 else None):
            raise ValueError("unjustified")
        row["resolved" if value is not None else "unknown"] += 1
        row["reads"] += len(calls)
        row["conditional_reads"] += len(calls) if value is not None else 0
    return row


def identity():
    rng = random.Random(SEED)
    result = {}
    for mode in ("clean", "stale", "blackout", "returned", "third-fault"):
        row = result[mode] = Counter(correct=0, wrong=0, unknown=0)
        for i in range(256):
            key = (i // 8 + 1, i % 8)
            truth = rng.randrange(2)
            pairs = [(h, h//2) for h in range(10)]
            rng.shuffle(pairs)
            menu = dict(pairs)
            calls = []

            def read(h):
                calls.append(h)
                if mode == "blackout":
                    return None
                if mode == "stale" and menu[h] >= 2:
                    return ((key[0]-1, key[1]), h), truth
                return (key, h), truth ^ int(menu[h] < (3 if mode == "third-fault" else 2))

            if mode == "returned":
                if resolve((key[0]-1, key[1]), menu, lambda h: None, 5, 2) is not None:
                    raise ValueError("blackout")
            value = resolve(key, menu, read, 5, 2)
            row["reads"] += len(calls)
            row["unknown" if value is None else "correct" if value == truth else "wrong"] += 1
            if len(calls) > 5 or value != (None if mode in ("stale", "blackout")
                                           else truth ^ int(mode == "third-fault")):
                raise ValueError(mode)
    return result


def stream(panel):
    rng = random.Random(SEED)
    result = {}
    for i in range(256):
        key = (1 + i//4, i%4)
        linked = rng.randrange(2)
        base = rng.randrange(2)
        step = rng.randrange(1, 9)
        gap = rng.randrange(9)
        # Jitter the timing of three pulses.
        jitter = [0] * 9
        for start in range(0, 9, 3):
            jitter[start + rng.randrange(1, 3)] = 1
        for timing, schedule in (("fixed", [0,1,0]*3), ("jitter", jitter)):
            for mode in ("direct", "monitored", "missing", "stale", "unverified", "blind-monitor"):
                row = result.setdefault(timing+"-"+mode, Counter(correct=0, unknown=0, wrong=0))
                calls = []

                def read(t, role):
                    calls.append((t, role))
                    action = schedule[t]
                    drift = action if panel == "coupled" else int(t % 3 == 1)
                    if role == "target":
                        return (key, t, role), base ^ int(t >= step) ^ (linked & action) ^ drift
                    if mode == "missing" and t == gap:
                        return None
                    if mode == "stale":
                        return ((key[0]-1, key[1]), t, role), drift
                    return (key, t, role), 0 if mode == "blind-monitor" else drift

                if mode == "direct":
                    answer = infer([(a, read(t, "target")[1]) for t, a in enumerate(schedule)])
                else:
                    answer = observe(key, schedule, read, mode != "unverified")
                row["reads"] += len(calls)
                row["correct_reads"] += len(calls) if answer == linked else 0
                row["unknown" if answer is None else "correct" if answer == linked else "wrong"] += 1
                if mode in ("monitored", "missing") and answer not in (linked, None):
                    raise ValueError("false claim")
                if mode in ("stale", "unverified") and answer is not None:
                    raise ValueError("unsupported")
    return result


def run(panel):
    if panel not in PANELS:
        raise ValueError(panel)
    fn = {"residual": residual, "witness": witness, "identity": identity}
    return dict(seed=SEED, panel=panel, results=fn[panel]() if panel in fn else stream(panel))


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
