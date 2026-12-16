"""Blind, read-only resource investigations on disposable paused QEMU processes."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cre_foundry.lab_machine import Machine

# Deliberately separate from the actor's program choices.
SENSORS = {
    "cpu": {"query": "query-cpus-fast", "op": "count", "metric": "cpu"},
    "ram_mib": {"query": "query-memory-size-summary", "op": "base-memory-mib",
                "metric": "ram_mib"},
}
PANELS = {
    "alpha": ((2, 128), [(2, 128, None), (1, 128, "ram_mib"), (2, 64, "cpu"),
                        (1, 64, None), (2, 128, None)]),
    "beta": ((3, 192), [(2, 96, "cpu"), (4, 256, "ram_mib"), (4, 96, None),
                       (2, 256, None), (3, 192, None)]),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def measure(program, query):
    """Admit exactly one typed read, with no arbitrary code or arguments."""
    require(type(program) is dict and program in SENSORS.values(), "unapproved sensor")
    value = query(program["query"])
    valid = False
    if program["metric"] == "cpu":
        if type(value) is list and value and all(type(row) is dict for row in value):
            indexes = [row.get("cpu-index") for row in value]
            valid = (all(type(i) is int for i in indexes)
                     and sorted(indexes) == list(range(len(value))))
            value = len(value)
    elif type(value) is dict:
        value = value.get("base-memory")
        valid = type(value) is int and value > 0 and value % (1 << 20) == 0
        if valid:
            value >>= 20
    return dict(metric=program["metric"], valid=valid, value=value if valid else None)


def ask(packet):
    """Fresh process sees only its code and the packet. Trusted code, no OS sandbox."""
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("inquirer.py"), Path(work) / "actor.py")
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "actor.py"],
                                cwd=work, env={}, check=True, timeout=5,
                                input=json.dumps(packet, allow_nan=False).encode(),
                                capture_output=True)
        require(len(result.stdout) <= 2048 and not result.stderr, "worker protocol")
        return json.loads(result.stdout)


def investigate(goal, prior, query, actor=ask):
    evidence = list(prior)
    requests = []
    for _ in range(3):
        msg = actor({"goal": dict(goal), "evidence": [dict(row) for row in evidence]})
        require(type(msg) is dict, "malformed decision")
        if "request" not in msg:
            require(set(msg) == {"verdict", "deficits", "explanation"}
                    and type(msg["explanation"]) is str and msg["explanation"].strip()
                    and type(msg["deficits"]) is dict
                    and all(type(v) is int and v > 0 for v in msg["deficits"].values()),
                    "incomplete finding")
            return dict(prior=len(prior), requests=requests, evidence=evidence, finding=msg)
        p = msg["request"]
        require(set(msg) == {"request"} and len(evidence) < 2 and type(p) is dict
                and all(p.get("metric") != e["metric"] for e in evidence),
                "redundant or excess request")
        evidence.append(measure(p, query))
        requests.append(p)
    raise ValueError("unbounded investigation")


def check(out, goal, witness):
    """Reconstruct deficits only from the host, independently of the QMP parser."""
    rows = out["evidence"]
    require(len(rows) == 2 and all(r["valid"] is True for r in rows)
            and {r["metric"]: r["value"] for r in rows} == witness, "witness disagreement")
    require(len(out["requests"]) == 2 - out["prior"]
            and out["requests"] == [SENSORS[r["metric"]] for r in rows[out["prior"]:]],
            "unaccounted observation")
    expected = {}
    for key in ("cpu", "ram_mib"):
        delta = witness[key] - goal[key]
        if delta < 0:
            expected[key] = -delta
    answer = out["finding"]
    require(answer["verdict"] == ("shortfall" if expected else "satisfied")
            and answer["deficits"] == expected, "incorrect diagnosis")
    require(answer["explanation"] ==
            f"The vCPU count is {witness['cpu']} (minimum {goal['cpu']}). "
            f"Base RAM is {witness['ram_mib']} MiB (minimum {goal['ram_mib']} MiB).",
            "unsupported explanation")


def controls(goal, observed):
    """Inject unusable evidence on the evaluator side, never a case ID."""
    cpu = dict(metric="cpu", valid=True, value=observed["cpu"])
    cases = {"stale": [dict(cpu, valid=False)],
             "missing": [dict(cpu, value=None, valid=False)],
             "contradiction": [cpu, dict(cpu, value=cpu["value"]+1)]}
    answers = {}
    for name, rows in cases.items():
        def forbidden(_):
            raise ValueError("queried after unusable evidence")
        out = investigate(goal, rows, forbidden)
        require(out["finding"]["verdict"] == "unknown"
                and out["finding"]["deficits"] == {} and not out["requests"],
                "unjustified answer")
        answers[name] = out["finding"]["verdict"]
    return answers


def run(panel, factory=Machine):
    (minimum, memory), cases = PANELS[panel]
    goal = dict(cpu=minimum, ram_mib=memory)
    trials = []
    for cpu, ram, supplied in cases:
        with factory(cpu, ram) as m:
            prior = [] if supplied is None else [measure(SENSORS[supplied], m.query)]
            out = investigate(goal, prior, m.query)
            host = m.witness()
            require(host == dict(cpu=cpu, ram_mib=ram), "fixture mismatch")
            check(out, goal, host)
        require(m.retired is True, "missing retirement evidence")
        trials.append(dict(host=host, retired=m.retired, qemu=m.version, **out))
    return dict(schema="investigation.v1", panel=panel, goal=goal, trials=trials,
                controls=controls(goal, trials[-1]["host"]),
                sources={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                         for name in ("inquirer.py", "lab_machine.py", "investigation.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PANELS)
    print(json.dumps(run(parser.parse_args().panel), sort_keys=True, separators=(",", ":")))
