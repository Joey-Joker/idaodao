"""化龙破军真人八刀：原选区、已付款阶段与逐刀接触回执。"""
from dataclasses import dataclass, replace
import math

from native_dungeon_damage import damage_row
from native_conglong_fusion import POJUN as ROOT, POLICY as FUSION_POLICY, selected
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

LEAF = 11132007
OPENING = 11132006
KEY = 'hualong-player:'
POLICY = 'LOCAL paid Hualong Pojun eight blades; original rectangle and actual player contacts v1'


def geometry(row):
    from native_career_area_owner import geometry as original_geometry
    shape = original_geometry(row)
    if (shape['shape'], shape['method'], shape['modelType'], shape['range'], shape['scalar_max'],
            shape['width'], shape['height'], shape['distanceOffset']) != (
                'rectangle', 2, 4, 750, 750, 700, 300, -50):
        raise ValueError('化龙破军必须保留原750距离、700宽、300高差及-50偏移')
    return shape


def contains(shape, origin, position, direction):
    from native_all_dungeon_attacks import inside_npc_shape
    return (position[3] == origin[3]
            and shape['distanceMin'] <= math.dist(origin[:3], position[:3]) <= shape['scalar_max']
            and inside_npc_shape(shape, origin, position, direction))


def damage_factor(player_count):
    if type(player_count) is not int or player_count < 1:
        raise ValueError('化龙破军增伤人数必须是正整数')
    return 1. + min(.5, .1 * (player_count - 1))


def phase_row(entry, phase, context, *, settling=False):
    from native_career_sequence import resolve_phase_row
    row = resolve_phase_row(entry, phase, context)
    source = phase.get('career_sequence')
    if (selected(entry.profile) != ROOT or phase['root'] != ROOT or phase['skill'] != LEAF
            or type(phase['ordinal']) is not int or not 2 <= phase['ordinal'] <= 9
            or phase['last'] != (phase['ordinal'] == 9) or source is None
            or row.get('_hualong_fusion') != dict(policy=FUSION_POLICY, blade=phase['ordinal'] - 1)):
        raise ValueError('化龙真人伤害必须绑定本次已付款的原八刀阶段')
    plan = source.sequence.plan
    if (len(plan['stages']) != 9 or plan['stages'][0]['skill'] != OPENING
            or any(stage['skill'] != LEAF for stage in plan['stages'][1:])
            or not settling and entry.clock() >= plan['_hualong_fusion']['until']):
        raise ValueError('化龙真人阶段已越过原八刀预算或三秒期限')
    geometry(row)
    return row


def expected_node(profile, actor, clock, skill, facts):
    if (selected(profile) != ROOT or facts.get('hualong_policy') != POLICY
            or facts['root'] != ROOT or facts['phase'] != skill or skill != LEAF
            or type(facts['ordinal']) is not int or not 2 <= facts['ordinal'] <= 9):
        raise ValueError('化龙真人目录必须来自原破军签名阶段')
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry = reader(profile, actor, clock)
    row = entry.stage_row(ROOT, LEAF)
    if geometry(row) != facts['hualong_geometry']:
        raise ValueError('化龙真人伤害目录原选区改变')
    return catalog(entry, row)[0]['nodes'][str(skill)]


@dataclass(frozen=True)
class Wave:
    phase: dict
    cast: dict
    raw: bytes
    origin: tuple
    direction: float
    shape: dict
    targets: tuple
    rng: tuple
    contacts: tuple = ()
    hits: tuple = ()
    feedback: tuple = ()
    source_hit: tuple | None = None
    applying: bool = False
    payload: dict | None = None


def _key(flow, generation, ordinal, actor, contact):
    return f'{KEY}{flow}:{generation}:{ordinal}:{actor}' + (':contact' if contact else '')


def source_facts(service, phase, facts):
    if phase is None:
        return facts
    row = phase_row(service.entry, phase, facts, settling=True)
    wave = service.hualong_area
    if wave is None or wave.phase is not phase:
        raise ValueError('化龙真人事实缺少本刀范围队列')
    count = len(wave.contacts) if wave.applying else 1
    return dict(facts, target_count=count, target_player_count=count, player_target_count=count,
                last_phase=phase['last'], hualong_policy=POLICY,
                hualong_geometry=geometry(row), hualong_origin=wave.origin,
                hualong_direction=wave.direction, hualong_stage='apply' if wave.applying else 'contact')


def validate_target_facts(facts, context):
    if (facts.get('hualong_policy') != POLICY or facts['root'] != ROOT or facts['phase'] != LEAF
            or type(facts['ordinal']) is not int or not 2 <= facts['ordinal'] <= 9
            or tuple(facts['position']) != tuple(facts['hualong_origin'])
            or type(facts['hualong_direction']) not in (int, float)
            or not math.isfinite(facts['hualong_direction'])
            or not contains(facts['hualong_geometry'], facts['hualong_origin'],
                            context['position'], facts['hualong_direction'])):
        raise TransferRejected('化龙受方不在本刀原前方矩形与三维射程交集')


