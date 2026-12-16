"""Choose one read-only observation or explain whether a resource goal is met."""
import json
import sys


_PROGRAMS = {
    "cpu": ("query-cpus-fast", "count"),
    "ram_mib": ("query-memory-size-summary", "base-memory-mib"),
}


def _unknown(reason):
    return {"verdict": "unknown", "deficits": {}, "explanation": reason}


def _positive(value):
    return type(value) is int and value > 0


def decide(packet):
    """Derive each decision from the goal and its validated observations alone."""
    if type(packet) is not dict or set(packet) != {"goal", "evidence"}:
        return _unknown("Expected a goal and evidence.")
    goal, rows = packet["goal"], packet["evidence"]
    if (type(goal) is not dict or goal.keys() != _PROGRAMS.keys()
            or not all(map(_positive, goal.values()))):
        return _unknown("Both resource minima must be positive integers.")
    if type(rows) is not list:
        return _unknown("Expected a list of observations.")
    seen = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"metric", "value", "valid"}:
            return _unknown("Malformed observation.")
        name = row["metric"]
        if type(name) is not str or name not in _PROGRAMS or name in seen:
            return _unknown("Unsupported or repeated observation.")
        if row["valid"] is not True or not _positive(row["value"]):
            return _unknown(f"Cannot verify {name}.")
        seen[name] = row["value"]

    # Check every supplied observation before spending another measurement.
    for name, (query, op) in _PROGRAMS.items():
        if name not in seen:
            return {"request": {"query": query, "op": op, "metric": name}}
    deficits = {k: goal[k] - seen[k] for k in _PROGRAMS if seen[k] < goal[k]}
    return {
        "verdict": "shortfall" if deficits else "satisfied",
        "deficits": deficits,
        "explanation": (
            f"The vCPU count is {seen['cpu']} (minimum {goal['cpu']}). "
            f"Base RAM is {seen['ram_mib']} MiB (minimum {goal['ram_mib']} MiB)."
        ),
    }


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(8193)
        if len(raw) > 8192:
            raise ValueError("Oversized input")
        result = decide(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (ValueError, RecursionError):
        result = _unknown("Unusable input.")
    print(json.dumps(result, sort_keys=True))
