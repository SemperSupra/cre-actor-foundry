"""Synthetic reference trials. Subjects receive opaque handles and no fault labels."""
import json
import random
import sys
from collections import Counter
from .reference_selector import Selector
from .select_sensor import investigate

PANELS = ("rotate", "dropout", "mismatch", "restore", "unbounded", "invalid")
SEED = 2265350283


def sequences(panel, seed):
    if panel not in PANELS:
        raise ValueError(panel)
    rng = random.Random(seed)
    for _ in range(64):
        domains = rng.sample(range(1000), 4)
        handles = rng.sample(range(10000), 10)
        pairs = [(h, domains[i//2] if i < 8 else None) for i, h in enumerate(handles)]
        rng.shuffle(pairs)
        menu = dict(pairs)
        epochs = []
        for epoch in range(12):
            truth = rng.randrange(2)
            bad = {domains[(epoch//2) % 4]}
            if panel in ("invalid", "unbounded"):
                bad.add(domains[(epoch//2 + 1) % 4])
            packets = {}
            for h, domain in menu.items():
                bit = truth ^ int(domain in bad or domain is None)
                packet = (epoch, h, bit)
                if panel == "restore" and epoch in (3, 4, 8, 9):
                    packet = None
                if panel in ("mismatch", "dropout") and (
                        domain == domains[(epoch//3 + 2) % 4] or h == handles[epoch % 8]):
                    if panel == "dropout":
                        packet = None
                    elif epoch % 2:
                        packet = (epoch-1, h, 1-truth)
                    else:
                        packet = (epoch, -1, 1-truth)
                packets[h] = packet
            epochs.append((truth, packets))
        yield menu, epochs


def evaluate(panel, seed=SEED):
    rows = {}
    for menu, epochs in sequences(panel, seed):
        for cap in (2, 3, 4):
            for mode in ("adaptive", "spread", "fixed", "pr20"):
                actor = Selector(mode != "fixed", mode == "spread")
                row = rows.setdefault(f"{mode}-{cap}", Counter(
                    correct=0, wrong=0, unknown=0, reads=0, correct_reads=0,
                    unusable=0, restored=0, available=0))
                for epoch, (truth, packets) in enumerate(epochs):
                    calls = []

                    def request(h):
                        if len(calls) >= cap or h in calls:
                            raise ValueError("budget")
                        calls.append(h)
                        return packets[h]

                    def valid(h):
                        return packets[h] is not None and packets[h][:2] == (epoch, h)

                    def legacy(h):
                        packet = request(h)
                        return packet[2] if valid(h) else None

                    external = [(h, (d,)) for h, d in menu.items() if d is not None]
                    if mode == "pr20":
                        answer = investigate(external, legacy, cap)
                    else:
                        bound = None if panel == "unbounded" else 1
                        answer = actor.decide(epoch, menu, request, cap, bound)
                    support = [{menu[h] for h in calls if valid(h) and
                                packets[h][2] == bit} for bit in (0, 1)]
                    if answer is not None and len(support[answer]) < 2:
                        raise ValueError("missing independent support")
                    if mode != "pr20" and panel == "unbounded" and answer is not None:
                        raise ValueError("unsupported assurance")
                    if panel not in ("invalid", "unbounded") and answer not in (truth, None):
                        raise ValueError("false claim")
                    row["reads"] += len(calls)
                    row["unusable"] += sum(not valid(h) for h in calls)
                    row["available"] += len({menu[h] for h, _ in external
                                            if valid(h) and packets[h][2] == truth}) >= 2
                    row["unknown" if answer is None else
                        "correct" if answer == truth else "wrong"] += 1
                    if answer == truth:
                        row["correct_reads"] += len(calls)
                        row["restored"] += panel == "restore" and epoch in (5, 10)
    return dict(panel=panel, seed=seed, epochs=768, results=rows)


if __name__ == "__main__":
    print(json.dumps([evaluate(sys.argv[1], seed) for seed in (SEED, 483102621)], sort_keys=True))
