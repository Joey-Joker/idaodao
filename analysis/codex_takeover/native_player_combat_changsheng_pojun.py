"""沐火归灵无伤害击飞与无·烬劫真人多人凤仪及伤害结算。"""
from dataclasses import dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_changsheng_mechanics import BASIC, CORE, LOCAL_RULES
from native_player_combat_transfer import Prepared, TransferRejected

KEY = 'changsheng-core:'
WUJIN_KEY = 'changsheng-wujin:'
POLICY = ('LOCAL 沐火归灵原2700ms蓄力后500cm击飞，不结算伤害；控制1秒；'
          'ACK队列最多保留5秒；无·烬劫沿已付款原11150004矩形和明示2倍系数；'
          'szKnackTips多人奖励每额外真人恢复5凤仪、最多25；SetDecoTips伤害倍率为LOCAL每额外真人10%、最多50%；'
          '伤害只对同次施放实际命中且去重的敌对真人计数')


@dataclass(frozen=True)
class Wave:
    cast: dict
    phase: dict
    raw: bytes
    origin: tuple
    direction: float
    geometry: dict | None
    targets: tuple
    deadline: float
    index: int = 0
    hits: tuple = ()
    contacts: tuple = ()
    rng: tuple | None = None
    applying: bool = False
    payload: dict | None = None


def enabled(entry):
    return entry.profile.get('_description_semantics_enabled') is True and entry.profile['id'] == 12


def _key(wave, actor, *, contact=False):
    p = wave.phase
    key = f'{KEY if p["root"] == CORE else WUJIN_KEY}{p["flow"]}:{p["generation"]}:{actor}'
    return key + (':contact' if contact else '')


def _inside(wave, position):
    if wave.phase['root'] == CORE:
        return position[3] == wave.origin[3] and math.dist(position[:3], wave.origin[:3]) <= 500
    from native_player_combat_changsheng_burst import _center, _inside as rectangle_inside
    return rectangle_inside(wave.geometry, wave.origin,
        _center(wave.origin, wave.geometry, wave.direction), wave.direction, position)


def _paid(service, wave):
    entry, phase, cast = service.entry, wave.phase, wave.cast
    root = phase['root']
    if (service.host.casts.get((root, phase['flow'])) is not cast or cast.get('charged') is not True
            or cast.get('entry_controller') != id(entry)
            or cast.get('entry_generation') != phase['generation']
            or entry.generation != phase['generation'] or not any(p is phase for p in entry.issued.values())
            or phase['valid'] is not True or phase['kind'] != 'default'):
        raise TransferRejected('长生破军必须绑定当前实际已付款阶段')
    own = entry.state['career_semantics']['12']
    identity = f'{root}:{phase["flow"]}:{phase["generation"]}'
    meta = own['statuses']['cast:' + identity]
    if root == CORE:
        if (phase['skill'] != CORE or meta['branch'] != 'base'
                or 'once:activate:' + identity not in own['once']):
            raise TransferRejected('沐火归灵必须已完成本次实际蓄力并提交凤灵')
    elif (root != BASIC or phase['skill'] != 11150004 or phase['ordinal'] != 1
          or phase['last'] is not True or phase.get('done') or cast.get('hit')
          or meta['branch'] != 'wujin' or not meta['fengling']):
        raise TransferRejected('无·烬劫必须来自凤灵唯一已付款第三式')


def _targets(service, wave):
    relations = service.manager.relations
    targets = []
    for peer, _, _ in relations.combat_opponents(service.lease):
        try:
            relation = relations.authorize(service.lease, peer.actor,
                root=wave.phase['root'], flow=wave.phase['flow'], requires_selection=False)
        except (ValueError, TransferRejected):
            continue
        relations.grants.pop(relation.token, None)
        if _inside(wave, tuple(relation.target_snapshot.context['position'])):
            targets.append(peer.actor)
    return tuple(sorted(set(targets)))


