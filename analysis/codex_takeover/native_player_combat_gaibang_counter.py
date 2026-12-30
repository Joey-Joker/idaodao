"""醉饮格反：原受方提交后，各敌方连接安装击飞，实际成功人数回报原酒招。

LOCAL 采用既有前半圆500cm和0.8秒控制；不产生反伤。
"""
from dataclasses import dataclass
import copy,math
from types import SimpleNamespace

from native_career_counter_owner import guard
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_state import profile_fingerprint
from native_player_combat_relation import Rejected
from native_raid_team import TeamRejected

ROOT=13110001
KEY='gaibang_counter'


def _reaction(actions):
    return [a for a in actions if a['kind']=='sequence_request'
            and a.get('source_root')==ROOT and a.get('branch')=='parry_counter']


def split_actions(calc,actions,facts):
    requested=_reaction(actions)
    if not requested:return actions
    active=guard(calc.owner,calc.entry,facts,state=calc._base_state,at=calc.attack_quote['quoted_at'])
    if (len(requested)!=1 or active is None or active.root!=ROOT or not facts['hit']
        or not facts['counterable'] or (requested[0]['flow'],requested[0]['generation'])!=(active.flow,active.generation)):
        raise ValueError('醉饮真人格反须有已付款饮酒和本次真实来袭')
    calc.player_drinking_guard=active
    return [a for a in actions if a not in requested
            and not(a['kind']=='area_multiplier_request'and a.get('source_root')==ROOT)]


def intent(transition,relation,plan):
    if not _reaction(transition.batch.actions):return None
    active=transition.controller.player_drinking_guard
    if transition.event_id!=relation.request_token or not any(h['hit'] for h in plan['hits']):
        raise ValueError('醉饮格反回执必须对应本次真实命中')
    return dict(event=transition.event_id,flow=active.flow,generation=active.generation,
                profile=active.profile,hit_at=plan['quoted_at'],origin=tuple(transition.controller.position),
                direction=active.cast['request']['caster_direction'],
                radius=500)


@dataclass
class Pulse:
    source:object
    binding:object
    reaction:dict
    until:float
    contacts:dict
    results:dict
    credited:int=0


def register(player,relation,reaction):
    relations=player.manager.relations
    contacts={}
    for other,duel,battlefield in relations.combat_opponents(player.lease):
        try:
            a,b=relations._pair(player.lease,other,battlefield=battlefield is not None)
        except (Rejected,TeamRejected):continue
        origin=reaction['origin'];position=b.physical
        dx=position[0]-origin[0];dy=position[1]-origin[1]
        if (position[3]!=origin[3] or math.dist(position[:3],origin[:3])>reaction['radius']
            or dx*math.cos(reaction['direction'])+dy*math.sin(reaction['direction'])<-1e-9):continue
        contacts[other.token]=(other,b.key(other),duel,battlefield)
    job=player.manager.transfers.jobs[reaction['event']]
    if job.request.target.entry_id!=id(player.entry):raise ValueError('醉饮格反原受方生命周期不符')
    pulse=Pulse(player.lease,job.request.target,copy.deepcopy(reaction),player.entry.clock()+3,contacts,{})
    with relations.registry.lock:relations.gaibang_counters[reaction['event']]=pulse


def _control(player,pulse):
    from native_player_combat_control import (_immune_lease,superarmor,_array_ward,_stage_spec,
                                            _install_layers,BUFF)
    from native_gaibang_mechanics import LOCAL_RULES
    from native_career_state_patch import validate_native_instances
    from native_raid_actor_protocol import build_stop
    e=player.entry;host=player.host;now=e.clock();reaction=pulse.reaction
    sample=host._sample()
    if sample is None:return None
    wire=tuple(sample['position']);physical=tuple(sample['physical_position'])+(wire[3],)
    origin=reaction['origin'];dx=physical[0]-origin[0];dy=physical[1]-origin[1]
    if (physical[3]!=origin[3] or math.dist(physical[:3],origin[:3])>reaction['radius']
        or dx*math.cos(reaction['direction'])+dy*math.sin(reaction['direction'])<-1e-9):return False,()
    scope=(e.actor,host.map_id,host.scene,player.c.instance_id);base=e.fresh_state(scope)
    if (host.store.state.powers[0][0]<=0 or _immune_lease(e,base,scope,now)
        or superarmor(e,base,scope,now) or _array_ward(host,e,scope,physical,now)):return False,()
    state=copy.deepcopy(base);clone=copy.copy(e);packets=[]
    relation=SimpleNamespace(root=ROOT,source=pulse.source,flow=reaction['flow'],
                             target_snapshot=SimpleNamespace(entry_id=id(e)))
    duration=round(LOCAL_RULES['control_seconds']*1000)
    if not _stage_spec(clone,state,packets,relation,scope,now,reaction['event'],
                       ('knockup','knockup',BUFF,duration,':drinking-control')):return False,()
    validate_native_instances(state,e.actor)
    packets.append(build_stop(e.actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.))
    interrupt=_install_layers(e,host,scope,base,state,clone.serial,('knockup',),now,wire)
    if interrupt is not None:e.cancel('player_'+interrupt)
    player.c.fashion_youyu.publish_current()
    return True,tuple(packets)


