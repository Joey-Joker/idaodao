"""Bounded offline native combat protocol evidence; no live process access."""
from pathlib import Path
import contextlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE.parent/'jingmai'))
import current_listen_static as n
from select_codec import select

def main():
    table={}
    for mid in range(0x533,0x630):
        slot=n.rd(0x3d2ae18+mid-0x533,1)[0]
        target=0x400000+struct.unpack('<I',n.rd(0x3d2adc0+slot*4,4))[0]
        if target in (0x3d1f779,0x3d1f781):table[hex(mid)]=hex(target)
    routes={}
    for mid in (0xda3,*[int(v,16) for v in table]):
        try:routes[hex(mid)]=[hex(v) for v in select(mid)]
        except Exception as e:routes[hex(mid)]=str(e)
    event_tags={}
    for tag in range(1,70):
        target=0x400000+struct.unpack('<I',n.rd(0x3befb7c+(tag-1)*4,4))[0]
        if target in (0x3beec7b,0x3beed1b,0x3bef17b,0x3befa8b):
            branch=0x400000+struct.unpack('<I',n.rd(0x3bee854+(tag-1)*4,4))[0]
            try:decoder=[hex(v) for v in select(tag-1,start=0x3bee3e7)]
            except Exception as error:decoder=[hex(branch),hex(branch)]
            event_tags[str(tag)]=dict(printer=hex(target),branch=hex(branch),decoder=decoder)
    print(table,routes,event_tags)
    reg_hits=[]
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']];start=0
        while (at:=data.find(b'\xba\x33\x05\x00\x00',start))>=0:
            reg_hits.append(region['va']+at);start=at+5
    print('dead_registration_candidates',[hex(v) for v in reg_hits])
    with (HERE/'combat_native.txt').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
        for address,size in [(0x3be98f0,0x150),(0x3be9a40,0x40),(0x3beeda0,0x70),
          *[(int(v[1],16),0x450) for v in routes.values() if isinstance(v,list)],
          *[(int(v['decoder'][1],16),0x240) for v in event_tags.values()],(0x3beb840,0x1c0),
          *[(v-40,100) for v in reg_hits],(0x1d14e80,0x2c0)]:
            n.dis(address,size)
    (HERE/'routes.json').write_text(json.dumps(dict(opcodes=table,routes=routes,event_tags=event_tags),indent=2),encoding='utf-8')

if __name__=='__main__':main()
