"""Disposable TCG experiments. Only the evaluator can actuate the fixtures."""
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
from . import intervene_lab as lab
from .projection import require
from .project_lab import acquire, changed
from .choice_lab import clock

SEED = 761570628
# Emit A and B before each optional store. I is the IRQ service marker.
IRQ = """irq:
push %ax
testb $1,0x524
jnz skip_a
mov $65,%al
out %al,$0xe9
testb $4,0x524
jnz skip_a
incl 0x520
skip_a:
testb $2,0x524
jnz skip_b
mov $66,%al
out %al,$0xe9
testb $8,0x524
jnz skip_b
incl 0x528
skip_b:
pop %ax
"""
# EL1, GICv2 and the physical timer. Leave IRQ masked at the CPU.
# WFI resumes on the pending interrupt. Poll IAR and EOI explicitly.
ROM = """.text
msr daifset,#15
mov x0,#0x40200000
mov x1,#0x08000000
mov x2,#0x08010000
mov w3,#1
str w3,[x1]
str w3,[x2]
mov w3,#255
str w3,[x2,#4]
mov w3,#0xffff0000
str w3,[x1,#0x100]
mrs x4,cntfrq_el0
lsr x4,x4,#6
mov w5,#0
mov w6,#0
loop:
ldrb w7,[x0,#4]
cbnz w7,idle
add w5,w5,#1
str w5,[x0]
b loop
idle:
msr cntp_tval_el0,x4
mov x8,#1
msr cntp_ctl_el0,x8
isb
dsb sy
wfi
ldr w9,[x2,#12]
msr cntp_ctl_el0,xzr
isb
str w9,[x0,#12]
cmp w9,#30
b.ne finish
add w6,w6,#1
str w6,[x0,#8]
finish:
str w9,[x2,#16]
b loop
"""


class Arm(lab.Arm):
    platform = ("qemu-system-aarch64","virt,gic-version=2")

    def _fixture(self, root):
        saved = lab.ARM
        try:
            lab.ARM = ROM
            return super()._fixture(root)
        finally:
            lab.ARM = saved


class Guest(lab.X86):
    def _fixture(self, root):
        saved = lab.IRQ
        try:
            lab.IRQ = IRQ
            return super()._fixture(root)
        finally:
            lab.IRQ = saved


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("gate_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def read_event(m):
    pos = m.port.stat().st_size
    start = clock()
    time.sleep(.13)
    return [start,clock(),m.port.read_bytes()[pos:].decode("ascii")]


def arm_sample(m):
    def read():
        with m._ram.open("rb", buffering=0) as f:
            return list(struct.unpack("<IIII",os.pread(f.fileno(),16,m.offset)))
    left = read()
    time.sleep(.12)
    return [left,read()]


def plan(panel,rng):
    if panel=="arm":
        return "busy idle paused idle busy paused busy idle".split()
    if panel=="loss":
        return "distinct missing delay missing stall distinct silence distinct".split()
    modes = ["distinct","common","copy","missing"]
    if panel=="blind":
        rng.shuffle(modes)
    return modes + modes[::-1]


def run(panel):
    rng = random.Random(SEED+sum(map(ord,panel)))
    rows = []
    arm = panel=="arm"
    prior = None
    with (Arm() if arm else Guest()) as m:
        identity = m.identity()
        active = False
        for i,mode in enumerate(plan(panel,rng)):
            running = mode!="paused"
            if arm:
                with m._ram.open("r+b", buffering=0) as f:
                    if running:
                        os.pwrite(f.fileno(),bytes([int(mode=="idle")]),m.offset+4)
            if active!=running:
                m._exchange("cont" if running else "stop")
                active = running
            time.sleep(.14)
            keys = rng.sample(range(1000,9999),4)
            source = i%2
            s,t = (1,2) if source==0 else (2,1)
            epoch = [panel,i,identity]
            names = ["w"+str(x) for x in keys]
            p = dict(goal="state" if arm else "diagnose",epoch=epoch,source=names[source],
                     menu={names[2]:"event" if i%2 else "ram",names[3]:"ram" if i%2 else "event"},history=[])
            trace = []
            while True:
                d = actor(p)
                if "ask" not in d:
                    break
                name = d["ask"]
                require(len(trace)<4 and name not in [r[0]["ask"] for r in trace],"budget")
                if arm:
                    if name=="status":
                        value,raw = m.read("status")
                    elif name=="cpu":
                        _,raw = m.read("scheduler")
                        value = raw[1]-raw[0]>=12000000
                    else:
                        require(name=="counters","arm action")
                        raw = arm_sample(m)
                        value = [raw[0][j]!=raw[1][j] for j in (0,2)]
                elif name in ("baseline","restore"):
                    m.gate(0)
                    raw = acquire(m,0)
                    value = changed(raw)[::2]
                elif name=="cut":
                    require(d["field"]==names[source],"source")
                    if mode=="stall":
                        m.gate(2)
                    gate = 3 if mode=="common" else s | (4*t if mode in ("missing","delay") else 0)
                    raw = acquire(m,gate)
                    flags = changed(raw)[::2]
                    value = [flags[source],flags[source if mode=="copy" else 1-source],flags[1-source]]
                else:
                    require(name=="observe" and p["menu"][d["channel"]]=="event","route")
                    raw = read_event(m)
                    current = dict(epoch=epoch,tick="I" in raw[2],source="AB"[source] in raw[2],
                                   target="AB"[1-source] in raw[2])
                    value = prior if mode=="delay" else None if mode=="silence" else current
                    prior = current
                trace.append([d,raw,value])
                p["history"].append(value)
            fence = m._exchange("query-status")
            require(m.identity()==identity and fence["running"]==running,"binding")
            audit = arm_sample(m) if arm else read_event(m)
            if arm:
                require([audit[0][j]!=audit[1][j] for j in (0,2)]==[mode=="busy",mode=="idle"]
                        and (mode!="idle" or audit[1][3]==30),(i,mode,trace,audit))
                expected = {"state":mode}
            else:
                require(set(audit[2])==set("ABI"),"restore")
                expected = ({"unknown":"unavailable"} if mode in ("delay","silence","stall") else
                            {"finding":{"common":"shared stop","distinct":"separate","copy":"copied",
                                        "missing":"missing store"}[mode]})
            require(d==expected,(mode,d,trace))
            rows.append(dict(mode=mode,epoch=epoch,trace=trace,answer=d,audit=audit,status=fence["status"],
                             events=len(m.events)))
        if active:
            m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    require(m.retired,"retirement")
    return dict(panel=panel,seed=SEED,version=m.version,rows=rows,events=m.events,retired=m.retired)


if __name__=="__main__":
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
