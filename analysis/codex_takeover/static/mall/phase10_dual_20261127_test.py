"""未满足薛无泪交互条件时，不能直接扩位。"""
from copy import deepcopy
import struct
import unittest

from career_transfer_protocol import decode_dual_career_request
from native_purchase_store import Offer
from static import test_career_session_integration as wire
from static.mall.test_mall_gender_change_supported_session_20261127 import SupportedGenderSessionFixture


class DualBoundaryTests(unittest.TestCase):
    def test_unlock_decoder_retains_all_64_rid_bits_and_rejects_partial_or_extra_body(self):
        actor = 0x123456789abcdef0
        body = struct.pack('>Q', actor)
        packet = wire.partner_request(0x78c1, actor, body)
        self.assertEqual(decode_dual_career_request(0x78c1, packet), (actor,))
        for invalid in (body[:-1], body + b'\0'):
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                decode_dual_career_request(0x78c1, wire.partner_request(0x78c1, actor, invalid))

    def test_current_unlock_with_real_temp_pill_cannot_create_slots_or_success_sync(self):
        f = SupportedGenderSessionFixture(self)
        # 临时角色已有衍武丹，排除缺丹造成的拒绝。
        draft = deepcopy(f.store.state)
        f.store._deliver(draft, Offer('phase10.explicit-preowned-yanwu', 150304, 1, 'points', 0, 1), 1)
        f.store._commit(draft)
        f.mall._restore()
        pill = next(i for i in f.store.state.items if i.template_id == 150304)
        self.assertGreater(pill.expire_time, f.store.wall_clock())
        saved = f.saved()
        request = f.wire(0x78c1, struct.pack('>Q', f.actor), tick=9733)
        for _ in range(2):
            replies = f.session.handle_request(0x78c1, request)
            result, = [p for p in replies if wire.op(p) == 0x78c2]
            self.assertEqual(result[12:], struct.pack('>i', -120008))
            self.assertNotIn(0x78bd, {wire.op(p) for p in replies})
            self.assertEqual(f.saved(), saved)
        for raw in (f.wire(0x78c1, struct.pack('>Q', f.actor + 1)),
                    f.wire(0x78c1, struct.pack('>Q', f.actor), actor=f.actor + 1),
                    f.wire(0x78c1, bytes(7)), f.wire(0x78c1, bytes(9))):
            self.assertEqual(f.session.handle_request(0x78c1, raw), [])
            self.assertEqual(f.saved(), saved)
        # 拒绝请求不能把原生状态的未知变成已知；照性仍须单独取得明确样本。
        self.assertIn('原生状态', f.session.gender_change_issue())
        f.eligible()
        self.assertEqual(f.saved(), saved)
