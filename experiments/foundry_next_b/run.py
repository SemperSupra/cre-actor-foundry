"""Public original x86 IRQ experiments: competing hypotheses, reserve recovery,
and cross-allocation data custody. No external targets or runtime admission.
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
    p=subprocess.run([sys.executable,"-B","-m","experiments.foundry_next_b.run","--"+mode],
                     input=encode(args),text=True,capture_output=True,timeout=10)
    require(p.returncode==expected and not p.stderr,(mode,p.returncode,p.stderr))
    return json.loads(p.stdout) if p.stdout else None

def fixed(n,values):
    return { (n,n):"stored", (0,0):"quiet", (n,0):"omitted" }.get(tuple(values),"unknown")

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


def evaluate_rule(rule,n):
    marker,delta=rule
    return [n if marker=="full" else 0,
            n if delta=="full" else 0 if delta=="zero" else min(n,delta)]

def fit(training):
    # Finite enumerated hypothesis language; the training labels and quota
    # are supplied, not inferred. No rule is chosen by arbitrary tie-break.
    rich={}
    affine={}
    for label in sorted({x[0] for x in training}):
        rows=sorted((n,v) for l,n,v in training if l==label)
        require(len(rows)>=2 and rows[-1][0]>rows[0][0],"training")
        rich[label]=[[m,d] for m in ("zero","full") for d in ("zero","full",*range(1,9))
                     if all(evaluate_rule([m,d],n)==v for n,v in rows)]
        n0,v0=rows[0]; n1,v1=rows[-1]
        params=[]
        for i in range(2):
            a,rem=divmod(v1[i]-v0[i],n1-n0)
            b=v0[i]-a*n0
            if rem or not all(a*n+b==v[i] for n,v in rows):
                params=[];break
            params.append([a,b])
        affine[label]=params
    return dict(rich=rich,affine=affine)

def proposal(models,family,n,values):
    if family=="rich":
        matches=[l for l,rules in models["rich"].items() if any(evaluate_rule(r,n)==values for r in rules)]
    else:
        matches=[l for l,params in models["affine"].items() if params and [a*n+b for a,b in params]==values]
    return matches[0] if len(matches)==1 else "unknown"

def active(models):
    result=[]
    for label,rules in sorted(models["rich"].items()):
        if len(rules)>1:
            choices=[(len({tuple(evaluate_rule(r,q)) for r in rules}),-q) for q in range(4,10)]
            score,neg=max(choices)
            if score>1: result.append([label,-neg,score])
    return result

def parts(label,n):
    if label=="blend":
        return [[1,min(n,3)]]+([[9,n-3]] if n>3 else [])
    return [[{"stored":1,"quiet":3,"omitted":9}[label],n]]

def g4b(m,rng,root,emit):
    training=[]
    sequence=[(l,n) for l in ("stored","quiet","omitted","blend") for n in (2,3)]
    rng.shuffle(sequence)
    epoch=0
    for label,n in sequence:
        epoch+=1
        r=capture(m,rng,epoch,parts(label,n))
        training.append([label,n,r["values"]])
        emit(dict(stage="train",label=label,row=r))
    before=worker("fit",training)
    queries=worker("active",before)
    require({q[0] for q in queries}=={"stored","blend"},"ambiguity query coverage")
    for label,n,score in queries:
        epoch+=1
        r=capture(m,rng,epoch,parts(label,n))
        training.append([label,n,r["values"]])
        emit(dict(stage="query",label=label,score=score,row=r))
    after=worker("fit",training)
    tests=[(l,n,parts(l,n)) for l in ("stored","blend") for n in (4,6,7)]
    tests += [("quiet",6,parts("quiet",6)),("omitted",6,parts("omitted",6)),
              ("unknown",5,[[3,2],[1,3]])]
    rng.shuffle(tests)
    tests.append(("stored",8,parts("stored",8)))
    for label,n,pieces in tests:
        epoch+=1
        r=capture(m,rng,epoch,pieces)
        answers={k:worker("proposal",[model,family,n,r["values"]])
                 for k,model,family in (("rich_before",before,"rich"),("rich_after",after,"rich"),
                                        ("affine_after",after,"affine"))}
        require(answers["rich_after"]==label,(label,answers))
        require(r["values"]==r["witness"],"independent view")
        emit(dict(stage="test",label=label,row=r,answers=answers))
    return dict(training=training,before=before,after=after,queries=queries)

def restore(reserve,spool,key,digest):
    p=Path(reserve)
    if not p.exists(): return ["unknown","missing"]
    raw=p.read_bytes()
    if sha(raw)!=digest: return ["unknown","digest"]
    if json.loads(raw)["key"]!=key: return ["unknown","key"]
    Path(spool).write_bytes(raw)
    return ["restored","exact"]

def g5b(m,rng,root,emit):
    plan=[("exact","before","after",1),("exact","after","before",9),
          ("missing","after","after",1),("corrupt","before","before",3),
          ("stale","after","before",9),("exact","normal","normal",3)]
    old=None
    for epoch,(mode,bp,cp,gate) in enumerate(plan,1):
        r=capture(m,rng,epoch,[[gate,8]])
        raw=encode(snapshot(r)).encode()
        digest=sha(raw);key=r["key"]
        spool=root/f"s{epoch}.json";reserve=root/f"r{epoch}.json"
        bdb=root/f"b{epoch}.db";cdb=root/f"c{epoch}.db"
        spool.write_bytes(raw);reserve.write_bytes(raw)
        initial_db(bdb);initial_db(cdb)
        brc=-9 if bp!="normal" else 0;crc=-9 if cp!="normal" else 0
        worker("broker",[str(spool),str(bdb),key,digest,bp],brc)
        bfirst=count_rows(bdb);require(bfirst==int(bp!="before"),"broker boundary")
        worker("controller",[str(bdb),str(cdb),key,digest,cp],crc)
        cfirst=count_rows(cdb);require(cfirst==int(cp!="before"),"controller boundary")
        # Remove the live spool and both disposable ledgers after workers exit.
        # This is explicit loss injection, not host power failure.
        for p in (spool,bdb,cdb): p.unlink()
        if mode=="missing": reserve.unlink()
        elif mode=="corrupt":
            changed=json.loads(raw);changed["values"]=[8,0] if gate!=9 else [8,8]
            reserve.write_bytes(encode(changed).encode())
        elif mode=="stale": reserve.write_bytes(old)
        result=worker("restore",[str(reserve),str(spool),key,digest])
        expected=["restored","exact"] if mode=="exact" else ["unknown","missing" if mode=="missing" else "digest"]
        require(result==expected,(mode,result))
        initial_db(bdb);initial_db(cdb)
        if mode=="exact":
            worker("broker",[str(spool),str(bdb),key,digest,"normal"])
            require(spool.read_bytes()==raw,"restored bytes")
        else: require(not spool.exists(),"untrusted spool restored")
        for _ in range(2):worker("controller",[str(bdb),str(cdb),key,digest,"normal"])
        wanted=LABELS[gate] if mode=="exact" else "unknown"
        require(count_rows(bdb)==int(mode=="exact") and count_rows(cdb)==1 and
                load_db(cdb,key)==(digest,encode(wanted)),"recovery")
        emit(dict(row=r,mode=mode,broker_phase=bp,controller_phase=cp,broker_exit=brc,
                  controller_exit=crc,broker_first=bfirst,controller_first=cfirst,
                  live_deleted=True,reserve_result=result,broker_final=count_rows(bdb),controller_final=1,
                  fresh_controller_replays=2,snapshot_sha256=digest,verdict=wanted))
        old=raw
    return {}

def g6b(m,rng,root,emit):
    # Same event stream transferred to separate consumer allocations.
    for epoch,(gate,n) in enumerate([(1,5),(9,7),(3,6)],1):
        emit(dict(row=capture(m,rng,epoch,[[gate,n]]),label=LABELS[gate]))
    return {}

def verify_custody(report,expected_run,checkout):
    require(report["lane"]=="g6b" and report["run"]==expected_run and report["checkout"]==checkout and
            report["retired"] is True and report["events"]==["RESUME","STOP"],"scope")
    require(len(report["rows"])==3,"rows")
    rng=random.Random(report["seed"]);before=0
    for epoch,(item,(gate,n)) in enumerate(zip(report["rows"],[(1,5),(9,7),(3,6)]),1):
        r=item["row"];key=report["identity"]+[rng.randrange(1<<50),epoch]
        marker=int(gate!=3);delta=int(gate==1)
        w=b"".join(bytes([253,epoch,(252+i)%256]+([66,1,73] if marker else [0,73])) for i in range(n))
        t=b"".join(bytes([epoch,marker,(before+(i+1)*delta)%256]) for i in range(n))
        require(r["key"]==key and r["segments"]==[[gate,n]] and r["n"]==n and r["before"]==before and
                r["after"]==before+n*delta and r["wire"]==w.hex() and r["tap"]==t.hex(),"raw")
        require(r["original"][0]==key and r["original"][1][0][1]==t.hex() and
                r["values"]==r["witness"]==[n*marker,n*delta] and item["label"]==LABELS[gate],"witness")
        before=r["after"]
    return 3

def consume(path,digest,expected_run,checkout,out):
    raw=Path(path).read_bytes()
    require(sha(raw)==digest,"producer digest")
    report=json.loads(raw)
    n=verify_custody(report,expected_run,checkout)
    # First test exact pin, then semantic changes under recomputed digest
    # (a receiver must not equate transport integrity to semantic integrity).
    altered=bytearray(raw);altered[len(altered)//2]^=1
    require(sha(altered)!=digest,"digest negative")
    controls=1
    for mode in ("key","wire","scope"):
        bad=json.loads(raw)
        if mode=="key":bad["rows"][0]["row"]["key"][-1]+=1
        if mode=="wire":bad["rows"][0]["row"]["wire"]="00"
        if mode=="scope":bad["checkout"]="wrong"
        try: verify_custody(bad,expected_run,checkout)
        except (ValueError,RuntimeError,AssertionError): controls+=1
        else:raise ValueError("accepted "+mode)
    result=dict(run=expected_run,checkout=checkout,producer_sha256=digest,rows=n,controls=controls,
                runner=os.environ.get("RUNNER_NAME"),consumer=os.environ.get("CONSUMER"))
    Path(out).write_text(encode(result)+"\n")
    print(encode(result))

def run(lane,out):
    seed=int.from_bytes(os.urandom(6),"big");rng=random.Random(seed)
    m=Witness();m.moved=True
    report=dict(lane=lane,seed=seed,rows=[],checkout=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                run=os.environ.get("GITHUB_RUN_ID"),attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
                qemu=subprocess.check_output(["qemu-system-x86_64","--version"],text=True).splitlines()[0])
    def emit(row):
        report["rows"].append(row);out.write_text(encode(report)+"\n")
    with tempfile.TemporaryDirectory() as temp,m:
        identity=m.identity();m._exchange("cont")
        report.update({"g4b":g4b,"g5b":g5b,"g6b":g6b}[lane](m,rng,Path(temp),emit))
        require(m.identity()==identity,"guest identity")
        m._exchange("stop");require(not m._exchange("query-status")["running"],"stop")
        report.update(identity=identity,events=m.events,info=trace(m,"x86"))
    require(m.retired,"guest retirement");report["retired"]=m.retired
    out.write_text(encode(report)+"\n")
    print("RESULT="+encode(report))

if __name__=="__main__":
    arg=sys.argv[1]
    if arg.startswith("--"):
        a=json.load(sys.stdin)
        if arg=="--fit":print(encode(fit(a)))
        elif arg=="--active":print(encode(active(a)))
        elif arg=="--proposal":print(encode(proposal(*a)))
        elif arg=="--broker":broker(*a)
        elif arg=="--controller":controller(*a)
        elif arg=="--restore":print(encode(restore(*a)))
        else:raise ValueError("unknown worker")
    elif arg=="consume":consume(*sys.argv[2:])
    else:run(arg,Path(sys.argv[2]))
