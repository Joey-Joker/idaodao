"""Locate native tower wire codecs in the retained executable text."""
from pathlib import Path
import contextlib
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native

directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
functions = [(native.IB + a, native.IB + b) for a, b, _ in
             struct.iter_unpack('<III', native.rd(native.IB + directory.VirtualAddress, directory.Size)) if a and b > a]
matches = []
for start, end in functions:
    if not 0x3800000 <= start < 0x3d00000:
        continue
    code = native.rd(start, end - start)
    if any(struct.pack('<I', value & 0xffffffff) in code for mid in (0x7fe5, 0x7fe9, 0x7fea) for value in (mid, -mid)):
        matches.append((start, end))
with (HERE / 'codecs_native.txt').open('w', encoding='utf-8') as stream, contextlib.redirect_stdout(stream):
    for start, end in matches:
        native.dis(start, end - start)
print([(hex(start), hex(end), end-start) for start, end in matches])
