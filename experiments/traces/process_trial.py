"""Synthetic local ledger. Exercise actual process termination and competing writers."""
from journal import Journal,Frame,Observation,replace
from pathlib import Path
import tempfile,multiprocessing as mp,sys,os
a=Frame()
frames=[a]*3+[replace(a,expression='6 * 8',display='48',revision=1)]*3+[replace(a,revision=2)]*3
def tick(j,i):
    return j.step(Observation(sequence=i+1,view=1 if i<4 else 2),220*i,frames[i])
def crash(path,length):
    j=Journal(path)
    for i in range(length): tick(j,i)
    os._exit(73)
def race(path,barrier,q):
    j=Journal(path)
    assert tick(j,0)==tick(j,1)=='WAIT'
    barrier.wait(timeout=20)
    q.put(tick(j,2))
    j.db.close()
def main(lane):
    ctx=mp.get_context('spawn')
    with tempfile.TemporaryDirectory() as folder:
        for i in range(1,10):
            path=str(Path(folder)/str(i))
            if lane=='restart':
                p=ctx.Process(target=crash,args=(path,i))
                p.start();p.join(30)
                assert p.exitcode==73
                j=Journal(path)
                events=[tick(j,k) for k in range(9)]
                if i>=3:
                    assert events==['RECONCILE']+['STOP']*8
                else:
                    assert events[-1]=='RESTORED' and events.count('EDIT_ONCE')==events.count('UNDO_ONCE')==1
                j.db.close()
            else:
                Journal(path).db.close()
                barrier=ctx.Barrier(3)
                q=ctx.Queue()
                jobs=[ctx.Process(target=race,args=(path,barrier,q)) for _ in range(3)]
                for p in jobs:p.start()
                for p in jobs:p.join(30);assert p.exitcode==0
                assert sorted(q.get(timeout=3) for p in jobs)==['EDIT_ONCE','RECONCILE','RECONCILE']
                q.close()
        print('PASS',lane,'9 independent databases')
if __name__=='__main__':main(sys.argv[1])
