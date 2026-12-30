"""Original NPC task/point/property/template ingredients; no settlement policy."""
from pathlib import Path
import json,hashlib,mmap,re,struct,sys,xml.etree.ElementTree as E,math
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE))
from contract_decode_npc_templates import fields

def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    doc=json.loads((HERE/'contract_catalog.json').read_text(encoding='utf-8'))
    tasks=doc['assassination'];inventory=json.loads((HERE.parent/'world_mobs/source_inventory.json').read_text(encoding='utf-8'))
    points={};sources={};requested={}
    for task in tasks:
        for target in task['targets']:requested.setdefault(int(target['Map_id']),set()).add(int(target['Instance_id']))
    for source in inventory['rows']:
        if source['name']!='MonsterPointConfig.xml':continue
        raw=(HERE.parent/'world_mobs'/source['file']).read_bytes()
        if sha(raw)!=source['sha256']:raise ValueError('Original monster point source changed')
        tree=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));byid={}
        for node in tree.iter('PointCfg'):
            if'InstanceID'not in node.attrib:continue
            key=int(node.attrib['InstanceID'])
            if key not in requested.get(source['map_id'],set()):continue
            if key in byid:raise ValueError('Ambiguous original point ID')
            byid[key]=dict(node.attrib)
        points[source['map_id']]=byid;sources[str(source['map_id'])]=source
    resolved=[];wanted=set()
    for task in tasks:
        targets=[]
        for target in task['targets']:
            mid=int(target['Map_id']);iid=int(target['Instance_id']);point=points.get(mid,{}).get(iid)
            if point is None:raise ValueError('Original assassination target point missing')
            if mid!=int(task['original']['Map_id']):raise ValueError('Original task/target map mismatch')
            template=int(point['TypeId']);wanted.add(template)
            targets.append(dict(map_id=mid,instance_id=iid,owner_cfg_id=int(target['Owner_cfg_id']),
                template_id=template,point=point,source_sha256=sources[str(mid)]['sha256']))
        resolved.append(dict(task_id=int(task['original']['ID']),original=task['original'],levels=task['levels'],targets=targets))
    definitions=json.loads((HERE.parent/'npc/npc_xml_definitions.json').read_text(encoding='utf-8'))['rows'];offsets={}
    for row in definitions:
        tid=int(row['attributes']['dwNpcID'])
        if tid in wanted:offsets.setdefault(tid,[]).append(row['source_offset'])
    if set(offsets)!=wanted or any(len(v)!=1 for v in offsets.values()):raise ValueError('Original assassination property missing/ambiguous')
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin';fs=fields();npcs={};base_rows={}
    START=1660004831;RETAIL=2329273509;prefix=b'\x10NpcAttrTmplTable\x10NpcAttrTmplTable'
    with source.open('rb')as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for tid,values in sorted(offsets.items()):
            off=values[0];hit=re.match(rb'<mNpcProperty\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',mm[off:off+65536])
            if hit is None:raise ValueError('Original NPC property prefix')
            raw=hit[0];attrs=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
            if int(attrs['dwNpcID'])!=tid:raise ValueError('Original NPC ID')
            npcs[str(tid)]=dict(id=tid,source_offset=off,bytes=len(raw),sha256=sha(raw),attributes=attrs,raw=raw.hex())
        if mm[START:START+len(prefix)]!=prefix:raise ValueError('Original Assassin table prefix')
        version,count=struct.unpack_from('<HI',mm,START+len(prefix));first=START+len(prefix)+6
        if(version,count)!=(1,1005):raise ValueError('Original Assassin version/count')
        rawrows={}
        for i in range(count):
            off=first+i*310;raw=mm[off:off+310]
            if struct.unpack_from('<H',raw)[0]!=77:raise ValueError('Original Assassin77 field row')
            attrs={f['name']:struct.unpack_from('<f'if f['type']=='float32'else'<i',raw,2+f['offset'])[0]for f in fs}
            if any(type(v)is float and not math.isfinite(v)for v in attrs.values()):raise ValueError('Original Assassin nonfinite')
            key=f'{attrs["iTmplID"]}:{attrs["iLevel"]}'
            if key in base_rows or attrs['nMAX_HP']<=0:raise ValueError('Original Assassin row identity/HP')
            base_rows[key]=dict(template_id=attrs['iTmplID'],level=attrs['iLevel'],attributes=attrs,source_offset=off,raw_sha256=sha(raw));rawrows[key]=raw
        expected=b'\x10QSSplitTableBase\x01\0\0\0\0\0\x07GameObj\x02\0\xf0Data.Table.NpcAttrTmpl.NpcAttrTmplTable_Assassin\0\x04\0\0'
        end=first+count*310
        if mm[end:end+len(expected)]!=expected:raise ValueError('Original Assassin named tail')
        blob=mm[START:end+len(expected)]
        if mm[RETAIL:RETAIL+len(prefix)]!=prefix:raise ValueError('Original Retail table header')
        n=struct.unpack_from('<I',mm,RETAIL+len(prefix)+2)[0];first2=RETAIL+len(prefix)+6;retail_count=0
        for i in range(n):
            raw=mm[first2+i*310:first2+(i+1)*310]
            if struct.unpack_from('<H',raw)[0]!=77:raise ValueError('Original Retail77 row')
            tid,level=struct.unpack_from('<ii',raw,2);key=f'{tid}:{level}'
            if key in rawrows:
                if raw!=rawrows[key]:raise ValueError('Original Assassin/Retail actual row conflict')
                retail_count+=1
        if retail_count!=1005:raise ValueError('Original final Retail coverage')
    filename=f'assassination_templates_Assassin_{START}.bin';(HERE/filename).write_bytes(blob)
    templates=dict(schema='original-assassin-npc-template-levels-v1',fields=fs,rows=base_rows,
        source=dict(file=filename,source_stream_offset=START,bytes=len(blob),sha256=sha(blob),total_rows=count,
            exact_full_name='Data.Table.NpcAttrTmpl.NpcAttrTmplTable_Assassin',retail_byte_identical_rows=retail_count))
    (HERE/'assassination_templates.json').write_text(json.dumps(templates,ensure_ascii=False,indent=2),encoding='utf-8')
    out=dict(schema='original-npc-assassination-source-catalog-v1',tasks=resolved,npcs=npcs,point_sources=sources,
        task_source=doc['sources']['PveAssassinationTable'],
        policy_status='Original ingredients only. NPC composition/level choice, offline publication quota/expiry and direct reward delivery require explicit local policy.',
        targets=sum(len(r['targets'])for r in resolved))
    (HERE/'assassination_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(dict(tasks=len(resolved),targets=out['targets'],npc_definitions=len(npcs),templates=count,
        property_template_ids=sorted({r['attributes'].get('nTmplID')for r in npcs.values()})))

if __name__=='__main__':main()
