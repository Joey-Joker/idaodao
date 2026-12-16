"""雀牌桌的场景座位与牌局入席同步。"""

import copy
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
import math
import struct

import fashion_multi_interact as rooms
import fashion_mahjong_round as rounds
import fashion_mahjong_watch as watch
from native_buff_protocol import build_buff_add, build_buff_remove
from native_raid_team import MAX_OUTBOX
from native_skill_cooldowns import build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request, request_body, response
from static.travel.position_correction import build_physical_correction


ROOT = rooms.MAHJONG_TABLE
JOIN = {20200924: (1, 90), 20200925: (2, 180), 20200926: (3, 270), 20200927: (4, 360)}
LEAVE = 20200920
POSE = 400998
LOCK = 1002
SEAT_MARKER = 401580
TABLE_MARKER = 401001
PENALTY = 400999
PENALTY_SECONDS = 120  # 原 MahjongCfg.nPunishCdTime
JOIN_REQUEST, JOIN_RESULT, ROSTER = 0x7BF0, 0x7BF1, 0x7BF2
LEAVE_REQUEST, LEAVE_RESULT, LEFT = 0x7BFF, 0x7C00, 0x7C01
NOT_SEATED, NO_ROOM = -7813001, -7813003
REQUESTS = (JOIN_REQUEST, LEAVE_REQUEST, watch.ALLOW, watch.WATCH, watch.LEAVE, *rounds.REQUESTS)


@dataclass(frozen=True)
class Seat:
    group: dict
    scope: tuple
    entry: object
    view: object
    effects: tuple


def penalty_definition():
    # 原 BuffLogicalWaiZhuang 219836 至 219968。
    functions = ('ShowIconFunc', 'ShowBehaviorFunc', 'SkillOutFunc', 'CanUseItemFunc', 'BuffOutFunc',
                 'SetDisapperableFunc', 'PersistFunc', 'BreakSkillBehaviorFunc', 'BuffInFunc')
    return dict(id=PENALTY, behavior=0, group=PENALTY, level=0, maxStack=0, param=0,
                categories=[0, 0, 0, 0], all_categories=[0], extra_categories=[], extra_categories_captured=True,
                flags=dict(show=0, showSource=0, debuff=0, removable=0, highlight=0),
                functions={name: dict(frames=[], null=True) for name in functions},
                raw_sha256='1fa9706062043516b71a738e4d1f5db02a41e1b0afaf04cc27f5d141da633089')


@cache
def rows():
    from static.mall.fashion_resources.parse_skill_logical_source import SOURCE, SOURCE_SHA, entry_row, parse

    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('雀牌桌原技能数据已改变')
    return {row['fields']['m_nSkillID']: entry_row(row['fields']) for row in parse(raw)['rows']
            if row['fields']['m_nSkillID'] in (*JOIN, LEAVE)}


def roster(room):
    # 3BCC0A0 / 3593E60，四个场景席位及两个空记录。
    body = struct.pack('>Q', room.host)
    body += b''.join(struct.pack('>Qiii', actor, i, 0, 0) if actor else bytes(20)
                     for i, actor in enumerate(room.occupants()[1:5]))
    return response(ROSTER, body + bytes(40))


def target(manager, team, scope, host, spell):
    local = manager.groups.get(ROOT)
    if local is not None and local['room'].host == host:
        group, view = local, None
    elif team is not None:
        registry = team.registry.interaction_invites
        view = registry.find(team.lease, scope, host, spell, entry=manager.c.active[0].entry_skills)
        if view is None:
            raise ValueError('雀牌桌不在当前视野或座位已被占用')
        group = view.group
    else:
        raise ValueError('雀牌桌不在当前视野')
    room = group['room']
    if (room.kind != 288 or (group['scope'][1], group['scope'][3]) != (scope[1], scope[3]) or group.get('room_closed')
            or manager.clock() >= group['until']):
        raise ValueError('雀牌桌已关闭')
    if room.occupants()[JOIN[spell][0]] or room.slot_of(scope[0]) or manager.mahjong_seat is not None:
        raise ValueError('当前无法进入雀牌桌座位')
    if manager.guest_performance is not None or manager.feather_guest is not None or manager.mahjong_watch is not None:
        raise ValueError('请先离开当前座位')
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    state = entry.fresh_state(scope)
    punish = state['buffs'].get(str(entry.actor), {}).get(str(PENALTY))
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample is not None else {}
    stage = group['stage']
    if store.state.powers[0][0] <= 0 or store.state.travel.get('pending') is not None:
        raise ValueError('当前角色无法入座')
    now = manager.clock()
    if now < manager.cooldowns.get((entry.actor, PENALTY), 0) or (punish is not None and now < punish['until']):
        raise ValueError('雀牌桌离局限制尚未结束')
    if (battle.get('known') is not True or battle['value'] or sample['position'][3] != stage['layer']
            or math.dist(sample['physical_position'], stage['point']) > rows()[spell]['selection']['distanceMax']):
        raise ValueError('当前状态或距离无法入座')
    return group, view, entry, sample


