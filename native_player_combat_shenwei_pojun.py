"""神威融合破军：以实际落点和受方ACK结算真人范围。"""
from dataclasses import dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

ROOT = 15322450
KEY = 'shenwei-pojun-player:'
POLICY = ('LOCAL 龙罡破军：落点周围1000cm同层范围；实际受方命中人数每多1名伤害+10%，最多+50%；'
          '本次实际命中每多1名使破军调息减少1秒，最多5秒；2名命中后背水15秒、无敌无我5秒、'
          '队伍鼓舞10秒；3名及以上背水25秒、无敌无我10秒、队伍鼓舞15秒。')
LOCAL_RULES = dict(landing_radius_cm=1000, damage_each_extra_player=.10,
                   damage_cap=1.50, cooldown_each_extra_player_ms=1000,
                   cooldown_cap_ms=5000, backwater_seconds=(5, 15, 25),
                   immunity_seconds=(0, 5, 10), team_seconds=(0, 10, 15),
                   team_radius_cm=5000, control_seconds=2)


@dataclass(frozen=True)
class Wave:
    phase: dict
    cast: dict
    raw: bytes
    center: tuple
    motion_receipt: str
    motion_payload: str
    targets: tuple
    rng: tuple
    contacts: tuple = ()
    hits: tuple = ()
    feedback: tuple = ()
    applying: bool = False
    finished: bool = False
    payload: dict | None = None


def enabled(entry):
    fusion = entry.profile.get('_fusion', {})
    return (entry.profile.get('_description_semantics_enabled') is True
            and entry.profile['id'] == 2 and ROOT in entry.profile['skills']
            and fusion.get('target') == ROOT and fusion.get('effective_serial'))


def damage_factor(count):
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError('神威破军伤害倍率人数须来自实际受方接触ACK')
    return min(LOCAL_RULES['damage_cap'],
               1 + LOCAL_RULES['damage_each_extra_player'] * (count - 1))


def _inside(center, position):
    return (position[3] == center[3]
            and math.dist(position[:3], center[:3]) <= LOCAL_RULES['landing_radius_cm'])


def _key(flow, generation, actor, contact):
    return f'{KEY}{flow}:{generation}:{actor}' + (':contact' if contact else '')


def _paid(entry, phase):
    owner = entry._career_cast_owner
    service = owner.c.player_combat
    cast = service.host.casts.get((ROOT, phase['flow']))
    if (not enabled(entry) or phase['root'] != ROOT or phase['skill'] != ROOT
            or phase['kind'] != 'default' or phase.get('valid') is not True
            or cast is None or cast.get('charged') is not True
            or cast.get('entry_controller') != id(entry)
            or cast.get('entry_generation') != phase['generation']
            or entry.generation != phase['generation']):
        raise TransferRejected('神威破军真人范围必须绑定当前已付款原阶段')
    return service, cast


def _phase_landing(prepared):
    phase = prepared.phase
    issued = phase.issued
    from native_career_sequence import resolve_phase_row
    row = resolve_phase_row(phase.controller, issued, phase.facts)
    if not row.get('_longgang_landing'):
        return None
    motion = prepared.motion
    from native_career_motion_bridge import Prepared as MotionPrepared
    if type(motion) is not MotionPrepared or motion.phase is not issued:
        raise TransferRejected('神威破军真人范围缺少当前已提交跳跃路径')
    proposal = motion.proposal
    if (not proposal.physical_path or proposal.token not in motion.bridge.service.installed
            or proposal.receipt not in phase.controller.state['status']['career_motion_receipts']):
        raise TransferRejected('神威破军缺少已安装的原地形落点凭据')
    center = tuple(proposal.physical_path[-1])
    return issued, center, motion.raw, proposal.receipt, proposal.payload_sha256



def _visible_targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, duel, sides in relations.combat_opponents(service.lease):
        try:
            relation = relations.authorize(service.lease, peer.actor, root=ROOT,
                                           flow=wave.phase['flow'], requires_selection=False)
        except (Rejected, TeamRejected):
            continue
        relations.grants.pop(relation.token, None)
        context = relation.target_snapshot.context
        if context['powers'][0][0] > 0 and _inside(wave.center, context['position']):
            targets.append((peer.actor, peer, duel, sides))
    return tuple(sorted(targets, key=lambda target: target[0]))


