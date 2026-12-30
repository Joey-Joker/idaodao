"""只检查本地历史映射中 0x7278 的dispatcher分支及其直接解码器。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from static import current_listen_static as native
from static.mall import emulate_empty_actor as emulator
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

HERE = Path(__file__).resolve().parent
OUTPUT_PATH = HERE / 'villa_7278_dispatch_contract_20261202.json'
DISPATCHER = 0x3BAC610
DECODER = 0x3B9E0B0
SELECTOR = 0x7278


def span(start, end):
    historical = native.rd(start, end-start)
    current = native.PE.get_data(start-native.IB, end-start)
    instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
                         asm=(row.mnemonic+' '+row.op_str).rstrip())
                    for row in native.MD.disasm(historical, start)]
    decoded = sum(len(bytes.fromhex(row['bytes'])) for row in instructions)
    if decoded != end-start or len(current) != end-start:
        raise ValueError(f'incomplete selected byte span {start:#x}..{end:#x}: {decoded}/{end-start}')
    return dict(start=hex(start), end=hex(end), historical_sha256=sha256(historical).hexdigest(),
                current_pe_sha256=sha256(current).hexdigest(),
                historical_equals_current_pe=historical == current, instructions=instructions)


def main():
    selected = []
    previous = emulator.instruction

    def capture(address):
        row = previous(address)
        if (0x3BAC610 <= address < 0x3BAC6A9 or 0x3BAD09A <= address < 0x3BAD0A2
                or DECODER <= address < 0x3B9E1F3):
            selected.append(dict(address=hex(row.address), bytes=row.bytes.hex(),
                                 asm=(row.mnemonic+' '+row.op_str).rstrip()))
        return row

    emulator.instruction = capture
    body = struct.pack('>iiI', 0, 1, 815)
    cpu = CPU(body)
    cpu.reg.update(rdx=SELECTOR, r8=STREAM, r9=1)
    try:
        status, consumed = cpu.run(DISPATCHER)
    finally:
        emulator.instruction = previous

    dispatcher = span(0x3BAC610, 0x3BAC6A9)
    decoder = span(DECODER, 0x3B9E1F3)
    epilogue = span(0x3BAD09A, 0x3BAD0A2)
    asm = {row['address']: row['asm'] for row in dispatcher['instructions']}
    if asm['0x3bac618'] != 'add rdx, -0x7275' or asm['0x3bac639'] != 'mov eax, dword ptr [rcx + rdx*4 + 0x37ad0a4]':
        raise ValueError('selected dispatcher bytes no longer match the recorded switch form')
    switch_base = (0x3BAC639 - 0x37AC639)
    table = switch_base + 0x37AD0A4
    index = SELECTOR - 0x7275
    relative, = struct.unpack('<i', native.rd(table+index*4, 4))
    target = switch_base + relative
    decoded = [cpu.read(OUTPUT+offset, 4) for offset in (0, 4, 8)]
    if (index != 3 or target != 0x3BAC694 or status != 0 or consumed != len(body)
            or decoded != [0, 1, 815] or cpu.calls != [
                ('0x3bac69a', '0x3b9e0b0', hex(OUTPUT), hex(0x4000000000), 0)]):
        raise ValueError(('0x7278 dispatch probe changed', index, hex(target), status, consumed, decoded, cpu.calls))

    report = dict(schema='villa-7278-dispatch-contract-v1', as_of='2026-12-02',
        target=dict(path=str(native.EXE_PATH), sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        historical_map=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
        selected_spans=[dispatcher, decoder, epilogue],
        switch=dict(selector=hex(SELECTOR), normalization='selector - 0x7275', index=index,
            table_address=hex(table), entry_address=hex(table+index*4),
            signed_relative_entry=relative, raw_switch_branch_target=hex(target),
            resolution_status='unresolved_switch_branch'),
        probe=dict(body=body.hex(), status=status, consumed=consumed, decoded_u32=decoded,
            direct_calls=[dict(at=site, target=callee) for site, callee, *_ in cpu.calls],
            direct_decoder_call_target='0x3b9e0b0',
            visited_selected_instructions=selected),
        semantic_resolution=dict(message_name_proven=False, business_meaning_proven=False,
            villa_acquisition_or_warehouse_relationship_proven=False,
            reason='The local historical map proves only switch routing and decoder structure.'),
        findings=[
            'In the historical local map, 0x7278 normalizes to switch index 3 and reaches unresolved switch branch 0x3bac694.',
            'That branch directly calls array decoder 0x3b9e0b0. Its observed format is a 32-bit prefix, a bounded 32-bit count, then count 32-bit values; the one-value probe consumes 12 bytes.',
            'The map establishes decoder structure only. It does not establish a message name, business meaning, or a relationship to villa acquisition/warehouse handlers.'
        ],
        limitations=[
            'The selected historical dump bytes differ from the same-address current PE bytes; this is not evidence of current live execution.',
            'Only the dispatcher, selected decoder, and their local return path were inspected; no whole-image search was performed.',
            'The probe is an offline instruction interpreter run, not a game process or server request.'
        ],
        next_action='Pause the acquisition branch and continue the villa-specific ordinary-furniture Add/Delete/Modify path.',
        scope=dict(offline_only=True, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    check = json.loads(OUTPUT_PATH.read_bytes())
    if (check['switch'] != report['switch'] or check['probe']['decoded_u32'] != decoded
            or check['semantic_resolution']['villa_acquisition_or_warehouse_relationship_proven']):
        raise ValueError('contract readback mismatch')
    print(json.dumps(dict(path=str(OUTPUT_PATH), sha256=sha256(OUTPUT_PATH.read_bytes()).hexdigest(),
                          selector=hex(SELECTOR), index=index, raw_switch_branch_target=hex(target),
                          direct_decoder_call_target='0x3b9e0b0', consumed=consumed), ensure_ascii=False))


if __name__ == '__main__':
    main()
