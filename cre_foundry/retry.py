"""One retry for explicit missing observations in a synthetic paired panel."""
import json
import os
import random

from cre_foundry.compose import host_id
from cre_foundry.observation import Observation
from cre_foundry.selective import dispatch, grade, setup, summarize

SEEDS = (2609, 2707, 2801, 2903, 3001, 3109, 3203, 3301, 3407, 3511)
ARMS = ("guard", "missing_10", "independent", "persistent")


class MissingReading(OSError):
    """The simulated channel did not supply a sample."""


def missing():
    raise MissingReading()


class Request:
    """One logical request. Only an explicit absence permits the second call."""

    def __init__(self, first, second=None):
        self.first = first
        self.second = second
        self.calls = self.initial_missing = self.recovered = 0

    def __call__(self):
        if self.calls:
            raise ValueError("request already consumed")
        self.calls = 1
        try:
            return self.first()
        except MissingReading:
            self.initial_missing = 1
            if self.second is None:
                raise
            self.calls += 1
            value = self.second()
            self.recovered = 1
            return value


def channel(arm, z, sid, first_lost, second_lost):
    if arm not in ARMS:
        raise ValueError("unknown arm")
    if arm == "guard" or not first_lost:
        return Request(Observation(z, sid))
    if arm == "missing_10":
        return Request(missing)
    if arm == "persistent" or second_lost:
        return Request(missing, missing)
    return Request(missing, Observation(z, sid))


def trial(seed):
    count = 256
    host, original, net, groups, coarse, fine, warm, solo, samples, disjoint = setup(seed, count)
    first, second = random.Random(10*seed+9), random.Random(10*seed+10)
    data = [(first.random() < .10, second.random() < .10) for _ in range(4*count)]
    arms, outcomes = {}, {}
    for arm in ARMS:
        rows, outcomes[arm] = [], []
        for i, group in enumerate(groups):
            replies, baseline, requests = [], [], []
            for j, (t, z) in enumerate(group):
                sid = count*i+j
                req = channel(arm, z, sid, *data[sid])
                requests.append(req)
                replies.append(dispatch("guard", net, t.x, t.cue, coarse, fine, req))
                baseline.append(dispatch("coarse", net, t.x, t.cue, coarse, fine, None))
            row = summarize(replies, group, baseline, sum(r.calls for r in requests))
            row.update(requests=sum(r.calls > 0 for r in requests),
                       initial_missing=sum(r.initial_missing for r in requests),
                       retries=sum(r.calls == 2 for r in requests),
                       recovered=sum(r.recovered for r in requests))
            rows.append(row)
            outcomes[arm].extend(replies)
        arms[arm] = dict(rows=rows, **grade(rows, warm, solo))

    checks = {
        "disjoint": disjoint,
        "host_frozen": host_id(host) == original,
        "persistent_matches_no_retry": outcomes["persistent"] == outcomes["missing_10"],
        "same_requests": len({tuple(r["requests"] for r in a["rows"])
                              for a in arms.values()}) == 1,
        "accounted": all(
            r["reads"] == r["requests"] + r["retries"]
            and r["retries"] == (r["initial_missing"] if k in ("persistent", "independent") else 0)
            and r["initial_missing"] == r["unavailable"] + r["recovered"]
            and r["n"] == r["answered"] + r["refused"]
            and r["refused"] == r["avoided"] + r["withheld"] + r["unavailable"]
            for k, a in arms.items() for r in a["rows"]),
        "recovery": all(
            actual == (expected if lost and again else base)
            for (lost, again), actual, expected, base in zip(
                data, outcomes["independent"], outcomes["missing_10"], outcomes["guard"], strict=True)),
    }
    return dict(schema="retry/v1", seed=seed, n_per_region=count, samples=samples,
                source=os.getenv("SOURCE_HEAD_SHA"), checkout=os.getenv("GITHUB_SHA"),
                host=original, coarse=coarse, fine=fine, warm=warm, standalone=solo[2:],
                arms=arms, checks=checks)


if __name__ == "__main__":
    ok = True
    for seed in SEEDS:
        result = trial(seed)
        print(json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":")), flush=True)
        ok &= all(result["checks"].values())
    raise SystemExit(0 if ok else 1)
