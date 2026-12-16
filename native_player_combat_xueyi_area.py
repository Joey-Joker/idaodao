"""未满破军的敌对真人范围选择与按实际命中人数报价。"""
from dataclasses import dataclass, replace
import math

from native_dungeon_damage import damage_row
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

ROOT = 11141022
LEAVES = (11141022, 11141024, 11141025)
# _knack_deco_groups stores the iSkillDecoID, not the Knack iKnackID.
POJUN_GROUP = 11241009
WUQU_GROUP = 11241011
KEY = 'xueyi-weiman-player:'
WIDTH_CM = 440
HEIGHT_CM = 300
POLICY = ('LOCAL 未满之痕·破军：只按本段实际命中的敌对真人数计增伤；'
          '每名额外真人+10%，最多+50%；同一原命中结果先探测后结算')


@dataclass(frozen=True)
class Wave:
    phase: dict
    cast: dict
    raw: bytes
    origin: tuple
    direction: float
    length: float
    enhanced: bool
    targets: tuple
    rng: tuple
    contacts: tuple = ()
    hits: tuple = ()
    feedback: tuple = ()
    source_hit: tuple | None = None
    applying: bool = False
    payload: dict | None = None


def multiplier(player_count):
    if type(player_count) is not int or player_count < 1:
        raise ValueError('未满破军需要正整数实际命中真人数')
    return 1 + min(.5, .1 * (player_count - 1))


def damage_factor(profile, player_count):
    return multiplier(player_count) if POJUN_GROUP in profile.get('_knack_deco_groups', ()) else 1.


def wuqu_suppression(profile, facts):
    return (WUQU_GROUP in profile.get('_knack_deco_groups', ())
            and facts['xueyi_area_enhanced'] and facts['xueyi_area_stage'] == 'apply'
            and facts['target_count'] == 1)


def expected_node(profile, actor, clock, skill, facts):
    if (facts.get('xueyi_area_policy') != POLICY or facts['root'] != ROOT or facts['phase'] != skill
            or skill != ROOT or type(facts['ordinal']) is not int or not 1 <= facts['ordinal'] <= 3
            or type(facts['xueyi_area_enhanced']) is not bool
            or facts['xueyi_area_width'] != WIDTH_CM or facts['xueyi_area_height'] != HEIGHT_CM):
        raise ValueError('未满真人伤害目录必须绑定原签名范围事实')
    expected_length = 850 if facts['xueyi_area_enhanced'] and facts['ordinal'] == 3 else 650
    if facts['xueyi_area_length'] != expected_length:
        raise ValueError('未满真人目录长度与原阶段诀要事实不符')
    from native_player_combat_weiming import reader
    entry = reader(profile, actor, clock)
    row = entry.stage_row(ROOT, skill)
    from native_xueyi_description_source import sources
    row['words'][24:29] = list(sources()[LEAVES[facts['ordinal'] - 1]])
    row['selection'].update(range=expected_length,
                            distanceMax=math.ceil(math.hypot(expected_length, WIDTH_CM / 2, HEIGHT_CM)))
    from native_career_phase_sources import catalog
    return catalog(entry, row)[0]['nodes'][str(skill)]


def contains(origin, position, direction, length, width=WIDTH_CM, height=HEIGHT_CM):
    if position[3] != origin[3] or abs(position[2] - origin[2]) > height:
        return False
    from native_career_target_registry import in_horizontal_rectangle
    return in_horizontal_rectangle(origin, position, direction, length, width)


def _key(flow, generation, ordinal, actor, contact):
    return f'{KEY}{flow}:{generation}:{ordinal}:{actor}' + (':contact' if contact else '')


