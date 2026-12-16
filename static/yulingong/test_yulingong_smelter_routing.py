"""本地冶炼交易、非法状态与 ReplaySession 游标隔离。"""
import struct
import unittest

from native_local_server import ReplaySession
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, request
from static.yulingong import test_yulingong_session as session_fixture
import yulingong_protocol as wire


class YulingongSmelterRoutingTests(LocalCoordinatorFixture):
    def setUp(self):
        super().setUp()
        self.replay = ReplaySession(session_fixture.all65_fixture.f.CANDIDATE, [self.c])
        self.addCleanup(self.c.bind_next_response, None)

    def test_smelter_requests_reject_malformed_body_lengths(self):
        actor = self.actor
        bodies = (
            (wire.FORGE_DO, struct.pack('>iiBi', 0x30, 0, 1, 0)),
            (wire.FORGE_SAVE, struct.pack('>iiB', 0x30, 0, 1)),
        )
        for mid, valid_body in bodies:
            for name, body in (('short', valid_body[:-1]), ('long', valid_body + b'\x00')):
                with self.subTest(mid=mid, length=name):
                    with self.assertRaisesRegex(ValueError, 'Dungeon request size mismatch'):
                        wire.decode(request(mid, body, actor), mid, actor)

    def test_smelter_requests_reject_wrong_actor(self):
        actor = self.actor
        bodies = (
            (wire.FORGE_DO, struct.pack('>iiBi', 0x30, 0, 1, 0)),
            (wire.FORGE_SAVE, struct.pack('>iiB', 0x30, 0, 1)),
        )
        for mid, body in bodies:
            with self.subTest(mid=mid):
                with self.assertRaisesRegex(ValueError, 'Dungeon request actor/selector mismatch'):
                    wire.decode(request(mid, body, actor + 1), mid, actor)

    def test_smelter_save_rejects_invalid_b_is_save(self):
        actor = self.actor
        for value in (2, 255):
            with self.subTest(bIs_save=value):
                body = struct.pack('>iiB', 0x30, 0, value)
                with self.assertRaisesRegex(ValueError, '战牌冶炼保存标记错误'):
                    wire.decode(request(wire.FORGE_SAVE, body, actor), wire.FORGE_SAVE, actor)

    def test_legal_smelt_keep_discard_and_retries_do_not_consume_opcode_replay(self):
        item = self.seed_smelter()
        for mid in (wire.FORGE_DO, wire.FORGE_SAVE):
            self.replay.groups[mid] = [[(0, 0, wire.packet(mid + 1, b'stale success'))]]
            self.replay.cursors[mid] = 0
        raw = request(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0),
                      self.actor, tick=101)
        packets = self.replay.respond(raw)
        reply = self.reply(packets, wire.FORGE_DO + 1)
        self.assertEqual(struct.unpack_from('>iBQii', reply, 12),
                         (0, 1, item.guid, 2, item.position))
        self.assert_local_notice(packets)
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        first_money = self.c.active[2].money()
        pending = dict(self.store.state.travel['yulingong']['local']['forge']['pending'])
        self.assertEqual(pending['guid'], item.guid)
        before_retry = self.snapshot()
        retried = self.replay.respond(raw)
        self.assertEqual(self.reply(retried, wire.FORGE_DO + 1), reply)
        self.assert_unchanged(before_retry)

        raw_keep = request(wire.FORGE_SAVE, struct.pack('>iiB', 2, item.position, 1),
                           self.actor, tick=102)
        kept = self.replay.respond(raw_keep)
        keep_reply = self.reply(kept, wire.FORGE_SAVE + 1)
        self.assertEqual(struct.unpack_from('>iQii', keep_reply, 12),
                         (0, item.guid, 2, item.position))
        forge = self.store.state.travel['yulingong']['local']['forge']
        self.assertIsNone(forge['pending'])
        self.assertEqual(forge['items'][str(item.guid)],
                         {str(pending['target_attr']): pending['value']})
        before_retry = self.snapshot()
        self.assertEqual(self.reply(self.replay.respond(raw_keep), wire.FORGE_SAVE + 1),
                         keep_reply)
        self.assert_unchanged(before_retry)

        next_raw = request(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0),
                           self.actor, tick=103)
        self.assertEqual(struct.unpack_from('>i', self.reply(
            self.replay.respond(next_raw), wire.FORGE_DO + 1), 12), (0,))
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)
        before_old_retry = self.snapshot()
        old_retry = self.replay.respond(raw)
        self.assertEqual(self.reply(old_retry, wire.FORGE_DO + 1), reply)
        current_money = self.c.active[2].money()
        self.assertNotEqual(current_money, first_money)
        self.assertIn(current_money, old_retry)
        self.assertNotIn(first_money, old_retry)
        self.assert_unchanged(before_old_retry)
        discarded = self.replay.respond(request(
            wire.FORGE_SAVE, struct.pack('>iiB', 2, item.position, 0), self.actor, tick=104))
        self.assertEqual(struct.unpack_from('>i', self.reply(discarded, wire.FORGE_SAVE + 1), 12),
                         (0,))
        forge = self.store.state.travel['yulingong']['local']['forge']
        self.assertIsNone(forge['pending'])
        self.assertEqual(forge['items'][str(item.guid)],
                         {str(pending['target_attr']): pending['value']})
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)
        self.assertEqual(forge['roll'], 2)
        self.assertEqual(self.replay.cursors[wire.FORGE_DO], 0)
        self.assertEqual(self.replay.cursors[wire.FORGE_SAVE], 0)
        self.assert_saved()

    def test_invalid_smelter_and_choice_requests_fail_without_replaying_success(self):
        guid = 0x1122334455667788
        do_success = wire.packet(0x43E5, struct.pack('>iBQII', 0, 1, guid, 0x30, 0))
        save_success = wire.packet(0x43E7, struct.pack('>iQII', 0, guid, 0x30, 0))
        cases = (
            ('smelt', 0x43E4, struct.pack('>iiBi', -1, 0, 1, 0), do_success),
            ('invalid_mode', 0x43E4, struct.pack('>iiBi', 2, 0, 5, 1), do_success),
            ('keep_without_pending', 0x43E6, struct.pack('>iiB', 2, 0, 1), save_success),
            ('give_up_without_pending', 0x43E6, struct.pack('>iiB', 2, 0, 0), save_success),
        )

        for tick, (name, mid, body, success) in enumerate(cases, 1):
            with self.subTest(action=name):
                key = mid & 0xffff
                self.replay.groups[key] = [[(0, 0, success)]]
                self.replay.cursors[key] = 0
                before = self.snapshot()
                raw = request(mid, body, self.actor, tick)
                for _ in range(2):
                    packets = self.replay.respond(raw)
                    self.assertNotIn(success, packets)
                    reply = self.reply(packets, mid + 1)
                    self.assertNotEqual(struct.unpack_from('>i', reply, 12)[0], 0)
                    self.assertTrue(any(packet[4:8] == bytes.fromhex('00001343')
                                        for packet in packets))
                    self.assertEqual(self.replay.cursors[key], 0)
                    self.assert_unchanged(before)


if __name__ == '__main__':
    unittest.main()
