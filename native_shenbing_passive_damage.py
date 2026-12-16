"""Pure original drinking-gate projection into the existing offline calculator.

Operation selection/operands are original captured facts. Numerical event
operator semantics below are EXPLICIT local policy,not recovered server code:
CritRatio Add999 adds999 to calculator crit_rate before its existing.8 clamp;
TotalDamage Mul x scales selected raw coefficients by(1+x). Conditional
DoDamage becomes one extra normal defended hit with literal type/factor/flat;
its original LifeDamageParam remains retained/ignored by the shared formula.
No target death,resource charge,packets,Store or ordinary learned permission
is manufactured here. Caller must commit a real accepted-cast quote once.
"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,json,math,pickle
from native_shenbing_passives import (PassiveRejected,resources,original_drinking_quote)
from native_dungeon_damage import (damage_events,Combatant,_raw_node,quote_player_attack,INT32_MAX,
    catalog_from_profile)

POLICY='offline-source-drinking-event-operators-v1'
TYPE={'ROD':2,'HideWeapon':5}

@lru_cache(maxsize=1)
def original_rows():
    # resources first verifies the retained capture's original digest.
    data=resources();ref=next(r for r in data['sources']if r['path'].endswith('_drinking_names.json'))
    return{r['id']:r for r in json.loads((Path(__file__).resolve().parent/ref['path']).read_bytes())['drinking']['rows']}

@dataclass(frozen=True)
class Projection:
    policy:str
    caster:Combatant
    target:Combatant
    root_skill:int
    resolved_skill:int
    gate:dict
    supplemental:tuple
    operations:tuple

def project(progress,caster,target,*,root_skill,resolved_skill=None,target_rage=None,
            target_buff_ids=(),target_buff_groups=(),owned_decorators=(),policy):
    """Fresh ONE-definition projection;never aggregate unselected siblings."""
    if policy!=POLICY:raise PassiveRejected('explicit_drinking_damage_policy_required')
    if not isinstance(caster,Combatant)or not isinstance(target,Combatant)or caster.kind!='player'or target.kind!='npc':
        raise PassiveRejected('drinking_damage_roles')
    if not caster.alive or not caster.hp:raise PassiveRejected('caster_dead')
    if not target.alive or not target.hp:raise PassiveRejected('target_dead')
    if any(n.startswith(POLICY)for n in caster.adapter_notes):raise PassiveRejected('drinking_damage_already_projected')
    skill=root_skill if resolved_skill is None else resolved_skill
    gate=original_drinking_quote(progress,root_skill=root_skill,resolved_skill=resolved_skill,
        learned_skills=caster.learned_skills,target=target.actor_id,target_hp=(target.hp,target.max_hp),
        target_rage=target_rage,target_buff_ids=target_buff_ids,target_buff_groups=target_buff_groups,
        owned_decorators=owned_decorators)
    # 本地原资源目录仅含普通数据；保留所有节点的深隔离，减少Python递归复制。
    data=pickle.loads(pickle.dumps(caster.skill_catalog if caster.skill_catalog is not None else catalog_from_profile(),protocol=5))
    node=data['nodes'].get(str(skill))
    if node is None:node=_raw_node(original_rows()[skill]);data['nodes'][str(skill)]=node
    if not node or node.get('id')!=skill:raise PassiveRejected('drinking_damage_node_unavailable')
    multiplier=1.;crit=0.;operations=[]
    for op in gate['precast_operations']:
        name,args=op['function'],op['arguments']
        if name!='ModifyEventSkill'or len(args)!=5 or args[3:]!=['None','0']:
            raise PassiveRejected('unimplemented_drinking_precast_operation')
        value=float(args[2])
        if not math.isfinite(value):raise PassiveRejected('invalid_drinking_event_value')
        if args[:2]==['CritRatio','Add']:crit+=value
        elif args[:2]==['TotalDamage','Mul']:
            if value<0:raise PassiveRejected('negative_drinking_total_damage_factor')
            multiplier*=1+value
        else:raise PassiveRejected('unimplemented_drinking_event_property')
        operations.append(copy.deepcopy(op))
    fields=node['fields']
    for key in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor'):
        value=fields.get(key,0)*multiplier
        if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<=INT32_MAX:
            raise PassiveRejected('invalid_projected_drinking_coefficient')
        fields[key]=value
    supplement=[]
    for op in gate['logic_operations']:
        name,args=op['function'],op['arguments']
        if(name!='DoDamage'or len(args)!=12 or args[0]not in TYPE or args[3:6]!=['EventSource','EventTarget','Life']
           or args[7:]!=['0']*5):raise PassiveRejected('unimplemented_drinking_logic_operation')
        factor,param=float(args[1]),float(args[6]);flat=int(args[2])
        if not all(math.isfinite(v)and 0<=v<=INT32_MAX for v in(factor,param,flat)):
            raise PassiveRejected('invalid_drinking_logic_damage')
        extra=copy.deepcopy(node)
        extra.update(has_logic=False,functions={},declared_subskills=[])
        extra['fields']=dict(m_eLifeDamageType=TYPE[args[0]],m_nLifeDamageValue=flat,
            m_fLifeDamageFactor=factor,m_fLifeDamageParam=param,m_fGongLiDamageFactor=0.)
        extra['offline_drinking_DoDamage']=copy.deepcopy(op)
        supplement.append(extra);operations.append(copy.deepcopy(op))
    marker=f'{POLICY}:{root_skill}:{skill}'
    projected=replace(caster,skill_catalog=data,learned_skills=tuple(dict.fromkeys((*caster.learned_skills,skill))),
        stats=replace(caster.stats,crit_rate=caster.stats.crit_rate+crit),
        adapter_notes=(*caster.adapter_notes,marker,
            'local CritRatio addition retains shared80percent crit cap; no claim of original force-critical semantics',
            'local TotalDamage Mul=x means coefficient multiplier1+x; original server operator arithmetic unrecovered'))
    return Projection(POLICY,projected,target,root_skill,skill,gate,tuple(supplement),tuple(operations))

def quote(projection,*,rng=None,now=None,event_modifiers=None,career_modifiers=None):
    """Existing calculator for base and selected original conditional hits.

    All supplemental hits share one accepted root,target/range,and RNG stream;
    caller still owns target generation/scene CAS and one resource transaction.
    """
    if type(projection)is not Projection or projection.policy!=POLICY:raise PassiveRejected('drinking_projection_required')
    p=projection;caster=p.caster;target=p.target
    result=quote_player_attack(p.resolved_skill,caster,target,policy='offline-dungeon-combat-v1',
        rng=rng,now=now,aggregate_combo=False,event_modifiers=event_modifiers,career_modifiers=career_modifiers)
    for ordinal,node in enumerate(p.supplemental):
        if result['killed']:break
        after=replace(target,hp=result['new_hp'][0],dingli=result['new_dingli'][0])
        data=pickle.loads(pickle.dumps(caster.skill_catalog,protocol=5));data['nodes'][str(p.resolved_skill)]=copy.deepcopy(node)
        extra=quote_player_attack(p.resolved_skill,replace(caster,skill_catalog=data),after,
            policy='offline-dungeon-combat-v1',rng=rng,now=now,aggregate_combo=False,event_modifiers=event_modifiers,career_modifiers=career_modifiers)
        for hit in extra['hits']:
            hit['original_conditional_DoDamage']=copy.deepcopy(node['offline_drinking_DoDamage'])
            hit['conditional_operation_ordinal']=ordinal
        result['hits'].extend(extra['hits']);result['incoming_damage']=min(INT32_MAX,result['incoming_damage']+extra['incoming_damage'])
        for key in('new_hp','new_dingli','killed'):result[key]=extra[key]
        result['non_damaging']=result['non_damaging']and extra['non_damaging']
        result['notes'].append('original_gate_selected_DoDamage_as_one_extra_offline_hit')
    result['damage']=target.hp-result['new_hp'][0];result['dingli_damage']=target.dingli-result['new_dingli'][0]
    result['dingli_broken']=target.dingli>0 and result['new_dingli'][0]==0
    powers={0:tuple(result['new_hp'])}
    if target.max_dingli:powers[3]=tuple(result['new_dingli'])
    result['feedback']=dict(event37=damage_events(target.actor_id,result['hits']),
        power_sync=dict(actor=target.actor_id,powers=powers),unit_dead_actor=target.actor_id if result['killed']else None)
    result['shenbing_drinking']=dict(policy=POLICY,root=p.root_skill,resolved=p.resolved_skill,
        target=target.actor_id,expected_hp=(target.hp,target.max_hp),operations=copy.deepcopy(p.operations),
        original_server_arithmetic=False,original_operands_retained=True)
    return result
