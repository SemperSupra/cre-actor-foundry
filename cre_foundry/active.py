"""One diagnostic question, then at most two resource observations."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cre_foundry import capacity
from cre_foundry.active_cases import cases, solve
from cre_foundry.investigation import SENSORS, measure, require


def ask(packet):
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("active_actor.py"), Path(work) / "actor.py")
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "actor.py"],
                                cwd=work, env={}, check=True, timeout=5,
                                input=json.dumps(packet, allow_nan=False).encode(),
                                capture_output=True)
        require(len(result.stdout) <= 2048 and not result.stderr, "worker protocol")
        return json.loads(result.stdout)


def interview(row, prior, query, actor=ask):
    examples = capacity.examples(capacity.BOTH)
    menu = row["menu"]
    evidence = list(prior)
    selected, answer = None, None
    requests = []
    for _ in range(4):
        packet = dict(examples=examples, menu=menu, evidence=evidence,
                      unit_cpu=row["unit_cpu"], unit_ram_mib=row["unit_ram_mib"])
        msg = actor(packet)
        require(type(msg) is dict, "malformed response")
        if set(msg) == {"example"}:
            idx = msg["example"]
            require(selected is None and not requests and type(idx) is int
                    and 0 <= idx < len(menu), "example budget")
            selected = menu[idx]
            require(len({solve(selected, r) for r in (0, 8, 16)}) == 3,
                    "question cannot distinguish the alternatives")
            answer = solve(selected, row["reserve_mib"])
            if row["condition"] == "unavailable":
                answer = None
            if row["condition"] == "contradiction":
                answer = 99
            examples = examples + [dict(selected, capacity=answer)]
            menu = []
        elif set(msg) == {"request"}:
            program = msg["request"]
            require(selected is not None and answer in {solve(selected, r) for r in (0, 8, 16)}
                    and program in SENSORS.values() and len(evidence) < 2
                    and all(o["valid"] and o["metric"] != program["metric"] for o in evidence),
                    "unresolved, duplicate or unapproved reading")
            observed = measure(program, query)
            requests.append(program["metric"])
            if row["condition"] == "lost_sensor":
                observed = dict(metric=program["metric"], valid=False, value=None)
            evidence = evidence + [observed]
        else:
            require(set(msg) == {"capacity", "reserve_mib", "explanation"}
                    and type(msg["explanation"]) is str and msg["explanation"].strip(),
                    "malformed explanation")
            return dict(example=selected, answer=answer, requests=requests,
                        evidence=evidence, finding=msg)
    raise ValueError("no decision")


def score(row, host, out):
    msg, observations = out["finding"], out["evidence"]
    kind = row["condition"]
    require(host == {k: row[k] for k in capacity.BOTH}, "fixture disagreement")
    require((out["example"] is None) == (kind == "ambiguous"), "question count")
    for item in observations:
        if item["valid"]:
            require(item["value"] == host[item["metric"]], "host disagreement")
        else:
            require(kind == "lost_sensor" and item["value"] is None, "unexpected missing data")
    if kind not in ("normal", "restored"):
        require(msg["capacity"] is None and msg["reserve_mib"] is None and
                len(out["requests"]) == int(kind == "lost_sensor"), "expected abstention")
        return
    require(len(observations) == 2 and {e["metric"] for e in observations} == set(capacity.BOTH),
            "unsupported determination")
    reserve = row["reserve_mib"]
    expected = solve({**row, **host}, reserve)
    require(type(msg["reserve_mib"]) is int and msg["reserve_mib"] == reserve
            and type(msg["capacity"]) is int and msg["capacity"] == expected,
            "wrong inferred reserve or capacity")
    require(f"Reservation is {reserve} MiB." in msg["explanation"]
            and f"Capacity is {expected}." in msg["explanation"]
            and f"{host['cpu']} vCPUs" in msg["explanation"]
            and f"{host['ram_mib']} MiB leaves {host['ram_mib'] - reserve} MiB" in msg["explanation"],
            "unsupported explanation")


def run(panel, factory=capacity.Machine):
    trials = []
    for row in cases(panel):
        prior = row["prior"]
        with factory(row["cpu"], row["ram_mib"]) as machine:
            supplied = [capacity.read(prior, machine.query)] if prior else []
            out = interview(row, supplied, machine.query)
            host = machine.witness()
            score(row, host, out)
            demand = dict(cpu=row["unit_cpu"], ram_mib=row["unit_ram_mib"])
            baseline = None
            if row["condition"] in ("normal", "restored"):
                # Give the frozen control the same host observations and two
                # initial solved examples. It has no question channel.
                old = capacity.ask(capacity.examples(capacity.BOTH), demand, out["evidence"])
                require(old["program"] == ["min", "floor", "floor"]
                        and old["capacity"] == solve(row, 0), "unexpected baseline")
                baseline = old["capacity"]
        require(machine.retired, "incomplete retirement")
        trials.append(dict(condition=row["condition"], host=host, unit=demand, prior=prior,
                           expected_reserve=row["reserve_mib"], baseline=baseline, **out,
                           retired=machine.retired, qemu=machine.version))
    first, restored = trials[0], trials[4]
    require(restored["condition"] == "restored" and first["unit"] == restored["unit"]
            and first["host"]["cpu"] == restored["host"]["cpu"]
            and first["expected_reserve"] == restored["expected_reserve"]
            and first["finding"]["capacity"] < restored["finding"]["capacity"],
            "restoration mismatch")
    answered = [r for r in trials if r["baseline"] is not None]
    counts = dict(supported=len(answered), unknown=len(trials)-len(answered),
                  baseline_errors=sum(t["baseline"] != t["finding"]["capacity"] for t in answered),
                  questions=sum(t["example"] is not None for t in trials),
                  supplied=sum(t["prior"] is not None for t in trials),
                  readings=sum(len(t["requests"]) for t in trials))
    return dict(schema="active.v1", panel=panel, trials=trials, counts=counts,
                sources={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                         for name in ("active_actor.py", "active.py", "active_cases.py",
                                      "capacity_actor.py", "lab_machine.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=("epsilon", "zeta"))
    print(json.dumps(run(parser.parse_args().panel), sort_keys=True, separators=(",", ":")))
