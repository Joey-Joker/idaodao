"""问心的起卦、允卦、开始动作和结签。两端状态分别由角色所属连接安装。"""
import copy
import math
import secrets
import struct
from dataclasses import dataclass

from cooldown_protocol import CooldownRow, build_cooldown_instance
import fashion_wenxin as seats
from skill_protocol import build_cast_visual_probe, response

HOST_START = 20162724
GUEST_START = 20162725
DRAW = 20162726
BEGIN = 20162727
AGREE = 20162728
END = 20162729
ACTIONS = (BEGIN, AGREE, HOST_START, GUEST_START, DRAW, END)
HOST_READY = 300208
GUEST_READY = 300209
HOST_PANEL = 300210
GUEST_PANEL = 300211
LOT_NOTICE = 0x679C


def validate_saved(lot):
    if type(lot) is not dict or set(lot) != {'id', 'time', 'angle'}:
        raise ValueError('无效的问心签文存档')
    sid, when, angle = lot['id'], lot['time'], lot['angle']
    if (type(sid) is not int or str(sid) not in seats.source()['draw_lot']['lots']
            or type(when) is not int or not 0 < when <= 0x7fffffff
            or type(angle) is not int or not 0 <= angle < 360):
        raise ValueError('无效的问心签号、时间或角度')


def deadline(lot):
    hours = seats.source()['draw_lot']['lots'][str(lot['id'])][2]
    return lot['time'] + hours * 3600


def draw_once(draft, now):
    previous = draft.fashion_lot
    if previous and now < deadline(previous):
        return previous
    rows = seats.source()['draw_lot']['lots']
    pick = secrets.randbelow(sum(row[0] for row in rows.values()))
    for sid, (weight, _, _) in rows.items():
        if pick < weight:
            draft.fashion_lot = dict(id=int(sid), time=now, angle=secrets.randbelow(360))
            return draft.fashion_lot
        pick -= weight
    raise ValueError('原问心签表权重无效')


def lot_notice(lot, host, map_id, point, layer, actor_name, inviter_name):
    # 原3BDE2F0按顺序读十个数值和两段含NUL的名称。离线用默认天气0。
    x, y = point[:2]
    body = struct.pack('>iQ8i', lot['id'], host, lot['time'], deadline(lot),
                       x, y, layer, map_id, lot['angle'], 0)
    for name in (actor_name, inviter_name):
        text = name.encode('utf-8')
        if len(text) > 31 or b'\0' in text:
            raise ValueError('问心角色名超出原协议长度')
        body += struct.pack('>I', len(text)+1) + text + b'\0'
    return response(LOT_NOTICE, body)


@dataclass
class Reading:
    guest: object | None
    approved: bool
    host_panel: int | None = None
    guest_ready: int | None = None
    guest_panel: int | None = None
    closed: bool = False


def _apply(entry, scope, group, buff, spell):
    worker = copy.copy(entry)
    worker.state = entry.fresh_state(scope)
    packets = []
    lifetime = math.ceil((group['wenxin']['until']-entry.clock())*1000)
    serial = seats.apply_bound(worker, buff, group['actors'][0], lifetime, spell, packets)
    entry.scope, entry.state, entry.serial = scope, worker.state, worker.serial
    return serial, packets


def stop_host(group):
    own = group['wenxin']
    reading = own.pop('reading', None)
    if reading is None:
        return []
    reading.closed = True
    return seats.remove_bound(own['entry'], group['scope'], HOST_PANEL, reading.host_panel)


def poll_host(group):
    own = group['wenxin']
    reading = own.get('reading')
    if reading is None:
        return []
    entry, scope = own['entry'], group['scope']
    if (reading.closed or 'seat' not in own or own['entry'].clock() >= own['until']
            or reading.guest is not None and own.get('guest') is not reading.guest
            or seats.bound(entry, scope, HOST_READY, own['draw_serial']) is None
            or reading.host_panel is not None and seats.bound(entry, scope, HOST_PANEL, reading.host_panel) is None):
        return stop_host(group)
    if reading.approved and reading.host_panel is None:
        serial, packets = _apply(entry, scope, group, HOST_PANEL, BEGIN)
        reading.host_panel = serial
        return packets
    return []


def stop_guest(offer):
    reading = offer.reading
    if reading is None:
        return []
    reading.closed = True
    offer.reading = None
    return [*seats.remove_bound(offer.entry, offer.scope, GUEST_PANEL, reading.guest_panel),
            *seats.remove_bound(offer.entry, offer.scope, GUEST_READY, reading.guest_ready)]


def poll_guest(offer):
    reading = offer.reading
    if reading is None:
        return []
    if (reading.closed or reading.guest_ready is not None
            and seats.bound(offer.entry, offer.scope, GUEST_READY, reading.guest_ready) is None
            or reading.guest_panel is not None
            and seats.bound(offer.entry, offer.scope, GUEST_PANEL, reading.guest_panel) is None):
        return stop_guest(offer)
    if reading.guest_ready is None:
        serial, packets = _apply(offer.entry, offer.scope, offer.group, GUEST_READY, BEGIN)
        reading.guest_ready = serial
        return packets
    return []


