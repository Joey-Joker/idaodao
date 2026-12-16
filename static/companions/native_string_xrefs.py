"""按指定字符串查看历史解密代码的直接引用。"""
import bisect
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as n


def main():
    raw = n.EXE_PATH.read_bytes()
    targets = {}
    for value in sys.argv[1:]:
        term = value.encode()
        cursor = 0
        while (hit := raw.find(term + b'\0', cursor)) >= 0:
            targets[n.IB + n.PE.get_rva_from_offset(hit)] = value
            cursor = hit + len(term) + 1
    directory = n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions = sorted((n.IB + a, n.IB + b) for a, b, _ in struct.iter_unpack(
        '<III', n.rd(n.IB + directory.VirtualAddress, directory.Size)) if a and b > a)
    starts = [a for a, _ in functions]
    for region in n.MAP['regions']:
        code = n.DUMP[region['off']:region['off'] + region['size']]
        for match in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', code):
            at = match.start()
            if at + 7 > len(code):
                continue
            va = region['va'] + at
            target = va + 7 + struct.unpack_from('<i', code, at + 3)[0]
            if target not in targets:
                continue
            index = bisect.bisect_right(starts, va) - 1
            bounds = functions[index] if index >= 0 and va < functions[index][1] else None
            print(json.dumps(dict(term=targets[target], va=hex(target), xref=hex(va),
                                  bounds=[hex(v) for v in bounds] if bounds else None)))


if __name__ == '__main__':
    main()
