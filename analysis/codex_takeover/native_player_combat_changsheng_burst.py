"""真人惊尘寰：按原矩形逐目标结算实际命中。"""
from dataclasses import dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_player_combat_transfer import Prepared, TransferRejected

ROOT = 11150401
LEAVES = (11150403, 11150404)
WUQU = 11312300
KEY = 'changsheng-burst:'
POLICY = 'LOCAL ChangSheng Burst actual-player hit aggregation'


@dataclass(frozen=True)
class Wave:
    cast: object
    phase: object | None
    targets: tuple
    index: int
    hit_players: tuple
    origin: tuple
    geometry: dict
    center: tuple
    direction: float
    packet: bytes | None = None
    wuqu_hit: str | None = None
    wuqu_pending: bool = False


def enabled(entry):
    return (entry.profile.get('_description_semantics_enabled') is True
            and entry.profile['id'] == 12)


def _actual_shape(entry, phase, context):
    if (phase['root'] != ROOT or phase['skill'] not in LEAVES
            or phase['ordinal'] != LEAVES.index(phase['skill']) + 2
            or phase['last'] is not (phase['ordinal'] == 3)):
        raise ValueError('惊尘寰真人范围必须来自原两段已签发阶段')
    from native_career_sequence import resolve_phase_row
    row = resolve_phase_row(entry, phase, context)
    from native_career_area_owner import geometry
    shape = geometry(row)
    if (shape['shape'] != 'rectangle' or shape['method'] != 2 or shape['modelType'] != 4
            or shape['direction'] != 2 or not shape['complete_raw']):
        raise ValueError('惊尘寰真人命中须使用已捕获的原矩形选区')
    return shape


def source_facts(entry, phase, facts):
    if not enabled(entry):
        return facts
    service = getattr(entry._career_cast_owner.c, 'player_combat', None)
    wave = None if service is None else service.changsheng_burst
    if wave is None or wave.phase is not phase or wave.cast is not service.host.casts.get((ROOT, phase['flow'])):
        raise ValueError('惊尘寰来源事实必须绑定当前已付款真人阶段')
    statuses = entry.state['career_semantics']['12']['statuses']
    cast = statuses[f'cast:{ROOT}:{phase["flow"]}:{phase["generation"]}']
    return dict(facts, primary_area_geometry=copy.deepcopy(wave.geometry),
        effect_owners=dict(facts['effect_owners'], burst_wuqu='receiver'),
        changsheng_burst_armor_owner='receiver',
        changsheng_burst_fengling=bool(cast.get('fengling')),
        changsheng_burst_policy=POLICY, changsheng_burst_origin=wave.origin,
        changsheng_burst_center=wave.center, changsheng_burst_direction=wave.direction,
        changsheng_burst_phase=phase['skill'])


def wuqu_facts(relation, facts):
    from native_career_mechanic_state import selected_knack
    if not selected_knack(relation.source_snapshot.profile, WUQU):
        return None
    request = relation.service._reservation(relation).request
    if (not request.key.startswith(KEY) or request.payload['source']['facts'] != facts
            or facts['changsheng_burst_policy'] != POLICY
            or type(facts['changsheng_burst_fengling']) is not bool):
        raise ValueError('惊尘寰·武曲需要当前已付款真人阶段')
    return facts


def immediate_wuqu(entry, relation, facts, at):
    from native_player_combat_control import airborne
    scope = tuple(relation.target_snapshot.context['scope'])
    return (airborne(entry, relation.target_snapshot.state, scope, at)
            or relation.battlefield is None and not facts['changsheng_burst_fengling'])


def validate_target_facts(source_facts, context):
    if (source_facts.get('changsheng_burst_policy') != POLICY
            or source_facts['root'] != ROOT or source_facts['phase'] not in LEAVES
            or source_facts['changsheng_burst_phase'] != source_facts['phase']):
        raise ValueError('惊尘寰真人范围请求凭据改变')
    geometry = source_facts['primary_area_geometry']
    origin = tuple(source_facts['changsheng_burst_origin'])
    center = tuple(source_facts['changsheng_burst_center'])
    direction = source_facts['changsheng_burst_direction']
    target_position = tuple(context['position'])
    if (tuple(source_facts['position']) != origin
            or not _inside(geometry, origin, center, direction, target_position)):
        raise TransferRejected('惊尘寰目标已离开原矩形选区')


