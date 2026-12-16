"""Paired synthetic measurement study on frozen experts. No hardware involved."""
import json
import math
import os
import random
from bisect import bisect_right
from statistics import fmean

from cre_foundry.compose import (MIN_GAIN, TOLERANCE, assemble, decision, fingerprint,
                                 host_id, losses, prepare)
from cre_foundry.sparse import Token

SEEDS = (601, 701, 809, 907, 1009)
ORDER = (0, 2, 3, 1)
INTERVALS = ((-1, -1/3), (1/3, 1), (-1/3, 0), (0, 1/3))


def paired(seed, count):
    rng = random.Random(seed)
    groups = []
    for i, limits in enumerate(INTERVALS):
        group = []
        for _ in range(count):
            x = rng.uniform(-1, 1)
            u = rng.uniform(*limits)
            y = (math.sin(2*x) - .3, .65 - x*x, -.85*x - .25, .9*x - .55)[i]
            group.append((Token(x, u+rng.uniform(-.08, .08), y, i), u+rng.uniform(-.004, .004)))
        groups.append(group)
    return groups


def calibrate(groups):
    """Fit adjacent cutoffs minimizing training errors. Break ties left to right."""
    cuts = []
    for left, right in zip(ORDER, ORDER[1:]):
        samples = sorted([(v, -1) for v in groups[left]] + [(v, 1) for v in groups[right]])
        errors = len(groups[left])
        candidates = []
        for (x, change), (y, _) in zip(samples, samples[1:]):
            errors += change
            if x < y:
                candidates.append((errors, (x+y)/2))
        if not candidates or not groups[left] or not groups[right]:
            raise ValueError("unidentifiable threshold")
        cuts.append(min(candidates)[1])
    if not cuts[0] < cuts[1] < cuts[2]:
        raise ValueError("invalid interval order")
    return cuts


def choose(net, x, cue, measurement, cuts):
    """Use the measurement for dispatch only. The block sees the original features."""
    slot = ORDER[bisect_right(cuts, measurement)]
    _, p = net.route(cue)
    denom = p[0] + p[1] + (p[slot] if slot >= 2 else 0)
    value = sum(v*math.tanh(w*x + a*cue + b) for w, a, b, v in net.blocks[slot])
    return value*p[slot]/denom, slot


def trial(seed):
    host, before, a, b, train = prepare(seed)
    net = assemble(host, [a, b])
    calibration = paired(10*seed+7, 1024)
    test = paired(10*seed+8, 256)
    groups = [[t for t, _ in group] for group in test]
    warm = losses(host, groups, False)
    solo = warm[:2] + [losses(assemble(host, [m]), groups, False)[i]
                       for i, m in enumerate((a, b), 2)]
    arms = {}
    for name, fine in (("original", False), ("precise", True)):
        cuts = calibrate([[z if fine else t.cue for t, z in group] for group in calibration])
        mse, mistakes = [], []
        for i, group in enumerate(test):
            outcomes = [choose(net, t.x, t.cue, z if fine else t.cue, cuts) for t, z in group]
            mse.append(fmean((y-t.target)**2 for (y, _), (t, _) in zip(outcomes, group)))
            mistakes.append(sum(slot != i for _, slot in outcomes))
        gates = decision(warm, solo, mse)
        arms[name] = dict(cuts=cuts, mse=mse, off_slot=mistakes, gates=gates,
                          quality=all(all(v) for v in gates.values()))
    all_rows = train + [t for group in calibration+test for t, _ in group]
    checks = dict(unchanged=host_id(host) == before,
                  disjoint=len({(t.x, t.cue) for t in all_rows}) == len(all_rows),
                  active=min(a.updates, b.updates) > 0)
    return dict(seed=seed, host=before, warm=warm, standalone=solo[2:], arms=arms, checks=checks,
                samples=fingerprint([[(vars(t), z) for t, z in g] for g in calibration+test]))


def report():
    trials = [trial(seed) for seed in SEEDS]
    return dict(schema="precision/v1", source=os.getenv("SOURCE_HEAD_SHA"),
                checkout=os.getenv("GITHUB_SHA"), cal_per_region=1024, test_per_region=256,
                tolerance=TOLERANCE, gain=MIN_GAIN, trials=trials,
                structural=all(all(t["checks"].values()) for t in trials),
                quality={m: all(t["arms"][m]["quality"] for t in trials)
                         for m in ("original", "precise")})


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if result["structural"] else 1)
