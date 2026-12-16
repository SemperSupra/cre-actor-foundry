"""Learn an association indicator from paired field shapes, then explain constraints."""
import json
import sys


def decide(packet):
    if set(packet) in ({"examples"}, {"examples", "changed"}):
        rows = packet["examples"]
        if {row["present"] for row in rows} != {False, True}:
            return None
        candidates = set.union(*(set(r["paths"]) for r in rows))
        fits = [p for p in candidates if all((p in r["paths"]) == r["present"] for r in rows)]
        if "changed" in packet:
            fits = [p for p in fits if p in packet["changed"]]
        return dict(operation="nonempty-string", path=fits[0]) if len(fits) == 1 else None
    if not packet.get("fresh") or type(packet.get("association")) is not bool:
        return {"status": "unknown"}
    associated = packet["association"]
    if packet.get("inventory") is not associated:
        return {"status": "unknown"}
    problems = []
    if not associated:
        problems.append("no-consumer")
    if packet["readonly"]:
        problems.append("read-only")
    delta = max(0, packet["minimum"] - packet["bytes"])
    if delta:
        problems.append("undersized")
    return dict(status="blocked" if problems else "ready", reasons=problems, short_bytes=delta)


if __name__ == "__main__":
    print(json.dumps(decide(json.load(sys.stdin)), sort_keys=True))
