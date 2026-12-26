"""Small two-observer timing and replay primitives. Standard library only."""
import concurrent.futures
import json
import os


def measure_pair(observer, labels):
    labels = tuple(labels)
    if len(labels) != 2 or len(set(labels)) != 2:
        raise ValueError("two distinct lanes required")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        reports = list(pool.map(observer, labels))
    for label, item in zip(labels, reports):
        if (item["lane"] != label or type(item["start"]) is not int or
                type(item["end"]) is not int or not 0 <= item["start"] <= item["end"]):
            raise ValueError("invalid observation")
    return reports, max(x["start"] for x in reports) < min(x["end"] for x in reports)


def persist_once(path, record):
    """Exclusive publication. An incomplete record requires reconciliation."""
    data = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
