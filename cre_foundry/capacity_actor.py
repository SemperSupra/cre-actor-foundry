"""Infer a finite resource calculation from examples and request only missing inputs."""
import json
import sys
from itertools import product


SENSORS = {
    "cpu": ("query-cpus-fast", "count"),
    "ram_mib": ("query-memory-size-summary", "base-memory-mib"),
}
ROUND = ("floor", "ceil")
COMBINE = {"min": min, "max": max}
PROGRAMS = tuple(product(SENSORS, ROUND)) + tuple(product(COMBINE, ROUND, ROUND))
UNITS = ("unit_cpu", "unit_ram_mib")


def _unknown(why):
    return {"program": None, "capacity": None, "explanation": why}


def _positive(value):
    return type(value) is int and value > 0


def _evaluate(program, seen, units):
    """Return the value, next required metric if any, and supporting arithmetic."""
    op = program[0]
    metrics = (op,) if op in SENSORS else tuple(SENSORS)
    values, facts = [], []
    for metric, rounding in zip(metrics, program[1:], strict=True):
        if metric in seen:
            amount, unit = seen[metric], units["unit_" + metric]
            quotient, remainder = divmod(amount, unit)
            n = quotient + int(rounding == "ceil" and remainder != 0)
            values.append(n)
            facts.append(f"{metric} gives {rounding}({amount}/{unit}) = {n}")
    # A missing nonnegative term cannot change an already zero minimum.
    if len(values) < len(metrics) and not (op == "min" and 0 in values):
        return None, next(m for m in metrics if m not in seen), None
    result = COMBINE[op](values) if op in COMBINE else values[0]
    why = ". ".join(facts) + f". The {op} rule gives capacity {result}."
    return result, None, why


def decide(packet):
    if type(packet) is not dict or set(packet) != {"examples", "evidence", *UNITS}:
        return _unknown("Expected demonstrations, unit sizes and measurements.")
    examples, evidence = packet["examples"], packet["evidence"]
    if (type(examples) is not list or not examples or type(evidence) is not list
            or not all(_positive(packet[k]) for k in UNITS)):
        return _unknown("Missing examples or invalid input.")
    candidates = PROGRAMS
    for row in examples:
        if (type(row) is not dict or set(row) != {*SENSORS, *UNITS, "capacity"}
                or not all(_positive(row[k]) for k in (*SENSORS, *UNITS))
                or type(row["capacity"]) is not int or row["capacity"] < 0):
            return _unknown("Invalid demonstration.")
        candidates = [p for p in candidates if _evaluate(p, row, row)[0] == row["capacity"]]
    if len(candidates) != 1:
        return _unknown(f"{len(candidates)} programs fit. Exactly one is required.")
    seen = {}
    for row in evidence:
        if type(row) is not dict or set(row) != {"metric", "value", "valid"}:
            return _unknown("Malformed measurement.")
        metric = row["metric"]
        if (type(metric) is not str or metric not in SENSORS or metric in seen
                or row["valid"] is not True or not _positive(row["value"])):
            return _unknown("Unusable or repeated measurement.")
        seen[metric] = row["value"]
    program = candidates[0]
    value, missing, why = _evaluate(program, seen, packet)
    if missing is not None:
        query, operation = SENSORS[missing]
        return {"request": {"query": query, "op": operation, "metric": missing}}
    return {"program": list(program), "capacity": value, "explanation": why}


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("Oversized input")
        answer = decide(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (ValueError, RecursionError):
        answer = _unknown("Unusable input.")
    print(json.dumps(answer, sort_keys=True))
