"""Sparse top-1 FFN training on noisy, synthetic two-feature tokens. CPU only."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import platform
import random
import time
from dataclasses import dataclass

RATE = 0.035
EPOCHS = 12
WIDTH = 5


@dataclass(frozen=True)
class Token:
    x: float
    cue: float
    target: float
    region: int  # evaluation and sampling only


def sample(seed, count, regions=(0, 1, 2)):
    """Old outer regions and an inserted middle region. The latent cue is noisy."""
    rng = random.Random(seed)
    tokens = []
    for r in regions:
        for _ in range(count):
            u = rng.uniform(*[(-1, -1/3), (1/3, 1), (-1/3, 1/3)][r])
            x = rng.uniform(-1, 1)
            y = (math.sin(2*x) - .3, .65 - x*x, -.85*x - .25)[r]
            tokens.append(Token(x, u + rng.uniform(-.08, .08), y, r))
    rng.shuffle(tokens)
    return tokens


def expert(seed, width=WIDTH, zero_output=False):
    rng = random.Random(seed)
    # Each unit has two input weights, a bias and an output weight.
    return [[rng.uniform(-.7, .7) for _ in range(3)] +
            [0. if zero_output else rng.uniform(-.5, .5)] for _ in range(width)]


class Network:
    def __init__(self, blocks, gate, base=None):
        if len(blocks) != 1 + len(gate):
            raise ValueError("one reference logit and one row per other expert")
        self.blocks = blocks
        self.gate = gate
        self.base = base  # optional, permanently frozen residual backbone

    def parameters(self, learn_gate=True):
        return 4*sum(map(len, self.blocks)) + (2*len(self.gate) if learn_gate else 0)

    def route(self, cue):
        # Fixing the first logit at zero removes softmax translation redundancy.
        logits = [0.] + [a*cue+b for a, b in self.gate]
        idx = max(range(len(logits)), key=logits.__getitem__)
        probs = [math.exp(z - logits[idx]) for z in logits]
        total = sum(probs)
        return idx, [p/total for p in probs]

    def forward(self, x, cue):
        idx, probs = self.route(cue)
        block = self.blocks[idx]
        h = [math.tanh(w*x + a*cue + b) for w, a, b, _ in block]
        scaled = probs[idx] * sum(v*t for (_, _, _, v), t in zip(block, h))
        y = scaled if self.base is None else scaled + self.base.forward(x, cue)[0]
        return y, idx, probs, h, scaled

    def step(self, x, cue, target, learn_gate=True, rate=RATE):
        """One SGD step for half squared error. Only one FFN gets a gradient."""
        y, idx, probs, h, scaled = self.forward(x, cue)
        error = y - target
        if learn_gate:
            # Piecewise derivative of p_i * f_i, treating argmax as constant.
            # All gate rows can move, even though no other FFN is evaluated.
            for j, row in enumerate(self.gate, start=1):
                change = rate * error * scaled * ((j == idx) - probs[j])
                row[0] -= change * cue
                row[1] -= change
        for row, t in zip(self.blocks[idx], h):
            d = rate * error * probs[idx]
            dh = d * row[3] * (1 - t*t)
            row[0] -= dh*x
            row[1] -= dh*cue
            row[2] -= dh
            row[3] -= d*t
        return idx


def insert(host, seed, operation, init):
    """Fork one common host. Keep gate state for replacement, add a row for expansion."""
    if operation not in ('expand', 'replace') or init not in ('clone', 'random'):
        raise ValueError("unknown intervention")
    model = copy.deepcopy(host)
    block = copy.deepcopy(host.blocks[0]) if init == 'clone' else expert(seed)
    if operation == 'expand':
        model.blocks.append(block)
        # Prior favors a narrow central region, without access to the latent cue.
        model.gate.append([3., .72])
    else:
        model.blocks[1] = block
    return model


def fit(model, data, schedule, epochs=EPOCHS):
    if schedule not in ('frozen', 'delayed', 'live'):
        raise ValueError("unknown router schedule")
    start = time.perf_counter()
    before = copy.deepcopy(model.gate)
    counts = [0]*len(model.blocks)
    gate_steps = 0
    for epoch in range(epochs):
        learn = schedule == 'live' or (schedule == 'delayed' and epoch >= epochs//2)
        for t in data:
            idx = model.step(t.x, t.cue, t.target, learn)
            counts[idx] += 1
        if learn and model.gate:
            gate_steps += len(data)
    elapsed = time.perf_counter() - start
    return dict(seconds=round(elapsed, 6), tokens=sum(counts), route_counts=counts,
                gate_steps=gate_steps, gate_changed=before != model.gate,
                ffn_parameters=model.parameters(False), gate_parameters=2*len(model.gate))


def score(predict, test):
    errors = [[], [], []]
    for t in test:
        e = predict(t.x, t.cue) - t.target
        if not math.isfinite(e):
            raise ArithmeticError("nonfinite prediction")
        errors[t.region].append(e*e)
    def mean(es):
        return round(math.fsum(es)/len(es), 8)
    all_errors = sum(errors, [])
    return dict(mse=mean(all_errors), old=mean(errors[0]+errors[1]), new=mean(errors[2]),
                within_0_1=sum(e <= .01 for e in all_errors))


def evaluate(model, test):
    return score(lambda x, cue: model.forward(x, cue)[0], test)


def measure(model, test):
    start = time.perf_counter()
    result = evaluate(model, test)
    result["evaluation_seconds"] = round(time.perf_counter() - start, 6)
    return result


def controls(model, test):
    """Intervene on a trained copy without changing routing. No additional learning."""
    result = {}
    for mode in ('ablate', 'collision', 'swap'):
        m = copy.deepcopy(model)
        if mode == 'ablate':
            for unit in m.blocks[2]:
                unit[3] = 0.
        elif mode == 'collision':
            m.blocks[1] = copy.deepcopy(m.blocks[2])
        else:
            m.blocks[1], m.blocks[2] = m.blocks[2], m.blocks[1]
        result[mode] = evaluate(m, test)
    return result


def run(seed):
    warm = sample(seed*10+1, 128, (0, 1))
    train = sample(seed*10+2, 128)
    test = sample(seed*10+3, 256)
    host = Network([expert(seed), expert(seed+1)], [[6., 0.]])
    dense = Network([expert(seed, 16)], [])
    pre = {}
    for name, net in [('host', host), ('dense', dense)]:
        pre[name] = {**fit(net, warm, 'live'), **measure(net, test)}

    results = {}
    effects = None
    for op in ('expand', 'replace'):
        for init in ('clone', 'random'):
            for schedule in ('live', 'delayed', 'frozen'):
                model = insert(host, seed+2, op, init)
                initial = [model.route(t.cue)[0] for t in test]
                report = fit(model, train, schedule)
                switches = sum(model.route(t.cue)[0] != i for i, t in zip(initial, test))
                results[f'{op}_{init}_{schedule}'] = {
                    **report, **measure(model, test), 'route_changes': switches}
                if (op, init, schedule) == ('expand', 'random', 'live'):
                    effects = controls(model, test)

    # Same 64 trainable scalars as expanded MoE. Adapter branch adds a routed
    # nonlinear residual to the frozen warm host, increasing inference work.
    adapter = Network([expert(seed+i, zero_output=True) for i in range(3)],
                      copy.deepcopy(host.gate) + [[3., .72]], host)
    for name, net in [('dense', dense), ('adapter', adapter),
                      ('continue_host', copy.deepcopy(host))]:
        results[name] = {**fit(net, train, 'live'), **measure(net, test)}

    # Deterministic lookup tool uses all and only examples seen by learned models.
    memory = warm + train
    def nearest(x, cue):
        return min(memory, key=lambda t: (x-t.x)**2 + (cue-t.cue)**2).target
    start = time.perf_counter()
    lookup = score(nearest, test)
    lookup.update(examples=len(memory), evaluation_seconds=round(time.perf_counter()-start, 6))

    checks = {
        'every_expert_used': all(min(v['route_counts']) > 0 for v in results.values()),
        'equal_update_tokens': all(v['tokens'] == len(train)*EPOCHS for v in results.values()),
        'router_schedule': all(v['gate_changed'] == bool(v['gate_steps']) for v in results.values()),
        'capacity': all(results[k]['ffn_parameters'] + results[k]['gate_parameters'] == 64
                        for k in ('expand_random_live', 'dense', 'adapter')),
        'disjoint': {(t.x, t.cue) for t in test}.isdisjoint((t.x, t.cue) for t in warm + train),
    }
    return dict(schema="sparse-ffn/v1", seed=seed, source=os.getenv('SOURCE_HEAD_SHA'), checkout=os.getenv('GITHUB_SHA'),
                python=platform.python_version(), platform=platform.machine(),
                examples=[len(warm), len(train), len(test)], epochs=EPOCHS, rate=RATE,
                data_sha256=hashlib.sha256(repr((warm, train, test)).encode()).hexdigest(),
                pretrain=pre, results=results, effects=effects, nearest=lookup, checks=checks)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=23)
    receipt = run(parser.parse_args().seed)
    print(json.dumps(receipt, sort_keys=True, allow_nan=False))
    if not all(receipt['checks'].values()):
        raise SystemExit(1)