def cast(manager, team, scope, packet, flow, skill):
    from literal_skill_books import before_cast
    from native_fashion_summons import prepare_cast_state
    from native_purchase_store import transaction_lock

    entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
    now = manager.clock()
    invites = team.registry.wenxin_invites if team is not None else None
    group = manager.groups.get(seats.ROOT)
    host = group['wenxin'] if group is not None else None
    offer = None
    if (host is None or group['scope'] != scope or host['entry'] is not entry
            or 'seat' not in host or seats.bound(entry, scope, seats.POSE, host['seat'][0]) is None):
        offer = invites.offers.get(team.lease.token) if invites is not None else None
        if (offer is None or offer.scope != scope or offer.entry is not entry or offer.pose is None
                or invites._current_seat(offer, now) is None):
            raise ValueError('请先在本次占卜台就座')
        group, host = offer.group, offer.group['wenxin']
    if now >= host['until'] or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        raise ValueError('当前无法占卜')
    table, = group['actors']
    reading = host.get('reading')
    if skill == BEGIN:
        if offer is not None or reading is not None:
            raise ValueError('只有台主可发起新一轮占卜')
        guest = host.get('guest')
        if guest is not None:
            if invites._current_seat(guest, now) is None or guest.reading is not None:
                raise ValueError('请等待上一次占卜清理')
        reading = Reading(guest, approved=guest is None)
    elif (reading is None or reading.closed or offer is not None and reading.guest is not offer):
        raise ValueError('当前没有这一轮占卜')
    if skill != END and seats.bound(host['entry'], group['scope'], HOST_READY, host['draw_serial']) is None:
        raise ValueError('台主已失去起卦资格')
    if skill == AGREE and (offer is None or reading.approved
            or seats.bound(entry, scope, GUEST_READY, reading.guest_ready) is None):
        raise ValueError('当前没有可允卦的邀请')
    if skill == GUEST_START and (offer is None
            or seats.bound(entry, scope, GUEST_READY, reading.guest_ready) is None):
        raise ValueError('当前没有来客的占卜许可')
    if skill == HOST_START and (offer is not None
            or seats.bound(entry, scope, HOST_PANEL, reading.host_panel) is None):
        raise ValueError('当前没有台主的占卜面板')
    if skill in (HOST_START, DRAW):
        if reading.guest is not None and invites._current_seat(reading.guest, now) is None:
            raise ValueError('来客已离席')
    if skill == DRAW:
        panel, serial = ((HOST_PANEL, reading.host_panel) if offer is None else (GUEST_PANEL, reading.guest_panel))
        if not reading.approved or seats.bound(entry, scope, panel, serial) is None:
            raise ValueError('请先完成起卦和允卦')
    counterpart = reading.guest.scope[0] if offer is None and reading.guest is not None else group['scope'][0]
    target, direction = seats.selection(packet)
    if target not in (0, table, entry.actor, counterpart):
        raise ValueError('选择的角色不在本次占卜')
    if now < manager.cooldowns.get((entry.actor, skill), 0):
        raise ValueError('占卜动作尚在冷却')
    row = seats.source()['fortune_actions'][str(skill)]['row']
    sample, battle = seats.cast_sample(manager, scope, None, row)
    if sample['position'][3] != host['layer']:
        raise ValueError('请留在本次占卜台')
    before = entry.fresh_state(scope)
    context = dict(scope=scope, powers=store.state.powers, battle=battle,
                   literal_book_root=seats.ROOT, target=target or entry.actor)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    visual = build_cast_visual_probe(skill, entry.actor, flow, routine=0x101, caster_direction=direction)
    if skill in (HOST_START, GUEST_START):
        from fashion_youyu_peers import ActorCast

        permit, permit_serial = ((HOST_PANEL, reading.host_panel) if offer is None
                                 else (GUEST_READY, reading.guest_ready))
        seat_serial = host['seat'][0] if offer is None else offer.pose
        host_ready = host['draw_serial']

        def current():
            now = manager.clock()
            if (host.get('reading') is not reading or reading.closed or now >= host['until']
                    or host['manager'].groups.get(seats.ROOT) is not group
                    or seats.bound(host['entry'], group['scope'], HOST_READY, host_ready) is None
                    or seats.bound(entry, scope, permit, permit_serial) is None):
                return False
            if offer is not None:
                return (reading.guest is offer and offer.reading is reading and offer.pose == seat_serial
                        and invites.offers.get(team.lease.token) is offer
                        and invites._current_seat(offer, now) is not None)
            seat = host.get('seat')
            return (seat is not None and seat[0] == seat_serial
                    and seats.bound(entry, scope, seats.POSE, seat_serial) is not None
                    and (reading.guest is None or invites._current_seat(reading.guest, now) is not None))

        pose = seats.POSE if offer is None else seats.GUEST_POSE
        return [ActorCast(visual, entry, current=current, pose=(pose, seat_serial))]
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=seats.ROOT)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    lifetime = math.ceil((host['until']-now)*1000)
    panel_serial = None
    if skill == AGREE or skill == BEGIN and reading.approved:
        panel = GUEST_PANEL if offer is not None else HOST_PANEL
        panel_serial = seats.apply_bound(worker, panel, table, lifetime, skill, packets)
    with transaction_lock(store):
        store.assert_current_save()
        draft = copy.deepcopy(store.state)
        if skill == DRAW:
            lot = draw_once(draft, int(store.wall_clock()))
            role_name = manager.c.role['name']
            host_name = host['actor_name'] if offer is not None else ''
            packets.append(lot_notice(lot, table, scope[1], host['position'], host['layer'], role_name, host_name))
        store._commit(draft)
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    if skill == BEGIN:
        host['reading'] = reading
        reading.host_panel = panel_serial
        if reading.guest is not None:
            reading.guest.reading = reading
    elif skill == AGREE:
        reading.approved = True
        reading.guest_panel = panel_serial
    elif skill == END:
        if offer is None:
            packets.extend(stop_host(group))
        else:
            packets.extend(stop_guest(offer))
    duration = int(row['cdLength'])
    if duration:
        manager.cooldowns[(entry.actor, skill)] = now+duration/1000
        packets.append(build_cooldown_instance([CooldownRow(1, skill, duration, duration)]))
    return [visual, *packets]