def _credit(player,pulse):
    from native_career_effects import prepare,validate,install
    e=player.entry;host=player.host;r=pulse.reaction
    successes=[actor for actor,result in pulse.results.items() if result]
    count=len(successes)
    if count<=pulse.credited:return ()
    context=player.c.fashion_youyu.tx.context()
    context.update(now=r['hit_at'],flow=r['flow'],generation=r['generation'],ordinal=1,branch='parry_counter',
                   root=ROOT,target_count=count,is_counterattack=True)
    builder=Builder(e.profile,e.state,context)
    builder.add('hit',target=successes[-1],target_is_player=True,target_is_boss=False,
                hit=True,damage=0,killed=False,event_id=r['event']+':confirmed:'+str(count))
    batch=builder.finish();state=batch.apply_to_state(e.state)
    self_actions=[a for a in batch.actions if a['kind']!='control_request'
                  and a.get('target','self')in('self',e.actor)]
    fx=prepare(e,self_actions,state,dict(context,now=e.clock()),cooldowns=host.cooldowns)
    validate(fx,cooldowns=host.cooldowns)
    install(fx,cooldowns=host.cooldowns)
    pulse.credited=count
    player.c.fashion_youyu.publish_current()
    return fx.packets


def poll(player):
    if player.blocked or player.c.fashion_youyu.blocked:return ()
    relations=player.manager.relations;e=player.entry;now=e.clock();packets=[]
    with relations.registry.lock:pulses=tuple(relations.gaibang_counters.items())
    for event,pulse in pulses:
        reaction=pulse.reaction
        job=player.manager.transfers.jobs.get(event)
        if job is None or not job.target_committed or job.ack is None:continue
        player.manager.transfers._check(job)
        if job.ack.value.get(KEY)!=pulse.reaction:raise ValueError('醉饮格反已提交回执改变')
        if player.lease.token==pulse.source.token:
            if (id(e)!=pulse.binding.entry_id or e.generation!=pulse.reaction['generation']
                or profile_fingerprint(e.profile)!=pulse.reaction['profile']):
                with relations.registry.lock:relations.gaibang_counters.pop(event,None)
                continue
            packets.extend(_credit(player,pulse))
            if now>=pulse.until or len(pulse.results)==len(pulse.contacts):
                with relations.registry.lock:relations.gaibang_counters.pop(event,None)
            continue
        contact=pulse.contacts.get(player.lease.token)
        if contact is None or e.actor in pulse.results or now>=pulse.until:continue
        other,key,duel,battlefield=contact
        try:
            if duel is not None and (relations.members.get(pulse.source.token)!=duel
                                    or relations.members.get(other.token)!=duel):continue
            if battlefield is not None and relations._battlefield(pulse.source,other)!=battlefield:continue
            _,view=relations._pair(pulse.source,other,battlefield=battlefield is not None)
        except (Rejected,TeamRejected):continue
        if view.key(other)!=key:continue
        if player.manager.transfers.bindings.get(pulse.source.token)is not pulse.binding:
            with relations.registry.lock:relations.gaibang_counters.pop(event,None)
            continue
        try:source_snapshot=relations._snapshot(pulse.source)
        except Rejected:continue
        if profile_fingerprint(source_snapshot.profile)!=reaction['profile']:
            with relations.registry.lock:relations.gaibang_counters.pop(event,None)
            continue
        from native_taibai_player_poxue_effects import suppresses_control_output
        if suppresses_control_output(source_snapshot.state,pulse.source.actor,
                                     source_snapshot.context['scope'],now):
            with relations.registry.lock:relations.gaibang_counters.pop(event,None)
            continue
        result=_control(player,pulse)
        if result is not None:
            applied,frames=result
            with relations.registry.lock:pulse.results[e.actor]=applied
            packets.extend(frames)
    return tuple(packets)
