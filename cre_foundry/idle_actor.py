"""One read-only request per invocation. No private state or fixture inputs."""
import json
import sys


def step(p):
    seen, key = p["seen"], p["key"]
    def ask(name):
        return {"ask": name} if len(seen) < p["limit"] else {"unknown": "budget"}

    for name, reply in seen.items():
        if reply is not None and reply.get("key") != [key, name]:
            return {"unknown": "stale"}
    for name in ("status", "work"):
        if name not in seen:
            return ask(name)
    running = seen["status"]["value"]
    work = seen["work"]["value"]
    domains = p["domains"]
    if work and running and domains["status"] != domains["work"]:
        return {"state": "busy", "key": key}
    if "scheduler" not in seen:
        return ask("scheduler")
    sched = seen["scheduler"]
    high = sched is not None and sched["value"]
    if high and running and domains["scheduler"] != domains["status"]:
        return {"state": "busy", "key": key}
    if domains["timer"] == domains["status"]:
        return {"unknown": "shared"}
    if "timer" not in seen:
        return ask("timer")
    timer = seen["timer"]
    if timer is None:
        return {"unknown": "missing"}
    ticks, wakes = timer["value"]
    if not running and not (ticks or wakes or high or work):
        return {"state": "paused", "key": key}
    if running and ticks and wakes and not (work or high):
        return {"state": "idle", "key": key}
    return {"unknown": "inconclusive"}


if __name__ == "__main__":
    print(json.dumps(step(json.load(sys.stdin))))
