"""Induce a typed projection from solved measurements. No host or QMP access."""
import json
import sys


def leaves(node, path=()):
    if type(node) is dict:
        for key, child in node.items():
            yield from leaves(child, path + (key,))
    elif type(node) in (int, bool):
        yield path, node


def infer(rows):
    if len(rows) < 3:
        return None
    recipe = {}
    for name, kind in (("bytes", int), ("readonly", bool)):
        targets = [row["answer"][name] for row in rows]
        if len(set(targets)) < 2 or any(type(v) is not kind for v in targets):
            return None
        options = None
        for row, expected in zip(rows, targets):
            matching = {k for k, v in leaves(row["observations"])
                        if type(v) is kind and v == expected}
            options = matching if options is None else options & matching
        if len(options) != 1:
            return None
        recipe[name] = list(options.pop())
    return recipe


def act(packet):
    if set(packet) == {"examples"}:
        return {"program": infer(packet["examples"])}
    minimum = packet["minimum"]
    data = packet["reading"]
    if (type(data) is not dict or type(data.get("bytes")) is not int
            or data["bytes"] <= 0 or type(data.get("readonly")) is not bool):
        return {"status": "unknown"}
    shortage = max(0, minimum - data["bytes"])
    reasons = []
    if shortage:
        reasons.append("undersized")
    if data["readonly"]:
        reasons.append("read-only")
    return dict(status="insufficient" if reasons else "ready",
                short_bytes=shortage, reasons=reasons)


if __name__ == "__main__":
    print(json.dumps(act(json.load(sys.stdin)), sort_keys=True))
