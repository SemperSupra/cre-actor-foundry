"""Blind trials on the original disposable IRQ fixture. Only the evaluator actuates."""
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
from experiments.continuity.run import Timer, trace, value, require, read, write, until
from experiments.window import run as lab
from experiments.retained.run import call, bound


class Witness(Timer):
    def _fixture(self,root):
        self.tap = root/"effect"
        saved = lab.FRAME
        try:
            # At the join after the optional store, report epoch, marker count
            # and the low byte of the counter actually read back on this IRQ.
            lab.FRAME = saved.replace("mov $73,%al", """movb 0x531,%al
out %al,$0xe8
mov %ah,%al
out %al,$0xe8
movb 0x528,%al
out %al,$0xe8
mov $73,%al""")
            if self.moved:
                lab.FRAME = lab.FRAME.replace("movb 0x528,%al","movb 0x540,%al")
            args = super()._fixture(root)
            signature = bytes.fromhex("a03105e6e888e0e6e8a0")+self.sensor.to_bytes(2,"little")+b"\xe6\xe8"
            code = bytes.fromhex(self.info["code"])
            require(code.count(signature)==1,"readback site")
            self.info["tap_pc"] = 0xf0000+code.index(signature)
            return args+["-chardev",f"file,id=side,path={self.tap}","-device","isa-debugcon,iobase=0xe8,chardev=side"]
        finally:
            lab.FRAME = saved


def persist(db,key,payload,phase):
    con = sqlite3.connect(db)
    con.execute("PRAGMA synchronous=FULL")
    con.execute("INSERT INTO log VALUES (?,?)",(key,payload))
    if phase=="before":
        os.kill(os.getpid(),signal.SIGKILL)
    con.commit()
    if phase=="after":
        os.kill(os.getpid(),signal.SIGKILL)
    con.close()


def load(db,key):
    with sqlite3.connect(db) as con:
        row = con.execute("SELECT v FROM log WHERE k=?",(key,)).fetchone()
    con.close()
    return None if row is None else row[0]


def save(db,key,item,phase):
    payload = json.dumps(item)
    proof = None
    if phase:
        p = subprocess.run([sys.executable,"-B","-m","experiments.blind.run","persist"],
                           input=json.dumps([str(db),key,payload,phase]),text=True,timeout=5)
        present = load(db,key) is not None
        require(p.returncode==-9 and present==(phase=="after"),"interruption")
        proof = [key,p.returncode,present]
    if load(db,key) is None:
        # Resume from the broker's one captured reply. Never issue another IRQ window.
        persist(db,key,payload,None)
    require(load(db,key)==payload,"drift")
    return proof


def actor(path,packet):
    data = subprocess.check_output([sys.executable,"-I","-B","-S",path.name],cwd=path.parent,
                                   input=json.dumps(packet),text=True,env={},timeout=5)
    return json.loads(data)


def validate(proposal,original,key,inode,epoch,base):
    # A withheld readback may veto but cannot supply an answer to the actor.
    if original is None:
        return "unknown"
    raw = bytes.fromhex(original[1][0][1])
    if not bound(original,key,[inode],[raw.hex()]) or len(raw)!=24:
        return "unknown"
    for label,marker,increment in (("quiet",0,0),("omitted",1,0),("stored",1,1)):
        expected = b"".join(bytes([epoch,marker,(base+i*increment)%256]) for i in range(1,9))
        if raw==expected and proposal==label:
            return label
    return "unknown"


