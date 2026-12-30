"""Inspect retained native tower protocol names and their exact code references."""
from pathlib import Path
import bisect
import contextlib
import json
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native

raw = native.EXE_PATH.read_bytes()
targets = {}
for match in re.finditer(rb'[ -~]{4,180}\x00', raw):
    term = match.group()[:-1]
    if not (term.startswith(b'TOWER_MSGID_') or term.startswith(b'[') and b'tower' in term.lower()):
        continue
    targets[native.IB + native.PE.get_rva_from_offset(match.start())] = term.decode()
directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
functions = [(native.IB + a, native.IB + b) for a, b, _ in
             struct.iter_unpack('<III', native.rd(native.IB + directory.VirtualAddress, directory.Size)) if a and b > a]
starts = [a for a, b in functions]
refs = []
for region in native.MAP['regions']:
    code = native.DUMP[region['off']:region['off'] + region['size']]
    for match in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', code):
        offset = match.start()
        if offset + 7 > len(code):
            continue
        address = region['va'] + offset
        target = address + 7 + struct.unpack_from('<i', code, offset + 3)[0]
        if target in targets:
            index = bisect.bisect_right(starts, address) - 1
            function = functions[index] if index >= 0 and address < functions[index][1] else None
            refs.append(dict(address=address, term=targets[target], function=function))
(HERE / 'protocol_refs.json').write_text(json.dumps(refs, indent=2), encoding='utf-8')
with (HERE / 'protocol_native.txt').open('w', encoding='utf-8') as stream, contextlib.redirect_stdout(stream):
    print('TARGETS', targets)
    seen = set()
    for ref in refs:
        start, end = ref['function'] or (ref['address'] - 12, ref['address'] + 100)
        print(ref)
        if (start, end) not in seen:
            seen.add((start, end))
            native.dis(start, min(end - start, 12000))
print(json.dumps(refs, indent=2))
