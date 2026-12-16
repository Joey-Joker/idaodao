"""掠瑶台真人候选：保留已付款两式，逐目标受方提交后计算凤仪。"""
from dataclasses import dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_player_combat_transfer import Prepared, TransferRejected

ROOT = 11150702
POJUN = 11313100
KEY = 'changsheng-right:'
WIDTH_CM = 500
HEIGHT_CM = 300
POLICY = ('LOCAL 掠瑶台真人范围：原700cm射程、凤灵增加300cm；'
          '缺失宽高使用前方500cm宽/300cm高矩形并与原标量射程相交；'
          '两式复用原11150702，按已付款branch区分；每额外命中真人+5凤仪、最多25')


@dataclass(frozen=True)
class Wave:
    cast: dict
    phase: dict
    raw: bytes
    origin: tuple
    direction: float
    length: int
    fengling: bool
    segment: int
    targets: tuple
    index: int = 0
    hits: tuple = ()


def enabled(entry):
    return entry.profile.get('_description_semantics_enabled') is True and entry.profile['id'] == 12


def contains(origin, position, direction, length):
    if (position[3] != origin[3] or abs(position[2] - origin[2]) > HEIGHT_CM
            or math.dist(origin[:3], position[:3]) > length):
        return False
    from native_career_target_registry import in_horizontal_rectangle
    return in_horizontal_rectangle(origin, position, direction, length, WIDTH_CM)


def _paid(entry, phase):
    service = entry._career_cast_owner.c.player_combat
    cast = service.host.casts.get((ROOT, phase['flow']))
    if (phase['root'] != ROOT or phase['skill'] != ROOT or phase['ordinal'] != 1
            or phase['last'] is not True or cast is None or cast.get('charged') is not True
            or cast.get('entry_controller') != id(entry)
            or cast.get('entry_generation') != phase['generation'] or cast.get('hit')):
        raise ValueError('掠瑶台须绑定当前已付款的实际11150702阶段')
    tag = f'cast:{ROOT}:{phase["flow"]}:{phase["generation"]}'
    paid = entry.state['career_semantics']['12']['statuses'][tag]
    if paid['source'] != ROOT or paid['branch'] not in ('base', 'second') or type(paid['fengling']) is not bool:
        raise ValueError('掠瑶台实际两式身份改变')
    return cast, paid


def source_facts(entry, phase, facts):
    if phase is None:
        return dict(facts, input_segment=1)
    cast, paid = _paid(entry, phase)
    wave = entry._career_cast_owner.c.player_combat.changsheng_right
    if wave is None or wave.phase is not phase or wave.cast is not cast:
        raise ValueError('掠瑶台来源必须绑定当前真人范围队列')
    segment = 2 if paid['branch'] == 'second' else 1
    if wave.segment != segment or wave.fengling != paid['fengling']:
        raise ValueError('掠瑶台输入段必须与已付款分支完全一致')
    return dict(facts, input_segment=segment,
        effect_owners=dict(facts['effect_owners'], changsheng_right_control='receiver'),
        changsheng_right_policy=POLICY, changsheng_right_origin=wave.origin,
        changsheng_right_direction=wave.direction, changsheng_right_length=wave.length,
        changsheng_right_fengling=paid['fengling'])


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    return _request_facts(relation, request, facts)


def _request_facts(relation, request, facts):
    if (facts is None or request.payload['source']['facts'] != facts
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or request.payload['relation'] != relation.token or request.payload['key'] != request.key
            or request.source.actor != relation.source.actor
            or request.source.lease_token != relation.source.token
            or request.source.entry_id != relation.source_snapshot.entry_id
            or request.target.actor != relation.target.actor
            or request.target.lease_token != relation.target.token
            or relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT
            or facts['flow'] != relation.flow or facts['target'] != relation.target.actor
            or facts['generation'] != relation.source_snapshot.generation or facts['ordinal'] != 1
            or facts['input_segment'] not in (1, 2) or facts['changsheng_right_policy'] != POLICY
            or type(facts['changsheng_right_fengling']) is not bool
            or facts['effect_owners'].get('changsheng_right_control') != 'receiver'
            or facts['changsheng_right_length'] != (1000 if facts['changsheng_right_fengling'] else 700)):
        raise ValueError('掠瑶台真人效果必须绑定当前已付款签名Request')
    return facts