def finish_builder(builder, phase):
    if phase['ordinal'] != 9:
        return
    builder.state['career_semantics']['10']['statuses'].pop('hualong_channel', None)
    from native_career_sequence_immunity import end
    end(builder.state['status'].get('career_effect_leases', {}),
        dict(source_root=ROOT), tuple(builder.context['scope']))


def _visible_targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, duel, sides in relations.combat_opponents(service.lease):
        try:
            grant = relations.authorize(service.lease, peer.actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
        except (Rejected, TeamRejected):
            continue
        relations.grants.pop(grant.token)
        context = grant.target_snapshot.context
        if context['powers'][0][0] > 0 and contains(wave.shape, wave.origin, context['position'], wave.direction):
            targets.append((peer.actor, peer, duel, sides))
    return tuple(targets)


def begin(service, packet, phase, cast, relation, context):
    if service.hualong_area is not None:
        raise TransferRejected('前一化龙真人刀尚未完成结算')
    row = phase_row(service.entry, phase, context)
    if phase['ordinal'] != cast.get('player_hualong_completed', 1) + 1:
        raise ValueError('化龙真人八刀须按原ACK逐刀推进')
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('化龙原施放方向不可用')
    phase['expires'] = min(phase['expires'], phase['career_sequence'].sequence.plan['_hualong_fusion']['until'])
    wave = Wave(phase, cast, bytes(packet), tuple(context['position']), direction, geometry(row),
                (), service.host.rng.getstate())
    service.manager.relations.grants.pop(relation.token, None)
    service.hualong_area = replace(wave, targets=_visible_targets(service, wave))
    return list(advance(service))


def validate_request(service, relation, request):
    facts = request.payload['source']['facts']
    probe = request.payload.get('pojun_probe') is True
    contact_token = request.payload.get('pojun_apply')
    count = facts['target_player_count']
    if (relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != LEAF
            or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
            or facts['scope'] != tuple(relation.source_snapshot.context['scope'])
            or facts['generation'] != relation.source_snapshot.generation
            or type(facts['ordinal']) is not int or not 2 <= facts['ordinal'] <= 9
            or type(facts['last_phase']) is not bool or facts['last_phase'] != (facts['ordinal'] == 9)
            or selected(relation.source_snapshot.profile) != ROOT
            or request.key != _key(relation.flow, facts['generation'], facts['ordinal'], relation.target.actor, probe)
            or facts['hualong_stage'] != ('contact' if probe else 'apply')
            or type(count) is not int or count < 1
            or type(facts['target_count']) is not int or count != facts['target_count']
            or type(facts['player_target_count']) is not int or count != facts['player_target_count']
            or probe != (contact_token is None)
            or probe and count != 1):
        raise ValueError('化龙真人请求的技能、阶段、目标或人数事实改变')
    validate_target_facts(facts, relation.target_snapshot.context)
    if contact_token is not None:
        original = service.manager.transfers.jobs[contact_token]
        service.manager.transfers._check(original)
        contact = original.request
        if (original.status != 'settled' or not original.contact_verified or not original.ack.value['hit']
                or contact.source is not request.source or contact.target is not request.target
                or contact.key != request.key + ':contact' or contact.payload['rng'] != request.payload['rng']):
            raise ValueError('化龙伤害必须沿用同刀同受方的原命中接触')
    if service.lease is relation.source:
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        wave = service.hualong_area
        if wave is None or not wave.targets:
            raise ValueError('化龙请求缺少源方当前刀队列')
        source = service.sources[request.key]
        validate_source(source)
        rng = (wave.rng if probe else
               service.manager.transfers.jobs[wave.targets[0][4]].request.payload['rng'])
        if (wave.phase is not source.phase or wave.phase['ordinal'] != facts['ordinal']
                or wave.applying is probe or wave.payload != request.payload
                or request.deadline != wave.phase['expires']
                or request.payload['source'] != _encode_source(source)
                or request.payload['source_snapshot'] != relation.source_snapshot.signature
                or request.payload['rng'] != rng
                or not probe and (count != len(wave.contacts) or contact_token != wave.targets[0][4])):
            raise ValueError('化龙请求脱离本刀原队列或命中结果')


def _submit(service, wave, selected):
    from native_player_combat_phase import prepare_source
    from native_player_combat_service import _encode_source
    actor, lease, duel, sides = selected[:4]
    relations = service.manager.relations
    service.c.fashion_youyu.publish_current()
    relation = relations.authorize(service.lease, actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
    key = _key(wave.phase['flow'], wave.phase['generation'], wave.phase['ordinal'], actor, not wave.applying)
    service.relations[actor] = relation
    submitted = False
    try:
        if relation.target is not lease or relation.duel != duel or relation.battlefield != sides:
            raise TransferRejected('化龙真人受方交战关系已改变')
        context = service.context(ROOT, wave.phase['flow'], actor)
        if tuple(context['position']) != wave.origin or not contains(wave.shape, wave.origin, context['target_position'], wave.direction):
            raise TransferRejected('化龙施放姿态或本刀目标范围已改变')
        source = prepare_source(service.host, service.entry, wave.phase, context)
        rng = wave.rng
        extra = dict(pojun_probe=True)
        if wave.applying:
            contact = service.manager.transfers.jobs[selected[4]]
            service.manager.transfers._check(contact)
            rng = contact.request.payload['rng']
            extra = dict(pojun_apply=selected[4])
        payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                       source=_encode_source(source), rng=rng, key=key, **extra)
        service.sources[key] = source
        service.hualong_area = replace(wave, payload=payload)
        service.tx.submit(key, relation.target, payload, deadline=wave.phase['expires'])
        submitted = True
    finally:
        if not submitted:
            service.hualong_area = wave
            service.sources.pop(key, None)
            relations.grants.pop(relation.token, None)


def advance(service):
    wave = service.hualong_area
    if wave is None or service.tx.blocked:
        return ()
    if not wave.targets and not wave.applying and wave.contacts:
        wave = replace(wave, applying=True, targets=wave.contacts, payload=None)
        service.hualong_area = wave
    while wave.targets and service.entry.clock() < wave.phase['expires']:
        try:
            _submit(service, wave, wave.targets[0])
        except (Rejected, TeamRejected, TransferRejected) as error:
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return ()
            service.host.emit('player_hualong_peer_excluded', flow=wave.phase['flow'],
                              ordinal=wave.phase['ordinal'], reason=str(error))
            previous = service.relations.pop(wave.targets[0][0], None)
            if previous is not None:
                service.manager.relations.grants.pop(previous.token, None)
            wave = replace(wave, targets=wave.targets[1:])
            service.hualong_area = wave
        else:
            return ()
    from native_dungeon_packets import append_damage_feedback
    service.host.rng.setstate(wave.rng)
    wave.phase['done'] = True
    wave.cast['player_hualong_completed'] = wave.phase['ordinal']
    expired = service.entry.clock() >= wave.phase['expires']
    wave.cast['hit'] = wave.phase['last'] or expired
    service.hualong_area = None
    if wave.phase['last'] or expired:
        from native_conglong_fusion import outgoing
        outgoing(service.entry, service.entry.state)
    if expired:
        service.entry.cancel('player_hualong_expired')
    return (append_damage_feedback(wave.raw, wave.feedback) if wave.feedback else wave.raw,)


def settle(service, request, ack):
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_player_combat_phase import finish_source, validate_result, validate_source
    service.tx.validate_ack(request, ack)
    wave = service.hualong_area
    if (wave is None or wave.payload != request.payload or not wave.targets
            or request.target.actor != wave.targets[0][0]
            or wave.phase is not service.sources[request.key].phase):
        raise ValueError('化龙真人回执不属于本刀当前队首')
    selected = wave.targets[0]
    probe = not wave.applying
    updated = replace(wave, targets=wave.targets[1:], payload=None)
    packets = []
    result = None
    changes = {}
    if ack.accepted and probe:
        if ack.value['hit']:
            updated = replace(updated, contacts=(*wave.contacts, (*selected[:4], request.token)))
        updated = replace(updated, rng=ack.value['after_rng'])
    elif ack.accepted:
        plan = ack.value['plan']
        if plan['hits'][0]['hit'] is not True:
            raise ValueError('化龙伤害改变同刀已确认命中结果')
        updated = replace(updated, hits=(*wave.hits, request.target.actor))
        if plan['damage'] > 0:
            updated = replace(updated, source_hit=wave.source_hit or
                              (service.sources[request.key], plan, ack.value['target_facts']),
                              feedback=(*wave.feedback, damage_row(request.target.actor, plan)))
        packets.append(build_unit_powers(request.target.actor, hp=plan['new_hp'], dingli=plan['new_dingli']))
        if plan['killed']:
            packets.append(build_unit_dead(request.target.actor, timestamp=int(service.host.store.wall_clock())))
    if wave.applying and not updated.targets and updated.source_hit is not None:
        source, plan, facts = updated.source_hit
        result = finish_source(source, plan, target_facts=facts, player_hit_actors=tuple(updated.hits))
        changes = dict(result.changes)
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.hualong_area is not wave or wave.payload != request.payload:
            raise ValueError('化龙ACK安装前本刀队列改变')
        if result is None:
            validate_source(service.sources[request.key], stage='settle')
        else:
            validate_result(result)

    def install():
        if result is not None:
            service.entry.state = result.state
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
        service.hualong_area = updated
        service.sources.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and not probe and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        if ack.accepted and not probe:
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
