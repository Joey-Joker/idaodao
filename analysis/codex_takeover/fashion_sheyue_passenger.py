"""射月邀约及独立来客座位。"""
import copy
import math
from contextlib import nullcontext
from dataclasses import dataclass

import fashion_sheyue as cannon
import fashion_sheyue_flight as flight
from fashion_xiangsi_trees import Packet as ViewPacket
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe

def interact(manager, packet, scope, flow):
    team = manager._online_team()
    spell = int.from_bytes(packet[32:36], 'big')
    with team.registry.lock if team is not None else nullcontext():
        if spell == cannon.CONTROL:
            return cannon.control(manager, packet, scope, flow)
        if spell in (*cannon.FIRE, cannon.WASH):
            from fashion_sheyue_firing import action
            return action(manager, packet, scope, flow, spell)
        if team is None:
            raise ValueError('当前没有可用的炮台邀约连接')
        team._publish()
        guests = team.registry.cannon_guests
        return (guests.invite if spell == cannon.INVITE else guests.sit)(manager, team, scope, packet, flow)


def _bound(entry, scope, buff, serial):
    if entry.scope == scope and entry.state is not None:
        row = entry.state['buffs'].get(str(entry.actor), {}).get(str(buff))
        if row is not None and row['serial'] == serial and row['until'] > entry.clock():
            return row
    return None


def _sample(manager, scope):
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample['native_status']['battle'] if sample else {}
    if battle.get('known') is not True:
        raise ValueError('暂时无法确认角色状态')
    return sample, battle['value']


def _check_cooldown(manager, actor, row, now):
    if now < max(manager.cooldowns.get((actor, row['group_at8']), 0),
                 manager.cooldowns.get((actor, cannon.GCD), 0)):
        raise ValueError('炮台动作尚在冷却')


@dataclass
class Offer:
    owner: object
    scope: tuple
    group: dict
    ready: int
    until: float
    entry: object | None = None
    permit: int | None = None
    pose: int | None = None
    markers: tuple = ()
    opening: tuple = ()
    owner_removals: tuple = ()
    actions: tuple = ()
    shot: tuple | None = None
    owner_ejection: bytes | None = None