def validate_target_facts(facts, context):
    if (facts['changsheng_right_policy'] != POLICY or facts['root'] != ROOT or facts['phase'] != ROOT
            or tuple(facts['position']) != tuple(facts['changsheng_right_origin'])
            or not contains(tuple(facts['changsheng_right_origin']), tuple(context['position']),
                            facts['changsheng_right_direction'], facts['changsheng_right_length'])):
        raise TransferRejected('掠瑶台真人目标已离开本次LOCAL前方范围')


def expected_node(profile, actor, clock, facts):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry = reader(profile, actor, clock)
    row = copy.deepcopy(entry.stage_row(ROOT, ROOT))
    if facts['changsheng_right_fengling']:
        row['selection']['range'] += 300
        row['selection']['distanceMax'] += 300
    return catalog(entry, row)[0]['nodes'][str(ROOT)]


def allowed(action, *, cast, facts):
    if cast and action == dict(kind='allow_recast', skill=ROOT, preserve_initial_cooldown=True,
            do_not_start_root_cd=True, charge_again=False, max_extra_uses=1, source_root=ROOT):
        return True
    if cast and action == dict(kind='entry_branch', stage='right_second', original_source_root=ROOT,
                              original_permission_required=True, source_root=ROOT):
        return True
    for second in (False, True):
        if cast and action == dict(kind='entry_branch', stage='right_second_source' if second else 'right_first',
                original_source_root=ROOT, local_coefficient_root=ROOT if second else None,
                uncaptured_original11150703=second, original_permission_required=True, source_root=ROOT):
            return True
    return False


def begin(service, packet, phase, cast, relation, context):
    entry = service.entry
    actual, paid = _paid(entry, phase)
    if actual is not cast or service.changsheng_right is not None:
        raise ValueError('掠瑶台当前付款或范围队列改变')
    from native_career_sequence import resolve_phase_row
    row = resolve_phase_row(entry, phase, context)
    length = 1000 if paid['fengling'] else 700
    s = row['selection']
    if (row['id'] != ROOT or (s['method'], s['modelType'], s['range'], s['distanceMax'])
            != (2, 4, length, length)):
        raise ValueError(f'掠瑶台范围必须保留当前已签发阶段的原射程: {(row["id"], s["method"], s["modelType"], s["range"], s["distanceMax"])} != {(ROOT, 2, 4, length, length)}')
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('掠瑶台原施放方向不可用')
    origin = tuple(context['position'])
    targets = []
    relations = service.manager.relations
    for peer, _, _ in relations.combat_opponents(service.lease):
        try:
            grant = relations.authorize(service.lease, peer.actor, root=ROOT, flow=phase['flow'], requires_selection=False)
        except (ValueError, TransferRejected):
            continue
        position = tuple(grant.target_snapshot.context['position'])
        relations.grants.pop(grant.token)
        if contains(origin, position, direction, length):
            targets.append(peer.actor)
    if relation.target.actor not in targets:
        raise TransferRejected('掠瑶台选中目标不在本次LOCAL前方范围')
    relations.grants.pop(relation.token, None)
    service.changsheng_right = Wave(cast, phase, bytes(packet), origin, float(direction), length,
        paid['fengling'], 2 if paid['branch'] == 'second' else 1, tuple(sorted(set(targets))))
    return advance(service)


def _key(wave, actor):
    p = wave.phase
    return f'{KEY}{p["flow"]}:{p["generation"]}:{wave.segment}:{actor}'


def _source(service, wave, actor):
    service.c.fashion_youyu.publish_current()
    from native_player_combat_relation import Rejected
    try:
        relation = service.manager.relations.authorize(service.lease, actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
    except Rejected as error:
        raise TransferRejected(str(error)) from error
    service.relations[actor] = relation
    try:
        context = service.context(ROOT, wave.phase['flow'], actor)
    except Rejected as error:
        raise TransferRejected(str(error)) from error
    if tuple(context['position']) != wave.origin:
        raise TransferRejected('掠瑶台结算期间施法位置改变')
    from native_player_combat_phase import prepare_source
    from native_player_combat_service import _encode_source
    source = prepare_source(service.host, service.entry, wave.phase, context)
    key = _key(wave, actor)
    payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                   source=_encode_source(source), rng=service.host.rng.getstate(), key=key)
    service.sources[key] = source
    service.raw[key] = wave.raw
    try:
        service.tx.submit(key, relation.target, payload, deadline=wave.phase['expires'])
    except Exception:
        service.sources.pop(key)
        service.raw.pop(key)
        raise


