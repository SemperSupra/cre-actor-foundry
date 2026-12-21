"""Only named fixture actions and one read-only change expression."""
import json
import sys


def step(p):
    rows = p["history"]
    def ask(action, **kw):
        if len(rows) >= p["limit"]:
            return {"unknown":"budget"}
        return dict(ask=action, **kw)
    if not rows:
        return ask("baseline")
    if len(rows) == 1:
        return ask("calibrate")
    candidates = [k for k,v in rows[0].items() if v and rows[1].get(k) is False]
    if len(candidates)!=1:
        return {"unknown":"ambiguous"}
    recipe = dict(op="changed", slot=candidates[0], binding=p["binding"])
    if len(rows)==2:
        return ask("contrast", recipe=recipe)
    if rows[2] is None:
        return {"unknown":"rejected"}
    if len(rows)==3:
        return ask("restore", recipe=recipe)
    if rows[3] != [True,True,True]:
        return {"unknown":"restoration"}
    source, report, reference = rows[2]
    if source:
        return {"unknown":"ineffective"}
    if report and not reference:
        return {"unknown":"contradiction"}
    return {"finding":"separate" if report else "copy" if reference else "common"}


if __name__=="__main__":
    print(json.dumps(step(json.load(sys.stdin))))
