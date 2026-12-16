"""Detached original publisher manifest; merge before WorldNpcs.scene_ready.

Only exact original map assets/points and own NPC/menu bindings. Current native
metadata is verified by the reviewed140026 original25 capture without changes.
"""
import copy,hashlib,json
from pathlib import Path
CORE=Path(__file__).resolve().parent

def merge_world_catalog(existing):
    d=json.loads((CORE/'static/identity/contract_services.json').read_text('utf8'))
    if d.get('schema')!='original-identity-contract-publishers-v1':raise ValueError('contract publisher schema')
    for ref,sha in d['sources'].items():
        if hashlib.sha256((CORE/ref).read_bytes()).hexdigest()!=sha:raise ValueError('contract publisher source changed: '+ref)
    result=copy.deepcopy(existing)
    from identity_native_npc_metadata import verify_definition
    for key,w in d['worlds'].items():
        mid=int(key);manifest,functions=copy.deepcopy(w['manifest']),copy.deepcopy(w['functions'])
        manifest['definitions']={tid:verify_definition(v)for tid,v in manifest['definitions'].items()}
        if mid not in result:result[mid]=(manifest,functions);continue
        old,oldfunc=result[mid];seen={r['instance_id']:r for r in old['npcs']}
        for row in manifest['npcs']:
            previous=seen.get(row['instance_id'])
            if previous and any(previous[k]!=row[k]for k in('template_id','position')):raise ValueError('publisher original point conflicts with existing NPC')
            if not previous:old['npcs'].append(row)
        # An actual native definition already captured has higher authority.
        for tid,definition in manifest['definitions'].items():
            if tid in old['definitions']:old['definitions'][tid]=verify_definition(old['definitions'][tid])
            else:old['definitions'][tid]=definition
        oldfunc['npcs'].update(functions['npcs'])
    return result
