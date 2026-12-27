"""Offline proposals only. One local ledger per isolated synthetic document."""
from continuity import Monitor,Observation,Frame,replace
import sqlite3,tempfile,sys
from pathlib import Path
class Journal:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=2)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS slot (id INTEGER PRIMARY KEY CHECK(id=1), phase TEXT NOT NULL)")
        with self.db:self.db.execute("INSERT OR IGNORE INTO slot VALUES(1,'NEW')")
        self.monitor=Monitor(1,1)
        self.phase='NEW'
        self.terminal=False
    def step(self,obs,t,f):
        if self.terminal:return 'STOP'
        if any(type(x)!=int or x<1 for x in (obs.transport,obs.nested,obs.sequence,obs.view)) or type(obs.age_ms)!=int:
            self.terminal=True
            return 'RECONCILE'
        state=self.db.execute('SELECT phase FROM slot').fetchone()
        if state!=(self.phase,):
            self.terminal=True
            return 'RECONCILE'
        result=self.monitor.observe(obs,t,f)
        if result=='WAIT':return result
        if result in ('EDIT_ONCE','UNDO_ONCE','RESTORED'):
            with self.db:
                changed=self.db.execute("UPDATE slot SET phase=? WHERE id=1 AND phase=?",(result,self.phase)).rowcount
            if changed!=1:
                self.terminal=True
                return 'RECONCILE'
            self.phase=result
            self.terminal=result=='RESTORED'
        else:self.terminal=True
        return result

def check(lane):
    a=Frame()
    seq=[a]*3+[replace(a,expression='6 * 8',display='48',revision=1)]*3+[replace(a,revision=2)]*3
    count=0
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(9):
            def tick(j,k,**changes):
                return j.step(replace(Observation(sequence=k+1),**changes),220*k,seq[k])
            faults=[dict(nested=2),dict(transport=2),dict(sequence=0),dict(view=False),dict(age_ms=501),dict(verified=False),dict(foreground=False),dict(sequence=True)]
            for fault in faults if lane=='identity' else [{}]:
                path=Path(tmp)/str(count)
                x=Journal(path)
                y=Journal(path)
                count+=1
                for k in range(i):tick(x,k)
                if lane=='restart':
                    x.db.close()
                    x=Journal(path)
                    if i>=3:
                        assert tick(x,0)=='RECONCILE' and tick(y,0)=='RECONCILE'
                    else:
                        for k in range(2):tick(x,k);tick(y,k)
                        assert tick(x,2)=='EDIT_ONCE' and tick(y,2)=='RECONCILE'
                        for k in range(3,9):r=tick(x,k,view=2)
                        assert r=='RESTORED' and tick(x,8)=='STOP'
                else:
                    assert tick(x,i,**fault) in ('RECONCILE','ABSTAIN','UNKNOWN_NO_REPLAY')
                    assert tick(x,i)=='STOP'
                x.db.close()
                y.db.close()
    print('PASS',lane,count,'synthetic scenarios')
if __name__=='__main__':check(sys.argv[1])
