"""Disposable Q35 fixture. The evaluator alone owns guest writes and QMP control."""
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
from . import idle_lab
from .projection import require

SEED = 1002402425
# Guest responds once per changed byte. 0x49 is reserved for IRQ0.
# Mode 2 masks IRQ0 at the PIC but leaves the guest loop runnable.
PATCH = """loop:
movb 0x510,%al
cmpb 0x511,%al
je unchanged
movb %al,0x511
out %al,$0xe9
unchanged:
movb 0x504,%bl
mov $0xfe,%al
cmpb $2,%bl
jne enable
mov $0xff,%al
enable:
cmpb 0x512,%al
je configured
movb %al,0x512
out %al,$0x21
configured:
"""


class Probe(idle_lab.Guest):
    def _fixture(self, root):
        source = idle_lab.SOURCE
        try:
            idle_lab.SOURCE = source.replace("0x504", "%bl").replace("loop:\n", PATCH)
            return super()._fixture(root)
        finally:
            idle_lab.SOURCE = source

    def challenge(self, value):
        start = clock()
        pos = self.port.stat().st_size
        with self._ram.open("r+b", buffering=0) as ram:
            require(os.pwrite(ram.fileno(), bytes([value]), 0x510) == 1, "challenge")
        time.sleep(.15)
        data = self.port.read_bytes()[pos:]
        return value in data, [start, clock(), value, data.hex()]


def clock():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("choice_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def cases(panel):
    if panel == "routes":
        return [("idle", "ok"), ("paused", "ok"), ("busy", "drop"),
                ("paused", "drop"), ("idle", "cap"), ("busy", "ok")]
    if panel == "copies":
        return [(s, f) for s, f in [("idle","copy"), ("busy","copy"), ("paused","copy"),
                ("idle","restamp"), ("idle","joint"), ("idle","ok")]]
    require(panel == "clock", panel)
    return [("busy","ok"), ("masked","ok"), ("masked","missing"),
            ("masked","ok"), ("paused","ok"), ("idle","ok")]


def run(panel):
    rng = random.Random(SEED + sum(map(ord, panel)))
    rows = []
    with Probe() as m:
        token = m.identity()
        active = False
        for i, (state, fault) in enumerate(cases(panel)):
            live = state != "paused"
            if live:
                m.gate({"idle":1, "busy":0, "masked":2}[state])
            if live != active:
                m._exchange("cont" if live else "stop")
                active = live
            time.sleep(.18)
            labels = rng.sample(range(1000, 9999), 4)
            names = ["w"+str(x) for x in labels]
            menu = dict(zip(names, [["status",1], ["motion",1], ["motion",2], ["challenge",3]]))
            packet = dict(menu=dict(sorted(menu.items())), seen={}, limit=2 if fault=="cap" else 4)
            trace = []
            while True:
                answer = actor(packet)
                if "ask" not in answer:
                    break
                k = answer["ask"]
                require(k in menu and k not in packet["seen"] and len(trace)<packet["limit"], "contract")
                idx = names.index(k)
                stamp = str(clock())
                if idx == 0:
                    value, raw = m.read("status")
                    if fault in ("copy","restamp","joint"):
                        value = False
                elif idx == 1:
                    bits, raw = m.timer()
                    value = bits[0]
                    if fault in ("copy","restamp","joint"):
                        value = packet["seen"][names[0]][0]
                        if fault == "copy":
                            stamp = packet["seen"][names[0]][1]
                elif idx == 2:
                    left = self_count(m)
                    time.sleep(.14)
                    raw = [left, self_count(m)]
                    value = raw[0] != raw[1]
                else:
                    value, raw = m.challenge(2*i+1)
                    if fault == "joint":
                        value = False
                delivered = None if ((idx == 1 and fault in ("drop","cap")) or
                                     (idx == 3 and fault == "missing")) else [value, stamp]
                trace.append([k,raw,delivered])
                packet["seen"][k] = delivered
            echo, audit = m.challenge(2*i+2)
            bits, sample = m.timer()
            fence = m._exchange("query-status")
            require(echo == live and fence["running"] == live and token == m.identity(),
                    ("oracle", i, state, audit, sample, fence, trace, m.identity()))
            require(bits == [state in ("busy","idle"), state=="idle"], (state,sample))
            expected = None if fault in ("cap","missing") else False if fault=="joint" else live
            require(answer.get("running") == expected and ("unknown" in answer)==(expected is None),
                    (state,trace,answer))
            rows.append(dict(state=state, fault=fault, menu=packet["menu"], trace=trace, answer=answer,
                             identity=token, fence=fence["status"], audit=audit, sample=sample, events=len(m.events)))
        events = list(m.events)
    require(m.retired, "retirement")
    return dict(panel=panel, seed=SEED, rows=rows, version=m.version, events=events, retired=m.retired)


def self_count(m):
    return m.port.read_bytes().count(b"I")


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