def landed(prepared):
    """Called only after the original landing Store and motion are installed."""
    phase_owner = prepared.phase
    if phase_owner.controller.profile['id'] != 2:
        return ()
    resolved = _phase_landing(prepared)
    if resolved is None:
        return ()
    phase, center, raw, receipt, payload_sha = resolved
    service, cast = _paid(phase_owner.controller, phase)
    current = service.shenwei_pojun
    if current is not None:
        if current.phase is phase:
            return advance(service)
        raise TransferRejected('前一神威破军真人落点队列尚未完成')
    service.c.fashion_youyu.publish_current()
    wave = Wave(phase, cast, bytes(raw), tuple(center), receipt, payload_sha, (),
                service.host.rng.getstate())
    service.shenwei_pojun = replace(wave, targets=_visible_targets(service, wave))
    service.host.emit('player_shenwei_pojun_landing_started', flow=phase['flow'],
                      landing=wave.center, motion_receipt=receipt,
                      target_count=len(service.shenwei_pojun.targets), policy=POLICY)
    return ()


def source_facts(entry, phase, facts):
    if phase is None:
        return facts
    service, cast = _paid(entry, phase)
    wave = service.shenwei_pojun
    if wave is None or wave.phase is not phase or wave.cast is not cast:
        raise ValueError('神威破军真人事实必须绑定本次已付款落点队列')
    count = len(wave.contacts) if wave.applying else 1
    owners = dict(facts['effect_owners'], shenwei_pojun_control='receiver')
    return dict(facts, target_count=count, target_player_count=count,
                player_target_count=count, effect_owners=owners, shenwei_pojun_policy=POLICY,
                shenwei_pojun_center=wave.center,
                shenwei_pojun_motion_receipt=wave.motion_receipt,
                shenwei_pojun_motion_payload=wave.motion_payload,
                shenwei_pojun_stage='apply' if wave.applying else 'contact',
                shenwei_pojun_contact_count=len(wave.contacts) if wave.applying else 0,
                shenwei_pojun_reward=False,
                event_id=facts['event_id']+':'+str(facts['target'])+('apply' if wave.applying else 'contact'))


def validate_target_facts(facts, context):
    center = facts['shenwei_pojun_center']
    if (facts.get('shenwei_pojun_policy') != POLICY or facts['root'] != ROOT
            or facts['phase'] != ROOT
            or type(facts['shenwei_pojun_motion_receipt']) is not str
            or type(facts['shenwei_pojun_motion_payload']) is not str
            or not _inside(center, context['position'])):
        raise TransferRejected('神威破军受方已离开原实际落点范围')


def request_facts(relation, facts):
    probe = facts['shenwei_pojun_stage'] == 'contact'
    count = facts['target_player_count']
    if (relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT
            or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
            or facts['generation'] != relation.source_snapshot.generation
            or tuple(facts['scope']) != tuple(relation.source_snapshot.context['scope'])
            or facts['shenwei_pojun_policy'] != POLICY
            or facts['shenwei_pojun_stage'] != ('contact' if probe else 'apply')
            or facts['effect_owners'].get('shenwei_pojun_control') != 'receiver'
            or type(count) is not int or not 1 <= count <= 10000
            or facts['target_count'] != count or facts['player_target_count'] != count
            or type(facts['shenwei_pojun_contact_count']) is not int
            or not 0 <= facts['shenwei_pojun_contact_count'] <= 10000
            or probe and count != 1):
        raise ValueError('神威破军真人Request技能、落点、范围或人数事实改变')
    validate_target_facts(facts, relation.target_snapshot.context)
    return facts


def validate_request(service, relation, request):
    facts = request.payload['source']['facts']
    probe = request.payload.get('pojun_probe') is True
    token = request.payload.get('pojun_apply')
    request_facts(relation, facts)
    if (request.payload['source']['facts'] != facts
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or request.payload['relation'] != relation.token
            or request.payload['key'] != request.key
            or request.key != _key(relation.flow, facts['generation'], relation.target.actor, probe)
            or probe != (token is None)):
        raise ValueError('神威破军Request身份或阶段改变')
    if token is not None:
        _contact(service.manager.transfers, request, token)
    if service.lease is relation.source:
        wave = service.shenwei_pojun
        if wave is None or not wave.targets:
            raise ValueError('神威破军Request缺少来源当前落点队列')
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        source = service.sources[request.key]
        validate_source(source)
        expected_rng = wave.rng
        if not probe:
            contact = service.manager.transfers.jobs[wave.targets[0][4]]
            service.manager.transfers._check(contact)
            expected_rng = contact.request.payload['rng']
        if (wave.phase is not source.phase or wave.cast is not source.cast
                or wave.targets[0][0] != relation.target.actor
                or wave.applying is probe or wave.payload != request.payload
                or request.deadline != wave.phase['expires']
                or request.payload['source'] != _encode_source(source)
                or request.payload['rng'] != expected_rng
                or not probe and (facts['target_player_count'] != len(wave.contacts)
                                  or token != wave.targets[0][4])):
            raise ValueError('神威破军Request脱离已付款落点或原受方ACK队列')
    return facts


