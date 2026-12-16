"""Blind, paired reference-loss screen on synthetic streams with shared shifts."""
import argparse
from bisect import bisect_right
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

from cre_foundry.blind import validate
from cre_foundry.compose import fingerprint, host_id
from cre_foundry.hidden_screen import predict
from cre_foundry.observation import Observation
from cre_foundry.precision import ORDER
from cre_foundry.scenarios import Sample, _losses
from cre_foundry.selective import Outcome, grade, setup, summarize

SEEDS = (6211, 6311, 6421, 6521, 6637, 6733, 6841, 6947)
MODES = ("fixed", "boundary")
CASES = ("available", "correlated")
WORKER = Path(__file__).with_name("reference_worker.py")


def schedule(seed, groups):
    index = SEEDS.index(seed)
    rng = random.Random(100 * seed + 5)
    onset = 256 + 32 * rng.randrange(16) + 4 * index + rng.randrange(4)
    examples = [item for group in groups for item in group]
    random.Random(100 * seed + 1).shuffle(examples)
    noise = random.Random(100 * seed + 4)
    samples = []
    for t, ((token, fine), masks) in enumerate(zip(examples, _losses(seed), strict=True)):
        bias = 0. if t < onset else (.025 if index % 2 == 0 else -.025)
        pair = (bias + noise.uniform(-.002, .002), bias + noise.uniform(-.001, .001))
        samples.append(Sample(token, token.cue + bias, fine + bias, masks["mixed"], pair))
    return onset, samples


@dataclass(frozen=True)
class Result:
    slot: int | None
    cue: float
    reason: str
    fine: int
    lost: int
    reference: bool
    unavailable: bool


def run_actor(mode, cuts, samples, case):
    if mode not in MODES or case not in CASES or len(samples) > 1024:
        raise ValueError("unregistered stream")
    total = 0
    offset = 0.
    tape = hashlib.sha256()
    results = []
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(WORKER, Path(work) / "worker.py")
        with subprocess.Popen([sys.executable, "-I", "-S", "-B", "-u", "worker.py"],
                              cwd=work, env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, encoding="utf-8") as child:
            def send(payload):
                line = json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n"
                tape.update(line.encode())
                child.stdin.write(line)
                child.stdin.flush()

            try:
                send([mode, cuts])
                for i, sample in enumerate(samples):
                    send(sample.cue)
                    attempts = lost = 0
                    ref = unavailable = False
                    while True:
                        raw = child.stdout.readline(256)
                        if not raw.endswith("\n"):
                            raise ValueError("worker response truncated")
                        msg = json.loads(raw)
                        if msg == "reference":
                            if ref or (i % 32 == 0 and attempts) or (i % 32 and
                                    (mode != "boundary" or attempts == lost)):
                                raise ValueError("unauthorized reference")
                            ref = True
                            total += 2
                            unavailable = case == "correlated" and (
                                sample.lost[0] or (i > 0 and samples[i-1].lost[0]))
                            if unavailable:
                                send(None)
                            else:
                                pair = [Observation(x, 4*i+j)() for j, x in enumerate(sample.reference)]
                                offset = pair[0]
                                send(pair)
                        elif msg == "read":
                            if unavailable or attempts >= 2 or attempts != lost:
                                raise ValueError("unauthorized reading")
                            total += 1
                            missing = sample.lost[attempts]
                            send(None if missing else Observation(sample.fine, 4*i+2+attempts)())
                            attempts += 1
                            lost += missing
                        else:
                            if isinstance(msg, list) and len(msg) == 3 and msg[2] in ("budget", "no_reference"):
                                slot, cue, _ = validate([msg[0], msg[1], "invalid"])
                                reason = msg[2]
                            else:
                                slot, cue, reason = validate(msg)
                            if (cue != sample.cue - offset or (i % 32 == 0 and not ref)
                                    or (reason == "no_reference") != unavailable
                                    or (attempts == 2 and lost == 2) != (reason == "missing")
                                    or (slot is not None and attempts and attempts == lost)):
                                raise ValueError("decision conflicts with charged observations")
                            results.append(Result(slot, cue, reason, attempts, lost, ref, unavailable))
                            break
                        if total > 512:
                            raise ValueError("budget exceeded")
                child.stdin.close()
                if child.wait(timeout=5) or child.stdout.read():
                    raise ValueError("unexpected worker exit")
            finally:
                if child.poll() is None:
                    child.kill()
    return results, tape.hexdigest()