def trial(m,path,rng,index,gate,fault,first,budget):
    uid = rng.randrange(1<<50)
    names = rng.sample(range(100,999),3)
    costs = [1,2,2] if first==0 else [2,1,2]
    catalog = {str(names[i]):[i,costs[i]] for i in rng.sample(range(3),3)}
    models = [["quiet",0,0],["omitted",8,0],["stored",8,8]]
    rng.shuffle(models)
    packet = dict(request=uid,models=models,catalog=catalog,budget=budget,history=[])
    db = m._ram.parent/f"case{index}.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE log(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
    con.commit()
    con.close()
    choice = actor(path,packet)
    require(choice==["read",str(names[first])],"first choice")
    pos = m.port.stat().st_size
    start = m.tap.stat().st_size
    before = value(m,m.sensor)
    write(m,0x524,bytes([gate]))
    write(m,0x531,bytes([index,252]))
    write(m,0x530,b"\x08")
    until(lambda:read(m,0x530,1)==b"\0")
    key = m.identity()+[uid,index]
    inode = m.tap.stat().st_ino
    writer,_ = call(m,"capture",key,[[str(m.tap),start]])
    proof = []
    used = []
    for _ in range(4):
        action,name = choice
        if action=="answer":
            break
        require(action=="read" and name not in used,"duplicate")
        used.append(name)
        field = catalog[name][0]
        stamp = uid
        if field==0:
            answer = m.port.read_bytes()[pos:].count(b"B")
        elif field==1:
            answer = value(m,m.sensor)-before
        else:
            tap = m.tap.read_bytes()[start:]
            require(len(tap)==24 and tap[::3]==bytes([index]*8),"epoch")
            answer = [sum(tap[1::3]),(tap[-1]-before)%256]
        if fault=="stale" and field==2:
            stamp -= 1
        if fault=="missing" and field==2:
            answer = None
        if fault=="conflict" and field==2:
            answer = [0,0]
        if fault in ("joint","all") and field!=2:
            answer = [8,0][field]
        if fault=="all" and field==2:
            answer = [8,0]
        phase = fault.split("-")[1] if fault.startswith("read-") and len(used)==1 else None
        row_key = "r"+str(len(used))
        receipt = save(db,row_key,[name,stamp,answer],phase)
        if receipt:
            proof.append(receipt)
        packet["history"] = [json.loads(load(db,"r"+str(i+1))) for i in range(len(used))]
        choice = actor(path,packet)
    require(choice[0]=="answer","budget")
    phase = fault.split("-")[1] if fault.startswith("end-") else None
    reader,original = call(m,"load",key)
    require(writer!=reader and m.identity()==key[:3],"identity")
    visible = original
    if fault=="lost-original":
        visible = None
    if fault=="stale-original":
        visible = [key[:-1]+[index-1],original[1]]
    disposition = validate(choice[1],visible,key,inode,index,before)
    receipt = save(db,"end",[uid,disposition],phase)
    if receipt:
        proof.append(receipt)
    cost = sum(catalog[n][1] for n in used)
    require(cost<=budget and json.loads(load(db,"end"))==[uid,disposition],"scope")
    with sqlite3.connect(db) as con:
        count = con.execute("SELECT COUNT(*) FROM log").fetchone()[0]
    con.close()
    require(count==1+len(used),"rows")
    wire = m.port.read_bytes()[pos:]
    tap = m.tap.read_bytes()[start:]
    after = value(m,m.sensor)
    # Ground truth is evaluated only after the outcome has been committed.
    truth = {1:"stored",3:"quiet",9:"omitted"}[gate]
    require(after-before==(8 if gate==1 else 0) and wire.count(b"B")==8*(gate!=3),"oracle")
    expected = "unknown" if fault in ("stale","missing","conflict","joint","budget") else (
        "omitted" if fault=="all" else truth)
    require(choice[1]==expected,(gate,fault,packet,choice))
    wanted = "unknown" if fault in ("all","lost-original","stale-original") else expected
    require(disposition==wanted and disposition in ("unknown",truth),"unsupported disposition")
    return [gate,fault,uid,names,costs,budget,packet["history"],choice[1],cost,wire.hex(),
            tap.hex(),before,after,proof,count,original,visible,disposition,[writer,reader]]


def run(panel):
    seed = int.from_bytes(os.urandom(6),"big")
    rng = random.Random(seed)
    cases = {
        "g1":[(g,"clean",f,5) for g in (1,9,3) for f in (0,1)]+[(9,"budget",0,3)],
        "g2":[(1,"joint",f,5) for f in (0,1)]+[(1,"conflict",1,5),(9,"stale",0,5),
              (3,"missing",0,5),(1,"all",1,5),(1,"lost-original",1,5),(3,"stale-original",0,5),(9,"clean",1,5)],
        "g3":[(9,"read-before",0,5),(3,"read-after",1,5),(1,"end-before",0,5),
              (9,"end-after",1,5),(1,"clean",1,5)]}[panel]
    rng.shuffle(cases)
    cases.append((1,"restore",0,5))
    m = Witness()
    m.moved = panel!="g1"
    with tempfile.TemporaryDirectory() as root, m:
        path = Path(root)/"actor.py"
        shutil.copyfile(Path(__file__).with_name("actor.py"),path)
        token = m.identity()
        m._exchange("cont")
        rows = []
        for i,case in enumerate(cases,1):
            rows.append(trial(m,path,rng,i,*case))
            require(m.identity()==token,"identity")
        m._exchange("stop")
        info = trace(m,"x86")
        require(not m._exchange("query-status")["running"],"retirement")
        actor_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    require(m.retired,"child")
    return dict(seed=seed,token=token,rows=rows,info=info,actor=actor_sha,events=m.events,retired=m.retired)


if __name__=="__main__":
    if sys.argv[1]=="persist":
        persist(*json.load(sys.stdin))
    else:
        print(json.dumps(run(sys.argv[1]),sort_keys=True))
