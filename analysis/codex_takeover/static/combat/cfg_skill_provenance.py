"""Read-only bounded CFG provenance for original SkillData lookup returns.

Follows both conditional edges and direct jumps (including cache hit bypass).
Joins are MAY provenance, not proof all paths share the type. Indirect branches,
heap aliases and over-limit states are explicit unresolved boundaries.
"""
from pathlib import Path
import collections,json,sys,contextlib,struct
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_REG,X86_OP_MEM,X86_OP_IMM
FIELDS={0x60,0x64,0x68,0x6c,0x70}
VOLATILE=('rax','rcx','rdx','r8','r9','r10','r11')
# Exact manually validated original switch: SkillData+54 <=7, tableRVAs
# based at400000. This is behavioral-mask selection, not damage arithmetic.
KNOWN_SWITCHES={}
if n.rd(0x371864e,3)==bytes.fromhex('83f907') and n.rd(0x371865e,2)==bytes.fromhex('ffe1'):
    KNOWN_SWITCHES[0x371865e]=tuple(n.IB+x for x in struct.unpack('<8I',n.rd(0x37189e4,32)))

def reg(name):
    if not name:return ''
    mapping={'eax':'rax','ax':'rax','al':'rax','ah':'rax','ebx':'rbx','bx':'rbx','bl':'rbx','bh':'rbx','ecx':'rcx','cx':'rcx','cl':'rcx','ch':'rcx','edx':'rdx','dx':'rdx','dl':'rdx','dh':'rdx','esi':'rsi','si':'rsi','sil':'rsi','edi':'rdi','di':'rdi','dil':'rdi','ebp':'rbp','bp':'rbp','bpl':'rbp','esp':'rsp','sp':'rsp','spl':'rsp'}
    if name in mapping:return mapping[name]
    if name.startswith('r') and name[-1:] in ('d','w','b') and name[1:-1].isdigit():return name[:-1]
    return name

def merge(old,new):
    if old is None:return (dict(new[0]),dict(new[1]),new[2]),True
    a,s,sp=old;na,ns,nsp=new;outa=dict(a);outs=dict(s)
    for k,v in na.items():outa[k]=frozenset(set(outa.get(k,()))|set(v))
    for k,v in ns.items():outs[k]=frozenset(set(outs.get(k,()))|set(v))
    outsp=sp if sp==nsp else None
    state=(outa,outs,outsp)
    return state,state!=old

