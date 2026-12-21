"""Disposable live attachment lab. No guest, running CPU or QMP mutations."""
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from .block_lab import NoConsumer
from .projection import digest, require, MIB

SEED = 1169316900
PANELS = {
    "nested": ["clean", "decoy", "ambiguous", "restore"],
    "scsi": ["decoy", "clean", "missing", "restore"],
    "correlation": ["swap", "joint", "all", "restore"],
    "freshness": ["stale", "cap", "lost", "restore"],
}


class Live(NoConsumer):
    def __init__(self, wiring, scsi):
        super().__init__(17, False)
        self.wiring = wiring
        self.scsi = scsi

    def _fixture(self, root):
        args = super()._fixture(root)
        if self.scsi:
            args += ["-device", "virtio-scsi-pci,id=busfront"]
        for disk, identity in self.wiring.items():
            kind = "scsi-hd,bus=busfront.0" if self.scsi else "virtio-blk-pci"
            args += ["-device", f"{kind},drive={disk},id={identity}"]
        return args

    def launch(self, goal):
        meta = self.verify_host()
        require(meta == {"bytes": 17*MIB, "readonly": False}, "host descriptor")
        argv = Path("/proc", str(self._process.pid), "cmdline").read_bytes()
        devices = {}
        for arg in argv.decode().split("\0"):
            if arg.startswith(("virtio-blk-pci,", "scsi-hd,")):
                parts = dict(pair.split("=", 1) for pair in arg.split(",")[1:])
                devices[parts["id"]] = parts["drive"]
        require(len(devices) == 2, "launch inventory")
        return devices[goal]

    def property_read(self, goal):
        # The evaluator, never the actor, constructs this fixed read-only command.
        require(goal == "storage", "unapproved identity")
        path = "/machine/peripheral/storage" + ("" if self.scsi else "/virtio-backend")
        self._seq += 1
        req = {"execute": "qom-get", "arguments": {"path": path, "property": "drive"},
               "id": self._seq}
        self._socket.sendall(json.dumps(req).encode() + b"\n")
        for _ in range(16):
            reply = self._message()
            if "event" in reply:
                continue
            require(reply.get("id") == self._seq and "return" in reply,
                    ("drive property", reply.get("error")))
            return reply["return"]
        raise ValueError("no response")


def worker(packet):
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("live_actor.py"), Path(work, "actor.py"))
        proc = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"],
                              cwd=work, input=json.dumps(packet).encode(), timeout=5,
                              env={}, capture_output=True, check=True)
        require(not proc.stderr and len(proc.stdout) <= 2048, "protocol")
        return json.loads(proc.stdout)


def put(row, path, value):
    for k in path[:-1]:
        row = row.setdefault(k, {})
    row[path[-1]] = value


def get(row, path):
    for key in path:
        row = row[key]
    return row


def schema(rng):
    # Random depths, no semantic field names or fixture paths in actor packets.
    keys = iter(rng.sample(range(10000), 50))
    return [["f"+str(next(keys)) for _ in range(rng.randint(1, 4))] for _ in range(5)]


def masked(raw, paths, aliases, mode, rng):
    devices = {r["device"]: r["qdev"] for r in raw if r["device"] in aliases}
    require(set(devices) == set(aliases), "table incomplete")
    rows = []
    for disk in aliases:
        row = {}
        name = devices[disk]
        if mode in ("swap", "joint", "all"):
            name = devices[next(k for k in aliases if k != disk)]
        fields = [aliases[disk], name, "storage-shadow", "storage" if mode == "ambiguous" else "aux",
                  "17"]
        order = list(range(len(fields)))
        rng.shuffle(order)
        for i in order:
            put(row, paths[i], fields[i])
        rows.append(row)
    rng.shuffle(rows)
    return rows


def admit(plan, table, paths, goal):
    # A separate executor checks the proposed program against the source map.
    require(plan["op"] == "select-segment" and plan["id"] == paths[0]
            and plan["path"] == paths[1], "unadmitted path")
    matched = [get(row, paths[0]) for row in table
               if goal in get(row, paths[1]).split("/")]
    require(matched == [plan["candidate"]], "projection disagreement")


def trial(panel, mode, index, rng, traces):
    ids = rng.sample(["d"+str(i) for i in range(100)], 2)
    aliases = dict(zip(("specimen", "other"), ids))
    target = "other" if mode == "decoy" else "specimen"
    opposite = "specimen" if target == "other" else "other"
    wiring = {target: "storage", opposite: "peer"}
    paths = schema(rng)
    rng.shuffle(ids)
    key = [panel, index + 1, 0]
    packet = dict(goal="storage", ids=ids, session=key, replies={})
    log = []
    evidence = []
    plan = None
    cap = 2 if mode == "cap" else 3
    with Live(wiring, panel == "scsi") as machine:
        machine._alive()
        version = machine.version
        start = machine._seq
        while True:
            machine._alive()
            action = worker(packet)
            machine._alive()
            if not action or "ask" not in action:
                break
            kind = action["ask"]
            require(kind not in packet["replies"] and kind in ("table","launch","property"),
                    "duplicate or unknown request")
            if "plan" in action:
                admit(action["plan"], packet["replies"]["table"]["value"], paths, "storage")
                require(plan is None or plan == action["plan"], "changed proposal")
                plan = action["plan"]
            if len(log) >= cap:
                action = None
                break
            before = machine._seq
            if kind == "table":
                raw = machine._exchange("query-block")
                source = {aliases[r["device"]]: r["qdev"] for r in raw if r["device"] in aliases}
                value = masked(raw, paths, aliases, mode, rng)
            elif kind == "launch":
                disk = machine.launch("storage")
                require(disk == target, "launch mapping")
                source = aliases[disk]
                value = aliases[opposite if mode in ("joint","all") else disk]
            else:
                disk = machine.property_read("storage")
                require(disk == target, ("unexpected QOM binding", disk))
                source = aliases[disk]
                value = aliases[opposite if mode == "all" else disk]
            machine._alive()
            reply = dict(session=key, value=value)
            if mode == "missing" and kind == "launch" or mode == "lost" and kind == "property":
                reply = None
            if mode == "stale" and kind == "property":
                reply["session"] = [panel, index, 0]
            # Keep source, disclosure and request separate for independent replay.
            evidence.append(dict(request=action, source=source, delivered=reply))
            packet["replies"][kind] = reply
            log.append([kind, before-start, machine._seq-start])
        machine._alive()
        traces.append(dict(session=key, goal=packet["goal"], ids=ids,
              fields=paths, evidence=evidence, cap=cap))
        if action:
            require(action["session"] == key and action["plan"] == plan, "answer identity")
        outcome = "unknown" if not action else "correct" if action["backend"] == aliases[target] else "wrong"
    require(machine.retired, "immediate retirement")
    expected = "correct" if mode in ("clean","restore","decoy") else "wrong" if mode == "all" else "unknown"
    require(outcome == expected, (mode, outcome, log))
    return dict(case=mode, session=key, requests=log, proposal=plan, schema=digest(paths),
                truth=aliases[target], answer=action, outcome=outcome, retired=machine.retired,
                version=version)


def run(panel):
    rng = random.Random(SEED + list(PANELS).index(panel))
    traces = []
    return dict(panel=panel, seed=SEED, traces=traces, trials=[trial(panel, m, i, rng, traces)
                for i, m in enumerate(PANELS[panel])])


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
