"""One disposable TCG machine per trial. Only the evaluator can change state."""
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from .transition_lab import Stream, require

SEED = 1350111957
# IRQ0 at about 50 Hz. Work, control, interrupt and post-HLT counters.
SOURCE = """.code16
cli
xor %ax,%ax
mov %ax,%ds
mov %ax,%ss
mov $0x8000,%sp
movw $irq,0x80
movw $0xf000,0x82
mov $0x11,%al
out %al,$0x20
mov $0x20,%al
out %al,$0x21
mov $4,%al
out %al,$0x21
mov $1,%al
out %al,$0x21
mov $0xfe,%al
out %al,$0x21
mov $0xff,%al
out %al,$0xa1
mov $0x34,%al
out %al,$0x43
mov $0x5d38,%ax
out %al,$0x40
mov %ah,%al
out %al,$0x40
sti
loop:
cmpb $1,0x504
je idle
cmpb $2,0x504
je loop
incl 0x500
jmp loop
idle:
hlt
incl 0x50c
jmp loop
irq:
push %ax
incl 0x508
mov $0x49,%al
out %al,$0xe9
mov $0x20,%al
out %al,$0x20
pop %ax
iret
"""


class Guest(Stream):
    def _fixture(self, root):
        src, obj, raw = (root / ("idle." + ext) for ext in ("s", "o", "bin"))
        src.write_text(SOURCE)
        subprocess.run(["as", "--32", src, "-o", obj], check=True)
        subprocess.run(["ld", "-m", "elf_i386", "-Ttext", "0", "-e", "0",
                        "--oformat", "binary", obj, "-o", raw], check=True)
        image = bytearray(65536)
        code = raw.read_bytes()
        image[:len(code)] = code
        image[-16:-11] = bytes.fromhex("ea 00 00 00 f0")
        bios = root / "idle.rom"
        bios.write_bytes(image)
        # Route the legacy PIT directly through the PIC on this single CPU.
        self.port = root / "ticks"
        return ["-debugcon", "file:" + str(self.port), "-cpu", "qemu64,-apic", "-machine", "hpet=off", "-bios", str(bios)]

    def timer(self):
        def sample():
            with self._ram.open("rb", buffering=0) as ram:
                return list(struct.unpack("<II", os.pread(ram.fileno(), 8, 0x508)))
        left = sample()
        time.sleep(.14)
        right = sample()
        return [x != y for x, y in zip(left, right)], [left, right]


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("idle_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def schedule(panel):
    rng = random.Random(SEED)
    if panel == "states":
        states = ["busy", "idle", "quiet"] * 2
        rng.shuffle(states)
        return [(s, "ok") for v in states for s in (v, "paused")]
    if panel == "loss":
        block = ["idle", "paused", "quiet", "idle", "paused", "quiet"]
        rng.shuffle(block)
        return [("quiet", "ok")] + [(s, "lost") for s in block + ["quiet", "quiet"]] + [
            ("quiet", "ok"), ("idle", "ok"), ("paused", "ok")]
    require(panel == "dependencies", panel)
    pairs = [("idle", "linked"), ("paused", "linked"), ("idle", "hidden"),
             ("idle", "split"), ("quiet", "linked"), ("idle", "stale")]
    rng.shuffle(pairs)
    return [case for state, fault in pairs for case in ((state, fault), (state, "ok"))]


def observe(m, key, fault, route="ram"):
    domains = dict(status="qmp", work="ram" if route == "ram" else "port", scheduler="host", timer="ram")
    if fault == "linked":
        domains["timer"] = "qmp"
    packet = dict(key=key, seen={}, limit=4, domains=domains)
    trace = []
    while True:
        reply = actor(packet)
        if "ask" not in reply:
            return trace, reply
        name = reply["ask"]
        require(name in domains and name not in packet["seen"] and len(trace) < 4, "request")
        if name == "scheduler" and fault == "lost":
            raw = item = None
        else:
            if name == "work" and route != "ram":
                # A separate transport shares the same guest IRQ source.
                left = m.port.stat().st_size
                time.sleep(.14)
                raw = [left, m.port.stat().st_size]
                value = raw[0] != raw[1] and route != "masked"
            elif name == "timer":
                value, raw = m.timer()
                if fault in ("linked", "hidden"):
                    value = [packet["seen"]["status"]["value"]]*2
            else:
                value, raw = m.read("memory" if name == "work" else name)
                if name == "scheduler":
                    value = raw[1] - raw[0] >= 12000000
                if name == "status" and fault in ("hidden", "split"):
                    value = False
            label = [key[0], key[1]-1] if name == "timer" and fault == "stale" else key
            item = dict(key=[label, name], value=value)
        packet["seen"][name] = item
        trace.append([name, raw, item])


def run(panel):
    rows = []
    with Guest() as m:
        token = m.identity()
        active = False
        for i, (state, fault) in enumerate(schedule(panel)):
            running = state != "paused"
            if running:
                m.gate({"busy": 0, "idle": 1, "quiet": 2}[state])
            if running != active:
                m._exchange("cont" if running else "stop")
                active = running
            time.sleep(.15)
            key = [panel + "-" + str(SEED), i]
            trace, answer = observe(m, key, fault)
            alternatives = {}
            # Conditional follow-up to negative status only. Keep the four-call
            # limit per arm. Never classify positive status from IRQ progress.
            if not trace[0][2]["value"]:
                for route in (("port", "masked") if fault == "hidden" else ("port",)):
                    alt_key = key + [route]
                    extra, verdict = observe(m, alt_key, fault, route)
                    require(extra[0][2]["value"] is False, "selection changed")
                    require((extra[1][1][1] > extra[1][1][0]) == running, "IRQ transport")
                    if fault == "hidden" and route == "port":
                        require(verdict == {"unknown": "inconclusive"}, verdict)
                    else:
                        require(verdict == (dict(answer, key=alt_key) if "key" in answer else answer), verdict)
                    alternatives[route] = [extra, verdict]
            check, samples = m.timer()
            fence = m._exchange("query-status")
            if running and not check[0]:
                for cmd in ("info pic", "info registers"):
                    m._seq += 1
                    msg = dict(execute="human-monitor-command", id=m._seq,
                               arguments={"command-line": cmd})
                    m._socket.sendall(json.dumps(msg).encode() + b"\\n")
                    print(m._message(), file=sys.stderr)
            require(fence["running"] == running and check == [running, state == "idle"],
                    (state, samples, fence, trace))
            require(token == m.identity(), "identity")
            truth = "busy" if state == "quiet" else state
            expected = ("paused" if fault == "hidden" else
                        None if fault in ("split", "stale") or fault == "linked" and state != "quiet"
                        or fault == "lost" and state == "quiet" else truth)
            require(answer.get("state") == expected and
                    (answer.get("key") == key if expected else "unknown" in answer),
                    (state, fault, trace, answer))
            rows.append(dict(alternatives=alternatives, state=state, fault=fault, trace=trace, answer=answer,
                             identity=m.identity(), samples=samples, fence=fence["status"],
                             events=len(m.events)))
        events = list(m.events)
        require(len(events) == sum((x["state"] == "paused") != (y["state"] == "paused")
                                   for x, y in zip([{"state":"paused"}]+rows, rows)), "events")
    require(m.retired, "retirement")
    return dict(seed=SEED, panel=panel, version=m.version, rows=rows, events=events, retired=m.retired)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
