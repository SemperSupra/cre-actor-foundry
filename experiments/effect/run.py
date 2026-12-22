"""Original disposable devices. Only the harness sees controls and injects faults."""
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path
from experiments.intent.run import Counted, Delayed, prev, require, read, write, until, finish
from experiments.intent.policy import decide, completion, PIN
from cre_foundry.transition_lab import Stream


def observe(paths):
    # A fresh reader gets only the sink paths. No actor, gate or expected bytes.
    code = "import sys,pathlib,json;print(json.dumps([pathlib.Path(p).read_bytes().hex() for p in sys.argv[1:]]))"
    return json.loads(subprocess.check_output([sys.executable,"-I","-c",code,*paths],timeout=3))


class Tap(Counted):
    def _fixture(self,root):
        self.tap = root/"tap"
        old = prev.FRAME
        try:
            prev.FRAME = old.replace("movb 0x531,%al","movb 0x531,%al\nout %al,$0xe8").replace(
                "mov $66,%al","mov $66,%al\nout %al,$0xe8")
            return super()._fixture(root)+["-chardev",f"file,id=side,path={self.tap}",
                                           "-device","isa-debugcon,iobase=0xe8,chardev=side"]
        finally:
            prev.FRAME = old


def corroborate(value,epoch,tap):
    if value=="unknown" or tap is None:
        return "unknown"
    expected = bytes([epoch])+(b"" if value=="shared stop" else b"B")
    return value if tap==(expected*8).hex() else "unknown"


def frames():
    rows = []
    pos = 0
    with Tap() as m:
        token = m.identity()
        m._exchange("cont")
        for epoch,mode in enumerate("ok joint absent stale restore common separate triple recover".split(),1):
            gate = {"common":3,"separate":1}.get(mode,9)
            write(m,0x524,bytes([gate]))
            write(m,0x531,bytes([epoch,252,0,0,0]))
            start = m.port.stat().st_size
            before = list(struct.unpack("<III",read(m,0x520,12)))
            write(m,0x530,b"\x08")
            until(lambda:read(m,0x530,1)==b"\0")
            raw = m.port.read_bytes()[start:]
            after = list(struct.unpack("<III",read(m,0x520,12)))
            receipt = list(read(m,0x533,3))[::-1]
            data = observe([m.tap])[0]
            tap,pos = data[pos:],len(data)
            require(tap==((bytes([epoch])+(b"" if gate==3 else b"B"))*8).hex(),tap)
            joint = mode in ("joint","triple")
            wire = raw.replace(b"B\x01I",b"\x00I") if joint else raw
            count = [epoch,8,0] if joint else receipt
            shown = None if mode=="absent" else rows[-1][7] if mode=="stale" else (
                bytes([epoch]*8).hex() if mode=="triple" else tap)
            old = decide(wire,epoch,[before[k]!=after[k] for k in (0,2)],count)
            answer = corroborate(old,epoch,shown)
            expected = {"common":"shared stop","separate":"separate","triple":"shared stop",
                        "joint":"unknown","absent":"unknown","stale":"unknown"}.get(mode,"missing store")
            require(answer==expected and (not joint or old=="shared stop") and token==m.identity(),(mode,old,answer))
            rows.append([mode,before,after,raw.hex(),wire.hex(),receipt,count,tap,shown,old,answer,m.identity()])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    return finish(m,rows)


class Serial(Stream):
    def __init__(self,slots,probe,nonce):
        super().__init__()
        self.slots,self.probe,self.nonce = slots,probe,nonce

    def _fixture(self,root):
        self.paths = [root/"target",root/"decoy"]
        src,obj,rom = (root/("test."+x) for x in ("s","o","rom"))
        # Program BAR0 and command only at the intended slot. Emit one byte.
        address = 0x80000000+(self.probe<<11)
        src.write_text(f""".code16
cli
xor %ax,%ax
mov %ax,%ds
mov $0xcf8,%dx
mov $0x{address+16:x},%eax
out %eax,%dx
mov $0xcfc,%dx
mov $0xc001,%eax
out %eax,%dx
mov $0xcf8,%dx
mov $0x{address+4:x},%eax
out %eax,%dx
mov $0xcfc,%dx
mov $1,%ax
out %ax,%dx
mov $0xc003,%dx
mov $3,%al
out %al,%dx
mov $0xc000,%dx
mov $0x{self.nonce:x},%al
out %al,%dx
movb $1,0x680
halt:
hlt
jmp halt
""")
        subprocess.run(["as","--32",src,"-o",obj],check=True)
        subprocess.run(["objcopy","-O","binary",obj,rom],check=True)
        code = rom.read_bytes()
        image = bytearray(65536)
        image[:len(code)] = code
        image[-16:-11] = bytes.fromhex("ea000000f0")
        rom.write_bytes(image)
        args = ["-bios",str(rom)]
        for i,(path,slot) in enumerate(zip(self.paths,self.slots)):
            args.extend(["-chardev",f"file,id=c{i},path={path}","-device",
                         f"pci-serial,id=u{i},chardev=c{i},bus=pcie.0,addr={slot:x}.0"])
        return args


