"""Cross-job evidence checks. Only original, disposable guest fixtures."""
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
from experiments.continuity import run as prior
from experiments.continuity.run import (Timer, Interrupt, require, read, write,
                                        until, value, trace, call, bound, db_state)


def scope():
    return [os.environ[k] for k in ("GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA")]


def reference():
    # Separate job, original layout, no access to the recorder's database.
    m = Timer()
    m.moved = False
    observations = []
    with m:
        token = m.identity()
        m._exchange("cont")
        for generation,gate in PLAN:
            start = value(m,m.sensor)
            write(m,0x524,bytes([gate]))
            write(m,0x531,bytes([7,252]))
            write(m,0x530,b"\x08")
            until(lambda:read(m,0x530,1)==b"\0")
            observations.append([generation,start,value(m,m.sensor)])
        m._exchange("stop")
        require(token==m.identity() and observations==[[1,0,8],[2,8,8]],observations)
        info = trace(m,"x86")
    require(m.retired,"retirement")
    return dict(observations=observations,info=info,events=m.events,retired=m.retired)


def decide(current,record,witness):
    if not witness or witness[0]!=current:
        return None
    _,state,matched,effect,floor,_ = record
    if not matched or state!=["ok",floor,1] or witness[1:]!=[floor,effect]:
        return None
    return effect


# The requested checkpoint comes from this checkout's fixture plan, never the
# delivered recorder or reference. A different plan requires a different SHA.
PLAN = ((1,1),(2,9))


def requested(current,request,record,witness):
    if request is None or request[0]!=current or record[1][1]!=request[1]:
        return None
    return decide(current,record,witness)


def compare():
    authority = json.loads(os.environ["REFERENCE"])
    source = json.loads(os.environ["RECORDER"])
    current = scope()
    require(source[0]==authority[0]==current,"cross-run evidence")
    good = authority[1]
    stale = [[current[0],"0",current[2]],*good[1:]]
    checks = source[1]
    altered = list(checks[0])
    altered[3] = 8
    # Retain simultaneous rollback of all sources as a trust-boundary control.
    cases = [(r[0],r,good) for r in checks]+[
        ("absent",checks[0],None),("old_attempt",checks[0],stale),
        ("old_generation",checks[0],[current,1,8]),
        ("wrong_effect",altered,good),("all_stale",checks[3],[current,1,8])]
    result = [[mode,r,w,decide(current,r,w)] for mode,r,w in cases]
    require([x[3] for x in result]==[0,None,None,None,0,None,None,None,None,8],result)
    request = [current,PLAN[-1][0]]
    fixed = [[mode,r,w,request,requested(current,request,r,w)] for mode,r,w in cases]
    first = [current,PLAN[0][0]]
    for label,q in (("missing_request",None),("stale_request",[stale[0],1]),("first_control",first)):
        fixed.append([label,checks[3],[current,1,8],q,requested(current,q,checks[3],[current,1,8])])
    require([x[4] for x in fixed]==[0,None,None,None,0,None,None,None,None,None,None,None,8],fixed)
    return fixed


def pci():
    # Use the actual child receipts. Only the repeated process tuple and
    # boot generations are simulated. The sink inodes and byte are real.
    rows = prior.pci()
    cases = []
    for i,row in enumerate(rows):
        j = i%4
        first = rows[i-j][3]
        identity = first[0]
        ids = [r[0] for r in first[1]]
        fresh = [identity,row[3][1]]
        old_boot = [scope(),1]
        boot = [scope(),j+1]
        def accept(receipt,stamp):
            return stamp==boot and bound(receipt,identity,ids,["51",""])
        weak = bound(first,identity,ids,["51",""])
        outcomes = [weak,accept(first,old_boot),accept(fresh,boot),accept(fresh,None)]
        require(outcomes==[True,j==0,j!=2,False],outcomes)
        cases.append([row,identity,old_boot,boot,outcomes])
    return cases


def observer(path,token,final,phase):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    key = json.dumps(token)
    db.execute("BEGIN IMMEDIATE")
    require(db.execute("SELECT v FROM log WHERE k=?",(key,)).fetchone()==('"isolate"',),"no timeout")
    require(final[2:4]==[1,30] and final[7:]==[1,0],"not completed")
    db.execute("INSERT INTO log VALUES (?,?)",(key+"/end",json.dumps(final)))
    if phase=="before":
        os.kill(os.getpid(),signal.SIGKILL)
    db.commit()
    if phase=="after":
        os.kill(os.getpid(),signal.SIGKILL)
    db.close()


def ledger(db,token,final):
    state = db_state(db)
    with sqlite3.connect(db) as con:
        records = dict(con.execute("SELECT k,v FROM log"))
    con.close()
    key = json.dumps(token)
    return [state,json.loads(records[key]),records.get(key+"/end")==json.dumps(final)]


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
            prior.observer(db,token,samples,"normal")
            require(snapshot()==samples[-1] and call(m,"load",token)[1]=="isolate","not held")
            write(m,p+24,b"\0")
            until(lambda:value(m,p+m.sensor)==1)
            time.sleep(.04)
            m._exchange("stop")
            final = snapshot()
            require(final[2:4]==[1,30] and final[7:]==[1,0] and token==m.identity(),"effect")
            result = subprocess.run([sys.executable,"-B","-m","experiments.authority.run","observer"],
                                    input=json.dumps([str(db),token,final,phase]),text=True,timeout=5)
            journal = Path(str(db)+"-journal").exists()
            before = ledger(db,token,final)
            answers = []
            for _ in range(2):
                pid,label = call(m,"recover",token,final)
                answers.append([pid,label,ledger(db,token,final)])
            require(result.returncode==(0 if phase=="normal" else -9) and journal==(phase=="before"),phase)
            committed = [["ok",0,2],"isolate",True]
            require(before==([["ok",0,1],"isolate",False] if phase=="before" else committed),before)
            require([x[1] for x in answers]==["late" if phase=="before" else "duplicate","duplicate"],answers)
            require(answers[0][0]!=answers[1][0] and all(x[2]==committed for x in answers),answers)
            require(m.identity()==token and snapshot()==final and not m._exchange("query-status")["running"],"drift")
            info = trace(m,"arm")
        require(m.retired,"retirement")
        rows.append([phase,token,samples,final,result.returncode,journal,before,answers,info,m.events,m.retired])
    return rows


if __name__=="__main__":
    panel = sys.argv[1]
    if panel=="observer":
        observer(*json.load(sys.stdin))
    else:
        rows = {"frames":prior.frames,"reference":reference,"compare":compare,
                "pci":pci,"arm":arm}[panel]()
        if panel in ("reference","frames"):
            if panel=="reference":
                gen,start,end = rows["observations"][-1]
                payload = [scope(),gen,end-start]
            else:
                payload = rows["checks"]
            with open(os.environ["GITHUB_OUTPUT"],"a") as out:
                print("data="+json.dumps([scope(),payload],separators=(",",":")),file=out)
        print(json.dumps(dict(sqlite=sqlite3.sqlite_version,scope=scope(),rows=rows),sort_keys=True))
