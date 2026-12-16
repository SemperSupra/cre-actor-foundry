"""Diagnose a disposable, unattached QEMU block backend using an inferred projection."""
import json
import os
from pathlib import Path

from cre_foundry.lab_machine import Machine
from cre_foundry.projection import MIB, ask, digest, learn, project, require


class BlockLab(Machine):
    def __init__(self, size, readonly):
        super().__init__(2, 128)
        require(type(size) is int and 1 <= size <= 32 and type(readonly) is bool,
                "fixture bounds")
        self.size, self.readonly = size, readonly

    def _fixture(self, root):
        options = []
        for name, size, ro in (("other", 17, False), ("specimen", self.size, self.readonly)):
            path = root / name
            with path.open("xb") as f:
                f.truncate(size*MIB)
            options.extend(["-drive", f"if=none,id={name},format=raw,file={path},"
                            f"readonly={'on' if ro else 'off'}"])
        self.disk = root / "specimen"
        return options

    def observe(self):
        self._alive()
        return select(self._exchange("query-block"))

    def verify_host(self):
        """Read only this child process's open file descriptions on Linux."""
        self._alive()
        proc = Path("/proc") / str(self._process.pid)
        modes = set()
        for fd in (proc / "fd").iterdir():
            try:
                if not fd.samefile(self.disk):
                    continue
                lines = (proc / "fdinfo" / fd.name).read_text().splitlines()
                flags = next(line.split()[1] for line in lines if line.startswith("flags:"))
                modes.add(int(flags, 8) & os.O_ACCMODE)
            except FileNotFoundError:
                continue
        self._alive()
        require(modes in ({os.O_RDONLY}, {os.O_RDWR}), "unresolved backing access")
        return {"bytes": self.disk.stat().st_size, "readonly": modes == {os.O_RDONLY}}


def select(devices):
    require(type(devices) is list, "device list")
    matches = [d for d in devices if type(d) is dict and d.get("device") == "specimen"]
    require(len(matches) == 1, "ambiguous backend identity")
    return {"query-block": matches[0]}


def score(answer, host, minimum):
    reasons = []
    if host["bytes"] < minimum:
        reasons.append("undersized")
    if host["readonly"]:
        reasons.append("read-only")
    require(answer == dict(status="insufficient" if reasons else "ready",
                           reasons=reasons, short_bytes=max(minimum-host["bytes"], 0)),
            "incorrect block diagnosis")


def run():
    recipe = learn()
    identity = digest(recipe)
    trials = []
    for size, ro, floor in [(12, True, 8), (3, False, 8), (4, True, 10),
                            (10, False, 10), (16, False, 12)]:
        with BlockLab(size, ro) as m:
            observation = m.observe()
            reading = project(recipe, observation)
            answer = ask(dict(minimum=floor*MIB, reading=reading))
            host = m.verify_host()
            require(host == dict(bytes=size*MIB, readonly=ro) == reading, "host evidence")
            score(answer, host, floor*MIB)
            require(digest(recipe) == identity, "recipe drift")
        require(m.retired, "incomplete retirement")
        trials.append(dict(minimum=floor*MIB, host=host, answer=answer,
                           version=m.version, retired=m.retired))
    require(ask(dict(minimum=MIB, reading=None)) == {"status": "unknown"}, "missing data")
    return dict(panel="E", recipe=recipe, sha256=identity, trials=trials, missing="unknown")


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
