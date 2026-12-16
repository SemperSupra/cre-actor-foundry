"""Learn an observation from public fixtures and validate a bounded data program."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

MIB = 1 << 20


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def ask(packet):
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("field_actor.py"), Path(work) / "worker.py")
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "worker.py"],
                                input=json.dumps(packet, allow_nan=False).encode(), cwd=work,
                                env={}, capture_output=True, timeout=5, check=True)
        require(not result.stderr and len(result.stdout) < 2048, "worker protocol")
        return json.loads(result.stdout)


def sample(size, ro):
    return {"query-status": {"running": False},
            "query-memory-size-summary": {"base-memory": 128*MIB},
            "query-block": {"removable": False, "inserted": {
                "ro": ro, "image": {"virtual-size": size*MIB, "actual-size": 0}}}}


def examples():
    return [dict(observations=sample(n, ro), answer=dict(bytes=n*MIB, readonly=ro))
            for n, ro in [(5, True), (7, False), (9, False), (5, False)]]


def project(recipe, observations):
    require(type(recipe) is dict and set(recipe) == {"bytes", "readonly"}, "schema")
    result = {}
    for k, kind in (("bytes", int), ("readonly", bool)):
        path = recipe[k]
        require(type(path) is list and 2 <= len(path) <= 5 and path[0] == "query-block"
                and all(type(p) is str and p and len(p) <= 60 for p in path), "path")
        value = observations
        for segment in path:
            if type(value) is not dict or segment not in value:
                return None
            value = value[segment]
        if type(value) is not kind:
            return None
        result[k] = value
    return result


def admit(recipe):
    for size, ro in [(11, False), (13, True), (11, True)]:
        observation = sample(size, ro)
        device = observation["query-block"]
        device["removable"] = not ro
        device["inserted"]["image"]["actual-size"] = 512
        require(project(recipe, observation) == {"bytes": size*MIB, "readonly": ro},
                "witness disagreement")
    return recipe


def learn():
    return admit(ask({"examples": examples()})["program"])


def exercise(panel):
    recipe = learn()
    if panel == "D":
        ambiguous = examples()
        for row in ambiguous:
            row["observations"]["other"] = row["answer"].copy()
        require(ask({"examples": ambiguous})["program"] is None, "ambiguous path")
        renamed = examples()
        for row in renamed:
            view = row["observations"]["query-block"]["inserted"]
            view["extent"] = view["image"].pop("virtual-size")
            view["flag"] = view.pop("ro")
        alternative = ask({"examples": renamed})["program"]
        require(alternative != recipe and all(project(alternative, row["observations"])
                                              == row["answer"] for row in renamed), "renaming")
        return dict(panel=panel, recipe=recipe, changed=alternative, ambiguous="unknown")
    require(panel == "H", "panel")
    # Persist a data-only recipe for a second interpreter. No induction on replay.
    blob = json.dumps(recipe, sort_keys=True)
    identity = digest(recipe)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "projection.json"
        path.write_text(blob)
        completed = subprocess.run([sys.executable, "-I", "-B", "-S", __file__, str(path), identity],
                                   check=True, capture_output=True, timeout=5, env={})
        held_out = json.loads(completed.stdout)
        require(held_out == [{"bytes": n*MIB, "readonly": ro}
                             for n, ro in [(21, True), (23, False)]], "fresh process")
        modified = deepcopy(recipe)
        modified["bytes"][-1] = "actual-size"
        path.write_text(json.dumps(modified))
        failure = subprocess.run([sys.executable, "-I", "-B", "-S", __file__, str(path), identity],
                                 capture_output=True, timeout=5, env={})
        require(failure.returncode != 0 and b"identity mismatch" in failure.stderr, "identity")
    return dict(panel=panel, program=recipe, sha256=identity, replay=held_out, changed="rejected")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        data = json.loads(Path(sys.argv[1]).read_text())
        require(digest(data) == sys.argv[2], "identity mismatch")
        print(json.dumps([project(admit(data), sample(n, ro)) for n, ro in [(21, True), (23, False)]]))
    else:
        print(json.dumps(exercise(sys.argv[1]), sort_keys=True))
