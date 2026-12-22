"""Bounded acceptance rules. Input never includes a fault label."""
import hashlib
import json
from experiments.window.policy import classify_counted, placement

PIN = "63a28a04ec12b164980247dd7ded3b42e9c403ed75b79827728233084dd93019"
LIMIT = 3


def decide(data,epoch,motion,receipt):
    value = classify_counted(data,epoch,motion)
    if value=="unknown" or receipt is None:
        return "unknown"
    expected = 0 if value=="shared stop" else 8
    return value if receipt==[epoch,8,expected] else "unknown"


def accept(index,source,views):
    if not source or hashlib.sha256(source).hexdigest()!=PIN:
        return None
    intended = json.loads(source)["slots"][index][0]
    return intended if placement(*views)==intended else None


def completion(start,observations):
    if not 1<=len(observations)<=LIMIT:
        return "isolate"
    for i,(acks,ends,irq,active) in enumerate(observations):
        if acks!=start+1 or irq!=30 or ends not in (start,start+1):
            return "isolate"
        if ends==start+1:
            return "complete" if not active and i==len(observations)-1 else "isolate"
        if active!=1<<30:
            return "isolate"
    return "isolate" if len(observations)==LIMIT else "wait"
