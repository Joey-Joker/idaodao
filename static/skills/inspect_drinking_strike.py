"""只读分析保存的客户端枚举与终结表现，不调用游戏。"""
from pathlib import Path
import sys,struct,json,re
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as n

if __name__=='__main__':
    targets={};raw=n.EXE_PATH.read_bytes()
    for term in (b'[stEffectKill]',b'nKillEffectBehaivorID',b'[stKillee]',b'[stKiller]'):
        off=raw.find(term+b'\0')
        if off>=0:targets[n.IB+n.PE.get_rva_from_offset(off)]=term.decode()
    print('strings',targets)
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            at=m.start();va=region['va']+at
            if at+7>len(code):continue
            dest=va+7+struct.unpack_from('<i',code,at+3)[0]
            if dest in targets:
                print('xref',hex(va),targets[dest]);n.dis(va,0x80)
