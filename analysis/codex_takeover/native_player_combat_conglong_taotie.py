"""镇饕餮真人范围：冻结命中抽取，再按去重玩家命中结算。"""
from dataclasses import dataclass, replace
import math

from native_dungeon_damage import damage_row
from native_player_combat_relation import Rejected
from native_player_combat_skills import CONGLONG_TAOTIE as ROOT
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

KEY = 'taotie-player:'
POLICY = 'LOCAL Conglong original front rectangle; same-school 400cm width/300cm height'


@dataclass(frozen=True)
class Wave:
    phase: dict
    cast: dict
    raw: bytes
    origin: tuple
    direction: float
    minimum: float
    length: float
    second: bool
    instant: bool
    targets: tuple
    rng: tuple
    contacts: tuple = ()
    hits: tuple = ()
    feedback: tuple = ()
    applying: bool = False


def _selection(row):
    selection = row['selection']
    if (selection['cooperatorType'], selection['refPoint'], selection['method'],
            selection['modelType'], selection['identity']) != (0, 0, 2, 4, 0):
        raise ValueError('镇饕餮当前阶段的原前方矩形选区已变更')
    return selection['distanceMin'], selection['range']


def _inside(origin, position, direction, minimum, length):
    from native_career_area_owner import inside_shape
    return (position[3] == origin[3] and minimum <= math.dist(origin[:3], position[:3]) <= length
            and inside_shape(dict(shape='rectangle', height=300, width=400, range=length),
                             origin, direction, position))


def _key(flow, generation, actor, contact):
    return f'{KEY}{flow}:{generation}:{actor}' + (':contact' if contact else '')


def _contains(wave, position):
    return _inside(wave.origin, position, wave.direction, wave.minimum, wave.length)


