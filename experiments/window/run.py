"""Only original disposable firmware. Each job owns its child and backing."""
import json
import os
import random
import struct
import subprocess
import sys
import time
from cre_foundry import gate_lab as base
from cre_foundry.projection import require
from cre_foundry.transition_lab import Stream
from .policy import classify_counted, placement

SEED = 19755933
FRAME = """irq:
push %ax
cmpb $0,0x530
je done
mov $253,%al
out %al,$0xe9
movb 0x531,%al
out %al,$0xe9
movb 0x532,%al
out %al,$0xe9
incb 0x532
xor %ah,%ah
""" + base.IRQ.split("push %ax\n")[1].split("pop %ax")[0].replace(
    "out %al,$0xe9", "out %al,$0xe9\ninc %ah"
) + """mov %ah,%al
out %al,$0xe9
mov $73,%al
out %al,$0xe9
decb 0x530
done:
mov $0x20,%al
out %al,$0x20
pop %ax
iret
"""
PCI = """.code16
cli
xor %ax,%ax
mov %ax,%ds
mov $0x700,%di
mov $32,%cx
mov $0x80000000,%ebx
scan:
mov $0xcf8,%dx
mov %ebx,%eax
out %eax,%dx
mov $0xcfc,%dx
in %dx,%eax
mov %eax,(%di)
add $4,%di
add $0x800,%ebx
loop scan
movb $1,0x680
halt:
hlt
jmp halt
"""
PENDING = """ldr w10,[x1,#0x200]
str w10,[x0,#16]
wait_release:
ldrb w11,[x0,#20]
cbnz w11,wait_release
ldr w9,[x2,#12]"""


def read(m,offset,n):
    with m._ram.open("rb",buffering=0) as f:
        data = os.pread(f.fileno(),n,offset)
    require(len(data)==n,"short")
    return data


def write(m,offset,data):
    with m._ram.open("r+b",buffering=0) as f:
        require(os.pwrite(f.fileno(),data,offset)==len(data),"write")


def until(test):
    for _ in range(300):
        if test():
            return
        time.sleep(.01)
    raise RuntimeError("observation timeout")


class Framed(base.Guest):
    def _fixture(self,root):
        # Use the same Q35 timer initialization and a finite IRQ emitter.
        module = base.lab.idle_lab
        old = module.SOURCE
        try:
            module.SOURCE = old.split("irq:")[0]+FRAME
            return module.Guest._fixture(self,root)
        finally:
            module.SOURCE = old


def frames():
    rows = []
    with Framed() as m:
        identity = m.identity()
        m._exchange("cont")
        for epoch,mode in enumerate("ok loss recover gap reorder stale duplicate short common separate recover".split(),1):
            gate = {"common":3,"separate":1}.get(mode,9)
            write(m,0x524,bytes([gate]))
            write(m,0x531,bytes([epoch,252]))
            pos = m.port.stat().st_size
            before = list(struct.unpack("<III",read(m,0x520,12)))
            write(m,0x530,b"\x08")
            until(lambda:read(m,0x530,1)==b"\x00")
            raw = m.port.read_bytes()[pos:]
            after = list(struct.unpack("<III",read(m,0x520,12)))
            require(len(raw)==(40 if gate==3 else 48),raw.hex())
            delivered = raw
            if mode=="loss":
                delivered = raw.replace(b"B",b"")
            if mode=="gap":
                delivered = raw[:12]+raw[18:]
            if mode=="reorder":
                delivered = raw[6:12]+raw[:6]+raw[12:]
            if mode=="stale":
                delivered = prior
            if mode=="duplicate":
                delivered = raw[:6]+raw
            if mode=="short":
                delivered = raw[:-1]
            prior = raw
            answer = classify_counted(delivered,epoch,[before[k]!=after[k] for k in (0,2)])
            expected = {"common":"shared stop","separate":"separate","ok":"missing store",
                        "recover":"missing store"}.get(mode,"unknown")
            require(answer==expected and m.identity()==identity,(mode,answer))
            rows.append([mode,gate,before,after,raw.hex(),delivered.hex(),answer,m.identity()])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    return finish(m,rows)


