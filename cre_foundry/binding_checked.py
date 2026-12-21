"""One JSON message per isolated process. No fixture or QEMU imports."""
import json
import sys


def solve(p):
    if "controls" in p:
        rows = p["controls"]
        if not rows:
            return None
        candidates = set.intersection(*[set(k for k, v in row.items() if v == name)
                                         for row, name in rows])
        if len(candidates) == 1:
            return {"op": "equal", "field": next(iter(candidates))}
        if candidates and "rename" in p["available"]:
            return {"ask": "rename"}
        return None

    token = p["session"]
    if "block" not in p:
        return {"ask": "block"}
    source = p["block"]
    if not source or source["session"] != token or not source["complete"]:
        return None
    goal = p["controller"]
    field = p["recipe"]["field"]
    matches = []
    for disk, row in source["rows"].items():
        if field not in row:
            return None
        if row[field] == goal:
            matches.append(disk)
    if len(matches) > 1:
        return None
    if "pci" not in p:
        return {"ask": "pci"}
    witness = p["pci"]
    if (not witness or witness["session"] != token or not witness["complete"]
            or source["domain"] == witness["domain"] or not witness["ids"]):
        return None
    if witness["ids"].count(goal) != len(matches):
        return None
    if "host" not in p:
        return {"ask": "host"}
    host = p["host"]
    if (not host or host["session"] != token or not host["complete"]
            or host["domain"] in (source["domain"], witness["domain"])
            or host["bindings"].get(goal) != (matches[0] if matches else None)):
        return None
    return {"backend": matches[0] if matches else None, "field": field,
            "session": token}


if __name__ == "__main__":
    print(json.dumps(solve(json.load(sys.stdin)), sort_keys=True))
