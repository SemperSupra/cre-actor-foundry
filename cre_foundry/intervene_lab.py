"""Paired guest counter probes and fresh byte recovery on disposable guests."""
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
from . import idle_lab
from .choice_lab import Probe, clock
from .projection import require

SEED = 432162439
# Gate bit 0 controls A, bit 1 controls B. Distinct guest stores.
IRQ = """irq:
testb $1,0x524
jnz skip_a
incl 0x520
skip_a:
testb $2,0x524
jnz skip_b
incl 0x528
skip_b:
"""
ARM = """.text
mov x0, #0x40200000
mov w1, #0
mov w2, #0
again:
ldrb w3,[x0,#4]
tbnz w3,#0,skip
add w1,w1,#1
str w1,[x0]
skip:
tbnz w3,#1,again
add w2,w2,#1
str w2,[x0,#8]
b again
"""


class X86(Probe):
    offset = 0x520

    def _fixture(self, root):
        src = idle_lab.SOURCE
        try:
            idle_lab.SOURCE = src.replace("irq:\n", IRQ)
            return super()._fixture(root)
        finally:
            idle_lab.SOURCE = src


class Arm(Probe):
    platform = ("qemu-system-aarch64", "virt")
    offset = 0x200000

    def _fixture(self, root):
        src, obj, rom = [root / ("pair."+suffix) for suffix in ("s","o","bin")]
        src.write_text(ARM)
        subprocess.run(["aarch64-linux-gnu-as",src,"-o",obj], check=True)
        subprocess.run(["aarch64-linux-gnu-objcopy","-O","binary",obj,rom], check=True)
        return ["-cpu","cortex-a53","-bios",str(rom)]


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("intervene_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def cases(panel):
    if panel in ("x86","arm"):
        cases = [(mode, stamp) for mode in ("copy","distinct","common","leak")
                 for stamp in ("same","new")]
        random.Random(SEED + len(panel) + ord(panel[0])).shuffle(cases)
        return cases
    if panel == "late":
        return [("busy","ok"), ("idle","late"), ("busy","twice"), ("busy","ok"),
                ("paused","late"), ("idle","cap"), ("idle","ok")]
    require(panel == "state", panel)
    return [("busy","ok"),("idle","ok"),("paused","ok"),("idle","flip"),
            ("idle","ok"),("busy","loss"),("busy","ok"),("paused","ok")]


def pair(m, action, mode, stamp):
    mask = ({"common":3,"leak":0}.get(mode,1) if action=="suppress" else 0)
    with m._ram.open("r+b", buffering=0) as ram:
        require(os.pwrite(ram.fileno(), bytes([mask]), m.offset+4)==1, "gate")
        time.sleep(.045)
        def read():
            return list(struct.unpack("<III",os.pread(ram.fileno(),12,m.offset)))
        left = read()
        time.sleep(.12)
        right = read()
    require(left[1] == right[1] == mask, "readback")
    a,b = [left[j]!=right[j] for j in (0,2)]
    t = str(clock())
    return [left,right,[t,t if stamp=="same" else str(clock())]], [a,a if mode=="copy" else b]


def run(panel):
    relation = panel in ("x86","arm")
    rows = []
    with (Arm() if panel=="arm" else X86()) as m:
        token = m.identity()
        active = False
        previous = []
        for i,(mode, fault) in enumerate(cases(panel)):
            live = mode != "paused"
            if panel != "arm" and live:
                m.gate(int(mode=="idle"))
            if live != active:
                m._exchange("cont" if live else "stop")
                active = live
            time.sleep(.13)
            packet = dict(goal="relation" if relation else "state", limit=3 if fault=="cap" else 4,
                          base=16+3*i, history=[], stamps=[])
            trace = []
            while True:
                answer = actor(packet)
                if "ask" not in answer:
                    break
                name = answer["ask"]
                require(len(trace)<packet["limit"] and name not in [t[0] for t in trace], "bounds")
                if name in ("baseline","suppress","restore") and relation:
                    raw, value = pair(m,name,mode,fault)
                    packet["stamps"].append(raw[2])
                elif name=="scheduler":
                    _,raw = m.read(name)
                    value = None if fault=="loss" else raw[1]-raw[0] >= 12000000
                elif name=="status" and not relation:
                    value,raw = m.read(name)
                    if fault=="flip":
                        value = not value
                elif name in ("echo","retry") and not relation:
                    byte = packet["base"] + int(name=="retry")
                    _,raw = m.challenge(byte)
                    value = list(bytes.fromhex(raw[3]).replace(b"I",b""))
                    if fault=="twice" or (name=="echo" and fault in ("late","cap")):
                        value = previous
                else:
                    raise ValueError(name)
                trace.append([name,raw,value])
                packet["history"].append(value)
            fence = m._exchange("query-status")
            require(m.identity()==token and fence["running"]==live, "continuity")
            if relation:
                oracle = None
                expected = ({"unknown":"invalid intervention"} if mode=="leak" else
                            {"relation":"separate" if mode=="distinct" else "follows"})
            else:
                hit,oracle = m.challenge(packet["base"]+2)
                bits,sample = m.timer()
                require(hit==live and bits==[live,mode=="idle"], (mode,oracle,sample))
                if live:
                    previous = [packet["base"]+2]
                oracle = [oracle,sample]
                why = dict(twice="stale",cap="budget",flip="conflict",loss="conflict").get(fault)
                expected = {"unknown":why} if why else {"state":mode}
            require(answer==expected,(mode,fault,trace,answer))
            rows.append(dict(mode=mode,fault=fault,trace=trace,answer=answer,oracle=oracle,
                             identity=token,status=fence["status"],events=len(m.events)))
        events = list(m.events)
    require(m.retired,"retire")
    return dict(panel=panel,rows=rows,events=events,version=m.version,seed=SEED,retired=m.retired)


if __name__=="__main__":
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
