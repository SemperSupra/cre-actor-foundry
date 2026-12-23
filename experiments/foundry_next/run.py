"""Original public x86 IRQ fixture: finite hypothesis generation and recovery.

Only the evaluator controls the disposable guest. Separate worker processes
learn/query/recover from synthetic observation data. No target, native
admission, independent administrative custody or general learning claim.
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

from experiments.blind.run import Witness
from experiments.continuity.run import trace, value, require, read, write, until
from experiments.retained.run import call

LABELS={1:"stored",3:"quiet",9:"omitted"}

def encode(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"))

def sha(b):
    return hashlib.sha256(b).hexdigest()

def capture(m,rng,epoch,segments):
    key=m.identity()+[rng.randrange(1<<50),epoch]
    pos,start=m.port.stat().st_size,m.tap.stat().st_size
    before=value(m,m.sensor)
    current=before
    expected_wire=bytearray()
    expected_tap=bytearray()
    seq=252
    write(m,0x531,bytes([epoch,seq]))
    for gate,n in segments:
        write(m,0x524,bytes([gate]))
        write(m,0x530,bytes([n]))
        until(lambda:read(m,0x530,1)==b"\x00")
        marker=int(gate!=3)
        delta=int(gate==1)
        for _ in range(n):
            current+=delta
            expected_wire.extend([253,epoch,seq]+([66,1,73] if marker else [0,73]))
            expected_tap.extend([epoch,marker,current%256])
            seq=(seq+1)%256
    wire=m.port.read_bytes()[pos:]
    tap=m.tap.read_bytes()[start:]
    after=value(m,m.sensor)
    require(wire==expected_wire and tap==expected_tap and after==current,"raw fixture")
    writer,_=call(m,"capture",key,[[str(m.tap),start]])
    reader,original=call(m,"load",key)
    require(writer!=reader and original==[key,[[m.tap.stat().st_ino,tap.hex()]]],"original")
    n=sum(x[1] for x in segments)
    obs=[wire.count(b"B"),after-before]
    witness=[sum(tap[1::3]),(tap[-1]-before)%256]
    require(obs==witness and len(tap)==3*n,"effect")
    return dict(key=key,segments=segments,n=n,before=before,after=after,wire=wire.hex(),
                tap=tap.hex(),original=original,observer_pids=[writer,reader],values=obs,witness=witness)

def worker(mode,args,expected=0):
    p=subprocess.run([sys.executable,"-B","-m","experiments.foundry_next.run","--"+mode],
                     input=encode(args),text=True,capture_output=True,timeout=10)
    require(p.returncode==expected and not p.stderr,(mode,p.returncode,p.stderr))
    return json.loads(p.stdout) if p.stdout else None

def learn(training):
    # Candidate language two affine integer functions per label. Two distinct
    # input counts are necessary; the learner receives only labeled examples.
    rules={}
    for label in sorted({r[0] for r in training}):
        rows=sorted((r[1],r[2]) for r in training if r[0]==label)
        require(len(rows)>=2 and rows[-1][0]!=rows[0][0],"not identifiable")
        x,a=rows[0]
        y,b=rows[-1]
        params=[]
        for i in range(2):
            slope,rem=divmod(b[i]-a[i],y-x)
            require(rem==0,"outside integer affine family")
            intercept=a[i]-slope*x
            require(all(v[i]==slope*n+intercept for n,v in rows),"inconsistent training")
            params.append([slope,intercept])
        rules[label]=params
    return rules

def predict(rules,n,values):
    matches=[label for label,params in rules.items()
             if [a*n+b for a,b in params]==values]
    return matches[0] if len(matches)==1 else "unknown"

def fixed(n,values):
    return predict({"stored":[[1,0],[1,0]],"quiet":[[0,0],[0,0]],
                    "omitted":[[1,0],[0,0]]},n,values)

def load_db(path,key):
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        return db.execute("SELECT digest,payload FROM entries WHERE k=?",(encode(key),)).fetchone()

def put_db(path,key,digest,payload,phase):
    db=sqlite3.connect(path)
    db.execute("PRAGMA synchronous=FULL")
    prior=db.execute("SELECT digest,payload FROM entries WHERE k=?",(encode(key),)).fetchone()
    if prior is not None:
        require(prior==(digest,payload),"conflicting replay")
        db.close()
        return
    db.execute("INSERT INTO entries VALUES (?,?,?)",(encode(key),digest,payload))
    if phase=="before": os.kill(os.getpid(),signal.SIGKILL)
    db.commit()
    if phase=="after": os.kill(os.getpid(),signal.SIGKILL)
    db.close()

def broker(spool,db,key,digest,phase):
    raw=Path(spool).read_bytes()
    record=json.loads(raw)
    require(sha(raw)==digest and record["key"]==key,"spool provenance")
    put_db(db,key,digest,encode(record),phase)

def controller(broker_db,db,key,digest,phase):
    row=load_db(broker_db,key)
    answer="unknown"
    if row is not None:
        require(row[0]==digest and sha(row[1].encode())==digest,"broker provenance")
        s=json.loads(row[1])
        require(s["key"]==key,"broker key")
        proposal=fixed(s["n"],s["values"])
        if s["values"]==s["witness"]: answer=proposal
    put_db(db,key,digest,encode(answer),phase)

def check_custody(path,key,digest):
    p=Path(path)
    if not p.exists(): return ["unknown","missing"]
    raw=p.read_bytes()
    if sha(raw)!=digest: return ["unknown","digest"]
    s=json.loads(raw)
    if s["key"]!=key: return ["unknown","key"]
    if s["values"]!=s["witness"]: return ["unknown","disagreement"]
    return [fixed(s["n"],s["values"]),"current"]

def initial_db(path):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE entries(k TEXT PRIMARY KEY,digest TEXT,payload TEXT)")

def count_rows(path):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT COUNT(*) FROM entries").fetchone()[0]

def snapshot(r):
    return {k:r[k] for k in ("key","n","values","witness","original")}

def g4(m,rng,root,emit):
    training=[]
    train=[(g,n) for g in (1,3,9) for n in (4,6)]
    rng.shuffle(train)
    epoch=0
    for gate,n in train:
        epoch+=1
        r=capture(m,rng,epoch,[[gate,n]])
        training.append([LABELS[gate],n,r["values"]])
        emit(dict(row=r,stage="training",label=LABELS[gate]))
    rules=worker("learn",training)
    require(set(rules)==set(LABELS.values()),"learned rules")
    tests=[([[g,n]],LABELS[g],"heldout") for g in (1,3,9) for n in (5,7)]
    tests += [([[1,2],[9,3]],"unknown","mixed"),([[3,2],[1,3]],"unknown","mixed")]
    rng.shuffle(tests)
    tests.append(([[1,8]],"stored","restore"))
    for parts,wanted,stage in tests:
        epoch+=1
        r=capture(m,rng,epoch,parts)
        proposal=worker("predict",[rules,r["n"],r["values"]])
        verdict=proposal if r["values"]==r["witness"] else "unknown"
        require(verdict==wanted,(stage,proposal,wanted))
        emit(dict(row=r,stage=stage,wanted=wanted,proposal=proposal,verdict=verdict,rules=rules))
    return dict(rules=rules,training=training)

def g5(m,rng,root,emit):
    plans=[("normal","normal",1,False),("before","before",9,False),
           ("before","after",1,False),("after","before",3,False),
           ("after","after",9,False),("before","before",1,True)]
    for epoch,(bp,cp,gate,loss) in enumerate(plans,1):
        r=capture(m,rng,epoch,[[gate,8]])
        s=snapshot(r)
        raw=encode(s).encode()
        digest=sha(raw)
        spool=root/f"spool{epoch}.json"
        spool.write_bytes(raw)
        bdb=root/f"broker{epoch}.db"
        cdb=root/f"controller{epoch}.db"
        initial_db(bdb); initial_db(cdb)
        key=r["key"]
        brc=-9 if bp!="normal" else 0
        crc=-9 if cp!="normal" else 0
        worker("broker",[str(spool),str(bdb),key,digest,bp],brc)
        bfirst=count_rows(bdb)
        require(bfirst==int(bp!="before"),"broker boundary")
        if loss:
            spool.unlink()
        else:
            worker("broker",[str(spool),str(bdb),key,digest,"normal"])
            require(spool.read_bytes()==raw,"spool changed")
        bfinal=count_rows(bdb)
        require(bfinal==int(not loss),"broker final")
        worker("controller",[str(bdb),str(cdb),key,digest,cp],crc)
        cfirst=count_rows(cdb)
        require(cfirst==int(cp!="before"),"controller boundary")
        for _ in range(2):
            worker("controller",[str(bdb),str(cdb),key,digest,"normal"])
        result=load_db(cdb,key)
        wanted="unknown" if loss else LABELS[gate]
        require(count_rows(cdb)==1 and result==(digest,encode(wanted)),"controller final")
        emit(dict(row=r,broker_phase=bp,controller_phase=cp,loss=loss,broker_exit=brc,controller_exit=crc,
                  broker_first=bfirst,broker_final=bfinal,controller_first=cfirst,controller_final=1,
                  fresh_controller_replays=2,snapshot_sha256=digest,verdict=wanted))
    return {}

def g6(m,rng,root,emit):
    old=None
    plans=[("clean",1),("stale",9),("rewrite",1),("missing",9),
           ("wrong-key",3),("disagreement",1),("restore",9)]
    for epoch,(mode,gate) in enumerate(plans,1):
        r=capture(m,rng,epoch,[[gate,8]])
        s=snapshot(r)
        current=encode(s).encode()
        digest=sha(current)
        supplied=current
        if mode=="stale": supplied=old
        if mode in ("rewrite","disagreement","wrong-key"):
            change=json.loads(current)
            if mode=="rewrite":
                change["values"]=[8,0]
                change["witness"]=[8,0]
            elif mode=="wrong-key": change["key"][-1]-=1
            else: change["witness"]=[0,0]
            supplied=encode(change).encode()
            # Negative controls for actual key/semantic check beyond digest.
            if mode!="rewrite": digest=sha(supplied)
        file=root/f"receipt{epoch}.json"
        if mode!="missing": file.write_bytes(supplied)
        result=worker("custody",[str(file),r["key"],digest])
        want={"clean":[LABELS[gate],"current"],"restore":[LABELS[gate],"current"],
              "stale":["unknown","digest"],"rewrite":["unknown","digest"],"missing":["unknown","missing"],
              "wrong-key":["unknown","key"],"disagreement":["unknown","disagreement"]}[mode]
        require(result==want,(mode,result))
        emit(dict(row=r,mode=mode,expected_digest=digest,supplied=None if mode=="missing" else json.loads(supplied),
                  verdict=result))
        old=current
    return {}

def run(lane,out):
    seed=int.from_bytes(os.urandom(6),"big")
    rng=random.Random(seed)
    m=Witness()
    m.moved=True
    report=dict(lane=lane,seed=seed,rows=[],checkout=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                run=os.environ.get("GITHUB_RUN_ID"),attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
                qemu=subprocess.check_output(["qemu-system-x86_64","--version"],text=True).splitlines()[0])
    def emit(row):
        report["rows"].append(row)
        out.write_text(encode(report)+"\n")
    with tempfile.TemporaryDirectory() as temp,m:
        identity=m.identity()
        m._exchange("cont")
        report.update({"g4":g4,"g5":g5,"g6":g6}[lane](m,rng,Path(temp),emit))
        require(m.identity()==identity,"guest identity")
        m._exchange("stop")
        require(not m._exchange("query-status")["running"],"stop")
        report.update(identity=identity,events=m.events,info=trace(m,"x86"))
    require(m.retired,"guest retirement")
    report["retired"]=m.retired
    out.write_text(encode(report)+"\n")
    print("RESULT="+encode(report))

if __name__=="__main__":
    arg=sys.argv[1]
    if arg.startswith("--"):
        a=json.load(sys.stdin)
        if arg=="--learn": print(encode(learn(a)))
        elif arg=="--predict": print(encode(predict(*a)))
        elif arg=="--broker": broker(*a)
        elif arg=="--controller": controller(*a)
        elif arg=="--custody": print(encode(check_custody(*a)))
        else: raise ValueError("unknown worker")
    else:
        run(arg,Path(sys.argv[2]))
