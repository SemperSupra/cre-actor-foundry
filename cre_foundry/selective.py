"""Measure the value of querying a synthetic second channel only near a boundary."""
from __future__ import annotations

import argparse
import json
import math
import os
import random
from bisect import bisect_right
from dataclasses import dataclass

from cre_foundry.compose import assemble, decision, fingerprint, host_id, losses, prepare
from cre_foundry.observation import Observation
from cre_foundry.precision import ORDER, calibrate, choose, paired

SEEDS = (1103, 1201, 1301, 1409, 1511)
STRESS_SEEDS = (1601, 1709, 1801, 1901, 2003, 2111, 2203, 2309, 2411, 2503)
OUTAGES = {"missing_01": .01, "missing_10": .10}
POLICIES = ("coarse", "fine", "refuse", "query", "guard")
COARSE_BAND = .088
FINE_BAND = .008
REFUSAL_COST = .10
MIN_COVERAGE = .90
MAX_READ_RATE = .50


@dataclass(frozen=True)
class Outcome:
    value: float | None
    slot: int | None
    # Slot the corresponding always-answer control would have selected.
    shadow: int | None = None
    reason: str = ""


def near(value, cuts, width):
    return any(abs(value - cut) <= width for cut in cuts)


def dispatch(policy, net, x, cue, coarse, fine, read):
    """No label or target. The optional reading is accessible only via read()."""
    if policy not in POLICIES:
        raise ValueError("unknown policy")
    if not math.isfinite(cue) or not -1.08 <= cue <= 1.08 or not -1 <= x <= 1:
        return Outcome(None, None, reason="invalid_input")
    if policy == "coarse":
        return Outcome(*choose(net, x, cue, cue, coarse))
    if policy != "fine" and not near(cue, fine, COARSE_BAND):
        return Outcome(*choose(net, x, cue, cue, fine))
    if policy == "refuse":
        return Outcome(None, None, ORDER[bisect_right(coarse, cue)], "coarse_band")
    try:
        z = read()
    except (ValueError, OSError):
        return Outcome(None, None, reason="read_failed")
    if (type(z) is not float or not -1.004 <= z <= 1.004
            or abs(cue-z) > .084 + 1e-12):
        return Outcome(None, None, reason="inconsistent")
    if policy == "guard" and near(z, fine, FINE_BAND):
        return Outcome(None, None, ORDER[bisect_right(fine, z)], "fine_band")
    return Outcome(*choose(net, x, cue, z, fine))


def summarize(outcomes, group, baseline, reads):
    n = len(group)
    errors, fallback = [], []
    wrong = avoided = withheld = unavailable = 0
    for result, (t, _), other in zip(outcomes, group, baseline, strict=True):
        if result.slot is None:
            fallback.append((other.value - t.target)**2)
            if result.shadow is None:
                unavailable += 1
            elif result.shadow == t.region:
                withheld += 1
            else:
                avoided += 1
        else:
            wrong += result.slot != t.region
            errors.append((result.value - t.target)**2)
    refused = n - len(errors)
    return dict(n=n, reads=reads, answered=len(errors), wrong=wrong, refused=refused,
                avoided=avoided, withheld=withheld, unavailable=unavailable,
                mse=math.fsum(errors)/len(errors) if errors else None,
                risk=(math.fsum(errors)+REFUSAL_COST*refused)/n,
                fallback=math.fsum(errors+fallback)/n)


def grade(rows, warm, solo):
    if len(rows) != 4 or any(row["n"] <= 0 for row in rows):
        raise ValueError("four populated regions required")
    n = sum(r["n"] for r in rows)
    read_rate = sum(r["reads"] for r in rows)/n
    coverage = min(r["answered"]/r["n"] for r in rows)
    risk = decision(warm, solo, [r["risk"] for r in rows])
    fallback = decision(warm, solo, [r["fallback"] for r in rows])
    passed = all(all(v) for v in risk.values())
    return dict(read_rate=read_rate, min_coverage=coverage, bounds=risk,
                full=coverage == 1 and passed,
                selective=coverage >= MIN_COVERAGE and read_rate <= MAX_READ_RATE and passed,
                coarse_fallback=all(all(v) for v in fallback.values()))


