"""本地印记合法交易和明确失败均不消费 opcode-only ReplaySession。"""
import struct
import unittest

from native_local_server import ReplaySession
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, request
from static.yulingong import test_yulingong_session as session_fixture
import yulingong_protocol as wire


class YulingongImprintRoutingTests(LocalCoordinatorFixture):
    def setUp(self):
        super().setUp()
        self.replay = ReplaySession(session_fixture.all65_fixture.f.CANDIDATE, [self.c])
        self.addCleanup(self.c.bind_next_response, None)

    def test_legal_imprint_transactions_and_exact_retries_keep_replay_cursors_isolated(self):
        self.seed_materials({19211: 1})
        cases = ((wire.IMPRINT_GET, struct.pack('>2i', 1, 0)),
                 (wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, 1)),
                 (wire.IMPRINT_RESET, struct.pack('>2i', 1, 0)))
        for tick, (mid, body) in enumerate(cases, 101):
            with self.subTest(mid=hex(mid)):
                stale = wire.packet(mid + 1, b'stale opcode-only success')
                self.replay.groups[mid] = [[(0, 0, stale)]]
                self.replay.cursors[mid] = 0
                raw = request(mid, body, self.actor, tick)
                packets = self.replay.respond(raw)
                self.assertNotIn(stale, packets)
                reply = self.reply(packets, mid + 1)
                offset = 24 if mid == wire.IMPRINT_SELECT else 20
                self.assertEqual(struct.unpack_from('>i', reply, offset), (0,))
                self.assert_local_notice(packets)
                before_retry = self.snapshot()
                self.assertEqual(self.reply(self.replay.respond(raw), mid + 1), reply)
                self.assert_unchanged(before_retry)
                self.assertEqual(self.replay.cursors[mid], 0)
        self.assertEqual(self.store.state.wallets['native_money_27'], 1000)
        self.assertEqual(self.material_count(19211), 0)
        self.assertEqual(self.store.state.travel['yulingong']['local']['camps']['1:0']['imprints'], [])
        self.assert_saved()

    def test_same_opcode_different_camp_has_an_independent_transaction(self):
        self.seed_materials({})
        self.replay.groups[wire.IMPRINT_GET] = [[(0, 0, wire.packet(wire.IMPRINT_GET + 1, b'stale'))]]
        self.replay.cursors[wire.IMPRINT_GET] = 0
        for tick, camp in enumerate((0, 1), 201):
            packets = self.replay.respond(request(wire.IMPRINT_GET, struct.pack('>2i', 1, camp),
                                                  self.actor, tick))
            self.assertEqual(struct.unpack_from('>3i', self.reply(packets, wire.IMPRINT_GET + 1), 12),
                             (1, camp, 0))
        camps = self.store.state.travel['yulingong']['local']['camps']
        self.assertEqual(set(camps), {'1:0', '1:1'})
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)
        self.assertEqual(self.replay.cursors[wire.IMPRINT_GET], 0)

    def test_invalid_state_and_changed_fields_fail_without_consuming_opcode_replay(self):
        cases = ((wire.IMPRINT_GET, struct.pack('>2i', -1, 0), struct.pack('>2i', 1, 6)),
                 (wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, -1),
                  struct.pack('>3i', 1, 0, 3)),
                 (wire.IMPRINT_RESET, struct.pack('>2i', -1, 0), struct.pack('>2i', 1, 6)))
        before = self.snapshot()
        for mid, original, changed in cases:
            for tick, body in enumerate((original, original, changed, changed), 1):
                with self.subTest(mid=hex(mid), tick=tick):
                    key = mid & 0xffff
                    stale = wire.packet(mid + 1, b'stale opcode-only success')
                    self.replay.groups[key] = [[(0, 0, stale)]]
                    self.replay.cursors[key] = 0
                    packets = self.replay.respond(request(mid, body, self.actor, tick))
                    self.assertNotIn(stale, packets)
                    reply = self.reply(packets, mid + 1)
                    offset = 24 if mid == wire.IMPRINT_SELECT else 20
                    self.assertNotEqual(struct.unpack_from('>i', reply, offset)[0], 0)
                    self.assertTrue(any(packet[4:8] == bytes.fromhex('00001343')
                                        for packet in packets))
                    self.assertEqual(self.replay.cursors[key], 0)
                    self.assert_unchanged(before)

    def test_malformed_imprint_envelopes_and_lengths_are_rejected_before_replay(self):
        cases = ((wire.IMPRINT_GET, struct.pack('>2i', 1, 0)),
                 (wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, 0)),
                 (wire.IMPRINT_RESET, struct.pack('>2i', 1, 0)))
        for mid, body in cases:
            key = mid & 0xffff
            self.replay.groups[key] = [[(0, 0, wire.packet(mid + 1, b'old replay response'))]]
            malformed = (request(mid, body[:-1], self.actor),
                         request(mid, body + b'\x00', self.actor),
                         request(mid, body, self.actor - 1))
            for raw in malformed:
                with self.subTest(mid=hex(mid), length=len(raw), actor=raw[16:24]):
                    with self.assertRaises(ValueError):
                        self.replay.respond(raw)
                    self.assertEqual(self.replay.cursors[key], 0)


if __name__ == '__main__':
    unittest.main()