def _record_core(service):
    entry = service.entry
    if not enabled(entry) or service.changsheng_pojun is not None or service.tx.blocked:
        return
    own = (entry.state or {}).get('career_semantics', {}).get('12', {})
    for (root, flow), cast in tuple(service.host.casts.items()):
        if root != CORE or cast.get('player_changsheng_core_recorded'):
            continue
        generation = cast.get('entry_generation')
        identity = f'{CORE}:{flow}:{generation}'
        if ('once:activate:' + identity not in own.get('once', ())
                or cast.get('entry_controller') != id(entry) or generation != entry.generation):
            continue
        meta = own['statuses'].get('cast:' + identity)
        if meta is None or meta['branch'] != 'base':
            continue
        phase = next((p for p in entry.issued.values() if p['root'] == CORE
            and p['flow'] == flow and p['generation'] == generation and p['kind'] == 'default'), None)
        if phase is None:
            continue
        service.c.fashion_youyu.publish_current()
        context = service.c.fashion_youyu.tx.context()
        wave = Wave(cast, phase, b'', tuple(context['position']), 0., None, (), entry.clock() + 5)
        _paid(service, wave)
        wave = replace(wave, targets=_targets(service, wave))
        cast['player_changsheng_core_recorded'] = True
        service.changsheng_pojun = wave
        return


def preflight(service):
    from native_career_missing_selection import _fengling
    active = _fengling(service.entry, tuple(service.c.fashion_youyu.tx.context()['scope']))
    stance = service.entry.state.get('career_semantics', {}).get('12', {}).get('statuses', {}).get('fengling', {})
    if not enabled(service.entry) or not active or not stance.get('wujin_remaining'):
        raise TransferRejected('当前真人御凰斩入口只接受凤灵尚未使用的无·烬劫')


def begin(service, packet, phase, cast, relation, context):
    from native_career_sequence import resolve_phase_row
    from native_career_area_owner import geometry
    shape = geometry(resolve_phase_row(service.entry, phase, context))
    if (shape['shape'] != 'rectangle' or shape['method'] != 2 or shape['modelType'] != 4
            or shape['direction'] != 2 or not shape['complete_raw']):
        raise ValueError('无·烬劫必须使用原已封存第三式矩形')
    wave = Wave(cast, phase, bytes(packet), tuple(context['position']),
        float(cast['request']['caster_direction']), shape, (), phase['expires'],
        rng=service.host.rng.getstate())
    _paid(service, wave)
    wave = replace(wave, targets=_targets(service, wave))
    if relation.target.actor not in wave.targets:
        raise TransferRejected('无·烬劫原选中目标不在本次矩形内')
    service.manager.relations.grants.pop(relation.token, None)
    service.changsheng_pojun = wave
    return advance(service)


def source_facts(entry, phase, facts):
    service = entry._career_cast_owner.c.player_combat
    wave = service.changsheng_pojun
    if wave is None or wave.phase is not phase:
        raise ValueError('无·烬劫来源必须绑定本次已付款范围队列')
    _paid(service, wave)
    from native_career_sequence import phase_context
    # 阶段倍率只从既有签发序列读取，不另造服务端系数。
    _, projected = phase_context(entry, phase, facts)
    if projected['sequence_damage_multiplier'] != LOCAL_RULES['wujin_damage_multiplier']:
        raise ValueError('无·烬劫已付款阶段倍率改变')
    count = len(wave.contacts) if wave.applying else 1
    return dict(facts, input_segment=3, sequence_damage_multiplier=projected['sequence_damage_multiplier'],
        primary_area_geometry=copy.deepcopy(wave.geometry), changsheng_pojun_policy=POLICY,
        changsheng_pojun_origin=wave.origin, changsheng_pojun_direction=wave.direction,
        changsheng_pojun_stage='apply' if wave.applying else 'contact',
        player_target_count=count, target_player_count=count, target_count=count)


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    if (request.payload['source'].get('facts') != facts
            or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or request.key != request.payload['key']
            or relation.root != BASIC or facts.get('root') != BASIC
            or facts.get('phase') != 11150004 or facts.get('flow') != relation.flow
            or facts.get('generation') != relation.source_snapshot.generation
            or facts.get('target') != relation.target.actor
            or facts.get('input_segment') != 3 or facts.get('sequence_damage_multiplier') != 2
            or facts.get('changsheng_pojun_policy') != POLICY
            or facts.get('changsheng_pojun_stage') not in ('contact', 'apply')
            or facts.get('player_target_count') != facts.get('target_player_count')
            or facts.get('target_count') != facts.get('target_player_count')
            or type(facts.get('target_player_count')) is not int
            or facts['target_player_count'] < 1):
        raise TransferRejected('无·烬劫必须绑定实际已付款的第三式ACK')
    return facts


