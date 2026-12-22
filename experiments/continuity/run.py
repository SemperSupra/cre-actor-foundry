"""Continuity controls on disposable firmware and temporary SQLite copies."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from experiments.diagnose.run import Timer, Interrupt, translated, value
from experiments.retained.run import (Serial, Virtio, bound, call, completion,
                                      read, write, require, until)


def trace(m,arch):
    start = m.info["site"][0][0]
    end = m.info["site"][-1][0]+(2 if arch=="x86" else 4)
    blocks = sorted({(int(pc,16),data) for pc,data in re.findall(
        r"^0x([0-9a-fA-F]+):[ \t]*\nOBJD-T: ([0-9a-fA-F]+)$",m.trace.read_text(),re.M)
        if int(pc,16)<end and int(pc,16)+len(data)//2>start})
    require(translated(arch,m.info,blocks),"unverified sensor")
    return dict(m.info,blocks=blocks)


def db_state(path):
    db = sqlite3.connect(path)
    try:
        return [db.execute("PRAGMA integrity_check").fetchone()[0],
                db.execute("PRAGMA user_version").fetchone()[0],
                db.execute("SELECT COUNT(*) FROM log").fetchone()[0]]
    finally:
        db.close()


def frames():
    m = Timer()
    m.moved = True
    captures,checks = [],[]
    with tempfile.TemporaryDirectory() as external, m:
        token = m.identity()
        key = token+[7]
        anchor = Path(external)/"generation"
        db = m._ram.parent/"log.db"
        m._exchange("cont")
        for generation,gate in enumerate((1,9),1):
            # Reuse the same epoch and identical wire bytes across generations.
            pos = m.port.stat().st_size
            write(m,0x524,bytes([gate]))
            write(m,0x531,bytes([7,252]))
            initial = value(m,m.sensor)
            write(m,0x530,b"\x08")
            until(lambda:read(m,0x530,1)==b"\0")
            delta = value(m,m.sensor)-initial
            require(delta==(8 if generation==1 else 0),delta)
            _,record = call(m,"capture",key,[[str(m.port),pos]])
            con = sqlite3.connect(db)
            con.execute(f"PRAGMA user_version={generation}")
            con.execute("CREATE TABLE effect(delta INTEGER)")
            con.execute("INSERT INTO effect VALUES (?)",(delta,))
            con.commit()
            con.close()
            db.rename(db.with_suffix(f".g{generation}"))
            anchor.write_text(str(generation))
            captures.append([generation,gate,record,delta])
        m._exchange("stop")
        require(captures[0][2]==captures[1][2] and token==m.identity(),"fixture")
        for mode,gen in (("current",2),("rollback",1),("missing",2),("joint",1),("restore",2)):
            shutil.copyfile(db.with_suffix(f".g{gen}"),db)
            state = db_state(db)
            _,record = call(m,"load",key)
            old = bound(record,key,[m.port.stat().st_ino],[captures[-1][2][1][0][1]])
            con = sqlite3.connect(db)
            delta = con.execute("SELECT delta FROM effect").fetchone()[0]
            con.close()
            floor = None if mode=="missing" else 1 if mode=="joint" else int(anchor.read_text())
            result = delta if old and state==["ok",floor,1] else None
            require(old and result=={"current":0,"restore":0,"joint":8}.get(mode),mode)
            checks.append([mode,state,old,delta,floor,result])
        info = trace(m,"x86")
    require(m.retired,"retirement")
    return dict(token=token,captures=captures,checks=checks,info=info,events=m.events,retired=m.retired)


class Reuse:
    def _fixture(self,root):
        args = super()._fixture(root)
        for i,path in enumerate(self.paths):
            args = [x.replace(str(path),str(self.shared[i])) for x in args]
        self.paths = self.shared
        return args


class Uart(Reuse,Serial):
    pass


class Console(Reuse,Virtio):
    pass


def pci():
    rows = []
    for kind,cls in (("uart",Uart),("virtio",Console)):
        with tempfile.TemporaryDirectory() as tmp:
            sinks = [Path(tmp)/name for name in ("target","decoy")]
            for p in sinks:
                p.touch()
            ids = [p.stat().st_ino for p in sinks]
            for i,slots in enumerate(([7,15],[7,15],[15,7],[7,15])):
                m = cls(slots,7,81)
                m.shared = sinks
                with m:
                    token = m.identity()
                    key = token+[7,81]
                    require(all(p.stat().st_size==0 for p in sinks),"old data")
                    m._exchange("cont")
                    until(lambda:read(m,0x680,1)==b"\1")
                    time.sleep(.04)
                    m._exchange("stop")
                    size = int.from_bytes(read(m,0x684,2),"little")
                    _,record = call(m,"capture",key,[[str(p),0] for p in sinks])
                    raw = [v for _,v in record[1]]
                    require(raw==(["","51"] if i==2 else ["51",""]) and bound(record,key,ids,raw),record)
                    if i==0:
                        first = record
                    # Re-evaluate the entire first receipt on each new session.
                    weak = first[0][-2:]==key[-2:] and first[1]==list(map(list,zip(ids,["51",""])))
                    replay = bound(first,key,ids,["51",""])
                    fresh = bound(record,key,ids,["51",""])
                    require(weak and replay==(i==0) and fresh==(i!=2) and m.identity()==token,"replay")
                require(m.retired,"retirement")
                rows.append([kind,i,slots,record,weak,replay,fresh,size,m.events,m.retired])
    return rows


def observer(path,token,samples,phase):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("CREATE TABLE log(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
    db.commit()
    decision = completion(0,[[s[2],s[7],s[3],s[8]] for s in samples])
    db.execute("INSERT INTO log VALUES (?,?)",(json.dumps(token),json.dumps(decision)))
    if phase=="before":
        os.kill(os.getpid(),signal.SIGKILL)
    db.commit()
    if phase=="after":
        os.kill(os.getpid(),signal.SIGKILL)
    db.close()


def arm():
    rows = []
    for phase in ("normal","before","after"):
        m = Interrupt()
        m.moved = True
        with m:
            token = m.identity()
            p = m.offset
            def snapshot():
                return [value(m,p+i) for i in (0,4,8,12,16,20,24,m.sensor,32)]
            m._exchange("cont")
            until(lambda:value(m,p)>0)
            write(m,p+20,b"\1\0\0\0\1")
            write(m,p+4,b"\1")
            until(lambda:value(m,p+16)==1<<30)
            write(m,p+4,b"\0")
            write(m,p+20,b"\0")
            until(lambda:value(m,p+8)==1)
            samples = []
            for _ in range(3):
                time.sleep(.03)
                samples.append(snapshot())
            require(samples[0]==samples[1]==samples[2] and samples[0][7:]==[0,1<<30],samples)
            db = m._ram.parent/"log.db"
            result = subprocess.run([sys.executable,"-B","-m","experiments.continuity.run","observer"],
                                    input=json.dumps([str(db),token,samples,phase]),text=True,timeout=5)
            journal = Path(str(db)+"-journal").exists()
            state = db_state(db)
            _,decision = call(m,"load",token)
            require(result.returncode==(0 if phase=="normal" else -9) and journal==(phase=="before"),phase)
            require(state==["ok",0,int(phase!="before")] and decision==(None if phase=="before" else "isolate"),state)
            require(snapshot()==samples[-1],"guest drift")
            write(m,p+24,b"\0")
            until(lambda:value(m,p+m.sensor)==1)
            time.sleep(.04)
            m._exchange("stop")
            final = snapshot()
            answers = [call(m,"recover",token,final)[1] for _ in range(2)]
            require(answers==(["reject","reject"] if phase=="before" else ["late","duplicate"]),answers)
            require(final[2:4]==[1,30] and final[7:]==[1,0] and token==m.identity(),"effect")
            info = trace(m,"arm")
        require(m.retired,"retirement")
        rows.append([phase,token,samples,result.returncode,journal,state,decision,final,answers,info,m.events,m.retired])
    return rows


if __name__=="__main__":
    if sys.argv[1]=="observer":
        observer(*json.load(sys.stdin))
    else:
        print(json.dumps(dict(sqlite=sqlite3.sqlite_version,rows={"frames":frames,"pci":pci,"arm":arm}[sys.argv[1]]()),
                         sort_keys=True))
