"""Bounded direct callee propagation from lookup result, no target execution."""
from pathlib import Path
import contextlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit_default_damage_consumers as a
n=a.n

def main():
    data=json.loads((HERE/'default_damage_lookup_callers.json').read_text())
    n.PE.parse_data_directories(directories=[3])
    funcs={n.IB+x.struct.BeginAddress:n.IB+x.struct.EndAddress for x in n.PE.DIRECTORY_ENTRY_EXCEPTION}
    queue=[]
    for v in data['targets'].values():
        if v['name']=='SavedReplyByRequest':continue
        for r in v['callers']:
            for e in r['pointer_argument_escapes']:
                if e['callee'].startswith('0x'):queue.append((1,int(e['callee'],16),e['pointer_arguments'],r['call']))
    seen=set();out=[]
    while queue:
        depth,va,args,origin=queue.pop(0)
        key=(va,tuple(sorted(args.items())))
        if key in seen:continue
        seen.add(key)
        end=funcs.get(va)
        if not end or end-va>0x8000:
            out.append({'depth':depth,'function':hex(va),'args':args,'origin_lookup':origin,'unresolved':'missing exact .pdata entry or size limit'})
            continue
        ins=list(n.MD.disasm(n.rd(va,end-va),va))
        hits,escapes=a.pointer_candidates(ins,va-1,args)
        out.append({'depth':depth,'function':hex(va),'end':hex(end),'args':args,'origin_lookup':origin,'fields':hits,'escapes':escapes})
        if depth<3:
            for e in escapes:
                if e['callee'].startswith('0x'):queue.append((depth+1,int(e['callee'],16),e['pointer_arguments'],origin))
        if len(seen)>=256:break
    payload={'scope':'max 3 direct-call hops; linear aliases until first unconditional jump/ret; maximum256 argument contexts; no writes or native execution','contexts':out,'pending':len(queue)}
    (HERE/'default_damage_callee_bound.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')
    damage=[x for x in out if any(h['damage_field'] for h in x.get('fields',[]))]
    print(json.dumps({'contexts':len(out),'pending':len(queue),'damage_candidates':damage},indent=2))
    with (HERE/'default_damage_callee_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        for x in damage:n.dis(int(x['function'],16),int(x['end'],16)-int(x['function'],16))

if __name__=='__main__':main()
