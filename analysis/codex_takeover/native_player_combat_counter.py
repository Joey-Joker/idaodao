"""已提交的真人来袭可签发一次上善反击，由原攻击者的连接计算和保存。"""
from dataclasses import asdict, dataclass, replace
import math

from native_career_counter_owner import _catalog, shangshan_counter_blocker
from native_career_damage_modifiers import bind
from native_career_mechanic_dispatch import Builder
from native_dungeon_damage import player_from_profile, damage_row
from native_player_combat_relation import Rejected
from native_player_combat_skills import SHANGSHAN
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

PHASE = 'paid-shangshan-counter'
FEATURES = frozenset(('shangshan.counter', 'shangshan.counter_control', 'shangshan.jingangsui_backstep'))


@dataclass(frozen=True)
class Retreat:
    ticket: str
    scope: tuple
    origin: tuple
    direction: float
    points: tuple
    deadline: float


def split_actions(actions, actor):
    """跨连接动作由反向命中执行。原来袭仍保存本人的化解、若水和追打。"""
    counter = [a for a in actions if a.get('feature') == 'shangshan.counter']
    if not counter:
        return actions
    if (len(counter) != 1 or counter[0]['kind'] != 'delegate_mechanic'
        or counter[0]['target'] != actor or counter[0]['source_root'] != SHANGSHAN):
        raise ValueError('上善反击必须由本次原来袭指定')
    return [a for a in actions if a.get('feature') not in FEATURES]


def intent(transition, relation, plan):
    actions = transition.batch.actions
    reaction = next((a for a in actions if a.get('feature') == 'shangshan.counter'), None)
    if reaction is None:
        return None
    controller = transition.controller
    active = controller.player_guard
    status = transition.effects.state['career_semantics']['0']['statuses']['counter_damage']
    if (active is None or active.root != SHANGSHAN or relation.counter is not None
        or reaction['accepted_owner_cast'] != active.lease['cast_key']
        or status['owner_cast'] != active.lease['cast_key'] or status['target'] != relation.source.actor
        or transition.event_id != relation.request_token or not plan['hits'][0]['hit']):
        raise ValueError('上善反击缺少本次已付款守势与近身命中')
    suppress = any(a.get('feature') == 'shangshan.counter_control' and a['kind'] == 'control' for a in actions)
    from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_MARKER
    marker = transition.effects.state['buffs'].get(str(controller.entry.actor), {}).get(str(SHANGSHAN_COUNTER_MARKER))
    brace = bool(marker and marker.get('shangshan_counter_event') == transition.event_id)
    return dict(token=transition.event_id, flow=active.flow, generation=active.generation,
                armor=status['super_armor'], hit_at=plan['quoted_at'], suppress=suppress, brace=brace)


def _origin(relations, source, target, counter):
    origin = counter['origin']
    transfers = relations.transfers
    job = transfers.jobs.get(origin['token'])
    if job is None or job.status != 'settled' or not job.target_committed or not job.ack.accepted:
        raise TransferRejected('上善原近身来袭尚未结算')
    transfers._check(job)
    if (job.ack.value.get('counter') != origin or job.request.target.lease_token != source.token
        or job.request.source.lease_token != target.token or relations.registry.clock() >= counter['deadline']):
        raise TransferRejected('上善反击的原来袭身份或期限已变更')
    if counter['battlefield'] is None:
        if relations.members.get(source.token) != counter['duel'] or relations.members.get(target.token) != counter['duel']:
            raise TransferRejected('上善反击的原切磋已结束')
    else:
        transfers._live(job.request.source)
        transfers._live(job.request.target)
        try:
            sides = relations._battlefield(target, source)
        except Rejected as error:
            raise TransferRejected(str(error)) from error
        if sides != counter['battlefield']:
            raise TransferRejected('上善反击的原战场身份已变更')
    return job


def authorize(owner, counter):
    relations = owner.manager.relations
    origin = counter['origin']
    with relations.registry.lock:
        job = owner.manager.transfers.jobs.get(origin['token'])
        if job is None:
            raise TransferRejected('上善近身来袭已退休')
        target = owner.manager.transfers._live(job.request.source).lease
        _origin(relations, owner.lease, target, counter)
        snapshot = relations._snapshot(owner.lease)
        if snapshot.generation != origin['generation'] or snapshot.profile['id'] != 0:
            raise TransferRejected('上善付款 Entry 已更新')
        grant = relations.authorize(owner.lease, target.actor, root=SHANGSHAN, flow=origin['flow'])
        grant = replace(grant, counter=counter)
        relations.grants[grant.token] = grant
        return grant


