"""Synthetic viewer-only reattachment, then one offline edit trial. No I/O to an app."""
from journal import Frame,Journal,Observation,replace
from pathlib import Path
import tempfile,sys

def evaluate(samples,ledger):
    last=last_seq=0
    start=None
    for i,(obs,t,f,proof) in enumerate(samples):
        if i>=6 or type(t)!=int or t<0 or (i and not 0<t-last<=1000):return 'STOP'
        if i in (0,3):start=t
        if i in (2,5) and t-start<400:return 'STOP'
        if proof is not True or obs.verified is not True or obs.foreground is not True:return 'STOP'
        if any(type(x)!=int for x in (obs.transport,obs.nested,obs.view,obs.age_ms,obs.sequence,f.session,f.revision)):return 'STOP'
        if (obs.transport,obs.nested,obs.view)!=(1,1,1+i//3) or not 0<=obs.age_ms<=500:return 'STOP'
        if obs.sequence<=last_seq or f!=Frame() or f.ready is not True:return 'STOP'
        last,last_seq=t,obs.sequence
    if len(samples)!=6:return 'STOP'
    j=Journal(ledger)
    try:
        frames=[Frame()]*3+[Frame(expression='6 * 8',display='48',revision=1)]*3+[Frame(revision=2)]*3
        return [j.step(Observation(sequence=last_seq+i+1,view=2),last+220*(i+1),f) for i,f in enumerate(frames)]
    finally:j.db.close()

def main(lane):
    seq=[(Observation(sequence=i+1,view=1+i//3),220*i,Frame(),True) for i in range(6)]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'journal'
        cases=0
        for i,(o,t,f,p) in enumerate(seq):
            if lane=='restart':
                faults=[(replace(o,**kw),t,f,p) for kw in [dict(view=3),dict(sequence=i),dict(foreground=False),dict(age_ms=501),dict(verified=False),dict(transport=2),dict(nested=2),dict(nested=True)]]
            else:
                faults=[(o,t,replace(f,**kw),p) for kw in [dict(document='wrong'),dict(revision=False),dict(revision=1),dict(session=2),dict(ready=False),dict(expression='changed'),dict(control='other')]]
            for fault in faults+[(o,t,f,False),(o,-1,f,p)]:
                assert evaluate(seq[:i]+[fault]+seq[i+1:],path)=='STOP' and not path.exists()
                cases+=1
        assert evaluate(seq[:5],path)=='STOP'
        assert evaluate(seq,path)==['WAIT','WAIT','EDIT_ONCE','WAIT','WAIT','UNDO_ONCE','WAIT','WAIT','RESTORED']
        assert evaluate(seq,path)==['RECONCILE']+['STOP']*8
        print('PASS',lane,cases,'rejections, reattach, reversible proposal and replay refusal')
if __name__=='__main__':main(sys.argv[1])

if __name__=='__main__':
    from evidence import check,flags,numbers,phases
    rows=[dict(dict.fromkeys(flags,True),stage=s,ms=i*1000,frame=i+1,transport=1,nested=2,view=1+int(i>0),document=4,revision=max(0,i-2),value=1+int(i==3),edits=int(i>=3),undos=int(i==4)) for i,s in enumerate(phases)]
    assert check(rows) and not check(rows[:-1])
    keys=flags if sys.argv[1]=='restart' else numbers
    n=0
    for i in range(5):
        for key in keys:
            assert not check(rows[:i]+[dict(rows[i],**{key:False})]+rows[i+1:])
            n+=1
    for i,key,val in [(1,'view',1),(2,'nested',3),(3,'value',1),(4,'revision',1),(4,'value',2),(4,'undos',2),(3,'frame',3),(1,'document',9)]:
        assert not check(rows[:i]+[dict(rows[i],**{key:val})]+rows[i+1:])
    print('PASS external receipt consistency,',n,'typed field faults and 8 semantic faults')
