"""妹妹共击与姐姐远端镜像主击共用原付款/RNG，各自保留实际施法者。

LOCAL：普攻共击须父命中且本体存活；化梦沿已付款原脉冲独立枚举妹妹500cm。
原本体 Store 扣血，
攻击方收到已提交回执才给影及双翼回血。共击沿已有原父段数值 1:1。
"""
from dataclasses import dataclass,replace
import copy,math
from native_career_image_owner import _hash
from native_career_mechanic_state import profile_fingerprint

KIND='sister_coattack';_SEAL=object()
POLICY='LOCAL paid original phase;basic coattack waits living parent hit;fusion guard independently selects sister500cm;actual sister caster and receiver HP;ACK-only effects'


@dataclass(frozen=True)
class Source:
    seal:object;service:object;entry:object;phase:object;raw:bytes;selection:object
    caster:object;target:object;entity:dict;revision:int;profile:str;primary:dict;signature:str
    def __deepcopy__(self,memo):return self


def _signature(p):
    from native_career_friendly_damage import _view
    return _hash((id(p.service),id(p.entry),id(p.phase),p.raw.hex(),p.selection.token,
                  _view(p.caster),_view(p.target),p.entity,p.revision,p.profile,p.primary))


def validate_cap(p,skill,caster,target,incoming=False):
    from native_career_image_remote import validate
    if type(p)is not Source or p.seal is not _SEAL or p.signature!=_signature(p):
        raise ValueError('Sealed original remote sister coattack required')
    s=p.service;e=p.entry;row=s.ledger();s._live()
    if(incoming or skill!=p.phase['skill']or caster!=p.caster or target!=p.target
       or caster!=s.defender()or row['entity']!=p.entity or row['revision']!=p.revision or row['pending']
       or profile_fingerprint(e.profile)!=p.profile or e.authorize(p.raw)is not p.phase or p.phase.get('done')
       or caster.kind!='npc'or target.kind!='npc'or caster.enemy is not False or target.enemy is not True):
        raise ValueError('Remote sister coattack source changed before quote')
    validate(p.selection);return 'outgoing'


def quote(phase,row,selection,primary,*,independent_guard=False):
    from native_career_sister_combat import COATTACK,_coefficient
    from native_xueyi_fusion import sync_guard
    from native_career_sister_owner import SisterOwner
    e=phase.controller;owner=phase.owner;issued=phase.issued;guard=sync_guard(e,issued)
    if independent_guard:
        if not guard or primary is not None:raise ValueError('Original paid independent sister guard required')
    elif issued['root']not in COATTACK:return
    if primary is not None and(primary['damage']<=0 or primary['killed']):return
    service=getattr(owner.c,'sister_owner',None)
    if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:return
    ledger=service.ledger();entity=ledger['entity']
    if entity is None or ledger['pending']:return
    cast=owner.casts[(issued['root'],issued['flow'])]
    if not guard and cast['request'].get('selected_target_id')!=selection.actor:return
    if guard and cast.get('remote_image_locks',{}).get(str(selection.actor))!=(selection.key,selection.offer['subject_generation'],tuple(selection.offer['source_scope'])):
        raise ValueError('Sister guard requires original cast mirror lock')
    if guard and(entity['position'][3]!=selection.offer['physical'][3]
                 or math.dist(entity['position'][:3],selection.offer['physical'][:3])>500):return
    if issued['root']==11141026:
        from native_career_sequence import resolve_phase_row
        if resolve_phase_row(e,issued,phase.facts).get('_current_jingang_local_source'):return
        statuses=phase.builder.state.get('career_semantics',{}).get('11',{}).get('statuses',{})
        status=statuses.get(f'jingang:{issued["root"]}:{issued["generation"]}:{issued["flow"]}')
        if status and status['until']>owner.clock():return
    raw=next(r for r,p in e.issued.items()if p is issued)
    if(not cast['charged']or cast['entry_controller']!=id(e)or cast['entry_generation']!=e.generation
       or e.authorize(raw)is not issued or issued['kind']!='default'or issued.get('done')):
        raise ValueError('Actual paid original remote coattack parent required')
    from native_dungeon_damage import Combatant,CombatStats,quote_attack,POLICY as DAMAGE_POLICY
    source=selection.offer;combat=source['combat'];caster=service.defender()
    target=Combatant(source['subject'],'npc',primary['new_hp'][0]if primary is not None else combat['hp'][0],combat['hp'][1],
        dingli=combat['dingli'][0],max_dingli=combat['dingli'][1],level=combat['level'],
        position=tuple(source['physical']),stats=CombatStats(**combat['stats']),hp_floor=combat['hp_floor'],
        broken_dingli_multiplier=combat['broken_dingli_multiplier'])
    from native_career_image_remote import facts as remote_facts
    facts=service.augment(dict(remote_facts(selection,phase.facts),powers=dict(phase.builder.powers),
        sister_attack_proven=True,damage_source_actor=caster.actor_id,damage_source='original-owned-sister',
        sister_parent_root=issued['root'],sister_parent_flow=issued['flow'],sister_parent_generation=issued['generation']))
    from native_career_mechanic_dispatch import Builder
    from native_career_damage_modifiers import bind as bind_math
    builder=Builder(e.profile,copy.deepcopy(phase.builder.state),facts);builder.add('before_damage')
    if guard:
        from native_career_phase_sources import catalog as phase_catalog
        catalog,leaves,_=phase_catalog(e,row);leaf=actual=leaves[0]
    else:_,leaf,actual,_,catalog=_coefficient(e,dict(kind='followup_damage',coefficient_from_root=issued['root'],authorized_leaf=issued['skill']),facts,issued['root'])
    mods=bind_math(builder.modifiers,actor=caster.actor_id,target=target.actor_id,root=issued['root'],skill=actual,
        scope=(caster.actor_id,*phase.scope[1:]),flow=issued['flow'],generation=issued['generation'],phase='actual-owned-sister-derived')
    cap=Source(_SEAL,service,e,issued,raw,selection,caster,target,copy.deepcopy(entity),ledger['revision'],profile_fingerprint(e.profile),copy.deepcopy(primary),'')
    cap=replace(cap,signature=_signature(cap))
    plan=quote_attack(issued['skill'],caster,target,policy=DAMAGE_POLICY,rng=phase.rng,now=owner.clock(),
        catalog_data=catalog,resolved_spell=leaf,aggregate_combo=False,career_modifiers=mods,friendly_actor=cap)
    plan.update(target=selection.actor,actual_remote_sister_coattack=True,sister_actor=caster.actor_id,
        sister_owner=e.actor,sister_generation=entity['generation'],sister_summoned_at=entity['summoned_at'],
        source_career_root=issued['root'],source_policy=POLICY,derived_event=True,trigger_recursive=False)
    if independent_guard:plan['independent_sister_guard']=True
    token='remote-sister:'+cap.signature
    values=e.__dict__.setdefault('_remote_sister_coattack_quotes',{});values[token]=(cap,copy.deepcopy(plan))
    while len(values)>256:values.pop(next(iter(values)))
    if primary is not None:primary['remote_sister_coattack_token']=token
    return dict(plan,remote_sister_coattack_token=token)


