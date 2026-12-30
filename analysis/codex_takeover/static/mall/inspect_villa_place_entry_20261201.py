"""核对PlaceFurniture原生绑定和编辑状态转交边界，不构造未知底板坐标。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)


if __name__ == '__main__':
    binding_address = 0x6423BF0
    binding = native.PE.get_data(binding_address-native.IB, 16)
    name_address, handler_address = struct.unpack('<QQ', binding)
    if (name_address, handler_address) != (0x578B0A0, 0x3660920) or native.string(name_address) != 'PlaceFurniture':
        raise ValueError('原PlaceFurniture绑定变化')
    windows = [function_evidence(address) for address in (
        0x3660920, 0x36611C0, 0x36E4910, 0x1A6A180, 0x36FDF30, 0x36FE140,
        0x36E4EB0, 0x36DBCE0)]
    asm = {row['address']: row['asm'] for window in windows for row in window['instructions']}
    checks = {
        '0x3660f93': 'call 0x1b0e820',
        '0x3661016': 'call 0x3691120',
        '0x3661037': 'call 0xf9fd50',
        '0x3661074': 'call 0xf9fd50',
        '0x36610fe': 'call 0x1e90b10',
        '0x3661115': 'call 0x36611c0',
        '0x3661232': 'call 0x1a6a180',
        '0x3661238': 'lea rdi, [rax + 0xb8]',
        '0x36612c8': 'movups xmmword ptr [rbx], xmm0',
        '0x366134a': 'call 0x36e4910',
        '0x366134f': 'mov rcx, qword ptr [rdi + 0xc0]',
        '0x3661363': 'lea r8, [r14 + 8]',
        '0x366136c': 'call qword ptr [rax + 0x10]',
        '0x36e517b': 'call 0x36dbce0',
        '0x36e5333': 'mov rsi, qword ptr [rax + 0xb8]',
        '0x36e533a': 'mov qword ptr [rax + 0xb8], rbx',
        '0x36dbf2f': 'call 0x1b17020',
        '0x36dbf8b': 'call 0x36dae10',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'原摆放路径变化: {address}: {asm[address]}')
    command = current_vtable_evidence(0x54C7938, 5)
    machine = current_vtable_evidence(0x578CE38, 4)
    if command['complete_object_locator']['type_name'] != '.?AVQSGeneralCmd@@':
        raise ValueError('原命令类型变化')
    if machine['complete_object_locator']['type_name'] != '.?AVVillaInteractStateMachine@@':
        raise ValueError('原交互状态机类型变化')
    output = Path(__file__).with_name('villa_place_entry_contract_20261201.json')
    report = dict(schema='villa-original-place-entry-contract-v1', as_of='2026-12-01',
        scope=dict(offline=True, game_started=False, production_code_modified=False, character_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
                      map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        current_pe_binding=dict(address=hex(binding_address), bytes=binding.hex(),
                                name_address=hex(name_address), name='PlaceFurniture', handler=hex(handler_address)),
        functions=windows, instruction_checks=checks, command_vtable=command, machine_vtable=machine,
        observations=[
            'The shipped PE binding pair names PlaceFurniture and points to 0x3660920.',
            'The historical handler has a branch through 0x36611c0: it retains the request variant in manager+0xb8 and forwards the event/variant through the current object at manager+0xc0, virtual slot +0x10.',
            'Another branch builds a QSGeneralCmd and attaches callbacks; the generic command type is not an entity-layout decoder.',
            'The bounded input-event function 0x36e4eb0 calls the previously identified auto-make path 0x36dbce0 and also clears manager+0xb8 in another branch.',
        ],
        next_boundary='Resolve the actual receiver/state selected for a normal villa placement and the writer of component parent+0x20 and initial XYZ/quaternion. This report has not established those values.',
        limits=[
            'Historical decrypted code and current packed-PE bytes are independently hashed in each window; no fresh runtime equivalence is claimed.',
            'A virtual forwarding site or callback type does not prove the identity or pose of a floor/root entity.',
            'No default template or 501/509/510 entity manifest is recovered by this report.',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), instruction_checks=len(checks),
                          current_pe_binding='PlaceFurniture -> 0x3660920', native_windows=len(windows)), ensure_ascii=False))
