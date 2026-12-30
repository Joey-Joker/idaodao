"""已获双方切磋授权的普通单主击报价；双方均保留真实player身份。

源owner已签发phase与付款，受方owner已投影本次pre_quote防护。
这里只密封该次计算器输入，不授予技能、不修改Entry或持久化资源。
伤害与概率沿现有明确标注的LOCAL离线数值规则。
"""
from dataclasses import dataclass,replace
import hashlib,pickle,copy
from native_dungeon_damage import Combatant,POLICY,catalog_from_profile,quote_attack,_resolve

from native_player_combat_skills import HEGUANG as ROOT,WEIMING,DRIVER,DAOSHENG,check as check_skill
_SEAL=object()


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass(frozen=True)
class CombatPermit:
    seal:object;relation:object;lease:object;skill:int
    caster:object;target:object;event:object;career:object;incoming:object;signature:str;drinking:object=None


def _signature(p):
    return _sha((id(p.relation),id(p.lease),p.relation.token,p.relation.source_snapshot.signature,
        p.relation.target_snapshot.signature,p.skill,p.caster,p.target,p.event,p.career,p.incoming,p.drinking))


def _actors(relation,lease,skill,caster,target,drinking=None):
    from native_player_combat_relation import Relation,Relations
    if type(relation)is not Relation or type(relation.service)is not Relations:
        raise ValueError('真人主击需要真实切磋关系凭据')
    relation.service.validate(relation,lease)
    check_skill(relation.root,skill)
    if lease is not relation.target:
        raise ValueError('真人主击只能由原普通主击指定受方owner报价')
    if(type(caster)is not Combatant or type(target)is not Combatant
       or caster.kind!='player'or target.kind!='player'
       or caster.actor_id!=relation.source.actor or target.actor_id!=relation.target.actor):
        raise ValueError('真人主击双方必须保留关系指定的真实player身份')
    for actor,snapshot in((caster,relation.source_snapshot),(target,relation.target_snapshot)):
        context=snapshot.context;powers=context['powers']
        position=(relation.driver['origin']if relation.root==DRIVER and actor is caster else context['position'])
        if((actor.hp,actor.max_hp)!=tuple(powers[0])
           or(actor.dingli,actor.max_dingli)!=tuple(powers[3])
           or tuple(actor.position)!=tuple(position)or actor.level!=snapshot.profile['level']):
            raise ValueError('真人主击当前HP、定力、位置或等级与关系快照不符')
    if relation.root==DRIVER:
        if(relation.driver is None or relation.driver['skill']!=skill or relation.driver['parent']not in(WEIMING,DAOSHENG)
           or relation.driver['body_position']!=tuple(relation.source_snapshot.context['position'])
           or caster.attack_source_actor!=0):raise ValueError('真人驱影须使用已签发的原影子来源')
    elif caster.attack_source_actor not in(None,caster.actor_id):
        raise ValueError('真人主击首片不允许驱影或其他代理伤害源')
    root=relation.root
    if(root not in caster.learned_skills or caster.branches.get(root)not in(None,root)
       or caster.skill_catalog is None):raise ValueError('真人主击缺少原普通主击单leaf来源')
    expected=catalog_from_profile(relation.source_snapshot.profile)['nodes'][str(skill)]
    actual=caster
    if root==DAOSHENG:
        from native_player_combat_daosheng import validate_drinking
        validate_drinking(drinking,relation,relation.service.registry.clock())
        if caster!=drinking.caster:raise ValueError('道生计算器必须使用本次受限饮血投影')
        actual=drinking.original_caster
        from native_player_combat_daosheng import expected_node
        expected=expected_node(relation.source_snapshot.profile,dict(zhenwu_empowered_daosheng=drinking.empowered))
    elif drinking is not None:raise ValueError('饮血投影只能属于原道生')
    if root in(WEIMING,DRIVER):
        from native_player_combat_weiming import reader
        from native_dungeon_damage import _raw_node
        original=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        parent=relation.driver['parent']if root==DRIVER else WEIMING
        row=copy.deepcopy(original.stage_row(parent,skill))
        if root==DRIVER:
            if parent==WEIMING:row['selection']['distanceMax']=6000
            elif relation.driver['daosheng']['daosheng_empowered']:row['selection']['distanceMax']+=500
        projected=_raw_node(row)
        if projected['has_logic']:projected['functions']=expected['functions']
        expected=projected
    if actual.skill_catalog['nodes'].get(str(skill))!=expected:
        raise ValueError('真人主击原普通主击系数或技能行改变')
    leaves,_=_resolve(skill,caster.skill_catalog,skill,False)
    if tuple(leaf['skill_id']for leaf in leaves)!=(skill,):
        raise ValueError('真人主击仅允许原普通主击唯一主击leaf')