def guard_targets(owner,e,issued,context):
    from native_xueyi_fusion import sync_guard
    from native_career_sister_owner import SisterOwner
    if not sync_guard(e,issued):return ()
    service=getattr(owner.c,'sister_owner',None)
    if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:return ()
    row=service.ledger();entity=row['entity']
    if entity is None or row['pending']:return ()
    from native_career_target_registry import bind
    from native_career_image_remote import geometry_targets,RemoteTarget
    return tuple(t for t in geometry_targets(bind(owner,e,context))if type(t)is RemoteTarget
        and t.physical[3]==entity['position'][3]and math.dist(t.physical[:3],entity['position'][:3])<=500)


def guard_pending(phase,row,target,receipt):
    from native_career_image_transfer import Pending,_SEAL as PENDING_SEAL,_signature as pending_signature
    e=phase.controller;owner=phase.owner;issued=phase.issued;selection=target.selection
    plan=quote(phase,row,selection,None,independent_guard=True)
    if plan is None:return None
    source=selection.offer;key='remote-guard:'+_hash((e.actor,owner.c.session_nonce,selection.key,receipt))
    offer=dict(key=key,transfer_kind=KIND,independent_sister_guard=True,
        attacker=e.actor,attacker_scope=phase.scope,attacker_generation=id(e),attacker_profile=profile_fingerprint(e.profile),
        source_lease=source['source_lease'],source_scope=source['source_scope'],source_generation=source['source_generation'],
        image=source['actor'],image_identity=source['identity'],subject=source['subject'],subject_generation=source['subject_generation'],
        subject_identity=source['subject_identity'],combat_revision=source['combat_revision'],source_root=source['source_root'],
        root=issued['root'],skill=row['id'],flow=issued['flow'],generation=issued['generation'],ordinal=issued['ordinal'],
        expected_hp=tuple(plan['expected_hp']),new_hp=tuple(plan['new_hp']),damage=plan['damage'],plan=copy.deepcopy(plan),
        origin=tuple(phase.facts['position']),created=e.clock(),until=min(source['until'],issued['expires']),policy=POLICY)
    raw=next(r for r,p in e.issued.items()if p is issued)
    pending=Pending(PENDING_SEAL,owner,e,issued,raw,selection,row,plan,(),offer,'')
    return replace(pending,signature=pending_signature(pending))


def _source(e,plan):
    token=plan.get('remote_sister_coattack_token')
    value=getattr(e,'_remote_sister_coattack_quotes',{}).get(token)
    if value is None:raise ValueError('Original remote coattack numeric source missing')
    cap,numeric=value
    if cap.seal is not _SEAL or cap.signature!=_signature(cap)or cap.entry is not e:
        raise ValueError('Original remote coattack numeric source changed')
    return cap,numeric


