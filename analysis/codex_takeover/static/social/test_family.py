"""帮派协议及服务路由；所有有效回包均由原decoder核实。"""
from pathlib import Path
import hashlib
import struct
import sys
import unittest
from unittest.mock import Mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
import family_protocol as wire
import family_free_war as war
from native_family import FamilyService
from native_social import SocialError
from social_state import initial as initial_social
from emulate_empty_actor import CPU, OUTPUT, STREAM


def request(mid, body, actor=123):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 0, actor, mid) + body


class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.social = Mock()
        self.social.badge_profile.return_value = {'family_id': 0}
        self.social.mall.nonce = 'family-test-session'
        self.social.mall.store.state.social = initial_social()
        self.social.mall.store.wall_clock.return_value = 1800000000
        self.social.mall.store.mono_clock.return_value = 1
        self.social.families.return_value = []
        self.social.family_for.return_value = None
        self.social.receive_reviews.return_value = (None, 0)
        self.social.invitation_updates.return_value = ([], [])
        self.social.family_free_war_view.return_value = (((), (), 0, 0, ()), None, ())
        self.social.friendship_view.return_value = ((), (), (), (), (), ())
        self.social.family_union_view.return_value = ((), None, (), None, (), ())
        self.social.maintain_family.return_value = None
        self.social.salary_claimed.return_value = False
        self.social.activity_statuses.return_value = ((False, 0, 0), False, None, 0)
        self.social.settle_haihe.return_value = []
        self.social.settle_manor_raid_rewards.return_value = []
        self.social.create_family.side_effect = SocialError('没有建帮材料')
        self.social.join_family.side_effect = SocialError('没有找到该帮派')
        self.service = FamilyService(123, lambda event, **fields: self.events.append((event, fields)), self.social, clock=lambda: 1800000000)

    def answer(self, mid, body):
        packets = self.service.handle_request(mid, request(mid, body))
        self.assertEqual(len(packets), 2)
        return packets[0]

    def original(self, packet, address, reverse=False):
        self.assertEqual(struct.unpack_from('>I', packet)[0], len(packet))
        self.assertEqual(packet[4:8], packet[8:12])
        body = packet[12:]
        cpu = CPU(body)
        if reverse:
            cpu.reg['rcx'], cpu.reg['rdx'] = STREAM, OUTPUT
        self.assertEqual(cpu.run(address), (0, len(body)))
        return cpu

    def test_list_releases_query_with_empty_count_and_echoes_sort(self):
        packet = self.answer(wire.LIST_REQ, struct.pack('>iii', 2, 10, 19))
        cpu = self.original(packet, 0x39d1000)
        self.assertEqual([cpu.read(OUTPUT + offset, 4) for offset in (0, 4, 8, 12, 16)], [0, 0, 2, 0, 19])

    def test_native_chancellor_requests_and_nonempty_responses(self):
        actors = (281475032260658, 281475032260659, 281475032260660, 281475032260661)
        for members in ((), actors):
            body = struct.pack(f'>i{len(members)}Q', len(members), *members)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x39ad1e0), (0, len(body)))
            self.assertEqual(wire.decode_request(wire.SET_CHANCELLORS_REQ, request(wire.SET_CHANCELLORS_REQ, body), 123),
                             {'members': list(members)})
            result = self.original(wire.build_chancellors(members), 0x39d9190)
            self.assertEqual(result.read(OUTPUT+4, 4), len(members))
            self.assertEqual(tuple(result.read(OUTPUT+8+8*i, 8) for i in range(len(members))), members)
        for body in (struct.pack('>i', -1), struct.pack('>i5Q', 5, *actors, 125),
                     struct.pack('>i2Q', 2, actors[0], actors[0]), struct.pack('>iQ', 1, 0),
                     struct.pack('>i', 1), bytes(5)):
            with self.assertRaises(ValueError):
                wire.decode_request(wire.SET_CHANCELLORS_REQ, request(wire.SET_CHANCELLORS_REQ, body), 123)
        self.original(wire.build_set_chancellors_result(), 0x38e83d0, reverse=True)
        for granted in (False, True):
            notice = self.original(wire.build_chancellor_notice(99, '领队', granted), 0x39c2650)
            self.assertEqual((notice.read(OUTPUT, 8), notice.read(OUTPUT+0x28, 1)), (99, int(granted)))

    def test_native_free_war_requests_and_nonempty_snapshots(self):
        actor = 123
        for maps in ((), (10011,), (10011, 10013, 10021)):
            body = struct.pack('>QB3i', 99, len(maps), *maps, *([0]*(3-len(maps))))
            self.assertEqual(CPU(body).run(0x39c7b00), (0, len(body)))
            self.assertEqual(wire.decode_request(war.DECLARE_REQ, request(war.DECLARE_REQ, body), actor),
                             dict(target=99, maps=maps))
        body = struct.pack('>Q', 99)
        self.assertEqual(CPU(body).run(0x39c7d00), (0, len(body)))
        self.assertEqual(wire.decode_request(war.FINISH_REQ, request(war.FINISH_REQ, body), actor),
                         dict(target=99, maps=()))
        for body in (struct.pack('>QB3i', 99, 4, 10011, 10013, 10021),
                     struct.pack('>QB3i', 99, 2, 10011, 10011, 0),
                     struct.pack('>QB3i', 99, 0, 0, 0, 0)+b'\0'):
            with self.assertRaises(ValueError):
                wire.decode_request(war.DECLARE_REQ, request(war.DECLARE_REQ, body), actor)
        for mid in war.ACTIONS:
            cpu = self.original(war.build_result(mid, wire.LOCAL_REJECT), 0x38f24d0)
            self.assertEqual(cpu.read(OUTPUT, 4), wire.LOCAL_REJECT & 0xffffffff)
        family = dict(id=99, name='对战帮派', word='', leader=actor, logo=1, alliance=5, level=5,
                      exp=0, money=12_345_678, jade=0, health=420, member_max=150,
                      created_at=1799990000, power=1234, members=[])
        row = (404, family, dict(maps=[10011, 10013], ends=1800007200))
        for notify in (False, True):
            cpu = self.original(war.build_info([row], [row], 1799942400, 1, notify=notify), 0x39debf0)
            self.assertEqual(cpu.read(OUTPUT, 1), 1)
        info = self.original(wire.build_family_info(family), 0x39ca6a0)
        self.assertEqual(info.read(OUTPUT+0x61, 4), 1234)
        simple = wire.build_family_simple(family)
        cpu = CPU(simple[20:])
        self.assertEqual(cpu.run(0x39ce880), (0, len(simple)-20))
        self.assertEqual(cpu.read(OUTPUT+0x41, 4), 1234)

    def test_native_union_war_requests_inquiry_and_preference_snapshot(self):
        import family_union_war as union_war

        battle, target = 0x123456789abcdef0, 0xfedcba987654321
        for enabled in (False, True):
            toggle = bytes((enabled,))
            self.assertEqual(CPU(toggle).run(0x39d1400), (0, 1))
            self.assertEqual(wire.decode_request(union_war.AUTO_REQ, request(union_war.AUTO_REQ, toggle), 123),
                             dict(enabled=enabled))
            reply = self.original(union_war.build_auto(enabled), 0x38f4dd0)
            self.assertEqual((reply.read(OUTPUT, 4), reply.read(OUTPUT+4, 1)), (0, enabled))
            answer = struct.pack('>QBQ', battle, enabled, target)
            self.assertEqual(CPU(answer).run(0x39e2fb0), (0, len(answer)))
            self.assertEqual(wire.decode_request(union_war.ANSWER_REQ, request(union_war.ANSWER_REQ, answer), 123),
                             dict(war_id=battle, enter=enabled, target=target))
            family = dict(id=target, name='守卫同盟', word='盟', level=5, logo=1, alliance=5,
                          exp=12, money=7_000_000, jade=0, warehouse_auth=[(1, 20)], auto_war=enabled)
            snapshot = self.original(wire.build_family_simple(family), 0x39d3750)
            self.assertEqual(snapshot.read(OUTPUT+0x468, 1), enabled)
        for mid, body in ((union_war.AUTO_REQ, b'\x02'),
                          (union_war.ANSWER_REQ, struct.pack('>QBQ', battle, 2, target)),
                          (union_war.ANSWER_REQ, struct.pack('>QBQ', battle, 1, 0))):
            with self.assertRaises(ValueError):
                wire.decode_request(mid, request(mid, body), 123)
        pushed = union_war.build_inquiry(battle, dict(name='发起同盟'), family, (50, 2_000_000))
        inquiry = self.original(pushed, 0x39e2ae0)
        self.assertEqual(inquiry.read(OUTPUT, 8), battle)
        self.assertEqual(inquiry.read(OUTPUT+0x48, 8), target)
        self.assertEqual([inquiry.read(OUTPUT+offset, 4) for offset in (0x50, 0x54, 0x58)],
                         [2_000_000, 50, 0])
        self.original(union_war.build_answer(wire.LOCAL_REJECT), 0x38f24d0)

    def test_original_decoder_alliance_aiding_capacity(self):
        family = dict(id=99, name='对战帮派', word='', leader=123, logo=1, alliance=5, level=5,
                      exp=0, money=12_345_678, jade=0, health=420, member_max=150,
                      created_at=1799990000, power=1234, members=[])
        roster = [(battle, family, dict(maps=[10011], ends=1800007200))
                  for battle in range(1, war.AIDING_LIST_LIMIT+1)]
        self.original(war.build_info([], [], 0, 0, roster), 0x39debf0)
        overflow = war.build_info([], [], 0, 0, [*roster, roster[-1]])
        self.assertNotEqual(CPU(overflow[12:]).run(0x39debf0)[0], 0)

    def test_native_leadership_transfer_wire(self):
        actor = 281475032260658
        body = struct.pack('>Q', actor)
        cpu = CPU(body)
        cpu.reg['rcx'], cpu.reg['rdx'] = STREAM, OUTPUT
        self.assertEqual(cpu.run(0x38e8430), (0, 8))
        self.assertEqual(cpu.read(OUTPUT, 8), actor)
        mid = wire.TRANSFER_LEADER_REQ
        self.assertEqual(wire.decode_request(mid, request(mid, body), 123), {'target': actor})
        for malformed in (body[:-1], body + bytes(1)):
            with self.assertRaises(ValueError):
                wire.decode_request(mid, request(mid, malformed), 123)
        for error in (0, wire.LOCAL_REJECT):
            result = self.original(wire.build_transfer_leader_result(error), 0x38e83d0, reverse=True)
            self.assertEqual(result.read(OUTPUT, 4), error & 0xffffffff)

    def test_native_free_war_aid_inquiry_and_populated_rosters(self):
        import family_free_war_aid as aid
        import family_friendship as friendship

        actor, guild, helper, battle = 123, 456, 789, 0x0102030405060708
        target = struct.pack('>Q', guild)
        self.assertEqual(CPU(target).run(0x39c7d00), (0, 8))
        self.assertEqual(wire.decode_request(aid.REQUEST, request(aid.REQUEST, target), actor), dict(target=guild))
        self.original(aid.build_result(), 0x38f24d0)
        for charged in (False, True):
            reply = target + bytes((charged,))
            inquiry = self.original(aid.build_inquiry(guild, '援助帮派', charged), 0x39c7d80)
            self.assertEqual((inquiry.read(OUTPUT, 8), inquiry.read(OUTPUT+0x28, 4)), (guild, charged))
            answer = CPU(reply)
            self.assertEqual(answer.run(0x38f5b80), (0, 9))
            self.assertEqual(wire.decode_request(aid.ANSWER, request(aid.ANSWER, reply), actor),
                             dict(target=guild, agree=charged))
        with self.assertRaises(ValueError):
            wire.decode_request(aid.ANSWER, request(aid.ANSWER, target+b'\2'), actor)

        principal = dict(id=guild, name='对战帮派', word='', leader=actor, logo=1, alliance=5, level=5,
                         exp=0, money=12_345_678, jade=0, health=420, member_max=150,
                         created_at=1799990000, power=1234, members=[])
        row = (battle, principal, dict(maps=[10011], ends=1800007200, being_aided=(helper,)))
        view = [row], [], 1799942400, 1, [row]
        cpu = self.original(war.build_info(*view), 0x39debf0)
        self.assertEqual((cpu.read(OUTPUT+0x5a9, 1), cpu.read(OUTPUT+0x5aa, 8), cpu.read(OUTPUT+0x5c2, 8)),
                         (1, helper, battle))
        self.assertEqual(cpu.read(OUTPUT+0x6824, 1), 1)
        ally = dict(principal, id=helper, name='援助帮派')
        friends = self.original(friendship.build_info([ally], [(principal, view)], [ally]), 0x39df380)
        self.assertEqual((friends.read(OUTPUT+0x10c6, 1), friends.read(OUTPUT+0x5b0ca, 1)), (1, 1))
        self.assertEqual(friends.read(OUTPUT+0x165e+0x5aa, 8), helper)

    def test_native_family_union_create_invite_directory_and_member_fields(self):
        from build_create_role_probe import cs
        import family_union as union

        union_id, chief, guild, session = 0x100ABC9876, 123, 456, 0x123456789
        name, word = '江湖盟'.encode(), '义'.encode()
        for mid, body, expected in (
                (union.CREATE_REQ, cs(name)+cs(word), dict(name=name, word=word)),
                (union.CREATE_ANSWER, struct.pack('>QB', session, 1), dict(session=session, agree=True)),
                (union.QUERY_REQ, b'\0', {}),
                (union.LIST_REQ, struct.pack('>Bii', 1, 1, 15), dict(kind=1, page=1, size=15)),
                (union.SEARCH_REQ, cs(name), dict(name=name))):
            native = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(native.run(0x3a42d60), (0, 4+len(body)))
            self.assertEqual(wire.decode_request(mid, request(mid, body), chief), expected)
        first = dict(id=guild, name='初建帮派', word='初', leader=chief, logo=1, level=5,
                     exp=120, money=1480000, jade=14, health=500, alliance=5, power=80,
                     member_max=150, members=[dict(id=chief, name='帮主')])
        second = dict(first, id=789, name='创盟友帮', leader=124, level=2, members=[dict(id=124, name='友帮主')])
        view = union.view(union_id, dict(name=name.decode(), word=word.decode(), created_at=1800000000),
                          [first, second], now=1800000000)
        cases = (
            (union.build_info(view), (5, 0x75, 0x79), (8, 4, 8), (union_id, 2, guild)),
            (union.build_invite(session, view), (4, 12, 0x7c), (8, 8, 4), (session, union_id, 2)),
            (union.build_list([view], 1, 1, 15), (8, 17, 21), (1, 4, 8), (1, 1, union_id)),
            (union.build_search(view), (4, 8, 0x38), (4, 8, 4), (0, union_id, 2)),
            (union.build_info(None), (4, 5), (1, 8), (1, 0)),
        )
        for packet, offsets, sizes, expected in cases:
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
            self.assertEqual(tuple(cpu.read(OUTPUT+at, size) for at, size in zip(offsets, sizes)), expected)
        guild_search = self.original(wire.build_family_search(dict(first, union_name=view['name'], union_count=2), 1),
                                     0x39d1540)
        self.assertEqual(guild_search.bytes(OUTPUT+0x2a9, len(name)+1), name+b'\0')
        self.assertEqual(guild_search.read(OUTPUT+0x2c9, 4), 2)

        name_only = bytes(8)+cs(first['name'].encode())+bytes(16)+cs(b'')+bytes(44)+cs(b'')+bytes(5)
        member_requests = (
            (union.INVITE_REQ, name_only, dict(target=0, name=first['name'].encode())),
            (union.KICK_REQ, name_only, dict(target=0, name=first['name'].encode())),
            (union.APPLY_REQ, struct.pack('>Q', union_id), dict(target=union_id)),
            (union.APPLY_ANSWER, struct.pack('>QB', guild, 0), dict(target=guild, agree=False)),
            (union.INVITE_ANSWER, struct.pack('>QB', union_id, 1), dict(target=union_id, agree=True)),
            (union.EXIT_REQ, b'\0', {}),
        )
        for mid, body, expected in member_requests:
            native = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(native.run(0x3a42d60), (0, 4+len(body)))
            self.assertEqual(wire.decode_request(mid, request(mid, body), chief), expected)
            result = union.build_result(mid, wire.LOCAL_REJECT)
            native = CPU(result[8:])
            self.assertEqual(native.run(0x3a42d60), (0, len(result)-8))
            self.assertEqual(native.read(OUTPUT+4, 4), wire.LOCAL_REJECT & 0xffffffff)
        for packet, at, size, expected in (
                (union.build_application(guild, first['name']), 4, 8, guild),
                (union.build_join_invite(view), 4, 8, union_id),
                (union.build_member_result(union.INVITATION, True, first['name']), 4, 2, 0x0101),
                (union.build_list([dict(view, members=[first, second]*2)], 0, 1, 15), 17, 4, 0),
                (union.build_list([dict(view, members=[first, second]*2)], 1, 1, 15), 17, 4, 1)):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
            self.assertEqual(cpu.read(OUTPUT+at, size), expected)

    def test_native_family_union_governance_and_roster_fields(self):
        import family_union as union

        union_id, chief, vice, elder = 0x0102030405060708, 123, 124, 125
        cases = (
            (union.DUTY_REQ, struct.pack('>BiQ', union.ELDER, 1, elder), dict(duty=union.ELDER, actors=[elder])),
            (union.AUTH_REQ, struct.pack('>BI', union.VICE, 0x1c0), dict(duty=union.VICE, mask=0x1c0)),
            (union.ELITES_REQ, bytes(4), {}),
            (union.GRANT_ELITES_REQ, struct.pack('>iQ', 1, elder), dict(actors=[elder])),
            (union.REMOVE_ELITES_REQ, struct.pack('>iQ', 1, elder), dict(actors=[elder])),
            (union.TRANSFER_REQ, struct.pack('>Q', vice), dict(target=vice)),
            (union.ACTORS_REQ, struct.pack('>Q', union_id), dict(target=union_id)),
            (union.ELITE_CANDIDATES_REQ, struct.pack('>Q', union_id), dict(target=union_id)),
            (union.DKP_ADMINS_REQ, struct.pack('>Q', union_id), dict(target=union_id)),
            (union.SET_DKP_ADMINS_REQ, struct.pack('>iQQ', 2, vice, elder), dict(actors=[vice, elder])),
            (union.DEL_DKP_ADMINS_REQ, struct.pack('>iQ', 1, elder), dict(actors=[elder])),
        )
        for mid, body, expected in cases:
            native = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(native.run(0x3a42d60), (0, len(body)+4))
            self.assertEqual(wire.decode_request(mid, request(mid, body), chief), expected)
            if mid in union.GOVERNANCE:
                response = union.build_result(mid)
                native = CPU(response[8:])
                self.assertEqual(native.run(0x3a42d60), (0, len(response)-8))
        with self.assertRaises(ValueError):
            wire.decode_request(union.DUTY_REQ, request(union.DUTY_REQ, struct.pack('>BiQ', union.VICE, 1, elder)), chief)
        with self.assertRaises(ValueError):
            wire.decode_request(union.GRANT_ELITES_REQ, request(union.GRANT_ELITES_REQ, struct.pack('>iQQ', 2, elder, elder)), chief)
        for body in (bytes(4), struct.pack('>i6Q', 6, *range(123, 129)), struct.pack('>iQQ', 2, elder, elder)):
            with self.assertRaises(ValueError):
                wire.decode_request(union.SET_DKP_ADMINS_REQ, request(union.SET_DKP_ADMINS_REQ, body), chief)

        first = dict(id=456, name='帮派一', word='一', leader=chief, level=5, logo=1, exp=0, money=0, jade=0,
                     member_max=150, members=[dict(id=chief, name='龙首')])
        second = dict(first, id=789, name='帮派二', leader=vice, members=[dict(id=vice, name='副龙首')])
        from actor_activity_state import day_start
        now = 1800000000
        row = dict(name='联盟测试', word='测', governance=dict(auth={'1': 0x1c0}), created_at=now,
                   money=31_000_000, power_account=[day_start(now), 900, 3])
        info = union.build_info(union.view(union_id, row, [first, second], now=now,
                                           duties={chief: union.LEADER, vice: union.VICE, elder: union.ELDER},
                                           elites=(elder,)))
        cpu = CPU(info[8:])
        self.assertEqual(cpu.run(0x3a42d60), (0, len(info)-8))
        union_at = OUTPUT+5
        self.assertEqual(cpu.read(union_at+0x6fc, 4), 0x1c0)
        self.assertEqual((cpu.read(union_at+0x864, 8), cpu.read(union_at+0x89c, 8), cpu.read(union_at+0x8ed, 4)),
                         (31_000_000, 900, 3))
        for role, rid in enumerate((chief, vice, elder)):
            offset = union_at+0x714+role*0x54
            self.assertEqual((cpu.read(offset, 4), cpu.read(offset+4, 8)), (1, rid))
        for packet, expected in (
                (union.build_elites((elder,)), (1, elder)),
                (union.build_dkp_admins((elder,)), (1, elder)),
                (union.build_roster(union.ACTORS_REQ, union_id, [(elder, '盟内角色', 789, True)]), (union_id, 1, elder)),
                (union.build_roster(union.ELITE_CANDIDATES_REQ, union_id, [(elder, '盟内角色', 789, True)]), (union_id, 1, elder))):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
            coords = ((8, 4), (12, 8)) if len(expected) == 2 else ((8, 8), (16, 4), (20, 8))
            self.assertEqual(tuple(cpu.read(OUTPUT+offset, size) for offset, size in coords), expected)
        for mid in (union.ELITE_NFY, union.DKP_ADMIN_NFY):
            notice = union.build_member_role_notice(mid, elder, '龙首', True)
            cpu = CPU(notice[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(notice)-8))
            self.assertEqual((cpu.read(OUTPUT+4, 8), cpu.read(OUTPUT+4+0x28, 1)), (elder, 1))

    def test_native_badge_display_selection_and_result(self):
        for choice in (wire.DISPLAY_UNION, wire.DISPLAY_FAMILY):
            body = struct.pack('>i', choice)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x38f24d0), (0, 4))
            self.assertEqual(wire.decode_request(wire.BADGE_DISPLAY_REQ, request(wire.BADGE_DISPLAY_REQ, body), 123),
                             dict(choice=choice))
            for err in (0, wire.LOCAL_REJECT):
                packet = self.original(wire.build_badge_display(choice, error=err), 0x38f3320)
                self.assertEqual((packet.read(OUTPUT,4), packet.read(OUTPUT+4,4)), (err & 0xffffffff, choice))
            pushed = self.original(wire.build_badge_display_notice(choice), 0x38f24d0)
            self.assertEqual(pushed.read(OUTPUT,4), choice)
        with self.assertRaises(ValueError):
            wire.decode_request(wire.BADGE_DISPLAY_REQ, request(wire.BADGE_DISPLAY_REQ, struct.pack('>i', 2)), 123)

    def test_native_badge_edit_checks_and_snapshot(self):
        import family_union as union

        word = '星河'.encode()
        body = struct.pack('>i', 7) + wire.cs(word)
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x39d4a50), (0, len(body)))
        self.assertEqual((cpu.read(OUTPUT, 4), cpu.bytes(OUTPUT+4, 7)), (7, word+b'\0'))
        self.assertEqual(wire.decode_request(wire.SET_LOGO_REQ, request(wire.SET_LOGO_REQ, body), 123),
                         dict(logo=7, word=word))
        for error in (0, wire.LOCAL_REJECT):
            cleared = self.original(wire.build_set_logo_result(error), 0x38e83d0, reverse=True)
            self.assertEqual(cleared.read(OUTPUT, 4), error & 0xffffffff)

        for mid in (union.SET_BADGE_REQ, union.CHECK_BADGE_REQ):
            body = wire.cs(word)
            cpu = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(cpu.run(0x3a42d60), (0, len(body)+4))
            self.assertEqual(wire.decode_request(mid, request(mid, body), 123), dict(word=word))
            for error in (0, wire.LOCAL_REJECT):
                packet = union.build_result(mid, error, word=word.decode())
                cpu = CPU(packet[8:])
                self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
                self.assertEqual((cpu.read(OUTPUT+4, 4), cpu.bytes(OUTPUT+8, 7)), (error & 0xffffffff, word+b'\0'))
            with self.assertRaises(ValueError):
                wire.decode_request(mid, request(mid, wire.cs(b'longword')), 123)

        guild = dict(id=432, name='演武帮派', word='帮', leader=123, level=5, logo=1, exp=0, money=0, jade=0,
                     member_max=150, members=[dict(id=123, name='龙首')])
        now = 1800000000
        for number, text in ((456, '星河'), (456, ''), (0, '星河')):
            view = union.view(number, dict(name='演武联盟', word=text, created_at=now), [guild], now=now)
            info = union.build_info(view)
            cpu = CPU(info[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(info)-8))
            self.assertEqual(cpu.bytes(OUTPUT+5+0x8e5, 7), (text.encode()+b'\0').ljust(7, b'\0'))
            self.assertEqual(cpu.read(OUTPUT+5+0x8ec, 1), bool(number and text))

    def test_native_family_union_economy_actions(self):
        import family_union as union
        from build_create_role_probe import cs

        name = '同舟济世'
        encoded = name.encode()
        guilds = (0x100000103, 0x100000107)
        shares = struct.pack('>BQQii', 2, *guilds, 309_000, 0)
        cases = ((union.PAYUP_REQ, struct.pack('>i', 37_000_000), dict(amount=37_000_000)),
                 (union.DIST_MONEY_REQ, shares, dict(shares=dict(zip(guilds, (309_000, 0))))),
                 (union.DIST_JADE_REQ, shares, dict(shares=dict(zip(guilds, (309_000, 0))))),
                 (union.BUY_POWER_REQ, b'\0', {}),
                 (union.RENAME_REQ, cs(encoded), dict(name=encoded)),
                 (union.CHECK_NAME_REQ, cs(encoded), dict(name=encoded)))
        for mid, body, expected in cases:
            cpu = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(cpu.run(0x3a42d60), (0, 4+len(body)))
            self.assertEqual(wire.decode_request(mid, request(mid, body), 123), expected)
            for error in (0, wire.LOCAL_REJECT):
                distributed = guilds[:1] if not error and mid in union.DISTRIBUTIONS else ()
                packet = union.build_result(mid, error, name=name if not error else '', distributed=distributed)
                cpu = CPU(packet[8:])
                self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
                self.assertEqual(cpu.read(OUTPUT+4, 4), error & 0xffffffff)
                if mid in (union.RENAME_REQ, union.CHECK_NAME_REQ):
                    text = encoded if not error else b''
                    self.assertEqual(cpu.bytes(OUTPUT+8, len(text)+1), text+b'\0')
                if mid in union.DISTRIBUTIONS:
                    self.assertEqual(cpu.read(OUTPUT+8, 1), len(distributed))
                    if distributed:
                        self.assertEqual((cpu.read(OUTPUT+9, 8), cpu.read(OUTPUT+0x49, 4)), (guilds[0], 0))
        for mid in union.DISTRIBUTIONS:
            for bad in (b'\x00', b'\x09', shares[:-1], shares+b'\0',
                        struct.pack('>BQQii', 2, guilds[0], guilds[0], 1, 1),
                        struct.pack('>BQi', 1, guilds[0], 0)):
                with self.assertRaises(ValueError):
                    wire.decode_request(mid, request(mid, bad), 123)
        for mid, bad in ((union.PAYUP_REQ, bytes(4)), (union.PAYUP_REQ, struct.pack('>i', -1)),
                         (union.BUY_POWER_REQ, b'\1'), (union.RENAME_REQ, cs(b'a')+bytes(1))):
            with self.assertRaises(ValueError):
                wire.decode_request(mid, request(mid, bad), 123)

    def test_native_manor_directory_and_details(self):
        import family_manor as manor
        import family_manor_quests as quests

        self.social.family_manor_info.side_effect = manor.reply
        self.social.manage_manor_quest.return_value = [quests.info(quests.initial(), 1800000000)]
        for mid, body, rsp in (
                (manor.LIST_REQ, bytes(4), manor.LIST_RSP),
                (manor.INFO_REQ, bytes((10,)), manor.INFO_RSP),
                (manor.BUILDINGS_REQ, bytes((10,)), manor.BUILDINGS_RSP),
                (manor.QUEST_REQ, bytes(4), manor.QUEST_SYNC)):
            native_request = CPU(struct.pack('>I', mid)+body)
            self.assertEqual(native_request.run(0x3a598b0), (0, len(body)+4))
            packet, = self.service.handle_request(mid, request(mid, body))
            self.assertEqual(packet[4:8], struct.pack('>I', rsp))
            decoded = CPU(packet[8:])
            self.assertEqual(decoded.run(0x3a598b0), (0, len(packet)-8))
            if mid == manor.LIST_REQ:
                self.assertEqual(decoded.read(OUTPUT+8, 4), 24)
                for index, site in enumerate(manor.sites().values()):
                    at = OUTPUT+12+index*0x1b42
                    self.assertEqual(decoded.bytes(at, 4), bytes((site['id'], site['kind'], 0, site['camp'])))
                    self.assertEqual(decoded.read(at+0x53, 1), site['process'])
                    self.assertEqual(decoded.read(at+4, 8), 0)
                    self.assertEqual(decoded.read(at+0x1b41, 1), 0)
            elif mid == manor.INFO_REQ:
                at = OUTPUT+8
                self.assertEqual(decoded.bytes(at, 4), bytes((10, 1, 0, 5)))
                self.assertEqual(decoded.bytes(at+0x1af9, 1), b'\0')
                self.assertEqual(decoded.read(at+0x1b39, 4), 0)
                self.assertEqual(decoded.read(at+0x53, 1), 1)
            elif mid == manor.BUILDINGS_REQ:
                self.assertEqual((decoded.read(OUTPUT+8, 1), decoded.read(OUTPUT+9, 4)), (10, 0))
            else:
                self.assertEqual(decoded.read(OUTPUT+4+0x134, 4), 0)

        malformed, = self.service.handle_request(manor.INFO_REQ, request(manor.INFO_REQ, bytes((25,))))
        self.assertEqual(malformed[4:8], struct.pack('>I', manor.INFO_RSP))
        decoded = CPU(malformed[8:])
        self.assertEqual(decoded.run(0x3a598b0), (0, len(malformed)-8))
        self.assertEqual(decoded.read(OUTPUT+4, 4), wire.LOCAL_REJECT & 0xffffffff)

    def test_manor_defence_and_chronological_ownership_settlement(self):
        from actor_activity_state import DAY, day_start
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_treasure as treasure
        from family_manor_bids import FIGHT_END, FIGHT_START

        day = day_start(1800000000)
        start, end = day+DAY+FIGHT_START, day+DAY+FIGHT_END
        depleted = start + 600
        families = {guild: dict(name=f'帮派{guild}', alliance=5) for guild in (1, 2, 3)}
        world = manor.blank_world(day - 8*DAY, {7: 1, 11: 2})
        world['guards'] = {7: {'0': [0]}, 11: {'1': [0]}}
        world['treasure'] = dict(month=treasure.month_start(start), checked=day, sites={'7': [1, 10], '11': [2, 15]})
        groups = {
            (day, 11): [(1, dict(source=7, target=2, kind=3, end=day+DAY-50, status='winner'))],
            (day, 7): [(3, dict(source=0, target=1, kind=3, end=day+DAY-50, status='winner'))],
        }
        defeated = dict(manor_combat={})
        losses = battle.record_entry(defeated, battle.CombatSide(day, 7, (3, 1), 2))
        losses.update(deaths=1000, losses=[start+1]*1000)
        self.assertTrue(battle.settle(world, groups, {11: defeated}, families, end))
        self.assertEqual(world['owners'], {7: 2, 11: 3})
        self.assertEqual(world['treasure']['sites'], {'7': [1, 6], '11': [2, 13]})
        self.assertFalse(world['guards'])
        self.assertEqual(world['results'][str(battle.instance_id(day, 7))]['ended'], start+1)
        self.assertEqual(world['results'][str(battle.instance_id(day, 11))]['captured'], 3)
        self.assertFalse(battle.settle(world, groups, {11: defeated}, families, end))
        self.assertEqual(world['treasure']['sites'], {'7': [1, 6], '11': [2, 13]})

        world = manor.blank_world(day - 8*DAY, {10: 1, 1: 2, 2: 3})
        for offset, challenger in enumerate((2, 3)):
            date = day + offset*DAY
            contender = dict(manor_combat={})
            battle.record_entry(contender, battle.CombatSide(date, 10, (challenger, 1), 1))
            entry = dict(source=offset+1, target=1, kind=2, end=date+DAY-50, status='winner')
            self.assertTrue(battle.settle(world, {(date, 10): [(challenger, entry)]}, {12: contender},
                                          families, end+offset*DAY))
            saved = world['results'][str(battle.instance_id(date, 10))]
            self.assertEqual((saved['winner'], saved['morale']), (2, [0, 0]))
            if not offset:
                self.assertEqual(world['forts'][10]['hp'], 400)
                self.assertEqual(world['forts'][10]['damage'][str(challenger)], [650, depleted])
        self.assertEqual(world['owners'], {10: 2, 1: 1, 2: 3})
        self.assertEqual(world['forts'][10], dict(hp=1000, protect=depleted+4*DAY, damage={}))

        families[2]['alliance'] = 6
        neutral = manor.blank_world(day - 8*DAY, {7: 1, 20: 2})
        entry = dict(source=7, target=2, kind=3, end=day+DAY-50, status='winner')
        self.assertTrue(battle.settle(neutral, {(day, 20): [(1, entry)]}, {}, families, end))
        self.assertEqual(neutral['owners'], {20: 1})
        self.assertTrue(manor.owner_camp(20, families[1]))

    def test_manor_guard_roster_round_trip_and_original_living_counts(self):
        import family_manor as manor
        import family_manor_guards as guards

        now = 1800000000
        owner = dict(id=99, name='测试帮派', logo=0, word='测', leader=123)
        world = manor.blank_world(now, {7: 99})
        self.assertEqual(manor.decode_world(manor.encode_world(world)), world)
        self.assertEqual(len(guards.rules()['sites']['7']['points']['0']), 38)
        world['guards'][7] = {'0': [0, 4, 37], '2': [0]}
        cold = manor.decode_world(manor.encode_world(world))
        self.assertEqual(cold, world)
        packet = manor.reply(manor.INFO_REQ, site=7, owners={7: (owner, None)}, now=now, world=cold)
        decoded = CPU(packet[8:])
        self.assertEqual(decoded.run(0x3a598b0), (0, len(packet)-8))
        base = OUTPUT+8
        self.assertEqual(decoded.read(base+0x1b6f, 4), 2)
        self.assertEqual([(decoded.read(base+0x1b73+5*i, 1), decoded.read(base+0x1b74+5*i, 4))
                          for i in range(2)], [(0, 3), (2, 1)])
        for rosters in ({1: {'0': [0]}}, {7: {'0': [38]}}, {7: {'0': [4, 4]}}):
            with self.subTest(rosters=rosters), self.assertRaises(ValueError):
                manor.encode_world(dict(world, guards=rosters))

    def test_manor_raid_reward_uses_original_level_honor_and_rank_bands(self):
        from family_manor_raid import reward

        self.assertEqual(reward(61, 10, 50, True), (744, 240, 300))
        self.assertEqual(reward(80, 64, 50, False), (384, 0, 300))
        self.assertEqual(reward(81, 65, 50, True), (840, 360, 300))
        self.assertEqual(reward(120, 128, 50, False), (480, 0, 300))
        self.assertEqual(reward(120, 129, 50, False), (480, 0, 0))
        for level, honor in ((60, 50), (121, 50), (110, 49)):
            self.assertEqual(reward(level, 1, honor, True), (0, 0, 0))

    def test_manor_raid_shortage_recovers_and_counts_each_side_independently(self):
        import family_manor_raid as raid
        from actor_activity_state import DAY
        from weekly_calendar_state import week_start

        day = week_start(1800000000) + DAY
        starts = day + raid.FIGHT_START + raid.ELITE_SECONDS
        match = dict(day=day)
        self.assertTrue(raid.observe_attendance(match, (20, 19), starts))
        self.assertFalse(raid.observe_attendance(match, (20, 19), starts+30))
        self.assertIsNone(raid.shortage_result(match, starts+179))
        self.assertEqual(raid.shortage_result(match, starts+180), (starts+180, 1))
        self.assertTrue(raid.observe_attendance(match, (19, 20), starts+181))
        self.assertIsNone(raid.shortage_result(match, starts+360))
        self.assertEqual(raid.shortage_result(match, starts+361), (starts+361, 2))
        self.assertTrue(raid.observe_attendance(match, (20, 20), starts+362))
        self.assertNotIn('short_since', match)
        self.assertIsNone(raid.shortage_result(match, starts+500))

    def test_manor_imprint_three_set_bonus_uses_actual_half_health_boundary(self):
        from native_dungeon_damage import Combatant
        from family_manor_imprints import project_combatant

        profile = {'_manor_imprint_resonances': 3}
        for hp, expected in ((100, 1), (50, 1), (49, 1.2)):
            combatant = Combatant(0x1000000000001, 'player', hp, 100, hp_damage_multiplier=.5)
            live = project_combatant(profile, combatant)
            self.assertEqual((live.outgoing_hp_multiplier, live.hp_damage_multiplier), (expected, .4))
            self.assertEqual((live.hp, live.max_hp), (hp, 100))
            self.assertIs(project_combatant({}, combatant), combatant)

    def test_manor_assists_use_recent_hp_damage_once_per_defeat(self):
        from actor_activity_state import DAY, day_start
        import family_manor_battle as battle
        from family_manor_bids import FIGHT_START

        day = day_start(1800000000)
        start = day + DAY + FIGHT_START
        side = battle.CombatSide(day, 7, (1, 2), 2)
        victim = dict(manor_combat={})
        battle.record_hit(victim, side, start, 10, 5, False)
        battle.record_hit(victim, side, start+1, 11, 5, False)
        battle.record_hit(victim, side, start+2, 11, 5, False)
        battle.record_hit(victim, side, start+2, 12, 0, False)
        battle.record_hit(victim, side, start+3, 13, 5, False)
        battle.record_hit(victim, side, start+32, 13, 10, True)
        battle.record_hit(victim, side, start+33, 13, 10, True)
        battle.validate_records(victim['manor_combat'])
        row = victim['manor_combat'][str(side.instance)]
        self.assertEqual(row['assists'], {'11': 1})
        self.assertEqual(row['killers'], {'13': 2})
        self.assertNotIn('contacts', row)

    def test_manor_penalty_thresholds_and_decay(self):
        from actor_activity_state import DAY, day_start
        import family_manor as manor
        import family_manor_battle as battle
        from family_manor_bids import FIGHT_START, PENALTY_INTERVAL, penalty_at

        day = day_start(1800000000)
        ended = day + DAY + FIGHT_START + 1
        base = ended - DAY
        for margin, expected in ((20, 0), (21, 2), (80, 2), (81, 3), (200, 3),
                                 (201, 4), (500, 4), (501, 5), (700, 5), (701, 6),
                                 (950, 6), (951, 8)):
            with self.subTest(margin=margin):
                world = manor.blank_world(day - 8*DAY, {1: 1, 10: 2})
                families = {1: dict(name='进攻帮', alliance=5, manor_penalty=[5, base]),
                            2: dict(name='防守帮', alliance=5)}
                progress = {actor: dict(manor_combat={}) for actor in (1, 2)}
                for side, deaths in enumerate((1000, 1000-margin), 1):
                    row = battle.record_entry(progress[side], battle.CombatSide(day, 10, (1, 2), side))
                    row.update(deaths=deaths, losses=[ended]*deaths)
                bid = dict(source=1, target=2, kind=2, end=day+DAY-50, status='winner')
                self.assertTrue(battle.settle(world, {(day, 10): [(1, bid)]}, progress, families, ended))
                penalty = families[1].get('manor_penalty')
                self.assertEqual(penalty, [expected, ended if expected > 5 else base] if expected else None)
                self.assertNotIn('manor_penalty', families[2])
        self.assertEqual(penalty_at([3, base], base+2*PENALTY_INTERVAL), (1, base+2*PENALTY_INTERVAL))
        self.assertEqual(penalty_at([3, base], base+3*PENALTY_INTERVAL), (0, 0))

    def test_manor_resource_buildings_credit_elapsed_days_at_finished_level(self):
        from actor_activity_state import DAY, day_start
        import family_manor as manor
        import family_manor_buildings as buildings

        anchor = day_start(1800000000)
        site = manor.sites()[10]
        saved = buildings.project(site, None, anchor)
        saved['buildings'] = {
            '14': dict(kind=9, level=2, exp=0, started=0, paused=False, pauses=0),
            '15': dict(kind=10, level=0, exp=400, started=anchor, paused=False, pauses=0),
        }
        first_day = buildings.project(site, saved, anchor+DAY)
        self.assertEqual(first_day['buildings']['15']['level'], 1)
        self.assertEqual(first_day['resources'], [1500, 1850])
        self.assertEqual(saved['resources'], [1500, 1500])
        now = anchor+3*DAY
        result = buildings.project(site, saved, now)
        self.assertEqual(result['resources'], [2100, 2550])
        self.assertEqual(result, buildings.project(site, first_day, now))
        self.assertEqual(result, buildings.project(site, result, now))
        guild = dict(id=99, name='测试帮派', logo=0, word='测', leader=123, manor=saved)
        reply = manor.reply(manor.INFO_REQ, site=10, owners={10: (guild, None)}, now=now)
        decoded = CPU(reply[8:])
        self.assertEqual(decoded.run(0x3a598b0), (0, len(reply)-8))
        self.assertEqual((decoded.read(OUTPUT+0x1b6f, 4), decoded.read(OUTPUT+0x1b73, 4)), (2100, 2550))

    def test_manor_buildings_reply_applies_only_completed_durability_research(self):
        from actor_activity_state import day_start
        import family_manor as manor
        import family_manor_buildings as buildings
        import family_tech as tech

        now = day_start(1800000000)
        estate = buildings.project(manor.sites()[10], None, now)
        kinds = {13: 5, 14: 9, 16: 6, 17: 7, 18: 8, 19: 5, 21: 1}
        for slot, kind in kinds.items():
            estate['buildings'][str(slot)] = dict(kind=kind, level=int(slot != 19), exp=0,
                                                  started=now if slot == 19 else 0, paused=False, pauses=0)
        buildings.validate(estate)
        owner = dict(id=99, name='测试帮派', logo=0, word='测', leader=123, manor=estate)

        def durability():
            reply = manor.reply(manor.BUILDINGS_REQ, site=10, owners={10: (owner, None)}, now=now)
            decoded = CPU(reply[8:])
            self.assertEqual(decoded.run(0x3a598b0), (0, len(reply)-8))
            self.assertEqual(decoded.read(OUTPUT+9, 4), len(kinds))
            return [(decoded.read(OUTPUT+13+index*0xb0, 4), decoded.read(OUTPUT+0x21+index*0xb0, 4))
                    for index in range(len(kinds))]

        self.assertEqual(durability(), [(13, 500), (14, 500), (16, 500), (17, 500), (18, 500), (19, 0), (21, 2000)])
        owner['tech'] = {'19': [3, tech.RUNNING, 1], '20': [2, tech.PAUSED, 1]}
        self.assertEqual(durability(), [(13, 800), (14, 500), (16, 800), (17, 800), (18, 500), (19, 0), (21, 2600)])
        for level, bonus in enumerate((0, 100, 300, 600, 1000, 1500)):
            owner['tech'] = {'19': [level, 0, 0], '20': [level, 0, 0]} if level else {}
            self.assertEqual([tech.building_durability(owner, kind) for kind in range(1, 10)], [bonus]*7 + [0, 0])

    def test_native_family_union_event_log_and_ring_paging(self):
        import family_union as union

        when = 1800000000
        entries = (
            (0, 'create', ('创建人', '创始帮派')),
            (1, 'duty', ('龙首', '被任命人', union.NO_DUTY, union.SPECIAL)),
            (1, 'transfer', ('旧龙首', '新龙首', union.LEADER)),
            (2, 'join', ('新帮派', '新帮主')),
            (3, 'leave', ('离开的帮派',)),
            (4, 'kick', ('龙首', '被踢帮派')),
            (7, 'payup', ('某帮派', 600_000)),
            (9, 'distribute', ('龙首', '某帮派', 1_000_000, 500)),
        )
        record = {}
        for _, kind, values in entries:
            union.record_event(record, kind, when, *values)
        msg = struct.pack('>Biii', 0, 0, 0, 100)
        cpu = CPU(struct.pack('>I', union.EVENT_REQ)+msg)
        self.assertEqual(cpu.run(0x3a42d60), (0, len(msg)+4))
        self.assertEqual(wire.decode_request(union.EVENT_REQ, request(union.EVENT_REQ, msg), 123),
                         dict(category=0, cursor=0, count=100))
        for invalid in (msg+b'\0', struct.pack('>Biii', 2, 0, 0, 1), struct.pack('>Biii', 0, 1001, 0, 1)):
            with self.assertRaises(ValueError):
                wire.decode_request(union.EVENT_REQ, request(union.EVENT_REQ, invalid), 123)

        def original_page(category, cursor, count):
            packet = union.event_page(record, category, cursor, count)
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
            return cpu

        cpu = original_page(union.EVENT_GENERAL, 0, 100)
        self.assertEqual(cpu.read(OUTPUT+0x11, 4), len(entries))
        for i, (number, _, _) in enumerate(entries):
            start = OUTPUT+0x15+0x74*i
            self.assertEqual((cpu.read(start, 4), cpu.read(start+0x70, 4)), (number, when))
        last = OUTPUT+0x15+0x74*(len(entries)-1)
        self.assertEqual((cpu.read(last+0x44, 8), cpu.read(last+0x4c, 4)), (1_000_000, 500))
        self.assertEqual(original_page(union.EVENT_GIFTS, 7, 100).read(OUTPUT+0x11, 4), 0)

        for i in range(union.EVENT_RING_SIZE):
            union.record_event(record, 'payup', when, '某帮派', i+1)
        first = original_page(union.EVENT_GENERAL, 0, 3)
        self.assertEqual((first.read(OUTPUT+9, 4), first.read(OUTPUT+0x11, 4), first.read(OUTPUT+0x39, 8)),
                         (len(entries)+3, 3, 1))
        tail = original_page(union.EVENT_GENERAL, 999, 20)
        self.assertEqual(tuple(tail.read(OUTPUT+offset, 4) for offset in (9, 0xd, 0x11)),
                         (len(entries), 1, len(entries)+1))
        self.assertEqual(original_page(union.EVENT_GENERAL, 1000+len(entries), 20).read(OUTPUT+0x11, 4), 0)

    def test_native_member_expulsion_wire(self):
        targets = tuple(range(124, 144))
        single = struct.pack('>Q', targets[0])
        batch = struct.pack('>i20Q', len(targets), *targets)
        for mid, body, decoder in ((wire.KICK_REQ, single, 0x38e8430), (wire.KICK_LIST_REQ, batch, 0x391aa70)):
            expected = targets[:1] if mid == wire.KICK_REQ else targets
            cpu = CPU(body)
            if mid == wire.KICK_REQ:
                cpu.reg['rcx'], cpu.reg['rdx'] = STREAM, OUTPUT
            self.assertEqual(cpu.run(decoder), (0, len(body)))
            offset = 0 if mid == wire.KICK_REQ else 4
            self.assertEqual(tuple(cpu.read(OUTPUT+offset+i*8, 8) for i in range(len(expected))), expected)
            self.assertEqual(wire.decode_request(mid, request(mid, body), 123), {'members': list(expected)})
            for error in (0, wire.LOCAL_REJECT):
                result = self.original(wire.build_kick_result(mid, error), 0x38e83d0, reverse=True)
                self.assertEqual(result.read(OUTPUT, 4), error & 0xffffffff)
        for body in (bytes(4), struct.pack('>i', 21), struct.pack('>i2Q', 2, 124, 124), batch[:-1], batch+b'\x00'):
            with self.assertRaises(ValueError):
                wire.decode_request(wire.KICK_LIST_REQ, request(wire.KICK_LIST_REQ, body), 123)
        notice = self.original(wire.build_kick_notice(99, '天涯帮派', 123, '帮派长老', 124), 0x39ddb70)
        self.assertEqual(tuple(notice.read(OUTPUT+offset, 8) for offset in (0, 0x28, 0x50)), (99, 123, 124))
        self.assertEqual(notice.bytes(OUTPUT+8, 13), '天涯帮派'.encode()+b'\x00')
        self.assertEqual(notice.bytes(OUTPUT+0x30, 13), '帮派长老'.encode()+b'\x00')

    def test_native_family_invitation_wire(self):
        inviter, actor, guild = 123, 124, 99
        tag = '天涯帮派'
        for body, target in ((struct.pack('>iQ', 1, actor), actor),
                             (struct.pack('>i', 2)+wire.cs('角色'.encode()), '角色')):
            self.assertEqual(CPU(body).run(0x39d2d20), (0, len(body)))
            mid = wire.INVITE_REQ
            self.assertEqual(wire.decode_request(mid, request(mid, body), inviter), {'target': target})
        for mid, body in ((wire.INVITE_REQ, bytes(4)), (wire.INVITE_REQ, struct.pack('>i', 2)+wire.cs(b'\xff')),
                          (wire.ANSWER_INVITE_REQ, struct.pack('>BQQ', 2, inviter, guild)),
                          (wire.ANSWER_INVITE_REQ, struct.pack('>BQQ', 1, inviter, 0))):
            with self.assertRaises(ValueError):
                wire.decode_request(mid, request(mid, body), inviter)
        for agree in (False, True):
            body = struct.pack('>BQQ', agree, inviter, guild)
            self.assertEqual(CPU(body).run(0x39c5580), (0, len(body)))
            mid = wire.ANSWER_INVITE_REQ
            self.assertEqual(wire.decode_request(mid, request(mid, body, actor), actor),
                             {'agree': agree, 'inviter': inviter, 'guild': guild})
            result = self.original(wire.build_invite_result(actor, '角色', agree), 0x39d3380)
            self.assertEqual((result.read(OUTPUT, 4), result.read(OUTPUT+4, 1), result.read(OUTPUT+5, 8)),
                             (0, int(agree), actor))
            self.assertEqual(result.bytes(OUTPUT+13, 7), '角色'.encode()+b'\0')
        for mid in wire.INVITE_RESPONSES:
            for error in (0, wire.LOCAL_REJECT):
                result = self.original(wire.build_invite_reply(mid, error), 0x38e83d0, reverse=True)
                self.assertEqual(result.read(OUTPUT, 4), error & 0xffffffff)
        notice = self.original(wire.build_invite_notice(inviter, '帮主', guild, tag), 0x39d2f50)
        self.assertEqual((notice.read(OUTPUT, 8), notice.read(OUTPUT+0x28, 8)), (inviter, guild))
        self.assertEqual(notice.bytes(OUTPUT+8, 7), '帮主'.encode()+b'\0')
        self.assertEqual(notice.bytes(OUTPUT+0x30, 13), tag.encode()+b'\0')
        member = dict(id=actor, level=150, school=5, duty=10, joined_at=1800000000, online=True)
        joined = self.original(wire.build_member_join_notice(member), 0x39dd9c0)
        self.assertEqual((joined.read(OUTPUT, 8), joined.read(OUTPUT+14, 1)), (actor, 10))

    def test_native_member_duty_wire_and_titles(self):
        member_ids = tuple(range(123, 143))
        for members in ((), (123,), member_ids):
            body = struct.pack(f'>Bi{len(members)}Q', 12, len(members), *members)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x39d46e0), (0, len(body)))
            self.assertEqual(wire.decode_request(wire.SET_DUTY_REQ, request(wire.SET_DUTY_REQ, body), 123),
                             {'duty': 12, 'members': list(members)})
        for body in (struct.pack('>BiQ', 1, 1, 123), struct.pack('>BiQ', 11, 1, 123), struct.pack('>Bi', 12, 21),
                     struct.pack('>Bi', 12, -1), struct.pack('>Bi2Q', 12, 2, 123, 123), bytes(6)):
            with self.assertRaises(ValueError):
                wire.decode_request(wire.SET_DUTY_REQ, request(wire.SET_DUTY_REQ, body), 123)
        self.original(wire.build_set_duty_result(), 0x38e83d0, reverse=True)
        duty = self.original(wire.build_duty_change(124, '帮主名字', 10, 12), 0x39ddf30)
        self.assertEqual((duty.read(OUTPUT, 8), duty.read(OUTPUT+0x28, 1), duty.read(OUTPUT+0x29, 1)), (124, 10, 12))
        self.assertEqual(duty.bytes(OUTPUT+8, 13), '帮主名字'.encode() + b'\0')
        family = dict(id=99, name='帮派', word='帮', leader=123, logo=2, level=1, exp=0, money=0,
                      created_at=1800000000, jade=0, alliance=5, members=[])
        info = self.original(wire.build_family_info(family), 0x39ca6a0)
        self.assertEqual(info.read(OUTPUT+0x1ff3e+8, 8),
                         1 | (1<<2) | (1<<3) | (1<<6) | (1<<9) | (1<<10) | (1<<13) | (1<<16) | (1<<17) | (1<<19) | (1<<20)
                         | (1<<23) | (1<<30) | (1<<31) | (1<<33))
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<9)], [1, 2, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<10)], [1, 2, 3, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<13)], [1, 2, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<17)], [1, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<19)], [1, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<23)], [1, 12])
        for bit in (30, 31, 33):
            self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<bit)], [1, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & (1<<2)],
                         [1, 2, 3, 12])
        self.assertEqual([duty for duty in range(14) if info.read(OUTPUT+0x1ff3e+duty*8, 8) & 1],
                         [1, 2, 3, 4, 5, 6, 7, 8, 9, 12])
        for i, name in enumerate(wire.DUTY_NAMES):
            self.assertEqual(info.bytes(OUTPUT+0x1ffae+i*32, 32).split(b'\0', 1)[0], name.encode())

    def test_fuzzy_preserves_search_type_after_empty_array(self):
        packet = self.answer(wire.FUZZY_REQ, wire.cs(b'query') + b'\x02')
        self.original(packet, 0x39d1810)
        self.assertEqual(packet[12:], struct.pack('>iiB', 0, 0, 2))

    def test_exact_search_returns_failure_and_required_nested_info(self):
        packet = self.answer(wire.SEARCH_REQ, struct.pack('>Q', 999) + wire.cs(b'query') + b'\x01')
        self.original(packet, 0x39d1540)
        self.assertLess(struct.unpack_from('>i', packet, 12)[0], 0)
        self.assertEqual(len(packet), 186)

    def test_nonmember_info_uses_64_bit_failure_and_empty_native_shapes(self):
        for mid, address, body_size in ((wire.SIMPLE_REQ, 0x39d3750, 299), (wire.MEMBER_REQ, 0x39d3850, 12)):
            with self.subTest(mid=mid):
                packet = self.answer(mid, bytes(4))
                self.original(packet, address)
                self.assertEqual(struct.unpack_from('>q', packet, 12)[0], wire.LOCAL_REJECT)
                self.assertEqual(len(packet), 12 + body_size)

    def test_create_and_join_return_failure_without_membership(self):
        body = struct.pack('>Q', 1) + wire.cs(b'new') + struct.pack('>i', 7) + wire.cs(b'word')
        packet = self.answer(wire.CREATE_REQ, body)
        cpu = self.original(packet, 0x39d1ec0)
        self.assertEqual(cpu.read(OUTPUT + 4, 8), 0)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], wire.LOCAL_REJECT)
        reason = b'a' * 63
        body = struct.pack('>QI', 99, len(reason) + 1) + reason + b'\0'
        packet = self.answer(wire.JOIN_REQ, body)
        self.original(packet, 0x38e83d0, reverse=True)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], wire.LOCAL_REJECT)

    def test_original_request_layout_and_string_limits(self):
        cases = ((wire.CREATE_REQ, struct.pack('>Q', 3) + wire.cs(b'a' * 31) + bytes(4) + wire.cs(b'b' * 6), 0x39d1c00),
                 (wire.FUZZY_REQ, wire.cs(b'a' * 31) + b'\x02', 0x39c2930))
        for mid, body, decoder in cases:
            with self.subTest(mid=mid):
                self.assertEqual(CPU(body).run(decoder), (0, len(body)))
                self.assertIsInstance(wire.decode_request(mid, request(mid, body), 123), dict)
        invalid = struct.pack('>Q', 3) + wire.cs(b'a') + bytes(4) + wire.cs(b'b' * 7)
        self.assertEqual(self.service.handle_request(wire.CREATE_REQ, request(wire.CREATE_REQ, invalid)), [])

    def test_wrong_actor_truncated_and_trailing_requests_are_rejected(self):
        body = struct.pack('>iii', 0, 10, 0)
        for packet in (request(wire.LIST_REQ, body, 999), request(wire.LIST_REQ, body[:-1]), request(wire.LIST_REQ, body + b'\0')):
            self.assertEqual(self.service.handle_request(wire.LIST_REQ, packet), [])

    def test_unrelated_protocol_falls_through(self):
        self.assertIsNone(self.service.handle_request(0x999, b''))

    def test_native_join_list_and_review_packets(self):
        self.social.join_list.return_value = [dict(actor=456, level=50, career=5, created_at=1700000000, reason='申请')]
        packets = self.service.handle_request(wire.JOIN_LIST_REQ, request(wire.JOIN_LIST_REQ, bytes(4)))
        cpu = self.original(packets[0], 0x39d39d0)
        self.assertEqual(cpu.read(OUTPUT + 4, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 8, 8), 456)
        body = struct.pack('>BiQ', 1, 1, 456)
        self.assertEqual(CPU(body).run(0x39d3d30), (0, len(body)))
        packets = self.service.handle_request(wire.REVIEW_REQ, request(wire.REVIEW_REQ, body))
        self.original(packets[0], 0x38e83d0, reverse=True)
        for invalid in (body[:-1], body + b'\0', struct.pack('>BiQQ', 1, 2, 456, 456)):
            self.assertEqual(self.service.handle_request(wire.REVIEW_REQ, request(wire.REVIEW_REQ, invalid)), [])

    def test_native_enter_home_allows_captured_reserved_byte_and_encodes_result(self):
        raw = request(wire.ENTER_HOME_REQ, b'\xe0')
        self.assertEqual(wire.decode_request(wire.ENTER_HOME_REQ, raw, 123), {'reserved': 224})
        self.original(wire.build_enter_home_result(), 0x38f24d0)
        self.original(wire.build_enter_home_result(wire.LOCAL_REJECT), 0x38f24d0)

    def test_initialization_followups_do_not_enter_membership_operations(self):
        self.social.commission_view.return_value = (0, {}, None)
        cases = ((wire.ELITES_REQ, bytes(8), 0x39d8820),
                 (wire.CHANCELLOR_REQ, bytes(8), 0x39d9190),
                 (wire.QUEST_INFO_REQ, bytes(4), 0x39dd040),
                 (wire.XIULUOCHENG_REQ, bytes(1), 0x393b490),
                 (wire.FREE_WAR_REQ, bytes(1), 0x39debf0),
                 (wire.FRIEND_REQ, bytes(1), 0x39df380),
                 (wire.ACTIVITY_REQ, bytes(4), 0x39dfbf0),
                 (wire.SELF_CONT_REQ, bytes(1), 0x38f24d0))
        for mid, body, decoder in cases:
            with self.subTest(mid=mid):
                packets = self.service.handle_request(mid, request(mid, body))
                self.assertEqual(len(packets), 1)
                self.original(packets[0], decoder)
        self.social.create_family.assert_not_called()
        self.social.join_family.assert_not_called()
        self.social.leave_family.assert_not_called()

    def test_successful_creation_initializes_real_member_and_syncs_spending(self):
        family = dict(id=888, name='测试帮派', leader=123, alliance=5, logo=7, word='天涯',
                      created_at=1800000000, level=1, exp=0, money=0, jade=0, health=0, member_max=150,
                      members=[dict(id=123, name='帮主', level=150, school=5, duty=1, joined_at=1800000000, online=True)])
        self.social.create_family.side_effect = None
        self.social.create_family.return_value = dict(duplicate=False, family=family)
        self.social.mall.snapshot_packets.return_value = [b'bag']
        self.social.mall.money.return_value = b'money'
        body = struct.pack('>Q', 3) + wire.cs('测试帮派'.encode()) + struct.pack('>i', 7) + wire.cs('天涯'.encode())
        packets = self.service.handle_request(wire.CREATE_REQ, request(wire.CREATE_REQ, body))
        cpu = self.original(packets[0], 0x39ca6a0)
        self.assertEqual(cpu.read(OUTPUT, 8), 888)
        self.original(packets[1], 0x39d1ec0)
        self.assertEqual(packets[2:4], [b'bag', b'money'])
        request_key = hashlib.sha256((self.social.mall.nonce + ':').encode() + request(wire.CREATE_REQ, body)).hexdigest()
        self.social.create_family.assert_called_once_with(123, dict(npc=3, name='测试帮派', logo=7, word='天涯'), request_key=request_key)
        self.social.mall._restore.assert_called_once_with()
        self.social.family_for.return_value = family
        self.assertEqual(self.service.initial(), [packets[0]])
        for mid, decoder in ((wire.SIMPLE_REQ, 0x39d3750), (wire.MEMBER_REQ, 0x39d3850)):
            self.original(self.service.handle_request(mid, request(mid, bytes(4)))[0], decoder)

    def test_saved_application_does_not_send_membership_snapshot(self):
        self.social.join_family.side_effect = None
        self.social.join_family.return_value = dict(pending=True)
        body = struct.pack('>Q', 888) + wire.cs('入帮'.encode())
        packets = self.service.handle_request(wire.JOIN_REQ, request(wire.JOIN_REQ, body))
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets[:1]], [wire.JOIN_RSP])
        self.assertEqual(packets[0][12:], bytes(4))
        self.social.join_family.assert_called_once_with(123, 888, '入帮')
        self.social.family_for.assert_not_called()

    def test_successful_leave_returns_previous_identity_for_native_cleanup(self):
        self.social.leave_family.return_value = dict(duplicate=False, family=dict(id=888, name='测试帮派'))
        packets = self.service.handle_request(wire.LEAVE_REQ, request(wire.LEAVE_REQ, bytes(4)))
        self.original(packets[0], 0x39d1ec0)
        self.assertEqual(struct.unpack_from('>iQ', packets[0], 12), (0, 888))
        request_key = hashlib.sha256((self.social.mall.nonce + ':').encode() + request(wire.LEAVE_REQ, bytes(4))).hexdigest()
        self.social.leave_family.assert_called_once_with(123, request_key=request_key)

    def test_duplicate_creation_after_leaving_does_not_replay_old_identity(self):
        self.social.create_family.side_effect = None
        self.social.create_family.return_value = dict(duplicate=True, family=None)
        self.social.mall.snapshot_packets.return_value = []
        self.social.mall.money.return_value = wire.response(0x6cd, bytes(8))
        body = bytes(8) + wire.cs(b'old') + bytes(4) + wire.cs(b'')
        packets = self.service.handle_request(wire.CREATE_REQ, request(wire.CREATE_REQ, body))
        self.assertNotIn(wire.CREATE_RSP, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assertNotIn(wire.INFO_NFY, [int.from_bytes(packet[4:8], 'big') for packet in packets])

    def test_duplicate_leave_after_rejoining_does_not_clear_current_identity(self):
        family = dict(id=999, name='新帮派', leader=123, alliance=5, logo=0, word='', created_at=1800000000,
                      level=1, exp=0, money=0, jade=0, health=0, member_max=150,
                      members=[dict(id=123, level=150, school=5, duty=1, joined_at=1800000000, online=True)])
        self.social.leave_family.return_value = dict(duplicate=True, family=family)
        packets = self.service.handle_request(wire.LEAVE_REQ, request(wire.LEAVE_REQ, bytes(4)))
        self.assertNotIn(wire.LEAVE_RSP, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        cpu = self.original(packets[0], 0x39ca6a0)
        self.assertEqual(cpu.read(OUTPUT, 8), 999)

    def test_business_and_disk_failures_never_emit_membership_success(self):
        body = bytes(8) + wire.cs(b'new') + bytes(4) + wire.cs(b'')
        for error in (SocialError('余额不足'), OSError('disk write failed')):
            self.social.create_family.side_effect = error
            packets = self.service.handle_request(wire.CREATE_REQ, request(wire.CREATE_REQ, body))
            self.assertEqual(len(packets), 2)
            self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), wire.CREATE_RSP)
            self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], wire.LOCAL_REJECT)
        self.social.mall._restore.assert_not_called()


if __name__ == '__main__':
    unittest.main()