def _row(service, phase, context):
    from native_career_sequence import resolve_phase_row

    row = resolve_phase_row(service.entry, phase, context)
    meta = row.get('_current_xueyi_description')
    if (phase['root'] != ROOT or phase['skill'] != ROOT or meta is None
            or type(phase['ordinal']) is not int or not 1 <= phase['ordinal'] <= 3
            or meta['source_leaf'] != LEAVES[phase['ordinal'] - 1]
            or meta['last'] != (phase['ordinal'] == 3)):
        raise ValueError('未满真人范围须绑定当前已付款原技能阶段')
    selection = row['selection']
    expected = (650 + (200 if meta['enhanced'] and phase['ordinal'] == 3 else 0))
    if (selection.get('range') != expected or meta['length'] != expected
            or meta['width'] != WIDTH_CM or meta['height'] != HEIGHT_CM):
        raise ValueError('未满真人范围与本段已付款矩形不符')
    return meta


def _inside(wave, position):
    return contains(wave.origin, position, wave.direction, wave.length)


def _visible_targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, duel, sides in relations.combat_opponents(service.lease):
        try:
            grant = relations.authorize(service.lease, peer.actor, root=ROOT, flow=wave.phase['flow'], requires_selection=False)
        except (Rejected, TeamRejected):
            continue
        relations.grants.pop(grant.token)
        if grant.target_snapshot.context['powers'][0][0] <= 0:
            continue
        if _inside(wave, grant.target_snapshot.context['position']):
            targets.append((peer.actor, peer, duel, sides))
    return tuple(targets)


def begin(service, packet, phase, cast, relation, context):
    entry = service.entry
    if (entry.profile.get('_description_semantics_enabled') is not True
            or entry.profile['id'] != 11 or ROOT not in entry.profile['skills']):
        return None
    if service.xueyi_area is not None:
        raise TransferRejected('前一未满真人范围阶段尚未结算')
    direction = cast['request']['caster_direction']
    if type(direction) not in (int, float) or not math.isfinite(direction):
        raise ValueError('未满原施放方向不可用')
    origin = tuple(context['position'])
    meta = _row(service, phase, context)
    wave = Wave(phase, cast, bytes(packet), origin, direction, meta['length'], meta['enhanced'],
                (), service.host.rng.getstate())
    relations = service.manager.relations
    relations.grants.pop(relation.token, None)
    targets = _visible_targets(service, wave)
    selected = next((row for row in targets if row[0] == relation.target.actor), None)
    if selected is None:
        raise TransferRejected('未满选中敌对真人不在本段原矩形范围')
    service.xueyi_area = replace(wave, targets=targets)
    return list(advance(service))


def source_facts(service, phase, facts):
    from native_career_sister_runtime import augment

    facts = augment(service.host, service.entry, facts)
    facts = dict(facts, current_weiman_range_applied=True, weiman_control_on_receiver=True)
    wave = service.xueyi_area
    if wave is None:
        return facts
    if wave.phase is not phase or facts['root'] != ROOT or facts['phase'] != phase['skill']:
        raise ValueError('未满真人事实须绑定队首已付款阶段')
    count = len(wave.contacts) if wave.applying else 1
    return dict(facts, target_count=count, target_player_count=count, player_target_count=count,
                xueyi_area_policy=POLICY, xueyi_area_origin=wave.origin,
                xueyi_area_direction=wave.direction, xueyi_area_length=wave.length,
                xueyi_area_width=WIDTH_CM, xueyi_area_height=HEIGHT_CM,
                xueyi_area_enhanced=wave.enhanced, current_weiman_enhanced=wave.enhanced,
                xueyi_area_stage='apply' if wave.applying else 'contact')


def validate_target_facts(facts, context):
    expected_length = 850 if facts['xueyi_area_enhanced'] and facts['ordinal'] == 3 else 650
    if (facts.get('xueyi_area_policy') != POLICY
            or facts['root'] != ROOT or facts['phase'] != ROOT
            or type(facts['ordinal']) is not int or not 1 <= facts['ordinal'] <= 3
            or facts['position'] != facts['xueyi_area_origin']
            or type(facts['xueyi_area_enhanced']) is not bool
            or len(facts['xueyi_area_origin']) != 4
            or type(facts['xueyi_area_direction']) not in (int, float)
            or not math.isfinite(facts['xueyi_area_direction'])
            or facts['xueyi_area_length'] != expected_length
            or facts['xueyi_area_width'] != WIDTH_CM
            or facts['xueyi_area_height'] != HEIGHT_CM
            or not contains(facts['xueyi_area_origin'], context['position'],
                            facts['xueyi_area_direction'], facts['xueyi_area_length'])):
        raise TransferRejected('未满目标已离开本段原前方矩形')


