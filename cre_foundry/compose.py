"""Frozen-host composition screen. Quality failures are reported as data."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import random
from dataclasses import dataclass
from statistics import fmean

from cre_foundry.sparse import EPOCHS, Network, Token, expert, fit, sample

SEEDS = (137, 211, 307, 401, 503)
TOLERANCE = .01
MIN_GAIN = .05


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def host_id(host):
    return fingerprint([host.blocks, host.gate])


def middle(seed, region, count):
    if region not in (2, 3):
        raise ValueError("unknown middle region")
    rng = random.Random(seed)
    rows = []
    for _ in range(count):
        x = rng.uniform(-1, 1)
        u = rng.uniform(-1/3, 0) if region == 2 else rng.uniform(0, 1/3)
        y = -.85*x - .25 if region == 2 else .9*x - .55
        rows.append(Token(x, u + rng.uniform(-.08, .08), y, region))
    return rows


@dataclass(frozen=True)
class Module:
    host: str
    slot: int
    row: tuple
    block: tuple
    updates: int


def train_one(host, centers, rows, seed, slot):
    """Estimate a new logit from this stream only. Freeze all prior parameters."""
    left, right = centers
    center = fmean(t.cue for t in rows)
    if not left < center < right:
        raise ValueError("out of band")
    a, b = host.gate[0]
    fraction = (center-left)/(right-left)
    # Interpolate the host logits, with a quadratic nearest-centroid offset.
    row = (a*fraction, b*fraction + .5*a*fraction*(right-center))
    single = Network(host.blocks + [expert(seed)], host.gate + [row])
    used = 0
    for _ in range(EPOCHS):
        for t in rows:
            if single.route(t.cue)[0] == 2:
                single.step(t.x, t.cue, t.target, learn_gate=False)
                used += 1
    return Module(host_id(host), slot, row, tuple(map(tuple, single.blocks[2])), used)


def assemble(host, modules):
    """Build a transient view. Refuse mismatched hosts and duplicate slots."""
    ordered = sorted(modules, key=lambda x: x.slot)
    if len({m.slot for m in ordered}) != len(ordered):
        raise ValueError("slot collision")
    if any(m.host != host_id(host) or m.slot not in (2, 3) for m in ordered):
        raise ValueError("host or slot mismatch")
    return Network(host.blocks + [m.block for m in ordered], host.gate + [m.row for m in ordered])


def prediction(net, x, cue, preserve):
    # Both policies pick exactly the same winner. The control restores its
    # original training-time denominator, excluding other inserted logits.
    y, i, probs, _, _ = net.forward(x, cue)
    if not preserve:
        return y
    return y / (probs[0] + probs[1] + (probs[i] if i >= 2 else 0))


def losses(net, groups, preserve):
    return [fmean((prediction(net, t.x, t.cue, preserve) - t.target)**2
                  for t in group) for group in groups]


def diagnose(net, groups):
    """Post-hoc only. Labels identify winners and never enter candidate inference."""
    matrix = [[0]*4 for _ in range(4)]
    oracle = []
    errors = {"joint": [0., 0.], "preserved": [0., 0.]}
    for expected, group in enumerate(groups):
        forced = []
        for t in group:
            winner, p = net.route(t.cue)
            matrix[expected][winner] += 1
            for name in errors:
                diff = prediction(net, t.x, t.cue, name == "preserved") - t.target
                errors[name][int(winner != expected)] += diff*diff
            # Privileged diagnostic: force the intended row and its original
            # training denominator even when the candidate would never select it.
            denom = p[0]+p[1] + (p[expected] if expected >= 2 else 0)
            value = sum(v*math.tanh(w*t.x + a*t.cue + b)
                        for w, a, b, v in net.blocks[expected])
            forced.append((p[expected]*value/denom - t.target)**2)
        oracle.append(fmean(forced))
    return dict(counts=matrix, squared_error_by_match_then_mismatch=errors, forced_mse=oracle)


def decision(warm, standalone, composed):
    if any(len(row) != 4 or any(not math.isfinite(x) or x < 0 for x in row)
           for row in (warm, standalone, composed)):
        raise ValueError("four finite nonnegative losses required")
    return {
        "retain": [composed[i] <= warm[i]+TOLERANCE for i in (0, 1)],
        "compose": [composed[i] <= standalone[i]+TOLERANCE for i in (2, 3)],
        "gain": [composed[i] <= warm[i]-MIN_GAIN for i in (2, 3)],
    }


def prepare(seed):
    warm = sample(10*seed+1, 128, (0, 1))
    host = Network([expert(seed), expert(seed+1)], [[6., 0.]])
    fit(host, warm, 'live')
    initial = host_id(host)
    centers = [fmean(t.cue for t in warm if t.region == i) for i in (0, 1)]
    streams = [middle(10*seed+i, i, 128) for i in (2, 3)]
    a, b = [train_one(host, centers, rows, seed+i, i)
            for i, rows in enumerate(streams, 2)]
    return host, initial, a, b, warm + streams[0] + streams[1]


def trial(seed):
    host, initial, a, b, train = prepare(seed)
    old = sample(10*seed+4, 256, (0, 1))
    groups = [[t for t in old if t.region == i] for i in (0, 1)]
    groups.extend(middle(10*seed+i+3, i, 256) for i in (2, 3))
    test = [t for group in groups for t in group]
    reference = losses(host, groups, False)
    left = losses(assemble(host, [a]), groups, False)
    right = losses(assemble(host, [b]), groups, False)
    solo = reference[:2] + [left[2], right[3]]
    both = assemble(host, [a, b])
    wrong = copy.deepcopy(both)
    wrong.blocks[2], wrong.blocks[3] = wrong.blocks[3], wrong.blocks[2]
    restored = assemble(host, [])
    checks = {
        "base_unchanged": initial == host_id(host),
        "order_invariant": host_id(both) == host_id(assemble(host, [b, a])),
        "restored": host_id(restored) == initial and losses(restored, groups, False) == reference,
        "used": min(a.updates, b.updates) > 0,
        "disjoint": len({(t.x, t.cue) for t in test+train}) == len(test)+len(train),
    }
    methods = {}
    for name, preserve in (("joint", False), ("preserved", True)):
        mse = losses(both, groups, preserve)
        swapped = losses(wrong, groups, preserve)
        gates = decision(reference, solo, mse)
        checks[name+"_wrong_slot"] = sum(swapped[2:]) > sum(mse[2:])
        methods[name] = dict(mse=mse, swapped=swapped, gates=gates,
                             quality=all(all(row) for row in gates.values()))
    return dict(seed=seed, host=initial, updates=[a.updates, b.updates], checks=checks,
                diagnostic=diagnose(both, groups), warm=reference, single_a=left, single_b=right, methods=methods,
                data=fingerprint([vars(t) for t in train+test]))


def report():
    trials = [trial(seed) for seed in SEEDS]
    return dict(schema="composition/v1", source=os.getenv("SOURCE_HEAD_SHA"),
                checkout=os.getenv("GITHUB_SHA"), tolerance=TOLERANCE, gain=MIN_GAIN,
                trials=trials, structural=all(all(t["checks"].values()) for t in trials),
                quality={m: all(t["methods"][m]["quality"] for t in trials)
                         for m in ("joint", "preserved")})


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if result["structural"] else 1)
