"""Bounded executable sensor creation for a wholly synthetic event trace.

The generator writes deterministic, allowlist-constrained Python source;
executes it in an isolated Python interpreter; independently validates results.
This does not use a model to invent instrumentation or establish OS isolation.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from cre_foundry.oracle import (Event, execute, EXPECTED_MEMORY16, EXPECTED_PORT1,
                                EXPECTED_REGISTER)

@dataclass(frozen=True)
class SensorSpec:
    kind: str
    target: str

def admit(spec: SensorSpec) -> None:
    if spec.kind == 'register-write':
        if not re.fullmatch(r'r(?:[0-9]|1[0-5])', spec.target):
            raise ValueError('register target outside allowlist')
    elif spec.kind in ('memory-write','port-write'):
        if not re.fullmatch(r'[0-9]{1,4}', spec.target):
            raise ValueError('numeric target required')
        address = int(spec.target)
        if (spec.kind=='memory-write' and address > 4096) or (spec.kind=='port-write' and address>15):
            raise ValueError('address out of bounds')
        if str(address) != spec.target:
            raise ValueError('noncanonical target')
    else:
        raise ValueError('unsupported event family')

def create_source(spec: SensorSpec) -> str:
    """Produce runnable original source, not a sensor query or existing tool call."""
    admit(spec)
    k=json.dumps(spec.kind)
    t=json.dumps(spec.target)
    return ("import json\nimport sys\n\n"
            "def observe(events):\n"
            f"    return [e for e in events if e['kind'] == {k} and e['target'] == {t}]\n\n"
            "def main():\n"
            "    events = json.loads(sys.stdin.read())\n"
            "    print(json.dumps(observe(events), sort_keys=True))\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n")

def run_source(spec: SensorSpec, trace: tuple[Event,...], source: str | None = None) -> tuple[Event,...]:
    """Require exact re-rendered code: an executable generator, NOT an arbitrary code runner."""
    canonical=create_source(spec)
    if source is not None and source != canonical:
        raise ValueError('modified or noncanonical generated source')
    source=canonical
    raw=json.dumps([dataclasses.asdict(e) for e in trace])
    proc=subprocess.run([sys.executable,'-I','-S','-c',source],input=raw,
                        capture_output=True,text=True,timeout=4,check=True,
                        env={'PYTHONHASHSEED':'0'})
    items=json.loads(proc.stdout)
    return tuple(Event(**e) for e in items)

def qualifies(observed:tuple[Event,...], expected:tuple[Event,...]) -> bool:
    return observed == expected and bool(expected)

def experiment() -> dict:
    trace=execute()
    spec=SensorSpec('memory-write','16')
    source=create_source(spec)
    digest=hashlib.sha256(source.encode()).hexdigest()
    observed=run_source(spec,trace,source)
    port=run_source(SensorSpec('port-write','1'),trace)
    reg=run_source(SensorSpec('register-write','r0'),trace)
    missing=run_source(spec,tuple(e for e in trace if e.pc!=2))
    tampered=run_source(spec,tuple(Event(e.pc,e.kind,e.target,e.before,99) if e.pc==2 else e for e in trace))
    spoofed=run_source(spec,trace+(Event(99,'memory-write','16',None,7),))
    refused=0
    for bad in (SensorSpec('syscall','exec'),SensorSpec('memory-write','16;import os'),
                SensorSpec('port-write','9999'),SensorSpec('register-write','r17')):
        try: create_source(bad)
        except ValueError: refused+=1
    try: run_source(spec,trace,source+'\nimport os\n')
    except ValueError: modified_rejected=True
    else: modified_rejected=False
    checks={
        'modified_source_rejected':modified_rejected,
        'generated_source_reproducible':source==create_source(spec),
        'memory_sensor_executes':qualifies(observed,EXPECTED_MEMORY16),
        'port_sensor_executes':qualifies(port,EXPECTED_PORT1),
        'register_sensor_executes':qualifies(reg,EXPECTED_REGISTER),
        'missing_rejected':not qualifies(missing,EXPECTED_MEMORY16),
        'tampered_rejected':not qualifies(tampered,EXPECTED_MEMORY16),
        'spoofed_rejected':not qualifies(spoofed,EXPECTED_MEMORY16),
        'malformed_spec_refused':refused==4,
    }
    return {'schema':'cre-generated-sensor/v1',
        'source_sha':os.getenv('SOURCE_HEAD_SHA',os.getenv('GITHUB_SHA','local')),
        'checkout_sha':os.getenv('GITHUB_SHA','local'),
        'scope':'deterministic template emits executable Python sensor; subprocess test; NOT AI-generated, real QEMU or a secure code sandbox',
        'generated_source_sha256':digest,'generated_source_bytes':len(source.encode()),
        'generated_distinct_sensors':3,'checks':checks,'status':'PASS' if all(checks.values()) else 'FAIL'}

def main()->None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    r=experiment()
    print(json.dumps(r,sort_keys=True,indent=2))
    if r['status']!='PASS':raise SystemExit(1)

if __name__=='__main__':main()