def _contact(manager, request, token):
    contact = manager.jobs[token]
    manager._check(contact)
    prior = contact.request
    if (contact.status != 'settled' or not contact.contact_verified
            or not contact.ack.value['hit'] or prior.source is not request.source
            or prior.target is not request.target or prior.key != request.key + ':contact'
            or prior.payload['rng'] != request.payload['rng']):
        raise ValueError('神威破军伤害必须复用同受方、同RNG的真实命中接触ACK')


def _submit(service, wave, selected):
    from native_player_combat_phase import prepare_source
    from native_player_combat_service import _encode_source
    actor, lease, duel, sides = selected[:4]
    relations = service.manager.relations
    service.c.fashion_youyu.publish_current()
    relation = relations.authorize(service.lease, actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
    key = _key(wave.phase['flow'], wave.phase['generation'], actor, not wave.applying)
    service.relations[actor] = relation
    submitted = False
    try:
        if relation.target is not lease or relation.duel != duel or relation.battlefield != sides:
            raise TransferRejected('神威破军真人交战关系在落点后改变')
        context = service.context(ROOT, wave.phase['flow'], actor)
        if not _inside(wave.center, context['target_position']):
            raise TransferRejected('神威破军真人或来源已离开实际落点范围')
        source = prepare_source(service.host, service.entry, wave.phase, context)
        rng, extra = wave.rng, dict(pojun_probe=True)
        if wave.applying:
            token = selected[4]
            contact = service.manager.transfers.jobs[token]
            service.manager.transfers._check(contact)
            rng, extra = contact.request.payload['rng'], dict(pojun_apply=token)
        payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                       source=_encode_source(source), rng=rng, key=key, **extra)
        service.sources[key] = source
        service.shenwei_pojun = replace(wave, payload=payload)
        service.tx.submit(key, relation.target, payload, deadline=wave.phase['expires'])
        submitted = True
    finally:
        if not submitted:
            service.shenwei_pojun = wave
            service.sources.pop(key, None)
            relations.grants.pop(relation.token, None)


def advance(service):
    wave = service.shenwei_pojun
    if wave is None or service.tx.blocked:
        return ()
    if not wave.targets and not wave.applying and wave.contacts:
        wave = replace(wave, applying=True, targets=wave.contacts, payload=None)
        service.shenwei_pojun = wave
    while wave.targets and service.entry.clock() < wave.phase['expires']:
        selected = wave.targets[0]
        try:
            _submit(service, wave, selected)
        except (Rejected, TeamRejected, TransferRejected) as error:
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return ()
            service.host.emit('player_shenwei_pojun_peer_excluded', flow=wave.phase['flow'],
                              actor=selected[0], reason=str(error), policy=POLICY)
            previous = service.relations.pop(selected[0], None)
            if previous is not None:
                service.manager.relations.grants.pop(previous.token, None)
            wave = replace(wave, targets=wave.targets[1:])
            service.shenwei_pojun = wave
        else:
            return ()
    if wave.targets:
        wave=replace(wave,targets=())
        service.shenwei_pojun=wave
    packets=()
    if not wave.finished:
        state,actions=_reward_state(service,wave,service.entry.state)
        from native_career_effects import prepare as prepare_effects,validate as validate_effects,install as install_effects
        effects=prepare_effects(service.entry,actions,state,dict(scope=service.entry.scope,now=service.entry.clock(),flow=wave.phase['flow']),
                                cooldowns=service.host.cooldowns)
        validate_effects(effects,cooldowns=service.host.cooldowns)
        install_effects(effects,cooldowns=service.host.cooldowns)
        packets=effects.packets
        wave=replace(wave,finished=True)
        service.shenwei_pojun=wave
    service.host.rng.setstate(wave.rng)
    wave.phase['done'] = True
    wave.cast['hit'] = True
    service.shenwei_pojun = None
    service.c.fashion_youyu.publish_current()
    service.host.emit('player_shenwei_pojun_landing_finished', flow=wave.phase['flow'],
                      contact_actors=[row[0] for row in wave.contacts],
                      hit_actors=list(wave.hits), policy=POLICY)
    return packets


