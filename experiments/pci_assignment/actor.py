"""Infer a read-only lookup over a previously unseen nested table."""
import sys
import json


def leaves(row, path=()):
    if isinstance(row, dict):
        for k,v in row.items():
            yield from leaves(v,path+(k,))
    else:
        yield path,row


def step(p):
    if "table" not in p:
        return {"ask":"table"}
    rows = [dict(leaves(r)) for r in p["table"]]
    keys = [k for k in rows[0] if sorted([str(r[k]) for r in rows])==sorted(p["ids"])]
    if len(keys)!=1:
        return {"unknown":"identity"}
    key = keys[0]
    anchor = next(r for r in rows if r[key]==p["anchor"][0])
    slots = [k for k,v in anchor.items() if v==p["anchor"][1] and
             all(type(r[k]) is int and 1<=r[k]<31 for r in rows)]
    if len(slots)!=1:
        return {"unknown":"ambiguous"}
    recipe = [list(key),list(slots[0])]
    slot = next(r[slots[0]] for r in rows if r[key]==p["goal"])
    if "host" not in p:
        return {"ask":"host","recipe":recipe,"proposal":slot}
    if p["host"] != [p["epoch"],slot]:
        return {"unknown":"unconfirmed"}
    return {"slot":slot,"epoch":p["epoch"]}


if __name__=="__main__":
    print(json.dumps(step(json.load(sys.stdin))))
