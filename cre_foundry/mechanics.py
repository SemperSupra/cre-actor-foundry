"""CPU-only affine expert surrogate; NOT a transformer MoE or learned router."""
from __future__ import annotations
import argparse
import json
import math
import os
import random
from dataclasses import dataclass

DOMAINS = ('baseline', 'sensor', 'actuator')
COEFFICIENTS = {'baseline': (1.5, 0.25), 'sensor': (-0.75, 1.0), 'actuator': (0.5, -1.25)}
RANGES = {'baseline': (-1.0, 1.0), 'sensor': (0.0, 2.0), 'actuator': (-2.0, 0.0)}

@dataclass(frozen=True)
class Example:
    domain: str
    x: float
    y: float

@dataclass(frozen=True)
class Expert:
    slope: float
    intercept: float
    def predict(self, x: float) -> float:
        return self.slope * x + self.intercept

def samples(domain: str, seed: int, n: int = 64) -> tuple[Example, ...]:
    if domain not in COEFFICIENTS:
        raise ValueError(f'unknown domain {domain}')
    rng = random.Random(seed + 997 * DOMAINS.index(domain))
    low, high = RANGES[domain]
    slope, intercept = COEFFICIENTS[domain]
    return tuple(Example(domain, (x := rng.uniform(low, high)), slope*x + intercept) for _ in range(n))

def train_affine(initial: Expert, dataset: tuple[Example, ...], steps: int = 500) -> Expert:
    """Independent full-batch SGD from frozen-host initialization."""
    if not dataset:
        raise ValueError('empty training set')
    slope, intercept = initial.slope, initial.intercept
    for _ in range(steps):
        gw = math.fsum(2*(slope*e.x + intercept-e.y)*e.x for e in dataset)/len(dataset)
        gb = math.fsum(2*(slope*e.x + intercept-e.y) for e in dataset)/len(dataset)
        slope -= .11*gw
        intercept -= .11*gb
    return Expert(slope, intercept)

def mse(dataset: tuple[Example, ...], expert: Expert) -> float:
    return math.fsum((expert.predict(e.x)-e.y)**2 for e in dataset)/len(dataset)

def features(e: Example) -> tuple[float, ...]:
    s = float(e.domain == 'sensor')
    a = float(e.domain == 'actuator')
    return (e.x, 1.0, s*e.x, s, a*e.x, a)

def solve(a: list[list[float]], b: list[float]) -> tuple[float, ...]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda k: abs(m[k][i]))
        if abs(m[pivot][i]) < 1e-10:
            raise ValueError('singular design matrix')
        m[i], m[pivot] = m[pivot], m[i]
        v = m[i][i]
        for j in range(i, n+1):
            m[i][j] /= v
        for k in range(n):
            if k != i:
                c = m[k][i]
                for j in range(i, n+1):
                    m[k][j] -= c*m[i][j]
    return tuple(m[i][-1] for i in range(n))

def dense_control(dataset: tuple[Example, ...]) -> tuple[float, ...]:
    """6-parameter LS control: capacity matched, NOT optimizer/compute matched."""
    x = [features(e) for e in dataset]
    gram = [[math.fsum(r[i]*r[j] for r in x) for j in range(6)] for i in range(6)]
    rhs = [math.fsum(r[i]*e.y for r, e in zip(x, dataset)) for i in range(6)]
    return solve(gram, rhs)

def dense_mse(weights: tuple[float, ...], data: tuple[Example, ...]) -> float:
    return math.fsum((math.fsum(w*v for w,v in zip(weights,features(e)))-e.y)**2 for e in data)/len(data)

def experiment(seed: int = 23) -> dict:
    train = {d: samples(d, seed) for d in DOMAINS}
    test = {d: samples(d, seed+100_000) for d in DOMAINS}
    base = train_affine(Expert(0.0, 0.0), train['baseline'])
    # Both specialists begin from the SAME frozen host, trained in separate calls.
    specialists = {d: train_affine(base, train[d]) for d in DOMAINS[1:]}
    experts = {'baseline': base, **specialists}
    host_mse = {d: mse(test[d],base) for d in DOMAINS}
    solo_mse = {d: mse(test[d],specialists[d]) for d in DOMAINS[1:]}
    combined_mse = {d: mse(test[d],experts[d]) for d in DOMAINS}
    dense = dense_control(tuple(e for d in DOMAINS for e in train[d]))
    dense_test = {d: dense_mse(dense,test[d]) for d in DOMAINS}
    directed = {d: {name: round(mse(test[d],expert), 9) for name, expert in experts.items()} for d in DOMAINS}
    ablated = mse(test['sensor'],base)
    replaced = mse(test['baseline'],specialists['sensor'])
    checks = {
      'host_learned': host_mse['baseline'] < 0.0001,
      'specialists_learned': all(v < 0.0001 for v in solo_mse.values()),
      'composition_retains_tasks': all(v < 0.0001 for v in combined_mse.values()),
      'frozen_host_unchanged': combined_mse['baseline'] == host_mse['baseline'],
      'independent_equivalence': all(combined_mse[d] == solo_mse[d] for d in DOMAINS[1:]),
      'ablation_detected': ablated > .05,
      'replacement_regression_detected': replaced > .05,
      'capacity_matched_dense_control': all(v < .0001 for v in dense_test.values()),
    }
    return {
      'schema': 'cre-mechanism-probe/v1', 'seed': seed,
      'source_sha': os.getenv('SOURCE_HEAD_SHA', os.getenv('GITHUB_SHA','local')),
      'checkout_sha': os.getenv('GITHUB_SHA','local'),
      'claim_scope': 'affine experts; fixed semantic router; not transformer or learned routing',
      'samples': {'train_per_domain':64,'test_per_domain':64,'synthetic':True},
      'parameter_counts': {'three_experts':6,'dense_control':6},
      'host_mse': host_mse, 'solo_mse':solo_mse, 'combined_mse':combined_mse,
      'capacity_matched_dense_mse':dense_test,
      'substitution_mse_directed': directed,
      'negative_controls':{'ablation_sensor_mse':ablated,'overwritten_baseline_mse':replaced},
      'checks': checks, 'status': 'PASS' if all(checks.values()) else 'FAIL',
    }

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--seed',type=int,default=23)
    args = ap.parse_args()
    result=experiment(args.seed)
    print(json.dumps(result,sort_keys=True,indent=2))
    if result['status'] != 'PASS':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
