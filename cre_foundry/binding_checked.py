"""Add a separately requested launch witness to the frozen block/PCI proposal."""
import json
import sys
from binding_actor import solve


def checked(packet):
    verdict = solve(packet)
    if not verdict or "backend" not in verdict:
        return verdict
    if "host" not in packet:
        return {"ask": "host"}
    host = packet["host"]
    if (not host or host["session"] != packet["session"] or not host["complete"]
            or host["domain"] in (packet["block"]["domain"], packet["pci"]["domain"])
            or host["bindings"].get(packet["controller"]) != verdict["backend"]):
        return None
    return verdict


if __name__ == "__main__":
    print(json.dumps(checked(json.load(sys.stdin)), sort_keys=True))
