"""Read-only finite hypothesis investigator. Only stdin describes the trial."""
import json
import sys


def step(packet):
    candidates = packet["models"]
    remaining = dict(packet["catalog"])
    budget = packet["budget"]
    confirmed = False
    for name,stamp,values in packet["history"]:
        field,cost = remaining.pop(name)
        budget -= cost
        if stamp!=packet["request"] or values is None or budget<0:
            return ["answer","unknown"]
        if field==2:
            confirmed = True
        candidates = [m for m in candidates if (m[1:] if field==2 else m[1+field])==values]
        if not candidates:
            return ["answer","unknown"]
    if confirmed:
        return ["answer",candidates[0][0] if len(candidates)==1 else "unknown"]
    if len(candidates)==1:
        choices = [(c,n) for n,(f,c) in remaining.items() if f==2 and c<=budget]
    else:
        # Prefer the cheapest useful partition. Reserve enough for the final witness.
        reserve = min(c for f,c in remaining.values() if f==2)
        choices = [(c,n) for n,(f,c) in remaining.items()
                   if f!=2 and c+reserve<=budget and len({m[f+1] for m in candidates})>1]
    return ["read",min(choices)[1]] if choices else ["answer","unknown"]


if __name__=="__main__":
    print(json.dumps(step(json.load(sys.stdin))))
