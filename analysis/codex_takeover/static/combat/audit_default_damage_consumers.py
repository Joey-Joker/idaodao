"""Bounded static audit; reads retained bytes only, never loads/executes target.

Candidate field accesses are retained with native context. A direct lookup call
alone does not prove later offset accesses use SkillData: manual provenance is
required. No formula or absence-of-code conclusion is inferred automatically.
"""
from pathlib import Path
import bisect, contextlib, json, re, struct, sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM, X86_OP_REG

TARGETS={0x49e7220:'SkillDataByID',0x49e72b0:'SkillDataByBehavior',0x370c2f0:'SkillDataRuntimeCacheLookup',0x38dfae0:'SavedReplyByRequest'}

def pointer_candidates(ins, call, initial=None):
    """Linear aliases only. Conditional control flow still needs manual review."""
    aliases=dict(initial if initial is not None else {'rax':0});slots={};hits=[];branches=[];escapes=[]
    for x in ins:
        if x.address<=call:continue
        if x.mnemonic in ('ret','jmp'):break
        if x.mnemonic.startswith('j'):branches.append(hex(x.address))
        if x.mnemonic=='call':
            args={r:aliases[r] for r in ('rcx','rdx','r8','r9') if r in aliases}
            if args:escapes.append({'address':hex(x.address),'callee':x.op_str,'pointer_arguments':args})
        for op in x.operands:
            if op.type==X86_OP_MEM:
                base=x.reg_name(op.mem.base)
                if base in aliases and not op.mem.index:
                    off=aliases[base]+op.mem.disp
                    if 0<=off<0x258:
                        hits.append({'address':hex(x.address),'instruction':x.mnemonic+' '+x.op_str,'skill_offset':hex(off),'damage_field':off in (0x60,0x64,0x68,0x6c,0x70),'conditional_branches_since_call':branches[:]})
        new=None
        if len(x.operands)>1 and x.operands[0].type==X86_OP_REG:
            dst=x.reg_name(x.operands[0].reg);src=x.operands[1]
            if x.mnemonic=='mov' and src.type==X86_OP_REG and x.operands[0].size==8:
                s=x.reg_name(src.reg)
                if s in aliases:new=(dst,aliases[s])
            if x.mnemonic=='lea' and src.type==X86_OP_MEM and not src.mem.index:
                s=x.reg_name(src.mem.base)
                if s in aliases:new=(dst,aliases[s]+src.mem.disp)
            if x.mnemonic=='mov' and src.type==X86_OP_MEM and x.operands[0].size==8 and x.reg_name(src.mem.base) in ('rsp','rbp') and not src.mem.index:
                key=(x.reg_name(src.mem.base),src.mem.disp)
                if key in slots:new=(dst,slots[key])
        if x.mnemonic=='mov' and len(x.operands)>1 and x.operands[0].type==X86_OP_MEM:
            dst,src=x.operands[:2]
            base=x.reg_name(dst.mem.base)
            if base in ('rsp','rbp') and not dst.mem.index:
                key=(base,dst.mem.disp);slots.pop(key,None)
                if src.type==X86_OP_REG and x.reg_name(src.reg) in aliases and dst.size==8:slots[key]=aliases[x.reg_name(src.reg)]
        try:written=x.regs_access()[1]
        except Exception:written=[]
        for r in written:
            name=x.reg_name(r)
            if name.startswith('e') and len(name)==3:name='r'+name[1:]
            aliases.pop(name,None)
        if x.mnemonic=='call':
            for r in ('rax','rcx','rdx','r8','r9','r10','r11'):aliases.pop(r,None)
        if new:aliases[new[0]]=new[1]
        if not aliases and not slots:break
    return hits,escapes

def main():
    n.PE.parse_data_directories(directories=[3,1,0])
    funcs=sorted((n.IB+r.struct.BeginAddress,n.IB+r.struct.EndAddress) for r in n.PE.DIRECTORY_ENTRY_EXCEPTION)
    starts=[a for a,b in funcs]
    found={k:[] for k in TARGETS}
    for region in n.MAP['regions']:
        raw=n.DUMP[region['off']:region['off']+region['size']]
        for match in re.finditer(b'\xe8',raw):
            off=match.start()
            if off+5>len(raw):continue
            va=region['va']+off
            target=va+5+struct.unpack_from('<i',raw,off+1)[0]
            if target not in TARGETS:continue
            i=bisect.bisect_right(starts,va)-1
            if i<0 or va>=funcs[i][1]:continue
            a,b=funcs[i]
            # Validate candidate is aligned to actual decoded instruction start.
            ins=list(n.MD.disasm(n.rd(a,b-a),a))
            if not any(x.address==va and x.mnemonic=='call' for x in ins):continue
            fields=[]
            for x in ins:
                for op in x.operands:
                    if op.type==X86_OP_MEM and op.mem.disp in (0x60,0x64,0x68,0x6c,0x70):
                        fields.append({'address':hex(x.address),'instruction':x.mnemonic+' '+x.op_str,'base':x.reg_name(op.mem.base),'offset':hex(op.mem.disp),'after_lookup':x.address>va})
            pointer,escapes=pointer_candidates(ins,va) if target!=0x38dfae0 else ([],[])
            found[target].append({'call':hex(va),'function':[hex(a),hex(b)],'field_candidates':fields,'linear_pointer_candidates':pointer,'pointer_argument_escapes':escapes})
    out={'scope':'direct E8 callsites aligned from PE .pdata functions; no inline/virtual lookup coverage','targets':{hex(k):{'name':TARGETS[k],'callers':v} for k,v in found.items()}}
    (HERE/'default_damage_lookup_callers.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
    with (HERE/'default_damage_lookup_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        for target,rows in found.items():
            print('TARGET',hex(target),TARGETS[target],'CALLERS',len(rows))
            seen=set()
            for row in rows:
                a,b=map(lambda s:int(s,16),row['function'])
                if a in seen:continue
                seen.add(a)
                print('LOOKUP',row['call'],'FIELDS',row['field_candidates'])
                if b-a<0x5000:n.dis(a,b-a)
                else:print('OMITTED LARGE FUNCTION',hex(a),hex(b))
    print(json.dumps({TARGETS[k]:{'callers':len(v),'with_field_candidates':sum(bool(r['field_candidates']) for r in v)} for k,v in found.items()}))

if __name__=='__main__':main()