def analyze(ins,start,initial=None,initial_slots=None,max_steps=60000,switch_edges=None):
    by={x.address:x for x in ins};states={};todo=collections.deque()
    states[start]=({k:frozenset(v) for k,v in (initial if initial is not None else {'rax':{0}}).items()},dict(initial_slots or {}),0);todo.append(start)
    fields={};escapes={};unresolved=set();returns=set();steps=0;resolved=set()
    switch_edges=KNOWN_SWITCHES if switch_edges is None else switch_edges
    while todo:
        pc=todo.popleft();steps+=1
        if steps>max_steps:unresolved.add(('state_step_limit',hex(pc)));break
        x=by.get(pc)
        if x is None:unresolved.add(('missing_instruction',hex(pc)));continue
        aliases,slots,sp=states[pc];a=dict(aliases);s=dict(slots);nextsp=sp
        def stackkey(op):
            if op.type!=X86_OP_MEM or op.mem.index:return None
            base=x.reg_name(op.mem.base)
            if base=='rsp' and sp is not None:return ('rsp',op.mem.disp+sp)
            if base=='rbp':return ('rbp',op.mem.disp)
            return None
        for i,op in enumerate(x.operands):
            if op.type==X86_OP_MEM:
                base=reg(x.reg_name(op.mem.base))
                if base in a and op.mem.index:unresolved.add(('indexed_pointer_memory',hex(pc),x.op_str))
                if base in a and not op.mem.index and x.mnemonic!='lea':
                    for off in a[base]:
                        actual=off+op.mem.disp
                        if 0<=actual<0x258:
                            key=(pc,actual)
                            fields[key]={'address':hex(pc),'instruction':x.mnemonic+' '+x.op_str,'skill_offset':hex(actual),'damage_field':actual in FIELDS,'access':getattr(op,'access',0),'provenance':'MAY return-pointer alias across CFG'}
        pending={}
        if len(x.operands)>1 and x.operands[0].type==X86_OP_REG:
            dst,src=x.operands[:2];d=reg(x.reg_name(dst.reg));values=set()
            if x.mnemonic=='mov' and dst.size==8:
                if src.type==X86_OP_REG:values.update(a.get(reg(x.reg_name(src.reg)),()))
                elif (k:=stackkey(src)) is not None:values.update(s.get(k,()))
            elif x.mnemonic.startswith('cmov') and dst.size==8:
                values.update(a.get(d,()))
                if src.type==X86_OP_REG:values.update(a.get(reg(x.reg_name(src.reg)),()))
                elif (k:=stackkey(src)) is not None:values.update(s.get(k,()))
            elif x.mnemonic=='lea' and src.type==X86_OP_MEM and not src.mem.index:
                values.update(v+src.mem.disp for v in a.get(reg(x.reg_name(src.mem.base)),()))
            elif x.mnemonic in ('add','sub') and src.type==X86_OP_IMM and dst.size==8:
                sign=1 if x.mnemonic=='add' else -1;values.update(v+sign*src.imm for v in a.get(d,()))
            values={v for v in values if -0x400<=v<=0x1000}
            if values:pending[d]=frozenset(values)
        if x.mnemonic=='mov' and len(x.operands)>1 and (key:=stackkey(x.operands[0])) is not None:
            dst,src=x.operands[:2];s.pop(key,None)
            if src.type==X86_OP_REG and dst.size==8:
                values=a.get(reg(x.reg_name(src.reg)))
                if values:s[key]=values
        elif x.mnemonic=='mov' and len(x.operands)>1 and x.operands[0].type==X86_OP_MEM and x.operands[1].type==X86_OP_REG:
            if reg(x.reg_name(x.operands[1].reg)) in a:unresolved.add(('heap_pointer_store',hex(pc),x.op_str))
        if x.mnemonic=='push':
            if sp is not None:
                nextsp=sp-8;values=a.get(reg(x.reg_name(x.operands[0].reg)),()) if x.operands[0].type==X86_OP_REG else ()
                if values:s[('rsp',nextsp)]=values
                else:s.pop(('rsp',nextsp),None)
        elif x.mnemonic=='pop':
            if sp is not None:
                values=s.get(('rsp',sp));nextsp=sp+8
                if values and x.operands[0].type==X86_OP_REG:pending[reg(x.reg_name(x.operands[0].reg))]=values
        elif len(x.operands)>1 and x.operands[0].type==X86_OP_REG and reg(x.reg_name(x.operands[0].reg))=='rsp':
            if x.mnemonic in ('add','sub') and x.operands[1].type==X86_OP_IMM and sp is not None:nextsp=sp+(1 if x.mnemonic=='add' else -1)*x.operands[1].imm
            else:nextsp=None;unresolved.add(('dynamic_stack_pointer',hex(pc)))
        if x.mnemonic=='call' or x.mnemonic=='jmp':
            args={r:sorted(a[r]) for r in ('rcx','rdx','r8','r9') if r in a}
            stackargs={str(k[1]-sp+(8 if x.mnemonic=='call' else 0)):sorted(v) for k,v in s.items() if k[0]=='rsp' and sp is not None and 32<=k[1]-sp<=96}
            if args or stackargs:escapes[pc]={'address':hex(pc),'callee':x.op_str,'register_arguments':args,'stack_arguments':stackargs,'tail':x.mnemonic=='jmp'}
        try:written=x.regs_access()[1]
        except Exception:written=[]
        for r in written:a.pop(reg(x.reg_name(r)),None)
        if x.mnemonic=='call':
            for r in VOLATILE:a.pop(r,None)
        a.update(pending)
        if x.mnemonic.startswith('ret'):
            returns.update(a.get('rax',()));continue
        successors=[]
        if x.mnemonic.startswith('j'):
            if x.operands and x.operands[0].type==X86_OP_IMM:
                target=x.operands[0].imm
                if target in by:successors.append(target)
                else:unresolved.add(('external_jump',hex(pc),hex(target)))
            elif pc in switch_edges and all(t in by for t in switch_edges[pc]):
                successors.extend(switch_edges[pc]);resolved.add(pc)
            else:unresolved.add(('indirect_jump',hex(pc),x.op_str))
            if x.mnemonic!='jmp':successors.append(pc+x.size)
        else:successors.append(pc+x.size)
        if not a and not s:continue
        for succ in successors:
            if succ not in by:
                if succ!=max(by)+by[max(by)].size:unresolved.add(('external_successor',hex(succ)))
                continue
            joined,changed=merge(states.get(succ),(a,s,nextsp))
            if changed:states[succ]=joined;todo.append(succ)
    return {'steps':steps,'visited_instructions':len(states),'fields':list(fields.values()),'escapes':list(escapes.values()),'returned_offsets':sorted(returns),'resolved_indirect_jumps':[hex(x) for x in sorted(resolved)],'unresolved':[list(x) for x in sorted(unresolved)]}