def begin(manager, packet, scope, key):
    if manager.pending is not None:
        raise ValueError('正在确认其他动作落点')
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    selected = req['selected_target_id']
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    if not math.isfinite(direction) or not (selected or explicit) or (selected and explicit and selected != explicit):
        raise ValueError('雀牌桌施放目标或方向无效')
    host = selected or explicit
    team = manager._online_team()
    with team.registry.lock if team is not None else nullcontext():
        group, _, _, sample = target(manager, team, scope, host, key[1])
        stage = group['stage']
        x, y, _ = stage['point']
        angle = math.radians(JOIN[key[1]][1] + rooms.source()[ROOT]['host']['direction_degrees'])
        point = dict(key='seat', x=round(x + 95 * math.cos(angle)),
                     y=round(y + 95 * math.sin(angle)), layer=stage['layer'])
        ticket = manager.terrain.request(scope[2], scope[0], scope[1], [point], sample['position'][2])
        if ticket is None:
            raise ValueError('暂时无法确认雀牌桌座位地形')
        manager.pending = dict(key=key, scope=scope, spell=key[1], flow=key[2], ticket=ticket,
                               point=point, direction=direction, group=group, host=host, deadline=manager.clock()+10)
    return []


def settle(manager, job):
    from native_fashion_summons import prepare_cast_state

    answer = manager.terrain.take(job['ticket'])
    if answer is None:
        return []
    point = job['point']
    given, = answer['points']
    if (not given['ok'] or any(given[k] != point[k] for k in ('key', 'x', 'y'))
            or given.get('layer', point['layer']) != point['layer']):
        raise ValueError('雀牌桌座位没有可用地形')
    team = manager._online_team()
    scope, spell = job['scope'], job['spell']
    with team.registry.lock if team is not None else nullcontext():
        group, view, entry, sample = target(manager, team, scope, job['host'], spell)
        if group is not job['group']:
            raise ValueError('雀牌桌已改变')
        room = group['room']
        next_room = room.seat(entry.actor, JOIN[spell][0])
        store = manager.c.active[2].store
        # 保留时装互斥的原 SkillOut，再按入座行添加三枚自身状态。
        state, serial, packets = prepare_cast_state(entry, rows()[spell], scope, sample, store,
                                                     anchor=ROOT, target=room.host)
        worker = copy.copy(entry)
        worker.state, worker.serial = state, serial
        owned_effects, public = [], []
        for buff in (POSE, LOCK, SEAT_MARKER):
            prior = worker.serial
            worker.add_buff(state, entry.actor, buff, 0, public, lifetime='cosmetic-scene', literal_book=True)
            if worker.serial == prior:
                raise ValueError('当前状态无法施加雀牌桌入座效果')
            effect = state['buffs'][str(entry.actor)][str(buff)]
            if not effect['native']:
                packet = build_buff_add(entry.actor, buff, entry.actor, effect['serial'], 0, run_forever=True)
                effect.update(native=True, literal_native_add=packet.hex())
                public.append(packet)
            owned_effects.append((buff, effect['serial'], bytes.fromhex(effect['literal_native_add'])))
        births = group['stage']['birth_buffs']
        marker = births.get(str(TABLE_MARKER))
        if marker is None:
            serial = max((row['serial'] for row in births.values()), default=0) + 1
            marker = dict(id=TABLE_MARKER, serial=serial, source=room.host, until=math.inf)
            public.append(build_buff_add(room.host, TABLE_MARKER, room.host, serial, 0, run_forever=True))
        state['version'] += 1
        room_packets = [roster(next_room)]
        participants = tuple(next_room.occupants()[1:5])
        match = None
        full = all(participants)
        if full:
            room_packets.append(rounds.prepare_deadline())
        batches = _participants(team, next_room, scope, room_packets)
        leases = group.get('mahjong_leases', {})
        if full:
            if len(batches) != 3 or any(leases.get(peer.lease.actor) is not peer.lease for peer, _ in batches):
                raise ValueError('同桌角色已离开')
            # 会话按入座顺序登记，前一个登记的角色坐首庄。
            banker = participants.index(next(iter(leases)))
            match = rounds.Round(participants, manager.clock() + rounds.PREPARE_SECONDS, banker=banker)
        if any(len(peer.outbox) + len(batch) > MAX_OUTBOX for peer, batch in batches):
            raise ValueError('雀牌桌玩家状态繁忙，请重试')
        correction = build_physical_correction(entry.actor, point['x'], point['y'],
                                               math.trunc(given['physical_z']), point['layer'])
        visual = build_cast_visual_probe(spell, entry.actor, job['flow'], routine=0x101,
                                         caster_direction=job['direction'], target=room.host)
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.state, entry.scope, entry.serial = state, scope, worker.serial
        if str(TABLE_MARKER) not in births:
            births[str(TABLE_MARKER)] = marker
            group['birth_removals'] += (build_buff_remove(room.host, TABLE_MARKER, marker['serial']),)
        group['room'] = next_room
        if match is not None:
            group['mahjong_round'] = match
        if team is not None:
            group.setdefault('mahjong_leases', {})[entry.actor] = team.lease
        effects = tuple(owned_effects)
        group.setdefault('mahjong_effects', {})[entry.actor] = effects
        manager.mahjong_seat = Seat(group, scope, entry, view, effects)
        manager.pending = None
        manager.seen[job['key']] = True
        if len(manager.seen) > 256:
            manager.seen.pop(next(iter(manager.seen)))
        if team is not None:
            invites = team.registry.interaction_invites
            invites.publish(team.lease.token, group, public, participant=view, room_changed=True)
            _deliver(team, batches)
        return [visual, *packets, next_room.sync(), correction, *public, *room_packets]