def evaluate(mode, cuts, samples, case, onset, net, coarse, warm, solo):
    results, tape = run_actor(mode, cuts, samples, case)
    groups = [[] for _ in range(4)]
    outcomes = [[] for _ in groups]
    fallback = [[] for _ in groups]
    wrong, valid = [], []
    fine_offset = 0.
    for i, (s, r) in enumerate(zip(samples, results, strict=True)):
        if r.reference and not r.unavailable:
            valid.append(i)
            fine_offset = s.reference[1]
        token = s.token
        region = token.region
        groups[region].append((token, r))
        slot = ORDER[bisect_right(coarse, s.cue)]
        fallback[region].append(Outcome(predict(net, token.x, s.cue, slot), slot))
        if r.slot is None:
            shadow = ORDER[bisect_right(cuts, s.fine - fine_offset)] if r.reason == "ambiguous" else None
            outcomes[region].append(Outcome(None, None, shadow, r.reason))
        else:
            outcomes[region].append(Outcome(predict(net, token.x, r.cue, r.slot), r.slot))
            if r.slot != region:
                wrong.append(i)

    rows = []
    for group, answers, base in zip(groups, outcomes, fallback, strict=True):
        fine = sum(r.fine for _, r in group)
        refs = 2 * sum(r.reference for _, r in group)
        row = summarize(answers, group, base, fine + refs)
        counts = {k: sum(r.reason == k for _, r in group)
                  for k in ("invalid", "ambiguous", "missing", "no_reference", "budget")}
        if row["n"] != 256 or sum(counts.values()) != row["refused"]:
            raise ValueError("incomplete accounting")
        row.update(fine=fine, references=refs, lost_fine=sum(r.lost for _, r in group),
                   retries=sum(r.fine == 2 for _, r in group), **counts)
        rows.append(row)
    refresh = next((t for t in valid if t >= onset), None)
    split = len(samples) if refresh is None else refresh
    return dict(rows=rows, observation_sha256=tape, decision_sha256=fingerprint(
                [asdict(r) for r in results]), wrong_ticks=wrong, refresh=refresh,
                before_step=sum(t < onset for t in wrong),
                lag_errors=sum(onset <= t < split for t in wrong),
                after_refresh=sum(t >= split for t in wrong), **grade(rows, warm, solo))


def trials(seed):
    host, original, net, groups, coarse, cuts, warm, solo, data, disjoint = setup(seed, 256)
    onset, samples = schedule(seed, groups)
    schedule_hash = fingerprint([asdict(s) for s in samples])
    for case in CASES:
        arms = {m: evaluate(m, cuts, samples, case, onset, net, coarse, warm, solo) for m in MODES}
        if not disjoint or host_id(host) != original:
            raise ValueError("unfrozen host or duplicate example")
        yield dict(schema="reference/v1", seed=seed, case=case, onset=onset, arms=arms,
                   host=original, samples=data, schedule=schedule_hash, warm=warm, standalone=solo[2:],
                   worker=hashlib.sha256(WORKER.read_bytes()).hexdigest(), cuts=cuts)


def run(output=None):
    records = [rec for seed in SEEDS for rec in trials(seed)]
    raw = "".join(json.dumps(r, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
                  for r in records).encode()
    if output is not None:
        output.write_bytes(raw)
    totals = {}
    for case in CASES:
        totals[case] = {}
        for mode in MODES:
            arms = [r["arms"][mode] for r in records if r["case"] == case]
            rows = [row for a in arms for row in a["rows"]]
            totals[case][mode] = dict(
                passed=sum(a["selective"] for a in arms),
                worst_coverage=min(a["min_coverage"] for a in arms),
                peak_reads=max(sum(x["reads"] for x in a["rows"]) for a in arms),
                **{k: sum(a[k] for a in arms) for k in ("before_step", "lag_errors", "after_refresh")},
                **{k: sum(r[k] for r in rows) for k in ("wrong", "refused", "budget", "no_reference",
                                                        "references", "lost_fine", "reads")})
    return dict(seeds=SEEDS, totals=totals, sha256=hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="retain complete deterministic JSONL records")
    print(json.dumps(run(parser.parse_args().output), sort_keys=True, allow_nan=False))
