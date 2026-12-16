"""测卦、手选入盟与统一存档往返，以及原客户端 decoder 互操作。"""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]

import alliance_protocol as protocol
from emulate_empty_actor import CPU, OUTPUT
from native_alliance import NativeAlliance
from native_purchase_store import PurchaseStore
from native_social import NativeSocial


def request(mid, body, actor=17):
    return struct.pack('>II8xQI', 28 + len(body), mid, actor, mid) + body


class AllianceProtocolTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'role_inventory_17.mall.json'
        self.role = dict(actor_id=17, name='试卦', level=130, career=1, model='00000000')
        self.events = []
        self.reload()

    def reload(self):
        self.store = PurchaseStore(self.path, 17, {})
        emit = lambda event, **fields: self.events.append((event, fields))
        self.social = NativeSocial(SimpleNamespace(store=self.store), self.role, emit)
        self.service = NativeAlliance(17, self.role, self.social, emit, clock=lambda: 1794800000)

    def answer(self, mid, body):
        return self.service.handle_request(mid, request(mid, body))

    def test_info_decodes_in_original_client_with_unknown_strength_and_real_family_count(self):
        for identity in (0, 5, 6):
            body = protocol.build_info(identity, family_count=2)[12:]
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3a45c20), (0, len(body)))
            self.assertEqual(cpu.read(OUTPUT, 4), 0)
            self.assertEqual(cpu.read(OUTPUT + 4, 1), identity)
            self.assertEqual(cpu.bytes(OUTPUT + 0x29, 600).split(b'\0', 1)[0].decode('utf8'),
                             '加入盟会后可创建或申请加入帮派。')
            self.assertEqual(cpu.read(OUTPUT + 13, 4), 0xffffffff)
            self.assertEqual(cpu.read(OUTPUT + 37, 4), 2)
            for offset, size in ((5, 8), (17, 4), (21, 4), (33, 4), (0x281, 4)):
                self.assertEqual(cpu.read(OUTPUT + offset, size), 0)

    def test_reply_codecs_match_original_client(self):
        for packet, decoder in ((protocol.build_status(6), 0x398db10),
                                (protocol.build_choice(), 0x3a4a500),
                                (protocol.build_choose_rejected(5), 0x3a4a190),
                                (protocol.build_join_result(0, 6, result=-1), 0x398db10),
                                (protocol.build_join_result(1, 5), 0x398db10),
                                (protocol.build_leave_rejected(), 0x38f24d0)):
            body = packet[12:]
            self.assertEqual(CPU(body).run(decoder), (0, len(body)))
        for identity in (5, 6):
            for recommendation in (False, True):
                packet = protocol.build_divination(identity, recommendation=recommendation)
                self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x4f08 if recommendation else 0x4f18)
                cpu = CPU(packet[12:])
                self.assertEqual(cpu.run(0x38f4dd0), (0, 5))
                self.assertEqual(cpu.read(OUTPUT, 4), 0)
                self.assertEqual(cpu.read(OUTPUT + 4, 1), identity)

    def test_divination_reconnect_and_following_choice_share_persisted_result(self):
        with patch('native_alliance.random.choice', return_value=6) as choose:
            replies = self.answer(0x4f17, b'\0')
            self.assertEqual(replies[0][12:], struct.pack('>iB', 0, 6))
            self.assertEqual(self.social.membership(17), dict(alliance_id=0, family_id=0, divination=6))
            saved = self.path.read_bytes()
            self.reload()
            self.assertEqual(self.answer(0x4f07, b'\0')[0][12:], struct.pack('>iB', 0, 6))
            self.assertEqual(self.answer(0x4f17, b'\0')[0][12:], struct.pack('>iB', 0, 6))
            self.assertEqual(self.path.read_bytes(), saved)
            choose.assert_called_once_with((5, 6))
        packets = self.answer(0x4eeb, b'\1')
        self.assertEqual(packets[0][12:], struct.pack('>iBB', 0, 1, 6))
        saved = self.path.read_bytes()
        self.reload()
        self.assertEqual(self.social.membership(17)['alliance_id'], 6)
        self.assertEqual(self.answer(0x4eeb, b'\1')[0][12:], struct.pack('>iBB', 0, 1, 6))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_manual_choice_joins_without_divination_and_cannot_switch(self):
        self.assertEqual(self.answer(0x4eeb, b'\0\5')[0][12:], struct.pack('>iBB', 0, 0, 5))
        self.assertEqual(self.social.membership(17), dict(alliance_id=5, family_id=0, divination=0))
        saved = self.path.read_bytes()
        self.assertEqual(self.answer(0x4ee9, b'\0')[0][16], 5)
        self.assertLess(struct.unpack_from('>i', self.answer(0x4eeb, b'\0\6')[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_join_requires_valid_selection_level_and_saved_divination(self):
        for body in (b'\1', b'\0\0', b'\0\1', b'\0\xff'):
            self.assertLess(struct.unpack_from('>i', self.answer(0x4eeb, body)[0], 12)[0], 0)
            self.assertEqual(self.social.membership(17)['alliance_id'], 0)
        self.role['level'] = 29
        self.assertLess(struct.unpack_from('>i', self.answer(0x4eeb, b'\0\5')[0], 12)[0], 0)
        self.assertFalse(self.path.exists())

    def test_save_failure_never_replies_success_or_changes_identity(self):
        with patch.object(self.store, '_commit', side_effect=OSError('disk full')):
            replies = self.answer(0x4f17, b'\0')
            self.assertNotIn(0x4f18, [int.from_bytes(packet[4:8], 'big') for packet in replies])
            replies = self.answer(0x4eeb, b'\0\5')
            self.assertLess(struct.unpack_from('>i', replies[0], 12)[0], 0)
        self.assertEqual(self.social.membership(17), dict(alliance_id=0, family_id=0, divination=0))
        self.assertFalse(self.path.exists())

    def test_queries_keep_membership_and_handle_original_envelope(self):
        for mid, body, result in ((0x4ee9, b'\5', 0x4eea), (0x4f28, b'\6', 0x4f29),
                                  (0x4f22, bytes(4), 0x4f23), (0x4f20, b'\5', 0x4f21),
                                  (0x4eed, bytes(4), 0x4eee)):
            self.assertEqual(int.from_bytes(self.answer(mid, body)[0][4:8], 'big'), result)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.service.handle_request(0x4ee9, request(0x4ee9, b'\5', actor=18)), [])
        self.assertIsNone(self.service.handle_request(0x123, request(0x123, b'')))
        self.assertTrue(self.answer(0x4ee9, b'\xff'))
        packets = self.answer(0x4ee9, b'\0')
        self.assertEqual([p[16] for p in packets if int.from_bytes(p[4:8], 'big') == 0x4eea], [5, 6])

    def test_bad_envelope_or_fields_cannot_change_state(self):
        valid = bytearray(request(0x4f17, b'\0'))
        for offset in (0, 4, 24):
            packet = bytearray(valid)
            struct.pack_into('>I', packet, offset, 123)
            replies = self.service.handle_request(0x4f17, packet)
            self.assertNotIn(0x4f18, [int.from_bytes(p[4:8], 'big') for p in replies])
        for mid, body in ((0x4f17, b''), (0x4f17, b'\1'), (0x4eeb, b'\2'), (0x4eeb, b'\1\5')):
            self.answer(mid, body)
        self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