def _participants(team, room, scope, packets):
    if team is None:
        return []
    peers = team.registry.peers
    actors = team.registry.actors
    return [(peer, packets) for other in room.occupants()[1:5] if other and other != scope[0]
            if (peer := peers.get(actors.get(other))) is not None and peer.ready and peer.connection.fileno() >= 0
            and (peer.member['map_id'], peer.member.get('instance', 0)) == (scope[1], scope[3])]


def _deliver(team, batches, *, cleanup=False):
    if team is not None:
        team.registry._deliver([(peer.lease, packets) for peer, packets in batches if peer.connection.fileno() >= 0],
                               disconnect=cleanup)


def _publish_round(team, seat, draft, out):
    group = seat.group
    room = group['room']
    leases = group['mahjong_leases']
    others = _participants(team, room, seat.scope, [])
    if (team is None or leases.get(seat.entry.actor) is not team.lease or len(others) != len(draft.players) - 1
            or any(leases.get(peer.lease.actor) is not peer.lease for peer, _ in others)):
        return None
    batches = [(peer, out[peer.lease.actor]) for peer, _ in others]
    if any(len(peer.outbox) + len(packets) > MAX_OUTBOX for peer, packets in batches):
        return None
    previous = group['mahjong_round']
    new_pure_wait_wins = draft.pure_wait_wins[len(previous.pure_wait_wins):]
    completed = previous.phase != 'complete' and draft.phase == 'complete'
    if new_pure_wait_wins or completed:
        players = [team.registry.social_peer(actor) for actor in draft.players]
        if any(peer is None for peer in players):
            return None
        stores = [peer.social_store for peer in players]
        root = stores[0].path.parent
        if any(store.path.parent.resolve() != root.resolve() for store in stores):
            raise ValueError('同桌玩家的存档不在同一事务目录')
        from achievement_events import record
        from native_purchase_store import FamilySavePending, commit_family_saves, purchase_save_guard, transaction_lock
        try:
            with ExitStack() as locks:
                for store in sorted(stores, key=lambda row: str(row.path.resolve())):
                    locks.enter_context(transaction_lock(store))
                locks.enter_context(purchase_save_guard)
                changes = []
                for actor, peer in zip(draft.players, players, strict=True):
                    proposed = copy.deepcopy(peer.social_store.state)
                    for winner in new_pure_wait_wins:
                        if winner == actor:
                            record(proposed, 426, (10,))
                    if completed:
                        record(proposed, 427)
                    changes.append((peer.social_store, proposed))
                commit_family_saves(root, changes)
        except FamilySavePending:
            pass
        except OSError:
            return None
    _deliver(team, batches)
    group['mahjong_round'] = draft
    watch.publish(group, out)
    return out[seat.entry.actor]


