"""Decode at most three explicit windows from the pinned historical house-client dump."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PREFIX = Path(__file__).with_suffix('')
EXPECTED_DUMP_SHA = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP_SHA = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ordinal', type=int, choices=(1, 2, 3), required=True)
    parser.add_argument('--start', type=lambda value: int(value, 0), required=True)
    parser.add_argument('--end', type=lambda value: int(value, 0), required=True)
    parser.add_argument('--edge', required=True)
    args = parser.parse_args()
    if not 0 < args.end - args.start <= 0x200:
        raise ValueError('Explicit window must contain 1..512 bytes')
    output = PREFIX.with_suffix(f'.slice{args.ordinal}.json')
    if output.exists():
        raise FileExistsError(output)
    if args.ordinal > 1 and not PREFIX.with_suffix(f'.slice{args.ordinal - 1}.json').exists():
        raise ValueError('Preserve preceding window evidence before following another edge')
    map_bytes = MAP.read_bytes()
    if sha256(map_bytes).hexdigest() != EXPECTED_MAP_SHA:
        raise ValueError('Historical map identity mismatch')
    code = DUMP.read_bytes()
    if len(code) != 78626816 or sha256(code).hexdigest() != EXPECTED_DUMP_SHA:
        raise ValueError('Historical dump identity mismatch')
    layout = json.loads(map_bytes)
    region, = [row for row in layout['regions']
               if row['va'] <= args.start and args.end <= row['va'] + row['size']]
    offset = region['off'] + args.start - region['va']
    chunk = code[offset:offset + args.end - args.start]
    if len(chunk) != args.end - args.start:
        raise ValueError('Historical dump does not cover the complete explicit window')
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    rows = []
    for ins in decoder.disasm(chunk, args.start):
        row = dict(address=hex(ins.address), bytes=ins.bytes.hex(),
                   mnemonic=ins.mnemonic, operands=ins.op_str)
        if ins.group(capstone.CS_GRP_CALL) or ins.group(capstone.CS_GRP_JUMP):
            row['direct_target'] = (hex(ins.operands[0].imm)
                                    if len(ins.operands) == 1 and ins.operands[0].type == capstone.x86.X86_OP_IMM
                                    else None)
        row['rip_references'] = [hex(ins.address + ins.size + op.mem.disp)
                                 for op in ins.operands
                                 if op.type == capstone.x86.X86_OP_MEM
                                 and op.mem.base == capstone.x86.X86_REG_RIP]
        rows.append(row)
    decoded_end = args.start if not rows else int(rows[-1]['address'], 16) + len(bytes.fromhex(rows[-1]['bytes']))
    report = dict(
        schema='phase11-house-pinned-historical-window-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        ordinal=args.ordinal, edge=args.edge,
        source=dict(dump=str(DUMP), dump_bytes=len(code), dump_sha256=EXPECTED_DUMP_SHA,
                    map=str(MAP), map_bytes=len(map_bytes), map_sha256=EXPECTED_MAP_SHA,
                    matched_map_region=region, decoder='capstone', decoder_version=capstone.__version__,
                    producer=str(Path(__file__)), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        window=dict(start=hex(args.start), end_exclusive=hex(args.end), length=len(chunk),
                    dump_offset=offset, bytes=chunk.hex(), sha256=sha256(chunk).hexdigest(),
                    decoded_end=hex(decoded_end), complete=decoded_end == args.end),
        instructions=rows,
        direct_call_targets=[row for row in rows if row['mnemonic'] == 'call' and row.get('direct_target')],
        limits=['Historical dump decoding only; no current PE identity or process observation.',
                'Explicit byte window, not a provider-established function body or execution trace.',
                'Instructions after a return may belong to adjacent routines or alignment.',
                'No reads at referenced data/code targets unless separately selected as another explicit window.',
                'No server submission, cross-round effect, probability or success inference.'],
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0,
                     rea_mcp_calls=0, client_execution=False, current_pe_read=False))
    with output.open('x', encoding='utf-8', newline=chr(10)) as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write(chr(10))
    verified = json.loads(output.read_text(encoding='utf-8'))
    assert verified['window']['sha256'] == sha256(bytes.fromhex(verified['window']['bytes'])).hexdigest()
    print(json.dumps(dict(output=str(output), identity_verified=True,
                          window=report['window'], instructions=rows), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
