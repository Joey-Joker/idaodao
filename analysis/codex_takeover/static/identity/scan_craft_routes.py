"""Bounded retained-text references for original manufacturing protocol roots."""
from pathlib import Path
import contextlib,re,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as native

root=Path(__file__).resolve().parent
with (root/'craft_routes_native.txt').open('w',encoding='utf8') as out,contextlib.redirect_stdout(out):
    for mid in (0x45bb,0x45bc,0x45bd,0x45cf,0x45d0,0x45d1,0x45d2,0x45d4,0x45d7,0x45d8):
        count=0
        for region in native.MAP['regions']:
            code=native.DUMP[region['off']:region['off']+region['size']]
            for match in re.finditer(re.escape(struct.pack('<I',mid)),code):
                count+=1
                if count<=8:
                    va=region['va']+match.start()
                    print('IMMEDIATE',hex(mid),hex(va));native.dis(va-0x25,0x95)
        print('TOTAL',hex(mid),count)
    for region in native.MAP['regions']:
        code=native.DUMP[region['off']:region['off']+region['size']]
        pattern=rb'(?:\x81[\xe8-\xef\xf8-\xff]|\x48\x81[\xe8-\xef\xf8-\xff]|\x3d)(....)'
        for match in re.finditer(pattern,code,re.S):
            value=struct.unpack('<I',match[1])[0]
            if 0x4500<=value<=0x45f0:
                va=region['va']+match.start();print('RANGE_BASE',hex(va),hex(value));native.dis(va-0x18,0x50)
print(root/'craft_routes_native.txt')
