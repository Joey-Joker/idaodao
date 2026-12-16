"""Exact E9 edges to the five known owners, no broad displacement matching."""
from pathlib import Path
import json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
targets={0x1b1ddc0,0x1b1e1f0,0x3239450,0x3352d20,0x3717d40};out=[]
for r in n.MAP['regions']:
    b=n.DUMP[r['off']:r['off']+r['size']]
    for m in re.finditer(b'\xe9',b):
        p=m.start()
        if p+5>len(b):continue
        pc=r['va']+p;dest=pc+5+struct.unpack_from('<i',b,p+1)[0]
        if dest in targets:out.append({'address':hex(pc),'destination':hex(dest),'raw':n.rd(pc,5).hex(),'note':'exact E9 byte match;1D13C60 wrapper alignment manually verified'})
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',b):
        i=m.start()
        if i+7>len(b):continue
        pc=r['va']+i;dest=pc+7+struct.unpack_from('<i',b,i+3)[0]
        if dest==0x1d13c60:out.append({'address':hex(pc),'destination':hex(dest),'kind':'handler RIP reference'})
(HERE/'heap_exact_tail_refs.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps(out,indent=2))