def _modifiers(relation,skill,event,career,incoming):
    from native_player_combat_heguang import phase_identity
    identity=dict(actor=relation.source.actor,target=relation.target.actor,root=relation.root,skill=skill,
        scope=tuple(relation.source_snapshot.context['scope']),flow=relation.flow,
        generation=relation.source_snapshot.generation,
        phase=relation.driver['phase']if relation.root==DRIVER else phase_identity(relation))
    if career is not None:
        from native_career_damage_modifiers import validate_binding
        validate_binding(career,**identity)
    if event is not None:
        from native_skill_event_modifiers import validate_binding
        validate_binding(event,**identity)
    if incoming is not None:
        from native_career_damage_modifiers import IncomingModifiers
        if(type(incoming)is not IncomingModifiers
           or incoming.scope!=tuple(relation.target_snapshot.context['scope'])or incoming.flow!=relation.flow):
            raise ValueError('真人受击修正场景或流水号改变')


def validate_quote(permit,skill,caster,target,*,incoming,event_modifiers,career_modifiers,
                   incoming_modifiers,catalog_data,resolved_spell,aggregate_combo,friendly_actor):
    if type(permit)is not CombatPermit or permit.seal is not _SEAL or permit.signature!=_signature(permit):
        raise ValueError('真人伤害计算需要未篡改的密封凭据')
    if(incoming is not True or aggregate_combo is not False or resolved_spell!=skill
       or catalog_data is not None or friendly_actor is not None
       or skill!=permit.skill or _sha((caster,target,event_modifiers,career_modifiers,incoming_modifiers))
       !=_sha((permit.caster,permit.target,permit.event,permit.career,permit.incoming))):
        raise ValueError('真人伤害计算输入或完整incoming模式改变')
    _actors(permit.relation,permit.lease,skill,caster,target,permit.drinking)
    if permit.drinking is not None and career_modifiers!=permit.drinking.career:
        raise ValueError('道生饮血修正与当前投影不符')
    _modifiers(permit.relation,skill,event_modifiers,career_modifiers,incoming_modifiers)
    return True


def quote(relation,lease,skill,caster,target,*,policy=POLICY,rng=None,now=None,
          event_modifiers=None,career_modifiers=None,incoming_modifiers=None,drinking=None):
    _actors(relation,lease,skill,caster,target,drinking)
    _modifiers(relation,skill,event_modifiers,career_modifiers,incoming_modifiers)
    p=CombatPermit(_SEAL,relation,lease,skill,caster,target,event_modifiers,career_modifiers,incoming_modifiers,'',drinking)
    p=replace(p,signature=_signature(p))
    plan=quote_attack(skill,caster,target,policy=policy,rng=rng,now=now,
        resolved_spell=skill,aggregate_combo=False,incoming=True,player_combat=p,
        event_modifiers=event_modifiers,career_modifiers=career_modifiers,incoming_modifiers=incoming_modifiers)
    plan['notes'].append('LOCAL original-duel ordinary primary hit; real player stats and current HP/dingli')
    return plan
