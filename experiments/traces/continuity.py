"""No transport. Admission of synthetic observations only."""
from dataclasses import dataclass, replace
from reversible import Frame
from session import Session
@dataclass(frozen=True)
class Observation:
    transport:int=1
    nested:int=1
    sequence:int=1
    age_ms:int=0
    verified:bool=True
    foreground:bool=True
    view:int=1
class Monitor:
    def __init__(self,transport,nested):
        self.identity=(transport,nested)
        self.sequence=0
        self.lost=False
        self.edit=Session()
    def observe(self,o,t,f):
        if (self.lost or o.verified is not True or o.foreground is not True or
            (o.transport,o.nested)!=self.identity or not 0<=o.age_ms<=500 or
            o.sequence<=self.sequence):
            self.lost=True
            return self.edit.trial.stop()
        self.sequence=o.sequence
        return self.edit.step(t,f)
def run():
    initial=Frame()
    revised=replace(initial,expression='6 * 8',display='48',revision=1)
    restored=replace(initial,revision=2)
    seq=[initial]*3+[revised]*3+[restored]*3
    for pos in range(9):
        for fault in [dict(transport=2),dict(nested=2),dict(sequence=pos),dict(age_ms=501),dict(age_ms=-1),dict(verified=False),dict(foreground=False),dict(view=2)]:
            m=Monitor(1,1)
            events=[]
            for j,f in enumerate(seq):
                obs=Observation(sequence=j+1,view=2 if j>=pos and 'view' in fault else 1)
                events.append(m.observe(replace(obs,**fault) if pos==j else obs,j*220,f))
            if 'view' in fault:
                assert events[-1]=='RESTORED'
            else:
                assert set(events[pos:])=={'ABSTAIN' if pos<3 else 'UNKNOWN_NO_REPLAY'}
            assert events.count('EDIT_ONCE')<=1 and events.count('UNDO_ONCE')<=1
    print('PASS 63 interruption and 9 viewer-only transitions')
if __name__=='__main__':run()
