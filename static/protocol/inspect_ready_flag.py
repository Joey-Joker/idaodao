from inspect_native import m,HERE
import contextlib,re,struct
target=0x67ed145
with (HERE/'ready_flag_uses.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for pat,disp,size in ((rb'\x80[\x3d\x25\x0d]',2,7),(rb'\x0f[\xb6\x95][\x05\x0d\x15]',3,7),(rb'[\x88\x8a][\x05\x0d\x15]',2,6),(rb'\xc6\x05',2,7)):
            for hit in re.finditer(pat,b):
                off=hit.start()
                va=region['va']+off
                if va+size+struct.unpack_from('<i',b,off+disp)[0]==target:
                    print('REFERENCE',hex(va))
                    m.dis(va,0xc0)
