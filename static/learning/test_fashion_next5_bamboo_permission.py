"""竹悠悠原许可链证据与当前断点诊断；通过不代表自然入口已修复。"""
from compression import zstd
from pathlib import Path
import copy
import hashlib
import struct
import sys
import unittest

from Crypto.Cipher import AES

CORE = Path(__file__).resolve().parents[2]
ROOT = CORE.parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'),
                str(CORE / 'static/combat'), str(CORE / 'static/mall/fashion_resources')]

import fashion_panda_bamboo as bamboo
from fashion_temporary_skills import grants
from literal_skill_books import buff_material
import parse_skill_logical_source as source


class BambooOriginalPermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill_bytes = source.SOURCE.read_bytes()
        assert hashlib.sha256(cls.skill_bytes).hexdigest() == source.SOURCE_SHA
        with (ROOT / 'SFC/TableBin.sfc').open('rb') as archive:
            assert struct.unpack('<III', archive.read(12)) == (0x1a434653, 4, 11011)
            index = archive.read(11011 * 12)
            assert hashlib.sha256(index).hexdigest() == '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
            offset = dict(struct.iter_unpack('<QI', index))[0x95fe65ba0f5ea5d6]
            assert offset == 46969784
            archive.seek(offset)
            frame = archive.read(struct.unpack('<I', archive.read(4))[0])
        assert hashlib.sha256(frame).hexdigest() == '312ac9158d35264d86d9afc06c71c7b87691fcd08fa6db3e7c81929d7c9b3394'
        raw = zstd.ZstdDecompressor().decompress(frame, max_length=1024 * 1024)
        assert hashlib.sha256(raw).hexdigest() == '19c05e127d093410c8a7dc6c5cde6afc4e1679bdb8e0708c0a8d0fd1c66ee54c'
        prefix = raw[:raw[0] + 1]
        assert prefix == bytes.fromhex('0b7374427566665461626c65')
        key = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
        plain = AES.new(key, AES.MODE_CBC, iv=b'168058976stBuffT').decrypt(raw[len(prefix) + 384:])
        padding = plain[-1]
        assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding
        cls.buff_bytes = plain[:-padding]
        assert cls.buff_bytes.startswith(prefix + prefix)
        assert hashlib.sha256(cls.buff_bytes).hexdigest() == 'ad38670556df487a016d02defd9087f59b53a1c90519cf69af35ef4e39bdd1a5'

    def test_original_20200846_adds_only_three_second_permission(self):
        record = source.Reader(self.skill_bytes, 698454).record(source.schema())
        self.assertEqual(record['sha256'], '9e4b802d77fcac1fab975a87512f0a5b3b9b9cb9d151546ec15e34e91181af34')
        row = record['fields']
        self.assertEqual(row['m_nSkillID'], 20200846)
        frame, = row['LogicFunc']['frames']
        self.assertEqual(frame['conditions'], [])
        operation, = frame['operations']
        self.assertEqual(operation['operation_name'], 'AddBuff')
        self.assertEqual([a['value'] for a in operation['arguments']],
                         ['EventSource', 'EventTarget', '400952', '3000', '1', '0', '1', 'None'])
        self.assertFalse(row['m_bAutoCast'])
        self.assertFalse(row['m_bNeedNotLearn'])

    def test_original_400952_unconditionally_learns_20200847(self):
        raw = self.buff_bytes[202730:203050]
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'e98ca565e214758abde81c5ee7103809a992caecc2fcfe437b25a172408d1a2b')
        reader = source.Reader(self.buff_bytes, 202864)
        frame, = reader.expression()['frames']
        self.assertEqual(reader.offset, 203010)
        self.assertEqual(frame['conditions'], [])
        operation, = frame['operations']
        self.assertEqual(operation['operation_name'], 'LearnSkill')
        self.assertEqual([a['value'] for a in operation['arguments']], ['20200847'])

    def test_original_action_requires_mark_and_consumes_permission(self):
        record = source.Reader(self.skill_bytes, 699030).record(source.schema())
        self.assertEqual(record['sha256'], '3c51f711bd9aff43c9c8ad264496062876a77be5946c94ef6a006894d31ca233')
        row = record['fields']
        self.assertEqual(row['m_nSkillID'], bamboo.ACTION)
        action = source.entry_row(row)
        self.assertEqual(action['selection']['distanceMax'], 100)
        self.assertEqual(action['cdLength'], 20000)
        mark = row['PreCastFunc']['frames'][0]['conditions'][0]
        self.assertEqual(mark['operation_name'], 'IsHaveBuff')
        self.assertEqual([a['value'] for a in mark['arguments']][:3], ['EventTarget', 'ID', '400953'])
        frame, = row['LogicFunc']['frames']
        operation, = frame['operations']
        self.assertEqual(operation['operation_name'], 'ClearBuff')
        self.assertEqual([a['value'] for a in operation['arguments']], ['1', 'All', 'EventSource', 'ID', '400952'])


