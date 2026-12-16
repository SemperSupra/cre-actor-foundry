"""Evaluate online decisions without sending the challenge or outcomes to the worker."""
import argparse
from bisect import bisect_right
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import fmean

from cre_foundry.blind import PHASE_POLICIES, POLICIES, SOURCES, run_actor
from cre_foundry.compose import fingerprint, host_id
from cre_foundry.precision import ORDER
from cre_foundry.scenarios import PANELS, PHASE_PANELS, PHASE_SEEDS, SEEDS, schedule, step_tick
from cre_foundry.selective import REFUSAL_COST, grade, setup


def predict(net, x, cue, slot):
    """Frozen expert with the singleton normalization used during R5 training."""
    _, p = net.route(cue)
    denominator = p[0]+p[1]+(p[slot] if slot >= 2 else 0)
    value = sum(v*math.tanh(w*x+a*cue+b) for w, a, b, v in net.blocks[slot])
    return value * p[slot]/denominator


def evaluate(policy, net, coarse, cuts, warm, solo, samples):
    # All labels and scoring stay on this side of the process boundary.
    decisions, tape = run_actor(policy, cuts, samples)
    rows = [dict(n=0, answered=0, wrong=0, missing=0, invalid=0, ambiguous=0,
                 reads=0, fine=0, references=0, retries=0, initial_missing=0,
                 recovered=0, refused=0, withheld=0, avoided=0) for _ in range(4)]
    errors = [[] for _ in rows]
    fallback = [[] for _ in rows]
    wrong_ticks = []
    offsets = (0., 0.)
    for tick, (s, d) in enumerate(zip(samples, decisions, strict=True)):
        if d.references:
            offsets = s.reference
        if d.cue != s.cue-offsets[0]:
            raise ValueError("unexpected input correction")
        t = s.token
        r = rows[t.region]
        r["n"] += 1
        r["fine"] += d.attempts
        r["references"] += d.references
        r["reads"] += d.references + d.attempts
        r["retries"] += d.attempts == 2
        r["initial_missing"] += d.losses > 0
        r["recovered"] += d.attempts == 2 and d.losses == 1
        if d.slot is None:
            r[d.reason] += 1
            r["refused"] += 1
            if d.reason == "ambiguous":
                shadow = ORDER[bisect_right(cuts, s.fine-offsets[1])]
                r["withheld" if shadow == t.region else "avoided"] += 1
            # R6 counterfactual only. Never return this output to the actor.
            slot = ORDER[bisect_right(coarse, s.cue)]
            fallback[t.region].append((predict(net, t.x, s.cue, slot) - t.target)**2)
        else:
            r["answered"] += 1
            if d.slot != t.region:
                r["wrong"] += 1
                wrong_ticks.append(tick)
            errors[t.region].append((predict(net, t.x, d.cue, d.slot) - t.target)**2)

    for r, err, other in zip(rows, errors, fallback, strict=True):
        if not (r["n"] == r["answered"] + r["refused"] == 256
                and r["refused"] == r["ambiguous"] + r["missing"] + r["invalid"]
                and r["ambiguous"] == r["avoided"] + r["withheld"]
                and r["initial_missing"] == r["missing"] + r["recovered"]
                and r["recovered"] <= r["retries"] <= r["initial_missing"]):
            raise ValueError("unaccounted attempt")
        r["mse"] = fmean(err) if err else None
        r["risk"] = (math.fsum(err) + REFUSAL_COST*r["refused"]) / r["n"]
        r["fallback"] = fmean(err+other)

    return dict(rows=rows, observation_sha256=tape, decision_sha256=fingerprint(
                [asdict(d) for d in decisions]), wrong_ticks=wrong_ticks,
                **grade(rows, warm, solo))


def design(panel):
    if panel in PHASE_PANELS:
        return PHASE_PANELS[panel], PHASE_SEEDS, PHASE_POLICIES
    return PANELS[panel], SEEDS, POLICIES


def trials(panel, seed):
    host, original, net, groups, coarse, cuts, warm, solo, samples_hash, disjoint = setup(seed, 256)
    code = {s: hashlib.sha256(Path(__file__).with_name(s).read_bytes()).hexdigest() for s in SOURCES}
    cases, _, policies = design(panel)
    for case in cases:
        samples = schedule(seed, case, groups)
        arms = {p: evaluate(p, net, coarse, cuts, warm, solo, samples) for p in policies}
        if not disjoint or host_id(host) != original:
            raise ValueError("training or host invariant failed")
        if panel in PHASE_PANELS:
            onset = step_tick(seed)
            for name, arm in arms.items():
                interval = 16 if name in ("fast", "fast_fixed") else 32
                refresh = ((onset+interval-1)//interval)*interval
                ticks = arm["wrong_ticks"]
                arm.update(onset=onset, refresh=refresh, before_step=sum(t < onset for t in ticks),
                           lag_errors=sum(onset <= t < refresh for t in ticks),
                           after_refresh=sum(t >= refresh for t in ticks))
        yield dict(schema="blind/v1", panel=panel, seed=seed, case=case, arms=arms,
                   source=os.getenv("SOURCE_HEAD_SHA"), checkout=os.getenv("GITHUB_SHA"),
                   worker=code, host=original, samples=samples_hash, cuts=cuts,
                   schedule=fingerprint([asdict(s) for s in samples]),
                   warm=warm, standalone=solo[2:])


def run(panel, output):
    """Retain a complete receipt for each challenge and a short CI summary."""
    cases, seeds, policies = design(panel)
    summary = {k: {p: [0, 0, 0, 0] for p in policies} for k in cases}
    with output.open("w", encoding="utf-8", newline="\n") as f:
        for seed in seeds:
            for rec in trials(panel, seed):
                for policy, arm in rec["arms"].items():
                    total = summary[rec["case"]][policy]
                    total[0] += arm["selective"]
                    for j, field in enumerate(("wrong", "refused", "reads"), 1):
                        total[j] += sum(r[field] for r in arm["rows"])
                f.write(json.dumps(rec, allow_nan=False, sort_keys=True, separators=(",", ":"))+"\n")
    return dict(panel=panel, seeds=list(seeds), fields=["selective_passes", "wrong", "refused", "reads"],
                totals=summary, sha256=hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PANELS | PHASE_PANELS)
    parser.add_argument("--output", type=Path, required=True, help="destination JSONL file")
    args = parser.parse_args()
    print(json.dumps(run(args.panel, args.output), sort_keys=True))
