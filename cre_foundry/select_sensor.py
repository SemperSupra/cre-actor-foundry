"""Adaptive binary latency classification with one possible faulty dependency.

Each menu entry lists an opaque handle and its declared dependencies.
A faulty group may return arbitrary values. Missing data gives no constraint.
"""
from collections import Counter


def investigate(menu, read, budget, strategy="adaptive"):
    pending = dict(menu)
    groups = set().union(*pending.values())
    possible = [(v, g) for v in (0, 1) for g in [None, *groups]]
    votes = Counter()
    seen = set()

    def compatible(hypothesis, handle, value):
        truth, fault = hypothesis
        return truth == value or fault in pending[handle]

    def score(handle):
        sizes = [sum(compatible(h, handle, value) for h in possible)
                 for value in (0, 1)]
        return max(sizes), sum(sizes), len(seen.intersection(pending[handle]))

    for _ in range(min(budget, len(pending))):
        handle = min(pending, key=score) if strategy == "adaptive" else next(iter(pending))
        value = read(handle)
        if value is not None:
            if strategy == "vote":
                votes[value] += 1
                if votes[value] == 2:
                    return value
            else:
                possible = [h for h in possible if compatible(h, handle, value)]
                if not possible:
                    return None
                if len({v for v, _ in possible}) == 1:
                    return possible[0][0]
        seen.update(pending.pop(handle))
    return None
