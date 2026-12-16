"""织绮云真人四波：原已付款阶段、LOCAL范围及实际接触人数结算。"""
from dataclasses import dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

ROOT = 11151601
RUSH = 11150301
WUQU = 11314300
POJUN = 11314100
KEY = 'changsheng-high:'
POLICY = ('LOCAL 织绮云四个已付款11151601阶段，每段沿原栖梧一份系数；'
          '前方500cm三维半球、凤灵增加500cm；实际真人接触按原RNG应用；'
          '破军每额外真人伤害+10%最多50%，累计命中每额外真人减CD1秒最多5秒')


def enabled(entry):
    return entry.profile.get('_description_semantics_enabled') is True and entry.profile['id'] == 12


def contains(origin, position, direction, radius):
    from native_career_target_registry import in_front_half_circle
    return in_front_half_circle(origin, position, direction, radius)


def damage_factor(count):
    from native_changsheng_mechanics import LOCAL_RULES
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError('织绮云人数须为本波去重的实际真人接触数')
    return min(LOCAL_RULES['high_pojun_damage_cap'],
               1 + LOCAL_RULES['high_pojun_each_extra_player_damage'] * (count - 1))


@dataclass(frozen=True)
class Wave:
    phase: dict
    cast: dict
    raw: bytes
    origin: tuple
    direction: float
    radius: int
    fengling: bool
    targets: tuple
    rng: tuple
    contacts: tuple = ()
    hits: tuple = ()
    feedback: tuple = ()
    applying: bool = False
    payload: dict | None = None


def _key(flow, generation, ordinal, actor, contact):
    return f'{KEY}{flow}:{generation}:{ordinal}:{actor}' + (':contact' if contact else '')


def _paid(entry, phase):
    service = entry._career_cast_owner.c.player_combat
    cast = service.host.casts.get((ROOT, phase['flow']))
    if (not enabled(entry) or phase['root'] != ROOT or phase['skill'] != ROOT
            or type(phase['ordinal']) is not int or not 1 <= phase['ordinal'] <= 4
            or type(phase['last']) is not bool or phase['last'] != (phase['ordinal'] == 4)
            or cast is None or cast.get('charged') is not True or cast.get('hit')
            or cast.get('entry_controller') != id(entry)
            or cast.get('entry_generation') != phase['generation']):
        raise ValueError('织绮云须绑定当前已付款的原四段阶段')
    paid = entry.state['career_semantics']['12']['statuses'][
        f'cast:{ROOT}:{phase["flow"]}:{phase["generation"]}']
    if paid['source'] != ROOT or type(paid['fengling']) is not bool:
        raise ValueError('织绮云已付款凤灵身份改变')
    return cast, paid


def phase_row(entry, phase, context, *, settling=False):
    _paid(entry, phase)
    from native_career_sequence import resolve_phase_row
    from native_career_missing_selection import MARKER, POLICY as SELECTION_POLICY
    from native_changsheng_current_source import MARKER as RANGE_MARKER
    row = resolve_phase_row(entry, phase, context)
    sequence = phase['career_sequence']
    if (sequence is None or sequence.ordinal != phase['ordinal']
            or len(sequence.sequence.plan['stages']) != 4
            or any(stage['skill'] != ROOT or stage['career_damage_multiplier'] != 1
                   for stage in sequence.sequence.plan['stages'])):
        raise ValueError('织绮云须保留四段原栖梧一份系数的已付款序列')
    marker = row[MARKER]
    addition = row.get(RANGE_MARKER, {}).get('distance', 0)
    selection = row['selection']
    if (row['id'] != ROOT or marker['policy'] != SELECTION_POLICY
            or row['_local_career_damage_source']['root'] != RUSH
            or row['_local_career_damage_source']['skill'] != RUSH
            or tuple(selection[key] for key in ('cooperatorType', 'refPoint', 'method', 'modelType', 'identity'))
            != (0, 0, 5, 0, 4) or selection['distanceMax'] != 500 + addition
            or addition not in (0, 500)):
        raise ValueError('织绮云须沿已封存LOCAL前方范围与原栖梧数值投影')
    return row