def validate_target_facts(facts, context):
    if (facts.get('changsheng_pojun_policy') != POLICY or facts.get('root') != BASIC
            or facts.get('phase') != 11150004 or facts.get('input_segment') != 3
            or facts.get('sequence_damage_multiplier') != 2
            or facts.get('changsheng_pojun_stage') not in ('contact', 'apply')
            or type(facts.get('target_player_count')) is not int or facts['target_player_count'] < 1
            or facts.get('target_count') != facts['target_player_count']
            or facts.get('player_target_count') != facts['target_player_count']):
        raise TransferRejected('无·烬劫实际第三式事实改变')
    from native_player_combat_changsheng_burst import _center, _inside as rectangle_inside
    origin = tuple(facts['changsheng_pojun_origin']); shape = facts['primary_area_geometry']
    direction = facts['changsheng_pojun_direction']; position = tuple(context['position'])
    if not rectangle_inside(shape, origin, _center(origin, shape, direction), direction, position):
        raise TransferRejected('无·烬劫目标已离开本次原矩形范围')


def expected_node(profile, actor, clock, facts):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry = reader(profile, actor, clock)
    row = entry.stage_row(BASIC, 11150004)
    return catalog(entry, row)[0]['nodes'][str(row['id'])]


def bind_wujin_target(service, relation, request, prepared):
    from dataclasses import replace as dataclass_replace
    validate = prepared.validate
    facts = request.payload['source']['facts']
    position = tuple(relation.target_snapshot.context['position'])

    def validate_actual_area():
        validate()
        validate_target_facts(facts, dict(position=position))

    return dataclass_replace(prepared, validate=validate_actual_area)


def allowed(action, *, cast, facts):
    return cast and action == dict(kind='entry_branch', stage='wu_jinjie',
        original_source_root=BASIC, coefficient_leaf=11150004,
        local_damage_multiplier=LOCAL_RULES['wujin_damage_multiplier'],
        missing_original11151202=True, grant_hidden_permission=False, source_root=BASIC)


def _core_facts(service, wave, relation):
    p = wave.phase
    return dict(root=CORE, phase=CORE, flow=p['flow'], generation=p['generation'],
        scope=tuple(relation.source_snapshot.context['scope']), target=relation.target.actor,
        position=wave.origin, changsheng_pojun_policy=POLICY)


