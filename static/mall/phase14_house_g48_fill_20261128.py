from collections import deque
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import capstone


PREFIX = Path(__file__).with_suffix('')
ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR = PREFIX.parent / 'phase13_house_writer_candidate_flow_20261128.json'
SCAN = PREFIX.with_suffix('.scan.json')
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
START, END = 0x2F7D02E, 0x2F7D1AE


def decode(raw):
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    pending = deque([START])
    instructions, byte_owners, edges, unclosed = {}, {}, [], []
    conflicts = set()

    def edge(source, target, kind, follow):
        inside = target is not None and START <= target < END
        item = dict(source=hex(source), target=hex(target) if target is not None else None,
                    kind=kind, inside_window=inside)
        edges.append(item)
        if follow and inside:
            pending.append(target)
        elif follow:
            unclosed.append(dict(item, reason='leaves_fixed_window_not_read'))

    while pending:
        address = pending.popleft()
        if address in instructions:
            continue
        ins = next(decoder.disasm(raw[address - START:], address, count=1), None)
        if ins is None:
            unclosed.append(dict(source=hex(address), reason='no_complete_instruction_within_window'))
            continue
        reads, writes = ins.regs_access()
        row = dict(address=hex(address), bytes=ins.bytes.hex(), mnemonic=ins.mnemonic,
                   operands=ins.op_str, registers_read=[ins.reg_name(r) for r in reads],
                   registers_written=[ins.reg_name(r) for r in writes], operand_detail=[])
        for operand in ins.operands:
            if operand.type == capstone.x86.X86_OP_REG:
                detail = dict(kind='register', register=ins.reg_name(operand.reg),
                              access=operand.access, size=operand.size)
            elif operand.type == capstone.x86.X86_OP_IMM:
                detail = dict(kind='immediate', value=operand.imm,
                              hex_value=hex(operand.imm), size=operand.size)
            elif operand.type == capstone.x86.X86_OP_MEM:
                detail = dict(kind='memory', base=ins.reg_name(operand.mem.base),
                              index=ins.reg_name(operand.mem.index), scale=operand.mem.scale,
                              displacement=operand.mem.disp, access=operand.access, size=operand.size)
                if operand.mem.base == capstone.x86.X86_REG_RIP:
                    detail['rip_target'] = hex(address + ins.size + operand.mem.disp)
            else:
                detail = dict(kind='other', type=operand.type, size=operand.size)
            row['operand_detail'].append(detail)
        instructions[address] = row
        for byte in range(address, address + ins.size):
            for owner in byte_owners.get(byte, []):
                if owner != address:
                    conflicts.add(tuple(sorted((owner, address))))
            byte_owners.setdefault(byte, []).append(address)
        target = ins.operands[0].imm if len(ins.operands) == 1 and ins.operands[0].type == capstone.x86.X86_OP_IMM else None
        following = address + ins.size
        if ins.group(capstone.CS_GRP_RET) or ins.group(capstone.CS_GRP_IRET):
            row['terminator'] = 'return'
        elif ins.mnemonic in ('int3', 'ud2', 'hlt'):
            row['terminator'] = 'trap_or_halt'
        elif ins.group(capstone.CS_GRP_CALL):
            edge(address, target, 'direct_call_unfollowed' if target is not None else 'indirect_call_unfollowed', False)
            edge(address, following, 'assumed_call_return', True)
        elif ins.group(capstone.CS_GRP_JUMP):
            if ins.mnemonic in ('jmp', 'ljmp'):
                edge(address, target, 'unconditional_jump', target is not None)
                if target is None:
                    unclosed.append(dict(source=hex(address), reason='unresolved_indirect_jump'))
            else:
                edge(address, target, 'conditional_taken', target is not None)
                edge(address, following, 'conditional_not_taken', True)
        else:
            edge(address, following, 'fallthrough', True)
    rows = [instructions[address] for address in sorted(instructions)]
    return dict(start=hex(START), end_exclusive=hex(END), length=len(raw),
                bytes=raw.hex(), sha256=sha256(raw).hexdigest(),
                instructions=rows, control_flow_edges=edges,
                unfollowed_calls=[e for e in edges if e['kind'].endswith('_call_unfollowed')],
                unclosed_control_flow=unclosed,
                instruction_overlap_conflicts=[[hex(a), hex(b)] for a, b in sorted(conflicts)],
                returns=[r['address'] for r in rows if r.get('terminator') == 'return'],
                coverage=dict(reachable_instructions=len(rows), unique_decoded_bytes=len(byte_owners),
                              raw_bytes_not_decoded_as_reachable=len(raw) - len(byte_owners)))


