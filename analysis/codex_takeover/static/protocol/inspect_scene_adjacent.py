from inspect_native import m,HERE
import contextlib,struct,re
with (HERE/'scene_adjacent_registrations.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for mid in (0x515,):
            for hit in re.finditer(b'\xba'+struct.pack('<I',mid),b):
                at=hit.start()
                va=region['va']+at
                if 0x1d50000<va<0x1d60000:
                    print(hex(mid),hex(va))
                    m.dis(va-7,0x30)
