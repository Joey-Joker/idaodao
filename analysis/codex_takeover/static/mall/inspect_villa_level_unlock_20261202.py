"""核对等级条件和仓库解锁的独立入口；不据此自动发放家具。"""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

from housing_villa_catalog import SOURCE, furniture, level_materials
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


OUTPUT_PATH = Path(__file__).with_name('villa_level_unlock_contract_20261202.json')


def main():
    executable_hash = sha256(native.EXE_PATH.read_bytes()).hexdigest()
    assert executable_hash == 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
    registrations = []
    for address, expected_name, expected_function in (
            (0x5330050, 'GetActorVillaLevel', 0x223F410),
            (0x5330140, 'CheckActorVillaLevel', 0x223FE60),
            (0x5330290, 'LuaVWhIsUnlock', 0x2240DB0)):
        raw = native.PE.get_data(address-native.IB, 16)
        name_address, function = struct.unpack('<QQ', raw)
        name = native.PE.get_data(name_address-native.IB, 80).split(b'\0', 1)[0].decode('ascii')
        assert (name, function) == (expected_name, expected_function)
        registrations.append(dict(address=hex(address), bytes=raw.hex(), sha256=sha256(raw).hexdigest(),
                                  name=name, function=hex(function), source='current PE rdata'))
    windows = [window(start, end) for start, end in (
        (0x223F410, 0x223F4A0), (0x223FE60, 0x223FF50), (0x3B9DC50, 0x3B9DE30))]
    functions = [function_evidence(address) for address in (0x2240DB0, 0x2104800)]
    instructions = {row['address']: row['asm'] for item in windows+functions for row in item['instructions']}
    for address, expected in {
        '0x223f42e': 'call 0x1dff560',
        '0x223f433': 'lea rdi, [rax + 0x970]',
        '0x223f44e': 'movd xmm0, dword ptr [rcx + 0x10]',
        '0x223fef9': 'cmp dword ptr [r8 + 0x10], esi',
        '0x223ff0c': 'setge cl',
        '0x2240e11': 'call 0x2104800',
        '0x2104902': 'cmp dword ptr [rax + 0x28], esi',
        '0x3b9dd11': 'cmp eax, 0xfa0',
    }.items():
        assert instructions[address] == expected, (address, instructions[address])

    probes = []
    cases = [('empty', struct.pack('>iI', 0, 0), 0, 8),
             ('one-prefix0', struct.pack('>iIII', 0, 1, 815, 1), 0, 16),
             ('one-prefix1', struct.pack('>iIII', 1, 1, 815, 1), 0, 16),
             ('two', struct.pack('>iIIIII', 0, 2, 801, 815, 2, 3), 0, 24),
             ('short-row', struct.pack('>iII', 0, 1, 815), -2, 12),
             ('negative-count', struct.pack('>ii', 0, -1), -6, 8),
             ('count4001', struct.pack('>iI', 0, 4001), -7, 8)]
    for label, body, expected_status, expected_consumed in cases:
        cpu = CPU(body)
        cpu.reg.update(rdx=0x7277, r8=STREAM, r9=1)
        status, consumed = cpu.run(0x3BAC610)
        status = status-2**32 if status >= 2**31 else status
        assert (status, consumed) == (expected_status, expected_consumed)
        row = dict(label=label, body=body.hex(), status=status, consumed=consumed,
                   dispatcher='0x3bac610', decoder='0x3b9dc50')
        if status == 0:
            count = cpu.read(OUTPUT+4, 4)
            row.update(first_field=cpu.read(OUTPUT, 4), count=count,
                       first_array=[cpu.read(OUTPUT+8+i*4, 4) for i in range(count)],
                       second_array=[cpu.read(OUTPUT+0x3E88+i*4, 4) for i in range(count)])
        probes.append(row)
    source = SOURCE.with_name('villa_furniture_original_20261128.json')
    thresholds = Counter(furniture()[tid].get('iUnlockInfo', '<absent>') for tid in level_materials())
    report = dict(schema='villa-level-unlock-investigation-v1', as_of='2026-12-02',
        production_changed=False, goal_status='active',
        identities=dict(executable=dict(path=str(native.EXE_PATH), sha256=executable_hash),
                        historical_code=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
                        historical_map=dict(path=str(native.MAP_PATH), sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest())),
        original_catalog=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest(),
                              selected_types=len(level_materials()), explicit_unlock_info_counts=dict(thresholds),
                              missing_iUnlockInfo_is_not_assigned_a_guessed_default=True),
        current_pe_bindings=registrations, historical_windows=windows, historical_functions=functions,
        observations=[
            'GetActorVillaLevel reads the first record of the vector at singleton(0x1dff560)+0x970, then dword +0x10; empty vector initialization calls 0x3105d70.',
            'CheckActorVillaLevel reads the same dword and performs a signed >= comparison against its supplied threshold.',
            'LuaVWhIsUnlock delegates to 0x2104800, which compares requested entity ID to tree-node dword +0x28, not its stock quantity.',
            'Level condition and warehouse-unlock lookup are distinct native entry points; recipe presence is not evidence of an unlocked warehouse key.',
            'The current local owned-land serializer supplies level=1; direct receiver/data-flow proof from the owned-land packet to this native vector remains outstanding.'
        ],
        structural_7277=dict(probes=probes, count_bound=4000,
            recovered_structure='i32 first field, i32 count, u32 first_array[count], u32 second_array[count]',
            message_name_proven=False, first_field_semantics_proven=False,
            purpose='Retain exact decoder evidence for the next request-builder/printer investigation; do not infer an unlock action from the numeric MID.'),
        limitations=[
            'Instruction bytes are from the historical saved code, and differ from protected current PE bytes; current PE bindings alone do not prove live execution.',
            'Client level getter/check semantics do not establish server acquisition, level-up fees, initial level, empty-list defaults or unlock timing.',
            'Ten selected original rows omit iUnlockInfo; their deserializer default and server interpretation still require evidence.'
        ],
        next_action='Trace original UI/request builder or message printer, prove the incoming level-vector consumer, then implement the actual unlock/acquisition transaction without mass-granting recipes.',
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scope=dict(offline_only=True, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    OUTPUT_PATH.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print(json.dumps(dict(path=str(OUTPUT_PATH), sha256=sha256(OUTPUT_PATH.read_bytes()).hexdigest(),
                         native_bindings=len(registrations), structural_probes=len(probes), thresholds=dict(thresholds)), ensure_ascii=False))


if __name__ == '__main__':
    main()
