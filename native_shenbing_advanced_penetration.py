"""Explicit local DF_PENETRATION targeting; no damage/DEF/resource/Store owner.

The original Deco110 proves APPEND penetration on2101001,not its missing server
shape. The human-authorized local replacement is a finite3D ray cylinder from
the caster through a valid selected enemy. Original root reach is retained.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json,math
from native_dungeon_damage import Combatant
from world_mob_combat import (_context,_mob,_int,request_target,MAX_VISIBLE,
    WorldCombatRejected)

POLICY='offline-shenbing-flying-knife-penetration-v1'
DECO=251021110
SKILL=2101001
class PenetrationRejected(WorldCombatRejected):pass

@dataclass(frozen=True)
class PenetrationPolicy:
    name:str=POLICY
    half_width:float=30.
    max_targets:int=8
    def __post_init__(self):
        if self.name!=POLICY:raise PenetrationRejected('unsupported_penetration_policy')
        if type(self.half_width)not in(int,float)or not math.isfinite(self.half_width)or not 0<self.half_width<=1000:raise PenetrationRejected('penetration_half_width')
        if type(self.max_targets)is not int or not 1<=self.max_targets<=255:raise PenetrationRejected('penetration_max_targets')

def load_penetration_policy(path=None):
    path=Path(path)if path else Path(__file__).resolve().parent/'static/shenbing/advanced_effect_policy.json'
    data=json.loads(path.read_text(encoding='utf8'))
    if data.get('schema')!='offline-shenbing-combat-policy-v1'or data.get('version')!=1:raise PenetrationRejected('penetration_policy_file')
    policy=data['penetration']
    if type(policy.get('enabled'))is not bool:raise PenetrationRejected('penetration_policy_enabled')
    if not policy['enabled']:return None
    if policy.get('shape')!='selected_target_finite_3d_ray_cylinder'or policy.get('defense_effect')!='unchanged':raise PenetrationRejected('penetration_policy_shape')
    return PenetrationPolicy(policy['policy'],policy['half_width'],policy['max_targets'])

@lru_cache(maxsize=1)
def original_reach():
    from native_common_skills import material
    row=material()['rows'][SKILL]
    if row['id']!=SKILL or row['group_at8']!=SKILL:raise PenetrationRejected('original_penetration_root')
    s=row['selection'];minimum=s['distanceMin'];maximum=s['distanceMax']
    if type(minimum)is not int or type(maximum)is not int or not 0<=minimum<maximum:raise PenetrationRejected('original_penetration_reach')
    return minimum,maximum

def _position(p):
    if not isinstance(p,(tuple,list))or len(p)!=4 or any(type(v)not in(int,float)or not math.isfinite(v)for v in p[:3]):raise PenetrationRejected('unresolved_physical_position')
    _int(p[3],'layer',0,255)
    return tuple(p)

@dataclass(frozen=True)
class Target:
    actor:int
    generation:int
    expected_position:tuple
    forward:float
    receipt:str

@dataclass(frozen=True)
class PenetrationQuote:
    scope:tuple
    cast_serial:int
    receipt:str
    selected_actor:int
    origin:tuple
    unit_direction:tuple
    original_reach:tuple
    targets:tuple
    excluded:tuple
    policy:PenetrationPolicy
    resources_consumed:bool=False
    def to_selection(self):
        """Detached area-dispatch view. Owner must explicitly recognize policy."""
        return dict(policy=self.policy.name,entry_skill=SKILL,quote_skill=SKILL,
            damage_skill=SKILL,geometry_skill=SKILL,reason=None,
            targets=[dict(actor=t.actor,generation=t.generation,
                expected_position=t.expected_position,receipt=t.receipt)for t in self.targets],
            receipt=self.receipt,cast_serial=self.cast_serial,context=dict(owner=self.scope[0],map_id=self.scope[1],scene=self.scope[2]),
            geometry=dict(shape='selected_target_finite_3d_ray_cylinder',origin=self.origin,
                unit_direction=self.unit_direction,distance_min=self.original_reach[0],
                distance_max=self.original_reach[1],half_width=self.policy.half_width,
                max_targets=self.policy.max_targets,centerpoint_policy=True,
                official_volume_or_los=False,original_server_shape=False,defense_effect='unchanged'),
            resources_consumed=False)

def quote_targets(context,caster,request,mobs,*,accepted_spell,cast_serial,
                  generation_map,deco_ids,policy,receipts=(),target_receipts=(),service_actor_ids=()):
    """Quote a generation-locked target set for ONE already accepted root cast.

    Reject an invalid primary target rather than selecting an unrelated enemy.
    Keep the primary first,then sort pierced enemies by forward distance/RID.
    Caller performs ordinary original damage mitigation per target and a single
    root MP/CD debit. Persist receipts only with that caller's successful CAS.
    """
    if type(policy)is not PenetrationPolicy:raise PenetrationRejected('explicit_penetration_policy_required')
    if not isinstance(deco_ids,(list,tuple,set,frozenset))or any(type(v)is not int for v in deco_ids)or DECO not in deco_ids:raise PenetrationRejected('original_penetration_deco_not_owned')
    ctx=_context(context);_int(cast_serial,'cast_serial',1)
    if accepted_spell!=SKILL or not isinstance(request,Mapping)or request.get('spell_id')!=SKILL:raise PenetrationRejected('penetration_root_not_accepted')
    if not isinstance(caster,Combatant)or caster.actor_id!=ctx['owner']or caster.kind!='player':raise PenetrationRejected('caster_context_mismatch')
    if not caster.alive or caster.hp<=0 or not caster.visible:raise PenetrationRejected('caster_unavailable')
    if SKILL not in caster.learned_skills:raise PenetrationRejected('penetration_root_not_learned')
    cp=_position(caster.position)
    if not isinstance(mobs,Mapping)or len(mobs)>MAX_VISIBLE or not isinstance(generation_map,Mapping):raise PenetrationRejected('invalid_visible_generation_snapshot')
    receipt=f"{ctx['scene']}:{ctx['owner']}:{cast_serial}"
    if receipt in receipts:raise PenetrationRejected('duplicate_cast')
    selected=request_target(request);blocked=set(service_actor_ids);seen=set();valid={};excluded=[]
    for key,row in mobs.items():
        if not isinstance(row,Mapping):raise PenetrationRejected('invalid_mob')
        actor=_int(row.get('actor'),'mob_actor',1)
        if key not in(actor,str(actor))or actor in seen:raise PenetrationRejected('duplicate_or_mismatched_mob_key')
        seen.add(actor)
        generation=generation_map.get(actor,generation_map.get(str(actor)))
        try:
            _int(generation,'cast_generation',1)
            npc=_mob(row,ctx,generation=generation,service_actor_ids=blocked)
            p=_position(npc.position)
            if p[3]!=cp[3]:raise PenetrationRejected('target_other_layer')
            valid[actor]=(npc,p,generation)
        except (WorldCombatRejected,ValueError)as error:
            excluded.append((actor,getattr(error,'code',str(error))))
    if selected not in valid:raise PenetrationRejected('invalid_selected_penetration_target')
    minimum,maximum=original_reach();anchor=valid[selected][1]
    delta=tuple(anchor[i]-cp[i]for i in range(3));length=math.sqrt(sum(v*v for v in delta))
    if not minimum<=length<=maximum or length<=0:raise PenetrationRejected('selected_target_outside_original_reach')
    unit=tuple(v/length for v in delta);candidates=[]
    for actor,(npc,p,generation)in valid.items():
        delta=tuple(p[i]-cp[i]for i in range(3));distance2=sum(v*v for v in delta)
        forward=length if actor==selected else sum(delta[i]*unit[i]for i in range(3))
        if not minimum<=forward<=maximum or distance2>maximum*maximum:continue
        perpendicular2=0. if actor==selected else max(0.,distance2-forward*forward)
        if perpendicular2>policy.half_width**2:continue
        token=f'{receipt}:{actor}:{generation}'
        if token in target_receipts:raise PenetrationRejected('duplicate_penetration_target_generation')
        candidates.append(Target(actor,generation,p,forward,token))
    candidates.sort(key=lambda t:(t.actor!=selected,t.forward,t.actor,t.generation))
    targets=tuple(candidates[:policy.max_targets])
    if not targets or targets[0].actor!=selected:raise PenetrationRejected('selected_target_not_in_ray')
    return PenetrationQuote((ctx['owner'],ctx['map_id'],ctx['scene']),cast_serial,receipt,
        selected,cp,unit,(minimum,maximum),targets,tuple(sorted(excluded)),policy)

def capability(policy):
    enabled=type(policy)is PenetrationPolicy
    return dict(deco_id=DECO,root=SKILL,original_client_callback=False,
        original_server_shape_recovered=False,local_targeting_executable=enabled,
        policy=policy.name if enabled else None,defense_effect='unchanged',
        resources_owner='accepted root exactly once; caller',
        damage_owner='ordinary original leaf and mitigation per target; caller')
