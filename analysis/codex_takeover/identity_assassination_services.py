"""Merge only exact original assassination boards and original function103."""
import copy,hashlib,json
from functools import lru_cache
from pathlib import Path
CORE=Path(__file__).resolve().parent
@lru_cache(maxsize=1)
def _sources():
    d=json.loads((CORE/'static/identity/assassination_services.json').read_text('utf8'))
    if d.get('schema')!='original-npc-assassination-publishers-v1':raise ValueError('assassination board schema')
    for path,sha in d['sources'].items():
        if hashlib.sha256((CORE/path).read_bytes()).hexdigest()!=sha:raise ValueError('assassination board source changed')
    for w in d['worlds'].values():
        f=w['functions']['npcs']['20104578']
        if f['unconditional_roots']!=[2010457800]or f['nodes']['2010457800']['tree']['attributes']['iFunc_type']!='103':
            raise ValueError('assassination board service103 source')
    return d
def broker_template(template_id):return type(template_id)is int and template_id==20104578 and bool(_sources())
def merge_world_catalog(existing):
    result=copy.deepcopy(existing)
    from identity_native_npc_metadata import verify_definition
    for key,w in _sources()['worlds'].items():
        mid=int(key);manifest,functions=copy.deepcopy(w['manifest']),copy.deepcopy(w['functions'])
        manifest['definitions']={tid:verify_definition(v)for tid,v in manifest['definitions'].items()}
        if mid not in result:result[mid]=(manifest,functions);continue
        old,oldfunc=result[mid];seen={r['instance_id']:r for r in old['npcs']}
        for r in manifest['npcs']:
            previous=seen.get(r['instance_id'])
            if previous and any(previous[k]!=r[k]for k in('template_id','position')):raise ValueError('original board point conflict')
            if previous is None:old['npcs'].append(r)
        for tid,d in manifest['definitions'].items():
            if tid in old['definitions']:old['definitions'][tid]=verify_definition(old['definitions'][tid])
            else:old['definitions'][tid]=d
        oldfunc['npcs'].update(functions['npcs'])
    return result
