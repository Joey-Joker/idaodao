"""One actual owned phase's career arithmetic before HP/dingli truncation.

This module grants no cast, target or phase. The authenticated combat owner
binds a proposal, then validates it against its issued token before quoting.
The shared calculator also checks actor/target/leaf identity. No I/O or RNG.
"""
from dataclasses import dataclass,replace
import math

POLICY='offline-description-bound-damage-modifiers-v1'


@dataclass(frozen=True)
class IncomingModifiers:
    attacker:int
    defender:int
    skill:int
    scope:tuple
    flow:int
    generation:int
    block_chance_override:float|None=None
    hit_chance_override:float|None=None


def bind_incoming(values,*,attacker,defender,skill,scope,flow,generation):
    if(type(values)is not dict or not values or not set(values)<={'block_chance_override','hit_chance_override'}
       or any(type(v)is not int or v<=0 for v in(attacker,defender,skill,generation))
       or attacker==defender or type(scope)is not tuple or len(scope)!=4 or scope[0]!=defender
       or type(flow)is not int or not 0<=flow<65536):raise ValueError('Owned incoming modifier identity required')
    return IncomingModifiers(attacker,defender,skill,scope,flow,generation,
        *(_number(values[key],'incoming '+key,0,1)if key in values else None
          for key in ('block_chance_override','hit_chance_override')))


def validate_incoming_quote(value,skill,caster,target):
    if type(value)is not IncomingModifiers:raise ValueError('Typed incoming modifiers required')
    rebuilt=bind_incoming({key:getattr(value,key)for key in ('block_chance_override','hit_chance_override')
        if getattr(value,key)is not None},attacker=value.attacker,
        defender=value.defender,skill=value.skill,scope=value.scope,flow=value.flow,generation=value.generation)
    if rebuilt!=value or(value.attacker,value.defender,value.skill)!=(caster.actor_id,target.actor_id,skill):
        raise ValueError('Incoming modifier quote identity changed')
    return value


def _number(value,name,minimum,maximum):
    if type(value)not in(int,float)or not math.isfinite(value)or not minimum<=value<=maximum:
        raise ValueError('Invalid career '+name)
    return float(value)


@dataclass(frozen=True)
class PhaseModifiers:
    actor:int
    target:int
    root:int
    skill:int
    scope:tuple
    flow:int
    generation:int
    phase:str
    damage_factor:float=1.
    crit_add:float=0.
    force_crit:bool=False
    dingli_factor:float=1.
    raw_add:float=0.
    crit_damage_add:float=0.
    hit_add:float=0.
    unblockable:bool=False
    crit_override:object=None
    external_attack_factor:float=1.
    internal_attack_factor:float=1.
    internal_attack_add:float=0.
    hp_damage_factor:float=1.
    crit_rate_add:float=0.
    policy:str=POLICY


