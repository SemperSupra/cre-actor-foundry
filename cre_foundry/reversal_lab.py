"""Paired comparison on fresh assignments with an unobserved background shift."""
from collections import Counter
import json
import random
from .reversal import identify

SEED = 3615068258


def run():
    rows = {}
    for mode in ("step", "gap", "synchronous"):
        rng = random.Random(SEED)
        row = rows[mode] = Counter()
        for i in range(256):
            handles = rng.sample(range(10000), 4)
            affected = set(rng.sample(handles, 1 + i % 2))
            drift = rng.choice(handles)
            edge = rng.randrange(1, 5)
            gap = rng.randrange(5)
            initial = {h: rng.randrange(2) for h in handles}
            key = (i//4, i%4)
            states = [False]
            trace = {h: [] for h in handles}

            def perturb(on):
                states.append(on)

            def read(h, phase):
                row["reads"] += 1
                step = states[-1] if mode == "synchronous" else phase >= edge
                bit = initial[h] ^ (states[-1] and h in affected) ^ (step and h == drift)
                if mode == "gap" and phase == gap:
                    bit = None
                trace[h].append(bit)
                return key, h, phase, bit

            found = identify(key, handles, perturb, read)
            if states != [False, True, False, True, False, False]:
                raise ValueError("restoration")
            row["actions"] += len(states)-1
            for h, bits in trace.items():
                first = None if None in bits[:2] else bits[0] ^ bits[1]
                for label, guess in (("single", first), ("repeat", found[h])):
                    expected = int(h in affected)
                    outcome = "unknown" if guess is None else "correct" if guess == expected else "wrong"
                    row[label+"_"+outcome] += 1
                    if label == "repeat" and mode != "synchronous" and outcome == "wrong":
                        raise ValueError("unsupported link")
    return dict(panel="reversal", seed=SEED, results=rows)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