def poll(manager, scope, team, *, leaving=False, voluntary=False, timers=True):
    seat = manager.mahjong_seat
    if seat is None:
        return []
    group, entry = seat.group, seat.entry
    room = group['room']
    state = entry.state if entry.scope == seat.scope else None
    own = state['buffs'].get(str(entry.actor), {}) if state is not None else {}
    slot = room.slot_of(entry.actor)
    owner_live = team is None or team.registry.interaction_invites.live_scope(group['scope'])
    now = manager.clock()
    live = not group.get('room_closed') and now < group['until'] and owner_live
    seated = scope == seat.scope and slot and own.get(str(POSE), {}).get('serial') == seat.effects[0][1]
    match = group.get('mahjong_round')
    if (not (leaving or voluntary) and live and seated and manager.c.active[2].store.state.powers[0][0] > 0
            and (seat.view is None or team is not None
                 and team.registry.interaction_invites.current(team.lease, scope, seat.view))):
        if timers and match is not None and match.wake_at is not None and now >= match.wake_at:
            draft = copy.deepcopy(match)
            return _publish_round(team, seat, draft, draft.advance(now)) or []
        return []
    penalty = []
    if voluntary and live and seated and match is not None and match.phase not in ('prepare', 'complete'):
        entry.add_buff(state, entry.actor, PENALTY, PENALTY_SECONDS * 1000, penalty, at=now)
        manager.cooldowns[entry.actor, PENALTY] = now + PENALTY_SECONDS
    manager.mahjong_seat = None
    packets = []
    for bid, serial, _ in seat.effects:
        if own.get(str(bid), {}).get('serial') == serial:
            del own[str(bid)]
            state['version'] += 1
            packets.append(build_buff_remove(entry.actor, bid, serial))
    if slot:
        group['room'] = room.seat(entry.actor, 0)
        if team is not None:
            group['mahjong_leases'].pop(entry.actor, None)
        if 'mahjong_watch_allowed' in group:
            group['mahjong_watch_allowed'].discard(entry.actor)
        if live:
            group['mahjong_effects'].pop(entry.actor)
            notice = response(LEFT, struct.pack('>Qi', entry.actor, slot - 1))
            notices = [notice]
            match = group.pop('mahjong_round', None)
            if match is not None:
                if match.phase == 'prepare':
                    notices.extend(response(rounds.PREPARED, struct.pack('>Qi', actor, 0))
                                   for actor in match.players if actor in match.ready and actor != entry.actor)
                else:
                    notices.extend((response(LEAVE_RESULT, bytes(4)), roster(group['room'])))
            _deliver(team, _participants(team, room, seat.scope, notices), cleanup=True)
            if team is not None:
                invites = team.registry.interaction_invites
                view = invites.inbox.get(team.lease.token, {}).get(room.host)
                invites.publish(team.lease.token, group, packets, participant=view, room_changed=True)
            packets.append(group['room'].sync())
    packets.append(response(LEAVE_RESULT, bytes(4)))
    return [*penalty, *packets] if scope == seat.scope else []