def main():
    output, assembly = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.asm')
    if output.exists() or assembly.exists():
        raise FileExistsError('Preserve the fixed acquisition; analyze the saved result instead')
    scan_raw, prior_raw = SCAN.read_bytes(), PRIOR.read_bytes()
    scan, prior = json.loads(scan_raw), json.loads(prior_raw)
    assert scan['source']['dump_sha256'] == EXPECTED_DUMP
    assert scan['source']['map_sha256'] == EXPECTED_MAP
    assert scan['scan']['passes'] == 1 and scan['scan']['total_exact_target_candidates'] == 954
    assert scan['source']['prior_local_cfg_sha256'] == sha256(prior_raw).hexdigest()
    first = prior['windows'][0]
    root_read, = [r for r in first['instructions'] if r['address'] == '0x2f7cf96']
    assert root_read['bytes'] == '488b3dcb288703'
    assert root_read['operand_detail'][1]['rip_target'] == '0x67ef868'
    predecessor_edges = [e for e in first['unclosed_control_flow'] if e['target'] == hex(START)]
    assert {e['source'] for e in predecessor_edges} == {'0x2f7cfa0', '0x2f7d027'}
    map_raw = MAP.read_bytes()
    assert sha256(map_raw).hexdigest() == EXPECTED_MAP
    layout = json.loads(map_raw)
    code = DUMP.read_bytes()
    assert len(code) == 78626816 and sha256(code).hexdigest() == EXPECTED_DUMP
    assert END - START == 0x180
    region, = [r for r in layout['regions'] if r['va'] <= START and END <= r['va'] + r['size']]
    offset = region['off'] + START - region['va']
    raw = code[offset:offset + END - START]
    assert len(raw) == 0x180
    window = decode(raw)
    window.update(dump_offset=offset, matched_map_region=region,
                  root_provenance=dict(
                      existing_aligned_G_read=root_read,
                      incoming_saved_cfg_edges=predecessor_edges,
                      inherited_value='rdi is the existing G load or newly allocated G-owner candidate; ordinary x64 callee preservation assumed',
                      selection='one direct continuation of saved manager input/control flow, not address proximity or a new unaligned pattern root',
                      function_boundary_certified=False))
    report = dict(
        schema='phase14-house-g48-manager-continuation-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        source=dict(dump=DUMP.as_posix(), dump_bytes=len(code), dump_sha256=EXPECTED_DUMP,
                    map=MAP.as_posix(), map_sha256=EXPECTED_MAP,
                    complete_sha_verified_before_window=True,
                    scan=SCAN.as_posix(), scan_sha256=sha256(scan_raw).hexdigest(),
                    prior=PRIOR.as_posix(), prior_sha256=sha256(prior_raw).hexdigest(),
                    decoder='capstone', decoder_version=capstone.__version__,
                    producer=Path(__file__).as_posix(),
                    producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scan_result=dict(total_exact_target_candidates=954, recorded_candidate_limit=20,
                         selection_notice='Saved first-20 list is truncated; absence there is not absence near the manager. No rescan performed.',
                         new_window_uses_previously_aligned_manager_G_read=True),
        windows=[window],
        limits=['One fixed 0x180-byte window rooted at a saved direct CFG successor, not a provider function range.',
                'No call target is followed. Call-return edges are explicit graph-coverage assumptions.',
                'No PE metadata opened or transplanted. No second text pattern scan.',
                'No claim of table-entry dynamic type, vtable+d8 identity, successful initialization, or gameplay acceptance.'],
        actions=dict(new_windows=1, window_bytes=0x180, new_pattern_scan_passes=0,
                     production_writes=[], existing_test_writes=[], tests_run=0,
                     provider_calls=0, pe_reads=0, game_or_service_started=False,
                     target_process_read_or_attached=False, pending_changed=False,
                     agents_created_or_closed=0))
    text = '; One saved-CFG continuation window; no function boundary certification.\n'
    text += '\n'.join(r['address'] + '  ' + r['bytes'] + '  ' + r['mnemonic'] + ' ' + r['operands']
                      for r in window['instructions']) + '\n'
    with output.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    with assembly.open('x', encoding='utf-8', newline='\n') as f:
        f.write(text)
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert assembly.read_text(encoding='utf-8') == text
    print(json.dumps(dict(identity_verified=True, readback_verified=True,
                          window={k: v for k, v in window.items() if k not in ('bytes', 'instructions', 'control_flow_edges', 'root_provenance')},
                          output=output.as_posix()), ensure_ascii=False, indent=2))
    print(text)


if __name__ == '__main__':
    main()
