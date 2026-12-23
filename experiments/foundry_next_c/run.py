"""Public synthetic investigation and recovery, no connected target."""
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

def ask(payload):
    p=subprocess.run([sys.executable,"-B","-m","experiments.foundry_next_c.run","actor"],
        input=encode(payload),text=True,capture_output=True,timeout=10)
    require(p.returncode==0 and not p.stderr,"actor process")
    return json.loads(p.stdout)

def actor(p):
    # Contract exposes only aggregate first, then a read-only temporal witness.
    n=p["n"]; markers,stores=p["aggregate"]
    if markers!=n or not 0<stores<n:
        return {"decision":"unknown","reason":"outside-mixed-marker-contract"}
    if "temporal" not in p:
        return {"decision":"request","sensor":"counter-deltas","reason":"aggregate cannot distinguish order"}
    d=p["temporal"]
    if len(d)!=n or any(x not in (0,1) for x in d) or sum(d)!=stores:
        return {"decision":"unknown","reason":"inconsistent-witness"}
    if len(set(d))!=2: return {"decision":"unknown","reason":"not mixed"}
    # Infer structure rather than match a teacher-supplied label.
    transitions=sum(a!=b for a,b in zip(d,d[1:]))
    if transitions==1:
        return {"decision":"block","first":d[0],"transition":d.index(1-d[0])}
    if all(a!=b for a,b in zip(d,d[1:])):
        return {"decision":"alternating","first":d[0],"period":2}
    return {"decision":"unknown","reason":"outside-candidate-family"}

def compress(seq):
    parts=[]
    for gate in seq:
        if parts and parts[-1][0]==gate:parts[-1][1]+=1
        else:parts.append([gate,1])
    return parts

def deltas(row):
    t=bytes.fromhex(row["tap"])
    prev=row["before"];out=[]
    for v in t[2::3]:
        out.append((v-prev)%256);prev=v
    return out

