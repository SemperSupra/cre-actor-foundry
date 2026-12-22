"""Functional diagnosis of the two original timer fixtures only."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
from experiments.intent.run import Delayed
from experiments.window import run as lab
from experiments.window.run import read, write, require, until


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locate(arch,code):
    # Reject ambiguous or unfamiliar instruction neighborhoods.
    hits = []
    for i,(_,op) in enumerate(code):
        if arch=="x86" and op=="mov $0x42,%al":
            seq = code[i:i+7]
            if len(seq)!=7:
                continue
            ops = [x[1] for x in seq]
            dst = re.fullmatch(r"incl (0x[0-9a-f]+)",ops[5])
            if (ops[1:4]==["out %al,$0xe9","inc %ah","testb $0x8,0x524"]
                    and ops[4]==f"jne 0x{seq[6][0]:x}" and dst):
                hits.append((int(dst[1],16),seq))
        if arch=="arm" and op=="str w9,[x2,#16]":
            seq = code[i-2:i+7]
            if len(seq)!=9:
                continue
            ops = [x[1] for x in seq]
            dst = re.fullmatch(r"str w12,\[x0,#(\d+)\]",ops[-1])
            if (ops[0]=="ldrb w13,[x0,#24]" and ops[1].startswith("cbnz w13,")
                    and ops[3:6]==["dsb sy","ldr w12,[x1,#768]","str w12,[x0,#32]"]
                    and dst and ops[-3]==f"ldr w12,[x0,#{dst[1]}]"
                    and ops[-2] in ("add w12,w12,#0x1","add w12,w12,#1")):
                hits.append((int(dst[1]),seq))
    return hits[0] if len(hits)==1 else None


def inspect(m,root,args,arch):
    x86 = arch=="x86"
    tool = Path(shutil.which("objdump" if x86 else "aarch64-linux-gnu-objdump"))
    image = Path(args[args.index("-bios")+1])
    raw = root/"idle.bin" if x86 else image
    require(image.read_bytes().startswith(raw.read_bytes()),"image mismatch")
    cmd = [tool,"-D","-b","binary","-m","i8086" if x86 else "aarch64",
           "--adjust-vma=0xf0000" if x86 else "--adjust-vma=0","--no-show-raw-insn",raw]
    output = subprocess.check_output(cmd,text=True,timeout=5)
    code = []
    for line in output.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+(.+)",line)
        if match:
            code.append([int(match[1],16)," ".join(match[2].split()).replace(", ",",")])
    result = locate(arch,code)
    require(result is not None,code[-30:])
    offset,seq = result
    require(offset in ((0x528,0x540) if x86 else (28,40)),"outside fixture")
    require(locate(arch,code+code) is None and locate(arch,[]) is None,"ambiguity")
    drop = seq[5 if x86 else -1][0]
    require(locate(arch,[r for r in code if r[0]!=drop]) is None,"missing store")
    m.sensor = offset
    m.trace = root/"translation.log"
    m.info = dict(tool=tool.name,version=subprocess.check_output([tool,"--version"],text=True).splitlines()[0],
                  tool_sha=digest(tool),bios=digest(image),code=raw.read_bytes().hex(),site=seq,offset=offset)
    return args+["-d","in_asm","-D",str(m.trace)]


class Timer(lab.Framed):
    def _fixture(self,root):
        saved = lab.FRAME
        try:
            if self.moved:
                lab.FRAME = saved.replace("incl 0x528","incl 0x540")
            return inspect(self,root,super()._fixture(root),"x86")
        finally:
            lab.FRAME = saved


class Interrupt(Delayed):
    def _fixture(self,root):
        args = super()._fixture(root)
        if self.moved:
            src = root/"pair.s"
            src.write_text(src.read_text().replace("[x0,#28]","[x0,#40]"))
            obj = root/"pair.o"
            subprocess.run(["aarch64-linux-gnu-as",src,"-o",obj],check=True)
            subprocess.run(["aarch64-linux-gnu-objcopy","-O","binary",obj,root/"pair.bin"],check=True)
        return inspect(self,root,args,"arm")


def value(m,offset):
    return struct.unpack("<I",read(m,offset,4))[0]


def timer(m):
    rows = []
    for epoch,gate in enumerate((1,9,3,1),1):
        write(m,0x524,bytes([gate]))
        write(m,0x531,bytes([epoch,252]))
        pos = m.port.stat().st_size
        before = value(m,m.sensor)
        write(m,0x530,b"\x08")
        until(lambda:read(m,0x530,1)==b"\0")
        wire = m.port.read_bytes()[pos:]
        after = value(m,m.sensor)
        markers = wire.count(b"B")
        effect = after-before
        answer = {(8,8):"stored",(8,0):"marker only",(0,0):"quiet"}.get((markers,effect),"unknown")
        require(answer=={1:"stored",9:"marker only",3:"quiet"}[gate],(wire,answer))
        rows.append([gate,wire.hex(),before,after,value(m,0x528),answer])
    return rows


def interrupt(m):
    rows = []
    p = m.offset
    until(lambda:value(m,p)>0)
    def sample():
        return [value(m,p+i) for i in (8,12,32,m.sensor,28)]
    for i,hold in enumerate((0,1,0)):
        write(m,p+16,struct.pack("<III",0,1,hold))
        write(m,p+4,b"\1")
        until(lambda:value(m,p+16)==1<<30)
        write(m,p+4,b"\0")
        write(m,p+20,b"\0")
        until(lambda:value(m,p+8)==i+1 and (hold or value(m,p+m.sensor)==i+1))
        first = sample()
        answer = "active" if first[:4]==[i+1,30,1<<30,i] else (
            "ended" if first[:4]==[i+1,30,0,i+1] else "unknown")
        require(answer==("active" if hold else "ended"),first)
        if hold:
            time.sleep(.05)
            require(sample()==first,"unstable")
            write(m,p+24,b"\0")
        until(lambda:value(m,p+m.sensor)==i+1)
        final = sample()
        require(final[:4]==[i+1,30,0,i+1],final)
        rows.append([hold,first,answer,final])
    return rows


def translated(arch,info,blocks):
    base = 0xf0000 if arch=="x86" else 0
    code = bytes.fromhex(info["code"])
    start = info["site"][0][0]
    end = info["site"][-1][0]+(2 if arch=="x86" else 4)
    covered = set()
    for pc,data in blocks:
        raw = bytes.fromhex(data)
        if pc<base or code[pc-base:pc-base+len(raw)]!=raw:
            return False
        covered.update(range(pc,pc+len(raw)))
    return set(range(start,end))<=covered


def run(arch,moved):
    machine = Timer() if arch=="x86" else Interrupt()
    machine.moved = moved
    with machine as m:
        identity = m.identity()
        m._exchange("cont")
        rows = timer(m) if arch=="x86" else interrupt(m)
        m._exchange("stop")
        require(identity==m.identity() and not m._exchange("query-status")["running"],"binding")
        log = m.trace.read_text()
        # On this QEMU build OBJD-T reports a start PC and the entire block.
        first = m.info["site"][0][0]
        end = m.info["site"][-1][0]+(2 if arch=="x86" else 4)
        blocks = sorted({(int(pc,16),data) for pc,data in re.findall(
            r"^0x([0-9a-fA-F]+):[ \t]*\nOBJD-T: ([0-9a-fA-F]+)$",log,re.M)
            if int(pc,16)<end and int(pc,16)+len(data)//2>first})
        require(translated(arch,m.info,blocks),(blocks,log[-600:]))
        corrupt = [(pc,bytes([int(data[:2],16)^1]).hex()+data[2:]) for pc,data in blocks]
        require(not translated(arch,m.info,corrupt) and not translated(arch,m.info,[]),"trace controls")
    require(m.retired,"retirement")
    return dict(m.info,blocks=blocks,identity=identity,rows=rows,events=m.events,retired=m.retired,qemu=m.version)


if __name__=="__main__":
    print(json.dumps([run(sys.argv[1],moved) for moved in (False,True)],sort_keys=True))
