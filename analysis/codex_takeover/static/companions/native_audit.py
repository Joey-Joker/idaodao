"""Bounded historical DX12 capture inspection through the existing static reader."""
from pathlib import Path
import bisect
import contextlib
import io
import json
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as n


def main():
    raw = n.EXE_PATH.read_bytes()
    selected = [b'[stSister_pkg]', b'CS_MSGID_SISTER_FULL_DATA_REQ',
                b'CS_MSGID_SISTER_FULL_DATA_SYNC', b'Logic.GamePlay.SisterConfig.enable_level_cond',
                b'Logic.GamePlay.SisterConfig.GetValue', b'Logic.GamePlay.SisterConfig.OnSisterDismiss']
    targets = {}
    for term in selected:
        cursor = 0
        while (hit := raw.find(term + b'\0', cursor)) >= 0:
            targets[n.IB + n.PE.get_rva_from_offset(hit)] = term.decode()
            cursor = hit + len(term) + 1
    directory = n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions = [(n.IB + a, n.IB + b) for a, b, _ in struct.iter_unpack('<III', n.rd(n.IB + directory.VirtualAddress, directory.Size)) if a and b > a]
    starts = [a for a, b in functions]
    xrefs = []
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
            bounds = functions[index] if index >= 0 and va < functions[index][1] else (va - 64, va + 160)
            xrefs.append(dict(term=targets[target], target=hex(target), xref=hex(va), function=[hex(v) for v in bounds]))
    (HERE / 'sister_native_xrefs.json').write_text(json.dumps(xrefs, indent=2), encoding='utf-8')
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        for start, end in sorted({tuple(int(v, 16) for v in row['function']) for row in xrefs}):
            n.dis(start, end - start)
    (HERE / 'sister_native_xrefs.txt').write_text(output.getvalue(), encoding='utf-8')
    print(json.dumps(xrefs, indent=2))


if __name__ == '__main__':
    main()
