"""核对原Add批次虚表路径、动作筛选位与AddMergeDataBuilder调用顺序。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT

HERE = Path(__file__).resolve().parent
REPORT = HERE / 'villa_builder_add_gate_contract_20261202.json'
DISPATCHER_REPORT = HERE / 'villa_builder_batch_contract_20261202.json'
GATE_REPORT = HERE / 'villa_merge_action_gate_contract_20261202.json'
TABLE = 0x56B8AA0


def span(start, end):
    historical = native.rd(start, end-start)
    current = native.PE.get_data(start-native.IB, end-start)
    instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
                         asm=(row.mnemonic+' '+row.op_str).rstrip())
                    for row in native.MD.disasm(historical, start)]
    decoded = sum(len(bytes.fromhex(row['bytes'])) for row in instructions)
    if decoded != end-start or len(current) != end-start:
        raise ValueError(f'incomplete selected Add span {start:#x}..{end:#x}')
    return dict(start=hex(start), end=hex(end), historical_sha256=sha256(historical).hexdigest(),
                current_pe_sha256=sha256(current).hexdigest(),
                historical_equals_current_pe=historical == current, instructions=instructions)


def main():
    historical_vtable = native.rd(TABLE, 40)
    current_vtable = native.PE.get_data(TABLE-native.IB, 40)
    historical_entries = struct.unpack('<5Q', historical_vtable)
    current_entries = struct.unpack('<5Q', current_vtable)
    if historical_entries != current_entries:
        raise ValueError('Add vtable pointer entries differ between local historical map and current PE')
    if historical_entries != (0x2E21CE0, 0x2E23970, 0x2E22550, 0x2E22990, 0x2E223A0):
        raise ValueError(('Add vtable entries changed', [hex(value) for value in historical_entries]))

    gate = span(0x2E223A0, 0x2E223B2)
    thunk = span(0x2E22550, 0x2E22559)
    gate_cases = []
    for mask in range(4):
        cpu = CPU(b'')
        action = OUTPUT+0x10000
        cpu.write(action+0x68, mask & 1, 1)
        cpu.write(action+0x69, (mask >> 1) & 1, 1)
        cpu.put('rdx', action)
        status, consumed = cpu.run(0x2E223A0)
        expected = int(mask == 3)
        if status != expected or consumed != 0:
            raise ValueError(('Add strategy gate changed', mask, status, consumed))
        gate_cases.append(dict(mask=mask, flag_0x68=mask & 1, flag_0x69=(mask >> 1) & 1, accepted=bool(status)))

    dispatcher = json.loads(DISPATCHER_REPORT.read_bytes())
    add_gate = json.loads(GATE_REPORT.read_bytes())
    loop = [row for row in dispatcher['dispatcher']['instructions']
            if 0x2E26457 <= int(row['address'], 16) <= 0x2E26520]
    if not any(row['asm'] == 'add rbx, 0xa8' for row in loop):
        raise ValueError('original 0xA8 action stride missing')
    addresses = {row['address']: row['asm'] for row in loop}
    expected_loop = {
        '0x2e26476': 'call 0x1ab6a10',
        '0x2e2647d': 'call 0x2e2b9f0',
        '0x2e26488': 'call 0x2e2bbb0',
        '0x2e264b1': 'call 0x2e2ca00',
        '0x2e264c3': 'call qword ptr [rax + 0x20]',
        '0x2e264d8': 'call qword ptr [rax + 0x10]',
        '0x2e264ee': 'call qword ptr [rax + 8]',
    }
    if any(addresses.get(address) != asm for address, asm in expected_loop.items()):
        raise ValueError('original Add strategy call order changed')

    report = dict(schema='villa-builder-add-gate-contract-v1', as_of='2026-12-02',
        target=dict(path=str(native.EXE_PATH), sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        historical_map=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
        source_reports=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
                        for path in (DISPATCHER_REPORT, GATE_REPORT)],
        add_vtable=dict(address=hex(TABLE), historical_sha256=sha256(historical_vtable).hexdigest(),
            current_pe_sha256=sha256(current_vtable).hexdigest(), entries=[hex(value) for value in historical_entries],
            historical_entries_equal_current_pe=historical_entries == current_entries),
        selected_spans=[gate, thunk], gate_cases=gate_cases,
        action_loop=dict(start='0x2e26457', end='0x2e26523', stride_bytes=0xA8,
            instructions=loop, call_order=expected_loop, add_builder_entry='0x2e23970'),
        findings=[
            'The original Add vtable slot +0x20 at 0x2e223a0 accepts a row only when both byte flags at row+0x68 and row+0x69 are nonzero.',
            'The original dispatcher loops over 0xA8-byte rows; after its row filters it calls Add slots +0x20, +0x10, then +8. The +8 target is AddMergeDataBuilder 0x2e23970.',
            'Add slot +0x10 begins with a thunk that advances the row pointer by 8 bytes and transfers to 0x2e22560.',
            'The historical and current PE Add vtable pointer arrays match, while selected code spans differ by hash; this does not establish current live execution.'
        ],
        limitations=[
            'The outer 0x2e26110 loop and the +0x10 body at 0x2e22560 were not executed as a single action.',
            'The row type filters at 0x2e2b9f0, 0x2e2bbb0 and 0x2e2ca00 remain unmodeled in this probe.',
            'This does not connect scene enumeration, native physics, persistence, network dispatch or game rendering.'
        ],
        next_action='Execute one 801 ordinary-furniture Add row through the dispatcher with only the identified external type/scene boundaries modeled, then connect its dirty output to the existing scene rebuild/output window.',
        scope=dict(offline_only=True, production_changed=False, game_started=False,
                   official_services_contacted=False, production_role_saves_modified=False))
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    check = json.loads(REPORT.read_bytes())
    if check['add_vtable'] != report['add_vtable'] or check['gate_cases'] != gate_cases:
        raise ValueError('Add gate contract readback mismatch')
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
        gate_cases=len(gate_cases), accepted_cases=sum(row['accepted'] for row in gate_cases),
        loop_rows=len(loop), add_builder_entry='0x2e23970'), ensure_ascii=False))


if __name__ == '__main__':
    main()
