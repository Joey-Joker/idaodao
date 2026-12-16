"""Offline references in historical DX12 executable capture; does not execute it."""
from inspect_native import m,HERE
import bisect,contextlib,re,struct
import pefile

m.PE.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']])
functions=[(m.IB+e.struct.BeginAddress,m.IB+e.struct.EndAddress) for e in m.PE.DIRECTORY_ENTRY_EXCEPTION]
starts=[a for a,b in functions]
targets={0x54df010,0x54df380,0x54df3a8,0x54df560,0x54df5a0,0x54b77a0,0x5791d20,0x5791e10,0x5791e50,0x5791f08}
found=set()
with (HERE/'jump_native_functions.txt').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
    print(__doc__)
    pattern=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in m.MAP['regions']:
        code=m.DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(code):
            off=match.start();va=region['va']+off
            if off+7>len(code):continue
            target=va+7+struct.unpack_from('<i',code,off+3)[0]
            if target not in targets:continue
            index=bisect.bisect_right(starts,va)-1
            if index<0:continue
            begin,end=functions[index]
            print('XREF',hex(va),hex(target),m.string(target),'FUNCTION',hex(begin),hex(end))
            if begin<=va<end and begin not in found:
                found.add(begin);m.dis(begin,min(end-begin,0x5000))
    # Generic scene registration entries for movement responses.
    for region in m.MAP['regions']:
        code=m.DUMP[region['off']:region['off']+region['size']]
        for match in re.finditer(rb'\x4c\x8d\x05....\xba[\x07\x08\x0d\x0f\x11]\x00\x00\x00\x48\x8b',code,re.S):
            va=region['va']+match.start();print('MOVEMENT REGISTRATION');m.dis(va,0x20)
print('Wrote',HERE/'jump_native_functions.txt')
