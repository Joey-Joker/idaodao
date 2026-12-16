"""原72CF等级字段、缓存复制窗口及Lua等级检查；不推测服务端解锁时机。"""

from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace

import housing_villa_protocol as wire
from static.mall import emulate_empty_actor as interpreter
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK, STREAM
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


LUA = OUTPUT + 0x60000
SLOTS = OUTPUT + 0x61000
MANAGER = OUTPUT + 0x70000
VECTOR = OUTPUT + 0x72000
FRAME = STACK + 0x40000
REPORT = Path(__file__).with_name('villa_owned_level_flow_contract_20261202.json')


def run(cpu, start, *, stop=None, fixtures=None):
    previous = interpreter.instruction
    fixtures = {} if fixtures is None else fixtures
    modeled = []
    def instruction(address):
        original = previous(address)
        if address == stop:
            return SimpleNamespace(address=address, size=original.size, mnemonic='ret', operands=[],
                                   op_str='explicit window boundary')
        if address in fixtures:
            fixtures[address]()
            modeled.append(address)
            return SimpleNamespace(address=address, size=original.size, mnemonic='nop', operands=[], op_str='')
        return original
    interpreter.instruction = instruction
    cpu.put('rsp', STACK+0x80000)
    cpu.write(STACK+0x80000, 0, 8)
    try:
        result = cpu.run(start)
    finally:
        interpreter.instruction = previous
    return result, sorted(set(modeled))


def signed32(value):
    return value-2**32 if value & 0x80000000 else value


def lua_get(cpu):
    cpu.write(LUA+0x10, SLOTS, 8)
    cpu.write(LUA+0x18, SLOTS, 8)
    cpu.put('rcx', LUA)
    def convert():
        number = signed32(cpu.get('xmm0') & 0xFFFFFFFF)
        cpu.put('xmm0', int.from_bytes(struct.pack('<2d', float(number), 0.), 'little'))
    result, modeled = run(cpu, 0x223F410, fixtures={
        0x223F42E: lambda: cpu.put('rax', MANAGER),
        0x223F45C: convert,
    })
    assert result[0] == 1 and cpu.read(SLOTS+8, 4) == 3
    return struct.unpack('<d', cpu.bytes(SLOTS, 8))[0], modeled


def lua_check(cpu, threshold):
    cpu.write(SLOTS, int.from_bytes(struct.pack('<d', float(threshold)), 'little'), 8)
    cpu.write(SLOTS+8, 3, 4)
    cpu.write(LUA+0x10, SLOTS+16, 8)
    cpu.write(LUA+0x18, SLOTS, 8)
    cpu.put('rcx', LUA)
    def number():
        cpu.put('xmm0', int.from_bytes(struct.pack('<d', float(threshold)), 'little'))
    def convert():
        value = struct.unpack('<d', (cpu.get('xmm0') & (2**64-1)).to_bytes(8, 'little'))[0]
        cpu.put('esi', int(value))
    result, modeled = run(cpu, 0x223FE60, fixtures={
        0x223FECA: number,
        0x223FECF: convert,
        0x223FED3: lambda: cpu.put('rax', MANAGER),
    })
    assert result[0] == 1 and cpu.read(SLOTS+24, 4) == 1
    return bool(cpu.read(SLOTS+16, 4)), modeled