def _pending_key(counter):
    return 'shangshan-counter:' + counter['origin']['token']


def validate_request(owner, relation, request):
    counter = relation.counter
    origin = counter['origin']
    if (request.key != _pending_key(counter) or request.payload['source_snapshot'] != relation.source_snapshot.signature
        or relation.root != SHANGSHAN or relation.flow != origin['flow']
        or relation.source_snapshot.generation != origin['generation'] or request.deadline != counter['deadline']):
        raise ValueError('上善反击 Request 与原守势不符')
    _origin(relation.service, relation.source, relation.target, counter)
    if owner.lease is relation.source:
        if request.payload['source'] != owner.counter_sources[request.key][0] or request.payload['rng'] != owner.host.rng.getstate():
            raise ValueError('上善反击源算术或随机状态已改变')


def _source(owner, relation):
    entry = owner.entry
    scope = tuple(relation.source_snapshot.context['scope'])
    context = dict(owner.context(SHANGSHAN, relation.flow, relation.target.actor),
                   generation=entry.generation, ordinal=1, phase=PHASE, now=relation.counter['origin']['hit_at'],
                   is_counterattack=True, event_id=_pending_key(relation.counter))
    builder = Builder(entry.profile, entry.state, context)
    builder.add('before_damage')
    values = builder.finish().modifiers
    data, leaf, _ = _catalog(entry, SHANGSHAN)
    powers = context['powers']
    caster = player_from_profile(entry.profile, entry.actor, hp=powers[0], dingli=powers[3], position=context['position'])
    caster = replace(entry.modify_combatant(caster, context=context), skill_catalog=data)
    career = bind(values, actor=entry.actor, target=relation.target.actor, root=SHANGSHAN, skill=leaf,
                  scope=scope, flow=relation.flow, generation=entry.generation, phase=PHASE)
    return dict(caster=asdict(caster), career=asdict(career), event=None, facts=None)


def blocked_child(relation,now):
    return shangshan_counter_blocker(relation.source_snapshot.state,relation.source.actor,
        relation.target.actor,now,target_state=relation.target_snapshot.state)


def _retreat(owner, counter):
    from native_career_counter_motion import grounded_path, retreat_points
    from native_entry_motion import MAX_DRIFT, QUERY_SECONDS

    host = owner.host
    original = counter['origin']
    sample = host._sample()
    now = owner.entry.clock()
    job = owner.counter_ground
    if job is None:
        if sample is None or host.terrain is None:
            return True, None
        scope = owner.tx.binding.scope
        current = owner.c.fashion_youyu.tx.context()
        angle = current.get('original_native_facing_radians')
        if angle is None:
            angle = host.casts[(SHANGSHAN, original['flow'])]['request']['caster_direction']
        direction = angle + math.pi
        wire = sample['position']
        points = retreat_points(wire, direction, 'player-counter:' + original['token'])
        ticket = host.terrain.request(scope[2], scope[0], scope[1], list(points), wire[2])
        if not ticket:
            return True, None
        origin = tuple(sample['physical_position']) + (wire[3],)
        job = Retreat(ticket, scope, origin, direction, points, min(counter['deadline'], now + QUERY_SECONDS))
        owner.counter_ground = job
    if now >= job.deadline:
        return True, None
    response = host.terrain.take(job.ticket)
    if response is None:
        return False, None
    if (sample is None or sample['position'][3] != job.origin[3]
        or math.dist(sample['physical_position'][:2], job.origin[:2]) > MAX_DRIFT):
        return True, None
    try:
        path = grounded_path(host, job.scope, job.points, sample, response)
    except ValueError as error:
        host.emit('player_shangshan_retreat_rejected', actor=owner.entry.actor, reason=str(error))
        return True, None
    origin = tuple(sample['physical_position']) + (sample['position'][3],)
    return True, (job.scope, job.direction, tuple(path), origin) if len(path) > 1 else None