def _visible_targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, duel, sides in relations.combat_opponents(service.lease):
        try:
            grant = relations.authorize(service.lease, peer.actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
        except (Rejected, TeamRejected):
            continue
        relations.grants.pop(grant.token)
        if _contains(wave, grant.target_snapshot.context['position']):
            targets.append((peer.actor, peer.token, duel, sides))
    return tuple(targets)


def begin(service, packet, phase, cast, relation, context):
    if (service.entry.profile.get('_description_semantics_enabled') is not True
            or service.entry.profile['id'] != 10):
        return None
    from native_career_sequence import resolve_phase_row
    if service.taotie_area is not None:
        return []
    row = resolve_phase_row(service.entry, phase, context)
    minimum, length = _selection(row)
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('镇饕餮原施放方向不可用')
    wave = Wave(phase, cast, bytes(packet), tuple(context['position']), direction, minimum, length,
                '_current_conglong_second_cast' in row, '_current_conglong_instant' in row,
                (), service.host.rng.getstate())
    service.manager.relations.grants.pop(relation.token)
    targets = _visible_targets(service, wave)
    if not any(target[0] == relation.target.actor for target in targets):
        raise TransferRejected('镇饕餮原选中目标不在原前方矩形内')
    service.taotie_area = replace(wave, targets=targets)
    return list(advance(service))


def issued_target(service, phase, actor):
    wave = service.taotie_area
    return wave is not None and wave.phase is phase and bool(wave.targets) and wave.targets[0][0] == actor


def source_facts(entry, phase, facts):
    from native_career_sequence import resolve_phase_row
    from native_conglong_description_source import MARK, project_row
    if phase is None:
        row = project_row(entry, ROOT, entry.stage_row(ROOT, ROOT), facts)
        second = entry.state.get('career_semantics', {}).get('10', {}).get('statuses', {}).get('taotie_second')
        second_active = second is not None and facts['now'] < second['until']
        if second_active:
            selection = row[MARK]['original_selection']
        else:
            selection = row['selection']
        second_cast = False
        if facts.get('target_is_player') is True:
            service = entry._career_cast_owner.c.player_combat
            relation = service.relation_for(facts['target'])
            if (relation is None or relation.root != ROOT or relation.flow != facts['flow']
                    or relation.source is not service.lease or relation.target.actor != facts['target']):
                raise ValueError('镇饕餮真人预检缺少当前已签名目标关系')
            service.manager.relations.validate(relation, service.lease)
            target_hp = relation.target_snapshot.context['powers'][0][0]
            target_generation = relation.target_snapshot.entry_id
            second_cast = (second_active and second['target'] == facts['target']
                           and second['target_generation'] == target_generation)
            facts = dict(facts, target_alive=target_hp > 0,
                         target_generation=target_generation,
                         conglong_second_cast=second_cast)
            facts.setdefault('fact_origins', {})['target_generation'] = 'current signed player Entry lifetime from the cast preflight grant'
            facts['fact_origins']['conglong_second_cast'] = 'active taotie_second status matched to the current signed target Entry lifetime'
        return dict(facts, taotie_preview_length=selection['range'],
                    conglong_second_cast=second_cast)
    service = entry._career_cast_owner.c.player_combat
    wave = service.taotie_area
    row = resolve_phase_row(entry, phase, facts)
    if not issued_target(service, phase, facts['target']):
        raise ValueError('镇饕餮范围事实须来自当前已付款阶段与队首目标')
    if _selection(row) != (wave.minimum, wave.length):
        raise ValueError('镇饕餮范围长度与实际已签发阶段不符')
    count = len(wave.contacts) if wave.applying else 1
    facts = dict(facts, target_count=count, target_player_count=count, player_target_count=count,
                 taotie_policy=POLICY, taotie_direction=wave.direction, taotie_origin=wave.origin,
                 taotie_minimum=wave.minimum, taotie_length=wave.length,
                 taotie_stage='apply' if wave.applying else 'contact',
                 conglong_second_cast=wave.second, conglong_selected_target=wave.cast['entry_scope']['boss'])
    if wave.instant:
        facts['instant_damage_applied'] = True
    return facts


def validate_target_facts(facts, context):
    if (facts.get('taotie_policy') != POLICY or tuple(facts['position']) != facts['taotie_origin']
            or not _inside(facts['taotie_origin'], context['position'], facts['taotie_direction'],
                           facts['taotie_minimum'], facts['taotie_length'])):
        raise TransferRejected('镇饕餮目标不在已付款前方矩形内')


def _contact(service, request, token):
    original = service.manager.transfers.jobs[token]
    service.manager.transfers._check(original)
    contact = original.request
    if (original.status != 'settled' or not original.contact_verified or not original.ack.value['hit']
            or contact.source is not request.source or contact.target is not request.target
            or contact.key != request.key + ':contact' or contact.payload['rng'] != request.payload['rng']):
        raise ValueError('镇饕餮伤害需要同一阶段、同一受方的原命中抽取')


def validate_request(service, relation, request):
    payload = request.payload
    facts = payload['source']['facts']
    probe = payload.get('pojun_probe') is True
    token = payload.get('pojun_apply')
    count = facts['target_count']
    if (relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT or facts['ordinal'] != 1
            or facts['flow'] != relation.flow or facts['generation'] != relation.source_snapshot.generation
            or facts['scope'] != tuple(relation.source_snapshot.context['scope'])
            or facts['target'] != relation.target.actor
            or request.key != _key(relation.flow, facts['generation'], relation.target.actor, probe)
            or payload['source_snapshot'] != relation.source_snapshot.signature
            or probe == (token is not None) or facts['taotie_stage'] != ('contact' if probe else 'apply')
            or type(count) is not int or not 1 <= count or (probe and count != 1)
            or count != facts['target_player_count'] or count != facts['player_target_count']):
        raise ValueError('镇饕餮范围请求与当前技能、阶段或目标不符')
    validate_target_facts(facts, relation.target_snapshot.context)
    if token is not None:
        _contact(service, request, token)
    if service.lease is relation.source:
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        wave = service.taotie_area
        source = service.sources[request.key]
        validate_source(source)
        if (payload['source'] != _encode_source(source) or wave.applying is probe
                or (probe and payload['rng'] != wave.rng)
                or (not probe and (count != len(wave.contacts) or token != wave.targets[0][4]))):
            raise ValueError('镇饕餮原阶段的命中人数或抽取改变')


def _submit(service, wave, selected):
    from native_player_combat_phase import prepare_source
    from native_player_combat_service import _encode_source

    actor, lease, duel, sides = selected[:4]
    phase = wave.phase
    relations = service.manager.relations
    service.c.fashion_youyu.publish_current()
    relation = relations.authorize(service.lease, actor, root=ROOT, flow=phase['flow'], requires_selection=False)
    key = _key(phase['flow'], phase['generation'], actor, not wave.applying)
    service.relations[actor] = relation
    submitted = False
    try:
        if (relation.target.token, relation.duel, relation.battlefield) != (lease, duel, sides):
            raise TransferRejected('镇饕餮受方身份或交战范围已改变')
        context = service.context(ROOT, phase['flow'], actor)
        if tuple(context['position']) != wave.origin or not _contains(wave, context['target_position']):
            raise TransferRejected('镇饕餮施放姿态或目标范围已改变')
        source = prepare_source(service.host, service.entry, phase, context)
        rng = wave.rng
        extra = dict(pojun_probe=True)
        if wave.applying:
            token = selected[4]
            rng = service.manager.transfers.jobs[token].request.payload['rng']
            extra = dict(pojun_apply=token)
        payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                       source=_encode_source(source), rng=rng, key=key, **extra)
        service.sources[key] = source
        service.tx.submit(key, relation.target, payload, deadline=phase['expires'])
        submitted = True
    finally:
        if not submitted:
            service.sources.pop(key, None)
            relations.grants.pop(relation.token, None)


