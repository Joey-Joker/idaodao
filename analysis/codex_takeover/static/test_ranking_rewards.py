from dataclasses import astuple
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import copy
import hashlib
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_ranking_rewards as rewards

ACTOR = 0x10000034FA034


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


class RankingRewardTests(unittest.TestCase):
    def setUp(self):
        self.session = SimpleNamespace(role={'actor_id': ACTOR}, active=[object()])

    def handle(self, mid, body, session=None, *, actor=ACTOR):
        if session is None:
            session = self.session
        profile_for = Mock(side_effect=AssertionError('must not derive settlements from live scores'))
        result = rewards.handle_local(mid, request(mid, body, actor), session, None, profile_for)
        profile_for.assert_not_called()
        return result

    def test_captured_batch_keeps_original_order_and_all_twenty_types(self):
        boards = (39, 49, 50, 51, 52, 53, 61, 62, 63, 64, 65, 90, 91, 92, 93, 94, 95, 96, 97, 98)
        body = bytes.fromhex(
            '000000140000002700000031000000320000003300000034000000350000003d'
            '0000003e0000003f00000040000000410000005a0000005b0000005c0000005d'
            '0000005e0000005f000000600000006100000062')
        self.assertEqual(rewards.decode_request(rewards.BATCH, request(rewards.BATCH, body)), boards)

    def test_reserved_pointer_bits_are_accepted_without_interpretation(self):
        for value in (0, 0x06EE2410, 0x8FE0A638, 0xFFFFFFFF):
            for mid in (rewards.SUMMARY, rewards.ACHIEVEMENT):
                with self.subTest(value=value, mid=mid):
                    packet = request(mid, struct.pack('>I', value))
                    self.assertEqual(rewards.decode_request(mid, packet), value)

    def test_native_batch_bounds_and_exact_length(self):
        for body in (b'', struct.pack('>i', -1), struct.pack('>i', 21),
                     struct.pack('>ii', 2, 158), struct.pack('>ii', 0, 158)):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    rewards.decode_request(rewards.BATCH, request(rewards.BATCH, body))
                self.assertEqual(self.handle(rewards.BATCH, body), [])
        self.assertEqual(rewards.decode_request(rewards.BATCH, request(rewards.BATCH, b'\0' * 4)), ())

    def test_envelope_and_scalar_length_rejected(self):
        valid = request(rewards.GET, struct.pack('>i', 158))
        bad_selector = valid[:24] + struct.pack('>I', rewards.QUERY) + valid[28:]
        for packet in (valid[:-1], bad_selector, request(rewards.GET, b''),
                       request(rewards.GET, b'\0' * 8)):
            self.assertEqual(rewards.handle_local(rewards.GET, packet, self.session, None, None), [])

    def test_handler_rejects_foreign_actor_for_every_request(self):
        for mid in sorted(rewards.REQUESTS):
            for actor in (0, ACTOR + 1, ACTOR & 0xFFFFFFFF):
                with self.subTest(mid=hex(mid), actor=actor):
                    self.assertEqual(self.handle(mid, b'\0' * 4, actor=actor), [])

    def test_handler_requires_selected_active_role_for_every_request(self):
        for mid in sorted(rewards.REQUESTS):
            for session in (SimpleNamespace(role=None, active=[object()]),
                            SimpleNamespace(role={'actor_id': ACTOR}, active=[])):
                with self.subTest(mid=hex(mid), role=session.role, active=session.active):
                    self.assertEqual(self.handle(mid, b'\0' * 4, session), [])

    def test_batch_records_are_packed_thirteen_bytes_with_signed_ranks(self):
        row = rewards.RewardStatus(158, -1, -32768, 0x80, -7)
        packet = rewards.build_reward_batch(0, [row])
        self.assertEqual(struct.unpack_from('>III', packet), (33, 0x38B2, 0x38B2))
        self.assertEqual(packet[12:], bytes.fromhex('00000000000000010000009effff800080fffffff9'))
        with self.assertRaises(ValueError):
            rewards.build_reward_batch(0, [row] * 21)

    def test_unsettled_batch_answers_every_type_without_claim_eligibility(self):
        boards = (158, 159, 158, 0x7FFFFFFF)
        packet, = self.handle(rewards.BATCH, struct.pack('>5i', 4, *boards))
        self.assertEqual(struct.unpack_from('>ii', packet, 12), (0, 4))
        for index, board in enumerate(boards):
            self.assertEqual(struct.unpack_from('>ihhBi', packet, 20 + 13 * index),
                             (board, -1, -1, 0, rewards.UNAVAILABLE))

    def test_single_status_has_same_unsettled_semantics(self):
        packet, = self.handle(rewards.QUERY, struct.pack('>i', 158))
        self.assertEqual(struct.unpack_from('>III', packet), (25, 0x38B0, 0x38B0))
        self.assertEqual(struct.unpack_from('>ihhBi', packet, 12), (158, -1, -1, 0, -1))

    def test_claim_is_native_failure_and_does_not_echo_a_reserved_token(self):
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet, struct.pack('>IIIii', 20, 0x38AE, 0x38AE, 158, -1))

    def test_achievement_query_does_not_invent_success(self):
        packet, = self.handle(rewards.ACHIEVEMENT, b'\0' * 4)
        self.assertEqual(packet, struct.pack('>IIIi', 16, 0x38B4, 0x38B4, -1))

    def test_summary_contains_no_live_or_historical_settlement_values(self):
        session = SimpleNamespace(role={'actor_id': ACTOR}, active=[object()],
                                  profile={'_ratings': {'gongli': 99999999, 'zhanli': 77777777}})
        packet, = self.handle(rewards.SUMMARY, bytes.fromhex('06ee2410'), session)
        other, = self.handle(rewards.SUMMARY, bytes.fromhex('8fe0a638'), session)
        self.assertEqual(packet, other)
        self.assertEqual(struct.unpack_from('>III', packet), (104, 0x38B8, 0x38B8))
        self.assertEqual(struct.unpack('>23i', packet[12:]), (0, 0, 0, *([-1] * 20)))

    def test_repeated_claims_and_queries_leave_real_store_and_disk_unchanged(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bag.mall.json'
            store = PurchaseStore(path, ACTOR, {100: ItemPolicy('normal', 9999)},
                                  initial_items=[NormalItem(100, 1, 1, 17)],
                                  initial_wallets={'coin': 100},
                                  wall_clock=lambda: 1000., mono_clock=lambda: 100.)
            store._commit(store.state)
            before = path.read_bytes()
            state_before = copy.deepcopy(store.state)
            session = SimpleNamespace(role={'actor_id': ACTOR},
                                      active=[None, None, SimpleNamespace(store=store)])
            with patch.object(store, '_commit', side_effect=AssertionError('unexpected reward write')):
                for _ in range(2):
                    for mid, body in ((rewards.GET, struct.pack('>i', 158)),
                                      (rewards.QUERY, struct.pack('>i', 158)),
                                      (rewards.BATCH, struct.pack('>3i', 2, 158, 159)),
                                      (rewards.ACHIEVEMENT, b'\0' * 4),
                                      (rewards.SUMMARY, b'\0' * 4)):
                        packet, = self.handle(mid, body, session)
                        self.assertEqual(struct.unpack_from('>I', packet, 4)[0], mid + 1)
            self.assertEqual(store.state, state_before)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(store.state.receipts, {})

    def test_unrelated_messages_are_not_consumed(self):
        self.assertIsNone(rewards.handle_local(0x38AB, b'', self.session, None, None))


class NativeRankingRewardOracleTests(unittest.TestCase):
    def setUp(self):
        self.session = SimpleNamespace(role={'actor_id': ACTOR}, active=[object()])

    @classmethod
    def setUpClass(cls):
        from static.mall import emulate_empty_actor
        cls.oracle = emulate_empty_actor
        cls.native = emulate_empty_actor.m
        if hashlib.sha256(cls.native.DUMP).hexdigest() != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
            raise AssertionError('historical DX12 dump identity changed')
        if hashlib.sha256(cls.native.EXE_PATH.read_bytes()).hexdigest() != 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063':
            raise AssertionError('DX12 PE data identity changed')

    def decode(self, mid, wire):
        cpu = self.oracle.CPU(wire)
        cpu.reg['rdx'] = mid
        cpu.reg['r8'] = self.oracle.STREAM
        result, cursor = cpu.run(0x3C0B350)
        self.assertEqual((result, cursor), (0, len(wire)))
        return cpu

    def test_real_union_names_and_decoder_calls(self):
        expected = {
            0x38AD: ('stReward_get_req', 0x38F24D0),
            0x38AE: ('stReward_get_rsp', 0x38F3320),
            0x38AF: ('stReward_query_req', 0x38F24D0),
            0x38B0: ('stReward_query_rsp', 0x3A23D40),
            0x38B1: ('stReward_query_batch_req', 0x39864D0),
            0x38B2: ('stReward_query_batch_rsp', 0x3A241F0),
            0x38B3: ('stAchv_request_query_req', 0x38F24D0),
            0x38B4: ('stAchv_request_query_rsp', 0x38F24D0),
            0x38B7: ('stSummary_req', 0x38F24D0),
            0x38B8: ('stSummary_rsp', 0x3A248E0),
        }
        from capstone.x86 import X86_OP_MEM, X86_REG_RIP
        for mid, (name, decoder) in expected.items():
            with self.subTest(mid=hex(mid)):
                at = 0x400000 + struct.unpack('<I', self.native.rd(0x3C0B604 + 4 * (mid - 0x38A5), 4))[0]
                call, = [i for i in self.native.MD.disasm(self.native.rd(at, 20), at) if i.mnemonic == 'call']
                self.assertEqual(call.operands[0].imm, decoder)
                at = 0x400000 + struct.unpack('<I', self.native.rd(0x3C0BF80 + 4 * (mid - 0x38A5), 4))[0]
                labels = [self.native.string(i.address + i.size + op.mem.disp)
                          for i in self.native.MD.disasm(self.native.rd(at, 0x50), at)
                          for op in i.operands if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP]
                self.assertIn('[' + name + ']', labels)

    def test_local_responses_fully_consumed_by_real_union(self):
        for mid, body in ((rewards.GET, struct.pack('>i', 158)),
                          (rewards.QUERY, struct.pack('>i', 158)),
                          (rewards.BATCH, struct.pack('>i', 0)),
                          (rewards.BATCH, struct.pack('>21i', 20, *range(100, 120))),
                          (rewards.ACHIEVEMENT, b'\0' * 4),
                          (rewards.SUMMARY, bytes.fromhex('8fe0a638'))):
            with self.subTest(mid=hex(mid), length=len(body)):
                packet, = rewards.handle_local(mid, request(mid, body), self.session, None, None)
                self.decode(mid + 1, packet[12:])

    def test_signed_record_offsets_match_native_memory(self):
        row = rewards.RewardStatus(158, -1, -32768, 0x80, -7)
        wire = rewards.build_reward_batch(0, [row])[12:]
        cpu = self.decode(0x38B2, wire)
        expected = struct.pack('<iiihhBi', 0, 1, *astuple(row))
        self.assertEqual(cpu.bytes(self.oracle.OUTPUT, len(wire)), expected)

    def test_all_summary_fields_retain_order_in_native_memory(self):
        values = (0, *range(101, 123))
        wire = rewards.build_summary(rewards.Summary(*values))[12:]
        cpu = self.decode(0x38B8, wire)
        self.assertEqual(cpu.bytes(self.oracle.OUTPUT, 92), struct.pack('<23i', *values))

    def test_request_payloads_fully_consumed_by_real_union(self):
        for mid, wire in ((0x38B1, struct.pack('>3i', 2, 158, 159)),
                          (0x38B3, b'\0' * 4), (0x38B7, bytes.fromhex('8fe0a638')),
                          (0x38AD, struct.pack('>i', 158)), (0x38AF, struct.pack('>i', 158))):
            with self.subTest(mid=hex(mid)):
                self.decode(mid, wire)

    def test_native_rejects_invalid_counts_and_truncated_summary(self):
        for mid, wire, expected in ((0x38B1, struct.pack('>i', -1), 0xFFFFFFFA),
                                    (0x38B1, struct.pack('>i', 21), 0xFFFFFFF9),
                                    (0x38B2, struct.pack('>ii', 0, 21), 0xFFFFFFF9),
                                    (0x38B8, b'\0' * 91, 0xFFFFFFFE)):
            cpu = self.oracle.CPU(wire)
            cpu.reg['rdx'] = mid
            cpu.reg['r8'] = self.oracle.STREAM
            result, cursor = cpu.run(0x3C0B350)
            self.assertEqual(result, expected)
            self.assertLessEqual(cursor, len(wire))


if __name__ == '__main__':
    unittest.main()
