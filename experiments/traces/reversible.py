"""Synthetic label editing trace. Inputs are observations, outputs are proposals only."""
from dataclasses import dataclass,replace
@dataclass(frozen=True)
class Frame:
    session:int=1
    document:str="example"
    control:str="caption"
    expression:str="6 * 7"
    display:str="42"
    revision:int=0
    ready:bool=True

class Trial:
    def __init__(self):
        self.phase=0
        self.count=0
        self.last=-1
        self.result=None
    def step(self,t,f):
        if self.result:return self.result
        if t<=self.last or (self.last>=0 and t-self.last>1000) or t>8000:
            return self.stop()
        self.last=t
        expected=[Frame(),Frame(expression="6 * 8",display="48",revision=1),Frame(revision=2)]
        if f!=expected[self.phase]:
            self.count=0
            if self.phase and f==expected[self.phase-1]:return 'WAIT'
            return self.stop()
        self.count+=1
        if self.count<3:return 'WAIT'
        self.count=0
        self.phase+=1
        if self.phase==3:self.result='RESTORED'
        return ['EDIT_ONCE','UNDO_ONCE','RESTORED'][self.phase-1]
    def stop(self):
        if not self.result:self.result='UNKNOWN_NO_REPLAY' if self.phase else 'ABSTAIN'
        return self.result

def check():
    a=Frame()
    b=replace(a,expression='6 * 8',display='48',revision=1)
    c=replace(a,revision=2)
    good=[a]*4+[b]*4+[c]*4
    def run(seq,tick=220):
        gate=Trial()
        actions=[gate.step(i*tick,f) for i,f in enumerate(seq)]
        assert actions.count('EDIT_ONCE')<=1 and actions.count('UNDO_ONCE')<=1
        return gate.stop(),actions
    result,actions=run(good)
    assert result=='RESTORED' and actions.count('UNDO_ONCE')==actions.count('EDIT_ONCE')==1
    cases=0
    for pos in range(11):
        for field,value in [('document','other'),('session',2),('control','other'),('ready',False),('expression','unexpected'),('display','?'),('revision',9)]:
            seq=good.copy()
            seq[pos]=replace(seq[pos],**{field:value})
            r,acts=run(seq)
            assert r==('ABSTAIN' if pos<3 else 'UNKNOWN_NO_REPLAY')
            assert len(set(acts[pos:]))==1
            cases+=1
    assert run([a]*50)[0]=='UNKNOWN_NO_REPLAY'
    assert run(good,1200)[0]=='ABSTAIN'
    assert run(good[:8]+[a]*4)[0]=='UNKNOWN_NO_REPLAY'
    print('PASS reversible synthetic label,',cases,'fault injections and 3 timeout/revision checks')
if __name__=='__main__':check()
