"""问心占卜台的原事件归属及登台结算。"""
import copy
import hashlib
import json
import math
from contextlib import nullcontext
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_pendant_resources import WENXIN as ROOT
from fashion_xiangsi_trees import Packet as ViewPacket, SummonViews
from native_buff_protocol import buff_add_with_remaining_lifetime, build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe, decode_cast_request

STAGE = 20162721
INVITE = 20162722
JOIN = 20162723
TABLE = 300200
READY = 300201
POSE = 300202
GUEST_POSE = 300203
INVITE_READY = 300205
INVITED = 300206
LOCK = 1003
OCCUPIED = 300218
GUEST_OCCUPIED = 300219
SEAT_CASTS = {POSE: STAGE, GUEST_POSE: JOIN}
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/wenxin_original_stage.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '13a6986701681c437b08734724b0661d012bf873c82af2d416aecf6b87d85bee':
        raise ValueError('Original Wenxin stage definitions changed')
    return json.loads(raw)


def definitions():
    return {int(bid): row for bid, row in source()['buffs'].items()}


@lru_cache(maxsize=2)
def seat_recipe(buff):
    from literal_skill_books import status_parameters

    spell = SEAT_CASTS[buff]
    data = source()
    row = data['stage'] if spell == STAGE else data['invite_actions'][str(spell)]['row']
    duration, = (int(op['arguments'][3]['value']) for frame in row['functions']['LogicFunc']['frames']
                 for op in frame['operations'] if op['operation_name'] == 'AddBuff'
                 and [arg['value'] for arg in op['arguments'][:3]] == ['EventTarget', 'EventSource', str(buff)])
    return status_parameters(buff, data['buffs'][str(buff)]), duration


def bind(manager, entry, store, sender, point, layer, actor, spawn, now):
    # 300200的PersistFunc在召唤者和本次占卜台之间登记原299秒EventTag。
    args = source()['buffs'][str(TABLE)]['functions']['PersistFunc']['frames'][0]['operations'][0]['arguments']
    duration = int(args[3]['value'])
    return dict(manager=manager, entry=entry, store=store, sender=sender, position=point, layer=layer, spawn=spawn,
                actor_name=manager.c.role['name'], marks={},
                birth_packet=build_buff_add(actor,TABLE,entry.actor,1,duration), until=now+duration/1000)


class WenxinViews(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='wenxin', birth=TABLE, mark_statuses=lambda bid: (), include_owner=False)

    def current_birth(self, own, now):
        remaining = math.ceil((own['until'] - now) * 1000)
        return buff_add_with_remaining_lifetime(own['birth_packet'], remaining) if remaining > 0 else None

    def pose_visible(self, lease, viewer, subject, pose):
        group = self.visible_group(lease, viewer, pose.source)
        if group is None:
            return False
        own = group['wenxin']
        if self.registry.clock() >= own['until']:
            return False
        if pose.id == POSE:
            seat = own.get('seat')
            return (seat is not None and seat[0] == pose.serial
                    and subject.scope == group['scope'] and subject.generation == id(own['entry']))
        guest = own.get('guest')
        return (guest is not None and guest.pose == pose.serial
                and subject.scope == guest.scope and subject.generation == id(guest.entry)
                and self.registry.wenxin_invites._current_seat(guest, self.registry.clock()) is not None)

    def birth_releasable(self, lease, actor):
        return not self.peers.has_summon_pose(lease, actor, ROOT, SEAT_CASTS)

    def owner_pose_visible(self, lease, viewer, subject, pose):
        from fashion_youyu_peers import VISIBLE_RADIUS

        if pose.id != GUEST_POSE:
            return False
        binding = self.live(pose.source)
        if binding is None or binding[0] is not lease:
            return False
        group = binding[1]
        own = group['wenxin']
        guest = own.get('guest')
        return (guest is not None and guest.owner_pose_serial == pose.serial == guest.pose
                and viewer.scope == group['scope'] and viewer.generation == id(own['entry'])
                and subject.scope == guest.scope and subject.generation == id(guest.entry)
                and viewer.physical[3] == own['layer']
                and math.dist(viewer.physical[:3], own['position']) <= VISIBLE_RADIUS
                and self.registry.wenxin_invites._current_seat(guest, self.registry.clock()) is not None)


