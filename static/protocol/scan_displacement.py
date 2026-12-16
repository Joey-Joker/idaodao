"""Find candidate native instructions containing an exact displacement. Read-only."""
from inspect_native import m,HERE
import struct,sys,json
from capstone.x86 import X86_OP_MEM
disp=int(sys.argv[1],0)
hits={}
for region in m.MAP['regions']:
    data=m.DUMP[region['off']:region['off']+region['size']]
    needle=struct.pack('<I',disp);p=0
    while True:
        p=data.find(needle,p)
        if p<0:break
        for before in range(1,9):
            start=p-before
            if start<0:continue
            ins=next(m.MD.disasm(data[start:start+15],region['va']+start,count=1),None)
            if ins and any(o.type==X86_OP_MEM and o.mem.disp==disp for o in ins.operands):
                hits[ins.address]={'va':hex(ins.address),'mnemonic':ins.mnemonic,'operands':ins.op_str}
        p+=4
out=HERE/sys.argv[2];out.write_text(json.dumps(list(hits.values()),indent=2),encoding='utf-8')
print(len(hits),out)
