"""Explicit approved local contents for twelve unavailable original DROP groups.

This does not select/reroll the original main reward branch or mutate a save.
Caller must persist the independent material ticket with the point before any
retry, and atomically commit the existing shovel/vitality/reward transaction.
"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json

POLICY_ID='offline-original-source-three-material-treasure-v1'
PATH=Path(__file__).resolve().parent/'static/identity/treasure_local_reward_policy.json'
MISSING_DROP_IDS=frozenset((4615,4616,4617,4618,4621,4622,4623,4624,4627,4628,4629,4630))

@lru_cache(maxsize=1)
def policy():
    p=json.loads(PATH.read_text('utf8'))
    if p.get('schema')!='approved-offline-treasure-material-policy-v1'or p.get('policy_id')!=POLICY_ID or p.get('enabled')is not True:
        raise ValueError('Local treasure material policy unavailable')
    if p.get('original_drop_ids_restored')is not False or set(p.get('missing_drop_ids',()))!=MISSING_DROP_IDS:
        raise ValueError('Local treasure policy scope changed')
    if [r['template_id']for r in p['items']]!=[530023,530013,530003]:raise ValueError('Unapproved local treasure products')
    for r in p['items']:
        if any(r.get(k)!=v for k,v in [('weight',1),('amount',1),('binding',2),('acquisition_flags',1)]):
            raise ValueError('Local treasure count/weight/binding changed')
        if r['native'].get('kind')!='normal'or r['native'].get('ext_param_type')!=0:raise ValueError('Treasure material resource unsupported')
        if hashlib.sha256(r['original_record'].encode()).hexdigest()!=r['raw_sha256']:
            raise ValueError('Treasure product original activity source hash')
    return p

def _point_id(value):
    if type(value)is not str or not 1<=len(value)<=160:raise ValueError('Treasure original point identity required')
    return value

def freeze_material_ticket(point_id,server_ticket,*,existing=None):
    """Create one canonical sidecar, or verify an existing one without rerolling.

    server_ticket is exclusively server randbelow(3), never a packet field.
    Store this sidecar with the point, including when a later branch is pending.
    """
    _point_id(point_id)
    if type(server_ticket)is not int or not 0<=server_ticket<3:raise ValueError('Server material randbelow(3) required')
    out=dict(policy_id=POLICY_ID,point_id=point_id,material_ticket=server_ticket)
    if existing is not None and existing!=out:raise ValueError('Frozen treasure material ticket cannot change')
    return out

def resolve_missing_drop(branch,*,frozen,point_id,inherited_bound=False):
    """Return verified explicit local contents, or None for any other branch.

    All three original templates are BIND_GET2. Original acquisition flags1
    bind them even when the consumed shovel was unbound; no forced unbinding.
    """
    if not isinstance(branch,dict)or branch.get('type')!='TREASURE_REWARD_TYPE_DROP'or type(branch.get('id'))is not int or branch['id']not in MISSING_DROP_IDS:
        return None
    if type(inherited_bound)is not bool:raise ValueError('Treasure source binding must be explicit')
    _point_id(point_id)
    if not isinstance(frozen,dict)or set(frozen)!={'policy_id','point_id','material_ticket'}or frozen.get('policy_id')!=POLICY_ID or frozen.get('point_id')!=point_id:
        raise ValueError('Missing same-point frozen treasure material ticket')
    ticket=frozen['material_ticket'];freeze_material_ticket(point_id,ticket,existing=frozen)
    r=policy()['items'][ticket]
    return dict(verified=True,source_id=POLICY_ID,policy_id=POLICY_ID,original_drop_id=branch['id'],
        original_drop_restored=False,point_id=point_id,material_ticket=ticket,
        grants=[dict(template_id=r['template_id'],amount=1,bound=True,flags=1,binding=2)],encounters=[],
        provenance=dict(original_record_sha256=r['raw_sha256'],native_item_name=r['native']['name'],
                        binding_source_sha256=policy()['binding_source']['sha256']))

def metadata():return deepcopy(policy())
