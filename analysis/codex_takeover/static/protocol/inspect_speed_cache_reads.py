from inspect_native import m,HERE
import re,struct,contextlib
with (HERE/'speed_cache_read_candidates.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for offset in (0xc32,0xc3f):
            for hit in re.finditer(re.escape(struct.pack('<I',offset)),b):
                at=hit.start()
                if at>=2 and b[at-2] in (0x8b,0x89,0x8d):
                    va=region['va']+at-2
                    print('OFFSET',hex(offset))
                    m.dis(va,0x50)
