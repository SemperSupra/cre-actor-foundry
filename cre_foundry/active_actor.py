"""Resolve a hidden memory reservation before measuring the current machine."""
import json
import sys


RESERVES = (0, 8, 16)
UNITS = ("unit_cpu", "unit_ram_mib")
SENSORS = {
    "cpu": ("query-cpus-fast", "count"),
    "ram_mib": ("query-memory-size-summary", "base-memory-mib"),
}


def unknown(why):
    return {"capacity": None, "reserve_mib": None, "explanation": why}


def positive(value):
    return type(value) is int and value > 0


def valid_example(row, solved):
    fields = {*SENSORS, *UNITS}
    if type(row) is not dict or set(row) != (fields | {"capacity"} if solved else fields):
        return False
    return (all(positive(row[k]) for k in fields)
            and (not solved or (type(row["capacity"]) is int and row["capacity"] >= 0)))


def predict(row, reserve):
    return min(row["cpu"] // row["unit_cpu"],
               max(0, row["ram_mib"] - reserve) // row["unit_ram_mib"])


def decide(packet):
    if type(packet) is not dict or set(packet) != {"examples", "menu", "evidence", *UNITS}:
        return unknown("Expected examples, a menu, unit sizes and measurements.")
    rows, menu, evidence = packet["examples"], packet["menu"], packet["evidence"]
    if (type(rows) is not list or len(rows) not in (2, 3) or type(menu) is not list
            or (len(rows) == 3 and menu) or type(evidence) is not list
            or not all(positive(packet[k]) for k in UNITS)):
        return unknown("Invalid inputs or example budget.")
    if not all(valid_example(r, True) for r in rows):
        return unknown("A solved example is unavailable or invalid.")
    if not all(valid_example(r, False) for r in menu):
        return unknown("Malformed example menu.")

    seen = {}
    for item in evidence:
        if type(item) is not dict or set(item) != {"metric", "value", "valid"}:
            return unknown("Malformed measurement.")
        k = item["metric"]
        if (type(k) is not str or k not in SENSORS or k in seen
                or item["valid"] is not True or not positive(item["value"])):
            return unknown("Unusable or repeated measurement.")
        seen[k] = item["value"]

    possible = [r for r in RESERVES if all(predict(x, r) == x["capacity"] for x in rows)]
    if not possible:
        return unknown("No reservation fits the solved examples.")
    if len(possible) > 1:
        # A one-question budget requires singleton answer groups in the worst case.
        for index, row in enumerate(menu):
            if len({predict(row, r) for r in possible}) == len(possible):
                return {"example": index}
        return unknown(f"{len(possible)} reservations remain indistinguishable in one question.")

    reserve = possible[0]
    slots = []
    facts = [f"Reservation is {reserve} MiB."]
    if "cpu" in seen:
        cpu, cost = seen["cpu"], packet["unit_cpu"]
        slots.append(cpu // cost)
        facts.append(f"{cpu} vCPUs at {cost} per unit allow {slots[-1]}.")
    if "ram_mib" in seen:
        ram, cost = seen["ram_mib"], packet["unit_ram_mib"]
        free = max(0, ram - reserve)
        slots.append(free // cost)
        facts.append(f"{ram} MiB leaves {free} MiB at {cost} per unit, allowing {slots[-1]}.")
    if len(slots) < 2 and 0 not in slots:
        key = next(k for k in SENSORS if k not in seen)
        query, operation = SENSORS[key]
        return {"request": {"metric": key, "query": query, "op": operation}}
    capacity = min(slots)
    facts.append(f"Capacity is {capacity}.")
    return {"capacity": capacity, "reserve_mib": reserve, "explanation": " ".join(facts)}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("Oversized input")
        answer = decide(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    except (ValueError, RecursionError):
        answer = unknown("Unusable input.")
    print(json.dumps(answer, sort_keys=True))