def bind(values,*,actor,target,root,skill,scope,flow,generation,phase):
    if (not isinstance(values,dict)or type(actor)is not int or actor<=0
        or type(target)is not int or target<=0 or actor==target
        or type(root)is not int or root<=0 or type(skill)is not int or skill<=0
        or not isinstance(scope,tuple)or len(scope)!=4 or scope[0]!=actor
        or type(flow)is not int or not 0<=flow<65536
        or type(generation)is not int or generation<0 or type(phase)is not str or not phase):
        raise ValueError('Career damage phase binding unavailable')
    force=values.get('force_crit',False)
    if type(force)not in(bool,int)or force not in(False,True,0,1):raise ValueError('Invalid career force critical')
    unblockable=values.get('unblockable',False)
    if type(unblockable)not in(bool,int)or unblockable not in(False,True,0,1):raise ValueError('Invalid career unblockable')
    dingli=[values[k]for k in('dingli_multiplier','dingli_damage_multiplier','determination_multiplier')if k in values]
    if len(dingli)>1:raise ValueError('Ambiguous career dingli modifier aliases')
    override=values.get('crit_chance')
    if override is not None:override=_number(override,'critical override',0,1)
    return PhaseModifiers(actor,target,root,skill,scope,flow,generation,phase,
        _number(values.get('damage_multiplier',1),'damage factor',0,1000),
        _number(values.get('crit_add',0),'critical addition',-1,10),bool(force),
        _number(dingli[0]if dingli else 1,'dingli factor',0,1000),
        _number(values.get('damage_flat_add',0),'raw addition',-2**31,2**31-1),
        _number(values.get('crit_damage_add',0),'critical damage addition',-5,100),
        _number(values.get('hit_add',0),'hit addition',-1,10),bool(unblockable),override,
        _number(values.get('external_attack_multiplier',1),'external attack factor',0,1000),
        _number(values.get('internal_attack_multiplier',1),'internal attack factor',0,1000),
        _number(values.get('internal_attack_add',0),'internal attack addition',-2**31,2**31-1),
        _number(values.get('hp_damage_multiplier',1),'HP damage factor',0,1000),
        _number(values.get('crit_rate_add',0),'critical rate addition',0,1))


def validate_binding(modifiers,**identity):
    if type(modifiers)is not PhaseModifiers or modifiers.policy!=POLICY:raise ValueError('Career phase modifiers required')
    # Reconstruct all numeric guards, including manually replaced dataclasses.
    validated=bind(dict(damage_multiplier=modifiers.damage_factor,crit_add=modifiers.crit_add,
        force_crit=modifiers.force_crit,dingli_multiplier=modifiers.dingli_factor,
        damage_flat_add=modifiers.raw_add,crit_damage_add=modifiers.crit_damage_add,
        hit_add=modifiers.hit_add,unblockable=modifiers.unblockable,crit_chance=modifiers.crit_override,
        external_attack_multiplier=modifiers.external_attack_factor,
        internal_attack_multiplier=modifiers.internal_attack_factor,
        internal_attack_add=modifiers.internal_attack_add,hp_damage_multiplier=modifiers.hp_damage_factor,
        crit_rate_add=modifiers.crit_rate_add),
        actor=modifiers.actor,target=modifiers.target,
        root=modifiers.root,skill=modifiers.skill,scope=modifiers.scope,flow=modifiers.flow,
        generation=modifiers.generation,phase=modifiers.phase)
    if validated!=modifiers:raise ValueError('Career phase modifier bounds changed')
    if any(getattr(modifiers,key)!=value for key,value in identity.items()):raise ValueError('Career phase token changed')
    return modifiers


def validate_quote(modifiers,skill,caster,target,leaf_ids):
    validate_binding(modifiers,actor=caster.actor_id,target=target.actor_id)
    if skill not in(modifiers.root,modifiers.skill)or tuple(leaf_ids)!=(modifiers.skill,):
        raise ValueError('Career modifiers require exact actual single leaf')


def critical_chance(baseline,modifiers):
    value=_number(baseline,'baseline critical chance',0,1)
    value=modifiers.crit_override if modifiers.crit_override is not None else value
    return 1. if modifiers.force_crit else min(1.,max(0.,value+modifiers.crit_add))


def damage_amount(amount,modifiers):
    return _number(amount,'unrounded damage',0,1e30)*modifiers.damage_factor


def caster_stats(stats,modifiers):
    fields={}
    # CritRate changes the caster before tenacity and the normal chance cap.
    if modifiers.crit_rate_add:fields['crit_rate']=stats.crit_rate+modifiers.crit_rate_add
    for name,factor in(('external_attack',modifiers.external_attack_factor),('internal_attack',modifiers.internal_attack_factor)):
        addition=modifiers.internal_attack_add if name=='internal_attack'else 0
        fields[name]=tuple(max(0,min(2**31-1,value*factor+addition))for value in getattr(stats,name))
    return replace(stats,**fields)
