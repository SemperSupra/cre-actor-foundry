"""Offline comparison of an existing two-component build receipt. No host discovery."""
import json
import re
import sys
from pathlib import Path

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError('duplicate field')
        out[k]=v
    return out

def parse(data):
    if len(data)>65536:
        raise ValueError('oversize receipt')
    return json.loads(data,object_pairs_hook=unique)

def valid(value,n):
    return type(value) is str and re.fullmatch('[a-fA-F0-9]{%d}'%n,value) is not None

def assess(pins,report):
    hold={'status':'HOLD','installed_verified':False,'promote':False}
    if not isinstance(pins,dict) or len(pins)!=2 or 'stage' in pins:
        return hold
    if not isinstance(report,dict) or set(report)!=set(pins)|{'stage'} or report['stage']!='hashes_match_only':
        return hold
    identities=set()
    artifacts=set()
    for name,p in pins.items():
        row=report[name]
        if type(p) is not dict or set(p)!={'original','review','tree','sha256'}:
            return hold
        if not all(valid(p[k],n) for k,n in [('original',40),('review',40),('tree',40),('sha256',64)]):
            return hold
        if type(row) is not dict or set(row)!={'commit','tree','sha256','match'} or row['match'] is not True:
            return hold
        if row['tree']!=p['tree'] or not valid(row['sha256'],64) or row['sha256'].lower()!=p['sha256'].lower():
            return hold
        variants=[v for v in ('original','review') if row['commit']==p[v]]
        if len(variants)!=1:return hold
        identities.add(variants[0])
        artifacts.add(row['sha256'].lower())
    if len(identities)!=1 or len(artifacts)!=2:return hold
    return {**hold,'status':'RECEIPT_MATCH_ONLY','source':identities.pop()}

if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('Supply trusted pins.json and a previously saved pair.json')
    try:
        blobs=[]
        for path in sys.argv[1:]:
            with Path(path).open('rb') as f:blobs.append(parse(f.read(65537)))
        result=assess(*blobs)
    except (ValueError,OSError,RecursionError):
        result={'status':'HOLD','installed_verified':False,'promote':False}
    print(json.dumps(result,sort_keys=True))
    sys.exit(0 if result['status']=='RECEIPT_MATCH_ONLY' else 2)