def setup(seed, count):
    host, original, a, b, training = prepare(seed)
    net = assemble(host, [a, b])
    calibration = paired(10*seed+7, 1024)
    test = paired(10*seed+8, count)
    coarse = calibrate([[t.cue for t, _ in g] for g in calibration])
    fine = calibrate([[z for _, z in g] for g in calibration])
    tokens = [[t for t, _ in g] for g in test]
    warm = losses(host, tokens, False)
    solo = warm[:2] + [losses(assemble(host, [m]), tokens, False)[i]
                       for i, m in enumerate((a, b), 2)]
    combined = training + [t for g in calibration+test for t, _ in g]
    disjoint = len({(t.x, t.cue) for t in combined}) == len(combined)
    samples = fingerprint([[(vars(t), z) for t, z in g] for g in calibration+test])
    return host, original, net, test, coarse, fine, warm, solo, samples, disjoint


def trial(seed, count=1024, *, stress=False):
    host, original, net, test, coarse, fine, warm, solo, samples, disjoint = setup(seed, count)
    outcomes, arms = {}, {}
    # Same random draw for both outages, independent of the measurement.
    rng = random.Random(10*seed+9)
    draw = [rng.random() for _ in range(4*count)] if stress else []
    policies = POLICIES + tuple(OUTAGES) if stress else POLICIES
    for policy in policies:
        outcomes[policy] = []
        rows = []
        for i, group in enumerate(test):
            replies, reads = [], 0
            for j, (t, z) in enumerate(group):
                sample_id = i*count+j
                lost = policy in OUTAGES and draw[sample_id] < OUTAGES[policy]
                sensor = Observation(None if lost else z, sample_id)
                mode = "guard" if policy in OUTAGES else policy
                replies.append(dispatch(mode, net, t.x, t.cue, coarse, fine, sensor))
                reads += sensor.calls
            outcomes[policy].append(replies)
            rows.append(summarize(replies, group, outcomes["coarse"][i], reads))
        arms[policy] = dict(rows=rows, **grade(rows, warm, solo))

    requested = [sum(near(t.cue, fine, COARSE_BAND) for t, _ in g) for g in test]
    counts = {k: [r["reads"] for r in v["rows"]] for k, v in arms.items()}
    checks = {
        "disjoint": disjoint,
        "host_frozen": host_id(host) == original,
        "requests": (counts["query"] == counts["guard"] == requested
                     and counts["coarse"] == counts["refuse"] == [0]*4
                     and counts["fine"] == [count]*4),
        "fine_equivalence": outcomes["query"] == outcomes["fine"],
        "conservation": all(r["n"] == r["answered"] + r["refused"]
                            and r["refused"] == r["avoided"] + r["withheld"] + r["unavailable"]
                            for arm in arms.values() for r in arm["rows"]),
        "clean": all(r["unavailable"] == 0 for k in POLICIES for r in arms[k]["rows"]),
        "full_controls": all(arms[k]["min_coverage"] == 1 for k in ("coarse", "fine", "query")),
    }
    if stress:
        for policy, rate in OUTAGES.items():
            expected = []
            for i, group in enumerate(test):
                for j, (t, _) in enumerate(group):
                    lost = near(t.cue, fine, COARSE_BAND) and draw[i*count+j] < rate
                    expected.append(Outcome(None, None, reason="read_failed") if lost
                                    else outcomes["guard"][i][j])
            actual = [r for g in outcomes[policy] for r in g]
            checks[policy] = counts[policy] == requested and actual == expected
    return dict(schema="selective/v1", panel="stress" if stress else "primary",
                seed=seed, n_per_region=count,
                source=os.getenv("SOURCE_HEAD_SHA"), checkout=os.getenv("GITHUB_SHA"),
                host=original, samples=samples,
                coarse=coarse, fine=fine, warm=warm, standalone=solo[2:],
                arms=arms, checks=checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="run a single seed instead of the full panel")
    parser.add_argument("--stress", action="store_true", help="smaller panel with nested read failures")
    args = parser.parse_args()
    ok = True
    seeds = STRESS_SEEDS if args.stress else SEEDS
    for seed in seeds if args.seed is None else (args.seed,):
        result = trial(seed, 256 if args.stress else 1024, stress=args.stress)
        print(json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":")), flush=True)
        ok &= all(result["checks"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
