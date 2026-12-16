"""Small CPU controls for storage specialization with a fixed token vocabulary."""
import copy
from itertools import permutations, product
import json
import random
import sys

from cre_foundry.transformer_pilot import Block, D, RATE, SEEDS, digest

WIDTH = 48


def dataset(test, storage):
    levels = (-.875, -.125, .125, .875) if test else (-1., -.5, .5, 1.)
    for a, b, c in product(levels, repeat=3):
        data = ((1, 0, 0, a, 0, 0), (0, 1, 0, b, 0, 0), (0, 0, 1, c, 0, 0))
        for order in permutations(data):
            for which in ((2,) if storage else (0, 1)):
                query = ((1, 0), (0, 1), (-1, -1))[which]
                yield order + ((0, 0, 0, 0, *query),), int((a, b, c)[which] > 0)


def stream(seed, storage):
    data = list(dataset(False, storage))
    rng = random.Random(seed+100*int(storage))
    return [case for _ in range(3) for case in rng.sample(data, len(data))]


def widen(model, width, seed, zero=False):
    """Append a low-width residual branch using the current FFN input and gate."""
    rng = random.Random(seed)
    bound = (6 / (width + D)) ** .5
    def draw():
        return rng.uniform(-bound, bound)
    for i in range(model.count):
        model.weights[f"up{i}"].extend([[draw() for _ in range(D)] for _ in range(width)])
        for row in model.weights[f"down{i}"]:
            row.extend(0. if zero else draw() for _ in range(width))
    model.width += width


def start(seed, sparse):
    m = Block(seed, sparse)
    widen(m, WIDTH // m.count - m.width, seed+900)
    return m


def accuracy(m):
    result = []
    for storage in (False, True):
        total = 0
        for seq, target in dataset(True, storage):
            if m is None:
                key = {(1, 0): 0, (0, 1): 1, (-1, -1): 2}[seq[-1][-2:]]
                pred = next(row[3] for row in seq[:-1] if row[key]) > 0
            else:
                pred = m.forward(seq, 3)[0] >= .5
            total += int(pred == target)
        result.append(total)
    return result


def frozen_view(m, width, replacement=False):
    keep = {}
    for key, matrix in m.weights.items():
        if replacement and key in ("up1", "down1"):
            continue
        if key.startswith("up"):
            matrix = matrix[:width]
        elif key.startswith("down"):
            matrix = [r[:width] for r in matrix]
        keep[key] = matrix
    return digest(keep)


def adapt(host, mode, seed, data):
    m = copy.deepcopy(host)
    w = host.width
    replacement = mode == "replace"
    if replacement:
        init = start(seed+2000, True)
        for key in ("up1", "down1"):
            m.weights[key] = init.weights[key]
        trainable = 2*D*w
    else:
        extra = {"adapter": 2, "expand": 12}[mode]
        widen(m, extra, seed+2000, zero=True)
        trainable = 2*D*extra*m.count
    before = frozen_view(host, w, replacement)
    init_digest = digest(m.weights)
    updates = [0, 0]
    for seq, target in data:
        _, branch, grad = m.forward(seq, 3, target)
        if replacement and branch != 1:
            continue
        updates[branch] += 1
        for kind in ("up", "down"):
            key = kind+str(branch)
            for i, row in enumerate(m.weights[key]):
                for j in range(len(row)):
                    if replacement or (i if kind == "up" else j) >= w:
                        row[j] -= RATE*grad[key][i][j]
    if before != frozen_view(m, w, replacement):
        raise ValueError("unapproved host drift")
    return dict(correct=accuracy(m), updates=updates, trainable=trainable,
                changed=init_digest != digest(m.weights), **m.cost(4))


def trial(panel, seed):
    old = stream(seed, False)
    fresh = stream(seed, True)
    row = dict(seed=seed, old_steps=len(old), new_steps=len(fresh), old_hash=digest(old),
               new_hash=digest(fresh), lookup=accuracy(None))
    for sparse in ([False, True] if panel == "F" else [True]):
        m = start(seed, sparse)
        for x, y in old:
            m.step(x, y)
        checkpoint = digest(m.weights)
        counts = accuracy(m)
        if panel == "G":
            row.update(frozen=counts, host=checkpoint)
            for mode in ("replace", "adapter", "expand"):
                row[mode] = adapt(m, mode, seed, fresh)
            if checkpoint != digest(m.weights):
                raise ValueError("host mutated")
        else:
            for x, y in fresh:
                m.step(x, y)
            row["sparse" if sparse else "dense"] = dict(host=checkpoint, warm=counts,
                                                      correct=accuracy(m), **m.cost(4))
    return row


if __name__ == "__main__":
    panel = sys.argv[1]
    if panel not in ("F", "G"):
        raise ValueError("unknown experiment")
    print(json.dumps(dict(panel=panel, totals=[768, 384], width=WIDTH,
                          seeds=[trial(panel, s) for s in SEEDS]), sort_keys=True,
                     allow_nan=False, separators=(",", ":")))