def validate_request(service, relation, request):
    if request.key.endswith(':wuqu'):
        _validate_single_target(service, relation, request)
        return
    if service.lease is not relation.source:
        return
    wave = service.changsheng_burst
    source = request.payload['source']
    facts = source['facts']
    if (wave is None or wave.phase is None or wave.phase['root'] != ROOT
            or relation.root != ROOT or relation.flow != wave.phase['flow']
            or wave.index >= len(wave.targets) or wave.targets[wave.index] != relation.target.actor
            or request.payload['key'] != request.key
            or request.key != f'{KEY}{wave.phase["flow"]}:{wave.phase["generation"]}:{wave.phase["ordinal"]}:{relation.target.actor}'
            or facts.get('changsheng_burst_policy') != POLICY
            or facts.get('changsheng_burst_phase') != wave.phase['skill']
            or facts.get('primary_area_geometry') != wave.geometry):
        raise ValueError('惊尘寰真人请求必须绑定当前原矩形阶段与目标')
    from native_player_combat_phase import validate_source
    validate_source(service.sources[request.key])
    from native_player_combat_service import _encode_source
    if source != _encode_source(service.sources[request.key]):
        raise ValueError('惊尘寰真人请求来源事实改变')


def _center(origin, shape, direction):
    return (origin[0] + math.cos(direction) * shape['distanceOffset'],
            origin[1] + math.sin(direction) * shape['distanceOffset'], origin[2], origin[3])


def _inside(shape, origin, center, direction, position):
    from native_career_area_owner import inside_shape
    return (position[3] == origin[3]
            and math.dist(origin[:3], position[:3]) <= shape['scalar_max']
            and math.dist(origin[:3], position[:3]) >= shape['distanceMin']
            and inside_shape(shape, center, direction, position))


def _target_relations(service, phase, origin, shape, center, direction):
    relation_service = service.manager.relations
    out = []
    service.c.fashion_youyu.publish_current()
    for peer, _, _ in relation_service.combat_opponents(service.lease):
        try:
            relation = relation_service.authorize(service.lease, peer.actor, root=ROOT, flow=phase['flow'])
        except (ValueError, TransferRejected):
            continue
        position = tuple(relation.target_snapshot.context['position'])
        relation_service.grants.pop(relation.token, None)
        if _inside(shape, origin, center, direction, position):
            out.append(peer.actor)
    return tuple(sorted(set(out)))


def begin(service, packet, phase, cast, relation, context):
    entry = service.entry
    if not enabled(entry):
        return None
    shape = _actual_shape(entry, phase, context)
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('惊尘寰原施放方向不可用')
    origin = tuple(context['position'])
    center = _center(origin, shape, direction)
    previous = service.changsheng_burst
    if previous is not None and (previous.cast is not cast or phase['ordinal'] != 3
                                 or previous.phase is not None):
        previous = None
    hit_players = previous.hit_players if previous is not None else ()
    targets = _target_relations(service, phase, origin, shape, center, direction)
    if relation.target.actor not in targets:
        service.manager.relations.grants.pop(relation.token, None)
        raise TransferRejected('惊尘寰原选中目标不在原矩形范围内')
    service.manager.relations.grants.pop(relation.token, None)
    wave = Wave(cast, phase, targets, 0, hit_players, origin, shape, center, float(direction), bytes(packet),
                previous.wuqu_hit if previous is not None else None)
    service.changsheng_burst = wave
    return advance(service)


def _source(entry, service, packet, phase, actor):
    service.c.fashion_youyu.publish_current()
    relation_service = service.manager.relations
    relation = relation_service.authorize(service.lease, actor, root=ROOT, flow=phase['flow'])
    service.relations[actor] = relation
    context = service.context(ROOT, phase['flow'], actor)
    if tuple(context['position']) != service.changsheng_burst.origin:
        raise TransferRejected('惊尘寰结算期间来源姿态已改变')
    from native_player_combat_phase import prepare_source
    source = prepare_source(service.host, entry, phase, context)
    from native_player_combat_service import _encode_source
    data = _encode_source(source)
    key = f'{KEY}{phase["flow"]}:{phase["generation"]}:{phase["ordinal"]}:{actor}'
    payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                   source=data, rng=service.host.rng.getstate(), key=key)
    service.sources[key] = source
    service.raw[key] = bytes(packet)
    try:
        service.tx.submit(key, relation.target, payload, deadline=phase['expires'])
    except Exception:
        service.sources.pop(key)
        service.raw.pop(key)
        raise
    return key