def advance(service):
    wave = service.taotie_area
    if wave is None or service.tx.blocked:
        return ()
    while service.entry.clock() < wave.phase['expires']:
        if not wave.targets and not wave.applying and wave.contacts:
            wave = replace(wave, applying=True, targets=wave.contacts)
            service.taotie_area = wave
        if not wave.targets:
            break
        try:
            _submit(service, wave, wave.targets[0])
        except (Rejected, TeamRejected, TransferRejected) as error:
            service.host.emit('player_taotie_peer_excluded', flow=wave.phase['flow'], reason=str(error))
            previous = service.relations.pop(wave.targets[0][0], None)
            if previous is not None:
                service.manager.relations.grants.pop(previous.token, None)
            wave = replace(wave, targets=wave.targets[1:])
            service.taotie_area = wave
        else:
            return ()
    from native_dungeon_packets import append_damage_feedback
    service.host.rng.setstate(wave.rng)
    wave.phase['done'] = True
    wave.cast['hit'] = True
    service.taotie_area = None
    return (append_damage_feedback(wave.raw, wave.feedback) if wave.feedback else wave.raw,)


def settle(service, request, ack):
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_player_combat_phase import finish_source, validate_result, validate_source

    service.tx.validate_ack(request, ack)
    wave = service.taotie_area
    source = service.sources[request.key]
    selected = wave.targets[0]
    actor = request.target.actor
    if wave.phase is not source.phase or wave.cast is not source.cast or actor != selected[0]:
        raise ValueError('镇饕餮回执不属于当前阶段队首目标')
    probe = not wave.applying
    packets = []
    changes = {}
    result = None
    updated = replace(wave, targets=wave.targets[1:])
    if ack.accepted and probe:
        contacts = wave.contacts + ((*selected, request.token),) if ack.value['hit'] else wave.contacts
        updated = replace(updated, contacts=contacts, rng=ack.value['after_rng'])
    elif ack.accepted:
        plan = ack.value['plan']
        hit = plan['hits'][0]
        if hit['hit'] is not True:
            raise ValueError('镇饕餮提交伤害改变已确认的原命中')
        hits = (*wave.hits, actor)
        result = finish_source(source, plan, target_facts=ack.value['target_facts'], player_hit_actors=hits)
        changes = dict(result.changes)
        updated = replace(updated, hits=hits)
        if plan['damage'] > 0:
            updated = replace(updated, feedback=(*wave.feedback, damage_row(actor, plan)))
        packets.append(build_unit_powers(actor, hp=plan['new_hp'], dingli=plan['new_dingli']))
        if plan['killed']:
            packets.append(build_unit_dead(actor, timestamp=int(service.host.store.wall_clock())))
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.taotie_area is not wave:
            raise ValueError('镇饕餮回执安装前队列改变')
        if result is None:
            validate_source(source, stage='settle')
        else:
            validate_result(result)

    def install():
        if result is not None:
            service.entry.state = result.state
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
        service.taotie_area = updated
        service.sources.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and not probe:
            if ack.value['plan']['duel_defeat']:
                service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
