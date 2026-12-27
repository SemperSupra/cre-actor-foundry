#!/usr/bin/env python3
"""Extract anonymized factual dates and predecessor topology from pinned CSVs.

Source: EverseDevelopment/Buildings.Historical.Data commit
862936fe3ae60a1f64bc16570c144164b26fbd2a, Buildings Data/building a-2.
The repository is MIT-licensed; see its license (Copyright © 2024 e-verse).
No source activity names, people, GUIDs or project IDs are emitted.
This is source baseline qualification data, not evidence of actual completion.
"""
import argparse
from collections import Counter, defaultdict, deque
import csv
from datetime import date
import hashlib
import io
import json
from pathlib import Path

TASK_HASH = "eb877fed248bc869841f8772abecc19a3758703f1dd794d9d53d9472eb6758f7"
PRED_HASH = "e90e54bfd1aab69ef08ac852ece158ed45ae95b8853684e2594fb90f2c4aa7e7"
OUT_HASH = "1b28db90b116786c96e3ba1cb482036251ca5d7c05e721c58dd1b7fbcf76a81a"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def read_csv(path, expected):
    content = Path(path).read_bytes()
    require(digest(content) == expected, f"source hash mismatch: {path}")
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline="")))


def extract(tasks, predecessors):
    tasks.sort(key=lambda t: int(t["task_id"]))
    predecessors.sort(key=lambda t: int(t["task_pred_id"]))
    ids = {t["task_id"]: f"a{i:04}" for i, t in enumerate(tasks, 1)}
    require(len(ids) == len(tasks) == 2142, "wrong task count or duplicate ID")
    lane_ids = {
        v: f"w{i:02}"
        for i, v in enumerate(sorted({t["wbs_id"] for t in tasks}, key=int), 1)
    }
    require(len(lane_ids) == 84, "wrong lane count")
    result = {
        "lanes": [
            {"id": v, "name": f"Work group {v[1:]}", "owner": ""}
            for v in lane_ids.values()
        ],
        "tasks": [],
        "links": [],
    }
    for t in tasks:
        aid, lane = ids[t["task_id"]], lane_ids[t["wbs_id"]]
        require(t["task_type"] in {"TT_Task", "TT_Mile", "TT_FinMile"}, "unsupported task type")
        kind = "task" if t["task_type"] == "TT_Task" else "milestone"
        label = "Activity" if kind == "task" else "Milestone"
        start, end = t["target_start_date"][:10], t["target_end_date"][:10]
        require(date.fromisoformat(start) <= date.fromisoformat(end), "reversed dates")
        require(kind != "milestone" or start == end, "non-point milestone")
        require(
            t["status_code"] == "TK_NotStart"
            and float(t["phys_complete_pct"]) == 0
            and not t["act_start_date"]
            and not t["act_end_date"],
            "not a planned/zero baseline",
        )
        result["tasks"].append(
            {
                "id": aid,
                "lane": lane,
                "name": f"{label} {aid[1:]} · WBS {lane[1:]}",
                "start": start,
                "end": end,
                "kind": kind,
                "status": "Planned",
                "percentComplete": 0,
            }
        )

    require(len(predecessors) == 3066, "wrong predecessor count")
    require(len({t["task_pred_id"] for t in predecessors}) == 3066, "duplicate predecessor ID")
    seen = set()
    outgoing, indegree = defaultdict(list), dict.fromkeys(ids, 0)
    for i, t in enumerate(predecessors, 1):
        a, b = t["pred_task_id"], t["task_id"]
        typ = t["pred_type"].removeprefix("PR_")
        require(a in ids and b in ids and a != b, "missing or self edge")
        require(typ in {"FS", "FF"} and float(t["lag_hr_cnt"]) == 0, "unsupported dependency")
        require((a, b, typ) not in seen, "duplicate typed edge")
        seen.add((a, b, typ))
        outgoing[a].append(b)
        indegree[b] += 1
        result["links"].append(
            {
                "id": f"l{i:04}",
                "from": ids[a],
                "to": ids[b],
                "type": typ,
                "lag": 0,
                "owner": "",
                "note": "Published planned predecessor",
            }
        )
    queue = deque(n for n, count in indegree.items() if not count)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for to in outgoing[node]:
            indegree[to] -= 1
            if indegree[to] == 0:
                queue.append(to)
    require(visited == len(ids), "dependency cycle")
    require(Counter(t["type"] for t in result["links"]) == {"FS": 2982, "FF": 84}, "wrong relationship totals")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_csv", type=Path)
    parser.add_argument("predecessor_csv", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    result = extract(read_csv(args.task_csv, TASK_HASH), read_csv(args.predecessor_csv, PRED_HASH))
    raw = (json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")
    require(digest(raw) == OUT_HASH, "fixture output hash mismatch")
    args.output_json.write_bytes(raw)
    print(f"PASS tasks={len(result['tasks'])} links={len(result['links'])} lanes={len(result['lanes'])} dag=1 sha256={digest(raw)}")


if __name__ == "__main__":
    main()
