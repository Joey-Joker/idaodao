"""Exact type-1 first-parameter literals from retained candidate AI XML.

Resource collection only: candidate name/template/difficulty is not admission.
"""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent

def build():
    path=HERE.parent/'dungeons/all_dungeons_inventory.json';raw=path.read_bytes();d=json.loads(raw)
    if d['schema']!='all-original-dungeons-inventory' or d['version']!=1:raise ValueError('unsupported inventory')
    ai=[];ids=set()
    for key,row in d['ai'].items():
        for variant in row['definitions']:
            requested=sorted(set(variant['skill_literals']))
            if any(type(s) is not int or not 0<s<2**31 for s in requested):raise ValueError('invalid original skill literal')
            ids.update(requested);ai.append(dict(ai_id=int(key),source=variant['source'],skill_ids=requested))
    selected={b['selected_candidate'] for entry in d['entries'] for b in entry['bosses'] if b.get('selected_candidate')}
    selected_ai={d['npc_candidates'][key]['ai_id'] for key in selected}
    confirmed=sorted({s for a in ai if a['ai_id'] in selected_ai for s in a['skill_ids']})
    cache_path=HERE/'dungeon_npc_skills.json';cache=json.loads(cache_path.read_bytes());got={r['id'] for r in cache['resources']['rows']}
    if not 0<len(ids)<=4096:raise ValueError('explicit all-skill request cap')
    return dict(schema='all-original-dungeon-skill-requests',version=1,read_only=True,
                source=dict(path=str(path.relative_to(HERE.parent)),sha256=hashlib.sha256(raw).hexdigest()),
                scope='Original AI literal candidate superset. Does not select unvalidated NPC/difficulty bindings or execute original AI operations.',
                ai_ids=len(d['ai']),ai_definitions=len(ai),skill_ids=sorted(ids),selected_existing_map_skill_ids=confirmed,
                ai_sources=ai,existing_capture=dict(path=cache_path.name,sha256=hashlib.sha256(cache_path.read_bytes()).hexdigest(),rows=len(got),
                    covered_requested=sorted(ids&got),missing_requested=sorted(ids-got)),
                limits=dict(max_requested=4096,max_declared_closure=6000,max_subskill_depth=8,max_hash_nodes=500000,max_bucket_bytes=8000000))

if __name__=='__main__':
    d=build();path=HERE/'all_skill_requests.json';path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(path),ai_ids=d['ai_ids'],requested=len(d['skill_ids']),covered=len(d['existing_capture']['covered_requested']),missing=len(d['existing_capture']['missing_requested'])),ensure_ascii=False))
