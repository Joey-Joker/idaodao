"""One sequential byte-pattern scan for exact global RIP-relative store candidates."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
TARGET = 0x67EF868
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


def main():
    output = PREFIX.with_suffix('.json')
    if output.exists():
        raise FileExistsError('Do not repeat the authorized single scan')
    map_raw = MAP.read_bytes()
    assert sha256(map_raw).hexdigest() == EXPECTED_MAP, 'Historical map SHA mismatch'
    layout = json.loads(map_raw)
    raw = DUMP.read_bytes()
    assert len(raw) == 78626816
    assert sha256(raw).hexdigest() == EXPECTED_DUMP, 'Historical dump SHA mismatch'
    regions = sorted(layout['regions'], key=lambda r: r['off'])
    assert sum(r['size'] for r in regions) == len(raw)
    assert regions[0]['off'] == 0
    assert all(a['off'] + a['size'] == b['off'] for a, b in zip(regions, regions[1:]))
    # Lookahead retains overlapping byte-pattern candidates; it does not decode instructions.
    pattern = re.compile(
        rb'(?=(?:(?P<register64>[\x48\x4c]\x89[\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4})'
        rb'|(?P<immediate64>\x48\xc7\x05.{8})))', re.DOTALL)
    hits = 0
    by_family = dict(register64=0, immediate64=0)
    candidates = []
    region_index = 0
    for match in pattern.finditer(raw):
        offset = match.start()
        while offset >= regions[region_index]['off'] + regions[region_index]['size']:
            region_index += 1
        region = regions[region_index]
        family = match.lastgroup
        b = match.group(family)
        if offset + len(b) > region['off'] + region['size']:
            continue
        va = region['va'] + offset - region['off']
        disp = int.from_bytes(b[3:7], 'little', signed=True)
        if va + len(b) + disp != TARGET:
            continue
        hits += 1
        by_family[family] += 1
        if len(candidates) < 3:
            candidate = dict(address=hex(va), dump_offset=offset, family=family,
                             bytes=b.hex(), byte_length=len(b), displacement=disp,
                             rip_target=hex(TARGET), bytes_sha256=sha256(b).hexdigest(),
                             boundary_status='not_established', saved_contexts=[])
            if family == 'register64':
                reg = ((b[2] >> 3) & 7) + (8 if b[0] & 4 else 0)
                candidate['source_register_if_instruction'] = (
                    'rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi',
                    'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15')[reg]
            else:
                candidate['immediate_if_instruction'] = int.from_bytes(b[7:], 'little', signed=True)
            candidates.append(candidate)
    saved_sources = []
    source_names = [
        'house_build_material_consumer_trace_20261127.json',
        'phase11_house_direct_edge_20261128.slice1.json',
        'phase11_house_direct_edge_20261128.slice2.json',
        'phase11_house_direct_edge_20261128.slice3.json',
        'phase12_house_accept_20261128.json',
    ]
    for name in source_names:
        path = PREFIX.parent / name
        saved_raw = path.read_bytes()
        obj = json.loads(saved_raw)
        if 'ranges' in obj:
            dump_record, = [s for s in obj['source_files'] if s['path'].endswith('client_text_nr2.bin')]
            assert dump_record['sha256'] == EXPECTED_DUMP
            ranges = obj['ranges']
        else:
            assert obj['source']['dump_sha256'] == EXPECTED_DUMP
            assert obj['source']['map_sha256'] == EXPECTED_MAP
            ranges = [dict(label=name, start=obj['window']['start'],
                           end=obj['window']['end_exclusive'], instructions=obj['instructions'])]
        saved_sources.append(dict(path=path.as_posix(), sha256=sha256(saved_raw).hexdigest(),
                                  ranges=[dict(label=w['label'], start=w['start'], end_exclusive=w['end']) for w in ranges]))
        for candidate in candidates:
            a = int(candidate['address'], 16)
            for window in ranges:
                if not int(window['start'], 16) <= a < int(window['end'], 16):
                    continue
                context = dict(source=path.as_posix(), label=window['label'])
                for i in window['instructions']:
                    ia = int(i['address'], 16)
                    ib = bytes.fromhex(i['bytes'])
                    if ia == a and ib.hex() == candidate['bytes']:
                        context['instruction_boundary_match'] = i
                        candidate['boundary_status'] = 'matches_saved_instruction_boundary_and_bytes'
                    elif ia < a < ia + len(ib):
                        context['inside_other_saved_instruction'] = i
                        candidate['boundary_status'] = 'inside_other_saved_instruction_not_a_confirmed_store'
                candidate['saved_contexts'].append(context)
    report = dict(
        schema='phase13-house-exact-global-writer-byte-scan-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        target_global_va=hex(TARGET),
        source=dict(dump=DUMP.as_posix(), dump_bytes=len(raw), dump_sha256=EXPECTED_DUMP,
                    map=MAP.as_posix(), map_bytes=len(map_raw), map_sha256=EXPECTED_MAP,
                    regions=regions, full_identity_checked_before_scan=True,
                    producer=Path(__file__).as_posix(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scan=dict(sequential_pattern_passes=1, bytes_scanned=len(raw),
                  scope='all contiguous saved executable text-carrier regions, in dump-offset order',
                  patterns=['48/4c 89 ModRM(00 reg 101) disp32: candidate 64-bit register store',
                            '48 c7 05 disp32 imm32: candidate sign-extended immediate store'],
                  exact_filter='mapped_va + complete_pattern_length + signed_disp32 == 0x67ef868',
                  overlap_candidates_preserved=True, full_disassembly_performed=False,
                  hit_count=hits, hit_counts_by_family=by_family,
                  candidates_retained=len(candidates), candidates=candidates,
                  other_store_encodings_not_exhaustively_covered=True),
        saved_boundary_sources=saved_sources,
        limits=['Byte matches do not establish instruction boundaries or reachable execution.',
                'No unselected code/data is decoded, no target process is read, and no current PE identity is asserted.',
                'A candidate outside the explicitly saved instruction contexts has no function boundary evidence here.',
                'No conclusion about material acceptance, successful initialization or table population follows from a byte match.'],
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0,
                     game_or_service_started=False, game_attached=False, rea_mcp_calls=0,
                     current_pe_read=False, new_context_windows=0, pending_changed=False,
                     agents_created_or_closed=0))
    with output.open('x', encoding='utf-8', newline=chr(10)) as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write(chr(10))
    assert json.loads(output.read_text(encoding='utf-8')) == report
    print(json.dumps(dict(hit_count=hits, candidates=candidates), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
