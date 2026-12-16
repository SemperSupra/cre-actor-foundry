"""Fresh read-only tests of device association with independent host evidence."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cre_foundry.block_lab import NoConsumer
from cre_foundry.projection import MIB, ask, digest, learn, project, require


class Paired(NoConsumer):
    def __init__(self, size, readonly, connected, identity="storage"):
        super().__init__(size, readonly)
        require(identity in ("storage", "alternate"), "invalid identity")
        self.connected = connected
        self.identity = identity

    def _fixture(self, root):
        args = super()._fixture(root)
        args.extend(["-device", "virtio-blk-pci,drive=other,id=unrelated"])
        if self.connected:
            args.extend(["-device", f"virtio-blk-pci,drive=specimen,id={self.identity}"])
        return args

    def inventory(self):
        self._alive()
        return corroborate(self._exchange("query-pci"), self.identity)


def corroborate(buses, identity="storage"):
    # Independent QMP query, same emulator. Use the unrelated disk as a liveness control.
    ids = [dev.get("qdev_id") for bus in buses for dev in bus["devices"]
           if dev["id"]["vendor"] == 0x1af4 and dev["id"]["device"] in (0x1001, 0x1042)]
    if sorted(str(k) for k in ids) == [identity, "unrelated"]:
        return True
    if ids == ["unrelated"]:
        return False
    return None


def paths(data, prefix=""):
    """No string values, paths of files or device IDs cross the learner boundary."""
    for name, value in data.items():
        key = prefix + "/" + name
        if type(value) is str and value:
            yield key, value
        if type(value) is dict:
            yield from paths(value, key)


def worker(packet):
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(Path(__file__).with_name("association_actor.py"), Path(work) / "actor.py")
        result = subprocess.run([sys.executable, "-I", "-B", "-S", "actor.py"],
                                input=json.dumps(packet, allow_nan=False).encode(), cwd=work,
                                env={}, capture_output=True, timeout=5, check=True)
        require(not result.stderr and len(result.stdout) < 2048, "actor protocol")
        return json.loads(result.stdout)


def calibrate():
    examples = []
    for connected, ro in [(False, False), (True, True), (True, False), (False, True)]:
        with Paired(2, ro, connected) as m:
            view = dict(paths(m.observe()))
            if connected and not ro:
                original = view
            fields = sorted(view)
            observed = m.inventory()
            require(observed is connected, f"calibration inventory {observed}")
        require(m.retired, "calibration retirement")
        examples.append(dict(paths=fields, present=observed))
    with Paired(2, False, True, "alternate") as m:
        changed_view = dict(paths(m.observe()))
        require(m.inventory() is True, "renamed PCI witness")
    require(m.retired, "intervention retirement")
    changed = sorted(k for k in original.keys() & changed_view.keys() if original[k] != changed_view[k])
    fields = set.union(*(set(r["paths"]) for r in examples))
    fits = sorted(k for k in fields if all((k in r["paths"]) == r["present"] for r in examples))
    initial = worker(dict(examples=examples))
    print("CANDIDATES", json.dumps(dict(fits=fits, changed=changed)), file=sys.stderr)
    require((len(fits) == 1) == (initial is not None), "presence control")
    program = worker(dict(examples=examples, changed=changed))
    require(program == dict(operation="nonempty-string", path="/query-block/qdev"),
            f"independent admission rejected {program}")
    return program, examples, dict(fits=fits, initial=initial, changed=changed, retired=m.retired)


def check(finding, connected, ro, size, minimum):
    reasons = [reason for reason, active in zip(("no-consumer", "read-only", "undersized"),
                                               (not connected, ro, size < minimum)) if active]
    require(finding == dict(status="blocked" if reasons else "ready", reasons=reasons,
                            short_bytes=max(0, minimum-size)*MIB), "incorrect findings")


def run():
    program, calibration, intervention = calibrate()
    fixed = learn()
    trials = []
    for size, ro, minimum in [(6, False, 6), (8, True, 6), (14, False, 15), (15, True, 19)]:
        for connected in (False, True):
            with Paired(size, ro, connected) as m:
                data = m.observe()
                projection = project(fixed, data)
                require(projection is not None, "missing projection")
                old = ask(dict(minimum=minimum*MIB, reading=projection))
                associated = program["path"] in dict(paths(data))
                pci = m.inventory()
                packet = dict(fresh=True, association=associated, inventory=pci,
                              minimum=minimum*MIB, **projection)
                outcome = worker(packet)
                host = m.verify_host()
                require(host["bytes"] == projection["bytes"] == size*MIB
                        and projection["readonly"] is ro, "size or access")
                require(host["readonly"] is (ro or not connected), "descriptor change")
                require(associated is pci is connected, "attachment disagreement")
                check(outcome, connected, ro, size, minimum)
            require(m.retired, "scored retirement")
            trials.append(dict(observations=packet, finding=outcome, baseline=old,
                               host=host, retired=m.retired, qemu=m.version))
    controls = {}
    for key, value in (("fresh", False), ("inventory", None), ("association", None),
                       ("conflict", False)):
        altered = dict(trials[1]["observations"])
        altered[key if key != "conflict" else "inventory"] = value
        decision = worker(altered)
        require(decision == {"status": "unknown"}, "false readiness")
        controls[key] = decision["status"]
    return dict(panel="association", program=program, calibration=calibration,
                fixed_digest=digest(fixed), trials=trials, controls=controls, intervention=intervention, retired=13)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":")))
