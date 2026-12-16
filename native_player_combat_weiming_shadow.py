"""Player-target settlement for the four original Chongying Weiming shadow edges."""
from dataclasses import asdict,dataclass,replace
import math

from native_dungeon_damage import damage_row
from native_player_combat_skills import WEIMING
from native_player_combat_weiming import NATIVE,reader
from native_zhenwu_weiming_coattack import EDGES,Source,owned_stage,coefficient_node
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared,TransferRejected
from native_raid_team import TeamRejected

KEY='weiming-shadow:'
MARK='weiming_shadow_skill'


@dataclass(frozen=True)
class Pending:
    source:Source
    body:object
    owner_request:object
    duel:object
    battlefield:object


def schedule(service,body,request,ack):
    if body.facts.get(NATIVE) is not True or not ack.accepted or ack.value['defeat']:return
    phase=body.phase['career_sequence'];seq=phase.sequence
    step=seq.plan['stages'][phase.ordinal-1]
    edge=EDGES.get(step['wire_skill'])
    if edge is None:return
    grant=service.manager.relations.grants.get(request.payload['relation'])
    if grant is None:return
    skill,delay,_,_=edge
    cap=Source(seq,request.target.actor,request.target.entry_id,skill,
               body.facts['now']+delay/1000,body.phase['expires'])
    key=f'{KEY}{body.generation}:{request.payload["source"]["facts"]["flow"]}:{skill}'
    service.weiming_shadows[key]=Pending(cap,body,request,grant.duel,grant.battlefield)


def _payload(service,key,pending,grant,stage):
    from native_dungeon_damage import player_from_profile
    from native_player_combat_phase import quote_source,rebase_target
    cap=pending.source;e=service.entry
    actor,origin=stage['weiming_shadow'];leaf=pending.body.facts['phase']
    snapshot=grant.source_snapshot;context=snapshot.context
    view=replace(grant,weiming_shadow=(cap.skill,leaf,actor,origin))
    facts=dict(pending.body.facts,position=origin,powers=context['powers'],now=snapshot.observed_at,
               generation=snapshot.generation,event_id=key,last_phase=False,damage_source='shadow',
               damage_source_actor=actor,**{MARK:cap.skill})
    facts=rebase_target(facts,grant.target_snapshot);facts.pop('target_state')
    caster=player_from_profile(snapshot.profile,e.actor,hp=context['powers'][0],dingli=context['powers'][3],position=origin)
    caster=e.modify_combatant(caster,context=facts)
    caster=project_caster(view,caster)
    career=quote_source(snapshot.profile,snapshot.before,facts)
    return view,dict(relation=view.token,source_snapshot=snapshot.signature,
        source=dict(caster=asdict(caster),career=asdict(career),event=None,facts=facts),
        rng=service.host.rng.getstate(),key=key)


def poll(service):
    if not service.weiming_shadows or service.blocked:return
    e=service.entry;now=e.clock()
    for key,p in tuple(service.weiming_shadows.items()):
        if now>=p.source.until or p.source.sequence.scope!=e.scope:
            service.weiming_shadows.pop(key)
    ready=[(key,p) for key,p in service.weiming_shadows.items() if p.source.due<=now+1e-6]
    if not ready:return
    key,p=min(ready,key=lambda row:row[1].source.due);cap=p.source
    try:stage,_=owned_stage(e,cap,e.scope,now)
    except ValueError:
        service.weiming_shadows.pop(key)
        return
    relation=service.manager.relations
    with relation.registry.lock:
        if service.tx.active is not None:return
        service.c.fashion_youyu.publish_current()
        try:
            grant=relation.authorize(service.lease,cap.target,root=WEIMING,flow=p.body.facts['flow'])
        except (Rejected,TeamRejected):
            return
        if ((grant.target.token,grant.target_snapshot.entry_id,grant.duel,grant.battlefield)!=
            (p.owner_request.target.lease_token,cap.target_generation,p.duel,p.battlefield)):
            relation.grants.pop(grant.token)
            service.weiming_shadows.pop(key)
            return
        try:
            grant,payload=_payload(service,key,p,grant,stage)
            relation.grants[grant.token]=grant
            service.tx.submit(key,grant.target,payload,deadline=cap.until)
        except (TransferRejected,Rejected,TeamRejected):
            relation.grants.pop(grant.token,None)


def validate_source(service,relation,request):
    pending=service.weiming_shadows[request.key]
    cap=pending.source;e=service.entry
    parent=service.manager.transfers.jobs[pending.owner_request.token]
    service.manager.transfers._check(parent)
    if(parent.status!='settled' or not parent.target_committed or not parent.ack.accepted
       or parent.request.key!=pending.owner_request.key):
        raise TransferRejected('微明影击缺少已提交本体回执')
    stage,_=owned_stage(e,cap,e.scope,e.clock())
    expected,payload=_payload(service,request.key,pending,relation,stage)
    if (relation.weiming_shadow!=expected.weiming_shadow or request.payload!=payload
        or request.source.entry_id!=id(e) or request.target.lease_token!=pending.owner_request.target.lease_token):
        raise ValueError('微明影击的已付款来源或请求数据改变')


