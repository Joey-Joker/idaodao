"""Two user-selected historical CFG windows; candidate roots are not certified boundaries."""
from collections import deque
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import capstone


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR = PREFIX.parent / 'phase13_house_writer_bounds_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
WINDOWS = ((0x2F7CF50, 0x2F7D02E, 0x2F7D027, '48893d3a288703', 'rdi'),
           (0x33186E0, 0x331875D, 0x3318756, '4c892d0b714d03', 'r13'))


def analyze_window(raw, start, end, writer, expected, source_register):
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    pending = deque([start])
    instructions, owners, parents = {}, {}, {start: None}
    edges, unclosed, conflicts = [], [], set()

    def edge(origin, target, kind, follow):
        item = dict(source=hex(origin), target=hex(target) if target is not None else None,
                    kind=kind, inside_window=target is not None and start <= target < end)
        edges.append(item)
        if follow and target is not None:
            if start <= target < end:
                if target not in parents:
                    parents[target] = item
                pending.append(target)
            else:
                unclosed.append(dict(source=hex(origin), target=hex(target), kind=kind,
                                     reason='leaves_explicit_window_no_read'))

    while pending:
        address = pending.popleft()
        if address in instructions:
            continue
        ins = next(decoder.disasm(raw[address - start:], address, count=1), None)
        if ins is None:
            unclosed.append(dict(source=hex(address), reason='no_complete_instruction_within_window'))
            continue
        reads, writes = ins.regs_access()
        row = dict(address=hex(address), bytes=ins.bytes.hex(), mnemonic=ins.mnemonic,
                   operands=ins.op_str, registers_read=[ins.reg_name(x) for x in reads],
                   registers_written=[ins.reg_name(x) for x in writes], operand_detail=[])
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_REG:
                detail = dict(kind='register', register=ins.reg_name(op.reg), access=op.access, size=op.size)
            elif op.type == capstone.x86.X86_OP_IMM:
                detail = dict(kind='immediate', value=op.imm, hex_value=hex(op.imm), size=op.size)
            elif op.type == capstone.x86.X86_OP_MEM:
                detail = dict(kind='memory', base=ins.reg_name(op.mem.base), index=ins.reg_name(op.mem.index),
                              scale=op.mem.scale, displacement=op.mem.disp, access=op.access, size=op.size)
                if op.mem.base == capstone.x86.X86_REG_RIP:
                    detail['rip_target'] = hex(address + ins.size + op.mem.disp)
            else:
                detail = dict(kind='other', type=op.type, size=op.size)
            row['operand_detail'].append(detail)
        instructions[address] = row
        for occupied in range(address, address + ins.size):
            for owner in owners.get(occupied, []):
                if owner != address:
                    conflicts.add(tuple(sorted((owner, address))))
            owners.setdefault(occupied, []).append(address)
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
    rows = [instructions[a] for a in sorted(instructions)]
    witness = []
    if writer in instructions:
        address = writer
        while address != start:
            parent = parents[address]
            witness.append(parent)
            address = int(parent['source'], 16)
        witness.reverse()
    ancestors = {writer} if writer in instructions else set()
    changed = True
    while changed:
        changed = False
        for item in edges:
            if item['kind'].endswith('_unfollowed') or item['target'] is None:
                continue
            a, b = int(item['source'], 16), int(item['target'], 16)
            if b in ancestors and a not in ancestors:
                ancestors.add(a)
                changed = True
    aliases = {'rdi', 'edi', 'di', 'dil'} if source_register == 'rdi' else {'r13', 'r13d', 'r13w', 'r13b'}
    source_assignments = [dict(instruction=r, can_reach_writer_in_local_graph=int(r['address'], 16) in ancestors)
                          for r in rows if aliases.intersection(r['registers_written'])]
    decoded_writer = instructions.get(writer)
    aligned = decoded_writer is not None and decoded_writer['bytes'] == expected
    destination_matches = aligned and decoded_writer['mnemonic'] == 'mov' and any(
        d.get('rip_target') == '0x67ef868' and d.get('access', 0) & capstone.CS_AC_WRITE
        for d in decoded_writer['operand_detail'])
    return dict(
        start=hex(start), end_exclusive=hex(end), length=len(raw), bytes=raw.hex(), sha256=sha256(raw).hexdigest(),
        root_status='user-authorized candidate start only; not a certified function or instruction boundary',
        instructions=rows, control_flow_edges=edges,
        writer=dict(address=hex(writer), expected_bytes=expected, source_register=source_register,
                    raw_bytes_match=raw[writer-start:writer-start+7].hex() == expected,
                    decoded_at_exact_address=decoded_writer is not None, aligned_expected_instruction=aligned,
                    decoded_destination_is_global=bool(destination_matches),
                    structurally_reached_from_candidate_root=writer in instructions,
                    witness_path=witness, witness_assumed_call_returns=[e for e in witness if e['kind'] == 'assumed_call_return'],
                    containing_other_instruction_starts=[hex(a) for a, r in instructions.items()
                        if a < writer < a + len(bytes.fromhex(r['bytes']))]),
        source_register_assignments=source_assignments,
        unfollowed_calls=[e for e in edges if e['kind'].endswith('_call_unfollowed')],
        unclosed_control_flow=unclosed, instruction_overlap_conflicts=[[hex(a), hex(b)] for a, b in sorted(conflicts)],
        returns=[r['address'] for r in rows if r.get('terminator') == 'return'],
        coverage=dict(reachable_instructions=len(rows), unique_decoded_bytes=len(owners),
                      raw_bytes_not_decoded_as_reachable=len(raw)-len(owners)))