def advance(service):
    _record_core(service)
    wave = service.changsheng_pojun
    if wave is None or service.tx.blocked:
        return ()
    while service.entry.clock() < wave.deadline:
        if wave.index == len(wave.targets):
            if wave.phase['root'] != BASIC or wave.applying or not wave.contacts:
                break
            wave = replace(wave, targets=wave.contacts, index=0, applying=True)
            service.changsheng_pojun = wave
        selected = wave.targets[wave.index]
        actor = selected[0] if wave.applying else selected
        try:
            _paid(service, wave)
            service.c.fashion_youyu.publish_current()
            relation = service.manager.relations.authorize(service.lease, actor,
                root=wave.phase['root'], flow=wave.phase['flow'], requires_selection=False)
            service.relations[actor] = relation
            context = service.context(wave.phase['root'], wave.phase['flow'], actor)
            if tuple(context['position']) != wave.origin or not _inside(wave, tuple(context['target_position'])):
                raise TransferRejected('长生破军本次实际范围已改变')
            key = _key(wave, actor, contact=wave.phase['root'] == BASIC and not wave.applying)
            if wave.phase['root'] == CORE:
                from native_player_combat_phase import _sha
                source = dict(facts=_core_facts(service, wave, relation))
                service.sources[key] = (copy.deepcopy(service.entry.state), service.entry.serial,
                    service.entry.generation, copy.deepcopy(context['powers']), service.host.store.state,
                    _sha(service.entry.profile))
            else:
                from native_player_combat_phase import prepare_source
                from native_player_combat_service import _encode_source
                prepared = prepare_source(service.host, service.entry, wave.phase, context)
                service.sources[key] = prepared
                source = _encode_source(prepared)
            rng = wave.rng if not wave.applying else service.manager.transfers.jobs[selected[1]].request.payload['rng']
            payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                source=source, key=key, rng=rng)
            if wave.phase['root'] == BASIC:
                payload.update(dict(pojun_probe=True) if not wave.applying else dict(pojun_apply=selected[1]))
            service.raw[key] = wave.raw
            service.changsheng_pojun = replace(wave, payload=payload)
            try:
                service.tx.submit(key, relation.target, payload, deadline=wave.deadline)
            except Exception:
                service.sources.pop(key); service.raw.pop(key)
                service.changsheng_pojun = wave
                raise
            return ()
        except (TransferRejected, ValueError) as error:
            from native_player_combat_relation import Rejected
            if not isinstance(error, (TransferRejected, Rejected)):
                raise
            relation = service.relations.pop(actor, None)
            if relation is not None:
                service.manager.relations.grants.pop(relation.token, None)
            wave = replace(wave, index=wave.index + 1)
            service.changsheng_pojun = wave
    if wave.phase['root'] == BASIC and wave.applying:
        service.host.rng.setstate(wave.rng)
    if wave.phase['root'] == BASIC:
        wave.phase['done'] = True; wave.cast['hit'] = True
    service.changsheng_pojun = None
    return ()


def validate_request(service, relation, request):
    facts = request.payload['source']['facts']
    probe = request.payload.get('pojun_probe') is True
    contact_token = request.payload.get('pojun_apply')
    if (request.payload['source_snapshot'] != relation.source_snapshot.signature
            or facts['changsheng_pojun_policy'] != POLICY or relation.root not in (CORE, BASIC)
            or facts['root'] != relation.root or facts['flow'] != relation.flow
            or facts['generation'] != relation.source_snapshot.generation
            or facts['target'] != relation.target.actor):
        raise TransferRejected('长生破军 Request 来源或实际受方改变')
    if relation.root == CORE:
        position = tuple(relation.target_snapshot.context['position'])
        origin = tuple(facts['position'])
        if position[3] != origin[3] or math.dist(position[:3], origin[:3]) > 500:
            raise TransferRejected('沐火归灵实际受方已离开500cm击飞范围')
    else:
        if (probe != (contact_token is None)
            or facts.get('changsheng_pojun_stage') != ('contact' if probe else 'apply')):
            raise TransferRejected('无·烬劫接触与伤害人数事实不符')
        from native_player_combat_changsheng_burst import _center, _inside as rectangle_inside
        shape = facts['primary_area_geometry']; origin = tuple(facts['changsheng_pojun_origin'])
        direction = facts['changsheng_pojun_direction']
        if not rectangle_inside(shape, origin, _center(origin, shape, direction), direction,
                                tuple(relation.target_snapshot.context['position'])):
            raise TransferRejected('无·烬劫实际受方已离开本次矩形')
    if service.lease is not relation.source:
        return
    wave = service.changsheng_pojun
    if (wave is None or wave.payload != request.payload or wave.index >= len(wave.targets)
            or (wave.targets[wave.index][0] if wave.applying else wave.targets[wave.index]) != request.target.actor
            or relation.root == BASIC and wave.applying == probe
            or relation.root == BASIC and facts.get('target_player_count') != (1 if probe else len(wave.contacts))
            or request.key != _key(wave, request.target.actor, contact=probe)
            or request.deadline != wave.deadline):
        raise ValueError('长生破军 Request 不属于当前付款范围队列')
    _paid(service, wave)
    if relation.root == CORE:
        if facts != _core_facts(service, wave, relation):
            raise ValueError('沐火归灵无伤害控制来源改变')
        _validate_core_source(service, request.key)
    else:
        if not probe:
            contact = service.manager.transfers.jobs[contact_token]
            service.manager.transfers._check(contact)
            if (contact.status != 'settled' or not contact.contact_verified or not contact.ack.value['hit']
                    or contact.request.source is not request.source or contact.request.target is not request.target
                    or contact.request.key != _key(wave, request.target.actor, contact=True)
                    or contact.request.payload['rng'] != request.payload['rng']
                    or contact_token != wave.targets[wave.index][1]):
                raise TransferRejected('无·烬劫伤害必须沿用同目标的实际命中接触')
        from native_player_combat_phase import validate_source
        from native_player_combat_service import _encode_source
        source = service.sources[request.key]
        validate_source(source)
        if request.payload['source'] != _encode_source(source):
            raise ValueError('无·烬劫原已付款来源改变')