def poll(group, now):
    from fashion_wenxin_reading import HOST_READY

    own = group['wenxin']
    seat = own.get('seat')
    if seat is None:
        return []
    pose_serial, lock_serial, marker = seat
    entry = own['entry']
    owned = entry.state['buffs'].get(str(entry.actor), {}) if entry.scope == group['scope'] else {}
    pose = owned.get(str(POSE))
    if pose is not None and pose['serial'] == pose_serial and now < pose['until']:
        return []
    packets = remove_bound(entry, group['scope'], INVITE_READY, own.pop('invite_serial'))
    packets.extend(remove_bound(entry, group['scope'], HOST_READY, own.pop('draw_serial')))
    lock = owned.get(str(LOCK))
    if lock is not None and lock['serial'] == lock_serial:
        del owned[str(LOCK)]
        packets.append(build_buff_remove(entry.actor, LOCK, lock_serial))
    seat_removal = build_buff_remove(group['actors'][0], OCCUPIED, marker)
    del own['seat']
    del own['marks'][str(OCCUPIED)]
    group['birth_removals'] = tuple(packet for packet in group['birth_removals'] if packet != seat_removal)
    return [*packets, seat_removal]


def stage(manager, packet, scope, flow):
    from fashion_wenxin_reading import HOST_READY

    group = manager.groups.get(ROOT)
    now = manager.clock()
    if group is None or group['scope'] != scope or now >= group['wenxin']['until']:
        raise ValueError('占卜台已消失')
    own = group['wenxin']
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if (own['entry'] is not entry or own['store'] is not store or own['sender'] is not manager.terrain.sender
            or ROOT not in c.profile.get('_literal_book_skills', ()) or store.state.powers[0][0] <= 0
            or store.state.travel['pending'] is not None):
        raise ValueError('当前不能登台')
    if now < manager.cooldowns.get((entry.actor, STAGE), 0):
        raise ValueError('登台尚在冷却')
    target, = group['actors']
    selected, direction = selection(packet)
    if selected != target:
        raise ValueError('请选择本次召出的占卜台')
    row = source()['stage']
    sample, battle = cast_sample(manager, scope, group, row)
    before = entry.fresh_state(scope)
    ready = before['buffs'].get(str(entry.actor), {}).get(str(READY))
    if ready is None or (entry, READY, ready['serial']) not in group['owned_buffs']:
        raise ValueError('当前没有登台许可')
    worker, packets = prepare_seat(entry, store, row, scope, before, sample, battle, target)
    state = worker.state
    # 原300202说明上台可邀人，离线许可随本次台面EventTag结束。
    apply_bound(worker, INVITE_READY, target, math.ceil((own['until']-now)*1000), STAGE, packets)
    apply_bound(worker, HOST_READY, target, math.ceil((own['until']-now)*1000), STAGE, packets)
    seat = state['buffs'].pop(str(target))[str(OCCUPIED)]
    owned = state['buffs'][str(entry.actor)]
    bindings = tuple((entry, bid, owned[str(bid)]['serial']) for bid in (POSE, LOCK, 400256, INVITE_READY, HOST_READY))
    visual = build_cast_visual_probe(STAGE, entry.actor, flow, routine=0x101, caster_direction=direction, target=target)
    ms = int(row['cdLength'])
    cooldown = build_cooldown_instance([CooldownRow(1, STAGE, ms, ms)])
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    group['owned_buffs'] += bindings
    seat_removal = build_buff_remove(target, OCCUPIED, seat['serial'])
    group['birth_removals'] += (seat_removal,)
    own['seat'] = (owned[str(POSE)]['serial'], owned[str(LOCK)]['serial'], seat['serial'])
    own['marks'][str(OCCUPIED)] = seat
    own['invite_serial'] = owned[str(INVITE_READY)]['serial']
    own['draw_serial'] = owned[str(HOST_READY)]['serial']
    manager.cooldowns[(entry.actor, STAGE)] = now+ms/1000
    return [*packets, visual, cooldown]


def interact(manager, packet, scope, flow):
    import fashion_wenxin_reading as reading

    team = manager._online_team()
    skill = int.from_bytes(packet[32:36], 'big')
    with team.registry.lock if team is not None else nullcontext():
        if skill == STAGE:
            return stage(manager, packet, scope, flow)
        if skill in reading.ACTIONS:
            if team is not None:
                team._publish()
            return reading.cast(manager, team, scope, packet, flow, skill)
        if team is None:
            raise ValueError('当前没有可用的占卜邀约连接')
        team._publish()
        invites = team.registry.wenxin_invites
        return (invites.invite if skill == INVITE else invites.join)(manager, team, scope, packet, flow)


def bound(entry, scope, buff, serial):
    if entry.scope == scope and entry.state is not None:
        row = entry.state['buffs'].get(str(entry.actor), {}).get(str(buff))
        if row is not None and row['serial'] == serial and entry.clock() < row['until']:
            return row
    return None


