"""Evaluator side of the blinded observation experiment."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

from cre_foundry.observation import Observation

POLICIES = ("guard", "retry", "paced", "reference")
PHASE_POLICIES = ("reference", "fast", "fixed", "fast_fixed")
SOURCES = ("observer_policy.py", "observer_worker.py")


@dataclass(frozen=True)
class Decision:
    slot: int | None
    cue: float
    reason: str
    attempts: int
    references: int
    losses: int


def validate(message):
    if type(message) is not list or len(message) != 3:
        raise ValueError("invalid decision")
    slot, cue, why = message
    if type(cue) is not float or not math.isfinite(cue):
        raise ValueError("invalid corrected cue")
    if why == "answer":
        if type(slot) is not int or slot not in range(4) or abs(cue) > 1.08:
            raise ValueError("invalid slot or answered cue")
    elif why not in ("ambiguous", "missing", "invalid") or slot is not None:
        raise ValueError("invalid abstention")
    return slot, cue, why


def run_actor(policy, cuts, samples, *, audit=None):
    """Send no fixtures, identifiers, outcomes or feedback to the worker."""
    if policy not in POLICIES + PHASE_POLICIES:
        raise ValueError("unknown policy")
    interval = 16 if policy in ("fast", "fast_fixed") else 32
    tape = hashlib.sha256()
    decisions = []
    with tempfile.TemporaryDirectory() as work:
        for name in SOURCES:
            shutil.copyfile(Path(__file__).with_name(name), Path(work) / name)
        args = [sys.executable, "-I", "-S", "-B", "-u", "observer_worker.py"]
        with subprocess.Popen(args, cwd=work, env={}, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as child:
            def send(payload):
                line = json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n"
                tape.update(line.encode())
                if audit is not None:
                    audit.append(json.loads(line))
                child.stdin.write(line)
                child.stdin.flush()

            try:
                send([policy, cuts])
                for i, sample in enumerate(samples):
                    send(sample.cue)
                    attempts = refs = lost = 0
                    while True:
                        raw = child.stdout.readline(256)
                        if not raw.endswith("\n"):
                            raise ValueError("missing or oversized worker response")
                        msg = json.loads(raw)
                        if msg == "reference":
                            if policy not in PHASE_POLICIES or i % interval or refs or attempts:
                                raise ValueError("unexpected calibration request")
                            send([Observation(v, i*4+j)() for j, v in enumerate(sample.reference)])
                            refs = 2
                        elif msg == "read":
                            if attempts and (attempts != 1 or lost != 1 or policy == "guard"):
                                raise ValueError("unexpected retry")
                            if sample.lost[attempts]:
                                send(None)
                                lost += 1
                            else:
                                send(Observation(sample.fine, i*4+2+attempts)())
                            attempts += 1
                        else:
                            slot, cue, why = validate(msg)
                            if bool(refs) != (policy in PHASE_POLICIES and i % interval == 0):
                                raise ValueError("missing calibration request")
                            if (why == "missing") != bool(attempts and lost == attempts):
                                raise ValueError("absence disposition mismatch")
                            decisions.append(Decision(slot, cue, why, attempts, refs, lost))
                            break
                child.stdin.close()
                if child.wait(timeout=5) or child.stdout.read():
                    raise ValueError("unexpected worker exit or extra output")
            finally:
                if child.poll() is None:
                    child.kill()
    return decisions, tape.hexdigest()