def validate_request(service, relation, request):
    facts = request.payload['source']['facts']
    probe = request.payload.get('pojun_probe') is True
    contact_token = request.payload.get('pojun_apply')
    count = facts['target_player_count']
    if (relation.root != ROOT or facts['root'] != ROOT or facts['phase'] != ROOT
            or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
            or facts['scope'] != tuple(relation.source_snapshot.context['scope'])
            or facts['generation'] != relation.source_snapshot.generation
            or request.key != _key(relation.flow, facts['generation'], facts['ordinal'], relation.target.actor, probe)
            or facts['xueyi_area_policy'] != POLICY
            or facts['xueyi_area_stage'] != ('contact' if probe else 'apply')
            or type(count) is not int or count < 1
            or count != facts['target_count'] or count != facts['player_target_count']
            or probe != (contact_token is None) or probe and count != 1):
        raise ValueError('未满真人请求的技能、阶段、目标或人数事实改变')
    validate_target_facts(facts, relation.target_snapshot.context)
    if contact_token is not None:
        _contact(service, request, contact_token)
    if service.lease is relation.source:
        wave = service.xueyi_area
        if wave is None:
            raise ValueError('未满请求缺少源方范围队列')
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        source = service.sources[request.key]
        validate_source(source)
        expected_rng = wave.rng
        if not probe:
            selected = wave.targets[0]
            contact = service.manager.transfers.jobs[selected[4]]
            service.manager.transfers._check(contact)
            expected_rng = contact.request.payload['rng']
        if (wave.phase['flow'] != facts['flow']
                or wave.phase['generation'] != facts['generation']
                or wave.phase['ordinal'] != facts['ordinal']
                or wave.phase['skill'] != facts['phase'] or wave.applying is probe
                or wave.payload != request.payload or request.deadline != wave.phase['expires']
                or request.payload['source'] != _encode_source(source)
                or request.payload['source_snapshot'] != relation.source_snapshot.signature
                or request.payload['rng'] != expected_rng
                or not probe and (facts['target_player_count'] != len(wave.contacts)
                                  or request.payload.get('pojun_apply') != wave.targets[0][4])):
            raise ValueError('未满请求脱离当前原阶段或原范围队列')


def _contact(service, request, token):
    original = service.manager.transfers.jobs[token]
    service.manager.transfers._check(original)
    contact = original.request
    if (original.status != 'settled' or not original.contact_verified or not original.ack.value['hit']
            or contact.source is not request.source or contact.target is not request.target
            or contact.key != request.key + ':contact' or contact.payload['rng'] != request.payload['rng']):
        raise ValueError('未满伤害结算必须沿用同阶段同受方的原命中接触')