class Guests:
    def __init__(self, registry):
        self.registry = registry
        self.offers = {}

    def _live(self, offer, now):
        group, scope = offer.group, offer.group['scope']
        own = group['cannon']
        manager = own['manager']
        if (offer.owner.token not in self.registry.peers or manager.groups.get(cannon.ROOT) is not group
                or manager._scope() != scope or manager.terrain.sender is not own['sender']
                or now >= group['until'] or own['store'].state.travel['pending'] is not None
                or cannon.ROOT not in manager.c.profile.get('_literal_book_skills', ())
                or not self.registry.interaction_invites.live_scope(scope)
                or not self.registry.interaction_invites.live_scope(offer.scope)):
            return False
        if offer.pose is not None:
            return _bound(offer.entry, offer.scope, cannon.PASSENGER, offer.pose) is not None
        return (now < offer.until and _bound(own['entry'], scope, cannon.READY, offer.ready) is not None
                and (offer.permit is None or _bound(offer.entry, offer.scope, cannon.INVITED, offer.permit) is not None))

    @staticmethod
    def _eligible(entry, state, now):
        return not any(entry.members(state, entry.actor, kind, bid, now) for kind, bid in (
            ('ID', cannon.READY), ('ID', cannon.PASSENGER), ('Category', 48), ('Category', 103)))

    def invite(self, manager, team, scope, packet, flow):
        from literal_skill_books import before_cast
        from native_entry_skills import args
        from native_fashion_summons import prepare_cast_state

        group = manager.groups.get(cannon.ROOT)
        now = manager.clock()
        if group is None or group['scope'] != scope or now >= group['until']:
            raise ValueError('没有可用于邀约的炮台')
        own = group['cannon']
        entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
        if (own['entry'] is not entry or own['store'] is not store or own['sender'] is not manager.terrain.sender
                or cannon.ROOT not in manager.c.profile.get('_literal_book_skills', ())
                or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None):
            raise ValueError('当前不能发出炮台邀约')
        target, direction = cannon.selection(packet)
        peer = self.registry.peers.get(self.registry.actors.get(target))
        if peer is None or peer.lease is team.lease:
            raise ValueError('请选择可邀约的友人')
        target_scope = self.registry.interaction_invites._scope(peer)
        row = cannon.source()['passenger_actions'][str(cannon.INVITE)]['row']
        _check_cooldown(manager, entry.actor, row, now)
        sample, battle = _sample(manager, scope)
        if math.dist(sample['physical_position'][:2], (peer.member['x'], peer.member['y'])) > row['selection']['distanceMax']:
            raise ValueError('受邀角色距离过远')
        before = entry.fresh_state(scope)
        ready = before['buffs'].get(str(entry.actor), {}).get(str(cannon.READY))
        if ready is None or (entry, cannon.READY, ready['serial']) not in group['owned_buffs']:
            raise ValueError('当前没有炮台邀约资格')
        # 原目标在受邀连接上检查其状态，房主只提交本端施放与邀请。
        before['buffs'].pop(str(target), None)
        context = dict(scope=scope, powers=store.state.powers, battle=battle,
                       literal_book_root=cannon.ROOT, target=target, target_is_player=True)
        entry.check(row, before, context)
        before_cast(entry, row, before, context)
        grant, = row['functions']['LogicFunc']['frames'][0]['operations']
        until = min(own['buffs'][str(cannon.COUNTDOWN)]['until'], now + int(args(grant)[3])/1000)
        offer = Offer(team.lease, target_scope, group, ready['serial'], until)
        existing = self.offers.get(peer.lease.token)
        if ((scope[1], scope[3]) != (target_scope[1], target_scope[3]) or not self._live(offer, now)
                or existing is not None and existing.permit is not None):
            raise ValueError('当前无法向该角色发出邀约')
        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=cannon.ROOT)
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, state, serial
        self.offers[peer.lease.token] = offer
        visual = build_cast_visual_probe(cannon.INVITE, entry.actor, flow, routine=0x101,
                                         caster_direction=direction, target=target)
        return [*packets, visual, *cannon.start_cooldowns(manager, entry.actor, row, now)]

    def sit(self, manager, team, scope, packet, flow):
        from literal_skill_books import before_cast
        from native_fashion_summons import prepare_cast_state

        offer = self.offers.get(team.lease.token)
        now = manager.clock()
        if (offer is None or offer.scope != scope or offer.permit is None or offer.pose is not None
                or not self._live(offer, now)):
            raise ValueError('当前没有有效的坐炮邀约')
        group, entry = offer.group, manager.c.active[0].entry_skills
        own, store = group['cannon'], manager.c.active[2].store
        table, = group['actors']
        selected, direction = cannon.selection(packet)
        if (entry is not offer.entry or selected != table or own.get('passenger') is not None
                or store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0):
            raise ValueError('请选中本次邀约的炮台空位')
        if group.get('public_cannon') and not self.registry.cannon_views.select(team.lease, scope, table):
            raise ValueError('请靠近本次邀约的炮台')
        rows = cannon.source()['passenger_actions']
        row = rows[str(cannon.SIT)]['row']
        _check_cooldown(manager, entry.actor, row, now)
        sample, battle = _sample(manager, scope)
        if (sample['position'][3] != own['layer']
                or math.dist(sample['physical_position'], own['position']) > row['selection']['distanceMax']):
            raise ValueError('请靠近本次邀约的炮台')
        before = entry.fresh_state(scope)
        if not self._eligible(entry, before, now):
            raise ValueError('当前姿态无法坐炮')
        before['buffs'][str(table)] = own['buffs']
        context = dict(scope=scope, powers=store.state.powers, battle=battle,
                       literal_book_root=cannon.ROOT, target=table)
        entry.check(row, before, context)
        if any(entry.condition(frame['conditions'], before, context) for frame in row['functions']['PreCastFunc']['frames']):
            raise ValueError('炮口当前无法入座')
        before_cast(entry, row, before, context)

        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=cannon.ROOT)
        state['buffs'][str(table)] = copy.deepcopy(own['buffs'])
        worker = copy.copy(entry)
        # 来客的本地序号各自计数，炮台不能复用上一位来客的标记序号。
        worker.state, worker.serial = state, max(serial, own['passenger_serial'])
        actions, _ = worker.operations(row, 'LogicFunc', state, context, packets)
        align, = actions
        if align != cannon.ALIGN:
            raise ValueError('原坐炮对朝向子段发生变化')
        worker.operations(rows[str(align)]['row'], 'LogicFunc', state, context, packets)
        apparatus = state['buffs'].pop(str(table))
        pose = state['buffs'][str(entry.actor)][str(cannon.PASSENGER)]
        markers = tuple((bid, apparatus[str(bid)]['serial']) for bid in cannon.BOARD_EFFECTS)
        visuals = tuple(build_cast_visual_probe(action, entry.actor, flow if action == cannon.SIT else 0,
                        routine=0x101, caster_direction=direction, target=table) for action in (cannon.SIT, align))
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, state, worker.serial
        own['buffs'] = apparatus
        own['passenger_serial'] = worker.serial
        own['passenger'] = offer
        offer.pose, offer.markers = pose['serial'], markers
        owner_buffs = [bytes.fromhex(apparatus[str(bid)]['literal_native_add']) for bid, _ in markers]
        offer.opening = (*owner_buffs, bytes.fromhex(pose['literal_native_add']), *visuals)
        offer.owner_removals = (build_buff_remove(entry.actor, cannon.PASSENGER, pose['serial']),
                                *(build_buff_remove(table, bid, serial) for bid, serial in markers))
        if group.get('public_cannon'):
            views = self.registry.cannon_views
            view = views.views[team.lease.token][table]
            public_marks = dict(zip(owner_buffs, markers, strict=True))
            packets = [ViewPacket(packet, team.lease, table, view, 'add', delivery=views, mark=public_marks[packet])
                       if packet in public_marks else packet for packet in packets]
        return [*packets, *visuals, *cannon.start_cooldowns(manager, entry.actor, row, now)]

    def poll(self, manager, lease, scope):
        offer = self.offers.get(lease.token)
        if offer is None:
            return []
        now = manager.clock()
        if scope != offer.scope or not self._live(offer, now):
            return self.depart(lease, scope)
        if offer.permit is not None:
            actions, offer.actions = offer.actions, ()
            return [*actions, *self._eject(manager, lease, scope, offer, now)]
        entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
        state = entry.fresh_state(scope)
        if (store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0
                or not self._eligible(entry, state, now)):
            return self.depart(lease, scope)
        group, own = offer.group, offer.group['cannon']
        table, = group['actors']
        packets = []
        if not group.get('public_cannon'):
            remaining = math.ceil((own['buffs'][str(cannon.COUNTDOWN)]['until']-now)*1000)
            packets.extend((own['spawn'], build_buff_add(table, cannon.COUNTDOWN, table, 1, remaining),
                            own['birth_packet']))
        worker = copy.copy(entry)
        worker.state = state
        worker.add_buff(state, entry.actor, cannon.INVITED, math.ceil((offer.until-now)*1000),
                        packets, source=offer.owner.actor, literal_book=True)
        if worker.serial == entry.serial:
            return self.depart(lease, scope)
        state['buffs'][str(entry.actor)][str(cannon.INVITED)].update(
            literal_book_anchor=cannon.ROOT, literal_book_source=cannon.INVITE)
        offer.permit, offer.entry = worker.serial, entry
        entry.scope, entry.state, entry.serial = scope, state, worker.serial
        return packets

    def _eject(self, manager, lease, scope, offer, now):
        if offer.shot is None:
            return []
        spell, heading, deadline = offer.shot
        if now >= deadline:
            offer.shot = None
            return []
        entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
        if (entry is not offer.entry or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None
                or manager.sheyue_flight is not None or manager.sheyue_guest_launch is not None):
            return self.depart(lease, scope)
        sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
        if sample is None:
            return []
        cannon_state = offer.group['cannon']
        maximum = cannon.source()['passenger_actions'][str(cannon.SIT)]['row']['selection']['distanceMax']
        if (sample['position'][3] != cannon_state['layer']
                or math.dist(sample['physical_position'], cannon_state['position']) > maximum):
            return self.depart(lease, scope)
        try:
            ejected = flight.eject_passenger(manager, scope, entry, sample, spell, heading)
        except ValueError as error:
            manager.emit('fashion_sheyue_launch_unavailable', actor=entry.actor, reason=str(error))
            offer.shot = None
            return []
        if ejected is None:
            offer.shot = None
            return []
        visual, packets = ejected
        offer.owner_ejection = visual
        return [*packets, visual, *self.depart(lease, scope)]

    def owner_poll(self, group, now):
        own = group['cannon']
        offer = own.get('passenger')
        if offer is None:
            return []
        if not self._live(offer, now):
            del own['passenger']
            for bid, serial in offer.markers:
                row = own['buffs'].get(str(bid))
                if row is not None and row['serial'] == serial:
                    del own['buffs'][str(bid)]
            packets = list(offer.owner_removals) if not offer.opening else []
            if offer.owner_ejection is not None:
                packets.append(offer.owner_ejection)
            return packets
        opening, offer.opening = offer.opening, ()
        return list(opening)

    def depart(self, lease, scope):
        offer = self.offers.pop(lease.token, None)
        if offer is None or offer.entry is None:
            return []
        entry = offer.entry
        packets = []
        if entry.scope == offer.scope and entry.state is not None:
            owned = entry.state['buffs'].get(str(entry.actor), {})
            for bid, serial in ((cannon.INVITED, offer.permit), (cannon.PASSENGER, offer.pose)):
                row = owned.get(str(bid))
                if row is not None and row['serial'] == serial:
                    del owned[str(bid)]
                    packets.append(build_buff_remove(entry.actor, bid, serial))
        if scope != offer.scope:
            return []
        if offer.group.get('public_cannon'):
            return packets
        table, = offer.group['actors']
        return [*packets, *offer.owner_removals[1:], build_buff_remove(table, cannon.COUNTDOWN, 1),
                build_buff_remove(table, cannon.BIRTH, 2), build_npc_leave(table)]