def _validate_core_source(service, key):
    from native_player_combat_phase import _sha
    state, serial, generation, powers, store, profile = service.sources[key]
    actual = dict(service.host.c.active[1].bag.effect_handler.powers)
    actual.update(service.host.store.state.powers)
    if (service.entry.state != state or service.entry.serial != serial
            or service.entry.generation != generation or service.host.store.state is not store
            or {i: tuple(v) for i, v in actual.items()} != {i: tuple(v) for i, v in powers.items()}
            or _sha(service.entry.profile) != profile):
        raise ValueError('沐火归灵回执之前源状态改变')


def prepare_core_target(service, relation, request):
    from native_player_combat_control import _array_ward, _immune_lease, _stage_spec, _install_layers, superarmor
    from native_taibai_player_poxue_effects import suppresses_control_output
    from native_raid_actor_protocol import build_stop
    validate_request(service, relation, request)
    entry = service.entry; context = relation.target_snapshot.context
    scope = tuple(context['scope']); wire = tuple(context['wire_position']); now = entry.clock()
    base = entry.fresh_state(scope); state = copy.deepcopy(base); clone = copy.copy(entry); packets = []
    source = relation.source_snapshot
    immune = (suppresses_control_output(source.state, relation.source.actor, source.context['scope'], now)
        or _immune_lease(entry, state, scope, now) or superarmor(entry, state, scope, now)
        or _array_ward(service.host, entry, scope, context['position'], now))
    applied = not immune and _stage_spec(clone, state, packets, relation, scope, now, request.token,
        ('knockup', 'knockup', 1004, round(LOCAL_RULES['control_seconds'] * 1000), ':changsheng-core'))
    if applied:
        packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))

    def validate():
        relation.service.validate(relation, service.lease)
        validate_request(service, relation, request)

    def install():
        if applied:
            if entry.scope != scope or entry.state is None:
                entry.scope, entry.state = scope, copy.deepcopy(base)
            _install_layers(entry, service.host, scope, base, state, clone.serial, ('knockup',), now, wire)
            entry.cancel('player_changsheng_core_knockup')
        service.c.fashion_youyu.publish_current()

    return Prepared(copy.deepcopy(service.host.store.state), validate, install,
        dict(request=request.token, applied=bool(applied)), tuple(packets))


