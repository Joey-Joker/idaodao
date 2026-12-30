"""唤莲动作书经正式请求入口发送原载具场景消息。"""

import struct
import unittest
from unittest.mock import patch

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_lotus_aircraft as lotus
from fashion_lotus_aircraft import (
    AIR_ENTER, AIR_LEAVE, GETOFF_REQUEST, GETOFF_SKILL, GETON_REQUEST, GETON_RESULT,
    ROOT, SLOT_ACTION_NOTIFY, SYNC_GETOFF, SYNC_GETON, TAKE_SEAT_REQUEST, TAKE_SEAT_RESULT,
)
from skill_support import SKILL_RESTRICTED
from native_raid_team import Registry
from static.mall.emulate_empty_actor import CPU, OUTPUT


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def vehicle_request(mid, body, actor=fixture.ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, 1, actor, mid) + body


class LotusAircraftTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample
    online = fixture.PandaSummonTests.online
    guest = fixture.PandaSummonTests.guest

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, *, gender=1):
        fixture.PandaSummonTests.start(self, gender, book=2020004)

    def cast(self, flow=1):
        return self.c.handle_request(0x172, fixture.selected_cast(ROOT, flow=flow))

    def summon(self, flow=1):
        self.assertEqual(self.cast(flow), [])
        self.placement()
        out = self.m.poll()
        self.assertIn(AIR_ENTER, map(opcode, out))
        return self.m.groups[ROOT]['aircraft'], out

    def start_guest_ride(self, *, gender=1):
        self.start(gender=gender)
        registry = Registry(clock=lambda: self.now)
        other_actor = fixture.ACTOR + 1
        self.online(registry, self.c, fixture.ACTOR, fixture.SCENE)
        other, update, _ = self.guest(registry, other_actor, 'e'*32)
        snapshot = other.team_member
        other.team_member = lambda: dict(snapshot(), x=10000, y=20000, gender=1)
        other.team._publish()
        craft, _ = self.summon()
        self.c.handle_request(GETON_REQUEST, vehicle_request(GETON_REQUEST, struct.pack('>Q', craft)))
        return other, update, craft

    def assert_vehicle_member(self, packet, mid, aircraft):
        cpu = CPU(packet[8:])
        self.assertEqual(cpu.run(0x3C01F60), (0, len(packet) - 8))
        self.assertEqual(struct.unpack('<IIQBQ', cpu.bytes(OUTPUT, 25)),
                         (mid, 12, aircraft, 1, fixture.ACTOR))
        if mid == SYNC_GETON:
            self.assertEqual(struct.unpack('<i', cpu.bytes(OUTPUT + 0xD9, 4)), (-1,))
            self.assertEqual(struct.unpack('<i', cpu.bytes(OUTPUT + 0x13D, 4)), (0,))

    def placement(self, *, cylinder=True):
        self.assertIsNotNone(self.m.pending)
        query = self.sent[-1]
        self.assertEqual(query['type'], 'fashion_placement_query')
        payload = query['payload']
        self.assertEqual((payload['skill_id'], payload['position']), (ROOT, [10000., 20000., 3000.]))
        sequence = 1 + self.terrain.latest_player[1].get('placement_sequence', 0)
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=sequence)))
        self.assertTrue(self.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
            cylinder_ok=cylinder, summon_ok=None, sample_sequence=sequence)))

    def test_real_book_cast_native_decoder_cooldown_replacement_and_death(self):
        self.start()
        self.assertEqual(self.c.profile['_literal_book_skills'], [ROOT])
        self.assertEqual(self.cast(), [])
        self.placement()
        enter, result, cooldown, gcd = self.m.poll()
        self.assertEqual(opcode(enter), AIR_ENTER)
        self.assertEqual(decode_cooldown(cooldown)[1], [CooldownRow(1, ROOT, 1000, 1000)])
        self.assertEqual(decode_cooldown(gcd)[1], [CooldownRow(0, 0, 1000, 1000)])

        cpu = CPU(enter[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(enter) - 8))
        rid = self.m.groups[ROOT]['aircraft']
        self.assertEqual(struct.unpack('<IQIQQIiiiiiB', cpu.bytes(OUTPUT, 57)),
            (AIR_ENTER, rid, 8, fixture.ACTOR, 0, 100_000_000, 0, 0, 10000, 20000, 1750, 0))
        self.assertEqual(cpu.bytes(OUTPUT + 4 + 0x65, 2), b'\x00\x00')
        cpu = CPU(result[12:])
        self.assertEqual(cpu.run(0x3BEFEF0), (0, len(result) - 12))
        self.assertEqual(struct.unpack('<BQi', cpu.bytes(OUTPUT + 0x21A, 13)), (65, fixture.ACTOR, 0))
        self.assertEqual(self.cast(), [])
        self.assertIn(0x17D, map(opcode, self.cast(2)))

        self.now += 1
        self.sample()
        self.assertEqual(self.cast(2), [])
        self.placement()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            rejected = self.m.poll()
        self.assertIn(0x17D, map(opcode, rejected))
        self.assertTrue({AIR_ENTER, AIR_LEAVE}.isdisjoint(map(opcode, rejected)))
        self.assertEqual(self.m.groups[ROOT]['aircraft'], rid)

        self.assertEqual(self.cast(2), [])
        self.placement()
        leave, next_enter, _, _, gcd = self.m.poll()
        self.assertEqual(decode_cooldown(gcd)[1], [CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(opcode(next_enter), AIR_ENTER)
        cpu = CPU(leave[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(leave) - 8))
        self.assertEqual(struct.unpack('<IQ', cpu.bytes(OUTPUT, 12)), (AIR_LEAVE, rid))
        new_rid = self.m.groups[ROOT]['aircraft']
        self.assertNotEqual(new_rid, rid)
        self.store.state.powers[0] = (0, self.store.state.powers[0][1])
        leave, = self.m.poll()
        self.assertEqual(struct.unpack('>IQ', leave[8:]), (AIR_LEAVE, new_rid))
        self.assertEqual(self.m.poll(), [])

    def test_failed_placement_blocked_pose_and_failed_write_publish_nothing(self):
        self.start()
        self.assertEqual(self.cast(), [])
        self.placement(cylinder=False)
        self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})

        scope = self.m._scope()
        self.e.scope = scope
        self.e.state = self.e.fresh_state(scope)
        for buff in (1002, 301110):
            self.e.add_buff(self.e.state, self.e.actor, buff, 5000, [])
        buffs = self.e.state['buffs'][str(self.e.actor)]
        self.assertEqual(self.cast(), [])
        self.e.add_buff(self.e.state, self.e.actor, 1012, 5000, [])
        self.placement()
        self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertEqual(set(buffs), {'1002', '301110', '1012'})

        del buffs['1012']
        self.assertEqual(self.cast(), [])
        self.placement()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})
        self.assertEqual(set(buffs), {'1002', '301110'})

        self.assertEqual(self.cast(), [])
        self.placement()
        self.assertIn(AIR_ENTER, map(opcode, self.m.poll()))
        self.assertEqual(self.e.state['buffs'][str(self.e.actor)], {})

    def test_only_current_owner_near_lotus_can_board_and_leave(self):
        self.start()
        rid, _ = self.summon()
        body = struct.pack('>Q', rid)
        request = vehicle_request(GETON_REQUEST, body)
        for invalid in (vehicle_request(GETON_REQUEST, body, fixture.ACTOR + 1),
                        vehicle_request(GETON_REQUEST, struct.pack('>Q', rid ^ 1)), request[:-1]):
            self.assertEqual(self.c.handle_request(GETON_REQUEST, invalid), [])
        self.sample(x=11151)
        denied, = self.c.handle_request(GETON_REQUEST, request)
        self.assertEqual(struct.unpack('>IQI', denied[8:]), (GETON_RESULT, rid, SKILL_RESTRICTED))
        self.assertFalse(self.m.groups[ROOT]['boarded'])

        self.sample()
        attached, result = self.c.handle_request(GETON_REQUEST, request)
        self.assert_vehicle_member(attached, SYNC_GETON, rid)
        cpu = CPU(result[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(result) - 8))
        self.assertEqual(struct.unpack('<IQi', cpu.bytes(OUTPUT, 16)), (GETON_RESULT, rid, 0))
        self.assertTrue(self.m.groups[ROOT]['boarded'])
        self.assertEqual(self.c.handle_request(GETON_REQUEST, request), [result])

        self.assertEqual(self.c.handle_request(GETOFF_REQUEST, vehicle_request(GETOFF_REQUEST, b'\1')), [])
        detached, = self.c.handle_request(GETOFF_REQUEST, vehicle_request(GETOFF_REQUEST, b'\0'))
        self.assert_vehicle_member(detached, SYNC_GETOFF, rid)
        self.assertFalse(self.m.groups[ROOT]['boarded'])

    def test_getoff_skill_and_replace_leave_detach_the_bound_member(self):
        self.start()
        rid, _ = self.summon()
        request = vehicle_request(GETON_REQUEST, struct.pack('>Q', rid))
        self.c.handle_request(GETON_REQUEST, request)
        detached, result = self.c.handle_request(0x172, fixture.selected_cast(GETOFF_SKILL, flow=3))
        self.assert_vehicle_member(detached, SYNC_GETOFF, rid)
        self.assertEqual(struct.unpack_from('>IIQ', result, 8), (0x15F, GETOFF_SKILL, fixture.ACTOR))
        self.assertFalse(self.m.groups[ROOT]['boarded'])

        self.c.handle_request(GETON_REQUEST, request)
        self.now += 1
        self.sample()
        next_rid, out = self.summon(2)
        self.assertNotEqual(next_rid, rid)
        self.assertEqual(list(map(opcode, out[:3])), [SYNC_GETOFF, AIR_LEAVE, AIR_ENTER])
        self.assert_vehicle_member(out[0], SYNC_GETOFF, rid)

        self.c.handle_request(GETON_REQUEST, vehicle_request(GETON_REQUEST, struct.pack('>Q', next_rid)))
        detached, leave = self.m.clear()
        self.assert_vehicle_member(detached, SYNC_GETOFF, next_rid)
        self.assertEqual(struct.unpack('>IQ', leave[8:]), (AIR_LEAVE, next_rid))
        self.assertEqual(self.m.clear(), [])

    def test_native_seat_actions_require_boarding_and_leave_preserves_the_ride(self):
        self.start()
        aircraft, _ = self.summon()
        group = self.m.groups[ROOT]

        def take(seat, action, status=0):
            body = struct.pack('>ii', seat, action)
            packet, = self.c.handle_request(TAKE_SEAT_REQUEST, vehicle_request(TAKE_SEAT_REQUEST, body))
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3BD91A0), (0, len(packet) - 8))
            self.assertEqual(struct.unpack('<IQiiI', cpu.bytes(OUTPUT, 24)),
                             (TAKE_SEAT_RESULT, aircraft, seat, action, status))

        take(1, 1, SKILL_RESTRICTED)
        self.assertIsNone(group['seat'])
        self.c.handle_request(GETON_REQUEST, vehicle_request(GETON_REQUEST, struct.pack('>Q', aircraft)))
        self.assertTrue(group['boarded'])
        for seat, action in ((1, 1), (1, 2), (2, 1), (2, 2)):
            take(seat, action)
            self.assertEqual(group['seat'], (seat, action))

        body = struct.pack('>ii', 1, 1)
        wrong_actor = vehicle_request(TAKE_SEAT_REQUEST, body, fixture.ACTOR + 1)
        self.assertEqual(self.c.handle_request(TAKE_SEAT_REQUEST, wrong_actor), [])
        for seat, action in ((1, 3), (3, 2), (5, 1), (-1, 2)):
            take(seat, action, SKILL_RESTRICTED)
            self.assertEqual(group['seat'], (2, 2))
        take(-1, 1)
        self.assertIsNone(group['seat'])
        self.assertTrue(group['boarded'])

        take(1, 1)
        detached, = self.c.handle_request(GETOFF_REQUEST, vehicle_request(GETOFF_REQUEST, b'\0'))
        self.assert_vehicle_member(detached, SYNC_GETOFF, aircraft)
        self.assertIsNone(group['seat'])
        take(1, 2, SKILL_RESTRICTED)

    def test_npc_seat_uses_native_action_notification_once_per_entry(self):
        self.start()
        aircraft, _ = self.summon()
        take = vehicle_request(TAKE_SEAT_REQUEST, struct.pack('>ii', 3, 1))
        blocked, = self.c.handle_request(TAKE_SEAT_REQUEST, take)
        self.assertEqual(struct.unpack('>IQiiI', blocked[8:]),
                         (TAKE_SEAT_RESULT, aircraft, 3, 1, SKILL_RESTRICTED))

        self.c.handle_request(GETON_REQUEST, vehicle_request(GETON_REQUEST, struct.pack('>Q', aircraft)))
        result, notify = self.c.handle_request(TAKE_SEAT_REQUEST, take)
        self.assertEqual(struct.unpack('>IQiii', result[8:]), (TAKE_SEAT_RESULT, aircraft, 3, 1, 0))
        cpu = CPU(notify[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(notify) - 8))
        self.assertEqual(struct.unpack('<IQQiiiiQii', cpu.bytes(OUTPUT, 52)),
                         (SLOT_ACTION_NOTIFY, aircraft, fixture.ACTOR, 1, 2, 0, 3, 0, 0, 0))
        self.assertEqual(self.c.handle_request(TAKE_SEAT_REQUEST, take), [result])

        off = vehicle_request(TAKE_SEAT_REQUEST, struct.pack('>ii', -1, 1))
        self.c.handle_request(TAKE_SEAT_REQUEST, off)
        self.assertEqual(self.c.handle_request(TAKE_SEAT_REQUEST, take), [result, notify])
        self.assertEqual([opcode(packet) for packet in self.m.clear()], [SYNC_GETOFF, AIR_LEAVE])

    def test_real_peer_invitation_acceptance_and_host_recast_cleanup(self):
        other, _, craft = self.start_guest_ride()
        other_actor = other.role['actor_id']
        ask = vehicle_request(lotus.INVITE_REQUEST, struct.pack('>Q', other_actor))
        reply, = self.c.handle_request(lotus.INVITE_REQUEST, ask)
        self.assertEqual(struct.unpack('>IQI', reply[8:]), (lotus.INVITE_RESULT, other_actor, 0))
        answer = vehicle_request(lotus.INVITE_ANSWER, struct.pack('>QI', fixture.ACTOR, 1), other_actor)
        self.assertEqual(other.handle_request(lotus.INVITE_ANSWER, answer), [])
        shown, host_board, invite = other.fashion_summons.poll()
        self.assertEqual(opcode(shown), AIR_ENTER)
        self.assert_vehicle_member(host_board, SYNC_GETON, craft)
        self.assertEqual(struct.unpack('>IQ', invite[8:]), (lotus.INVITE_ASK, fixture.ACTOR))

        guest_board, = other.handle_request(lotus.INVITE_ANSWER, answer)
        self.assertEqual(guest_board, lotus.board(craft, other_actor))
        self.assertEqual(other.handle_request(lotus.INVITE_ANSWER, answer), [])
        accepted, attached = self.m.poll()
        cpu = CPU(accepted[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(accepted) - 8))
        self.assertEqual(struct.unpack('<IQii', cpu.bytes(OUTPUT, 20)),
                         (lotus.INVITE_ANSWER_RESULT, other_actor, 1, 0))
        self.assertEqual(attached, guest_board)

        self.now += 1
        self.sample()
        _, replacement = self.summon(2)
        self.assertEqual(replacement[:3], [lotus.getoff(craft, other_actor), lotus.getoff(craft, fixture.ACTOR),
                                           lotus.leave(craft)])
        self.assertEqual(opcode(replacement[3]), AIR_ENTER)
        self.assertEqual(other.fashion_summons.poll(), [lotus.getoff(craft, other_actor),
            lotus.getoff(craft, fixture.ACTOR), lotus.leave(craft), replacement[3]])
        self.assertEqual(other.fashion_summons.poll(), [])

    def test_guest_decline_distance_recheck_and_own_dismount(self):
        other, update, craft = self.start_guest_ride()
        other_actor = other.role['actor_id']
        invite = vehicle_request(lotus.INVITE_REQUEST, struct.pack('>Q', other_actor))
        def answer(value):
            request = vehicle_request(lotus.INVITE_ANSWER, struct.pack('>QI', fixture.ACTOR, value), other_actor)
            return other.handle_request(lotus.INVITE_ANSWER, request)

        self.c.handle_request(lotus.INVITE_REQUEST, invite)
        other.fashion_summons.poll()
        self.assertEqual(answer(0), [])
        self.assertEqual(self.m.poll(), [lotus.invite_answer_result(other_actor, 0, 0)])
        self.c.handle_request(lotus.INVITE_REQUEST, invite)
        other.fashion_summons.poll()
        self.assertTrue(update(position=[12000, 20000, 1500, 0], physical_position=[12000, 20000, 3000]))
        self.assertEqual(answer(1), [])
        self.assertEqual(self.m.poll(), [lotus.invite_answer_result(other_actor, 1, SKILL_RESTRICTED)])

        self.assertTrue(update())
        self.c.handle_request(lotus.INVITE_REQUEST, invite)
        other.fashion_summons.poll()
        self.assertEqual(list(map(opcode, answer(1))), [SYNC_GETON])
        self.m.poll()
        off = vehicle_request(GETOFF_REQUEST, b'\0', other_actor)
        self.assertEqual(other.handle_request(GETOFF_REQUEST, off), [lotus.getoff(craft, other_actor)])
        self.assertEqual(self.m.poll(), [lotus.getoff(craft, other_actor)])
        self.assertTrue(self.m.groups[ROOT]['boarded'])

    def join_duet_guest(self):
        other, _, craft = self.start_guest_ride(gender=0)
        guest = other.role['actor_id']
        invite = vehicle_request(lotus.INVITE_REQUEST, struct.pack('>Q', guest))
        self.c.handle_request(lotus.INVITE_REQUEST, invite)
        other.fashion_summons.poll()
        reply = vehicle_request(lotus.INVITE_ANSWER, struct.pack('>QI', fixture.ACTOR, 1), guest)
        self.assertEqual(list(map(opcode, other.handle_request(lotus.INVITE_ANSWER, reply))),
                         [SYNC_GETON])
        self.m.poll()
        return other, craft

    def choose_seat(self, coordinator, seat, action):
        packet = vehicle_request(TAKE_SEAT_REQUEST, struct.pack('>ii', seat, action), coordinator.role['actor_id'])
        return coordinator.handle_request(TAKE_SEAT_REQUEST, packet)

    def duet(self, coordinator, fields):
        packet = vehicle_request(lotus.ACTION_REQUEST, struct.pack('>iiiiQii', *fields), coordinator.role['actor_id'])
        return coordinator.handle_request(lotus.ACTION_REQUEST, packet)

    def test_duet_requires_current_complementary_seats_and_releases_both(self):
        other, craft = self.join_duet_guest()
        guest = other.role['actor_id']
        offer = (1, 1, 1, 5, guest, 5, 2)
        accept = (2, 2, 0, 5, fixture.ACTOR, 5, 1)
        self.assertEqual(self.duet(other, accept), [lotus.action_result(accept, SKILL_RESTRICTED)])
        delta, reply = self.duet(self.c, offer)
        self.assertEqual(reply, lotus.action_result(offer, 0))
        cpu = CPU(delta[8:])
        self.assertEqual(cpu.run(0x3C01F60), (0, len(delta)-8))
        self.assertEqual(struct.unpack('<IIQBQ', cpu.bytes(OUTPUT, 25)),
                         (lotus.SYNC_SEAT, 12, craft, 1, fixture.ACTOR))
        self.assertEqual(tuple(struct.unpack('<i', cpu.bytes(OUTPUT+offset, 4))[0]
                               for offset in (0xD9, 0x13D, 0x1A1, 0x205)), (-1, 0, 5, 1))
        self.assertEqual(other.fashion_summons.poll(), [delta, lotus.action_notify(craft, fixture.ACTOR, offer)])
        self.assertEqual(self.duet(other, accept), [lotus.action_result(accept, SKILL_RESTRICTED)])
        self.assertEqual(self.choose_seat(other, 5, 1), [lotus.seat_result(craft, 5, 1, SKILL_RESTRICTED)])
        self.assertEqual(self.choose_seat(other, 5, 2), [lotus.seat_result(craft, 5, 2, 0)])

        reply, notify = self.duet(other, accept)
        cpu = CPU(reply[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(reply)-8))
        self.assertEqual(struct.unpack('<IiiiiQiiI', cpu.bytes(OUTPUT, 40)), (lotus.ACTION_RESULT, *accept, 0))
        self.assertEqual(notify, lotus.action_notify(craft, guest, accept))
        self.assertEqual(self.m.poll(), [lotus.seat_sync(craft, guest, None, (5, 2)), notify])
        self.assertEqual(self.duet(other, accept), [lotus.action_result(accept, SKILL_RESTRICTED)])

        host_release = lotus.seat_sync(craft, fixture.ACTOR, (5, 1), None)
        self.assertEqual(self.choose_seat(other, -1, 1), [lotus.seat_result(craft, -1, 1, 0), host_release])
        self.assertEqual(self.m.poll(), [host_release, lotus.seat_sync(craft, guest, (5, 2), None)])
        self.assertIsNone(self.m.groups[ROOT]['seat'])

    def test_duet_decline_then_request_again_and_direct_start_for_ready_peer(self):
        other, craft = self.join_duet_guest()
        guest = other.role['actor_id']
        offer = (1, 1, 1, 5, guest, 5, 2)
        decline = (2, 3, 5, 5, fixture.ACTOR, 5, 1)
        failed_seating = (2, 4, 0, 2, fixture.ACTOR, 5, 1)
        immediate = (2, 2, 2, 5, fixture.ACTOR, 5, 1)
        self.duet(self.c, offer)
        other.fashion_summons.poll()
        self.assertEqual(self.duet(other, decline), [lotus.action_result(decline, 0)])
        self.assertEqual(self.m.poll(), [lotus.action_notify(craft, guest, decline)])
        self.assertEqual(self.duet(self.c, offer), [lotus.action_result(offer, 0)])
        self.assertEqual(other.fashion_summons.poll(), [lotus.action_notify(craft, fixture.ACTOR, offer)])
        self.assertEqual(self.duet(other, failed_seating), [lotus.action_result(failed_seating, 0)])
        self.assertEqual(self.m.poll(), [lotus.action_notify(craft, guest, (2, 4, 0, 5, fixture.ACTOR, 5, 1))])

        delta, reply, notify = self.duet(other, immediate)
        self.assertEqual(delta, lotus.seat_sync(craft, guest, None, (5, 2)))
        self.assertEqual(reply, lotus.action_result(immediate, 0))
        self.assertEqual(notify, lotus.action_notify(craft, guest, immediate))
        self.assertEqual(self.duet(other, immediate), [reply, notify])
        off = vehicle_request(GETOFF_REQUEST, b'\0', guest)
        other.handle_request(GETOFF_REQUEST, off)
        self.assertEqual(self.m.poll(), [lotus.seat_sync(craft, fixture.ACTOR, (5, 1), None),
                                        lotus.getoff(craft, guest)])
        self.assertIsNone(self.m.groups[ROOT]['seat'])

    def test_nearby_guest_getin_uses_owner_approval_and_native_local_board(self):
        other, _, craft = self.start_guest_ride()
        guest = other.role['actor_id']
        visible = other.fashion_summons.poll()
        self.assertEqual(list(map(opcode, visible)), [AIR_ENTER, SYNC_GETON])
        self.assert_vehicle_member(visible[1], SYNC_GETON, craft)
        request = vehicle_request(lotus.GETIN_REQUEST, struct.pack('>Q', craft), guest)
        approve = vehicle_request(lotus.GETIN_ANSWER, struct.pack('>QI', guest, 1))
        self.assertEqual(other.handle_request(lotus.GETIN_REQUEST, request), [])
        self.assertEqual(other.handle_request(lotus.GETIN_REQUEST, request), [])
        self.assertEqual(self.c.handle_request(lotus.GETIN_ANSWER, approve), [])
        self.assertEqual(other.fashion_summons.poll(), [])
        ask, = self.m.poll()
        self.assertEqual(ask, lotus.getin_ask(guest))
        self.assertEqual(self.m.poll(), [])

        self.assertEqual(self.c.handle_request(lotus.GETIN_ANSWER, approve), [])
        self.assertEqual(self.m.poll(), [])
        approved, entered = other.fashion_summons.poll()
        self.assertEqual(approved, lotus.getin_answer_result(fixture.ACTOR, 1, 0))
        cpu = CPU(entered[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(entered)-8))
        self.assertEqual(struct.unpack('<IQI', cpu.bytes(OUTPUT, 16)), (lotus.GETIN_RESULT, craft, 0))
        self.assertEqual(self.m.poll(), [lotus.board(craft, guest)])
        self.assertEqual(other.fashion_summons.poll(), [])

    def test_getin_decline_distance_change_and_recast_cancel_pending_approval(self):
        other, update, craft = self.start_guest_ride()
        guest = other.role['actor_id']
        other.fashion_summons.poll()
        request = vehicle_request(lotus.GETIN_REQUEST, struct.pack('>Q', craft), guest)
        rejected = lotus.getin_result(craft, SKILL_RESTRICTED)
        with patch.object(other.fashion_summons, 'terrain', None):
            self.assertEqual(other.handle_request(lotus.GETIN_REQUEST, request), [rejected])

        def apply_and_answer(agreed):
            self.assertEqual(other.handle_request(lotus.GETIN_REQUEST, request), [])
            self.assertEqual(self.m.poll(), [lotus.getin_ask(guest)])
            answer = vehicle_request(lotus.GETIN_ANSWER, struct.pack('>QI', guest, agreed))
            self.assertEqual(self.c.handle_request(lotus.GETIN_ANSWER, answer), [])

        apply_and_answer(0)
        self.assertEqual(other.fashion_summons.poll(), [lotus.getin_answer_result(fixture.ACTOR, 0, 0)])
        apply_and_answer(1)
        self.assertTrue(update(position=[12000, 20000, 1500, 0], physical_position=[12000, 20000, 3000]))
        self.assertEqual(other.fashion_summons.poll(), [rejected])
        self.assertEqual(self.m.poll(), [])

        self.assertTrue(update())
        apply_and_answer(1)
        self.now += 1
        self.sample()
        _, new = self.summon(2)
        self.assertEqual(other.fashion_summons.poll(), [lotus.getoff(craft, fixture.ACTOR), lotus.leave(craft),
                                                       new[2], rejected])
        self.assertEqual(other.handle_request(lotus.GETIN_REQUEST, request), [rejected])