def poll(owner):
    counter = owner.counter_pending
    if counter is None or owner.tx.blocked or owner.c.fashion_youyu.blocked or owner.wuji_area is not None:
        return ()
    relations = owner.manager.relations
    transfers = owner.manager.transfers
    with relations.registry.lock:
        job = transfers.jobs.get(counter['origin']['token'])
        status = job.status if job is not None else None
        if (job is not None and owner.entry.clock() < counter['deadline']
            and (status == 'acknowledged' or job.request.source.lease_token in transfers.reserved)):
            return ()
    relation = None
    key = _pending_key(counter)
    try:
        if owner.entry.clock() >= counter['deadline']:
            raise TransferRejected('上善反击原资格到期')
        if not owner.c.fashion_youyu.publish_current():
            return ()
        relation = authorize(owner, counter)
        ready, motion = _retreat(owner, counter) if counter['origin']['armor'] else (True, None)
        if not ready:
            with relations.registry.lock:
                relations.grants.pop(relation.token, None)
            return ()
        owner.relations[relation.target.actor] = relation
        source = _source(owner, relation)
        owner.counter_sources[key] = source, motion
        owner.tx.submit(key, relation.target, dict(relation=relation.token, source=source,
                        source_snapshot=relation.source_snapshot.signature, rng=owner.host.rng.getstate(), key=key),
                        deadline=counter['deadline'])
    except (TransferRejected, Rejected, TeamRejected) as error:
        if str(error) in ('双方尚未确认送达原玩家入场通知','有鱼当前角色尚未发布原生快照','有鱼角色快照已经过期或换场景'):
            from fashion_youyu_peers import Packet
            peer_token = job.request.source.lease_token
            return tuple(Packet(frame) for frame in relations.peers.poll(owner.lease)
                         if frame.kind == 'enter' and frame.subject.token == peer_token)
        owner.counter_sources.pop(key, None)
        if relation is not None:
            with relations.registry.lock:
                relations.grants.pop(relation.token, None)
            owner.relations.pop(relation.target.actor, None)
        owner.host.emit('player_shangshan_counter_rejected', actor=owner.entry.actor, reason=str(error))
    owner.counter_pending = owner.counter_ground = None
    if counter['duel'] is not None:
        with relations.registry.lock:
            relations.counter_continuations.pop(counter['duel'], None)
    return ()


def settle(owner, request, ack):
    from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
    from skill_protocol import build_cast_visual_probe

    owner.tx.validate_ack(request, ack)
    source, retreat = owner.counter_sources[request.key]
    packets = []
    plan = None
    issued_retreat = None
    if ack.accepted:
        plan = ack.value['plan']
        receipt = ack.value['quotation']
        if (receipt['request'] != request.token
            or receipt['relation'] != request.payload['relation'] or receipt['target'] != vars(request.target)):
            raise ValueError('上善反击接收回执不符')
    if plan is not None:
        if plan['caster']!=request.source.actor or plan['target']!=request.target.actor or plan['skill_id']!=SHANGSHAN:
            raise ValueError('上善反击伤害回执不符')
        flow = request.payload['source']['career']['flow']
        visual = ack.value.get('counter_visual')
        if visual is None:
            visual = build_cast_visual_probe(SHANGSHAN, owner.entry.actor, flow, routine=0x101)
            if retreat is not None:
                from common_motion_protocol import append_events
                from native_career_counter_motion import current_retreat
                from skill_movement_protocol import MovePoint, build_move_event
                scope, direction, path, origin = retreat
                path = current_retreat(owner.host._sample(), origin, path)
                if path is not None:
                    visual = append_events(visual, [build_move_event([MovePoint(*p) for p in path], direction)])
                    issued_retreat = scope, direction, path
            if plan['damage']:
                visual = append_damage_feedback(visual, [damage_row(plan['target'], plan)])
        packets = [visual, build_unit_powers(plan['target'], hp=plan['new_hp'], dingli=plan['new_dingli'])]
        if plan['killed']:
            packets.append(build_unit_dead(plan['target'], timestamp=int(owner.host.store.wall_clock())))

    def validate():
        owner.tx.validate_ack(request, ack)
        if owner.counter_sources[request.key] != (source, retreat) or source != request.payload['source']:
            raise ValueError('上善反击原源草稿已改变')

    def install():
        owner.counter_sources.pop(request.key)
        owner.manager.relations.grants.pop(request.payload['relation'], None)
        if plan is not None:
            owner.host.rng.setstate(ack.value['after_rng'])
            statuses = owner.entry.state['career_semantics']['0']['statuses']
            pursuit = statuses.get('shangshan_pursuit')
            if pursuit is not None and request.key == 'shangshan-counter:' + pursuit['original_incoming_event']:
                from native_zhenwu_mechanics import SHORT
                pursuit['until'] = owner.entry.clock() + SHORT
            if issued_retreat is not None:
                scope, _, path = issued_retreat
                owner.entry.state.setdefault('status', {})['career_counter_motion_issued'] = dict(
                    root=SHANGSHAN, flow=flow, generation=owner.entry.generation, scope=scope,
                    source_event=request.token, endpoint=path[-1], arrival_verified=False,
                    policy='LOCAL existing 300cm terrain-checked Shangshan retreat')
            if plan['duel_defeat']:
                owner.manager.relations.finish(owner.lease, 'LOCAL_duel_defeat')
        owner.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), {})