def _submit(service, wave, selected):
    from native_player_combat_phase import prepare_source
    from native_player_combat_service import _encode_source

    actor, lease, duel, sides = selected[:4]
    phase = wave.phase
    relations = service.manager.relations
    service.c.fashion_youyu.publish_current()
    relation = relations.authorize(service.lease, actor, root=ROOT, flow=phase['flow'], requires_selection=False)
    key = _key(phase['flow'], phase['generation'], phase['ordinal'], actor, not wave.applying)
    service.relations[actor] = relation
    submitted = False
    try:
        if (relation.target is not lease or relation.duel != duel or relation.battlefield != sides):
            raise TransferRejected('未满真人受方交战关系已经改变')
        context = service.context(ROOT, phase['flow'], actor)
        if tuple(context['position']) != wave.origin or not _inside(wave, context['target_position']):
            raise TransferRejected('未满施放姿态或目标范围已经改变')
        source = prepare_source(service.host, service.entry, phase, context)
        source_data = _encode_source(source)
        rng = wave.rng
        extra = dict(pojun_probe=True)
        if wave.applying:
            contact_token = selected[4]
            original = service.manager.transfers.jobs[contact_token]
            service.manager.transfers._check(original)
            rng = original.request.payload['rng']
            extra = dict(pojun_apply=contact_token)
        payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                       source=source_data, rng=rng, key=key, **extra)
        service.sources[key] = source
        service.xueyi_area = replace(wave, payload=payload)
        service.tx.submit(key, relation.target, payload, deadline=phase['expires'])
        submitted = True
    finally:
        if not submitted:
            service.xueyi_area = wave
            service.sources.pop(key, None)
            relations.grants.pop(relation.token, None)


def advance(service):
    wave = service.xueyi_area
    if wave is None or service.tx.blocked:
        return ()
    if not wave.targets and not wave.applying and wave.contacts:
        wave = replace(wave, applying=True, targets=wave.contacts, payload=None)
        service.xueyi_area = wave
    while wave.targets and service.entry.clock() < wave.phase['expires']:
        selected = wave.targets[0]
        try:
            _submit(service, wave, selected)
        except (Rejected, TeamRejected, TransferRejected) as error:
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return ()
            service.host.emit('player_xueyi_area_peer_excluded', flow=wave.phase['flow'], reason=str(error))
            previous = service.relations.pop(selected[0], None)
            if previous is not None:
                service.manager.relations.grants.pop(previous.token, None)
            wave = replace(wave, targets=wave.targets[1:])
            service.xueyi_area = wave
        else:
            return ()
    if wave.applying:
        if wave.targets:
            return ()
    from native_dungeon_packets import append_damage_feedback
    service.host.rng.setstate(wave.rng)
    wave.phase['done'] = True
    wave.cast['hit'] = True
    service.xueyi_area = None
    return (append_damage_feedback(wave.raw, wave.feedback) if wave.feedback else wave.raw,)


def settle(service, request, ack):
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_player_combat_phase import finish_source, validate_result, validate_source

    service.tx.validate_ack(request, ack)
    wave = service.xueyi_area
    if wave is None or wave.payload != request.payload or not wave.targets:
        raise ValueError('未满真人回执不属于当前范围队列')
    selected = wave.targets[0]
    actor = request.target.actor
    if actor != selected[0] or wave.phase is not service.sources[request.key].phase:
        raise ValueError('未满真人回执不属于当前阶段队首目标')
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
            raise ValueError('未满真人伤害改变已确认的原命中结果')
        updated = replace(updated, hits=(*wave.hits, actor),
                          source_hit=wave.source_hit or
                          (service.sources[request.key], plan, ack.value['target_facts']))
        if plan['damage'] > 0:
            updated = replace(updated, feedback=(*wave.feedback, damage_row(actor, plan)))
        packets.append(build_unit_powers(actor, hp=plan['new_hp'], dingli=plan['new_dingli']))
        if plan['killed']:
            packets.append(build_unit_dead(actor, timestamp=int(service.host.store.wall_clock())))
    if wave.applying and not updated.targets and updated.source_hit is not None:
        hit_source, hit_plan, hit_facts = updated.source_hit
        result = finish_source(hit_source, hit_plan, target_facts=hit_facts,
                               player_hit_actors=tuple(updated.hits))
        changes = dict(result.changes)
        if changes:
            packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.xueyi_area is not wave or wave.payload != request.payload:
            raise ValueError('未满真人回执安装前范围队列改变')
        if result is None:
            validate_source(service.sources[request.key], stage='settle')
        else:
            validate_result(result)

    def install():
        if result is not None:
            service.entry.state = result.state
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
        service.xueyi_area = updated
        service.sources.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and not probe and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        if ack.accepted and not probe:
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
