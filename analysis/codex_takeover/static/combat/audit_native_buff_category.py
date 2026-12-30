"""Offline saved-PE/xref evidence; no process operations or production edits."""
from pathlib import Path
import bisect,hashlib,json,re,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
TERMS=('IsHaveBuff','NeedsStatusFunc','ClientSkill','Category','BuffCategory','QSConditionIsHaveBuff')

def discover():
    raw=n.EXE_PATH.read_bytes();targets={};rows=[]
    n.PE.parse_data_directories(directories=[3]);entries=n.PE.DIRECTORY_ENTRY_EXCEPTION
    spans=sorted((n.IB+r.struct.BeginAddress,n.IB+r.struct.EndAddress)for r in entries);starts=[s for s,e in spans]
    def function(va):
        i=bisect.bisect_right(starts,va)-1
        return hex(spans[i][0])if i>=0 and va<spans[i][1]else None
    for term in TERMS:
        vas=set();needle=term.encode()+b'\0';pos=0
        while(at:=raw.find(needle,pos))>=0:
            pos=at+1
            try:vas.add(n.IB+n.PE.get_rva_from_offset(at))
            except Exception:pass
        pos=0
        while(at:=n.DUMP.find(needle,pos))>=0:
            pos=at+1
            for r in n.MAP['regions']:
                if r['off']<=at<r['off']+r['size']:vas.add(r['va']+at-r['off'])
        for va in vas:targets[va]=term
        rows.append(dict(term=term,vas=[hex(v)for v in sorted(vas)],xrefs=[]))
    by={r['term']:r for r in rows}
    for r in n.MAP['regions']:
        data=n.DUMP[r['off']:r['off']+r['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4}',data,re.S):
            va=r['va']+m.start();target=va+7+int.from_bytes(m.group()[3:],'little',signed=True)
            if target in targets:by[targets[target]]['xrefs'].append(dict(va=hex(va),function=function(va)))
    result=dict(schema='offline-native-buff-category-discovery-v1',read_only=True,saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),rows=rows)
    (Path(__file__).parent/'native_buff_category_xrefs.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result

def field_loads(displacement=0x118):
    n.PE.parse_data_directories(directories=[3]);spans=sorted((n.IB+r.struct.BeginAddress,n.IB+r.struct.EndAddress)for r in n.PE.DIRECTORY_ENTRY_EXCEPTION)
    starts=[s for s,e in spans];found={};needle=displacement.to_bytes(4,'little')
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']];pos=0
        while(at:=data.find(needle,pos))>=0:
            pos=at+1
            for back in range(2,6):
                va=region['va']+at-back
                if not 0x1900000<=va<0x3800000:continue
                instructions=list(n.MD.disasm(n.rd(va,15),va,count=1))
                if not instructions:continue
                ins=instructions[0]
                if not ins.mnemonic.startswith(('mov','lea','cmp','test'))or not any(o.type==3 and o.mem.disp==displacement and ins.reg_name(o.mem.base)!='rip'for o in ins.operands):continue
                i=bisect.bisect_right(starts,va)-1
                if i<0 or va>=spans[i][1]:continue
                found[va]=dict(va=hex(va),instruction=ins.mnemonic+' '+ins.op_str,function=hex(spans[i][0]))
    result=sorted(found.values(),key=lambda r:int(r['va'],16));(Path(__file__).parent/'native_skill_118_field_loads.json').write_text(json.dumps(result,indent=2),encoding='utf8');return result

def proof():
    import contextlib
    spans=[(0x48C2C00,0x7E),(0x2CBA120,0x8D),(0x48C3F8D,0x10E),
        (0x1B1B978,0x3B),(0x1B1EAA0,0x1B0),(0x1A78697,0x30),(0x1A79200,0x39),
        (0x1A79A23,0x34),(0x1A7DE30,0x138),(0x1B1DEDB,0x72)]
    d=dict(schema='original-native-buff-category-and-ui-gate-v1',read_only=True,saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        guards=[dict(va=hex(a),size=size,bytes=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size in spans],
        facts=dict(predicate_registration='1B1B978..1B1B9AF:IsHaveBuff->1B1EAA0',
            actor_buff_vector='Resolved Actor+3B8..3C0,strideB0;recordID0,sourceRID4,stack15',
            category='2CBA120:fixed7C/80/84/88 then int32 CategoryArray vector+90;not separate Actor category bits',
            reflection='48C3FB9 CategoryArray+90;48C4088 int element size4',
            ordinary_ui='1A7869B clientSkill+3C==0 ->1A79200 learned checks ->1A79A2E call1A7DE30',
            native_needs='1A7DF0B->1B1DDC0;1B1DEFA loadsFullSkill+118;1B1DF48->1B1E320 executes QS;block stops request'),
        limits=['Saved original native instructions;no live keyboard/render validation.',
            '215 captured definitions include76 nonemptyCategoryArray vectors;theirvalues were not captured by earlier C0-only readers.',
            'Server-only category windows cannot by themselves satisfy this native predicate.',
            'Original Buff161/162 template synchronization may suffice after actual CategoryArray membership is proved;do not fabricate a template association.'])
    here=Path(__file__).parent;(here/'native_buff_category_proof.json').write_text(json.dumps(d,indent=2),encoding='utf8')
    with(here/'native_buff_category_proof.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size in spans:n.dis(a,size)
    return d

if __name__=='__main__':
    result=proof()if '--proof'in sys.argv else field_loads()if '--fields'in sys.argv else discover()
    print(json.dumps(dict(guards=len(result['guards']))if '--proof'in sys.argv else result,indent=2))
