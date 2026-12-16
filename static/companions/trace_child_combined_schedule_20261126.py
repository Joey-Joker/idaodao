"""只读追踪保存的客户端代码；不加载或执行客户端。地址均为 VA。"""
from pathlib import Path
import argparse
import bisect
import json
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as native

directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
FUNCTIONS = [(native.IB + a, native.IB + b) for a, b, _ in struct.iter_unpack(
    '<III', native.PE.get_data(directory.VirtualAddress, directory.Size))]
STARTS = [a for a, _ in FUNCTIONS]


def boundary(va):
    start, end = FUNCTIONS[bisect.bisect_right(STARTS, va) - 1]
    if not start <= va < end:
        raise ValueError(f'no pdata boundary for {va:#x}')
    return start, end


def instructions(va):
    start, end = boundary(va)
    return list(native.MD.disasm(native.rd(start, end - start), start))


def references(targets, calls=False):
    # Byte candidates are accepted only after decoding at a pdata function boundary.
    pattern = re.compile(rb'\xe8') if calls else re.compile(
        rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    hits = {}
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off'] + region['size']]
        for match in pattern.finditer(code):
            offset = match.start()
            length, displacement = (5, 1) if calls else (7, 3)
            if offset + length > len(code):
                continue
            va = region['va'] + offset
            target = va + length + struct.unpack_from('<i', code, offset + displacement)[0]
            if target in targets:
                try:
                    fn = boundary(va)[0]
                except ValueError:
                    continue
                hits.setdefault(fn, []).append((va, target))
    result = []
    for fn, candidates in hits.items():
        decoded = {ins.address: ins for ins in instructions(fn)}
        for va, target in candidates:
            ins = decoded.get(va)
            if ins is not None:
                result.append(dict(function=hex(fn), va=hex(va), target=hex(target),
                                   bytes=ins.bytes.hex(), instruction=f'{ins.mnemonic} {ins.op_str}'))
    return result


def vtables(name_va, count=20):
    raw = native.EXE_PATH.read_bytes()
    descriptor = name_va - 16 - native.IB
    cursor, result = 0, []
    while (offset := raw.find(struct.pack('<I', descriptor), cursor)) >= 0:
        cursor = offset + 1
        if offset < 12 or offset + 12 > len(raw):
            continue
        values = struct.unpack_from('<6I', raw, offset - 12)
        col = native.IB + native.PE.get_rva_from_offset(offset - 12)
        if values[0] != 1 or values[5] != col - native.IB:
            continue
        position = 0
        while (slot := raw.find(struct.pack('<Q', col), position)) >= 0:
            position = slot + 1
            table = native.IB + native.PE.get_rva_from_offset(slot) + 8
            entries = struct.unpack(f'<{count}Q', native.rd(table, count * 8))
            if not (0x401000 <= entries[0] < 0x5000000):
                continue
            result.append(dict(name_va=hex(name_va), name=native.rd(name_va, 500).split(b'\0')[0].decode('ascii'),
                               col=hex(col), col_bytes=native.rd(col, 24).hex(),
                               vtable=hex(table), entries={hex(i * 8): hex(v) for i, v in enumerate(entries)}))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('dis', 'vtable', 'refs', 'calls'))
    parser.add_argument('addresses', nargs='+', type=lambda text: int(text, 0))
    args = parser.parse_args()
    if args.mode == 'dis':
        for va in args.addresses:
            start, end = boundary(va)
            native.dis(start, end - start)
    elif args.mode == 'vtable':
        print(json.dumps([row for va in args.addresses for row in vtables(va)], indent=2))
    else:
        print(json.dumps(references(set(args.addresses), args.mode == 'calls'), indent=2))


if __name__ == '__main__':
    main()
