"""Offline child-process liveness experiment. No network, UI or user input."""
import json, platform, queue, subprocess, sys, threading, time
from itertools import product

def child(case):
    print('ready',flush=True)
    for line in sys.stdin:
        step=line.strip()
        if step==case:
            time.sleep(20)
        elif case=='late' and step=='observe':
            time.sleep(.65)
        elif case=='end' and step=='observe':
            return
        elif case=='partial' and step=='observe':
            print('loss-closed',flush=True)
            continue
        elif case=='stale' and step=='observe':
            print('ready',flush=True)
            continue
        print(step+'-ok',flush=True)

def trial(case):
    q=queue.Queue()
    p=subprocess.Popen([sys.executable,'-u',__file__,'worker',case],
                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def read():
        for line in p.stdout:q.put(line.rstrip())
        q.put('eof')
    reader=threading.Thread(target=read,daemon=True)
    reader.start()
    events=[]
    try:
        assert q.get(timeout=10)=='ready'
        start=time.monotonic()
        for step in ('observe','confirm','finish'):
            events.append(step)
            p.stdin.write(step+'\n')
            p.stdin.flush()
            try: result=q.get(timeout=.25)
            except queue.Empty:result='timeout'
            events.append(result)
            if result!=step+'-ok':
                events.append('hold')
                break
        else:events.append('complete')
        decision=time.monotonic()-start
        if case=='late':
            assert q.get(timeout=3)=='observe-ok'
            events.append('ignored-late')
    finally:
        p.stdin.close()
        if p.poll() is None and 'complete' not in events:p.kill()
        p.wait(timeout=5)
        reader.join(timeout=3)
        p.stdout.close()
        assert not reader.is_alive()
    assert decision<3
    return events,round(decision*1000),p.returncode

def accept(events):
    return events==['observe','observe-ok','confirm','confirm-ok','finish','finish-ok','complete']

if __name__=='__main__':
    if len(sys.argv)>1:child(sys.argv[2])
    else:
        print(platform.system(),sys.version)
        cases=['normal','observe','confirm','finish','late','end','partial','stale']
        for repeat,case in product(range(2),cases):
            events,ms,code=trial(case)
            assert accept(events)==(case=='normal')
            if case=='normal':assert code==0
            else:
                index={'confirm':2,'finish':4}.get(case,0)
                bad={'end':'eof','partial':'loss-closed','stale':'ready'}.get(case,'timeout')
                assert events[index+1:]==[bad,'hold']+(['ignored-late'] if case=='late' else [])
            print(json.dumps([repeat,case,events,ms,code]),flush=True)
        print('PASS 16 child exits, 2 complete, 14 holds, 2 late replies ignored')
