"""One disposable machine per batch, no guest-specified addresses or code."""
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
from .intervene_lab import Arm, X86, require

SEED = 457099394
CASES = {
    "x86": ["copy","common","separate"]*2,
    "arm": ["copy","common","separate"]*2,
    "controls": ["duplicate","missing","ineffective","stuck","budget","joint","copy"],
    "binding": ["copy","old","wrong-process","wrong-slot","write","common"],
}


def actor(packet):
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(Path(__file__).with_name("project_actor.py"), Path(tmp, "actor.py"))
        r = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"], cwd=tmp,
                           env={}, input=json.dumps(packet).encode(), timeout=5,
                           capture_output=True, check=True)
        require(not r.stderr and len(r.stdout) < 1024, "protocol")
        return json.loads(r.stdout)


def acquire(m, gate):
    with m._ram.open("r+b", buffering=0) as ram:
        require(os.pwrite(ram.fileno(), bytes([gate]), m.offset+4)==1, "control")
        def read():
            return list(struct.unpack("<III",os.pread(ram.fileno(),12,m.offset)))
        time.sleep(.045)
        left = read()
        time.sleep(.12)
        right = read()
    require(left[1]==right[1]==gate, "control readback")
    return [left,right]


def changed(raw):
    return [x!=y for x,y in zip(*raw)]


def admit(request, binding, mapping, target):
    return request == dict(op="changed",slot=target,binding=binding) and target in mapping


def corroborate(m, index):
    # Independent host read path to the same physical store, after the actor
    # measurement and before restoration. Never use a delivered change flag.
    fd = os.open(m._ram, os.O_RDONLY)
    try:
        start = time.monotonic_ns()
        left = os.pread(fd,4,m.offset+4*index)
        time.sleep(.10)
        right = os.pread(fd,4,m.offset+4*index)
        require(len(left)==len(right)==4, "readback")
        return [index,start,time.monotonic_ns(),left.hex(),right.hex()]
    finally:
        os.close(fd)


def disposition(decision, trace, witness):
    if "finding" not in decision:
        return decision
    if not witness or witness[2]-witness[1]<90000000 or len(trace)!=4:
        return {"unknown":"unverified"}
    if (witness[3]!=witness[4]) != trace[2][3][2]:
        return {"unknown":"reference conflict"}
    return decision


def run(panel):
    rng = random.Random(SEED+sum(map(ord,panel)))
    cases = CASES[panel][:]
    if panel in ("x86","arm"):
        half = cases[:3]
        rng.shuffle(half)
        cases = half * 2
    rows = []
    previous = None
    with (Arm() if panel=="arm" else X86()) as m:
        identity = m.identity()
        m._exchange("cont")
        time.sleep(.15)
        for i,mode in enumerate(cases):
            source = 2 if i%2 else 0
            target = 2-source
            s,t = 1 if source==0 else 2, 1 if target==0 else 2
            keys = ["k"+str(v) for v in rng.sample(range(1000,9999),4)]
            mapping = dict(zip(keys,[source,target,1,target if mode=="duplicate" else 1]))
            if mode=="missing":
                mapping[keys[1]]=1
            binding = [panel,i,identity,keys[0]]
            packet = dict(binding=binding,history=[],limit=3 if mode=="budget" else 4)
            trace = []
            installed = None
            witness = None
            try:
                while True:
                    decision = actor(packet)
                    if "ask" not in decision:
                        break
                    action = decision["ask"]
                    require(len(trace)<packet["limit"] and action==["baseline","calibrate","contrast","restore"][len(trace)], "sequence")
                    raw = wire = None
                    if action in ("baseline","calibrate"):
                        raw = acquire(m,0 if action=="baseline" else t)
                        delta = changed(raw)
                        value = {k:delta[mapping[k]] for k in sorted(mapping)}
                    else:
                        wire = dict(decision["recipe"])
                        if mode=="old":
                            wire = previous
                        if mode=="wrong-process":
                            wire["binding"] = [panel,i,[0,0,0],keys[0]]
                        if mode=="wrong-slot":
                            wire["slot"] = keys[0]
                        if mode=="write":
                            wire["op"] = "write"
                        value = None
                        if admit(wire,binding,mapping,keys[1]) and m.identity()==identity:
                            if action=="contrast":
                                installed = wire
                                previous = wire
                                gate = 3 if mode=="common" else 0 if mode=="ineffective" else s
                            else:
                                require(installed==wire,"recipe changed")
                                gate = t if mode=="stuck" else 0
                            raw = acquire(m,gate)
                            delta = changed(raw)
                            value = [delta[source],delta[source if mode=="copy" else target],
                                     delta[mapping[installed["slot"]]]]
                    if mode=="joint" and action=="contrast":
                        # A copied report plus a corrupted projection mimics a shared gate.
                        value = [value[0],value[0],value[0]]
                    if action=="contrast" and raw is not None:
                        witness = corroborate(m,target)
                    packet["history"].append(value)
                    trace.append([decision,wire,raw,value])
            finally:
                installed = None
                clean = acquire(m,0)
            _,cpu = m.read("scheduler")
            require(changed(clean)==[True,False,True] and m.identity()==identity and
                    m._exchange("query-status")["running"] and cpu[1]-cpu[0]>=12000000, "cleanup")
            if mode=="joint":
                expected = {"finding":"common"}  # retained false attribution
            elif mode in ("copy","common","separate"):
                expected = {"finding":mode}
            else:
                expected = {"unknown":dict(duplicate="ambiguous",missing="ambiguous",
                            ineffective="ineffective",stuck="restoration",budget="budget").get(mode,"rejected")}
            require(decision==expected,(mode,decision,trace))
            final = disposition(decision,trace,witness)
            require(final==({"unknown":"reference conflict"} if mode=="joint" else expected),"guard")
            rows.append(dict(final=final,witness=witness,mode=mode, mapping=mapping, binding=binding, trace=trace, answer=decision,
                             clean=clean,cpu=cpu,identity=m.identity(),released=installed is None))
        m._exchange("stop")
        require(not m._exchange("query-status")["running"] and m.events==["RESUME","STOP"],"fence")
    require(m.retired,"retirement")
    return dict(panel=panel,seed=SEED,version=m.version,rows=rows,events=m.events,retired=m.retired)


if __name__=="__main__":
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
