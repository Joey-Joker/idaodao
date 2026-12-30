"""保存原字节的定向静态追踪；不加载客户端或启动分析引擎。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys
from capstone.x86 import X86_OP_MEM

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
import trace_child_combined_schedule_20261126 as prior


def span(label, start, end):
    raw = native.rd(start, end - start)
    if len(raw) != end - start:
        raise ValueError(f'incomplete source bytes: {label} at {start:#x}')
    decoded = list(native.MD.disasm(raw, start))
    if sum(ins.size for ins in decoded) != len(raw):
        raise ValueError(f'incomplete decode: {label} at {start:#x}')
    region = next((r for r in native.MAP['regions']
                   if r['va'] <= start and end <= r['va'] + r['size']), None)
    source = native.DUMP_PATH if region else native.EXE_PATH
    offset = region['off'] + start - region['va'] if region else native.PE.get_offset_from_rva(start - native.IB)
    with source.open('rb') as stream:
        stream.seek(offset)
        if stream.read(len(raw)) != raw:
            raise ValueError(f'source reread differs: {label}')
    return dict(label=label, start=hex(start), end=hex(end), source=str(source), offset=offset,
                length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                bytes_base64=base64.b64encode(raw).decode(),
                instructions=[dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                                   instruction=f'{ins.mnemonic} {ins.op_str}') for ins in decoded])


def fields(start, end, offsets):
    result = []
    for a, b in prior.FUNCTIONS:
        if not start <= a < end:
            continue
        raw = native.rd(a, b-a)
        if not any(struct.pack('<I', offset) in raw or (offset < 128 and bytes([offset]) in raw)
                   for offset in offsets):
            continue
        for ins in native.MD.disasm(raw, a):
            if any(op.type == X86_OP_MEM and op.mem.disp in offsets for op in ins.operands):
                result.append(dict(pdata_start=hex(a), pdata_end=hex(b), va=hex(ins.address),
                                   bytes=ins.bytes.hex(), instruction=f'{ins.mnemonic} {ins.op_str}'))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slice', nargs=2, type=lambda v: int(v, 0))
    parser.add_argument('--calls', nargs='+', type=lambda v: int(v, 0))
    parser.add_argument('--refs', nargs='+', type=lambda v: int(v, 0))
    parser.add_argument('--fields', nargs='+', type=lambda v: int(v, 0))
    args = parser.parse_args()
    if args.slice:
        start, end = args.slice
        native.dis(start, end-start)
    elif args.calls:
        print(json.dumps(prior.references(set(args.calls), calls=True), indent=2))
    elif args.refs:
        print(json.dumps(prior.references(set(args.refs)), indent=2))
    elif args.fields:
        print(json.dumps(fields(*args.fields[:2], set(args.fields[2:])), indent=2))


if __name__ == '__main__':
    main()
