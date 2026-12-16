"""Bounded original historical text direct-call xrefs, no native invocation."""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
targets={int(a,0) for a in sys.argv[1:]}
for region in m.MAP['regions']:
    code=m.DUMP[region['off']:region['off']+region['size']];i=0
    while (i:=code.find(b'\xe8',i))>=0:
        if i+5<=len(code):
            va=region['va']+i;target=va+5+struct.unpack_from('<i',code,i+1)[0]
            if target in targets:print('CALL',hex(va),'TARGET',hex(target));m.dis(va-0x30,0x70)
        i+=1