def settle(service, request, ack):
    service.tx.validate_ack(request, ack)
    wave = service.changsheng_pojun
    probe = request.payload.get('pojun_probe') is True
    if (wave is None or wave.payload != request.payload or request.key != _key(
            wave, request.target.actor, contact=wave.phase['root'] == BASIC and probe)):
        raise ValueError('长生破军回执不属于当前实际目标')
    root = wave.phase['root']; actor = request.target.actor
    hit = ack.accepted and (ack.value['applied'] if root == CORE else ack.value['hit'])
    hits = tuple(sorted(set(wave.hits) | ({actor} if hit and not probe else set())))
    packets = []; changes = {}; result = None; state = None; batch = None
    if root == CORE:
        _validate_core_source(service, request.key)
        if ack.accepted:
            if ack.value['request'] != request.token:
                raise ValueError('沐火归灵受方 ACK 身份改变')
            from native_career_mechanic_dispatch import Builder
            before, _, _, powers, _, _ = service.sources[request.key]
            facts = dict(request.payload['source']['facts'], powers=powers, now=service.entry.clock(),
                event_id='player-core:' + request.token, ordinal=1, hit=bool(hit), damage=0,
                player_target_count=len(hits), target_is_player=True, in_combat=True)
            builder = Builder(service.entry.profile, before, facts)
            builder.add('hit'); batch = builder.finish()
            from native_player_combat_phase import _allowed
            _allowed(batch, root=CORE, facts=facts)
            changes = batch.power_changes(); state = builder.state
    elif ack.accepted and probe:
        if wave.applying or wave.index >= len(wave.targets) or wave.targets[wave.index] != actor:
            raise ValueError('无·烬劫命中接触不属于当前队首')
    elif ack.accepted:
        if not ack.value['plan']['hits'][0]['hit']:
            raise ValueError('无·烬劫应用阶段改变已确认的原命中')
        from native_player_combat_phase import finish_source
        result = finish_source(service.sources[request.key], ack.value['plan'],
            target_facts=ack.value['target_facts'], player_hit_actors=hits)
        changes = dict(result.changes); state = result.state
        from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
        plan = ack.value['plan']; raw = wave.raw; impact = plan['hits'][0]
        if impact['hit'] and plan['damage'] > 0:
            raw = append_damage_feedback(raw, [damage_row(actor, plan)])
        packets.extend((raw, build_unit_powers(actor, hp=plan['new_hp'], dingli=plan['new_dingli'])))
        if plan['killed']:
            packets.append(build_unit_dead(actor, timestamp=int(service.host.store.wall_clock())))
    if changes:
        from native_dungeon_packets import build_unit_powers
        packets.append(build_unit_powers(service.entry.actor, powers=changes))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.changsheng_pojun is not wave:
            raise ValueError('长生破军回执队列改变')
        _paid(service, wave)
        if root == CORE:
            _validate_core_source(service, request.key)
            if batch is not None:
                batch.validate(service.entry.profile, service.sources[request.key][0], facts)
        elif probe:
            from native_player_combat_phase import validate_source
            validate_source(service.sources[request.key], stage='settle')
        else:
            from native_player_combat_phase import validate_source, validate_result
            if result is None:
                validate_source(service.sources[request.key], stage='settle')
            else:
                validate_result(result)

    def install():
        if state is not None:
            service.entry.state = copy.deepcopy(state)
            service.host.c.active[1].bag.effect_handler.powers.update(changes)
        rng = wave.rng
        if root == BASIC and probe and ack.accepted:
            rng = ack.value['after_rng']
            service.host.rng.setstate(rng)
        service.sources.pop(request.key); service.raw.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        contacts = wave.contacts
        if root == BASIC and probe and ack.accepted and ack.value['hit']:
            contacts = (*contacts, (actor, request.token))
        updated = replace(wave, index=wave.index + 1, hits=hits, contacts=contacts, rng=rng, payload=None)
        if updated.index >= len(updated.targets):
            if root == BASIC and not updated.applying and updated.contacts:
                updated = replace(updated, targets=updated.contacts, index=0, applying=True)
                service.changsheng_pojun = updated
            elif root == BASIC:
                wave.phase['done'] = True; wave.cast['hit'] = True
                service.changsheng_pojun = None
            else:
                service.changsheng_pojun = None
        else:
            service.changsheng_pojun = updated
        if root == BASIC and not probe and ack.accepted and ack.value['plan']['duel_defeat']:
            service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), changes)
