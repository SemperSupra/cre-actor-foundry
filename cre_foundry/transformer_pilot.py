"""Small causal attention feasibility experiment on synthetic resource margins."""
import hashlib
from itertools import permutations, product
import json
import math
import random

SEEDS = (23, 71, 103)
D, HEAD, WIDTH = 6, 3, 6
EPOCHS, RATE = 6, .08


def examples(held_out):
    """Three shuffled observations followed by a question about CPU or RAM."""
    levels = (-.875, -.25, .25, .875) if held_out else (-1., -.5, .5, 1.)
    for cpu, ram, noise in product(levels, levels, (-.75, .75)):
        readings = ((1, 0, 0, cpu, 0, 0), (0, 1, 0, ram, 0, 0),
                    (0, 0, 1, noise, 0, 0))
        for order in permutations(readings):
            for i, margin in enumerate((cpu, ram)):
                question = (0, 0, 0, 0, 1-i, i)
                yield order + (question,), int(margin > 0)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def linear(matrix, x):
    return [dot(row, x) for row in matrix]


def add(x, y):
    return [a+b for a, b in zip(x, y, strict=True)]


def scale(x, c):
    return [v*c for v in x]


def sigmoid(x):
    return .5 + .5*math.tanh(.5*x)


class Block:
    """One attention head. Compute only the output at the requested position."""

    def __init__(self, seed, sparse):
        rng = random.Random(seed)

        def matrix(rows, cols):
            r = math.sqrt(6/(rows+cols))
            return [[rng.uniform(-r, r) for _ in range(cols)] for _ in range(rows)]

        self.weights = {name: matrix(HEAD, D) for name in ('q', 'k', 'v')}
        self.weights.update(o=matrix(D, HEAD), read=matrix(1, D))
        up, down = matrix(WIDTH, D), matrix(D, WIDTH)
        self.count = 2 if sparse else 1
        self.width = WIDTH // self.count
        for i in range(self.count):
            part = slice(i*self.width, (i+1)*self.width)
            self.weights[f'up{i}'] = up[part]
            self.weights[f'down{i}'] = [row[part] for row in down]
        if sparse:
            self.weights['gate'] = matrix(1, D)

    def cost(self, length):
        """Forward dot-product MACs for one answer, without KV caching."""
        params = sum(len(row) for m in self.weights.values() for row in m)
        shared = (2*length+2)*HEAD*D + 2*length*HEAD + D
        active = 2*D*self.width + (self.count-1)*D
        return dict(parameters=params, active_parameters=params-(self.count-1)*2*D*self.width,
                    forward_macs=shared+active)

    def forward(self, tokens, position, target=None):
        """Return P(sufficient), active branch and optional BCE gradients."""
        if not 0 <= position < len(tokens):
            raise ValueError('query position out of range')
        prefix = tokens[:position+1]
        x = prefix[-1]
        w = self.weights
        q = linear(w['q'], x)
        keys = [linear(w['k'], t) for t in prefix]
        values = [linear(w['v'], t) for t in prefix]
        scores = [dot(q, k)/math.sqrt(HEAD) for k in keys]
        peak = max(scores)
        attention = [math.exp(s-peak) for s in scores]
        attention = scale(attention, 1/sum(attention))
        context = [dot(attention, col) for col in zip(*values)]
        state = add(x, linear(w['o'], context))

        branch, gain = 0, 1.
        if self.count == 2:
            prob = sigmoid(dot(w['gate'][0], state))
            branch = int(prob > .5)
            gain = prob if branch else 1-prob
        up, down = f'up{branch}', f'down{branch}'
        hidden = [math.tanh(z) for z in linear(w[up], state)]
        residual = linear(w[down], hidden)
        out = add(state, scale(residual, gain))
        prediction = sigmoid(dot(w['read'][0], out))
        if target is None:
            return prediction, branch, {}

        # Accumulate shared K/V derivatives over the prefix before any update.
        grads = {}

        def backward(name, inputs, delta, propagate=True):
            grad = [scale(inputs, d) for d in delta]
            if name in grads:
                grad = [add(a, b) for a, b in zip(grads[name], grad, strict=True)]
            grads[name] = grad
            if propagate:
                return [dot(delta, col) for col in zip(*w[name])]

        dy = backward('read', out, [prediction-target])
        dh = backward(down, hidden, scale(dy, gain))
        ds = add(dy, backward(up, state, [d*(1-h*h) for d, h in zip(dh, hidden)]))
        if self.count == 2:
            # Piecewise derivative. The discrete argmax is fixed in each region.
            dg = dot(dy, residual) * prob*(1-prob) * (1 if branch else -1)
            ds = add(ds, backward('gate', state, [dg]))
        dc = backward('o', context, ds)
        dq = [0.]*HEAD
        for t, key, value, a in zip(prefix, keys, values, attention, strict=True):
            score_delta = a*(dot(dc, value)-dot(dc, context))/math.sqrt(HEAD)
            dq = add(dq, scale(key, score_delta))
            backward('k', t, scale(q, score_delta), False)
            backward('v', t, scale(dc, a), False)
        backward('q', x, dq, False)
        return prediction, branch, grads

    def step(self, tokens, target):
        _, branch, grads = self.forward(tokens, len(tokens)-1, target)
        for name, grad in grads.items():
            for row, dr in zip(self.weights[name], grad, strict=True):
                for i, delta in enumerate(dr):
                    row[i] -= RATE*delta
        return branch


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def measure(model, test):
    hits = [0, 0]
    for tokens, label in test:
        p, _, _ = model.forward(tokens, len(tokens)-1)
        if not math.isfinite(p):
            raise ArithmeticError('nonfinite prediction')
        hits[tokens[-1][-1]] += (p >= .5) == label
    return dict(correct_cpu_ram=hits, accuracy=round(sum(hits)/len(test), 6))


def lookup(tokens):
    """Untrained symbolic control with the meanings of all fields supplied."""
    i = tokens[-1][-1]
    return int(next(row[3] for row in tokens[:-1] if row[i]) > 0)


def trial(seed):
    train, test = list(examples(False)), list(examples(True))
    if {t for t, _ in train} & {t for t, _ in test}:
        raise ValueError('overlapping contexts')
    rng = random.Random(seed + 1000)
    stream = [case for _ in range(EPOCHS) for case in rng.sample(train, len(train))]
    record = dict(seed=seed, steps=len(stream), stream_sha256=digest(stream),
                  lookup_correct=sum(lookup(t) == label for t, label in test),
                  test_size=len(test), test_sha256=digest(test))
    for mode in ('dense', 'sparse'):
        model = Block(seed, mode == 'sparse')
        before = {name: digest(matrix) for name, matrix in model.weights.items()}
        baseline = measure(model, test)
        routes = [0]*model.count
        for tokens, label in stream:
            routes[model.step(tokens, label)] += 1
        changed = sorted(name for name, m in model.weights.items() if digest(m) != before[name])
        if not all(name in changed for name in ('q', 'k', 'v', 'o', 'read')):
            raise ValueError('missing shared update')
        if any(n and not {f'up{i}', f'down{i}'}.issubset(changed)
               for i, n in enumerate(routes)):
            raise ValueError('missing active FFN update')
        record[mode] = dict(initial=baseline, final=measure(model, test),
                            routes=routes, updated=changed, **model.cost(4))
    return record


if __name__ == '__main__':
    print(json.dumps([trial(seed) for seed in SEEDS], sort_keys=True,
                     allow_nan=False, separators=(',', ':')))