def probe(level):
    if level is None:
        cpu = CPU(b'')
        cpu.write(MANAGER+0x970, VECTOR, 8)
        cpu.write(MANAGER+0x978, VECTOR, 8)
        cpu.write(MANAGER+0x980, VECTOR+0x98, 8)
        copy_steps = 0
        decoder_consumed = 0
        expected = 0
    else:
        row = wire.owned_row(rid=0x7300000000000001, owner=0x10000034FA031, level=level,
                             fengshui=100, supplies=200, grand=0, sub=1, server=0, land=1,
                             name='level-fixture', description='', owned_at=1795840000)
        payload = wire.owned_reply(0x10000034FA031, [row])[12:]
        cpu = CPU(payload)
        cpu.reg.update(rdx=0x72CF, r8=STREAM, r9=1)
        status, decoder_consumed = cpu.run(0x3BAC610)
        assert (status, decoder_consumed) == (0, len(payload))
        assert cpu.read(OUTPUT+0x18+0x10, 4) == level
        before = cpu.steps
        cpu.put('rbp', FRAME)
        cpu.put('rbx', OUTPUT+0x18)
        run(cpu, 0x30B5843, stop=0x30B58D2)
        assert cpu.read(FRAME+0xF0, 4) == level
        # The intervening actor-profile string work does not write this level;
        # run the original scalar stores as their own explicit window.
        run(cpu, 0x30B5967, stop=0x30B5982)
        assert cpu.read(FRAME-0x60, 4) == level
        copy_steps = cpu.steps-before
        # Vector insertion is an explicit fixture, not a claim to execute the
        # whole receiver and all its UI/configuration side effects.
        for index, byte in enumerate(cpu.bytes(FRAME-0x70, 0x98)):
            cpu.write(VECTOR+index, byte, 1)
        cpu.write(MANAGER+0x970, VECTOR, 8)
        cpu.write(MANAGER+0x978, VECTOR+0x98, 8)
        cpu.write(MANAGER+0x980, VECTOR+0x98, 8)
        expected = level
    actual, modeled = lua_get(cpu)
    assert actual == expected
    assert cpu.read(MANAGER+0x978, 8)-cpu.read(MANAGER+0x970, 8) == 0x98
    checks = []
    for threshold in range(22):
        allowed, sites = lua_check(cpu, threshold)
        assert allowed == (expected >= threshold)
        checks.append(dict(threshold=threshold, allowed=allowed))
        modeled.extend(sites)
    return dict(input_level=level, returned_level=actual, decoder_consumed=decoder_consumed,
                native_copy_window_steps=copy_steps, native_steps=cpu.steps,
                empty_vector_initialized_by_original_append_and_constructor=level is None,
                checks=checks, modeled_sites=[hex(site) for site in sorted(set(modeled))])


def main():
    cases = [probe(level) for level in (None, 0, 1, 2, 3, 6, 9, 20)]
    windows = [window(start, end) for start, end in (
        (0x30B5843, 0x30B58D2), (0x30B5967, 0x30B5982),
        (0x223F410, 0x223F4A0), (0x223FE60, 0x223FF50))]
    functions = [function_evidence(address) for address in (0x2E280E0, 0x3105D70, 0x30B6630)]
    report = dict(schema='villa-owned-level-flow-contract-v1', as_of='2026-12-02', goal_status='active',
        historical_windows=windows, historical_functions=functions, cases=cases,
        case_count=len(cases), threshold_checks=sum(len(case['checks']) for case in cases),
        findings=[
            'Original 72CF decoding places row level at OUTPUT+0x18+0x10.',
            'The original receiver copy windows move that same value to the cached record member +0x10.',
            'GetActorVillaLevel and CheckActorVillaLevel read this member; comparisons are >= supplied threshold.',
            'An empty vector with spare capacity is appended and constructed by the original functions and returns level zero.'
        ],
        fixtures=['Manager lookup and Lua argument-number extraction are explicit boundaries.',
                  'cvtdq2pd and cvttsd2si are modeled only at the two inspected conversion sites for tested integer inputs.',
                  'Insertion of the converted record into the manager vector is explicit; the full 0x30b5760 receiver is not executed.',
                  'No level value, comparison result, empty append or record constructor is replaced by a fixture.'],
        limitations=['Historical saved instructions differ from protected current PE bytes; this is not live execution.',
                     'This proves client level data flow and empty-state behavior, not automatic server unlock/acquisition or level-up rules.'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        source_identity=dict(historical_code_sha256=sha256(native.DUMP).hexdigest(),
                             executable_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        scope=dict(production_changed=False, game_started=False, official_services_contacted=False,
                   production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
                         cases=len(cases), checks=report['threshold_checks'],
                         max_steps=max(case['native_steps'] for case in cases)), ensure_ascii=False))


if __name__ == '__main__':
    main()
