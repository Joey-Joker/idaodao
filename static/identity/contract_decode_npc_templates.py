"""Decode the original fixed77-scalar Wanted NPC template table from retained bytes.

Reflection4B10DE8..4B14972 provides exact field names/offsets and primitive type
helpers. Binary row headers77, complete2010 rows and exact named base-tail are
checked. No arbitrary numeric search, guessed row IDs or native execution.
"""
from pathlib import Path
import hashlib,json,math,mmap,re,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent));import current_listen_static as native
START=1178517732

def fields():
    start=0x4b10d8d;code=native.rd(start,0x3c00);rows=[]
    for hit in re.finditer(rb'\x48\x8d\x15(....)',code,re.S):
        va=start+hit.start();name=native.string(va+7+struct.unpack('<i',hit[1])[0])
        if not name or not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',name):continue
        if len(rows)==77:break
        before=code[max(0,hit.start()-100):hit.start()]
        adds=list(re.finditer(rb'\x48\x81\xc2(.{4})|\x48\x83\xc2(.)',before,re.S))
        offset=int.from_bytes(next(x for x in adds[-1].groups()if x is not None),'little')if adds else 0
        calls=[]
        for call in re.finditer(rb'\xe8....',native.rd(va,110),re.S):
            target=va+call.start()+5+struct.unpack_from('<i',call[0],1)[0]
            if target in(0x70bb60,0x70bf50):calls.append(target)
        if len(calls)!=1:raise ValueError('Wanted original scalar type helper ambiguity')
        rows.append(dict(name=name,offset=offset,registration=hex(va),helper=hex(calls[0]),
            type='float32'if calls[0]==0x70bb60 else'int32',registration_bytes_sha256=hashlib.sha256(native.rd(va,110)).hexdigest()))
    if len(rows)!=77 or any(r['offset']!=i*4 for i,r in enumerate(rows)):raise ValueError('Original Wanted77 contiguous fields')
    if [r['name']for r in rows[:4]]!=['iTmplID','iLevel','nMAX_HP','nINIT_HP']:raise ValueError('Original Wanted field order')
    return rows

def main():
    fs=fields();source=ROOT/'analysis/server_build/out/tablebin_decomp.bin';table={};allrows=[]
    with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        prefix=b'\x10NpcAttrTmplTable\x10NpcAttrTmplTable'
        if mm[START:START+len(prefix)]!=prefix:raise ValueError('Wanted exact original class header')
        version,count=struct.unpack_from('<HI',mm,START+len(prefix))
        if(version,count)!=(1,2010):raise ValueError('Original Wanted version/count')
        pos=START+len(prefix)+6
        for index in range(count):
            off=pos;nf=struct.unpack_from('<H',mm,pos)[0];pos+=2
            if nf!=77:raise ValueError('Original Wanted scalar count')
            attrs={r['name']:struct.unpack_from('<f'if r['type']=='float32'else'<i',mm,pos+r['offset'])[0]for r in fs}
            if any(type(v)is float and not math.isfinite(v)for v in attrs.values()):raise ValueError('Original Wanted nonfinite')
            raw=mm[off:pos+308];pos+=308
            tid,level=attrs['iTmplID'],attrs['iLevel']
            if not 1<=level<=201 or attrs['nMAX_HP']<=0 or not 0<=attrs['nINIT_HP']<=attrs['nMAX_HP']:raise ValueError('Original Wanted row identity/HP')
            key=f'{tid}:{level}'
            if key in table:raise ValueError('Duplicate original template level')
            row=dict(template_id=tid,level=level,attributes=attrs,source_offset=off,raw_sha256=hashlib.sha256(raw).hexdigest())
            table[key]=row;allrows.append(row)
        tail=b'\x10QSSplitTableBase\x01\x00\x00\x00\x00\x00\x07GameObj\x02\x00\xeeData.Table.NpcAttrTmpl.NpcAttrTmplTable_Wanted\x00\x04\x00\x00'
        if mm[pos:pos+len(tail)]!=tail:raise ValueError('Original Wanted named base-tail misalignment')
        blob=mm[START:pos+len(tail)]
    for tid in{r['template_id']for r in allrows}:
        if{r['level']for r in allrows if r['template_id']==tid}!=set(range(1,202)):raise ValueError('Original Wanted level coverage')
    name='contract_npc_templates_Wanted_1178517732.bin';(HERE/name).write_bytes(blob)
    chosen={k:v for k,v in table.items()if v['template_id']in(5,6,7)}
    doc=dict(schema='original-wanted-npc-template-levels-v1',source=dict(file=name,source_stream_offset=START,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),
        total_rows=count,all_template_ids=sorted({r['template_id']for r in allrows}),level_min=1,level_max=201,
        exact_full_name='Data.Table.NpcAttrTmpl.NpcAttrTmplTable_Wanted'),fields=fs,rows=chosen,
        limitations=['NPC-property coefficient composition remains a separate semantic step; this is exact base data, not invented inherited final HP.',
                    'Local enemy level selection must be explicit. Never treat NPC nLevel=-1 as a final combat level.'])
    (HERE/'contract_npc_template_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    whole=dict(doc,rows=table)
    (HERE/'contract_npc_all_template_catalog.json').write_text(json.dumps(whole,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({'selected':len(chosen),'source_rows':count,'templates':doc['source']['all_template_ids'],
        'examples':{k:{x:chosen[k]['attributes'][x]for x in('nMAX_HP','nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nWAIGONG_DEF')}for k in('5:40','6:60','7:80')}})
if __name__=='__main__':main()