def advance(service):
    wave = service.changsheng_burst
    if wave is None or wave.phase is None or service.tx.blocked:
        return ()
    phase = wave.phase
    if wave.wuqu_pending:
        if service.entry.clock() < phase['expires']:
            try:
                _submit_single_target(service, wave)
                return ()
            except TransferRejected:
                pass
        _finish_phase(service, replace(wave, wuqu_hit=None, wuqu_pending=False))
        return ()
    if service.entry.clock() >= phase['expires']:
        _finish_phase(service, wave)
        return ()
    while wave.index < len(wave.targets):
        actor = wave.targets[wave.index]
        try:
            _source(service.entry, service, wave.packet, phase, actor)
            return ()
        except TransferRejected:
            relation = service.relations.pop(actor, None)
            if relation is not None:
                service.manager.relations.grants.pop(relation.token, None)
            wave = replace(wave, index=wave.index + 1)
            service.changsheng_burst = wave
    _finish_phase(service, wave)
    return ()


def _finish_phase(service, wave):
    phase = wave.phase
    if phase['last']:
        if len(wave.hit_players) == 1 and wave.wuqu_hit is not None:
            service.changsheng_burst = replace(wave, wuqu_pending=True)
            return
        from native_career_sequence_immunity import end
        e = service.entry
        statuses = e.state['career_semantics']['12']['statuses']
        cast_key = f'{ROOT}:{phase["flow"]}:{phase["generation"]}'
        armor = statuses.get('burst_armor')
        if armor is not None and armor['cast_key'] == cast_key:
            del statuses['burst_armor']
        end(e.state['status'].get('career_effect_leases',{}), dict(cast_key=cast_key), e.scope)
        wave.cast['hit'] = True
        service.changsheng_burst = None
    else:
        service.changsheng_burst = replace(wave, phase=None, targets=(), index=0, packet=None)
    phase['done'] = True


def _single_key(flow, generation, actor):
    return f'{KEY}{flow}:{generation}:{actor}:wuqu'


def _submit_single_target(service, wave):
    actor, = wave.hit_players
    phase = wave.phase
    service.c.fashion_youyu.publish_current()
    relations = service.manager.relations
    relation = relations.authorize(service.lease, actor, root=ROOT, flow=phase['flow'])
    key = _single_key(phase['flow'], phase['generation'], actor)
    payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                   key=key, generation=phase['generation'], wuqu_hit=wave.wuqu_hit)
    try:
        service.tx.submit(key, relation.target, payload, deadline=phase['expires'])
    except TransferRejected:
        relations.grants.pop(relation.token, None)
        raise


def _validate_single_target(service, relation, request):
    from native_career_mechanic_state import selected_knack
    generation = request.payload['generation']
    actor = relation.target.actor
    job = service.manager.transfers.jobs.get(request.payload['wuqu_hit'])
    if job is None or job.status != 'settled' or not job.target_committed:
        raise TransferRejected('惊尘寰·武曲没有已提交命中回执')
    service.manager.transfers._check(job)
    previous = job.request
    facts = previous.payload['source']['facts']
    value = job.ack.value
    plan = value['plan']
    if (relation.battlefield is None or relation.root != ROOT
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or request.key != _single_key(relation.flow, generation, actor)
            or not selected_knack(relation.source_snapshot.profile, WUQU)
            or previous.source != request.source or previous.target != request.target
            or facts.get('changsheng_burst_policy') != POLICY or facts['root'] != ROOT
            or facts['flow'] != relation.flow or facts['generation'] != generation
            or facts['changsheng_burst_fengling'] or not job.ack.accepted or not value['hit']
            or plan['killed'] or plan['duel_defeat'] or plan['changsheng_burst_wuqu_applied']
            or value['target_facts']['target_control_immune']):
        raise TransferRejected('惊尘寰·武曲的原普通态命中回执不匹配')
    if service.lease is relation.source:
        wave = service.changsheng_burst
        if (wave is None or not wave.wuqu_pending or wave.hit_players != (actor,)
                or wave.wuqu_hit != previous.token or wave.phase['flow'] != relation.flow
                or wave.phase['generation'] != generation or wave.phase['expires'] != request.deadline
                or service.host.casts.get((ROOT, relation.flow)) is not wave.cast):
            raise TransferRejected('惊尘寰·武曲需要原两段唯一命中目标')


