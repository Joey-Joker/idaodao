from inspect_native import m,HERE
import struct,sys,contextlib

directory=m.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
data=m.PE.get_data(directory.VirtualAddress,directory.Size)
entries=[(m.IB+a,m.IB+b) for a,b,c in struct.iter_unpack('<III',data) if a<b]
with (HERE/sys.argv[1]).open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
    for s in sys.argv[2:]:
        va=int(s,0)
        found=[(a,b) for a,b in entries if a<=va<b]
        print('FUNCTION_MATCH',hex(va),[(hex(a),hex(b)) for a,b in found])
        for a,b in found:
            m.dis(a,min(b-a,0x5000))