class BambooCurrentPermissionGapTests(unittest.TestCase):
    def setUp(self):
        import test_fashion_panda_summons as panda_fixture
        import test_fashion_spatial_cast as spatial_fixture

        self.session = spatial_fixture.SpatialTests()
        self.addCleanup(self.session.doCleanups)
        self.session.start(bamboo.PANDA_ROOT)
        self.entry = self.session.e
        self.manager = self.session.c.fashion_summons
        self.manager.clock = lambda: self.session.now
        helper = panda_fixture.PandaSummonTests()
        helper.c, helper.e, helper.store = self.session.c, self.entry, self.session.store
        helper.terrain, helper.sent, helper.m = self.session.terrain, self.session.sent, self.manager
        helper.queue(flow=70, actor=self.entry.actor, x=10120, y=20208)
        helper.height()
        self.assertEqual(self.manager.poll(), [])
        helper.space()
        self.manager.poll()
        self.group = self.manager.groups[bamboo.PANDA_ROOT]
        self.panda = self.group['bamboo_panda']['actor']
        self.assertNotIn(bamboo.YIPO_ROOT, self.entry.profile['_literal_book_skills'])

    def permit(self, *, literal):
        row = dict(id=400952, group=400952, serial=self.entry.serial + 1, layers=1,
                   source=self.panda, until=self.session.now + 3, native=True,
                   categories=[0, 0, 0, 0], definition_captured=True)
        if literal:
            row.update(literal_book_source=20200846, literal_book_anchor=bamboo.PANDA_ROOT)
        self.entry.state['buffs'].setdefault(str(self.entry.actor), {})['400952'] = row

    def test_current_literal_permission_has_no_shared_definition_or_binding(self):
        self.assertNotIn(400952, buff_material())
        self.assertNotIn(bamboo.ACTION, self.entry.data['entries'])
        self.permit(literal=True)
        state = copy.deepcopy(self.entry.state)
        with self.assertRaises(KeyError) as error:
            grants(self.entry, self.entry.fresh_state(self.manager._scope()))
        self.assertEqual(error.exception.args, (400952,))
        self.assertEqual(self.entry.state, state)

    def test_current_native_holder_is_rejected_before_any_store_or_cooldown_change(self):
        import test_fashion_spatial_cast as spatial_fixture

        # 夹具只预置持有状态；施加者/anchor不是已恢复的自然事件。
        self.permit(literal=False)
        store = self.session.store
        saved = store.path.read_bytes()
        entry_state = copy.deepcopy(self.entry.state)
        serial = self.entry.serial
        cooldowns = copy.deepcopy(self.manager.cooldowns)
        gcd = self.manager.performance_gcd
        sent = copy.deepcopy(self.session.sent)
        packet = spatial_fixture.request(bamboo.ACTION, 71, actor=self.entry.actor, selected=self.panda)
        with self.assertRaisesRegex(ValueError, '^请先开启易魄$'):
            bamboo.cast(self.manager, packet, self.manager._scope(), 71)
        replies = self.session.c.handle_request(0x172, packet)
        self.assertIn(0x17d, [int.from_bytes(reply[4:8], 'big') for reply in replies])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(self.entry.state, entry_state)
        self.assertEqual(self.entry.serial, serial)
        self.assertEqual(self.manager.cooldowns, cooldowns)
        self.assertEqual(self.manager.performance_gcd, gcd)
        self.assertEqual(self.session.sent, sent)


if __name__ == '__main__':
    unittest.main()
