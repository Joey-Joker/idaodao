"""Retain bounded static instructions, without target execution."""
from contextlib import redirect_stdout
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as m

dest = Path(__file__).with_name('consumer_audit_supplement_native.txt')
with dest.open('w', encoding='utf-8') as output, redirect_stdout(output):
    print('Historical decrypted text + disk PE fallback; preferred-image VAs.')
    for va, size in [(0x1EB1460, 0x3c), (0x1EAEF61, 0x1a),
                     (0x1EB1679, 0x63), (0x32A6C90, 0x7b),
                     (0x32A6D37, 0xdf), (0x3ACF310, 0x12b),
                     (0x1D196A0, 0x5c), (0x2F91A70, 0x60),
                     (0x2F91D32, 0x28), (0x34E7E74, 0x25),
                     (0x34E7FAC, 0x50), (0x271BC51, 0x26),
                     (0x1EFB55F, 0x30), (0x2316A72, 0x20),
                     (0x2653F54, 0x20), (0x2561EAA, 0x28),
                     (0x2F600A7, 0x30)]:
        m.dis(va, size)
    print('\nConstants from disk PE rdata fallback (parent separately verifies live):')
    for va in (0x582FD98, 0x582FC24, 0x582FA88):
        raw = m.rd(va, 4)
        print(hex(va), raw.hex(), struct.unpack('<f', raw)[0])
    print('\nActual switch destinations after fight copy:')
    for typ in range(37, 49):
        selector = m.rd(0x2F92358+typ, 1)[0]
        target = m.IB+struct.unpack('<I', m.rd(0x2F92314+4*selector, 4))[0]
        print('wire',typ,'selector',selector,'target',hex(target))
print(dest)
