"""Offline attestation consistency only. No desktop access or input."""
import json,sys
phases=['before','reattached','preview','changed','restored']
flags='attended isolated independent foreground fresh geometry same_control same_app guest_verified nested_verified document_verified disarmed_on_loss no_replay unpublished'.split()
numbers='ms frame transport nested view document revision value edits undos'.split()
def check(rows):
    if type(rows)!=list or len(rows)!=5:return False
    last=None
    for i,r in enumerate(rows):
        if type(r)!=dict or set(r)!=set(flags+numbers+['stage']) or r['stage']!=phases[i]:return False
        if any(r[k] is not True for k in flags):return False
        if any(type(r[k])!=int or r[k]<0 for k in numbers):return False
        if any(not r[k] for k in ('frame','transport','nested','view','document','value')):return False
        if (r['edits'],r['undos'])!=(int(i>=3),int(i==4)):return False
        if last:
            if r['ms']<=last['ms'] or r['frame']<=last['frame']:return False
            if any(r[k]!=last[k] for k in ('transport','nested','document')):return False
            if (r['view']!=last['view'])!=(i==1):return False
            if i<3 and r['revision']!=last['revision']:return False
            if i>=3 and r['revision']<=last['revision']:return False
            if (r['value']!=rows[0]['value'])!=(i==3):return False
        last=r
    return True
def unique(pairs):
    if len(dict(pairs))!=len(pairs):raise ValueError()
    return dict(pairs)
if __name__=='__main__':
    try:ok=check(json.load(sys.stdin,object_pairs_hook=unique))
    except Exception:ok=False
    print('CONSISTENT_ONLY' if ok else 'HOLD')
    sys.exit(0 if ok else 1)
