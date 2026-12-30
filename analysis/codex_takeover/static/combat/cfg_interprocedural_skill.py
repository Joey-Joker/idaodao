"""3-hop CFG argument provenance plus one manually proved cache wrapper.

MAY candidates only. Does not treat incidental RAX left by void routines or
null branches as proved pointer-return wrappers. Only2CB8AF0 is promoted,
whose native code returns cache hit or tail-calls49E7220 fallback.
"""
from pathlib import Path
import bisect,collections,contextlib,json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from cfg_skill_provenance import n,analyze

def main():
    n.PE.parse_data_directories(directories=[3])
    funcs={n.IB+r.struct.BeginAddress:(n.IB+r.struct.EndAddress,r.struct.UnwindData) for r in n.PE.DIRECTORY_ENTRY_EXCEPTION}
    starts=sorted(funcs)
    def root(a):
        seen=set()
        while a in funcs and a not in seen:
            seen.add(a);u=funcs[a][1];h=n.PE.get_data(u,4)
            if not h[0]>>3&4:return a
            a=n.IB+struct.unpack_from('<I',n.PE.get_data(u+4+((h[2]+1)&~1)*2,12))[0]
        return a
    groups=collections.defaultdict(list)
    for a,(b,_) in funcs.items():groups[root(a)].append((a,b))
    cache={}
    def instructions(address):
        idx=bisect.bisect_right(starts,address)-1
        if idx<0 or address>=funcs[starts[idx]][0]:return None,None
        r=root(starts[idx])
        if r not in cache:cache[r]=[i for a,b in groups[r] for i in n.MD.disasm(n.rd(a,b-a),a)]
        return r,cache[r]
    source=json.loads((HERE/'cfg_skill_provenance.json').read_text())
    queue=[]
    for row in source['cases']:
        for e in row['escapes']:
            if e['callee'].startswith('0x'):
                queue.append((1,int(e['callee'],16),e['register_arguments'],e['stack_arguments'],row['call']))
    wrappers=[]
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(b'\xe8',code):
            off=m.start()
            if off+5>len(code):continue
            pc=region['va']+off
            if pc+5+struct.unpack_from('<i',code,off+1)[0]!=0x2cb8af0:continue
            r,ins=instructions(pc)
            if ins is None or not any(x.address==pc and x.mnemonic=='call' for x in ins):continue
            result=analyze(ins,pc+5)
            wrappers.append({'call':hex(pc),'function':hex(r),**result})
            for e in result['escapes']:
                if e['callee'].startswith('0x'):queue.append((1,int(e['callee'],16),e['register_arguments'],e['stack_arguments'],hex(pc)))
    seen=set();rows=[]
    while queue and len(rows)<256:
        depth,va,args,stack,origin=queue.pop(0)
        key=(va,json.dumps(args,sort_keys=True),json.dumps(stack,sort_keys=True))
        if key in seen:continue
        seen.add(key);r,ins=instructions(va)
        if ins is None:
            rows.append({'depth':depth,'callee':hex(va),'origin':origin,'unresolved':'No .pdata function'});continue
        result=analyze(ins,va,args,{('rsp',int(k)):frozenset(v) for k,v in stack.items()})
        rows.append({'depth':depth,'callee':hex(va),'function':hex(r),'origin':origin,'arguments':args,'stack_arguments':stack,**result})
        if depth<3:
            for e in result['escapes']:
                if e['callee'].startswith('0x'):queue.append((depth+1,int(e['callee'],16),e['register_arguments'],e['stack_arguments'],origin))
    doc={'scope':'both CFG edges and chained unwind parts; 3 argument hops max256 contexts; exactly one manually validated return wrapper; not arbitrary pointer-return inference','proved_return_wrapper':'0x2cb8af0','wrapper_callers':wrappers,'callee_contexts':rows,'pending_contexts':len(queue)}
    (HERE/'cfg_interprocedural_skill.json').write_text(json.dumps(doc,indent=2),encoding='utf-8')
    damage=[r for r in wrappers+rows if any(x['damage_field'] for x in r.get('fields',[]))]
    with (HERE/'cfg_interprocedural_damage_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        seenfunc=set();n.dis(0x2cb8af0,0x32)
        for row in damage:
            print('CANDIDATE',row);r=int(row['function'],16)
            if r not in seenfunc:
                for a,b in groups[r]:n.dis(a,b-a)
                seenfunc.add(r)
    print(json.dumps({'proved_wrapper_callers':len(wrappers),'callee_contexts':len(rows),'pending':len(queue),'damage_candidates':[(r.get('call',r.get('callee')),r['function']) for r in damage]},indent=2))
if __name__=='__main__':main()
