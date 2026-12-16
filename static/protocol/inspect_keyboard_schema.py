from inspect_native import m,HERE
import struct,contextlib
with (HERE/'keyboard349_union.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for mid in (0x349,0x343,0x33f):
        i=m.rd(0x3969f78+mid-0x2c6,1)[0]
        case=m.IB+struct.unpack('<I',m.rd(0x3969ef8+i*4,4))[0]
        print('MID',hex(mid),hex(case))
        m.dis(case,0x38)
