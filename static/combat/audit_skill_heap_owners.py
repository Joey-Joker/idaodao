"""Targeted five SkillData heap stores: original context + finite callers.

No offset-wide scan; only exact E8 callers and function-vtable address literals
for these five functions. Reads historical instruction bytes and PE metadata.
"""
from pathlib import Path
import re,struct,json,bisect,contextlib,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM,X86_REG_RIP,X86_OP_IMM
TARGETS={0x1b1ddc0:(0x1b1e1e3,'expression_context_initializer'),0x1b1e1f0:(0x1b1e31b,'select_position_query'),0x3239450:(0x323989f,'skill_context_out'),0x3352d20:(0x3352f6c,'skill_owner_unknown'),0x3717d40:(0x3718a04,'behavior_playback_context')}

def main():
    n.PE.parse_data_directories(directories=[3]);funcs=sorted((n.IB+r.struct.BeginAddress,n.IB+r.struct.EndAddress) for r in n.PE.DIRECTORY_ENTRY_EXCEPTION);starts=[a for a,b in funcs]
    callers={a:[] for a in TARGETS};raw=n.EXE_PATH.read_bytes();literal_refs={}
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(b'\xe8',code):
            i=m.start()
            if i+5>len(code):continue
            pc=region['va']+i;target=pc+5+struct.unpack_from('<i',code,i+1)[0]
            if target not in TARGETS:continue
            index=bisect.bisect_right(starts,pc)-1
            if index<0 or pc>=funcs[index][1]:continue
            a,b=funcs[index];ins=list(n.MD.disasm(n.rd(a,b-a),a))
            if any(x.address==pc and x.mnemonic=='call' for x in ins):callers[target].append({'call':hex(pc),'function':[hex(a),hex(b)]})
    for target in TARGETS:
        refs=[];needle=struct.pack('<Q',target);off=0
        while (off:=raw.find(needle,off))>=0:
            try:va=n.IB+n.PE.get_rva_from_offset(off)
            except Exception:off+=1;continue
            refs.append(hex(va));off+=1
        literal_refs[hex(target)]=refs
    result={}
    with (HERE/'heap_owner_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        for a,(b,name) in TARGETS.items():
            print('OWNER',hex(a),name);n.dis(a,b-a)
            strings=[]
            for x in n.MD.disasm(n.rd(a,b-a),a):
                for op in x.operands:
                    if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                        va=x.address+x.size+op.mem.disp;s=n.string(va)
                        if s:strings.append({'at':hex(x.address),'va':hex(va),'value':s})
            result[hex(a)]={'label_hypothesis':name,'function_end':hex(b),'strings':strings,'direct_callers':callers[a],'literal_address_refs':literal_refs[hex(a)]}
        for target,rows in callers.items():
            for r in rows[:16]:
                pc=int(r['call'],16);a,b=map(lambda s:int(s,16),r['function'])
                print('CALLER',hex(target),r)
                ins=list(n.MD.disasm(n.rd(a,b-a),a));i=next(i for i,x in enumerate(ins) if x.address==pc)
                lo=ins[max(0,i-12)].address;hi=ins[min(len(ins)-1,i+18)].address
                n.dis(lo,hi-lo)
    (HERE/'heap_owner_index.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
