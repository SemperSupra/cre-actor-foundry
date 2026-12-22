"""Live, disposable TCG probes. Only the evaluator sees the intervention."""
import json
import struct
import sys
import time
from pathlib import Path
from experiments.window import run as prev
from experiments.window.run import base, require, read, write, until, finish, Scan
from experiments.window.policy import placement, classify_counted
from .policy import decide, accept, completion, LIMIT


class Counted(prev.Framed):
    def _fixture(self,root):
        saved = prev.FRAME
        try:
            prev.FRAME = saved.replace("out %al,$0xe9\ninc %ah","incb 0x533\nout %al,$0xe9\ninc %ah").replace(
                "decb 0x530","incb 0x534\nmovb 0x531,%al\nmovb %al,0x535\ndecb 0x530")
            return super()._fixture(root)
        finally:
            prev.FRAME = saved


def frames():
    rows = []
    with Counted() as m:
        identity = m.identity()
        m._exchange("cont")
        for epoch,mode in enumerate("ok rewrite restore stale absent common separate all recover".split(),1):
            gate = {"common":3,"separate":1}.get(mode,9)
            write(m,0x524,bytes([gate]))
            write(m,0x531,bytes([epoch,252,0,0,0]))
            pos = m.port.stat().st_size
            before = list(struct.unpack("<III",read(m,0x520,12)))
            write(m,0x530,b"\x08")
            until(lambda:read(m,0x530,1)==b"\x00")
            raw = m.port.read_bytes()[pos:]
            after = list(struct.unpack("<III",read(m,0x520,12)))
            require(len(raw)==(40 if gate==3 else 48),raw.hex())
            delivered = raw
            receipt = list(read(m,0x533,3))[::-1]
            require(receipt==[epoch,8,0 if gate==3 else 8],receipt)
            shown = receipt
            if mode in ("rewrite","all"):
                delivered = raw.replace(b"B\x01I",b"\x00I")
            if mode=="stale":
                shown = prior
            if mode=="absent":
                shown = None
            if mode=="all":
                shown = [epoch,8,0]
            prior = receipt
            motion = [before[k]!=after[k] for k in (0,2)]
            old = classify_counted(delivered,epoch,motion)
            answer = decide(delivered,epoch,motion,shown)
            expected = {"common":"shared stop","separate":"separate","all":"shared stop",
                        "rewrite":"unknown","absent":"unknown","stale":"unknown"}.get(mode,"missing store")
            require(answer==expected and m.identity()==identity,(mode,answer))
            require(mode!="rewrite" or old=="shared stop",old)
            rows.append([mode,gate,before,after,raw.hex(),delivered.hex(),receipt,shown,old,answer,m.identity()])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    return finish(m,rows)


def pci():
    source = Path(__file__).with_name("slots.json").read_bytes()
    rows = []
    modes = "clean all drift missing altered conflict restore shared".split()
    for i,mode in enumerate(modes):
        goal,other = json.loads(source)["slots"][i]
        if mode in ("drift","shared"):
            goal,other = other,goal
        with Scan([goal,other]) as m:
            token = m.identity()
            table = {d["qdev_id"]:d["slot"] for b in m._exchange("query-pci") for d in b["devices"]
                     if d.get("qdev_id") in ("virtio-serial-pci","virtio-balloon-pci")}
            args = (Path("/proc")/str(token[0])/"cmdline").read_bytes().decode().split("\0")
            arg = next(s for s in args if s.startswith("virtio-serial-pci,"))
            host = int(arg.split("addr=")[1].split(".")[0],16)
            m._exchange("cont")
            until(lambda:read(m,0x680,1)==b"\x01")
            m._exchange("stop")
            raw = list(struct.unpack("<32I",read(m,0x700,128)))
            require(placement(table["virtio-serial-pci"],host,raw)==goal,(table,arg,raw))
            require(m.identity()==token and not m._exchange("query-status")["running"],"binding")
            visible = raw[:]
            swap = mode in ("all","shared")
            if swap:
                visible[goal],visible[other] = raw[other],raw[goal]
            shown = [other if swap or mode=="conflict" else table["virtio-serial-pci"],
                     other if swap else host,visible]
            supplied = None if mode=="missing" else source+b" " if mode=="altered" else source
            old = placement(*shown)
            answer = accept(i,supplied,shown)
            require(old==(other if swap else None if mode=="conflict" else goal),old)
            require(answer==(other if mode=="shared" else goal if mode in ("clean","restore") else None),mode)
        require(m.retired,"retirement")
        rows.append([mode,token,table,arg,raw,shown,old,answer,m.retired,m.events])
    return finish(m,rows)


class Delayed(prev.Pending):
    def _fixture(self,root):
        saved = base.ROM
        try:
            base.ROM = saved.replace("add w6,w6,#1\nstr w6,[x0,#8]","""ldr w12,[x1,#0x300]
str w12,[x0,#32]
add w6,w6,#1
str w6,[x0,#8]
block_eoi:
ldrb w13,[x0,#24]
cbnz w13,block_eoi""").replace("str w9,[x2,#16]\nb loop","""str w9,[x2,#16]
dsb sy
ldr w12,[x1,#0x300]
str w12,[x0,#32]
ldr w12,[x0,#28]
add w12,w12,#1
str w12,[x0,#28]
b loop""")
            return super()._fixture(root)
        finally:
            base.ROM = saved


def arm():
    rows = []
    with Delayed() as m:
        token = m.identity()
        def sample():
            return list(struct.unpack("<9I",read(m,m.offset,36)))
        m._exchange("cont")
        until(lambda:sample()[0]>0)
        for delay in (0,1,2,3):
            write(m,m.offset+16,struct.pack("<III",0,1,1))
            initial = sample()
            write(m,m.offset+4,b"\x01")
            until(lambda:sample()[4] & (1<<30))
            pending = sample()
            time.sleep(.03)
            m._exchange("stop")
            paused = sample()
            time.sleep(.08)
            require(sample()==paused and not m._exchange("query-status")["running"],"pause")
            write(m,m.offset+4,b"\x00")
            m._exchange("cont")
            time.sleep(.05)
            held = sample()
            require(held[2]==paused[2]==pending[2]==initial[2],"early ack")
            write(m,m.offset+20,b"\x00")
            until(lambda:sample()[2]>initial[2])
            trace = []
            decisions = []
            for n in range(LIMIT):
                if n==delay:
                    write(m,m.offset+24,b"\x00")
                time.sleep(.06)
                trace.append(sample())
                decisions.append(completion(initial[2],[[x[2],x[7],x[3],x[8]] for x in trace]))
                if decisions[-1]!="wait":
                    break
            expected = ["wait"]*min(delay,2)+["complete" if delay<LIMIT else "isolate"]
            require(decisions==expected,(delay,trace,decisions))
            time.sleep(.06)
            final = sample()
            require(final[2:]==trace[-1][2:] and (final[0]!=held[0])==(delay<LIMIT)
                    and m.identity()==token,(held,final))
            rows.append([delay,initial,pending,paused,held,trace,decisions,final,m.identity()])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"] and sample()==final,"isolation")
    return finish(m,rows)


if __name__=="__main__":
    print(json.dumps({"frames":frames,"pci":pci,"arm":arm}[sys.argv[1]](),sort_keys=True))
