from bisect import bisect_right
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


PREFIX = Path(__file__).with_suffix('')
OUTPUT = PREFIX.with_suffix('.scan.json')
ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR = PREFIX.parent / 'phase13_house_writer_candidate_flow_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
TARGET = 0x67EF868


def main():
    if OUTPUT.exists():
        raise FileExistsError('One scan only; reuse the saved scan result')
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    assert prior['source']['dump_sha256'] == EXPECTED_DUMP
    assert prior['source']['map_sha256'] == EXPECTED_MAP
    map_raw = MAP.read_bytes()
    map_hash = sha256(map_raw).hexdigest()
    assert len(map_raw) == 318 and map_hash == EXPECTED_MAP
    layout = json.loads(map_raw)
    code = DUMP.read_bytes()
    dump_hash = sha256(code).hexdigest()
    assert len(code) == 78626816 and dump_hash == EXPECTED_DUMP
    regions = sorted(layout['regions'], key=lambda r: r['off'])
    offsets = [r['off'] for r in regions]
    pattern = re.compile(rb'(?=([\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4}))', re.DOTALL)
    total = 0
    hits = []
    for match in pattern.finditer(code):
        offset = match.start()
        region_index = bisect_right(offsets, offset) - 1
        if region_index < 0:
            continue
        region = regions[region_index]
        if offset + 7 > region['off'] + region['size']:
            continue
        address = region['va'] + offset - region['off']
        displacement = struct.unpack_from('<i', code, offset + 3)[0]
        if address + 7 + displacement != TARGET:
            continue
        total += 1
        if len(hits) < 20:
            raw = code[offset:offset + 7]
            reg = ((raw[2] >> 3) & 7) + (8 if raw[0] == 0x4C else 0)
            registers = ('rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi',
                         'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15')
            hits.append(dict(va=hex(address), dump_offset=offset, region=region,
                             bytes=raw.hex(), sha256=sha256(raw).hexdigest(),
                             signed_disp32=displacement, exact_rip_target=hex(TARGET),
                             encoded_destination_register=registers[reg],
                             instruction_boundary_established_by_pattern=False))
    report = dict(
        schema='phase14-house-exact-global-read-pattern-scan-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        source=dict(dump=DUMP.as_posix(), dump_bytes=len(code), dump_sha256=dump_hash,
                    map=MAP.as_posix(), map_bytes=len(map_raw), map_sha256=map_hash,
                    complete_sha_verified_before_scan=True,
                    prior_local_cfg=PRIOR.as_posix(), prior_local_cfg_sha256=sha256(prior_raw).hexdigest(),
                    producer=Path(__file__).as_posix(),
                    producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scan=dict(target_global_va=hex(TARGET),
                  pattern='REX 48/4C; opcode 8B; modrm in 05/0D/15/1D/25/2D/35/3D; signed disp32',
                  traversal='one monotonic overlapping regex pass over the verified snapshot; cross-region candidates excluded',
                  passes=1, raw_file_bytes=len(code), regions=regions,
                  total_exact_target_candidates=total, listed_limit=20, candidates=hits,
                  omitted_count=max(0, total - len(hits)),
                  disassembly_performed=False, writer_patterns_scanned=False),
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0,
                     provider_calls=0, pe_reads=0, game_or_service_started=False,
                     target_process_read_or_attached=False, pending_changed=False,
                     agents_created_or_closed=0),
        interpretation='Byte-pattern candidates only. No instruction alignment, manager affiliation, dynamic type, or acceptance semantics is inferred.')
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    assert json.loads(OUTPUT.read_text(encoding='utf-8')) == report
    print(json.dumps(dict(identity_verified=True, readback_verified=True,
                          total_exact_target_candidates=total, candidates=hits,
                          omitted_count=report['scan']['omitted_count'],
                          output=OUTPUT.as_posix()), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
