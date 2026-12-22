"""Disposable TCG probes with a separate recorder and restartable observer."""
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
import struct
import subprocess
import sys
import time
from experiments.effect.run import (Tap, Serial, Stream, Delayed, decide, corroborate,
                                    confirm, PIN, require, read, write, until, finish)
from experiments.intent.policy import completion


def worker(db,op,token,arg):
    # Inserts commit before the worker exits. No delivery report enters capture.
    con = sqlite3.connect(db)
    con.execute("PRAGMA synchronous=FULL")
    con.execute("CREATE TABLE IF NOT EXISTS log (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
    key = json.dumps(token)
    def get(k):
        row = con.execute("SELECT v FROM log WHERE k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else None
    def add(k,v):
        con.execute("INSERT INTO log VALUES (?,?)",(k,json.dumps(v)))
        con.commit()
        return get(k)
    if op=="capture":
        records = []
        for path,pos in arg:
            with open(path,"rb") as f:
                f.seek(pos)
                records.append([os.fstat(f.fileno()).st_ino,f.read().hex()])
        value = add(key,[token,records])
    elif op=="load":
        value = get(key)
    elif op=="decide":
        value = add(key,completion(0,[[x[2],x[7],x[3],x[8]] for x in arg]))
    elif op=="recover":
        decision = get(key)
        prior = get(key+"/end")
        if decision not in ("isolate","complete") or arg[2:4]!=[1,30] or arg[7:] not in ([1,0],[0,1<<30]):
            value = "reject"
        elif prior is not None:
            value = "duplicate" if prior==arg else "reject"
        elif arg[7]==0:
            value = "unresolved" if decision=="isolate" else "reject"
        else:
            add(key+"/end",arg)
            value = "accepted" if decision=="complete" else "late"
    else:
        raise ValueError(op)
    con.close()
    return [os.getpid(),value]


def call(m,op,token,arg=None):
    cmd = [sys.executable,"-B","-m","experiments.retained.run","worker"]
    data = json.dumps([str(m._ram.parent/"log.db"),op,token,arg])
    return json.loads(subprocess.check_output(cmd,input=data,text=True,timeout=5))


def bound(saved,token,inodes,shown):
    return (saved is not None and saved[0]==token and [x[0] for x in saved[1]]==inodes
            and [x[1] for x in saved[1]]==shown)


def frames():
    rows = []
    pos = 0
    with Tap() as m:
        token = m.identity()
        m._exchange("cont")
        for epoch,mode in enumerate("ok joint absent stale restore common separate triple lost recover".split(),1):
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
            key = token+[epoch]
            inode = m.tap.stat().st_ino
            pid,original = call(m,"capture",key,[[str(m.tap),pos]])
            tap = original[1][0][1]
            pos += len(tap)//2
            require(tap==((bytes([epoch])+(b"" if gate==3 else b"B"))*8).hex(),tap)
            joint = mode in ("joint","triple")
            wire = raw.replace(b"B\x01I",b"\x00I") if joint else raw
            count = [epoch,8,0] if joint else receipt
            shown = None if mode=="absent" else rows[-1][7] if mode=="stale" else (
                bytes([epoch]*8).hex() if mode=="triple" else tap)
            old = decide(wire,epoch,[before[k]!=after[k] for k in (0,2)],count)
            baseline = corroborate(old,epoch,shown)
            reader,saved = call(m,"load",key+([0] if mode=="lost" else []))
            answer = baseline if bound(saved,key,[inode],[shown]) else "unknown"
            require(pid!=reader and (mode!="triple" or baseline=="shared stop"),mode)
            expected = {"common":"shared stop","separate":"separate","triple":"unknown","lost":"unknown",
                        "joint":"unknown","absent":"unknown","stale":"unknown"}.get(mode,"missing store")
            require(answer==expected and (not joint or old=="shared stop") and token==m.identity(),(mode,old,answer))
            rows.append([mode,before,after,raw.hex(),wire.hex(),receipt,count,tap,shown,old,answer,m.identity(),original,saved,baseline,[pid,reader]])
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
    return finish(m,rows)


class Virtio(Serial):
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
mov $5,%ax
out %ax,%dx
mov $0xc012,%dx
xor %al,%al
out %al,%dx
mov $1,%al
out %al,%dx
mov $3,%al
out %al,%dx
mov $0xc004,%dx
xor %eax,%eax
out %eax,%dx
mov $0xc00e,%dx
mov $1,%ax
out %ax,%dx
mov $0xc00c,%dx
in %dx,%ax
mov %ax,0x684
cmp $256,%ax
ja halt
test %ax,%ax
jz halt
shl $4,%ax
add $0x3000,%ax
mov %ax,%di
movl $0x6000,0x3000
movl $1,0x3008
movb $0x{self.nonce:x},0x6000
mov $0xc008,%dx
mov $3,%eax
out %eax,%dx
mov $0xc012,%dx
mov $7,%al
out %al,%dx
movw $0,4(%di)
movw $1,2(%di)
mov $0xc010,%dx
mov $1,%ax
out %ax,%dx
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
                         f"virtio-serial-pci,id=u{i},disable-modern=on,disable-legacy=off,bus=pcie.0,addr={slot:x}.0",
                         "-device",f"virtconsole,bus=u{i}.0,chardev=c{i},nr=0"])
        return args