def remove_bound(entry, scope, buff, serial):
    if entry.scope == scope and entry.state is not None:
        owned = entry.state['buffs'].get(str(entry.actor), {})
        row = owned.get(str(buff))
        if row is not None and row['serial'] == serial:
            del owned[str(buff)]
            return [build_buff_remove(entry.actor, buff, serial)]
    return []


def selection(packet):
    request = decode_cast_request(packet)
    direction, selected = request['caster_direction'], request['selected_target_id']
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    if (not math.isfinite(direction) or request['target_type'] in (2, 4, 7)
            or explicit and selected not in (0, explicit)):
        raise ValueError('占卜目标无效')
    return selected or explicit, direction


def cast_sample(manager, scope, group, row):
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if battle.get('known') is not True:
        raise ValueError('暂时无法确认角色状态')
    if group is not None:
        own = group['wenxin']
        if (sample['position'][3] != own['layer']
                or math.dist(sample['physical_position'], own['position']) > row['selection']['distanceMax']):
            raise ValueError('请靠近占卜台')
    return sample, battle['value']


def apply_bound(worker, buff, source_id, ms, spell, packets):
    serial = worker.serial
    worker.add_buff(worker.state, worker.actor, buff, ms, packets, source=source_id, literal_book=True)
    if worker.serial == serial:
        raise ValueError('当前无法施加占卜状态')
    worker.state['buffs'][str(worker.actor)][str(buff)].update(literal_book_anchor=ROOT, literal_book_source=spell)
    return worker.serial


def prepare_seat(entry, store, row, scope, before, sample, battle, table_id):
    from literal_skill_books import before_cast
    from native_fashion_summons import prepare_cast_state

    current = dict(scope=scope, powers=store.state.powers, battle=battle, literal_book_root=ROOT, target=table_id)
    entry.check(row, before, current)
    before_cast(entry, row, before, current)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    # 两条原行的 IsSummon 已由实际台面与本次 EventTag 检查。
    precast = row['functions']['PreCastFunc']
    authored = dict(row, functions=dict(row['functions'], PreCastFunc=dict(precast, frames=precast['frames'][1:])))
    worker.operations(authored, 'PreCastFunc', state, current, packets)
    worker.operations(row, 'LogicFunc', state, current, packets)
    return worker, packets


@dataclass
class Offer:
    owner: object
    scope: tuple
    group: dict
    wait_serial: int
    until: float
    entry: object | None = None
    permit: int | None = None
    pose: int | None = None
    bindings: tuple = ()
    opening: tuple = ()
    owner_removals: tuple = ()
    view_removals: tuple = ()
    reading: object | None = None
    owner_pose_serial: int | None = None


