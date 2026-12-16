"""冶炼协议golden及明确业务错误路由；所有存档仅位于临时目录。"""
import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_purchase_store import PurchaseStore
from native_yulingong import Yulingong
import yulingong_protocol as wire


ACTOR = 0x1000000012345
DO_FAILURE = bytes.fromhex(
    "00000021 000043e5 000043e5 ffffffff 00 0000000000000000 00000000 00000000")
SAVE_FAILURE = bytes.fromhex(
    "00000020 000043e7 000043e7 ffffffff 0000000000000000 00000000 00000000")


def request(mid, body, actor=ACTOR):
    return struct.pack(">IIIIQI", 28 + len(body), mid, 0, 1, actor, mid) + body


class YulingongSmelterReplyTests(unittest.TestCase):
    def test_failure_goldens_include_the_complete_success_tail(self):
        self.assertEqual(wire.smelter_rejected(wire.FORGE_DO), DO_FAILURE)
        self.assertEqual(wire.smelter_rejected(wire.FORGE_SAVE), SAVE_FAILURE)
        self.assertEqual(wire.smelt_result(-1, 0, 0, 0, success=False), DO_FAILURE)
        self.assertEqual(wire.save_result(-1, 0, 0, 0), SAVE_FAILURE)
        self.assertEqual((len(DO_FAILURE[12:]), len(SAVE_FAILURE[12:])), (21, 20))
        with self.assertRaises(ValueError):
            wire.smelter_rejected(wire.QUERY)

    def test_success_goldens_preserve_unsigned_guid_and_signed_context(self):
        expected_do = bytes.fromhex(
            '00000021 000043e5 000043e5 00000000 01 fedcba9876543210 00000002 fffffffe')
        expected_save = bytes.fromhex(
            '00000020 000043e7 000043e7 00000000 fedcba9876543210 00000002 fffffffe')
        self.assertEqual(wire.smelt_result(0, 0xFEDCBA9876543210, 2, -2), expected_do)
        self.assertEqual(wire.save_result(0, 0xFEDCBA9876543210, 2, -2), expected_save)
        unsuccessful_roll = wire.smelt_result(0, 123, 2, 7, success=False)
        self.assertEqual(struct.unpack('>iBQii', unsuccessful_roll[12:]), (0, 0, 123, 2, 7))

    def test_smelt_request_decode_does_not_assume_every_business_mode_is_rejected(self):
        for forge_type in (0, 1, 2, 3, 4, 5, 255):
            for bag, slot, attr in ((0x30, 0, 1), (-2147483648, 2147483647, -2147483648)):
                with self.subTest(forge_type=forge_type, bag=bag, slot=slot, attr=attr):
                    body = struct.pack(">iiBi", bag, slot, forge_type, attr)
                    self.assertEqual(wire.decode(request(wire.FORGE_DO, body), wire.FORGE_DO, ACTOR),
                                     dict(bag_type=bag, bag_pos=slot, forge_type=forge_type, target_attr=attr))

    def test_keep_and_give_up_requests_preserve_their_boolean(self):
        for is_save in (0, 1):
            for bag, slot in ((0x30, 0), (-2147483648, 2147483647)):
                with self.subTest(is_save=is_save, bag=bag, slot=slot):
                    body = struct.pack('>iiB', bag, slot, is_save)
                    self.assertEqual(wire.decode(request(wire.FORGE_SAVE, body), wire.FORGE_SAVE, ACTOR),
                                     dict(bag_type=bag, bag_pos=slot, is_save=bool(is_save)))

    def test_bad_frames_are_rejected_before_any_reply(self):
        for mid, body in ((0x43E4, struct.pack(">iiBi", 0x30, 0, 1, 0)),
                          (0x43E6, struct.pack(">iiB", 0x30, 0, 1))):
            valid = request(mid, body)
            malformed = (request(mid, body[:-1]), request(mid, body + bytes(1)),
                         request(mid, body, ACTOR + 1),
                         valid[:24] + struct.pack(">I", mid + 1) + valid[28:])
            for raw in malformed:
                with self.subTest(mid=mid, raw=raw.hex()):
                    with self.assertRaisesRegex(ValueError, "Dungeon request"):
                        wire.decode(raw, mid, ACTOR)


class YulingongSmelterErrorRoutingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, {}, wall_clock=lambda: 1700000000)
        self.store._commit(copy.deepcopy(self.store.state))
        coordinator = SimpleNamespace(role={'actor_id': ACTOR, 'level': 130},
                                      session_nonce='smelter-invalid-fixture',
                                      active=(None, None, SimpleNamespace(store=self.store)))
        self.service = Yulingong(coordinator, lambda *_args, **_kwargs: None,
                                wall_clock=lambda: 1700000000)

    def test_explicit_invalid_business_state_routes_complete_failure_without_commit(self):
        self.assertEqual(self.store.state.items, [])
        before, disk = copy.deepcopy(self.store.state), self.path.read_bytes()
        for mid, body, expected in (
            (wire.FORGE_DO, struct.pack('>iiBi', 2, 17, 0, 0), DO_FAILURE),
            (wire.FORGE_SAVE, struct.pack('>iiB', 2, 17, 1), SAVE_FAILURE),
        ):
            raw = request(mid, body)
            # 空包中位置17不存在；这里只隔离验证业务ValueError到回执的路由。
            with self.subTest(mid=mid), patch.object(self.service, '_local_action',
                                                   side_effect=ValueError('本地战牌位置不存在')) as action:
                packets = self.service.handle_request(mid, raw)
                action.assert_called_once_with(mid, wire.decode(raw, mid, ACTOR), raw)
                self.assertEqual(packets[0], expected)
                self.assertEqual(packets[1][4:8], bytes.fromhex('00001343'))
                self.assertIn('本地战牌位置不存在'.encode('utf-8'), packets[1])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), disk)

    def test_io_error_is_not_converted_to_a_business_failure(self):
        raw = request(wire.FORGE_DO, struct.pack('>iiBi', 2, 17, 0, 0))
        with patch.object(self.service, '_local_action', side_effect=OSError('write failed')):
            with self.assertRaisesRegex(OSError, 'write failed'):
                self.service.handle_request(wire.FORGE_DO, raw)


if __name__ == "__main__":
    unittest.main()
