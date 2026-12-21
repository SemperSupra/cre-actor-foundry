"""One read-only decision per invocation. No control commands or fault labels."""
import json
import sys


def step(packet):
    session = packet["session"]
    seen = packet["seen"]
    menu = packet["menu"]
    votes = {}
    for kind, reply in seen.items():
        if reply is None or reply.get("key") != [session, kind]:
            continue
        value = reply.get("active")
        if type(value) is not bool:
            continue
        domain = menu[kind]
        if domain in votes and votes[domain] != value:
            return {"unknown": "conflict"}
        votes[domain] = value
    for bit in (True, False):
        if list(votes.values()).count(bit) >= 2:
            if not bit and packet.get("confirm_pause"):
                # Two quiet channels may share a cause. Require the host thread.
                if "scheduler" not in seen and len(seen) < packet["limit"] and menu["scheduler"] not in votes:
                    return {"ask": "scheduler"}
                reply = seen.get("scheduler")
                if (not reply or reply.get("key") != [session, "scheduler"]
                        or reply.get("active") is not False):
                    return {"unknown": "unconfirmed pause"}
            return {"active": bit, "session": session}
    if len(seen) >= packet["limit"]:
        return {"unknown": "budget"}
    for kind in ("status", "memory", "scheduler"):
        if kind in menu and kind not in seen and menu[kind] not in votes:
            return {"ask": kind}
    return {"unknown": "insufficient"}


if __name__ == "__main__":
    print(json.dumps(step(json.load(sys.stdin)), sort_keys=True))