def settle(service, request, ack):
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_player_combat_phase import finish_source, validate_result, validate_source
    from native_career_effects import prepare as prepare_effects
    from native_career_effects import validate as validate_effects, install as install_effects
    service.tx.validate_ack(request, ack)
    wave = service.shenwei_pojun
    source = service.sources[request.key]
    if (wave is None or wave.payload != request.payload or not wave.targets
            or request.target.actor != wave.targets[0][0] or wave.phase is not source.phase
            or wave.cast is not source.cast):
        raise ValueError('神威破军真人ACK不属于本次落点队列队首')
    selected, probe = wave.targets[0], not wave.applying
    updated = replace(wave, targets=wave.targets[1:], payload=None)
    packets, result, changes, effects = [], None, {}, None
    cooldowns = ()
    if ack.accepted and probe:
        if ack.value['hit']:
            updated = replace(updated, contacts=(*wave.contacts, (*selected[:4], request.token)))
        updated = replace(updated, rng=ack.value['after_rng'])
    elif ack.accepted:
        plan = ack.value['plan']
        if plan['hits'][0]['hit'] is not True:
            raise ValueError('神威破军受方应用结果改变原接触命中')
        hits = tuple(sorted(set(wave.hits) | {request.target.actor}))
        updated = replace(updated, hits=hits)
        result = finish_source(source, plan, target_facts=ack.value['target_facts'],
                               player_hit_actors=None)
        changes = dict(result.changes)
        cooldowns = tuple(action for action in result.batch.actions if action['kind'] == 'cooldown')
        source_effect_actions = tuple(action for action in result.batch.actions
                                      if action['kind'] in ('control_immunity', 'control_immunity_request'))
        source_effect_actions=(*cooldowns,*source_effect_actions)
        if source_effect_actions:
            effects = prepare_effects(service.entry, source_effect_actions, result.state,
                                      dict(result.facts, now=plan['quoted_at']),
                                      cooldowns=service.host.cooldowns)
            packets.extend(effects.packets)
        if plan['damage'] > 0:
            updated = replace(updated, feedback=(*wave.feedback, damage_row(request.target.actor, plan)))
        packets.append(build_unit_powers(request.target.actor, hp=plan['new_hp'], dingli=plan['new_dingli']))
        if plan['killed']:
            packets.append(build_unit_dead(request.target.actor, timestamp=int(service.host.store.wall_clock())))
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.shenwei_pojun is not wave or wave.payload != request.payload:
            raise ValueError('神威破军ACK安装前队列改变')
        if result is None:
            validate_source(source, stage='settle')
            if effects is not None:
                validate_effects(effects,cooldowns=service.host.cooldowns)
        else:
            validate_result(result)
            if effects is not None:
                validate_effects(effects, cooldowns=service.host.cooldowns)

    def install():
        if result is not None:
            if effects is None:
                service.entry.state = copy.deepcopy(result.state)
            else:
                install_effects(effects, cooldowns=service.host.cooldowns)
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
        service.shenwei_pojun = updated
        service.sources.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and not probe and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        if ack.accepted and not probe:
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)


def control_kind(relation, facts, plan):
    if plan['killed'] or plan['duel_defeat']:
        return None
    return 'suppression'


def allowed(action, *, cast, facts):
    if cast or facts.get('root') != ROOT:
        return False
    if action.get('kind')=='cooldown':
        count=facts['player_target_count']
        reduction=min(LOCAL_RULES['cooldown_cap_ms'],LOCAL_RULES['cooldown_each_extra_player_ms']*(count-1))
        return (count>=2 and action==dict(kind='cooldown',skill=ROOT,delta_ms=-reduction,
                    source_root=ROOT,trigger_root=ROOT))
    if action.get('kind') in ('control_immunity','control_immunity_request'):
        count=facts['player_target_count']
        seconds=LOCAL_RULES['immunity_seconds'][2 if count>=3 else 1] if count>=2 else 0
        return seconds>0 and action==dict(kind='control_immunity',target='self',seconds=seconds,
                                           source_root=ROOT)
    return False


def _reward_state(service,wave,state):
    from native_career_mechanic_dispatch import Builder
    entry=service.entry
    powers=dict(service.c.active[1].bag.effect_handler.powers)
    powers.update(service.host.store.state.powers)
    facts=dict(scope=entry.scope,powers=powers,now=entry.clock(),root=ROOT,phase=ROOT,
        flow=wave.phase['flow'],generation=wave.phase['generation'],
        event_id=f'shenwei-pojun-reward:{wave.phase["flow"]}:{wave.phase["generation"]}',
        shenwei_pojun_reward=True,shenwei_pojun_contact_count=len(wave.hits),
        player_target_count=len(wave.hits),target_player_count=len(wave.hits),
        player_hit_actors=wave.hits,hit=True,damage=0,killed=False,actual_hit_count=len(wave.hits),
        critical=False,blocked=False)
    builder=Builder(entry.profile,state,facts)
    builder.add('hit',**{k:v for k,v in facts.items() if k not in ('scope','powers','now','root','phase','flow','generation','event_id')})
    batch=builder.finish()
    return builder.state,batch.actions