def prepare_single_target(service, relation, request):
    from native_changsheng_mechanics import LOCAL_RULES
    from native_player_combat_control import _array_ward, _immune_lease, install_movement_lock, movement_lock, superarmor
    from native_raid_actor_protocol import build_stop
    _validate_single_target(service, relation, request)
    entry = service.entry
    context = relation.target_snapshot.context
    scope = tuple(context['scope'])
    wire = tuple(context['wire_position'])
    now = entry.clock()
    state = entry.fresh_state(scope)
    lease = None
    from native_taibai_player_poxue_effects import suppresses_control_output
    source=relation.source_snapshot
    if not (suppresses_control_output(source.state,source.lease.actor,source.context['scope'],now)
            or superarmor(entry, state, scope, now) or _immune_lease(entry, state, scope, now)
            or _array_ward(service.host, entry, scope, context['position'], now)):
        lease = movement_lock(service, state, scope, wire, control='suppression', source=relation.source.actor,
                              root=ROOT, flow=relation.flow, event=request.token,
                              until=now+LOCAL_RULES['control_seconds'])
    packets = () if lease is None else (
        build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.),)

    def validate():
        relation.service.validate(relation, service.lease)
        _validate_single_target(service, relation, request)

    def install():
        install_movement_lock(entry, state, lease)
        service.c.fashion_youyu.publish_current()

    return Prepared(copy.deepcopy(service.host.store.state), validate, install,
                    dict(request=request.token, applied=lease is not None), packets)


def _settle_single_target(service, request, ack):
    wave = service.changsheng_burst

    def validate():
        service.tx.validate_ack(request, ack)
        if (wave is None or service.changsheng_burst is not wave or not wave.wuqu_pending
                or wave.wuqu_hit != request.payload['wuqu_hit']
                or ack.accepted and ack.value['request'] != request.token):
            raise ValueError('惊尘寰·武曲单人压制回执改变')

    def install():
        service.manager.relations.grants.pop(request.payload['relation'], None)
        _finish_phase(service, replace(wave, wuqu_hit=None, wuqu_pending=False))
        service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, (), {})


def settle(service, request, ack):
    if request.key.endswith(':wuqu'):
        return _settle_single_target(service, request, ack)
    from native_player_combat_phase import finish_source, validate_result, validate_source
    service.tx.validate_ack(request, ack)
    wave = service.changsheng_burst
    source = service.sources[request.key]
    actor = request.target.actor
    if (wave is None or wave.phase is not source.phase or wave.cast is not source.cast
            or wave.index >= len(wave.targets) or wave.targets[wave.index] != actor
            or request.key != f'{KEY}{wave.phase["flow"]}:{wave.phase["generation"]}:{wave.phase["ordinal"]}:{actor}'):
        raise ValueError('惊尘寰实际命中回执不属于当前矩形队列')
    if not ack.accepted:
        result = None
        packets = ()
        changes = {}
    else:
        plan = ack.value['plan']
        hit_players = tuple(sorted(set(wave.hit_players) | ({actor} if ack.value['hit'] else set())))
        result = finish_source(source, plan, target_facts=ack.value['target_facts'],
                               player_hit_actors=hit_players)
        changes = dict(result.changes)
        from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
        raw = service.raw[request.key]
        hit = plan['hits'][0]
        if hit['hit'] and plan['damage'] > 0:
            raw = append_damage_feedback(raw, [damage_row(plan['target'], plan)])
        packets = [raw, build_unit_powers(plan['target'], hp=plan['new_hp'], dingli=plan['new_dingli'])]
        if plan['killed']:
            packets.append(build_unit_dead(plan['target'], timestamp=int(service.host.store.wall_clock())))
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.changsheng_burst is not wave:
            raise ValueError('惊尘寰来源回执队列已改变')
        if result is not None:
            validate_result(result)
        else:
            validate_source(source, stage='settle')

    def install():
        wuqu_hit = wave.wuqu_hit
        if result is not None:
            service.entry.state = copy.deepcopy(result.state)
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
            service.host.rng.setstate(ack.value['after_rng'])
            plan = ack.value['plan']
            if ('changsheng_burst_wuqu_applied' in plan and ack.value['hit']
                    and not source.facts['changsheng_burst_fengling']
                    and service.relations[actor].battlefield is not None
                    and not (plan['killed'] or plan['duel_defeat'])):
                if plan['changsheng_burst_wuqu_applied']:
                    wuqu_hit = None
                elif not ack.value['target_facts']['target_control_immune']:
                    wuqu_hit = request.token
        service.sources.pop(request.key)
        service.raw.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        updated = replace(wave, index=wave.index + 1, wuqu_hit=wuqu_hit,
                          hit_players=tuple(sorted(set(wave.hit_players) |
                                                    ({actor} if ack.accepted and ack.value['hit'] else set()))))
        if updated.index >= len(updated.targets):
            _finish_phase(service, updated)
        else:
            service.changsheng_burst = updated
        if ack.accepted and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