def confirm(goal,views,nonce,sinks):
    if views==[goal]*3 and sinks==[bytes([nonce]).hex(),""]:
        return goal
    return None


def pci():
    source = (Path(__file__).parents[1]/"intent"/"slots.json").read_bytes()
    require(hashlib.sha256(source).hexdigest()==PIN,"intent")
    rows = []
    modes = "clean concealed absent stale drift conflict triple restore".split()
    for i,mode in enumerate(modes):
        pair = json.loads(source)["slots"][i]
        goal,other = pair
        slots = pair[::-1] if mode in ("concealed","drift","triple") else pair
        nonce = 81+i
        with Serial(slots,goal,nonce) as m:
            token = m.identity()
            table = {d["qdev_id"]:d["slot"] for b in m._exchange("query-pci") for d in b["devices"]
                     if d.get("qdev_id") in ("u0","u1")}
            require(table==dict(zip(("u0","u1"),slots)),table)
            m._exchange("cont")
            until(lambda:read(m,0x680,1)==b"\x01")
            time.sleep(.04)
            m._exchange("stop")
            raw = observe(m.paths)
            require(raw==([f"{nonce:02x}",""] if slots==pair else ["",f"{nonce:02x}"]),(mode,raw))
            require(token==m.identity() and not m._exchange("query-status")["running"],"binding")
            # Deliberately replay agreement as synthetic inputs to the new rule.
            views = [slots[0]]*3 if mode=="drift" else [other,goal,goal] if mode=="conflict" else [goal]*3
            shown = None if mode=="absent" else rows[-1][4] if mode=="stale" else raw[::-1] if mode=="triple" else raw
            answer = confirm(goal,views,nonce,shown)
            require(answer==(goal if mode in ("clean","restore","triple") else None),mode)
        require(m.retired,"retirement")
        rows.append([mode,token,table,views,raw,shown,answer,m.events,m.retired])
    return finish(m,rows)


def arm():
    rows = []
    for mode in ("last","before_stop","after_stop","never"):
        with Delayed() as m:
            token = m.identity()
            def sample():
                return list(struct.unpack("<9I",read(m,m.offset,36)))
            m._exchange("cont")
            until(lambda:sample()[0]>0)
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
            for n in range(3):
                if n==2 and mode=="last":
                    write(m,m.offset+24,b"\x00")
                time.sleep(.06)
                trace.append(sample())
                decisions.append(completion(initial[2],[[x[2],x[7],x[3],x[8]] for x in trace]))
                if decisions[-1]!="wait":
                    break
            require(decisions==["wait","wait","complete" if mode=="last" else "isolate"],trace)
            if mode=="before_stop":
                write(m,m.offset+24,b"\0")
                until(lambda:sample()[7]==1)
            m._exchange("stop")
            fence = sample()
            require(not m._exchange("query-status")["running"],"fence")
            if mode=="after_stop":
                write(m,m.offset+24,b"\0")
                time.sleep(.04)
                require(sample()[7]==0,"completed while paused")
                # Only this disposable child runs in quarantine. No new request.
                m._exchange("cont")
                until(lambda:sample()[7]==1)
                time.sleep(.06)
                m._exchange("stop")
            final = sample()
            require(token==m.identity() and not m._exchange("query-status")["running"],"identity")
            require(fence[7]==int(mode in ("last","before_stop")) and final[2:4]==[1,30]
                    and final[7:]==([0,1<<30] if mode=="never" else [1,0]),(fence,final))
            disposition = "accepted" if decisions[-1]=="complete" else (
                "late_retired" if final[7] else "unresolved_retired")
        require(m.retired,"retirement")
        rows.append([mode,token,pending,paused,held,trace,decisions,fence,final,disposition,m.events,m.retired])
    return finish(m,rows)


if __name__=="__main__":
    print(json.dumps({"frames":frames,"pci":pci,"arm":arm}[sys.argv[1]](),sort_keys=True))
