"""Original fixed x86 IRQ fixture: isolated controller-loss, stale, unseen panels.

Only the evaluator controls the disposable guest. The controller reads a
retained snapshot and calls the existing frozen finite-hypothesis actor.
This is same-host experimental evidence, not a sandbox or native admission.
"""
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import sqlite3
import subprocess
import sys
import tempfile

from experiments.blind.run import Witness, actor, validate
from experiments.continuity.run import trace, value, require, read, write, until
from experiments.retained.run import call

ACTOR = Path(__file__).resolve().parents[1]/"blind"/"actor.py"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decide(s, expected):
    if s["key"] != expected:
        return {"proposal":"unknown", "answer":"unknown", "history":[], "cost":0,
                "reason":"snapshot-key-mismatch"}
    packet = s["packet"]
    history = packet["history"]
    cost = 0
    used = set()
    for _ in range(4):
        action, name = actor(ACTOR, packet)
        if action == "answer":
            proposal = name
            break
        require(action=="read" and name not in used and name in packet["catalog"], "actor request")
        used.add(name)
        field, price = packet["catalog"][name]
        cost += price
        require(cost <= packet["budget"], "actor budget")
        stamp = packet["request"]-1 if s["stale_stamp"] and field==2 else packet["request"]
        history.append([name,stamp,s["values"][field]])
    else:
        raise ValueError("unbounded actor")
    answer = validate(proposal,s["visible"],expected,s["inode"],expected[-1],s["before"])
    return {"proposal":proposal,"answer":answer,"history":history,"cost":cost,"reason":"witness-veto" if answer!=proposal else "actor"}


def controller(snapshot, dbfile, expected, digest, phase):
    raw = Path(snapshot).read_bytes()
    require(sha(raw)==digest, "snapshot digest mismatch")
    outcome = decide(json.loads(raw),expected)
    payload = encode(outcome)
    key = encode(expected)
    db = sqlite3.connect(dbfile)
    db.execute("PRAGMA synchronous=FULL")
    prior = db.execute("SELECT digest,payload FROM decisions WHERE k=?",(key,)).fetchone()
    if prior is not None:
        require(prior==(digest,payload),"replay conflict")
        db.close()
        return
    db.execute("INSERT INTO decisions VALUES (?,?,?)",(key,digest,payload))
    if phase=="before":
        os.kill(os.getpid(),signal.SIGKILL)
    db.commit()
    if phase=="after":
        os.kill(os.getpid(),signal.SIGKILL)
    db.close()


def ledger(path):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT k,digest,payload FROM decisions").fetchall()


def invoke(snapshot,db,key,digest,phase):
    p = subprocess.run([sys.executable,"-B","-m","experiments.release_blind.run","--controller"],
                       input=encode([str(snapshot),str(db),key,digest,phase]),
                       text=True,capture_output=True,timeout=10)
    require(not p.stderr,(phase,p.stderr))
    return p.returncode


def capture(m,rng,epoch,gate,count,mode,old):
    uid = rng.randrange(1<<50)
    names = rng.sample(range(100,999),3)
    costs = [1,2,2] if rng.randrange(2)==0 else [2,1,2]
    models = [["quiet",0,0],["omitted",8,0],["stored",8,8]]
    rng.shuffle(models)
    packet = dict(request=uid,models=models,
                  catalog={str(names[i]):[i,costs[i]] for i in rng.sample(range(3),3)},budget=5,history=[])
    pos,start = m.port.stat().st_size,m.tap.stat().st_size
    before = value(m,m.sensor)
    write(m,0x524,bytes([gate]))
    write(m,0x531,bytes([epoch,252]))
    write(m,0x530,bytes([count]))
    until(lambda:read(m,0x530,1)==b"\x00")
    key = m.identity()+[uid,epoch]
    inode = m.tap.stat().st_ino
    writer,_ = call(m,"capture",key,[[str(m.tap),start]])
    reader,original = call(m,"load",key)
    require(writer!=reader and original is not None,"capture reader")
    wire,tap = m.port.read_bytes()[pos:],m.tap.read_bytes()[start:]
    after = value(m,m.sensor)
    marker,delta = int(gate!=3),int(gate==1)
    frame = bytes([66,1,73] if marker else [0,73])
    expected_wire = b"".join(bytes([253,epoch,(252+i)%256])+frame for i in range(count))
    expected_tap = b"".join(bytes([epoch,marker,(before+(i+1)*delta)%256]) for i in range(count))
    require(wire==expected_wire and tap==expected_tap and after-before==count*delta,"guest oracle")
    require(original==[key,[[inode,tap.hex()]]],"retained bytes")
    visible = old["original"] if mode=="stale-witness" else original
    snapshot = dict(key=key,packet=packet,values=[wire.count(b"B"),after-before,[sum(tap[1::3]),(tap[-1]-before)%256]],
                    visible=visible,inode=inode,before=before,stale_stamp=mode=="stale-stamp")
    return dict(mode=mode,gate=gate,count=count,key=key,wire=wire.hex(),tap=tap.hex(),before=before,after=after,
                original=original,observer_pids=[writer,reader],snapshot=snapshot)


