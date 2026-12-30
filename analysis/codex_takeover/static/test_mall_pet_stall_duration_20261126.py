"""摆摊原协议入口、旺财真实存档读数及尚缺生产 owner 的专项证据。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import identity_hunting_pet_catalog as pets
import native_identity_pet_items as pet_items
import native_inventory_store as store_io
import native_stall as stall
from static.identity.test_native_identity_contracts import ACTOR, request
from static import test_mall_pet_passive_followup_20261125 as previous

REPORT = ROOT/'static/mall/pet_stall_duration_20261126.json'
OBSERVATIONS = {}
WRITE_TARGETS = set()
NAME = b'fox'+bytes(28)
LIFECYCLE = {
    'begin': b'\x00'+NAME+bytes(4),
    'end': bytes.fromhex('0100000000'),
    'open': b'\x02'+struct.pack('>Q', ACTOR),
    'shelf_info': bytes.fromhex('0900000000'),
}


class StallNativeWire(unittest.TestCase):
    def test_preserved_original_dispatch_and_codec_bytes(self):
        report = json.loads(REPORT.read_bytes())
        source = Path(report['sources']['historical_dump']['path'])
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                         report['sources']['historical_dump']['sha256'])
        with source.open('rb') as stream:
            for address, expected in ((0x3C05B90, (0x3C05AD2, 0x3C05AE7, 0x3C05AFE)),
                                      (0x3C06048, (0x3C05D28, 0x3C05D78, 0x3C05DC8))):
                stream.seek(address-0x401000)
                self.assertEqual(tuple(v+0x400000 for v in struct.unpack('<3I', stream.read(12))),
                                 expected)
            for row in report['native_evidence']:
                stream.seek(int(row['start_va'], 16)-0x401000)
                raw = bytes.fromhex(row['bytes'])
                self.assertEqual(stream.read(len(raw)), raw, row['label'])
        self.assertEqual(report['original_protocol']['message_ids'],
                         {'request': 0x32C9, 'response': 0x32CA, 'notice': 0x32CB})
        OBSERVATIONS['original_native_snapshot_verified'] = True

    def test_lifecycle_uses_original_fixed_fields(self):
        expected = {'begin': dict(action='begin', name_raw=NAME.hex(), foundry_records=[]),
                    'end': dict(action='end', reserved=0),
                    'open': dict(action='open', pitcher=ACTOR),
                    'shelf_info': dict(action='shelf_info', reserved=0)}
        for index, (action, body) in enumerate(LIFECYCLE.items()):
            with self.subTest(action=action):
                self.assertEqual(stall.decode_request(stall.REQ, request(stall.REQ, body, index+1), ACTOR),
                                 expected[action])
        self.assertIsNone(stall.decode_request(0x48DB, b'', ACTOR))

    def test_begin_foundry_records_are_not_duration_or_stall_fees(self):
        # 原结构：类别 I32、配方数 I32；配方为 I32/I32/U8/I32。
        tail = bytes.fromhex('00000001 00000007 00000001 00001b5f 00000002 03 00002ee0')
        command = stall.decode_request(stall.REQ, request(stall.REQ, b'\x00'+NAME+tail, 51), ACTOR)
        self.assertEqual(command, dict(action='begin', name_raw=NAME.hex(), foundry_records=[
            dict(skill_type=7, elements=[dict(recipe_group_id=7007, onsale_count=2, pay_way=3, fee=12000)])]))
        self.assertNotIn('duration', command)
        self.assertNotIn('stall_fee', command)

    def test_native_count_bounds_and_exact_request_lengths(self):
        malformed = [b'', b'\x01', b'\x09', b'\x02'+bytes(7), b'\x00'+bytes(34),
                     b'\x00'+NAME+struct.pack('>i', -1),
                     b'\x00'+NAME+struct.pack('>i', 25),
                     b'\x00'+NAME+struct.pack('>i', 1),
                     b'\x00'+NAME+struct.pack('>iii', 1, 7, -1),
                     b'\x00'+NAME+struct.pack('>iii', 1, 7, 1601),
                     b'\x00'+NAME+struct.pack('>iii', 1, 7, 1)+bytes(12),
                     LIFECYCLE['begin']+bytes(1), LIFECYCLE['end']+bytes(1)]
        for index, body in enumerate(malformed):
            with self.subTest(body=body.hex()):
                with self.assertRaises(ValueError):
                    stall.decode_request(stall.REQ, request(stall.REQ, body, index+1), ACTOR)
        maximum = b'\x00'+NAME+struct.pack('>i', 24)+struct.pack('>ii', 7, 0)*24
        self.assertEqual(len(stall.decode_request(stall.REQ, request(stall.REQ, maximum, 100), ACTOR)
                             ['foundry_records']), 24)
        maximum = b'\x00'+NAME+struct.pack('>iii', 1, 7, 1600)+bytes(13*1600)
        self.assertEqual(len(stall.decode_request(stall.REQ, request(stall.REQ, maximum, 101), ACTOR)
                             ['foundry_records'][0]['elements']), 1600)

    def test_owner_and_envelope_are_checked_at_native_boundary(self):
        raw = request(stall.REQ, LIFECYCLE['begin'], 70)
        with self.assertRaisesRegex(ValueError, '角色'):
            stall.decode_request(stall.REQ, raw, ACTOR+1)
        for offset in (0, 4, 24):
            altered = bytearray(raw)
            altered[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                stall.decode_request(stall.REQ, bytes(altered), ACTOR)
        for tag in (3, 4, 5, 6, 7, 8, 255):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, '尚未恢复'):
                stall.decode_request(stall.REQ, request(stall.REQ, bytes([tag]), 71), ACTOR)

    def test_begin_end_and_empty_query_replies_keep_required_payloads(self):
        # 1800 只是线格式样值，不作为未恢复的基础期限或开摊成功证据。
        begin = stall.begin_reply(1800)
        self.assertEqual(begin.hex(), '00000015000032ca000032ca000000000000000708')
        end = stall.end_reply(0)
        self.assertEqual(end.hex(), '00000015000032ca000032ca000000000100000000')
        opened = stall.empty_open_reply(ACTOR)
        self.assertEqual(opened[12:], struct.pack('>iBQHH', 0, 2, ACTOR, 0, 0))
        shelf = stall.empty_shelf_reply(NAME)
        self.assertEqual(shelf[12:], bytes.fromhex('0000000009')+NAME+bytes(2))
        self.assertEqual(len(shelf), 50)
        failed = stall.begin_reply(0, error=-1)
        self.assertEqual(failed[12:], bytes.fromhex('ffffffff0000000000'))
        self.assertEqual(len(failed), 21)

    def test_status_notice_has_variable_name_but_no_deadline(self):
        out = stall.status_notice(ACTOR, 1, b'fox\x00')
        self.assertEqual(out[12:], struct.pack('>BQBI', 2, ACTOR, 1, 4)+b'fox\x00')
        self.assertEqual(int.from_bytes(out[4:8], 'big'), 0x32CB)
        self.assertEqual(len(stall.status_notice(ACTOR, 0, bytes(1))), 27)
        for name in (b'', b'fox', b'f\x00x\x00', bytes(32), NAME):
            with self.subTest(name=name), self.assertRaises(ValueError):
                stall.status_notice(ACTOR, 1, name)
        with self.assertRaises(ValueError):
            stall.empty_shelf_reply(bytes(30))
        for scalar in (-1, 2**64, True):
            with self.subTest(scalar=scalar), self.assertRaises(ValueError):
                stall.empty_open_reply(scalar)

    def test_original_wangcai_levels_and_real_item_rules(self):
        skills = pets.skills()
        for index, skill_id in enumerate(range(10071, 10076), 1):
            row = skills[skill_id]
            self.assertEqual((row['eSkillType'], row['eEffectRule'], int(row['iEffectParam1'])),
                             ('PST_PITCH_ADDI_SECONDS', 'PSER_MAX', 1800*index))
        pet_items.rules.cache_clear()
        self.addCleanup(pet_items.rules.cache_clear)
        self.assertEqual(pet_items.rules(), json.loads(pet_items.SOURCE.read_bytes())['rules'])
        OBSERVATIONS['real_rules_injected'] = False


class StallActualOwnerGap(unittest.TestCase):
    def test_actual_adoption_cold_login_and_production_dispatch_have_no_stall_owner(self):
        writer = store_io.atomic_replace
        temp_root = Path(tempfile.gettempdir()).resolve()

        def guarded(source, target):
            destination = Path(target).resolve()
            self.assertTrue(destination.is_relative_to(temp_root), str(destination))
            WRITE_TARGETS.add(str(destination))
            return writer(source, target)

        guard = patch.object(store_io, 'atomic_replace', side_effect=guarded)
        guard.start()
        self.addCleanup(guard.stop)
        fixture = previous.PetPassiveFollowup()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        rid, _ = fixture.adopt(30101291)
        self.assertEqual(stall.pet_duration_bonus_seconds(fixture.f.store.state), 0)
        self.assertEqual(fixture.error(fixture.send(0x48DB, fixture.status(rid, 1, True))), 0)
        fixture.reload()
        self.assertEqual(stall.pet_duration_bonus_seconds(fixture.f.store.state), 1800)
        before = copy.deepcopy(fixture.f.store.state)
        disk = fixture.f.path.read_bytes()
        requests = {}
        with patch.object(store_io, 'atomic_replace', side_effect=AssertionError('摆摊缺口检查不得写档')):
            for action, body in LIFECYCLE.items():
                raw = fixture.packet(stall.REQ, body)
                decoded = stall.decode_request(stall.REQ, raw, ACTOR)
                self.assertEqual(decoded['action'], action)
                self.assertIsNone(fixture.send(stall.REQ, raw), action)
                self.assertIsNone(fixture.send(stall.REQ, raw), 'replay '+action)
                requests[action] = dict(request_hex=raw.hex(), production_result=None, writes=0)
        self.assertEqual(fixture.f.store.state, before)
        self.assertEqual(fixture.f.path.read_bytes(), disk)
        fixture.reload()
        self.assertEqual(stall.pet_duration_bonus_seconds(fixture.f.store.state), 1800)
        self.assertEqual(fixture.error(fixture.send(0x48DB, fixture.status(rid, 1, False))), 0)
        fixture.reload()
        self.assertEqual(stall.pet_duration_bonus_seconds(fixture.f.store.state), 0)
        OBSERVATIONS['actual_production'] = dict(template_id=30101291, pet_rid=rid,
            enabled_after_cold_login=1800, disabled_after_cold_login=0, requests=requests,
            request_replay_changes_state=False, deadline_persisted=False,
            deadline_save_failure_tested=False, native_stall_live_integrated=False)
        OBSERVATIONS['write_targets'] = sorted(WRITE_TARGETS)


if __name__ == '__main__':
    unittest.main()
