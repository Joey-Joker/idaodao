"""Bounded static NPC inheritance evidence for original arrest BATTLE targets."""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
data=json.loads((HERE/'contract_catalog.json').read_text('utf8'))
ids={int(v)for r in data['arrest']['ArrestEnemyNPCTable']if r['enPlayType']=='APT_BATTLE'
     for key in('nEnemyBossId','nEnemyId')for v in r.get(key,'').split(';')if v}
rows=[];tables=[]
with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
    pattern=rb'<mNpcProperty\b[^>]*\bdwNpcID="(?:'+b'|'.join(str(i).encode()for i in sorted(ids))+rb')"[^>]*>'
    for m in re.finditer(pattern,mm):
        raw=m[0];text=raw if raw.endswith(b'/>')else raw[:-1]+b'/>'
        attributes=dict(E.fromstring(text).attrib)
        rows.append(dict(id=int(attributes['dwNpcID']),offset=m.start(),sha256=hashlib.sha256(raw).hexdigest(),attributes=attributes))
    for mat in re.finditer(rb'<NewObj\s+ObjName="([^"]*(?:NPCLevel|NPCTmpl|NPCTemplate|NpcTemplate)[^"]*)"[^>]*>',mm,re.I):
        end=mm.find(b'</NewObj>',mat.end(),mat.end()+32*1024*1024)
        if end<0:continue
        raw=mm[mat.start():end+9];name=mat[1].decode();out=HERE/('contract_'+re.sub(r'[^A-Za-z0-9_.-]','_',name)+'_'+str(mat.start())+'.xml')
        out.write_bytes(raw);tables.append(dict(name=name,offset=mat.start(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=out.name))
report=dict(schema='original-arrest-npc-inheritance-audit-v1',source=str(source.relative_to(ROOT)),requested_ids=sorted(ids),
    rows=rows,tables=tables,missing_ids=sorted(ids-{r['id']for r in rows}),
    policy='Original mNpcProperty scalarHP is not a resolved inherited+level-specific HP when nTmplID!=0. No guessed stats authorized.')
(HERE/'contract_npc_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print({'requested':len(ids),'definitions':len(rows),'missing':report['missing_ids'],'templates':tables,
 'inherited':sorted({int(r['attributes'].get('nTmplID','0'))for r in rows})})