def source_facts(entry, phase, facts):
    owners = dict(facts['effect_owners'], changsheng_high_control='receiver')
    if phase is None:
        return dict(facts, effect_owners=owners)
    owners['missing_damage'] = 'existing'
    cast, paid = _paid(entry, phase)
    wave = entry._career_cast_owner.c.player_combat.changsheng_high
    if wave is None or wave.phase is not phase or wave.cast is not cast or wave.fengling != paid['fengling']:
        raise ValueError('织绮云来源必须绑定本波已付款真人队列')
    count = len(wave.contacts) if wave.applying else 1
    return dict(facts, effect_owners=owners, last_phase=phase['last'],
        target_count=count, target_player_count=count, player_target_count=count,
        changsheng_high_policy=POLICY, changsheng_high_origin=wave.origin,
        changsheng_high_direction=wave.direction, changsheng_high_radius=wave.radius,
        changsheng_high_fengling=wave.fengling,
        changsheng_high_stage='apply' if wave.applying else 'contact')


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    count = facts['target_player_count']
    if (request.payload['source']['facts'] != facts
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or request.payload['relation'] != relation.token or request.payload['key'] != request.key
            or relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT
            or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
            or facts['generation'] != relation.source_snapshot.generation
            or tuple(facts['scope']) != tuple(relation.source_snapshot.context['scope'])
            or type(facts['ordinal']) is not int or not 1 <= facts['ordinal'] <= 4
            or type(facts['last_phase']) is not bool or facts['last_phase'] != (facts['ordinal'] == 4)
            or facts['changsheng_high_policy'] != POLICY
            or facts['changsheng_high_stage'] not in ('contact', 'apply')
            or type(facts['changsheng_high_fengling']) is not bool
            or facts['effect_owners'].get('changsheng_high_control') != 'receiver'
            or facts['changsheng_high_radius'] != (1000 if facts['changsheng_high_fengling'] else 500)
            or type(count) is not int or not 1 <= count <= 10000
            or type(facts['target_count']) is not int or count != facts['target_count']
            or type(facts['player_target_count']) is not int or count != facts['player_target_count']):
        raise ValueError('织绮云真人效果须绑定原已付款阶段及实际命中人数Request')
    return facts


def validate_target_facts(facts, context):
    if (facts.get('changsheng_high_policy') != POLICY or facts['root'] != ROOT or facts['phase'] != ROOT
            or tuple(facts['position']) != tuple(facts['changsheng_high_origin'])
            or type(facts['changsheng_high_direction']) not in (int, float)
            or not math.isfinite(facts['changsheng_high_direction'])
            or not contains(facts['changsheng_high_origin'], context['position'],
                            facts['changsheng_high_direction'], facts['changsheng_high_radius'])):
        raise TransferRejected('织绮云受方已离开本波LOCAL前方半球范围')


def expected_node(profile, actor, clock, facts):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry = reader(profile, actor, clock)
    row = copy.deepcopy(entry.stage_row(ROOT, ROOT))
    row['words'][24:29] = entry.stage_row(RUSH, RUSH)['words'][24:29]
    row['selection']['distanceMax'] = facts['changsheng_high_radius']
    return catalog(entry, row)[0]['nodes'][str(ROOT)]


def control_kind(relation, facts, plan):
    from native_career_mechanic_state import selected_knack
    if plan['killed'] or plan['duel_defeat']:
        return None
    fengling = facts['changsheng_high_fengling']
    if selected_knack(relation.source_snapshot.profile, WUQU) and (not fengling or plan['target_dingli_broken']):
        return 'suppression'
    if fengling and facts['last_phase']:
        return 'knockup'
    return None


def allowed(action, *, cast, facts):
    from native_changsheng_mechanics import LOCAL_RULES
    if not cast and action == dict(kind='end_sequence_control_immunity', cause_skill=ROOT,
            reason='actual_final_even_miss', source_root=ROOT):
        return True
    if not cast and action == dict(kind='end_sequence_control_immunity',
            reason='expired_high_channel', source_root=ROOT):
        return True
    if cast and action == dict(kind='control_immunity', target=facts['scope'][0], seconds=2,
            cause_skill=ROOT, until_sequence_end=True, source_root=ROOT):
        return True
    if cast and action == dict(kind='entry_branch', stage='high_four_hits', original_source_root=ROOT,
            local_fallback_coefficient_root=RUSH, ticks=LOCAL_RULES['missing_high_stage_count'],
            local_total_multiplier=LOCAL_RULES['missing_high_total_rush_multiplier'],
            original_subrows_uncaptured=True, grant_hidden_permission=False, source_root=ROOT):
        return True
    if action == dict(kind='damage_source_override', coefficient_leaf=RUSH, multiplier=1,
            only_zero_authored_damage=True, local_rule=True, reason='uncaptured_server_attack_source',
            source_root=ROOT):
        return True
    if not cast and action.get('kind') == 'cooldown':
        delta = action.get('delta_ms')
        return (type(delta) is int and -LOCAL_RULES['high_pojun_cd_cap_ms'] <= delta < 0
                and delta % LOCAL_RULES['high_pojun_each_extra_player_cd_ms'] == 0
                and action == dict(kind='cooldown', skill=ROOT, delta_ms=delta, source_root=ROOT, trigger_root=ROOT))
    return False


