from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import current_listen_static as m

def refs(value):
    needle=value.to_bytes(4,'little')
    for r in m.MAP['regions']:
        data=m.DUMP[r['off']:r['off']+r['size']];at=0
        while (at:=data.find(needle,at))>=0:
            yield r['va']+at
            at+=1

if __name__=='__main__':
    for val in [0x3a67,0x3a68,0x3a69,0x3a6a,0x3a6b,0x3a6c]:
        print('VALUE',hex(val))
        for va in refs(val):
            if m.rd(va-1,1) in [b'\xba',b'\xb9',b'\xb8',b'\x3d']:
                m.dis(va-24,70)
