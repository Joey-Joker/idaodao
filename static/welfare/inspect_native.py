"""只读原客户端镜像及既有代码快照，输出带地址的指令证据。"""
from pathlib import Path
import bisect,json,re,struct,sys
import pefile
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86 import X86_OP_MEM,X86_REG_RIP

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3];IB=0x400000
pe=pefile.PE(str(ROOT/'XVersion/WuXia_Client_dx12.exe'),fast_load=True)
text=(ROOT/'analysis/protect/out/client_text_nr2.bin').read_bytes()[:78311424]
rdata=pe.sections[1].get_data();RBASE=IB+pe.sections[1].VirtualAddress
pd=pe.OPTIONAL_HEADER.DATA_DIRECTORY[3];raw=pe.get_data(pd.VirtualAddress,pd.Size)
spans=sorted((IB+a,IB+b)for a,b,_ in struct.iter_unpack('<III',raw)if a and a<b)
begins=[a for a,b in spans];md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True

def read(va,n):
    if 0x401000<=va<0x401000+len(text):return text[va-0x401000:va-0x401000+n]
    return pe.get_data(va-IB,n)

def string(va):
    if RBASE<=va<RBASE+len(rdata):
        a=va-RBASE;b=rdata.find(b'\0',a,min(a+200,len(rdata)));s=rdata[a:b]
        if s and all(32<=x<127 for x in s):return s.decode()
    return ''

def extent(va):
    i=bisect.bisect_right(begins,va)-1
    return spans[i] if i>=0 and spans[i][0]<=va<spans[i][1]else(va,va+512)

def dis(va,end=None):
    lo,hi=extent(va)if end is None else(va,end)
    lines=[f'FUNCTION {lo:#x}..{hi:#x}']
    for ins in md.disasm(read(lo,hi-lo),lo):
        notes=[]
        for op in ins.operands:
            if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                target=ins.address+ins.size+op.mem.disp;notes.append(hex(target)+' '+string(target))
        lines.append(f'{ins.address:08x} {ins.bytes.hex():24s} {ins.mnemonic:8s} {ins.op_str:42s} '+', '.join(notes))
    return '\n'.join(lines)

def refs(targets):
    targets=set(targets);result={v:[]for v in targets}
    # RIP-relative opcode candidates; capstone verifies each recovered operand.
    pattern=rb'(?=([\x40-\x4f]?[\x8b\x8d\x89\xff\x3b\x39\x80\x81\x83\xc7][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}))'
    for m in re.finditer(pattern,text):
        raw=m[1];va=0x401000+m.start();target=va+len(raw)+struct.unpack_from('<i',raw,len(raw)-4)[0]
        if target not in targets:continue
        ins=next(md.disasm(text[m.start():m.start()+15],va),None)
        if ins and any(o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP and ins.address+ins.size+o.mem.disp==target for o in ins.operands):result[target].append(va)
    for target in targets:
        needle=struct.pack('<Q',target)
        for m in re.finditer(re.escape(needle),rdata):result[target].append(RBASE+m.start())
    return result

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='strings':
        pat=re.compile(sys.argv[2].encode());print('\n'.join(hex(RBASE+m.start())+' '+m[0].decode()for m in re.finditer(rb'[ -~]{4,}',rdata)if pat.search(m[0])))
    elif mode=='refs':
        for target,sites in refs(int(v,16)for v in sys.argv[2:]).items():print(hex(target),string(target),[(hex(s),tuple(hex(a)for a in extent(s)))for s in sites])
    elif mode=='dis':
        for va in sys.argv[2:]:print(dis(int(va,16)))
    elif mode=='fields':
        for va in sys.argv[2:]:
            lo,hi=extent(int(va,16));previous=[]
            for ins in md.disasm(read(lo,hi-lo),lo):
                previous.append(ins)
                for op in ins.operands:
                    if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                        s=string(ins.address+ins.size+op.mem.disp)
                        if s and (s.startswith(('i','daily_','level_','multi_','remind_','condition_','mail_','bIs','bItem','nReward','szName'))or s in('bBound','eRewardType','id')):
                            print(s,[x.op_str for x in previous[-16:]if x.mnemonic=='add'and x.op_str.startswith('rdx,')])