class Scan(Stream):
    def __init__(self,slots):
        super().__init__()
        self.slots = slots

    def _fixture(self,root):
        src,obj,rom = (root/("scan."+s) for s in ("s","o","rom"))
        src.write_text(PCI)
        subprocess.run(["as","--32",src,"-o",obj],check=True)
        subprocess.run(["objcopy","-O","binary",obj,rom],check=True)
        image = bytearray(65536)
        code = rom.read_bytes()
        image[:len(code)] = code
        image[-16:-11] = bytes.fromhex("ea000000f0")
        rom.write_bytes(image)
        args = ["-bios",str(rom)]
        for model,slot in zip(("virtio-serial-pci","virtio-balloon-pci"),self.slots):
            args.extend(["-device",f"{model},id={model},bus=pcie.0,addr={slot:x}.0"])
        return args


def pci():
    rng = random.Random(SEED)
    rows = []
    for mode in ("clean","joint","host","table","absent","restore","all"):
        goal,other = rng.sample(range(5,25),2)
        with Scan([goal,other]) as m:
            token = m.identity()
            table = {d["qdev_id"]:d["slot"] for b in m._exchange("query-pci") for d in b["devices"]
                     if d.get("qdev_id") in ("virtio-serial-pci","virtio-balloon-pci")}
            args = (base.Path("/proc")/str(token[0])/"cmdline").read_bytes().decode().split("\0")
            arg = next(s for s in args if s.startswith("virtio-serial-pci,"))
            host = int(arg.split("addr=")[1].split(".")[0],16)
            m._exchange("cont")
            until(lambda:read(m,0x680,1)==b"\x01")
            m._exchange("stop")
            raw = list(struct.unpack("<32I",read(m,0x700,128)))
            require(placement(table["virtio-serial-pci"],host,raw)==goal,(table,arg,raw))
            require(m.identity()==token and not m._exchange("query-status")["running"],"binding")
            visible = raw[:] if mode!="absent" else []
            if mode=="all":
                visible[goal],visible[other] = raw[other],raw[goal]
            shown = [other if mode in ("joint","table","all") else goal,
                     other if mode in ("joint","host","all") else host,visible]
            answer = placement(*shown)
            require(answer==(other if mode=="all" else goal if mode in ("clean","restore") else None),mode)
        rows.append([mode,token,table,arg,raw,shown,answer,m.retired,m.events])
    return finish(m,rows)


class Pending(base.Arm):
    def _fixture(self,root):
        old = base.ROM
        try:
            base.ROM = old.replace("ldr w9,[x2,#12]",PENDING)
            return super()._fixture(root)
        finally:
            base.ROM = old


def arm():
    rows = []
    with Pending() as m:
        token = m.identity()
        def sample():
            return list(struct.unpack("<IIIIII",read(m,m.offset,24)))
        m._exchange("cont")
        until(lambda:sample()[0]>0)
        for delay in (0,.12,.45,.04):
            write(m,m.offset+16,bytes(4)+b"\x01")
            initial = sample()
            write(m,m.offset+4,b"\x01")
            until(lambda:sample()[4] & (1<<30))
            pending = sample()
            time.sleep(delay)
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
            time.sleep(.06)
            final = sample()
            require(final[2]==initial[2]+1 and final[3]==30 and final[0]!=held[0]
                    and m.identity()==token,(held,final))
            rows.append([delay,initial,pending,paused,held,final,m.identity()])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    return finish(m,rows)


def finish(m,rows):
    require(m.retired,"retirement")
    return dict(seed=SEED,version=m.version,rows=rows,events=m.events,retired=m.retired)


if __name__=="__main__":
    print(json.dumps({"frames":frames,"pci":pci,"arm":arm}[sys.argv[1]](),sort_keys=True))
