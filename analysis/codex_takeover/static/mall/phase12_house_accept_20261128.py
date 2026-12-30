"""Decode one identity-pinned historical window without following callees."""
from collections import deque
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import capstone


ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PREFIX = Path(__file__).with_suffix('')
START = 0x191CF50
END = START + 0x400
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


def main():
    output = PREFIX.with_suffix('.json')
    assembly = PREFIX.with_suffix('.asm')
    if output.exists() or assembly.exists():
        raise FileExistsError('Preserve existing phase12 evidence; do not rerun acquisition')
    map_bytes = MAP.read_bytes()
    assert sha256(map_bytes).hexdigest() == EXPECTED_MAP, 'Historical map identity mismatch'
    dump_bytes = DUMP.read_bytes()
    assert len(dump_bytes) == 78626816, 'Historical dump length mismatch'
    assert sha256(dump_bytes).hexdigest() == EXPECTED_DUMP, 'Historical dump identity mismatch'
    region, = [r for r in json.loads(map_bytes)['regions']
               if r['va'] <= START and END <= r['va'] + r['size']]
    offset = region['off'] + START - region['va']
    raw = dump_bytes[offset:offset + END - START]
    assert len(raw) == END - START
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    pending = deque([START])
    instructions = {}
    owners = {}
    edges = []
    unresolved = []

    def add_edge(origin, target, kind, follow):
        edges.append(dict(source=hex(origin), target=hex(target) if target is not None else None,
                          kind=kind, inside_window=target is not None and START <= target < END))
        if follow and target is not None:
            if START <= target < END:
                pending.append(target)
            else:
                unresolved.append(dict(address=hex(origin), target=hex(target),
                                       reason='control_flow_leaves_explicit_window', kind=kind))

    while pending:
        address = pending.popleft()
        if address in instructions:
            continue
        if address in owners:
            raise ValueError('Control-flow target overlaps another decoded instruction: ' + hex(address))
        ins = next(decoder.disasm(raw[address - START:], address, count=1), None)
        if ins is None:
            unresolved.append(dict(address=hex(address), reason='no_complete_instruction_in_window'))
            continue
        row = dict(address=hex(address), bytes=ins.bytes.hex(), size=ins.size,
                   mnemonic=ins.mnemonic, operands=ins.op_str, operand_detail=[])
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_REG:
                item = dict(kind='register', register=ins.reg_name(op.reg), size=op.size, access=op.access)
            elif op.type == capstone.x86.X86_OP_IMM:
                item = dict(kind='immediate', value=op.imm, hex_value=hex(op.imm), size=op.size)
            elif op.type == capstone.x86.X86_OP_MEM:
                item = dict(kind='memory', base=ins.reg_name(op.mem.base), index=ins.reg_name(op.mem.index),
                            scale=op.mem.scale, displacement=op.mem.disp, size=op.size, access=op.access)
                if op.mem.base == capstone.x86.X86_REG_RIP:
                    item['rip_target'] = hex(address + ins.size + op.mem.disp)
            else:
                item = dict(kind='other', type=op.type, size=op.size)
            row['operand_detail'].append(item)
        instructions[address] = row
        for occupied in range(address, address + ins.size):
            if occupied in owners and owners[occupied] != address:
                raise ValueError('Overlapping instruction bytes')
            owners[occupied] = address
        target = (ins.operands[0].imm if len(ins.operands) == 1
                  and ins.operands[0].type == capstone.x86.X86_OP_IMM else None)
        next_address = address + ins.size
        if ins.group(capstone.CS_GRP_RET) or ins.group(capstone.CS_GRP_IRET):
            row['terminator'] = 'return'
        elif ins.mnemonic in ('int3', 'ud2', 'hlt'):
            row['terminator'] = 'trap_or_halt'
        elif ins.group(capstone.CS_GRP_CALL):
            add_edge(address, target, 'direct_call' if target is not None else 'indirect_call', False)
            add_edge(address, next_address, 'call_return_assumed_for_static_coverage', True)
        elif ins.group(capstone.CS_GRP_JUMP):
            if ins.mnemonic in ('jmp', 'ljmp'):
                add_edge(address, target, 'unconditional_jump', target is not None)
                if target is None:
                    unresolved.append(dict(address=hex(address), reason='unresolved_indirect_jump'))
            else:
                add_edge(address, target, 'conditional_taken', target is not None)
                add_edge(address, next_address, 'conditional_not_taken', True)
        else:
            add_edge(address, next_address, 'fallthrough', True)

    rows = [instructions[a] for a in sorted(instructions)]
    report = dict(
        schema='phase12-house-accept-pinned-window-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        seed=dict(call_site='0x191ec6f', bytes='e8dce2ffff', target=hex(START),
                  prior_evidence=(ROOT / 'static/mall/phase11_house_direct_edge_20261128.slice3.json').as_posix()),
        source=dict(dump=DUMP.as_posix(), dump_bytes=len(dump_bytes), dump_sha256=EXPECTED_DUMP,
                    map=MAP.as_posix(), map_bytes=len(map_bytes), map_sha256=EXPECTED_MAP,
                    matched_map_region=region, decoder='capstone', decoder_version=capstone.__version__,
                    producer=Path(__file__).as_posix(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        window=dict(start=hex(START), end_exclusive=hex(END), length=len(raw), dump_offset=offset,
                    bytes=raw.hex(), sha256=sha256(raw).hexdigest(), tail_extension_bytes=0),
        instructions=rows, control_flow_edges=edges,
        direct_calls=[e for e in edges if e['kind'] == 'direct_call'],
        indirect_calls=[e for e in edges if e['kind'] == 'indirect_call'],
        comparisons=[r for r in rows if r['mnemonic'] in ('cmp', 'test')],
        immediate_0x2f_instructions=[r for r in rows if any(o.get('kind') == 'immediate'
                                      and o['value'] == 0x2f for o in r['operand_detail'])],
        returns=[r['address'] for r in rows if r.get('terminator') == 'return'],
        unresolved_control_flow=unresolved,
        coverage=dict(decoded_reachable_instructions=len(rows), decoded_reachable_bytes=len(owners),
                      bytes_not_decoded_as_reachable=len(raw) - len(owners)),
        limits=[
            'Historical dump/map identity only; current PE identity and execution are not observed.',
            'A bounded window and entry-rooted static graph, not provider-established function boundaries.',
            'Conditional paths are included syntactically; feasibility is not asserted.',
            'Call-return successors are coverage assumptions; no callee bodies or referenced data are read.',
            'Undecoded bytes remain preserved raw; no padding, emulation, server or probability inference.'
        ],
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0, rea_mcp_calls=0,
                     current_pe_read=False, target_launched_or_attached=False, pending_changed=False))
    with output.open('x', encoding='utf-8', newline=chr(10)) as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write(chr(10))
    text = '; Entry-rooted static reachable instructions within one historical window; no callee traversal.\n'
    text += '\n'.join(r['address'] + '  ' + r['bytes'] + '  ' + r['mnemonic'] + ' ' + r['operands'] for r in rows) + '\n'
    with assembly.open('x', encoding='utf-8', newline=chr(10)) as f:
        f.write(text)
    back = json.loads(output.read_text(encoding='utf-8'))
    assert back == report
    assert sha256(bytes.fromhex(back['window']['bytes'])).hexdigest() == back['window']['sha256']
    assert assembly.read_text(encoding='utf-8') == text
    print(json.dumps(dict(output=output.as_posix(), assembly=assembly.as_posix(),
                          identity_verified=True, readback_verified=True,
                          window={k: v for k, v in report['window'].items() if k != 'bytes'},
                          coverage=report['coverage'], returns=report['returns'],
                          direct_calls=report['direct_calls'], indirect_calls=report['indirect_calls'],
                          unresolved=unresolved), ensure_ascii=False, indent=2))
    print(text)


if __name__ == '__main__':
    main()
