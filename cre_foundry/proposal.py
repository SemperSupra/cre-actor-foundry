"""Learn a small sensor and smoke test for withheld synthetic VM gaps."""
from __future__ import annotations

import hashlib
import json
import math
import operator
import os
import time
from collections import Counter, defaultdict
from itertools import product

from cre_foundry.oracle import Event, execute


# Finite instruction set. No expressions, jumps, host access or mutable actions.
STREAMS = ("register-write r0", "memory-write 16", "port-write 1")
PREDICATES = {"gt": operator.gt, "lt": operator.lt, "eq": operator.eq}
FIELDS = ("pc", "after", "prior")


def observe(source, events):
    """Interpret exactly three instructions against a bounded synthetic trace."""
    if type(source) is not str or len(source) > 80 or len(events) > 64:
        raise ValueError("outside interpreter bounds")
    stream, gate, emit = source.split("\n")
    if (stream not in ("select " + s for s in STREAMS)
            or gate not in ("when " + p for p in PREDICATES)
            or emit not in ("emit " + f for f in FIELDS)):
        raise ValueError("unknown instruction")
    _, kind, target = stream.split()
    predicate = PREDICATES[gate[5:]]
    prior = None
    output = []
    for event in events:
        if (event.kind, event.target) != (kind, target):
            continue
        if prior is not None and predicate(event.after, prior):
            output.append({"pc": event.pc, "prior": prior, "after": event.after}[emit[5:]])
        prior = event.after
    return tuple(output)


def training_rows(split):
    """Balanced factorial with one third of the 27 compositions excluded."""
    for i, j, k in product(range(3), repeat=3):
        if (i + j + k) % 3 == split:
            continue
        gap = (("accumulator", "cell", "indicator")[i],
               ("rises", "falls", "holds")[j],
               ("positions", "results", "origins")[k])
        before, after = ((4, 9), (8, 3), (6, 6))[j]
        expected = (37, after, before)[k]
        yield gap, ("select " + STREAMS[i], "when " + ("gt", "lt", "eq")[j],
                    "emit " + FIELDS[k], STREAMS[i], (before, after, expected))


class Proposer:
    """Five categorical naive Bayes heads with Laplace smoothing."""

    def __init__(self, rows):
        self.vocab = [set() for _ in range(3)]
        self.heads = [defaultdict(Counter) for _ in range(5)]
        for words, labels in rows:
            for vocab, word in zip(self.vocab, words, strict=True):
                vocab.add(word)
            for head, label in zip(self.heads, labels, strict=True):
                head[label].update(enumerate(words))

    def propose(self, gap):
        words = gap.split()
        if len(words) != 3 or any(w not in v for w, v in zip(words, self.vocab)):
            raise ValueError("outside request grammar")
        # Uniform prior over distinct labels. Two different requests can
        # share a test vector, so normalize by actual support for each label.
        def likelihood(counts):
            support = counts.total() // len(words)
            return math.prod((1 + counts[i, word]) / (support + len(self.vocab[i]))
                             for i, word in enumerate(words))

        def predict(head):
            scores = {label: likelihood(counts) for label, counts in head.items()}
            best = max(scores.values())
            winners = [label for label, score in scores.items() if math.isclose(score, best)]
            if len(winners) != 1:
                raise ValueError("ambiguous request")
            return winners[0]

        select, when, emit, stream, check = map(predict, self.heads)
        return "\n".join((select, when, emit)), (stream, check)


def smoke(source, check):
    """A model-supplied test is useful for consistency but cannot qualify itself."""
    stream, (before, after, expected) = check
    kind, target = stream.split()
    events = (Event(36, kind, target, None, before), Event(37, kind, target, None, after))
    return observe(source, events) == (expected,)


def vm_traces(histories):
    """Same terminal values and write counts, different transition histories."""
    for values in histories:
        program = []
        for v in values:
            program.extend((("set", "r0", v), ("set", "r1", v + 10),
                            ("store", "r1", 16), ("set", "r2", v + 20),
                            ("emit", "r2", 1), ("set", "r3", 42),
                            ("store", "r3", 32), ("emit", "r3", 2)))
        yield execute(tuple(program))


