"""Outcome-calibrated router on the already-qualified affine expert surrogate."""
from __future__ import annotations
import argparse
import json
import math
import os
from cre_foundry.mechanics import DOMAINS, Expert, samples, train_affine

def softmax(values: tuple[float, ...]) -> tuple[float, ...]:
    z = max(values)
    terms = [math.exp(v-z) for v in values]
    total = sum(terms)
    return tuple(v/total for v in terms)

def blended(experts: tuple[Expert, ...], probs: tuple[float, ...], x: float) -> float:
    return math.fsum(p*e.predict(x) for p,e in zip(probs,experts))

def router_mse(experts: tuple[Expert,...], logits: tuple[float,...], data: tuple) -> float:
    p = softmax(logits)
    return math.fsum((blended(experts,p,e.x)-e.y)**2 for e in data)/len(data)

def calibrate(experts: tuple[Expert,...], data: tuple, steps: int = 1200, lr: float = 2.0) -> tuple[float,...]:
    if len(experts) < 2 or not data:
        raise ValueError('missing experts or training examples')
    z = [0.0]*len(experts)
    for _ in range(steps):
        p = softmax(tuple(z))
        grad = [0.0]*len(experts)
        for e in data:
            vals = [ex.predict(e.x) for ex in experts]
            mix = math.fsum(a*b for a,b in zip(p, vals))
            error = mix - e.y
            for i,v in enumerate(vals):
                grad[i] += 2.0*error*p[i]*(v-mix)/len(data)
        z = [v-lr*g for v,g in zip(z,grad)]
    return tuple(z)

def experiment(seed: int = 23) -> dict:
    training = {d: samples(d,seed) for d in DOMAINS}
    heldout = {d: samples(d,seed+100_000) for d in DOMAINS}
    base = train_affine(Expert(0.0,0.0),training['baseline'])
    experts = tuple([base] + [train_affine(base,training[d]) for d in DOMAINS[1:]])
    uniform = tuple(0.0 for _ in DOMAINS)
    learned = {d: calibrate(experts,training[d]) for d in DOMAINS}
    before = {d: router_mse(experts,uniform,heldout[d]) for d in DOMAINS}
    after = {d: router_mse(experts,learned[d],heldout[d]) for d in DOMAINS}
    weights = {d: dict(zip(DOMAINS,softmax(learned[d]))) for d in DOMAINS}
    checks = {
        'learned_router_reduces_all_mse': all(after[d] < before[d] for d in DOMAINS),
        'heldout_mse_below_limit': all(v < .001 for v in after.values()),
        'correct_expert_dominates': all(weights[d][d] > .95 for d in DOMAINS),
        'frozen_uniform_negative_control': any(v > .05 for v in before.values()),
    }
    return {'schema':'cre-router-calibration/v1','seed':seed,'source_sha':os.getenv('SOURCE_HEAD_SHA', os.getenv('GITHUB_SHA','local')),
            'checkout_sha':os.getenv('GITHUB_SHA','local'), 'claim_scope':'task-domain supplied to router; outcome-trained softmax over frozen affine specialists; NOT transformer router',
            'initial_mse':before,'calibrated_mse':after,'router_probabilities':weights,'checks':checks,
            'status':'PASS' if all(checks.values()) else 'FAIL'}

def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=23)
    args=p.parse_args()
    r=experiment(args.seed)
    print(json.dumps(r,sort_keys=True,indent=2))
    if r['status'] != 'PASS':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