def main():
    source=json.loads((HERE/'default_damage_lookup_callers.json').read_text())
    rows=[];decoded={}
    n.PE.parse_data_directories(directories=[3])
    funcs={n.IB+r.struct.BeginAddress:(n.IB+r.struct.EndAddress,r.struct.UnwindData) for r in n.PE.DIRECTORY_ENTRY_EXCEPTION}
    def root(a):
        seen=set()
        while a in funcs and a not in seen:
            seen.add(a);u=funcs[a][1];head=n.PE.get_data(u,4)
            if len(head)!=4 or not head[0]>>3&4:return a
            offset=4+((head[2]+1)&~1)*2
            entry=n.PE.get_data(u+offset,12)
            if len(entry)!=12:return a
            a=n.IB+struct.unpack_from('<I',entry)[0]
        return a
    groups=collections.defaultdict(list)
    for a,(b,_) in funcs.items():groups[root(a)].append((a,b))
    for target,value in source['targets'].items():
        if value['name']=='SavedReplyByRequest':continue
        for row in value['callers']:
            parta,partb=map(lambda s:int(s,16),row['function']);a=root(parta)
            parts=groups.get(a,[(parta,partb)]);b=max(y for x,y in parts)
            if a not in decoded:decoded[a]=[i for x,y in parts for i in n.MD.disasm(n.rd(x,y-x),x)]
            ins=decoded[a];call=int(row['call'],16);instruction=next(x for x in ins if x.address==call)
            result=analyze(ins,call+instruction.size)
            rows.append({'lookup':target,'lookup_name':value['name'],'call':row['call'],'function':[hex(a),hex(b)],'unwind_parts':[[hex(x),hex(y)] for x,y in parts],**result})
    payload={'scope':'bounded intra-function direct CFG MAY alias; both conditional/direct jump edges, fixed stack spills, calls clobber volatile; unresolved indirect edges explicit','cases':rows}
    (HERE/'cfg_skill_provenance.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')
    damage=[r for r in rows if any(x['damage_field'] for x in r['fields'])]
    print(json.dumps({'cases':len(rows),'instructions':sum(r['visited_instructions'] for r in rows),'field_reads':sum(len(r['fields']) for r in rows),'damage_candidate_functions':[r['function'] for r in damage],'returning_wrappers':sum(bool(r['returned_offsets']) for r in rows),'unresolved_cases':sum(bool(r['unresolved']) for r in rows)},indent=2))
    with (HERE/'cfg_skill_damage_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        seen=set()
        for r in damage:
            print('CANDIDATE',r)
            a,b=map(lambda s:int(s,16),r['function'])
            if a not in seen:n.dis(a,b-a);seen.add(a)
if __name__=='__main__':main()
