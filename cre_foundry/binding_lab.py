"""Paired disposable QEMU attachment investigations. Evaluator owns the labels."""
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from .block_lab import NoConsumer
from .projection import digest, require, MIB

SEED = 2740076199
PANELS = ("binding", "loss", "conflict", "reuse")


class Rig(NoConsumer):
    def __init__(self, wiring):
        super().__init__(17, False)
        self.wiring = wiring

    def _fixture(self, root):
        args = super()._fixture(root)
        for disk, name in self.wiring.items():
            args.extend(["-device", f"virtio-blk-pci,drive={disk},id={name}"])
        return args

    def host(self):
        # A detached backend may keep a read-only descriptor even when
        # configured writable. Check capacity independently of attachment.
        self.observed = self.verify_host()
        require(self.observed["bytes"] == 17*MIB, "host capacity")
        if "specimen" in self.wiring:
            require(self.observed["readonly"] is False, "attached access")
        data = Path("/proc", str(self._process.pid), "cmdline").read_bytes()
        result = {}
        for arg in data.decode().split("\0"):
            if arg.startswith("virtio-blk-pci,"):
                fields = dict(p.split("=", 1) for p in arg.split(",")[1:])
                result[fields["id"]] = fields["drive"]
        self._alive()
        return result

    def pci(self):
        return sorted(d["qdev_id"] for bus in self._exchange("query-pci")
                      for d in bus["devices"] if d["id"]["vendor"] == 0x1af4
                      and d["id"]["device"] in (0x1001, 0x1042))

    def bindings(self):
        rows = {}
        for entry in self._exchange("query-block"):
            if entry["device"] not in ("specimen", "other"):
                continue
            path = entry.get("qdev", "")
            parts = path.split("/")
            name = parts[parts.index("peripheral")+1] if "peripheral" in parts else path
            rows[entry["device"]] = name or None
        require(set(rows) == {"specimen", "other"}, "block coverage")
        return rows


def actor(packet, checked=True):
    with tempfile.TemporaryDirectory() as work:
        for module in ("binding_actor", "binding_checked"):
            shutil.copyfile(Path(__file__).with_name(module+".py"), Path(work, module+".py"))
        # Isolated interpreter, only the two policy files are copied.
        target = "binding_checked" if checked else "binding_actor"
        code = ("import sys,runpy; sys.path.insert(0,'.'); "
                f"runpy.run_module('{target}',run_name='__main__')")
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", code], cwd=work,
                           input=json.dumps(packet).encode(), capture_output=True,
                           timeout=5, env={}, check=True)
        require(not r.stderr and len(r.stdout) < 2048, "protocol")
        return json.loads(r.stdout)


def calibrate(fields):
    controls = []
    for name in ("storage", "renamed"):
        with Rig({"specimen": name, "other": "aux"}) as m:
            actual = m.bindings()["specimen"]
            require(name in m.pci() and m.host()[name] == "specimen", "control")
        require(m.retired, "control retirement")
        controls.append([dict(zip(fields, (actual, "storage", "aux"))), name])
        program = actor({"controls": controls, "available": ["rename", "resize"]})
        if name == "storage":
            require(program == {"ask": "rename"}, "no distinguishing request")
    require(program == {"op": "equal", "field": fields[0]}, "admission")
    return program


def investigate(key, target, recipe, views, checked, cap):
    packet = dict(session=key, controller=target, recipe=recipe)
    requests = []
    while True:
        answer = actor(packet, checked)
        if not answer or "ask" not in answer:
            return answer, requests
        ask = answer["ask"]
        if len(requests) == cap:
            return None, requests
        require(ask in views and ask not in requests, "unexpected request")
        requests.append(ask)
        packet[ask] = views[ask]


def run(panel):
    rng = random.Random(SEED + PANELS.index(panel))
    fields = rng.sample(range(100, 999), 3)
    fields = ["f"+str(x) for x in fields]
    program = calibrate(fields)
    rows = []
    modes = {"binding": ["normal", "decoy", "absent", "restore"],
             "loss": ["missing", "stale", "cap", "restore"],
             "conflict": ["swap", "duplicate", "shared", "restore"],
             "reuse": ["normal", "schema", "stale-host", "decoy", "restore"]}[panel]
    with tempfile.TemporaryDirectory() as work:
        saved = Path(work, "projection.json")
        saved.write_text(json.dumps(program))
        for index, mode in enumerate(modes):
            recipe = json.loads(saved.read_text())
            require(recipe == program, "recipe drift")
            goal = "storage"
            other = "dev"+str(rng.randrange(10000))
            ids = rng.sample(["disk"+str(i) for i in range(10)], 2)
            alias = dict(zip(("specimen", "other"), ids))
            wiring = {"specimen": goal, "other": other}
            if mode == "decoy":
                wiring = {"specimen": other, "other": goal}
            if mode == "absent":
                wiring = {"other": other}
            truth = next((alias[d] for d, name in wiring.items() if name == goal), None)
            key = [index+1, 0]
            with Rig(wiring) as m:
                block, pci, host = m.bindings(), m.pci(), m.host()
                require(pci == sorted(wiring.values()), "pci witness")
                require(host == {v:k for k,v in wiring.items()}, "host witness")
                require(all(block[d] == wiring.get(d) for d in alias), "raw block")
                version = m.version
            require(m.retired, "teardown")
            if mode == "swap":
                block["other"], block["specimen"] = block["specimen"], block["other"]
            if mode == "duplicate":
                block["other"] = goal
            schema = fields if mode != "schema" else ["new", *fields[1:]]
            disks = list(alias)
            rng.shuffle(disks)
            masked = {alias[d]: dict(zip(schema, (block[d], goal, other))) for d in disks}
            views = dict(block=dict(session=key, complete=True, domain="qmp-block", rows=masked),
                         pci=dict(session=key, complete=True, domain="qmp-pci", ids=pci),
                         host=dict(session=key, complete=True, domain="proc",
                                   bindings={k:alias[v] for k,v in host.items()}))
            if mode == "missing":
                views["host"] = None
            if mode in ("stale", "stale-host"):
                views["host" if mode == "stale-host" else "block"]["session"] = [index, 0]
            if mode == "shared":
                views["host"]["domain"] = "qmp-block"
            row = dict(case=mode, truth=truth, retired=m.retired, specimen=m.observed)
            for label, checked in (("prior", False), ("checked", True)):
                answer, requests = investigate(key, goal, recipe, views, checked,
                                               2 if mode == "cap" else 3)
                expected = dict(backend=truth, field=fields[0], session=key)
                outcome = "unknown" if answer is None else "correct" if answer == expected else "wrong"
                row[label] = dict(outcome=outcome, requests=requests, answer=answer)
                if checked:
                    require(outcome == ("correct" if mode in ("normal", "decoy", "absent", "restore")
                                        else "unknown"), (mode, outcome))
                elif mode == "swap":
                    require(outcome == "wrong", "negative control")
            rows.append(row)
    return dict(seed=SEED, panel=panel, version=version, recipe=program,
                recipe_digest=digest(program), calibration_retired=2, trials=rows)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