def investigation(m,rng,root,emit,lane):
    # Evaluator withholds launch condition, sequence, and truth from actor.
    plan=[]
    lengths=[4,6,8] if lane=="inv01" else [5,7,9,10]
    for n in lengths:
        for first in (1,9):
            other=10-first
            plan.append(("block",[first]*(n//2)+[other]*(n-n//2)))
            plan.append(("alternating",[first if i%2==0 else other for i in range(n)]))
    plan.extend([("unknown",[1,9,9,1,1]),("unknown",[9,1,1,9,9]),("unknown",[3,1,9,1])])
    rng.shuffle(plan)
    for epoch,(truth,seq) in enumerate(plan,1):
        row=capture(m,rng,epoch,compress(seq))
        initial={"n":row["n"],"aggregate":row["values"]}
        first=ask(initial)
        second=None
        if first["decision"]=="request":
            require(first["sensor"]=="counter-deltas","allowlist")
            second=ask(dict(initial,temporal=deltas(row)))
        final=second or first
        require(final["decision"]==truth,(truth,final))
        if truth!="unknown":
            require(first["decision"]=="request" and final["first"]==int(seq[0]==1),"blind active query")
        emit(dict(row=row,truth=truth,first_input=initial,first=first,second=second,final=final))
    # Altered temporal observations must not be trusted.
    control=ask({"n":4,"aggregate":[4,2],"temporal":[1,1,1,0]})
    require(control["decision"]=="unknown","negative control")
    return {"control":control}

def init_effect(p):
    with sqlite3.connect(p) as db:
        db.execute("CREATE TABLE effects(k TEXT PRIMARY KEY,payload TEXT NOT NULL)")
def effect(p,k,v):
    with sqlite3.connect(p,timeout=5) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        ret=db.execute("SELECT payload FROM effects WHERE k=?",(k,)).fetchone()
        if ret:
            return "existing" if ret[0]==v else "conflict"
        db.execute("INSERT INTO effects VALUES (?,?)",(k,v))
        return "applied"

def child(a):
    role,p,e,k,v,phase=a
    if role=="controller" and phase=="after":
        require(effect(e,k,v)=="applied","first effect")
    Path(p).write_text(str(os.getpid()))
    while True: signal.pause()

def replay_effect(a):
    print(encode(effect(*a)))

def g5c(m,rng,root,emit):
    for epoch,(phase,mode,gate) in enumerate([(p,o,g) for p in ("before","after")
          for o,g in (("current",1),("missing",9),("stale",3))],1):
        row=capture(m,rng,epoch,[[gate,4]])
        k=encode(row["key"]);v=sha(encode(row).encode())
        db=str(root/f"effect{epoch}.db");init_effect(db)
        reserve=root/f"reserve{epoch}";reserve.write_text(encode([k,v]))
        children=[]
        try:
            for role in ("broker","controller"):
                ready=root/f"{role}{epoch}"
                proc=subprocess.Popen([sys.executable,"-B","-m","experiments.foundry_next_c.run","child",
                     encode([role,str(ready),db,k,v,phase])],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
                children.append((proc,ready))
            until(lambda:all(p.exists() and c.poll() is None for c,p in children))
            # Both workers live at the same barrier; issue both kills before waiting.
            pids=[int(p.read_text()) for _,p in children]
            require(pids==[c.pid for c,_ in children],"pid binding")
            for c,_ in children: os.kill(c.pid,signal.SIGKILL)
            exits=[c.wait(timeout=5) for c,_ in children]
            require(exits==[-9,-9],"actual concurrent-worker loss")
        finally:
            for c,p in children:
                if c.poll() is None:c.kill();c.wait(timeout=5)
                c.stderr.close()
                if p.exists():p.unlink()
        with sqlite3.connect(db) as conn: prior=conn.execute("SELECT k,payload FROM effects").fetchall()
        require(prior==([(k,v)] if phase=="after" else []),"commit boundary")
        if mode=="missing":reserve.unlink()
        if mode=="stale":reserve.write_text(encode(["stale",v]))
        def retry(key,digest):
            p=subprocess.run([sys.executable,"-B","-m","experiments.foundry_next_c.run","effect",
                    encode([db,key,digest])],text=True,capture_output=True,timeout=10)
            require(p.returncode==0 and not p.stderr,"retry");return json.loads(p.stdout)
        outcomes=[]
        if reserve.exists() and json.loads(reserve.read_text())==[k,v]:
            outcomes=[retry(k,v),retry(k,v),retry(k,"conflicting-payload")]
            require(outcomes==["existing" if phase=="after" else "applied","existing","conflict"],"idempotency")
        else:outcomes=["unknown"]
        with sqlite3.connect(db) as conn: final=conn.execute("SELECT k,payload FROM effects").fetchall()
        require(final==([(k,v)] if mode=="current" or phase=="after" else []),"effect conservation")
        emit(dict(row=row,phase=phase,mode=mode,pids=pids,exits=exits,prior=prior,final=final,
                  outcomes=outcomes,key=k,digest=v))
    return {}

def cust(m,rng,root,emit):
    for epoch,seq in enumerate(([1,9,1,9],[9,9,1,1],[3,1,9,1]),1):
        emit(dict(row=capture(m,rng,epoch,compress(seq))))
    return {}

def run(lane,out):
    seed=int.from_bytes(os.urandom(6),"big");rng=random.Random(seed)
    m=Witness();m.moved=True
    report=dict(lane=lane,seed=seed,rows=[],checkout=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
      run=os.environ.get("GITHUB_RUN_ID"),runner=os.environ.get("RUNNER_NAME"),
      qemu=subprocess.check_output(["qemu-system-x86_64","--version"],text=True).splitlines()[0])
    def emit(row):
        report["rows"].append(row);out.write_text(encode(report)+"\n")
    with tempfile.TemporaryDirectory() as temp,m:
        identity=m.identity();m._exchange("cont")
        report.update((g5c if lane=="g5c" else cust if lane=="cust" else
            lambda m,r,t,e:investigation(m,r,t,e,lane))(m,rng,Path(temp),emit))
        require(m.identity()==identity,"guest identity")
        m._exchange("stop");require(not m._exchange("query-status")["running"],"stop")
        report.update(identity=identity,events=m.events,info=trace(m,"x86"))
    require(m.retired,"guest retirement");report["retired"]=m.retired
    out.write_text(encode(report)+"\n")
    print("RESULT="+encode(report))

if __name__=="__main__":
    arg=sys.argv[1]
    if arg=="actor":print(encode(actor(json.load(sys.stdin))))
    elif arg=="child":child(json.loads(sys.argv[2]))
    elif arg=="effect":replay_effect(json.loads(sys.argv[2]))
    else:run(arg,Path(sys.argv[2]))
