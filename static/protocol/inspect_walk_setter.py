from inspect_native import m,HERE
import contextlib,re
with (HERE/'walk_speed_candidates.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for pat in (rb'\x81\xf2\xb6\xf5\x9c\xa5\x89\x91\x30\x01\x00\x00',
                    rb'\x8b\x81\x30\x01\x00\x00\x35\xb6\xf5\x9c\xa5'):
            for hit in re.finditer(pat,b):
                va=region['va']+hit.start()
                m.dis(va,0x30)
        for hit in re.finditer(rb'\x8b[\x80-\xbf]\x30\x01\x00\x00',b):
            at=hit.start()
            if b'\xb6\xf5\x9c\xa5' in b[at:at+32]:
                m.dis(region['va']+at,0x50)
