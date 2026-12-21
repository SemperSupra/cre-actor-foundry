"""One bounded decision. No fixture labels or emulator access."""
import json
import sys


def step(p):
    history = p["history"]
    def ask(action):
        return {"ask":action} if len(history) < p["limit"] else {"unknown":"budget"}

    if p["goal"] == "relation":
        if not history:
            return ask("baseline")
        if history[0] != [True, True]:
            return {"unknown":"no contrast"}
        if len(history) == 1:
            return ask("suppress")
        if len(history) == 2:
            return ask("restore")
        if history[2] != history[0] or history[1][0]:
            return {"unknown":"invalid intervention"}
        if len(history) == 3:
            return ask("scheduler")
        if history[3] is not True:
            return {"unknown":"no activity witness"}
        return {"relation":"separate" if history[1][1] else "follows"}
    if not history:
        return ask("status")
    if len(history) == 1:
        return ask("scheduler")
    if len(history) == 2:
        return ask("echo")
    status, high = history[:2]
    response = history[-1]
    if response and response != [p["base"] + len(history)-3]:
        return ask("retry") if len(history) == 3 else {"unknown":"stale"}
    if status and response and high is not None:
        return {"state":"busy" if high else "idle"}
    if status is False and high is False and response == []:
        return {"state":"paused"}
    return {"unknown":"conflict"}


if __name__ == "__main__":
    print(json.dumps(step(json.load(sys.stdin))))