def run(lane,out):
    seed = int.from_bytes(os.urandom(6),"big")
    rng = random.Random(seed)
    plans = {
        "controller":[("clean",1,8),("before",9,8),("after",3,8),("before",1,8),("after",9,8),("restore",1,8)],
        "stale":[("clean",1,8),("stale-snapshot",9,8),("stale-witness",1,8),("stale-stamp",9,8),("restore",1,8)],
        "unseen":[("clean",1,8),("unseen",1,4),("unseen",9,6),("unseen",1,6),("unseen",9,4),("restore",9,8)]
    }[lane]
    # Keep the initial control and restoration fixed; randomize intervening assignments.
    mid=plans[1:-1]
    rng.shuffle(mid)
    plans=plans[:1]+mid+plans[-1:]
    m= Witness()
    m.moved=True
    report=dict(lane=lane,seed=seed,actor_sha256=sha(ACTOR.read_bytes()),rows=[],
                checkout=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                qemu=subprocess.check_output(["qemu-system-x86_64","--version"],text=True).splitlines()[0],
                run=os.environ.get("GITHUB_RUN_ID"),attempt=os.environ.get("GITHUB_RUN_ATTEMPT"))
    with tempfile.TemporaryDirectory() as temp,m:
        root=Path(temp)
        identity=m.identity()
        m._exchange("cont")
        for epoch,(mode,gate,count) in enumerate(plans,1):
            old=report["rows"][-1] if report["rows"] else None
            row=capture(m,rng,epoch,gate,count,mode,old)
            snapshot=old["snapshot"] if mode=="stale-snapshot" else row["snapshot"]
            path=root/f"{epoch}.json"
            path.write_text(encode(snapshot))
            path.chmod(0o400)
            digest=sha(path.read_bytes())
            db=root/f"{epoch}.db"
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE decisions(k TEXT PRIMARY KEY,digest TEXT,payload TEXT)")
            phase=mode if mode in ("before","after") else "normal"
            rc=invoke(path,db,row["key"],digest,phase)
            first=ledger(db)
            require(rc==(-9 if phase!="normal" else 0) and len(first)==(0 if phase=="before" else 1),"controller boundary")
            for _ in range(2):
                require(invoke(path,db,row["key"],digest,"normal")==0,"controller recovery")
            final=ledger(db)
            require(len(final)==1 and final[0][:2]==(encode(row["key"]),digest),"ledger binding")
            if first:
                require(first==final,"duplicate or changed decision")
            result=json.loads(final[0][2])
            wanted="unknown" if mode.startswith("stale") or mode=="unseen" else {1:"stored",3:"quiet",9:"omitted"}[gate]
            require(result["answer"]==wanted and sha(path.read_bytes())==digest and m.identity()==identity,"outcome/binding")
            if mode=="unseen":
                require(result["proposal"]=="unknown","unseen raw proposal")
            row.update(delivered=snapshot,delivered_sha256=digest,first_exit=rc,first_rows=len(first),
                       final_rows=len(final),fresh_replays=2,result=result)
            report["rows"].append(row)
            out.write_text(encode(report)+"\n")
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
        report.update(info=trace(m,"x86"),events=m.events,identity=identity)
    require(m.retired,"guest retirement")
    report["retired"]=m.retired
    out.write_text(encode(report)+"\n")
    print("RESULT="+encode(report))


if __name__=="__main__":
    if sys.argv[1]=="--controller":
        controller(*json.load(sys.stdin))
    else:
        run(sys.argv[1],Path(sys.argv[2]))
