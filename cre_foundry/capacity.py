"""Blind induction, admission and reuse of a derived resource measurement."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cre_foundry.investigation import SENSORS, measure, require
from cre_foundry.lab_machine import Machine

# Applicable resources, machine, demand, supplied metric. Only demand and
# observations are exposed to the worker, along with two solved examples.
BOTH = ("cpu", "ram_mib")
CPU, RAM = BOTH[:1], BOTH[1:]
PANELS = {
    "gamma": [
        (CPU, (3, 64), (2, 80), "ram_mib"),
        (BOTH, (4, 96), (1, 64), None),
        (RAM, (1, 192), (2, 80), None),
        (BOTH, (1, 256), (2, 64), None),
        (BOTH, (3, 256), (2, 48), "ram_mib"),
    ],
    "delta": [
        (BOTH, (2, 64), (1, 96), "ram_mib"),
        (RAM, (3, 256), (1, 48), "cpu"),
        (BOTH, (4, 192), (2, 80), None),
        (CPU, (1, 128), (2, 48), None),
        (BOTH, (3, 128), (1, 64), "cpu"),
    ],
}
TRANSFER = {"gamma": ((4, 128), (1, 48)), "delta": ((2, 256), (1, 80))}


def allocation(keys, host, unit):
    """Evaluator only. Count complete allocations by consuming actual resources."""
    left = host.copy()
    count = 0
    while all(left[k] >= unit[k] for k in keys):
        for k in keys:
            left[k] -= unit[k]
        count += 1
    return count


def examples(keys):
    unit = dict(cpu=2, ram_mib=32)
    rows = []
    for cpu, ram in ((5, 240), (15, 80)):
        host = dict(cpu=cpu, ram_mib=ram)
        rows.append(dict(**host, unit_cpu=2, unit_ram_mib=32,
                         capacity=allocation(keys, host, unit)))
    return rows


def ask(rows, demand, evidence):
    packet = dict(examples=rows, unit_cpu=demand["cpu"],
                  unit_ram_mib=demand["ram_mib"], evidence=evidence)
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("capacity_actor.py"), Path(work) / "actor.py")
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "actor.py"],
                                cwd=work, env={}, check=True, timeout=5,
                                input=json.dumps(packet, allow_nan=False).encode(),
                                capture_output=True)
        require(len(result.stdout) <= 2048 and not result.stderr, "worker protocol")
        return json.loads(result.stdout)


def admit(program, rows):
    """Only whole-unit operations can be reused. No strings are executed."""
    if program == ["min", "floor", "floor"]:
        keys = BOTH
    elif program == ["cpu", "floor"]:
        keys = CPU
    elif program == ["ram_mib", "floor"]:
        keys = RAM
    else:
        raise ValueError("outside whole-unit language")
    possible = {CPU, RAM, BOTH}
    for row in rows:
        unit = dict(cpu=row["unit_cpu"], ram_mib=row["unit_ram_mib"])
        possible = {k for k in possible if allocation(k, row, unit) == row["capacity"]}
    require(possible == {keys}, "unverified or ambiguous whole-unit calculation")
    return keys


def read(key, query):
    result = measure(SENSORS[key], query)
    require(result["valid"], "missing or malformed measurement")
    return result


def discover(rows, unit, evidence, query):
    requests = []
    for _ in range(3):
        msg = ask(rows, unit, evidence)
        if "request" not in msg:
            require(set(msg) == {"program", "capacity", "explanation"}
                    and type(msg["capacity"]) is int and type(msg["explanation"]) is str,
                    "invalid finding")
            admit(msg["program"], rows)
            return msg, requests
        p = msg["request"]
        require(set(msg) == {"request"} and p in SENSORS.values() and len(evidence) < 2
                and all(p["metric"] != r["metric"] for r in evidence), "invalid request")
        evidence.append(read(p["metric"], query))
        requests.append(p["metric"])
    raise ValueError("no decision")


def verify(keys, host, unit, evidence, prior, msg, requests):
    require(admit(msg["program"], examples(keys)) == keys, "wrong measurement")
    require(len(evidence) == len(requests) + prior
            and [r["metric"] for r in evidence[prior:]] == requests, "unpriced read")
    seen = {}
    for i, row in enumerate(evidence):
        k = row["metric"]
        require(k not in seen and row["valid"] is True and type(row["value"]) is int
                and row["value"] == host[k], "bad observation")
        if i >= prior:
            require(k in keys and all(seen[x] >= unit[x] for x in keys if x in seen),
                    "unnecessary measurement")
        seen[k] = row["value"]
    require(all(k in seen for k in keys) or any(seen[k] < unit[k] for k in keys if k in seen),
            "unsupported conclusion")
    count = allocation(keys, host, unit)
    require(type(msg["capacity"]) is int and msg["capacity"] == count, "capacity disagreement")
    facts = [f"{k} gives floor({host[k]}/{unit[k]}) = {allocation((k,), host, unit)}"
             for k in keys if k in seen]
    label = "min" if len(keys) == 2 else keys[0]
    require(msg["explanation"] == ". ".join(facts) + f". The {label} rule gives capacity {count}.",
            "explanation mismatch")


def transfer(program, rows, unit, query):
    """Reuse the admitted recipe on a new process without calling the learner."""
    keys = admit(program, rows)
    measurements, values = {}, []
    for key in keys:
        measurements[key] = read(key, query)["value"]
        values.append(measurements[key] // unit[key])
        if values[-1] == 0:
            break
    return dict(program=program, evidence=measurements, capacity=min(values))


def negatives():
    rows = examples(BOTH)
    unit = dict(cpu=1, ram_mib=64)
    cases = {"ambiguous": (rows[:1], []),
             "contradictory": (rows + [dict(rows[0], capacity=99)], []),
             "invalid": (rows, [dict(metric="cpu", valid=False, value=2)])}
    controls = {}
    for name, (examples_in, prior) in cases.items():
        msg = ask(examples_in, unit, prior)
        require(set(msg) == {"program", "capacity", "explanation"}
                and msg["program"] is None and msg["capacity"] is None,
                "unsupported inference")
        controls[name] = msg["explanation"]
    return controls


def run(panel, factory=Machine):
    learned = {}
    trials = []
    for keys, (cpu, ram), demand, supplied in PANELS[panel]:
        rows, unit = examples(keys), dict(zip(BOTH, demand))
        with factory(cpu, ram) as m:
            evidence = [read(supplied, m.query)] if supplied else []
            prior = len(evidence)
            msg, requests = discover(rows, unit, evidence, m.query)
            host = m.witness()
            require(host == dict(cpu=cpu, ram_mib=ram), "fixture mismatch")
            verify(keys, host, unit, evidence, prior, msg, requests)
            first = learned.setdefault(keys, msg["program"])
            require(first == msg["program"], "unstable recipe")
        require(m.retired, "incomplete retirement")
        trials.append(dict(rule=keys, goal=unit, host=host, requests=requests, prior=prior,
                           evidence=evidence, finding=msg, qemu=m.version, retired=m.retired))
    require(set(learned) == {CPU, RAM, BOTH}, "missing recipe")
    (cpu, ram), demand = TRANSFER[panel]
    unit = dict(zip(BOTH, demand))
    with factory(cpu, ram) as m:
        results = []
        for keys in (CPU, RAM, BOTH):
            results.append(transfer(learned[keys], examples(keys), unit, m.query))
        host = m.witness()
        require(host == dict(cpu=cpu, ram_mib=ram), "replay host mismatch")
        for keys, out in zip((CPU, RAM, BOTH), results, strict=True):
            require(out["evidence"] == {k: host[k] for k in keys}
                    and out["capacity"] == allocation(keys, host, unit), "transfer failure")
        cpu_slots, ram_slots, combined = [r["capacity"] for r in results]
        require((cpu_slots > ram_slots if panel == "gamma" else cpu_slots < ram_slots)
                and combined == min(cpu_slots, ram_slots), "nondiscriminating reuse control")
    require(m.retired, "replay retirement")
    return dict(schema="derived.v1", panel=panel, trials=trials, controls=negatives(),
                reuse=dict(host=host, goal=unit, results=results, retired=m.retired, qemu=m.version),
                sources={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                         for name in ("capacity_actor.py", "capacity.py", "investigation.py",
                                      "lab_machine.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PANELS)
    print(json.dumps(run(parser.parse_args().panel), sort_keys=True, separators=(",", ":")))
