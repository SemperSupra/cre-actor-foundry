"""Repeated interventions tolerate a single unrelated transition per handle."""
from .challenge import sample


def identify(key, handles, perturb, read):
    values = {h: [] for h in handles}
    try:
        for index in range(5):
            if index:
                perturb(bool(index % 2))
            for h in handles:
                values[h].append(sample(read(h, index), key, h, index))
    finally:
        perturb(False)
    result = {}
    for h, bits in values.items():
        edges = [a ^ b for a, b in zip(bits, bits[1:]) if None not in (a, b)]
        result[h] = None
        for bit in (0, 1):
            if edges.count(bit) >= 2 and edges.count(1-bit) <= 1:
                result[h] = bit
    return result
