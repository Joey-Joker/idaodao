"""Pure catalog coverage, not an AI priority or official action scheduler."""
from pathlib import Path
import hashlib,json,sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from native_dungeon_content import content,CONTENT_PATH
from native_dungeon_damage import catalog_from_profile,_resolve,_reach,DamageRejected

MAPS=(10940,10906,10924,10352,10353)

def audit():
    data=catalog_from_profile();extra=HERE/'dungeon_npc_skills.json'
    if extra.exists():data=catalog_from_profile(json.loads(extra.read_text(encoding='utf8')))
    rows=[]
    for mid in MAPS:
        for b in content(mid)['bosses']:
            reports=[]
            for sid in b['skills']:
                node=data['nodes'].get(str(sid));r=dict(skill_id=sid,present=node is not None)
                if node is not None:
                    r['cooldown_ms']=node.get('cooldown',{}).get('length_ms')
                    r['mp_cost']=node.get('cost_mp')
                    try:
                        leaves,notes=_resolve(sid,data,None,True)
                        r.update(damage_leaves=[x['skill_id'] for x in leaves],notes=notes)
                        if leaves:
                            r['minimum_range'],r['maximum_range']=_reach(node,leaves)
                            r['status']='offline_damage_source'
                        else:r['status']='non_damaging_or_unresolved_logic'
                    except DamageRejected as e:r.update(status='rejected',reason=e.code)
                else:r['status']='missing_resource'
                reports.append(r)
            rows.append(dict(map_id=mid,boss_id=b['boss_id'],template_id=b['template_id'],name=b['name'],skills=reports))
    ids={r['skill_id'] for b in rows for r in b['skills']}
    return dict(schema='npc-skill-coverage-audit',version=1,
                boundary='Resource support only. Does not prove AI selection, animation hit timing, buff handling or original damage arithmetic.',
                catalog_nodes=len(data['nodes']),content_sha256=hashlib.sha256(CONTENT_PATH.read_bytes()).hexdigest(),
                extension_present=extra.exists(),extension_sha256=hashlib.sha256(extra.read_bytes()).hexdigest() if extra.exists() else None,
                unique_requested_skills=len(ids),
                missing_ids=sorted(s for s in ids if str(s) not in data['nodes']),bosses=rows)

if __name__=='__main__':
    result=audit();path=HERE/'npc_skill_coverage.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in result.items() if k!='bosses'},ensure_ascii=False))
    for row in result['bosses']:
        buckets={}
        for skill in row['skills']:buckets.setdefault(skill['status'],[]).append(skill['skill_id'])
        print(row['map_id'],row['template_id'],row['name'],json.dumps(buckets,ensure_ascii=False))
