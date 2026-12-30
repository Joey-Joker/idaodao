"""本地离火 NPC 开炉入口：按业务回执校验，保留身份、交谈与距离门禁。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
from native_system_chat import build_system_chat
from npc_protocol import build_npc_leave_talk
from yulingong_catalog import node_at
import yulingong_protocol as wire


FUNCTION = 269405100
NPC = 0x2000000001234


class YulingongFireFunctionTests(LocalCoordinatorFixture):
    def request(self, npc, *, function=FUNCTION, params=()):
        body = struct.pack('>QiI', npc, function, len(params))
        body += struct.pack('>' + str(len(params)) + 'i', *params)
        return self.game.req(0x151a, body)

    def enter_fire(self, node=1):
        if node > 1:
            self.seed_progress(cleared=[int(node_at(1, 1, n)['Id']) for n in range(1, node)])
        self.game.enter(self.c, node=node)

    def meet_forge(self):
        point = self.c.npcs.points['4']
        npc = point['actor']
        self.assertEqual((point['template_id'], point['instance_id']), (2694051, 4))
        self.game.sample(self.c, point['x'], point['y'], self.c.npcs.map_id)
        self.c.npcs.poll_replies()
        self.c.npcs.poll_replies()
        self.assertIn(npc, self.c.npcs.visible)
        self.send(0xcdc, struct.pack('>Q', npc))
        self.c.npcs.poll_replies()
        self.assertEqual(self.c.npcs.talking, npc)
        self.assertIs(self.c.npcs.interaction_point(npc), point)
        return point

    def assert_failure(self, replies, npc, function=FUNCTION):
        responses = [packet for packet in replies if opcode(packet) == 0x1519]
        self.assertEqual([struct.unpack('>IIIiQiI', packet) for packet in responses],
                         [(32, 0x1519, 0x1519, -1, npc, function, 0)])
        # 失败业务回执与附带的本地提示分开计数，不把提示误判为第二份回执。
        notices = [packet for packet in replies if opcode(packet) == 0x1343]
        self.assertLessEqual(len(notices), 1)
        self.assertEqual(len(replies), 1 + len(notices))
        for notice in notices:
            self.assertIn('本地离火'.encode('utf8'), notice)
        self.assertNotIn(build_npc_leave_talk(npc), replies)

    def assert_rejected(self, raw, npc):
        before = self.snapshot()
        for _ in range(2):
            self.assert_failure(self.c.handle_request(0x151a, raw), npc)
            self.assert_unchanged(before)

    def test_fire_forge_without_legal_npc_returns_failure_without_state_change(self):
        self.assert_rejected(self.request(NPC), NPC)

    def test_loading_instance_cannot_start_forge(self):
        self.challenge()
        self.assertEqual(self.store.state.travel['instance']['phase'], 'loading')
        self.assert_rejected(self.request(NPC), NPC)

    def test_legal_fire_npc_starts_three_forges_with_local_notice_and_replay(self):
        for node in (1, 2, 3):
            with self.subTest(node=node):
                self.enter_fire(node)
                point = self.meet_forge()
                npc = point['actor']
                raw = self.request(npc)
                wallets = copy.deepcopy(self.store.state.wallets)
                expected_notice = build_system_chat(
                    '【本地离火】开炉，获得2份铁料；鼓风至830后锻造，品质100完成。',
                    server_time=int(self.game.wall_clock()))
                replies = self.c.handle_request(0x151a, raw)
                reply = self.reply(replies, 0x1519)
                self.assertEqual(struct.unpack('>IIIiQiI', reply),
                                 (32, 0x1519, 0x1519, 0, npc, FUNCTION, 0))
                self.assertIn(build_npc_leave_talk(npc), replies)
                self.assertEqual([p for p in replies if opcode(p) == 0x1343], [expected_notice])
                self.assertIn(0x138b, [opcode(p) for p in replies])
                context = self.store.state.travel['instance']
                status = context['yulingong']['fire']
                self.assertEqual((context['plane_id'], context['phase']), (43000 + node, 'active'))
                self.assertEqual((status['phase'], status['temp'], status['quality'], status['iron']),
                                 ('forging', 500, 0, 2))
                self.assertEqual(status['started_at'], self.game.wall_clock())
                self.assertEqual(self.store.state.wallets, wallets)
                self.assert_saved()
                before = self.snapshot()
                replay = self.c.handle_request(0x151a, raw)
                self.assertEqual(self.reply(replay, 0x1519), reply)
                self.assertIn(expected_notice, replay)
                self.assert_unchanged(before)
                origin = context['origin']['map_id']
                self.send(wire.QUIT, struct.pack('>i', 0))
                self.game.load(self.c, origin)

    def test_fire_npc_requires_talk_visibility_map_and_actual_distance(self):
        self.enter_fire()
        point = self.meet_forge()
        npc = point['actor']
        raw = self.request(npc)
        npcs = self.c.npcs
        for attribute, value in (('talking', None), ('talking', npc + 1),
                                 ('visible', npcs.visible - {npc}), ('map_id', 43002)):
            with self.subTest(attribute=attribute, value=value), patch.object(npcs, attribute, value):
                self.assert_rejected(raw, npc)
        for distance in (300, 1000):
            with self.subTest(distance=distance):
                self.game.sample(self.c, point['x'] + distance, point['y'], 43001)
                self.assertEqual(npcs.talking, npc)
                self.assertIsNone(npcs.interaction_point(npc))
                self.assert_rejected(raw, npc)
        self.game.sample(self.c, point['x'], point['y'], 43001)
        self.assertIs(npcs.interaction_point(npc), point)

    def test_fire_npc_rejects_foreign_rid_wrong_template_slot_and_params(self):
        self.enter_fire()
        point = self.meet_forge()
        npc = point['actor']
        self.assert_rejected(self.request(npc, params=(1,)), npc)
        with patch.object(self.c.npcs, 'talking', npc + 1):
            self.assert_rejected(self.request(npc + 1), npc + 1)
        # 替换槽位仍有相同地面样本，单独验证身份拒绝而非缺少高度。
        with patch.dict(self.c.npcs.height_details, {'5': self.c.npcs.height_details['4']}):
            for field, value in (('template_id', 2694052), ('instance_id', 5)):
                with self.subTest(field=field), patch.dict(point, {field: value}):
                    self.assertIs(self.c.npcs.interaction_point(npc), point)
                    self.assert_rejected(self.request(npc), npc)

    def test_fire_npc_decoder_preserves_player_identity_and_function_checks(self):
        self.enter_fire()
        npc = self.meet_forge()['actor']
        runtime = self.c.yulingong_dungeon
        before = self.snapshot()
        raw = bytearray(self.request(npc))
        struct.pack_into('>Q', raw, 16, self.actor + 1)
        with self.assertRaisesRegex(ValueError, 'identity'):
            runtime.fire_npc(bytes(raw))
        self.assert_unchanged(before)
        replies = runtime.fire_npc(self.request(npc, function=FUNCTION + 1))
        self.assert_failure(replies, npc, FUNCTION + 1)
        self.assert_unchanged(before)

    def test_boss_plane_does_not_offer_forge_even_with_valid_nearby_npc(self):
        self.enter_fire(4)
        npcs = self.c.npcs
        npcs.attach_service_point(
            dict(instance_id=4, template_id=2694051, position=dict(x=210078, y=294136)),
            dict(id=2694051, name='天工阁锻造大师', type=1, level=150,
                 avatar_id=770000109, selectable=1))
        npcs.functions['npcs']['2694051'] = dict(unconditional_roots=[FUNCTION])
        npc = self.meet_forge()['actor']
        self.assert_rejected(self.request(npc), npc)


if __name__ == '__main__':
    unittest.main()