def main():
    output, assembly = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.asm')
    if output.exists() or assembly.exists():
        raise FileExistsError('Preserve these two fixed windows; do not repeat acquisition')
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    assert prior['source']['pe_identity_matches']
    assert all(r['pe_bytes_match_saved_dump'] is False for r in prior['results'])
    map_raw = MAP.read_bytes()
    assert sha256(map_raw).hexdigest() == EXPECTED_MAP
    layout = json.loads(map_raw)
    code = DUMP.read_bytes()
    assert len(code) == 78626816 and sha256(code).hexdigest() == EXPECTED_DUMP
    assert sum(end-start for start,end,_,_,_ in WINDOWS) == 347
    windows = []
    for start,end,writer,expected,source in WINDOWS:
        region, = [r for r in layout['regions'] if r['va'] <= start and end <= r['va'] + r['size']]
        offset = region['off'] + start - region['va']
        raw = code[offset:offset + end-start]
        assert len(raw) == end-start
        result = analyze_window(raw, start, end, writer, expected, source)
        result['dump_offset'] = offset
        result['matched_map_region'] = region
        windows.append(result)
    report = dict(
        schema='phase13-house-writer-two-candidate-local-cfg-v1', recorded_at_local=datetime.now().astimezone().isoformat(),
        source=dict(dump=DUMP.as_posix(), dump_bytes=len(code), dump_sha256=EXPECTED_DUMP,
                    map=MAP.as_posix(), map_bytes=len(map_raw), map_sha256=EXPECTED_MAP,
                    full_sha_checked_before_window_reads=True, decoder='capstone', decoder_version=capstone.__version__,
                    prior_pe_metadata_evidence=PRIOR.as_posix(), prior_evidence_sha256=sha256(prior_raw).hexdigest(),
                    prior_pe_dump_bytes_mismatch_acknowledged=True, pe_reopened=False,
                    producer=Path(__file__).as_posix(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        windows=windows,
        limits=['Candidate starts are user-authorized hypotheses; PE exception metadata is not transplanted as dump certification.',
                'Only the two exact windows, 347 bytes total; conditional branches get both bounded successors.',
                'Calls are not followed. Their return successors are explicit coverage assumptions; no path feasibility or execution is asserted.',
                'Every out-of-window edge remains unclosed; no read beyond the final writer is performed.',
                'No provider function range, successful global initialization, table population or gameplay acceptance is established.'],
        actions=dict(new_windows=2, raw_window_bytes=347, bytes_outside_selected_windows_decoded=0,
                     production_writes=[], existing_test_writes=[], tests_run=0, provider_calls=0,
                     game_or_service_started=False, target_process_read_or_attached=False,
                     pending_changed=False, agents_created_or_closed=0))
    with output.open('x', encoding='utf-8', newline=chr(10)) as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write(chr(10))
    text = ''
    for w in windows:
        text += '; Candidate window [' + w['start'] + ',' + w['end_exclusive'] + '), not a function boundary.\n'
        text += '\n'.join(i['address']+'  '+i['bytes']+'  '+i['mnemonic']+' '+i['operands'] for i in w['instructions'])+'\n\n'
    with assembly.open('x', encoding='utf-8', newline=chr(10)) as f:
        f.write(text)
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert assembly.read_text(encoding='utf-8') == text
    print(json.dumps(dict(identity_verified=True, readback_verified=True, windows=[
        dict(start=w['start'], end_exclusive=w['end_exclusive'], length=w['length'], sha256=w['sha256'],
             writer=w['writer'], source_register_assignments=w['source_register_assignments'],
             calls=w['unfollowed_calls'], unclosed=w['unclosed_control_flow'],
             overlaps=w['instruction_overlap_conflicts'], coverage=w['coverage']) for w in windows]),
        ensure_ascii=False, indent=2))
    print(text)


if __name__ == '__main__':
    main()