def request_facts(relation,facts):
    if relation.weiming_shadow is None:return None
    skill,leaf,actor,origin=relation.weiming_shadow
    request=relation.service._reservation(relation).request
    if (facts!=request.payload['source']['facts'] or facts[MARK]!=skill or facts['phase']!=leaf
        or facts['damage_source_actor']!=actor or facts['position']!=origin or facts['target']!=relation.target.actor
        or facts['root']!=WEIMING or facts['last_phase'] or not request.key.startswith(KEY)):
        raise ValueError('真人微明影击必须绑定本次受方保留请求')
    return facts


def expected_node(relation):
    skill,leaf,_,origin=relation.weiming_shadow
    edge=next(edge for edge in EDGES.values() if edge[0]==skill)
    snapshot=relation.source_snapshot
    entry=reader(snapshot.profile,relation.source.actor,relation.service.registry.clock)
    distance=math.dist(origin[:3],relation.target_snapshot.context['position'][:3])
    return coefficient_node(entry.stage_row(WEIMING,leaf),edge,edge[2] or max(1,math.ceil(distance)))


def project_caster(relation,caster):
    from native_dungeon_damage import catalog_from_profile
    _,leaf,actor,origin=relation.weiming_shadow
    catalog=catalog_from_profile(relation.source_snapshot.profile)
    catalog['nodes'][str(leaf)]=expected_node(relation)
    return replace(caster,attack_source_actor=actor,position=origin,skill_catalog=catalog,
                   learned_skills=tuple(sorted(set(caster.learned_skills)|{leaf})))


def check_target(entry,relation,state):
    if any(s.context['powers'][0][0]==0 for s in (relation.source_snapshot,relation.target_snapshot)):
        raise TransferRejected('微明影击原本体或选中目标已重伤')
    if (relation.weiming_shadow[0]!=18114101
        and entry.members(state,entry.actor,'ID',161140,entry.clock())):
        raise TransferRejected('微明影击原受方条件阻止命中')


def settle(service,request,ack):
    service.tx.validate_ack(request,ack)
    e=service.entry;world=service.host;pending=service.weiming_shadows[request.key]
    cap=pending.source
    packets=[];effects=None
    if ack.accepted:
        from skill_protocol import build_cast_visual_probe
        from native_dungeon_packets import append_damage_feedback,build_unit_dead,build_unit_powers,with_cooperator_slot
        from native_career_mechanic_dispatch import Builder
        from native_career_effects import prepare
        plan=ack.value['plan'];quotation=ack.value['quotation']
        if (quotation['request']!=request.token or quotation['key']!=request.key
            or plan['caster']!=e.actor or plan['target']!=cap.target
            or plan['original_numeric_leaf']!=cap.skill
            or plan['damage_source_actor']!=request.payload['source']['facts']['damage_source_actor']):
            raise ValueError('真人微明影击的受方回执与原来源不符')
        visual=with_cooperator_slot(build_cast_visual_probe(cap.skill,e.actor,pending.body.facts['flow'],routine=0x101,
            caster_direction=cap.sequence.plan['direction'],target=cap.target),0)
        if plan['damage']:
            visual=append_damage_feedback(visual,[damage_row(cap.target,plan)])
        packets=[visual,build_unit_powers(cap.target,hp=plan['new_hp'],dingli=plan['new_dingli'])]
        if plan['killed']:packets.append(build_unit_dead(cap.target,timestamp=int(world.store.wall_clock())))
        if ack.value['hit']:
            facts=dict(ack.value['target_facts'],now=plan['quoted_at'])
            builder=Builder(e.profile,e.state,facts)
            builder.add('hit',hit=True,damage=plan['damage'],killed=plan['killed'],actual_hit_count=1)
            from native_career_public_combat import impact
            impact(builder.state,facts,plan)
            effects=prepare(e,[a for a in builder.actions if a['kind']=='stat_lease'],builder.state,facts)
            packets.extend(effects.packets)
    def validate():
        if effects is not None:
            from native_career_effects import validate
            validate(effects)
    def install():
        if ack.accepted:
            if effects is not None:
                from native_career_effects import install as install_effects
                install_effects(effects)
            world.rng.setstate(ack.value['after_rng'])
            if ack.value['plan']['duel_defeat']:service.manager.relations.finish(service.lease,'LOCAL_duel_defeat')
        service.manager.relations.grants.pop(request.payload['relation'],None)
        service.weiming_shadows.pop(request.key)
        service.c.fashion_youyu.publish_current()
    return Prepared(None,validate,install,{},tuple(packets),{})