def advance(service):
    wave = service.changsheng_right
    if wave is None or service.tx.blocked:
        return ()
    while wave.index < len(wave.targets) and service.entry.clock() < wave.phase['expires']:
        actor = wave.targets[wave.index]
        try:
            _source(service, wave, actor)
            return ()
        except TransferRejected:
            relation = service.relations.pop(actor, None)
            if relation is not None:
                service.manager.relations.grants.pop(relation.token, None)
            wave = replace(wave, index=wave.index + 1)
            service.changsheng_right = wave
    wave.phase['done'] = True
    wave.cast['hit'] = True
    service.changsheng_right = None
    return ()


def validate_request(service, relation, request):
    facts = _request_facts(relation, request, request.payload['source']['facts'])
    validate_target_facts(facts, dict(position=relation.target_snapshot.context['position']))
    if service.lease is not relation.source:
        return
    wave = service.changsheng_right
    if (wave is None or wave.index >= len(wave.targets) or wave.targets[wave.index] != request.target.actor
            or request.source.actor != service.lease.actor or request.target.actor != relation.target.actor
            or request.deadline != wave.phase['expires']
            or _key(wave, request.target.actor) != request.key):
        raise ValueError('掠瑶台Request不属于当前范围目标队列')
    from native_player_combat_phase import validate_source
    from native_player_combat_service import _encode_source
    source = service.sources[request.key]
    validate_source(source)
    if (source.phase is not wave.phase or source.cast is not wave.cast
            or request.payload['source'] != _encode_source(source)
            or request.payload['rng'] != service.host.rng.getstate()):
        raise ValueError('掠瑶台原阶段或源方数值/RNG改变')


def settle(service, request, ack):
    from native_player_combat_phase import finish_source, validate_source, validate_result
    service.tx.validate_ack(request, ack)
    wave = service.changsheng_right
    source = service.sources[request.key]
    actor = request.target.actor
    relation = service.manager.relations.grants.get(request.payload['relation'])
    if (wave is None or relation is None or relation.root != ROOT or relation.flow != wave.phase['flow']
            or source.phase is not wave.phase or source.cast is not wave.cast
            or wave.index >= len(wave.targets) or wave.targets[wave.index] != actor
            or request.source.actor != service.lease.actor or request.target.actor != actor
            or request.deadline != wave.phase['expires'] or request.key != _key(wave, actor)):
        raise ValueError('掠瑶台回执不属于当前已付款范围队列')
    hits = tuple(sorted(set(wave.hits) | ({actor} if ack.accepted and ack.value['hit'] else set())))
    result = None
    packets = []
    changes = {}
    if ack.accepted:
        plan = ack.value['plan']
        result = finish_source(source, plan, target_facts=ack.value['target_facts'], player_hit_actors=hits)
        changes = dict(result.changes)
        from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
        raw = wave.raw
        hit = plan['hits'][0]
        if hit['hit'] and plan['damage'] > 0:
            raw = append_damage_feedback(raw, [damage_row(actor, plan)])
        packets = [raw, build_unit_powers(actor, hp=plan['new_hp'], dingli=plan['new_dingli'])]
        if plan['killed']:
            packets.append(build_unit_dead(actor, timestamp=int(service.host.store.wall_clock())))
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.changsheng_right is not wave:
            raise ValueError('掠瑶台来源范围队列改变')
        if result is None:
            validate_source(source, stage='settle')
        else:
            validate_result(result)

    def install():
        if result is not None:
            service.entry.state = copy.deepcopy(result.state)
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
            service.host.rng.setstate(ack.value['after_rng'])
        service.sources.pop(request.key)
        service.raw.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        updated = replace(wave, index=wave.index + 1, hits=hits)
        if updated.index >= len(updated.targets):
            wave.phase['done'] = True
            wave.cast['hit'] = True
            service.changsheng_right = None
        else:
            service.changsheng_right = updated
        if ack.accepted and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