class Invitations:
    """邀约凭据和场地同步，角色状态仅由该角色的连接写入。"""

    def __init__(self, registry):
        self.registry = registry
        self.offers = {}

    def host_seat(self, group, now):
        own = group['wenxin']
        manager, scope = own['manager'], group['scope']
        seat = own.get('seat')
        if (seat is not None and manager.groups.get(ROOT) is group and manager._scope() == scope
                and now < own['until'] and own['store'].state.travel['pending'] is None
                and ROOT in manager.c.profile.get('_literal_book_skills', ())
                and self.registry.interaction_invites.live_scope(scope)):
            pose = bound(own['entry'], scope, POSE, seat[0])
            if pose is not None:
                return pose, seat[2]
        return None

    def _current_seat(self, offer, now):
        seat = self.host_seat(offer.group, now)
        if (offer.owner.token not in self.registry.peers or seat is None or seat[0]['serial'] != offer.wait_serial
                or not self.registry.interaction_invites.live_scope(offer.scope)):
            return None
        if offer.pose is not None:
            if bound(offer.entry, offer.scope, GUEST_POSE, offer.pose) is not None:
                return seat
        elif (offer.group['wenxin'].get('guest') is None and now < offer.until and (offer.permit is None
                or bound(offer.entry, offer.scope, INVITED, offer.permit) is not None)):
            return seat
        return None

    def invite(self, manager, team, scope, packet, flow):
        from literal_skill_books import before_cast
        from native_entry_skills import args
        from native_fashion_summons import prepare_cast_state

        group = manager.groups.get(ROOT)
        now = manager.clock()
        if group is None or group['scope'] != scope:
            raise ValueError('请先登台再邀坐')
        seat = self.host_seat(group, now)
        own = group['wenxin']
        entry, store = own['entry'], own['store']
        if (seat is None or entry is not manager.c.active[0].entry_skills
                or bound(entry, scope, INVITE_READY, own['invite_serial']) is None):
            raise ValueError('请先登台再邀坐')
        target, direction = selection(packet)
        peer = self.registry.peers.get(self.registry.actors.get(target))
        if peer is None or peer.lease is team.lease:
            raise ValueError('请选择可邀坐的玩家')
        target_scope = self.registry.interaction_invites._scope(peer)
        if (not self.registry.interaction_invites.live_scope(target_scope)
                or (target_scope[1], target_scope[3]) != (scope[1], scope[3])):
            raise ValueError('请选择同一场景的玩家')
        existing = self.offers.get(peer.lease.token)
        if (existing is not None and existing.permit is not None
                or own.get('guest') is not None):
            raise ValueError('当前座位已有邀约或来客')
        row = source()['invite_actions'][str(INVITE)]['row']
        sample, battle = cast_sample(manager, scope, None, row)
        if math.dist(sample['physical_position'][:2], (peer.member['x'], peer.member['y'])) > row['selection']['distanceMax']:
            raise ValueError('该玩家距离过远')
        if now < manager.cooldowns.get((entry.actor, INVITE), 0):
            raise ValueError('邀坐尚在冷却')
        before = entry.fresh_state(scope)
        current = dict(scope=scope, powers=store.state.powers, battle=battle, literal_book_root=ROOT,
                       target=target, target_is_player=True)
        # 目标本人在投递时校验其当前状态。
        before['buffs'].pop(str(target), None)
        entry.check(row, before, current)
        before_cast(entry, row, before, current)
        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
        tag, = row['functions']['LogicFunc']['frames'][0]['operations']
        ms = int(row['cdLength'])
        expires = min(own['until'], now + int(args(tag)[3])/1000)
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, state, serial
        self.offers[peer.lease.token] = Offer(team.lease, target_scope, group, seat[0]['serial'], expires)
        manager.cooldowns[(entry.actor, INVITE)] = now+ms/1000
        return [*packets, build_cast_visual_probe(INVITE, entry.actor, flow, routine=0x101,
                    caster_direction=direction, target=target), build_cooldown_instance([CooldownRow(1, INVITE, ms, ms)])]

    def join(self, manager, team, scope, packet, flow):
        now = manager.clock()
        offer = self.offers.get(team.lease.token)
        if (offer is None or offer.scope != scope or offer.permit is None or offer.pose is not None
                or self._current_seat(offer, now) is None):
            raise ValueError('当前没有有效的占卜邀约')
        group, entry = offer.group, manager.c.active[0].entry_skills
        table, = group['actors']
        public = group.get('public_wenxin')
        store = manager.c.active[2].store
        selected, direction = selection(packet)
        if (selected != table or entry is not offer.entry or group['wenxin'].get('guest') is not None
                or store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0):
            raise ValueError('请选择邀请你的占卜台')
        if public and self.registry.wenxin_views.select(team.lease, scope, table) is not group:
            raise ValueError('请靠近本次邀约的占卜台')
        if now < manager.cooldowns.get((entry.actor, JOIN), 0):
            raise ValueError('赴邀尚在冷却')
        row = source()['invite_actions'][str(JOIN)]['row']
        sample, battle = cast_sample(manager, scope, group, row)
        before = entry.fresh_state(scope)
        if not self._eligible(entry, before, now):
            raise ValueError('当前姿态无法赴邀')
        worker, packets = prepare_seat(entry, store, row, scope, before, sample, battle, table)
        seat = worker.state['buffs'].pop(str(table))[str(GUEST_OCCUPIED)]
        owned = worker.state['buffs'][str(entry.actor)]
        pose = owned[str(GUEST_POSE)]
        bindings = tuple((bid, owned[str(bid)]['serial']) for bid in (GUEST_POSE, LOCK, 400256))
        visual = build_cast_visual_probe(JOIN, entry.actor, flow, routine=0x101, caster_direction=direction, target=table)
        occupied = build_buff_add(table, GUEST_OCCUPIED, entry.actor, seat['serial'], 0, run_forever=True)
        ms = int(row['cdLength'])
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, worker.state, worker.serial
        offer.pose, offer.bindings = pose['serial'], bindings
        offer.opening = (occupied, bytes.fromhex(pose['literal_native_add']), visual)
        offer.owner_removals = (build_buff_remove(entry.actor, GUEST_POSE, pose['serial']),
                                build_buff_remove(table, GUEST_OCCUPIED, seat['serial']))
        group['wenxin']['guest'] = offer
        group['wenxin']['marks'][str(GUEST_OCCUPIED)] = seat
        if public:
            views = self.registry.wenxin_views
            view = views.views[team.lease.token][table]
            packets = [ViewPacket(p, team.lease, table, view, 'add', delivery=views,
                                  mark=(GUEST_OCCUPIED, seat['serial'])) if p == occupied else p for p in packets]
        manager.cooldowns[(entry.actor, JOIN)] = now+ms/1000
        return [*packets, visual, build_cooldown_instance([CooldownRow(1, JOIN, ms, ms)])]

    def poll(self, manager, lease, scope):
        from fashion_wenxin_reading import poll_guest
        from literal_skill_books import status_parameters

        offer = self.offers.get(lease.token)
        if offer is None:
            return []
        now = manager.clock()
        seat = self._current_seat(offer, now)
        if offer.scope != scope or seat is None:
            return self.depart(lease, scope)
        if offer.permit is not None:
            return poll_guest(offer)
        own = offer.group['wenxin']
        entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
        state = entry.fresh_state(scope)
        if (store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0
                or not self._eligible(entry, state, now)):
            self.depart(lease, scope)
            return []
        worker = copy.copy(entry)
        worker.state = state
        table, = offer.group['actors']
        host = offer.owner.actor
        host_pose, marker = seat
        packets = []
        if not offer.group.get('public_wenxin'):
            definition = source()['buffs'][str(POSE)]
            packets.extend((own['spawn'], build_buff_add(table, TABLE, host, 1, math.ceil((own['until']-now)*1000)),
                            build_buff_add(host, POSE, table, offer.wait_serial, math.ceil((host_pose['until']-now)*1000),
                                           statuses=status_parameters(POSE, definition)),
                            build_buff_add(table, OCCUPIED, host, marker, 0, run_forever=True)))
            offer.view_removals = (build_buff_remove(host, POSE, offer.wait_serial),
                                   build_buff_remove(table, OCCUPIED, marker), build_buff_remove(table, TABLE, 1),
                                   build_npc_leave(table))
        offer.permit = apply_bound(worker, INVITED, offer.owner.actor, math.ceil((offer.until-now)*1000), INVITE, packets)
        offer.entry = entry
        entry.scope, entry.state, entry.serial = scope, state, worker.serial
        return packets

    @staticmethod
    def _eligible(entry, state, now):
        return not any(entry.members(state, entry.actor, kind, value, now)
                       for kind, value in (('ID', POSE), ('ID', GUEST_POSE), ('Category', 103)))

    def owner_poll(self, group, now):
        own = group['wenxin']
        offer = own.get('guest')
        if offer is None:
            return []
        if self._current_seat(offer, now) is None:
            del own['guest']
            del own['marks'][str(GUEST_OCCUPIED)]
            removals = tuple(p for p in offer.owner_removals if p in group['birth_removals'])
            group['birth_removals'] = tuple(p for p in group['birth_removals'] if p not in removals)
            return list(removals)
        if offer.opening:
            opening, offer.opening = offer.opening, ()
            group['birth_removals'] += offer.owner_removals
            return list(opening)
        return []

    def owner_response_sent(self, lease, packet):
        if (type(packet) is not bytes or int.from_bytes(packet[4:8], 'big') != 0x161
                or int.from_bytes(packet[24:28], 'big') != GUEST_POSE):
            return
        binding = self.registry.wenxin_views.live(int.from_bytes(packet[28:36], 'big'))
        if binding is None or binding[0] is not lease:
            return
        offer = binding[1]['wenxin'].get('guest')
        if offer is None:
            return
        pose = bound(offer.entry, offer.scope, GUEST_POSE, offer.pose)
        if pose is not None and packet == bytes.fromhex(pose['literal_native_add']):
            offer.owner_pose_serial = pose['serial']

    def depart(self, lease, scope):
        from fashion_wenxin_reading import stop_guest

        offer = self.offers.pop(lease.token, None)
        if offer is None or offer.entry is None:
            return []
        entry = offer.entry
        packets = stop_guest(offer)
        packets.extend(remove_bound(entry, offer.scope, INVITED, offer.permit))
        for buff, serial in offer.bindings:
            packets.extend(remove_bound(entry, offer.scope, buff, serial))
        if offer.pose is not None and not offer.group.get('public_wenxin'):
            packets.append(offer.owner_removals[1])
        # 保留主方已看见的标记清理，交给主方自己的轮询。
        return [*packets, *offer.view_removals] if offer.scope == scope else []

