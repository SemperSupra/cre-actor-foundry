"""Budgeted read selection over opaque handles and typed capabilities."""
import sys
import json


def step(p):
    menu, seen = p["menu"], p["seen"]
    def ask(k):
        if len(seen) >= p["limit"]:
            return {"unknown": "budget"}
        return {"ask": k}

    def choices(kind):
        return sorted((k for k in menu if menu[k][0] == kind), key=lambda k: (menu[k][1], k))

    status = choices("status")[0]
    if status not in seen:
        return ask(status)
    vote, stamp = seen[status]
    copies = []
    for k in choices("motion"):
        if k not in seen:
            return ask(k)
        if seen[k] is None:
            continue
        moved, origin = seen[k]
        if origin == stamp:
            copies.append(k)
            continue
        if moved and vote:
            return {"running": True, "suspect": copies}
        break
    key = choices("challenge")[0]
    if key not in seen:
        return ask(key)
    response = seen[key]
    if response is None or response[1] == stamp:
        return {"unknown": "missing", "suspect": copies}
    if response[0]:
        return {"running": True, "suspect": copies}
    if not vote and any(seen.get(k) and seen[k][1] != stamp and not seen[k][0]
                        for k in choices("motion")):
        return {"running": False, "suspect": copies}
    return {"unknown": "conflict", "suspect": copies}


if __name__ == "__main__":
    print(json.dumps(step(json.load(sys.stdin))))
