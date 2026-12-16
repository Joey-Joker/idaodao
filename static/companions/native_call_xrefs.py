"""历史代码中的直接调用；不执行目标。"""
import bisect
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as n


def main():
    targets = {int(value, 0) for value in sys.argv[1:]}
    directory = n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions = sorted((n.IB + a, n.IB + b) for a, b, _ in struct.iter_unpack(
        '<III', n.rd(n.IB + directory.VirtualAddress, directory.Size)) if a and b > a)
    starts = [row[0] for row in functions]
    for region in n.MAP['regions']:
        data = n.DUMP[region['off']:region['off'] + region['size']]
        for match in re.finditer(b'[\xe8\xe9]', data):
            at = match.start()
            if at + 5 > len(data):
                continue
            va = region['va'] + at
            target = va + 5 + struct.unpack_from('<i', data, at + 1)[0]
            if target not in targets:
                continue
            index = bisect.bisect_right(starts, va) - 1
            bounds = functions[index] if index >= 0 and va < functions[index][1] else None
            print(hex(va), '->', hex(target), 'function',
                  *(hex(v) for v in bounds) if bounds else ('unknown',))


if __name__ == '__main__':
    main()
