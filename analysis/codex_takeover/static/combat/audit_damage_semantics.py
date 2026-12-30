"""Pure original resources and static enum/function evidence; no game access."""
import hashlib,json,mmap,re,struct,sys
from pathlib import Path
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;BASE=HERE.parents[1];PROJECT=BASE.parents[1]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent))
from skill_damage_sources import damage_source
import current_listen_static as n

def main():
    profiles=json.loads((BASE/'static/careers/career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']
    wudu=profiles['5'];rows={r['id']:r for r in wudu['resources']['rows']}
    ids=set(wudu['main_slots']);todo=list(ids)
    while todo:
        sid=todo.pop()
        for child in rows[sid].get('subSkills',{}).get('values',[]):
            if child not in ids and child in rows:ids.add(child);todo.append(child)
    skill_rows=[]
    for sid in sorted(ids):
        row=rows[sid];out=damage_source(row)
        out.update(selection=row.get('selection'),sub_skills=row.get('subSkills',{}).get('values',[]),
          cd_check_type=row.get('cdCheckType'),cd_length=row.get('cdLength'),cost_mp=row.get('costMP'),
          logic_pointer=row.get('logicFunction'),precast_pointer=row.get('preCastFunction'))
        skill_rows.append(out)
    text=(BASE/'static/npc/original_prestige_table.xml').read_text(encoding='utf-8-sig')
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
    text=text.replace('[NewObj]','NewObj')
    tree=ET.fromstring(text)
    camps=[dict(e.attrib,children=[dict(x.attrib,tag=x.tag) for x in e.iter() if x is not e])
      for e in tree.iter('prestige') if e.get('id') in ('6','9','14')]
    raw=n.EXE_PATH.read_bytes()
    enum_names=sorted(set(s[:-1].decode() for s in re.findall(rb'(?:HIT_|HITTYPE_|HT_|HRT_|HITRESULT_|E_HIT_|HTT_)[A-Z0-9_]{2,70}\x00',raw)))
    contexts=[];source=PROJECT/'analysis/server_build/out/tablebin_decomp.bin'
    with source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        for sid in wudu['main_slots']:
            term=str(sid).encode();start=0;count=0
            while (at:=data.find(term,start))>=0:
                if count<12:contexts.append(dict(skill=sid,offset=at,context=data[max(0,at-160):at+700].decode('utf-8','replace')))
                count+=1;start=at+len(term)
            print(sid,'ascii_contexts',count)
    doc=dict(wudu_skills=skill_rows,camps=camps,enum_candidates=enum_names,source_contexts=contexts)
    (HERE/'damage_semantics_sources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print('wudu',[(r['id'],r['fields'],r['selection']) for r in skill_rows])
    print('camp_ids',[r['id'] for r in camps]);print('hit_enum_candidates',enum_names)

if __name__=='__main__':main()
