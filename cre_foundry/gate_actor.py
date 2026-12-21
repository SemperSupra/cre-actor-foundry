"""One action per invocation. The actor never receives the case label."""
import json
import sys


def step(p):
    h = p["history"]
    if p["goal"] == "state":
        if len(h)<3:
            return {"ask":["status","counters","cpu"][len(h)]}
        running,(work,wake),hot = h
        if not running and not (work or wake or hot):
            return {"state":"paused"}
        if running and work and hot and not wake:
            return {"state":"busy"}
        if running and wake and not (work or hot):
            return {"state":"idle"}
        return {"unknown":"conflict"}
    if not h:
        return {"ask":"baseline"}
    if len(h)==1:
        return {"ask":"cut","field":p["source"]}
    if len(h)==2:
        # Select a witness outside the RAM counter backing.
        options = [k for k,v in p["menu"].items() if v=="event"]
        if len(options)!=1:
            return {"ask":"restore"}
        return {"ask":"observe","channel":options[0]}
    if len(h)==3:
        if isinstance(h[2],list):
            return {"unknown":"ambiguous"}
        return {"ask":"restore"}
    if h[0]!=[True,True] or h[3]!=h[0]:
        return {"unknown":"control"}
    event = h[2]
    if not event or event["epoch"]!=p["epoch"] or not event["tick"]:
        return {"unknown":"unavailable"}
    source,reported,stored = h[1]
    if source or event["source"]:
        return {"unknown":"ineffective"}
    if not event["target"]:
        return {"unknown":"conflict"} if stored or reported else {"finding":"shared stop"}
    if not stored:
        return {"finding":"missing store"} if not reported else {"unknown":"conflict"}
    return {"finding":"separate" if reported else "copied"}


if __name__=="__main__":
    print(json.dumps(step(json.load(sys.stdin))))