def companions(p):
    if 'remote_sister_coattack_token'not in p.result:return ()
    from native_career_image_transfer import Pending,_SEAL as PENDING_SEAL,_signature as pending_signature
    cap,numeric=_source(p.entry,p.result)
    validate_cap(cap,p.phase['skill'],cap.caster,cap.target)
    if cap.phase is not p.phase or cap.selection.actor!=p.selection.actor or any(
        cap.primary[k]!=p.result[k]for k in('caster','target','expected_hp','new_hp','damage','hits')):
        raise ValueError('Remote coattack no longer matches original primary')
    plan=copy.deepcopy(numeric);plan['remote_sister_coattack_token']=p.result['remote_sister_coattack_token']
    offer=copy.deepcopy(p.offer);offer.update(key=p.offer['key']+':sister',transfer_kind=KIND,
        parent_key=p.offer['key'],parent_plan=copy.deepcopy(p.result),plan=plan,
        expected_hp=plan['expected_hp'],new_hp=plan['new_hp'],damage=plan['damage'],policy=POLICY)
    child=Pending(PENDING_SEAL,p.owner,p.entry,p.phase,p.raw,p.selection,p.row,plan,(),offer,'')
    return(replace(child,signature=pending_signature(child)),)


def available(e,plan):
    if not plan.get('actual_remote_sister_coattack'):return True
    cap,_=_source(e,plan);row=cap.service.ledger();entity=row['entity']
    return bool(entity and not row['pending']and entity['hp'][0]>0
        and(entity['actor'],entity['generation'],entity['summoned_at'])==
            (cap.entity['actor'],cap.entity['generation'],cap.entity['summoned_at']))


def parent_acceptance(row,acks):
    if row.get('transfer_kind')!=KIND:return True
    if row.get('independent_sister_guard'):
        if row['root']!=11141032 or not row['plan'].get('independent_sister_guard'):
            raise ValueError('Independent sister guard must retain original guard source')
        return True
    parent=acks.get(row['parent_key'])
    if parent is None:return None
    if not parent['accepted']:return False
    plan=parent['plan'];original=row['parent_plan']
    if any(plan[k]!=original[k]for k in('caster','target','skill_id','hits')):
        # 混合父攻击可按同代当前HP截断；仍须完全匹配原固定命中结果。
        from native_career_image_area import rebase
        if plan!=rebase(original,plan['expected_hp'],hp_floor=parent.get('hp_floor',0)):
            raise ValueError('Remote coattack parent is not original committed hit')
    return bool(plan['damage']>0 and not plan['killed'])


def receiver_plan(row,*,hp=None,hp_floor=0):
    if row.get('transfer_kind')==KIND:
        from native_career_image_area import rebase
        return rebase(row['plan'],tuple(row['current_hp']if hp is None else hp),hp_floor=hp_floor)
    from native_career_image_periodic import receiver_plan as original
    return original(row,hp=hp,hp_floor=hp_floor)


def outgoing_actor(row):
    plan=row['plan']
    if not plan.get('actual_remote_sister_coattack'):
        from native_career_sister_image import outgoing_actor as original
        return original(row)
    if(row.get('transfer_kind')!=KIND or plan['sister_owner']!=row['attacker']
       or plan['sister_actor']!=plan['caster']or(plan['caster']>>48)&15!=2):
        raise ValueError('Actual independent remote sister coattack actor required')
    return plan['caster']


def settlement_facts(owner,e,issued,context):
    p=getattr(e,'_remote_image_projection',None)
    if p is None or p.offer.get('transfer_kind')!=KIND:return context
    from native_career_image_transfer import _valid,_ack
    _valid(p);ack=_ack(p);cap,numeric=_source(e,p.result)
    if(p.owner is not owner or p.phase is not issued or cap.phase is not issued or ack is None or not ack['accepted']
       or any(numeric[k]!=p.result[k]for k in('caster','target','damage','hits'))):
        raise ValueError('Committed remote sister coattack ACK required')
    row=cap.service.ledger();entity=row['entity'];same=available(e,p.result)
    if entity is not None and not same:raise ValueError('Old coattack cannot grant a replacement sister effects')
    out=cap.service.augment(dict(context,sister_attack_proven=True,damage_source_actor=cap.caster.actor_id,
        remote_sister_coattack_committed=True,
        damage_source='original-owned-sister',sister_parent_root=issued['root'],
        sister_parent_flow=issued['flow'],sister_parent_generation=issued['generation'],
        event_id=f'sister-hit:{issued["root"]}:{issued["flow"]}:{issued["generation"]}:{issued["ordinal"]}:{p.offer["image"]}:{p.offer["subject_generation"]}'))
    if not same:out['sister_retired_after_committed_remote_hit']=True
    return out


def visual(p):
    cap,_=_source(p.entry,p.result)
    from skill_protocol import build_cast_visual_probe
    direction=math.atan2(cap.target.position[1]-cap.caster.position[1],cap.target.position[0]-cap.caster.position[0])
    return build_cast_visual_probe(p.phase['skill'],cap.caster.actor_id,p.phase['flow'],routine=0x101,caster_direction=direction)