# Hand-derived for the two programs above, independent of fit, interpreter
# and generated tests. Each row is an entire unseen request, not a row shuffle.
EXPLORATORY = {
    "accumulator rises positions": ((8, 32), (24,)),
    "accumulator falls origins": ((7,), (2, 8)),
    "accumulator holds results": ((7,), (2,)),
    "cell rises origins": ((12, 13), (11,)),
    "cell falls results": ((13,), (11, 16)),
    "cell holds positions": ((18,), (10,)),
    "indicator rises results": ((27, 26), (28,)),
    "indicator falls positions": ((28,), (20, 36)),
    "indicator holds origins": ((27,), (22,)),
}


CONFIRMATION = {
    "accumulator rises results": ((9,), (6, 5)),
    "accumulator falls positions": ((8, 32), (16,)),
    "accumulator holds origins": ((1,), (2,)),
    "cell rises positions": ((26,), (10, 34)),
    "cell falls origins": ((13, 19), (16,)),
    "cell holds results": ((11,), (12,)),
    "indicator rises origins": ((21,), (23, 22)),
    "indicator falls results": ((21, 25), (22,)),
    "indicator holds positions": ((20,), (28,)),
}


def refuses(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    return False


def evaluate(split, histories, witnesses):
    rows = list(training_rows(split))
    model = Proposer(rows)
    traces = tuple(vm_traces(histories))
    # Mislabel both sensor AND smoke test so the latter cannot detect the error.
    shifted = {s: STREAMS[(i + 1) % 3] for i, s in enumerate(STREAMS)}
    faulty = Proposer((words, ("select " + shifted[s], gate, emit, shifted[s], check))
                      for words, (_, gate, emit, s, check) in rows)
    results = {}
    for gap, witness in witnesses.items():
        source, check = model.propose(gap)
        wrong, wrong_check = faulty.propose(gap)
        outcomes = tuple(observe(source, trace) for trace in traces)
        results[gap] = {
            "source": source, "generated_check": check, "outputs": outcomes,
            "smoke": smoke(source, check),
            "witness": outcomes == witness,
            "misroute_passed_smoke": smoke(wrong, wrong_check),
            "misroute_detected": tuple(observe(wrong, t) for t in traces) != witness,
        }
    denied = ("accumulator write positions", "indicator rises results extra",
              "unknown falls results", "cell rises", "positions holds cell")
    refused = sum(refuses(model.propose, request) for request in denied)
    source = next(iter(results.values()))["source"]

    def summary(trace):
        return (Counter((e.kind, e.target) for e in trace),
                {(e.kind, e.target): e.after for e in trace})

    checks = {
        "withheld": len(rows) == 18 and len(witnesses) == 9
                    and not set(witnesses).intersection(" ".join(w) for w, _ in rows),
        "gap_exists": summary(traces[0]) == summary(traces[1])
                      and all(a != b for a, b in witnesses.values()),
        "malformed_refused": refused == len(denied),
        "extra_instruction_refused": refuses(observe, source + "\nwrite", traces[0]),
        "oversize_refused": refuses(observe, source, traces[0] * 2),
        **{key: all(r[key] for r in results.values())
           for key in ("smoke", "witness", "misroute_passed_smoke", "misroute_detected")},
    }
    return {
        "split": split, "histories": histories, "train_rows": len(rows),
        "train_sha256": hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
        "heldout_correct": sum(r["witness"] for r in results.values()),
        "heldout_total": len(results), "refusals": refused, "invalid_total": len(denied),
        "results": results, "checks": checks, "status": "PASS" if all(checks.values()) else "FAIL",
    }


def experiment():
    start = time.perf_counter()
    exploratory = evaluate(0, ((2, 7, 7, 3, 6), (2, 2, 1, 8, 6)), EXPLORATORY)
    confirmation = evaluate(1, ((3, 1, 1, 9, 5), (3, 6, 2, 2, 5)), CONFIRMATION)
    return {
        "schema": "cre-synthetic-proposal/v1",
        "scope": "deterministic categorical model, finite synthetic VM interpreter",
        "source_sha": os.getenv("SOURCE_HEAD_SHA", os.getenv("GITHUB_SHA", "local")),
        "checkout_sha": os.getenv("GITHUB_SHA", "local"),
        "exploratory": exploratory, "confirmation": confirmation,
        "elapsed_seconds": time.perf_counter() - start,
        "status": "PASS" if exploratory["status"] == confirmation["status"] == "PASS" else "FAIL",
    }


if __name__ == "__main__":
    report = experiment()
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report["status"] == "PASS" else 1)