def _visible_targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, duel, sides in relations.combat_opponents(service.lease):
        try:
            relation = relations.authorize(service.lease, peer.actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
        except (Rejected, TeamRejected):
            continue
        relations.grants.pop(relation.token)
        context = relation.target_snapshot.context
        if context['powers'][0][0] > 0 and contains(wave.origin, context['position'], wave.direction, wave.radius):
            targets.append((peer.actor, peer, duel, sides))
    return tuple(sorted(targets, key=lambda row: row[0]))


def begin(service, packet, phase, cast, relation, context):
    if service.changsheng_high is not None:
        raise TransferRejected('前一织绮云真人波尚未完成结算')
    actual, paid = _paid(service.entry, phase)
    row = phase_row(service.entry, phase, context)
    if actual is not cast or phase['ordinal'] != cast.get('player_changsheng_high_completed', 0) + 1:
        raise ValueError('织绮云真人四波须按原ACK顺序推进')
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('织绮云原施放方向不可用')
    radius = row['selection']['distanceMax']
    if radius != (1000 if paid['fengling'] else 500):
        raise ValueError('织绮云本波范围与已付款凤灵分支不符')
    wave = Wave(phase, cast, bytes(packet), tuple(context['position']), float(direction), radius,
                paid['fengling'], (), service.host.rng.getstate(),
                hits=cast.get('player_changsheng_high_hits', ()))
    service.manager.relations.grants.pop(relation.token, None)
    service.changsheng_high = replace(wave, targets=_visible_targets(service, wave))
    return list(advance(service))


def validate_request(service, relation, request):
    facts = request.payload['source']['facts']
    probe = request.payload.get('pojun_probe') is True
    token = request.payload.get('pojun_apply')
    count = facts['target_player_count']
    # The receiver may validate before Relations installs the active reservation.
    if (relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT
            or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
            or facts['generation'] != relation.source_snapshot.generation
            or tuple(facts['scope']) != tuple(relation.source_snapshot.context['scope'])
            or type(facts['ordinal']) is not int or not 1 <= facts['ordinal'] <= 4
            or type(facts['last_phase']) is not bool or facts['last_phase'] != (facts['ordinal'] == 4)
            or request.key != _key(relation.flow, facts['generation'], facts['ordinal'], relation.target.actor, probe)
            or request.payload['key'] != request.key
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or facts['changsheng_high_policy'] != POLICY
            or facts['changsheng_high_stage'] != ('contact' if probe else 'apply')
            or type(facts['changsheng_high_fengling']) is not bool
            or facts['changsheng_high_radius'] != (1000 if facts['changsheng_high_fengling'] else 500)
            or facts['effect_owners'].get('changsheng_high_control') != 'receiver'
            or type(count) is not int or not 1 <= count <= 10000
            or type(facts['target_count']) is not int or count != facts['target_count']
            or type(facts['player_target_count']) is not int or count != facts['player_target_count']
            or probe != (token is None) or probe and count != 1):
        raise ValueError('织绮云真人请求的技能、阶段、范围或人数事实改变')
    validate_target_facts(facts, relation.target_snapshot.context)
    if token is not None:
        contact = service.manager.transfers.jobs[token]
        service.manager.transfers._check(contact)
        previous = contact.request
        if (contact.status != 'settled' or not contact.contact_verified or not contact.ack.value['hit']
                or previous.source is not request.source or previous.target is not request.target
                or previous.key != request.key + ':contact' or previous.payload['rng'] != request.payload['rng']):
            raise ValueError('织绮云伤害必须沿用本波同受方的原命中接触')
    if service.lease is relation.source:
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        wave = service.changsheng_high
        if wave is None or not wave.targets:
            raise ValueError('织绮云请求缺少来源当前波队列')
        source = service.sources[request.key]
        validate_source(source)
        rng = wave.rng if probe else service.manager.transfers.jobs[wave.targets[0][4]].request.payload['rng']
        if (wave.phase is not source.phase or wave.cast is not source.cast
                or wave.targets[0][0] != relation.target.actor or wave.applying is probe
                or wave.payload != request.payload or request.deadline != wave.phase['expires']
                or request.payload['source'] != _encode_source(source) or request.payload['rng'] != rng
                or not probe and (count != len(wave.contacts) or token != wave.targets[0][4])):
            raise ValueError('织绮云请求脱离本波队列或原命中结果')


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
            raise TransferRejected('织绮云真人受方交战关系已改变')
        context = service.context(ROOT, wave.phase['flow'], actor)
        if tuple(context['position']) != wave.origin or not contains(
                wave.origin, context['target_position'], wave.direction, wave.radius):
            raise TransferRejected('织绮云来源姿态或本波目标范围已改变')
        source = prepare_source(service.host, service.entry, wave.phase, context)
        rng, extra = wave.rng, dict(pojun_probe=True)
        if wave.applying:
            contact = service.manager.transfers.jobs[selected[4]]
            service.manager.transfers._check(contact)
            rng, extra = contact.request.payload['rng'], dict(pojun_apply=selected[4])
        payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                       source=_encode_source(source), rng=rng, key=key, **extra)
        service.sources[key] = source
        service.changsheng_high = replace(wave, payload=payload)
        service.tx.submit(key, relation.target, payload, deadline=wave.phase['expires'])
        submitted = True
    finally:
        if not submitted:
            service.changsheng_high = wave
            service.sources.pop(key, None)
            relations.grants.pop(relation.token, None)


