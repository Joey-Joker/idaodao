from inspect_native import m, HERE
import re
import struct
import sys

targets = {int(x, 0) for x in sys.argv[2:]}
lines=[]
pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for region in m.MAP['regions']:
    code=m.DUMP[region['off']:region['off']+region['size']]
    for match in pattern.finditer(code):
        off=match.start()
        if off+7>len(code):continue
        va=region['va']+off
        target=va+7+struct.unpack_from('<i',code,off+3)[0]
        if target in targets: lines.append(f'RIP {va:#x} -> {target:#x}')
    for match in re.finditer(b'\xe8',code):
        off=match.start()
        if off+5>len(code):continue
        va=region['va']+off
        target=va+5+struct.unpack_from('<i',code,off+1)[0]
        if target in targets: lines.append(f'CALL {va:#x} -> {target:#x}')
(HERE/sys.argv[1]).write_text('\n'.join(lines),encoding='utf-8')
print('\n'.join(lines))
