"""One fixed online protocol. This file runs beside only the policy source."""
import json
import runpy
import sys


def exchange(request):
    print(json.dumps(request, allow_nan=False), flush=True)
    return json.loads(input())


def main():
    policy_type = runpy.run_path("observer_policy.py")["Policy"]
    policy, cuts = json.loads(input())
    actor = policy_type(policy, cuts)
    for line in sys.stdin:
        cue = json.loads(line)
        result = actor.step(cue, lambda: exchange("read"), lambda: exchange("reference"))
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
