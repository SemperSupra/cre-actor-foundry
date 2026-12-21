"""One isolated decision step. Only data and bounded read requests cross the interface."""
import json
import sys


def leaves(node, prefix=()):
    if type(node) is dict:
        for k, v in node.items():
            yield from leaves(v, prefix+(k,))
    elif type(node) is str:
        yield prefix, node


def propose(rows, goal, disks):
    if len(rows) != len(disks) or len(set(disks)) != len(disks):
        return None
    maps = [dict(leaves(row)) for row in rows]
    columns = set.intersection(*(set(m) for m in maps)) if maps else set()
    ids = [p for p in columns if {m[p] for m in maps} == set(disks)]
    # Discover an identifier inside an opaque path, even when it is nested.
    links = [(p, i) for p in columns for i, m in enumerate(maps)
             if m[p].split("/").count(goal) == 1]
    if len(ids) != 1 or len(links) != 1 or ids[0] == links[0][0]:
        return None
    field, row = links[0]
    return {"op": "select-segment", "id": list(ids[0]), "path": list(field),
            "candidate": maps[row][ids[0]]}


def step(p):
    for reply in p["replies"].values():
        if reply is None or reply["session"] != p["session"]:
            return None
    seen = p["replies"]
    if "table" not in seen:
        return {"ask": "table"}
    plan = propose(seen["table"]["value"], p["goal"], p["ids"])
    if plan is None:
        return None
    if "launch" not in seen:
        return {"ask": "launch", "plan": plan}
    if seen["launch"]["value"] != plan["candidate"]:
        return None
    if "property" not in seen:
        return {"ask": "property", "plan": plan}
    if seen["property"]["value"] != plan["candidate"]:
        return None
    return {"session": p["session"], "backend": plan["candidate"], "plan": plan}


if __name__ == "__main__":
    print(json.dumps(step(json.load(sys.stdin)), sort_keys=True))