def end_sequence(entry, cast, phase):
    from native_career_sequence_immunity import end
    key = f'{ROOT}:{phase["flow"]}:{phase["generation"]}'
    statuses = entry.state['career_semantics']['12']['statuses']
    active = statuses.get('high_channel')
    if active is not None and active['cast_key'] == key:
        del statuses['high_channel']
    end(entry.state['status'].get('career_effect_leases', {}), dict(cast_key=key), entry.scope)


def advance(service):
    wave = service.changsheng_high
    if wave is None or service.tx.blocked:
        return ()
    if not wave.targets and not wave.applying and wave.contacts:
        wave = replace(wave, applying=True, targets=wave.contacts, payload=None)
        service.changsheng_high = wave
    while wave.targets and service.entry.clock() < wave.phase['expires']:
        try:
            _submit(service, wave, wave.targets[0])
        except (Rejected, TeamRejected, TransferRejected) as error:
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return ()
            service.host.emit('player_changsheng_high_peer_excluded', flow=wave.phase['flow'],
                              ordinal=wave.phase['ordinal'], reason=str(error))
            previous = service.relations.pop(wave.targets[0][0], None)
            if previous is not None:
                service.manager.relations.grants.pop(previous.token, None)
            wave = replace(wave, targets=wave.targets[1:])
            service.changsheng_high = wave
        else:
            return ()
    from native_dungeon_packets import append_damage_feedback
    service.host.rng.setstate(wave.rng)
    wave.phase['done'] = True
    wave.cast['player_changsheng_high_completed'] = wave.phase['ordinal']
    expired = service.entry.clock() >= wave.phase['expires']
    wave.cast['hit'] = wave.phase['last'] or expired
    service.changsheng_high = None
    if wave.phase['last'] or expired:
        end_sequence(service.entry, wave.cast, wave.phase)
    if expired:
        service.entry.cancel('player_changsheng_high_expired')
    return (append_damage_feedback(wave.raw, wave.feedback) if wave.feedback else wave.raw,)


def settle(service, request, ack):
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_player_combat_phase import finish_source, validate_result, validate_source
    from native_career_effects import prepare as prepare_effects, validate as validate_effects, install as install_effects
    service.tx.validate_ack(request, ack)
    wave = service.changsheng_high
    source = service.sources[request.key]
    if (wave is None or wave.payload != request.payload or not wave.targets
            or request.target.actor != wave.targets[0][0] or wave.phase is not source.phase
            or wave.cast is not source.cast):
        raise ValueError('织绮云真人回执不属于本波当前队首')
    selected, probe = wave.targets[0], not wave.applying
    updated = replace(wave, targets=wave.targets[1:], payload=None)
    packets, changes, result, effects = [], {}, None, None
    if ack.accepted and probe:
        if ack.value['hit']:
            updated = replace(updated, contacts=(*wave.contacts, (*selected[:4], request.token)))
        updated = replace(updated, rng=ack.value['after_rng'])
    elif ack.accepted:
        plan = ack.value['plan']
        if plan['hits'][0]['hit'] is not True:
            raise ValueError('织绮云人数倍率改变本波已确认命中结果')
        hits = tuple(sorted(set(wave.hits) | {request.target.actor}))
        updated = replace(updated, hits=hits)
        result = finish_source(source, plan, target_facts=ack.value['target_facts'], player_hit_actors=hits)
        changes = dict(result.changes)
        cooldowns = tuple(action for action in result.batch.actions if action['kind'] == 'cooldown')
        effects = prepare_effects(service.entry, cooldowns, result.state,
                                 dict(result.facts, now=plan['quoted_at']), cooldowns=service.host.cooldowns)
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
        if service.changsheng_high is not wave or wave.payload != request.payload:
            raise ValueError('织绮云ACK安装前本波队列改变')
        if result is None:
            validate_source(source, stage='settle')
        else:
            validate_result(result)
            validate_effects(effects, cooldowns=service.host.cooldowns)

    def install():
        if effects is not None:
            install_effects(effects, cooldowns=service.host.cooldowns)
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
            wave.cast['player_changsheng_high_hits'] = updated.hits
        service.changsheng_high = updated
        service.sources.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and not probe and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        if ack.accepted and not probe:
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
