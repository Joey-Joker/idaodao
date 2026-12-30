"""真实妹妹指令攻击已交付队友镜像；NPC来源与本体所属连接保持独立。

只允许原11141037/45已付款DEFAULT。原SisterOwner实体/位置/HP及远端
镜像HP防御快照共同封印，不放宽普通NPC→NPC伤害权限。
"""
from dataclasses import dataclass,replace
import copy,math
from native_career_sister_owner import SisterOwner
from native_career_image_owner import _hash
from native_career_image_remote import from_context,validate as validate_image
from native_career_mechanic_state import profile_fingerprint
from native_dungeon_damage import Combatant,CombatStats

ROOTS=frozenset((11141037,11141045));_SEAL=object()
POLICY='LOCAL actual sister command source against delivered peer mirror;original sister coefficient/HP source;no player caster substitution'


@dataclass(frozen=True)
class Strike:
    seal:object;service:object;entry:object;phase:object;raw:bytes;selection:object
    caster:object;target:object;entity:dict;revision:int;profile:str;signature:str
    def __deepcopy__(self,memo):return self


def _signature(p):
    from native_career_friendly_damage import _view
    return _hash((id(p.service),id(p.entry),id(p.phase),p.raw.hex(),p.selection.token,
        _view(p.caster),_view(p.target),p.entity,p.revision,p.profile))


def source(owner,e,issued,context):
    if issued['root']not in ROOTS or not context.get('remote_image_token'):return None
    service=getattr(owner.c,'sister_owner',None)
    if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:
        raise ValueError('Remote mirror sister command needs actual SisterOwner')
    service._live();row=service.ledger();entity=row['entity']
    pending=getattr(e,'_remote_image_projection',None)
    if pending is not None and pending.result.get('actual_remote_sister'):
        return _committed_source(owner,e,issued,context,pending,service,row)
    if entity is None or row['pending']or entity['hp'][0]<=0:raise ValueError('Actual delivered living sister required')
    raw=next((r for r,p in e.issued.items()if p is issued),None)
    if(raw is None or e.authorize(raw)is not issued or issued.get('done')or issued['generation']!=e.generation
        or issued['kind']!='default'or issued['root']not in e.profile['skills']):raise ValueError('Actual issued sister image DEFAULT required')
    cast=owner.casts.get((issued['root'],issued['flow']))
    if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation:
        raise ValueError('Original paid sister image command required')
    selection=from_context(owner,e,context);validate_image(selection)
    source=selection.offer;combat=source['combat'];caster=service.defender()
    victim=Combatant(source['subject'],'npc',*combat['hp'],dingli=combat['dingli'][0],max_dingli=combat['dingli'][1],
        level=combat['level'],position=tuple(source['physical']),stats=CombatStats(**combat['stats']))
    facts=service.augment(dict(context,root=issued['root'],flow=issued['flow'],generation=issued['generation'],
        sister_attack_proven=True,damage_source_actor=caster.actor_id,damage_source='original-owned-sister',
        sister_parent_root=issued['root'],sister_parent_flow=issued['flow'],sister_parent_generation=issued['generation']))
    cap=Strike(_SEAL,service,e,issued,raw,selection,caster,victim,copy.deepcopy(entity),row['revision'],profile_fingerprint(e.profile),'')
    return service,raw,caster,victim,facts,replace(cap,signature=_signature(cap))


def _committed_source(owner,e,issued,context,pending,service,row):
    from native_career_image_transfer import _valid,_ack
    _valid(pending);ack=_ack(pending)
    found=getattr(e,'_remote_sister_quotes',{}).get((id(issued),pending.offer['image']))
    if found is None:raise ValueError('Committed sister mirror hit lost original numeric capability')
    cap,plan=found
    if(cap.seal is not _SEAL or cap.signature!=_signature(cap)or cap.service is not service or pending.owner is not owner
        or pending.phase is not issued or ack is None or not ack['accepted']
        or plan['caster']!=pending.result['caster']or plan['hits']!=pending.result['hits']):
        raise ValueError('Actual committed remote sister result required')
    entity=row['entity'];same=bool(entity and(entity['actor'],entity['generation'],entity['summoned_at'])==
        (cap.entity['actor'],cap.entity['generation'],cap.entity['summoned_at'])and not row['pending'])
    if entity is not None and not same:raise ValueError('Committed old sister hit cannot grant a new sister effects')
    facts=service.augment(dict(context,root=issued['root'],flow=issued['flow'],generation=issued['generation'],
        sister_attack_proven=True,damage_source_actor=cap.caster.actor_id,damage_source='original-owned-sister',
        sister_parent_root=issued['root'],sister_parent_flow=issued['flow'],sister_parent_generation=issued['generation']))
    if not same:facts['sister_retired_after_committed_remote_hit']=True
    return service,cap.raw,cap.caster,cap.target,facts,cap


