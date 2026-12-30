"""Pure original presentation evidence; no packet/gameplay/native execution.

An exact camera-target/template join is a reference, not proof that the event
is an intro or that its original server trigger has been restored.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
PATH=Path(__file__).resolve().parent/'static/dungeons/intro/original_intro_catalog.json'

@lru_cache(maxsize=1)
def _catalog():
    data=json.loads(PATH.read_text(encoding='utf8'))
    if data.get('schema')!='original-dungeon-intro-resource-catalog' or data.get('version')!=1:raise ValueError('Original presentation catalog required')
    return data
def supported_maps():return frozenset(map(int,_catalog()['maps']))
def content(map_id):
    if type(map_id)is not int or str(map_id) not in _catalog()['maps']:raise ValueError('Unknown original dungeon map')
    return copy.deepcopy(_catalog()['maps'][str(map_id)])
def boss(map_id,boss_id):
    if type(boss_id)is not int:raise ValueError('Integer sequential Boss ID required')
    rows=[b for b in content(map_id)['bosses'] if b['boss_id']==boss_id]
    if len(rows)!=1:raise ValueError('Unknown sequential Boss ID')
    return rows[0]
def original_camera_functions(map_id,boss_id):
    """Only exact original target-point/template references; not spawn timing."""
    row=boss(map_id,boss_id);m=content(map_id)
    keys={(b['source'],b['function_id']) for b in row['camera_bindings']}
    return [f for f in m['functions'] if (f['source'],f['function_id']) in keys]
def quote_original_intro(map_id,boss_id):
    row=boss(map_id,boss_id)
    return dict(map_id=map_id,boss_id=boss_id,template_id=row['template_id'],
        resource_status=row['status'],camera_functions=original_camera_functions(map_id,boss_id),
        original_trigger_restored=False,automatic_execution_allowed=False,
        blockers=['original_server_intro_trigger_unrecovered','original_designer_to_offline_actor_identity_requires_explicit_binding'],
        rule='evidence_only_no_name_or_distance_binding',stat_policy='original_unchanged')
def validate_sources():
    root=Path(__file__).resolve().parent
    for ref,record in _catalog()['sources'].items():
        raw=(root/ref).read_bytes()
        if len(raw)!=record['bytes'] or hashlib.sha256(raw).hexdigest()!=record['sha256']:raise ValueError('Presentation evidence changed: '+ref)
    return True

@lru_cache(maxsize=1)
def _safe_plans():
    data=json.loads((PATH.parent/'safe_presentation_plans.json').read_text(encoding='utf8'))
    if data.get('schema')!='safe-offline-original-presentation-plan' or data.get('version')!=1:raise ValueError('Safe presentation plan required')
    return data
def presentation_plan(map_id,boss_id):
    """Offline spawn timing allowed; original script identities remain exact.

    Returns data only. Native playback,cleanup/input restoration and once-only
    scene/actor ownership checks must be enforced by the calling coordinator.
    """
    row=boss(map_id,boss_id)
    rows=[b for b in _safe_plans()['maps'][str(map_id)]['bosses'] if b['boss_id']==boss_id]
    if len(rows)!=1 or rows[0]['template_id']!=row['template_id']:raise ValueError('Presentation identity mismatch')
    return copy.deepcopy(rows[0])
