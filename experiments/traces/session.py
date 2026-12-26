"""Synthetic observation traces only. No desktop or network."""
from reversible import Frame,Trial,replace
import sys
class Session:
    def __init__(self):
        self.trial=Trial()
        self.start=None
        self.last=None
    def step(self,ms,frame,focus=True,signed=True,identity=True,clear=True):
        t=self.trial
        if t.result:return t.result
        if (not all(x is True for x in (focus,signed,identity,clear)) or
            type(ms)!=int or ms<0 or (self.last is not None and ms<=self.last)):
            return t.stop()
        self.last=ms
        if not t.count:self.start=ms
        # A burst of near-identical frames cannot stand in for elapsed time.
        if t.count==2 and ms-self.start<400:return t.stop()
        return t.step(ms,frame)

a=Frame()
b=replace(a,expression='6 * 8',display='48',revision=1)
c=replace(a,revision=2)
def run(kind):
    total=0
    for wait in range(6):
        seq=[a]*(3+wait)+[b]*(3+wait)+[c]*3
        if kind=='recovery':
            faults=[{k:v} for k in ('focus','signed','identity','clear') for v in (False,None,'true')]
        else:
            faults=[{'frame':replace(a,**{k:v})} for k,v in [('session',4),('revision',8),('control','other'),('expression','6*7'),('display',' 42'),('document','stale'),('ready',False)]]
        for pos in range(len(seq)):
            for fault in faults:
                s=Session()
                for j,f in enumerate(seq):
                    args={'frame':f}
                    if j==pos:args.update(fault)
                    r=s.step(j*225,**args)
                    if j>=pos:assert r==('ABSTAIN' if pos<3 else 'UNKNOWN_NO_REPLAY')
                total+=1
        for dt in (0,1,199,200,220,1001):
            s=Session()
            results=[s.step(j*dt,f) for j,f in enumerate(seq)]
            if dt in (200,220):
                assert results.count('EDIT_ONCE')==results.count('UNDO_ONCE')==1 and results[-1]=='RESTORED'
            else:assert set(results)<=set(['WAIT','ABSTAIN'])
    print(kind,total,'fault traces + 36 timing traces PASS')
if __name__=='__main__':run(sys.argv[1])
