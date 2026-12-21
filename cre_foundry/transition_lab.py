"""One diskless x86 machine per panel. Only the evaluator can change state."""
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
from .lab_machine import Machine
from .projection import require

SEED = 377179634
PANELS = {
    "cycle": ["clean", "clean", "clean", "clean"],
    "alternate": ["no-status", "no-memory", "shared", "stale"],
    "quiet": ["gate", "gate", "gate", "gate"],
    "outage": ["blackout", "blackout", "budget", "budget"],
    "bias": ["flip", "gate-all", "gate-flip", "gate-flip"],
}


def firmware():
    # 16-bit real mode. CLI, zero DS, repeatedly check the byte at 0504.
    # If nonzero keep executing without increasing the dword at 0500.
    image = bytearray(65536)
    code = bytes.fromhex("fa 31 c0 8e d8 80 3e 04 05 00 75 f9 66 ff 06 00 05 eb f2")
    image[:len(code)] = code
    image[-16:-11] = bytes.fromhex("ea 00 00 00 f0")  # reset vector -> F000:0000
    return image


class Stream(Machine):
    def __init__(self):
        super().__init__(1, 64)
        self.events = []

    def _fixture(self, root):
        bios = root / "counter.bin"
        bios.write_bytes(firmware())
        return ["-bios", str(bios)]

    def _message(self):
        message = super()._message()
        if "event" in message:
            self.events.append(message["event"])
        return message

    def identity(self):
        self._alive()
        proc = Path("/proc", str(self._process.pid))
        birth = int((proc/"stat").read_text().rsplit(")", 1)[1].split()[19])
        return [self._process.pid, birth, self._ram.stat().st_ino]

    def gate(self, on):
        with self._ram.open("r+b", buffering=0) as ram:
            require(os.pwrite(ram.fileno(), bytes([int(on)]), 0x504) == 1, "control")
            require(os.pread(ram.fileno(), 1, 0x504) == bytes([int(on)]), "control readback")

    def read(self, kind):
        if kind == "status":
            reply = self._exchange("query-status")
            return reply["running"], [reply["status"]]
        if kind == "memory":
            def measure():
                with self._ram.open("rb", buffering=0) as ram:
                    sample = os.pread(ram.fileno(), 4, 0x500)
                    require(len(sample) == 4, "short memory")
                    return int.from_bytes(sample, "little")
        elif kind == "scheduler":
            tasks = Path("/proc", str(self._process.pid), "task")
            cpus = [p.parent for p in tasks.glob("*/comm") if p.read_text().strip() == "CPU 0/TCG"]
            require(len(cpus) == 1, "vCPU identity")

            def measure():
                return int((cpus[0]/"schedstat").read_text().split()[0])
        else:
            raise ValueError(kind)
        left = measure()
        time.sleep(0.10)
        right = measure()
        # Runnable TCG loop vs parked thread. Ignore sub-millisecond bookkeeping.
        active = right != left if kind == "memory" else right-left >= 1000000
        return active, [left, right]


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("transition_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def investigate(machine, token, session, mode, guard):
    menu = dict(status="monitor", memory="ram", scheduler="host")
    if mode == "shared":
        menu["memory"] = "monitor"
    cap = 2 if mode == "budget" else 3
    packet = dict(session=session, seen={}, menu=menu, limit=cap, confirm_pause=guard)
    trace = []
    while True:
        require(machine.identity() == token, "process changed")
        decision = actor(packet)
        if "ask" not in decision:
            return decision, trace
        kind = decision["ask"]
        require(kind in menu and kind not in packet["seen"] and len(trace) < cap, "budget")
        value, raw = machine.read(kind)
        reply = dict(key=[session, kind], active=value)
        if mode == "blackout" or (mode in ("no-status", "budget") and kind == "status") or (
                mode == "no-memory" and kind == "memory"):
            reply = None
        elif mode == "stale" and kind == "status":
            reply["key"] = [[session[0], session[1]-1, session[2]], kind]
        elif (mode in ("flip", "gate-flip", "gate-all") and kind == "status") or (mode == "gate-all" and kind == "scheduler"):
            reply["active"] = not value
        trace.append(dict(kind=kind, raw=raw, delivered=reply))
        packet["seen"][kind] = reply


def run(panel):
    rng = random.Random(SEED + list(PANELS).index(panel))
    rows, guarded = [], []
    with Stream() as m:
        token = m.identity()
        version = m.version
        active = False
        # Each impaired observation is followed by an unassisted same-state retry.
        states = [True, False, True, False]
        if panel in ("quiet", "bias"):
            states = [True, True, True, True]
        stream = rng.getrandbits(63)
        modes = list(PANELS[panel])
        rng.shuffle(modes)
        sequence = [(False, "initial")]
        for state, mode in zip(states, modes):
            sequence.extend([(state, mode), (state, "restore")])
        sequence.extend([(True, "clean"), (False, "final")])
        for epoch, (wanted, mode) in enumerate(sequence):
            gate = mode in ("gate", "gate-flip", "gate-all")
            m.gate(gate)
            change = wanted != active
            if change:
                m._exchange("cont" if wanted else "stop")
                active = wanted
            time.sleep(.04)
            key = [stream, epoch]
            order = [False, True]
            rng.shuffle(order)
            observed = {g: investigate(m, token, key + [int(g)], mode, g) for g in order}
            require(m.identity() == token, "process changed")
            # Only the grader requests this final event fence.
            fence = m._exchange("query-status")
            require(fence["running"] is wanted, "control did not take effect")
            if change:
                require(m.events and m.events[-1] == ("RESUME" if wanted else "STOP"), "event")
            for guard, dest in ((False, rows), (True, guarded)):
                decision, trace = observed[guard]
                if gate:
                    require(any(t["kind"] == "memory" and t["raw"][0] == t["raw"][1]
                                for t in trace), "heartbeat did not stop")
                outcome = ("unknown" if "unknown" in decision else
                           "correct" if decision["active"] is wanted else "wrong")
                expected = ("unknown" if mode in ("blackout", "budget") else
                            "unknown" if guard and mode == "gate-flip" else
                            "wrong" if mode in ("gate-flip", "gate-all") else "correct")
                require(outcome == expected, (key, mode, trace, decision))
                dest.append(dict(session=key+[int(guard)], first=order[0] == guard, mode=mode, state=wanted, gate=gate,
                                 transition=change, decision=decision, outcome=outcome,
                                 event_count=len(m.events), fence=fence["status"], trace=trace,
                                 identity=m.identity()))
        events = list(m.events)
        require(events == ["RESUME" if x["state"] else "STOP" for x in rows if x["transition"]],
                ("unexpected events", events))
    require(m.retired, "not retired")
    return dict(panel=panel, seed=SEED, version=version, identity=token,
                events=events, rows=rows, guarded=guarded, retired=m.retired)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
