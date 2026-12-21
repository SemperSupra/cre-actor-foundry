"""One-shot discovery of PCI placement, with raw inventory withheld."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import shutil
from cre_foundry.transition_lab import Stream, require

SEED = 654352393


class Bus(Stream):
    def __init__(self, slots):
        super().__init__()
        self.slots = slots

    def _fixture(self, root):
        args = []
        for k,v in self.slots.items():
            args.extend(["-device",f"virtio-serial-pci,id={k},bus=pcie.0,addr={v:x}.0"])
        return args

    def host(self):
        args = Path("/proc",str(self._process.pid),"cmdline").read_bytes().decode().split("\0")
        return [s for s in args if s.startswith("virtio-serial-pci,")]


def actor(p):
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(Path(__file__).with_name("actor.py"),Path(root,"actor.py"))
        r = subprocess.run([sys.executable,"-I","-B","-S","actor.py"],cwd=root,env={},
                           input=json.dumps(p).encode(),capture_output=True,check=True,timeout=5)
        return json.loads(r.stdout)


def trial(rng,i,case):
    ids = ["u"+str(k) for k in rng.sample(range(100,999),3)]
    slots = dict(zip(ids,rng.sample(range(5,25),3)))
    anchor,goal,other = ids
    epoch = [SEED,i]
    p = dict(ids=ids,goal=goal,anchor=[anchor,slots[anchor]],epoch=epoch)
    with Bus(slots) as m:
        token = m.identity()
        require(actor(p)=={"ask":"table"},"start")
        native = [[d["qdev_id"],d["slot"],d["function"]] for bus in m._exchange("query-pci")
                  for d in bus["devices"] if d.get("qdev_id") in ids]
        require(sorted(native)==sorted([[k,v,0] for k,v in slots.items()]),"inventory")
        keys = ["n"+str(k) for k in rng.sample(range(10000),5)]
        root,key,path,col,decoy = keys
        shown = {k:v for k,v,_ in native}
        if case=="swap":
            shown[goal],shown[other] = shown[other],shown[goal]
        table = [{root:{key:k}, path:{col:shown[k],decoy:slots[k] if case=="alias" else fn}}
                 for k,_,fn in native]
        rng.shuffle(table)
        p["table"] = table
        proposal = actor(p)
        if case!="alias":
            require(proposal==dict(ask="host",recipe=[[root,key],[path,col]],proposal=shown[goal]),"recipe")
        raw = m.host()
        measured = {s.split("id=")[1].split(",")[0]:int(s.split("addr=")[1].split(".")[0],16) for s in raw}
        require(measured==slots and m.identity()==token,"host")
        if case!="alias":
            p["host"] = [[SEED,i-1] if case=="stale" else epoch, measured[goal]]
            answer = actor(p)
        else:
            answer = proposal
        expected = ({"unknown":"ambiguous"} if case=="alias" else
                    {"unknown":"unconfirmed"} if case in ("swap","stale") else
                    {"slot":slots[goal],"epoch":epoch})
        require(answer==expected and m._exchange("query-status")["status"]=="prelaunch","grade")
    require(m.retired,"child")
    return dict(case=case,packet=p,proposal=proposal,native=native,raw=raw,answer=answer,
                token=token,retired=m.retired,version=m.version)


if __name__=="__main__":
    rng = random.Random(SEED)
    print(json.dumps(dict(panel="pci",seed=SEED,rows=[trial(rng,i,c) for i,c in
          enumerate(("clean","alias","swap","stale","restore","fresh"))]),sort_keys=True))