def pci():
    source = (Path(__file__).parents[1]/"intent"/"slots.json").read_bytes()
    require(hashlib.sha256(source).hexdigest()==PIN,"intent")
    rows = []
    challenges = random.Random(190721).sample(range(33,127),16)
    modes = "clean concealed absent stale drift conflict triple restore".split()
    for j,(kind,mode) in enumerate((k,m) for k in ("uart","virtio") for m in modes):
        i = j%8
        pair = json.loads(source)["slots"][i]
        goal,other = pair
        slots = pair[::-1] if mode in ("concealed","drift","triple") else pair
        nonce = challenges[j]
        with (Serial if kind=="uart" else Virtio)(slots,goal,nonce) as m:
            token = m.identity()
            table = {d["qdev_id"]:d["slot"] for b in m._exchange("query-pci") for d in b["devices"]
                     if d.get("qdev_id") in ("u0","u1")}
            require(table==dict(zip(("u0","u1"),slots)),table)
            ids = [x.stat().st_ino for x in m.paths]
            key = token+[goal,nonce]
            m._exchange("cont")
            until(lambda:read(m,0x680,1)==b"\x01")
            time.sleep(.04)
            m._exchange("stop")
            pid,original = call(m,"capture",key,[[str(x),0] for x in m.paths])
            raw = [x[1] for x in original[1]]
            size = int.from_bytes(read(m,0x684,2),"little")
            require(raw==([f"{nonce:02x}",""] if slots==pair else ["",f"{nonce:02x}"]),(kind,mode,raw,size))
            require(token==m.identity() and not m._exchange("query-status")["running"],"binding")
            # Deliberately replay agreement as synthetic inputs to the new rule.
            views = [slots[0]]*3 if mode=="drift" else [other,goal,goal] if mode=="conflict" else [goal]*3
            shown = None if mode=="absent" else rows[-1][4] if mode=="stale" else raw[::-1] if mode=="triple" else raw
            baseline = confirm(goal,views,nonce,shown)
            reader,saved = call(m,"load",key)
            answer = baseline if bound(saved,key,ids,shown) else None
            checks = [bound(saved,key,ids[::-1],raw),bound(saved,key[:-1]+[0],ids,raw),
                      bound(saved,[0]+key[1:],ids,raw),bound(None,key,ids,raw)]
            require(not any(checks) and pid!=reader and (mode!="triple" or baseline==goal),mode)
            require(answer==(goal if mode in ("clean","restore") else None),mode)
        require(m.retired,"retirement")
        rows.append([mode,token,table,views,raw,shown,answer,m.events,m.retired,kind,nonce,original,saved,baseline,[pid,reader],checks,size])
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
            pid,decision = call(m,"decide",token,trace)
            require(decision==decisions[-1],"decision")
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
            first,disposition = call(m,"recover",token,final)
            second,repeated = call(m,"recover",token,final)
            third,wrong = call(m,"recover",token+[1],final)
            fourth,prior = call(m,"load",token)
            pids = [pid,first,second,third,fourth]
            require(len(set(pids))==5 and wrong=="reject" and prior==decision,pids)
            require(disposition=={"last":"accepted","never":"unresolved"}.get(mode,"late"),mode)
            require(repeated==("unresolved" if mode=="never" else "duplicate"),repeated)
            require(sample()==final and token==m.identity(),"drift")
        require(m.retired,"retirement")
        rows.append([mode,token,pending,paused,held,trace,decisions,fence,final,disposition,m.events,m.retired,pids,decision,repeated,wrong,prior])
    return finish(m,rows)


if __name__=="__main__":
    if sys.argv[1]=="worker":
        print(json.dumps(worker(*json.load(sys.stdin))))
        sys.exit(0)
    print(json.dumps({"frames":frames,"pci":pci,"arm":arm}[sys.argv[1]](),sort_keys=True))