def request(manager, mid, packet):
    scope = manager._scope()
    if scope is None or int.from_bytes(packet[16:24], 'big') != scope[0]:
        return []
    try:
        body = request_body(mid, packet)
        if mid in rounds.REQUESTS:
            expected = 8 if mid == rounds.ACTION else 4
            if len(body) != expected and (mid != rounds.CHANGE or len(body) < expected):
                return []
        elif mid in (watch.WATCH, watch.LEAVE):
            ident, target_actor = struct.unpack('>QQ', body)
        else:
            ident, = struct.unpack('>Q' if mid == JOIN_REQUEST else '>i', body)
    except (ValueError, struct.error):
        return []
    team = manager._online_team()
    with team.registry.lock if team is not None else nullcontext():
        if mid in (watch.WATCH, watch.LEAVE):
            return watch.request(manager, team, scope, mid, ident, target_actor)
        if mid == watch.ALLOW:
            cleaned = poll(manager, scope, team, timers=False)
            seat = manager.mahjong_seat
            if seat is None or team is None:
                return [*cleaned, response(watch.ALLOWED, struct.pack('>ii', ident, NOT_SEATED))]
            if ident not in (0, 1):
                return [*cleaned, response(watch.ALLOWED, struct.pack('>ii', ident, rounds.INVALID_ACTION))]
            group = seat.group
            allowed = group.setdefault('mahjong_watch_allowed', set())
            if ident:
                allowed.add(scope[0])
            else:
                allowed.discard(scope[0])
                watch.publish(group, {})
            return [*cleaned, response(watch.ALLOWED, struct.pack('>ii', ident, 0))]
        if mid in rounds.REQUESTS:
            cleaned = poll(manager, scope, team, timers=False)
            seat = manager.mahjong_seat
            if seat is None:
                return [*cleaned, rounds.reply(mid, scope[0], rounds.NOT_IN_ROOM)]
            match = seat.group.get('mahjong_round')
            if match is None:
                return [rounds.reply(mid, scope[0], rounds.NOT_FULL)]
            restart = match.phase == 'complete' and mid == rounds.PREPARE and body == struct.pack('>i', 1)
            if restart:
                first = next(iter(match.best_hu), match.players[match.banker])
                draft = rounds.Round(match.players, None, banker=match.players.index(first))
            else:
                draft = copy.deepcopy(match)
            out = draft.update(mid, scope[0], body, manager.clock())
            if restart:
                reset_scores = roster(seat.group['room'])
                for packets in out.values():
                    packets.insert(0, reset_scores)
            result = _publish_round(team, seat, draft, out)
            if result is None:
                return [rounds.reply(mid, scope[0], rounds.BUSY, ready=scope[0] in match.ready)]
            return result
        if mid == LEAVE_REQUEST:
            if manager.mahjong_seat is None:
                return [response(LEAVE_RESULT, struct.pack('>i', NOT_SEATED))]
            return poll(manager, scope, team, voluntary=True)
        if manager.mahjong_seat is not None and manager.mahjong_seat.group['room'].host == ident:
            changed = poll(manager, scope, team, timers=False)
            if not changed:
                return [response(JOIN_RESULT, struct.pack('>Qi', ident, 0)), roster(manager.mahjong_seat.group['room'])]
            return changed
        return [response(JOIN_RESULT, struct.pack('>Qi', ident, NO_ROOM))]


def leave_skill(manager, packet, scope, key):
    if manager.mahjong_seat is None:
        raise ValueError('角色当前未入座')
    direction = decode_cast_request(packet)['caster_direction']
    if not math.isfinite(direction):
        raise ValueError('雀牌桌离席方向无效')
    team = manager._online_team()
    with team.registry.lock if team is not None else nullcontext():
        if manager.clock() < manager.cooldowns.get((scope[0], LEAVE), 0):
            raise ValueError('雀牌桌离席动作尚在冷却')
        cooldown = int(rows()[LEAVE]['cdLength'])
        visual = build_cast_visual_probe(LEAVE, scope[0], key[2], routine=0x101, caster_direction=direction)
        packets = poll(manager, scope, team, voluntary=True)
        manager.cooldowns[scope[0], LEAVE] = manager.clock() + cooldown / 1000
        manager.seen[key] = True
        if len(manager.seen) > 256:
            manager.seen.pop(next(iter(manager.seen)))
        return [visual, *packets, build_skill_cooldown(dict(id=LEAVE, cd_id=LEAVE, native_cd_ms=cooldown))]
