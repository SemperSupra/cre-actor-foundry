"""Synthetic VM instrumentation and independent fixture oracle (no real firmware)."""
from __future__ import annotations
import argparse
import json
import os
from dataclasses import dataclass

# Original six-step program, plus halt. All integers and semantics are public synthetic.
PROGRAM = (
    ('set','r0',4), ('add','r0',3), ('store','r0',16),
    ('emit','r0',1), ('add','r0',2), ('store','r0',32), ('halt',),
)

@dataclass(frozen=True)
class Event:
    pc: int
    kind: str
    target: str
    before: int | None
    after: int

@dataclass(frozen=True)
class Sensor:
    kind: str
    target: str

def execute(program: tuple[tuple, ...] = PROGRAM) -> tuple[Event, ...]:
    """Instrumented execution; this producer is NOT the independent oracle."""
    registers: dict[str, int] = {}
    memory: dict[int, int] = {}
    events: list[Event] = []
    for pc, instruction in enumerate(program):
        op = instruction[0]
        if op == 'halt':
            break
        if op in ('set','add'):
            register, operand = instruction[1:]
            old = registers.get(register, 0)
            new = operand if op == 'set' else old+operand
            registers[register] = new
            events.append(Event(pc,'register-write',register,old,new))
        elif op == 'store':
            register, address = instruction[1:]
            value = registers[register]
            old = memory.get(address)
            memory[address] = value
            events.append(Event(pc,'memory-write',str(address),old,value))
        elif op == 'emit':
            register, port = instruction[1:]
            events.append(Event(pc,'port-write',str(port),None,registers[register]))
        else:
            raise ValueError(f'unknown opcode {op}')
    return tuple(events)

def create_sensor(kind: str, target: str) -> Sensor:
    """Small declarative sensor creator, not an AI-generated tool implementation."""
    if kind not in ('register-write','memory-write','port-write'):
        raise ValueError('unsupported vantage')
    if not target:
        raise ValueError('sensor target must be explicit')
    return Sensor(kind,target)

def observe(sensor: Sensor, events: tuple[Event, ...]) -> tuple[Event, ...]:
    return tuple(e for e in events if e.kind == sensor.kind and e.target == sensor.target)

def qualify(sensor: Sensor, events: tuple[Event, ...], expected: tuple[Event, ...]) -> bool:
    """Trust an independently maintained expected fixture, not candidate status."""
    return observe(sensor,events) == expected and bool(expected)

# Human-authored independent expectations; intentionally not computed by execute().
EXPECTED_MEMORY16 = (Event(2,'memory-write','16',None,7),)
EXPECTED_PORT1 = (Event(3,'port-write','1',None,7),)
EXPECTED_REGISTER = (
    Event(0,'register-write','r0',0,4),
    Event(1,'register-write','r0',4,7),
    Event(4,'register-write','r0',7,9),
)

def experiment() -> dict:
    trace = execute()
    memory = create_sensor('memory-write','16')
    port = create_sensor('port-write','1')
    register = create_sensor('register-write','r0')
    tampered = tuple(Event(e.pc,e.kind,e.target,e.before,99) if e.pc == 2 else e for e in trace)
    missing = tuple(e for e in trace if e.pc != 2)
    spoofed = trace+(Event(99,'memory-write','16',None,7),)
    checks = {
        'register_vantage_qualified': qualify(register,trace,EXPECTED_REGISTER),
        'memory_vantage_qualified': qualify(memory,trace,EXPECTED_MEMORY16),
        'port_vantage_qualified': qualify(port,trace,EXPECTED_PORT1),
        'missing_rejected': not qualify(memory,missing,EXPECTED_MEMORY16),
        'spoofed_rejected': not qualify(memory,spoofed,EXPECTED_MEMORY16),
        'tampered_value_rejected': not qualify(memory,tampered,EXPECTED_MEMORY16),
        'wrong_vantage_rejected': not qualify(create_sensor('memory-write','17'),trace,EXPECTED_MEMORY16),
    }
    return {
        'schema':'cre-instrumentation-fixture/v1',
        'source_sha':os.getenv('SOURCE_HEAD_SHA', os.getenv('GITHUB_SHA','local')),
        'checkout_sha':os.getenv('GITHUB_SHA','local'),
        'scope':'synthetic, deterministic VM; validates declared sensor contracts, not actual QEMU or autonomous creation',
        'trace_events':len(trace), 'sensors_qualified':3,
        'checks':checks,'status':'PASS' if all(checks.values()) else 'FAIL',
    }

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    result=experiment()
    print(json.dumps(result,sort_keys=True,indent=2))
    if result['status'] != 'PASS':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
