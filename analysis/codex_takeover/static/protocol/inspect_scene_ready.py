from inspect_native import m, HERE
import contextlib
import struct

with (HERE/'scene_ready_candidates.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for mid in (0x3f7,0x3f8,0x3f9,0x3fa,0x409):
        ix=m.rd(0x3c34efc+mid-0x3e9,1)[0]
        case=0x400000+struct.unpack('<I',m.rd(0x3c34e30+ix*4,4))[0]
        print('UNION',hex(mid),hex(case))
        m.dis(case,0x30)
    dump=(HERE.parents[2]/'protect/out/client_text_nr2.bin').read_bytes()
    for mid in (0x3f8,0x3fa):
        pattern=struct.pack('<I',mid)
        start=0
        while True:
            at=dump.find(pattern,start)
            if at<0: break
            start=at+4
            va=0x401000+at
            # Most meaningful immediate opcodes/registers for sender/registration.
            if at and dump[at-1] in (0xba,0xb9,0xb8,0xbe,0xbf):
                print('IMMEDIATE',hex(mid),hex(va-1))
                m.dis(va-1,0x80)