def validate_cap(cap,skill,caster,target,incoming=False):
    if type(cap)is not Strike or cap.seal is not _SEAL or cap.signature!=_signature(cap):raise ValueError('Sealed actual sister mirror source required')
    s=cap.service;e=cap.entry;s._live();row=s.ledger()
    if(incoming or skill!=cap.phase['skill']or caster!=cap.caster or target!=cap.target
        or caster!=s.defender()or row['pending']or row['entity']!=cap.entity or row['revision']!=cap.revision
        or profile_fingerprint(e.profile)!=cap.profile or e.authorize(cap.raw)is not cap.phase or cap.phase.get('done')
        or caster.kind!='npc'or target.kind!='npc'or caster.enemy is not False or target.enemy is not True):
        raise ValueError('Sister mirror source entity/position/phase changed')
    validate_image(cap.selection);return 'outgoing'


def quote(p,row):
    result=source(p.owner,p.controller,p.issued,p.facts)
    if result is None:return None
    service,raw,caster,target,facts,cap=result
    from native_career_sister_combat import source_catalog
    catalog,leaves,_=source_catalog(p.controller,row)
    if len(leaves)!=1 or p.actual_leaf!=leaves[0]:raise ValueError('Original sister image coefficient must match issued command')
    import native_career_phase_bridge as bridge
    opts=bridge.quote_arguments(p)
    if opts.get('career_modifiers')is not None:
        opts['career_modifiers']=replace(opts['career_modifiers'],actor=caster.actor_id,target=target.actor_id,
                                        scope=(caster.actor_id,*p.scope[1:]))
    if opts.get('event_modifiers')is not None:
        ev=opts['event_modifiers'];opts['event_modifiers']=replace(ev,identity=replace(ev.identity,actor=caster.actor_id,
                target=target.actor_id,scope=(caster.actor_id,*p.scope[1:])))
    from native_dungeon_damage import quote_attack
    plan=quote_attack(row['id'],caster,target,policy='offline-dungeon-combat-v1',rng=p.rng,now=p.owner.clock(),
        catalog_data=catalog,resolved_spell=leaves[0],aggregate_combo=False,friendly_actor=cap,**opts)
    plan.update(actual_sister_source=True,actual_remote_sister=True,sister_actor=caster.actor_id,
        sister_owner=p.controller.actor,sister_generation=cap.entity['generation'],sister_summoned_at=cap.entity['summoned_at'],
        source_career_root=p.issued['root'],source_policy=POLICY,native_teleport_animation_verified=False)
    ledger=p.controller.__dict__.setdefault('_remote_sister_quotes',{})
    ledger[(id(p.issued),cap.selection.actor)]=(cap,copy.deepcopy(plan))
    while len(ledger)>128:ledger.pop(next(iter(ledger)))
    return plan


def available(e,plan):
    if not plan.get('actual_remote_sister'):return True
    service=getattr(getattr(e,'_career_cast_owner',None),'c',None)
    service=getattr(service,'sister_owner',None)
    if type(service)is not SisterOwner:return False
    row=service.ledger();entity=row['entity']
    return bool(entity is not None and entity['hp'][0]>0 and not row['pending']
        and(entity['actor'],entity['generation'],entity['summoned_at'])==(plan['sister_actor'],plan['sister_generation'],plan['sister_summoned_at']))


def validate_result(e,phase,plan):
    if not plan.get('actual_remote_sister'):return
    found=getattr(e,'_remote_sister_quotes',{}).get((id(phase),plan['target']))
    if found is None:raise ValueError('Actual sister mirror quote is missing')
    cap,quoted=found;validate_cap(cap,phase['skill'],cap.caster,cap.target)
    if any(plan[k]!=quoted[k]for k in('caster','expected_hp','new_hp','damage','hits','sister_generation')):
        raise ValueError('Original sister mirror numeric quote changed')


def outgoing_actor(row):
    plan=row['plan']
    if not plan.get('actual_remote_sister'):return row['attacker']
    if(plan.get('sister_owner')!=row['attacker']or plan.get('source_career_root')not in ROOTS
        or plan.get('sister_actor')!=plan.get('caster')or (plan['caster']>>48)&15!=2):
        raise ValueError('Bound real sister actor source required')
    return plan['caster']


def visual(e,phase,context,raw):
    result=source(e._career_cast_owner,e,phase,context)
    if result is None:return raw
    _,_,caster,target,_,_=result
    from native_dungeon_packets import _cast_layout
    if 31 in _cast_layout(raw)[3]:raise ValueError('Sister source cannot carry player displacement')
    from skill_protocol import build_cast_visual_probe
    routine=int.from_bytes(raw[35+8*raw[32]:37+8*raw[32]],'big')
    return build_cast_visual_probe(phase['skill'],caster.actor_id,phase['flow'],routine=routine,
        caster_direction=math.atan2(target.position[1]-caster.position[1],target.position[0]-caster.position[0]))
