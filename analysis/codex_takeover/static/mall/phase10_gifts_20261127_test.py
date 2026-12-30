"""限时礼包提交后的回执同步；交易只写系统临时目录。"""
import copy
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from native_bliss_flower import (
    ITEM as FLOWER, FRAGRANCE_ITEM, OPENING, LINGERING, FRAGRANCE,
    apply_gift_rule as flower_rules,
)
from native_footprints import apply_gift_rules as footprint_rules, DURATION
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_timed_appearance import TimedAppearance

ACTOR = 281475032260659
FOOTPRINT = 2490747
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)) and not Path(os.fsdecode(path)).resolve().is_relative_to(TEMP_ROOT):
            raise PermissionError('礼包测试禁止写系统临时目录外：' + str(path))


def request():
    body = struct.pack('>BBHBIHHHi', 3, 2, 7, 0, 0, 1, 0, 0, 607)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, 710, ACTOR, 0x3e80) + body


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class GiftTimedReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.gift_catalog = {'items': {}, 'unsupported': {}}
        footprint_rules(cls.gift_catalog)
        flower_rules(cls.gift_catalog)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='phase10_gifts_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = 1795740000
        self.mono = 100.
        self.raw = request()

    def attach(self, source):
        item = NormalItem(source, 5, 2, 7, flags=1)
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: self.mono)
        owner = SimpleNamespace(actor=ACTOR, save_path=self.root/'role.json',
            bag=SimpleNamespace(items={(2, 7): item}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(owner, 'phase10-gifts', lambda *a, **kw: None, catalog=self.mall_catalog)
        self.mall.store.wall_clock = lambda: self.now
        self.mall.store.mono_clock = lambda: self.mono
        entry = SimpleNamespace(state=None, serial=10)
        self.session = SimpleNamespace(scene_ready=True, active=(SimpleNamespace(entry_skills=entry), None, self.mall))
        self.appearance = TimedAppearance(self.session)
        self.gifts = Gifts(self.mall, {'actor_id': ACTOR, 'career': 5, 'level': 150}, 'phase10-gifts',
            lambda *a, **kw: None, catalog=self.gift_catalog, timed_appearance=self.appearance)

    def assert_success(self, packets, source):
        response, = [p for p in packets if opcode(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', response, 12), (3, 0, source, 607))

    def added(self, packets):
        return {struct.unpack_from('>I', p, 24)[0]: struct.unpack_from('>I', p, 41)[0]
                for p in packets if opcode(p) == 0x161}

    def assert_replay(self, source, expected, entry='replay_request'):
        before = copy.deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch.object(self.mall.store, '_commit', side_effect=AssertionError('已提交回执不得再次落盘')):
            packets = (self.gifts.replay_request(self.raw) if entry == 'replay_request'
                       else self.gifts.handle_request(0x3e80, self.raw))
        self.assert_success(packets, source)
        self.assertEqual(self.added(packets), expected)
        self.assertEqual((self.mall.store.state, self.mall.store.path.read_bytes()), before)
        self.assertEqual(next(i.count for i in self.mall.store.state.items if i.template_id == source), 1)
        return packets

    def test_footprint_postcommit_sync_failure_is_recoverable_by_both_receipt_entries(self):
        self.attach(FOOTPRINT)
        with patch.object(self.appearance, 'sync', side_effect=OSError('injected postcommit sync failure')):
            with self.assertRaisesRegex(OSError, 'postcommit'):
                self.gifts.handle_request(0x3e80, self.raw)
        self.assertEqual(self.mall.store.state.footprints, {400496: self.now + DURATION})
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.appearance.published.clear()
                self.assert_replay(FOOTPRINT, {400496: DURATION * 1000}, entry)

    def test_bliss_flower_postcommit_sync_failure_is_recoverable_by_both_receipt_entries(self):
        self.attach(FLOWER)
        with patch.object(self.appearance, 'sync', side_effect=OSError('injected postcommit sync failure')):
            with self.assertRaisesRegex(OSError, 'postcommit'):
                self.gifts.handle_request(0x3e80, self.raw)
        self.assertEqual(self.mall.store.state.bliss_flower_started_at, self.now)
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.appearance.published.clear()
                self.assert_replay(FLOWER, {OPENING: 10000, LINGERING: 86400000}, entry)

    def test_footprint_cold_receipt_uses_saved_remaining_duration(self):
        self.attach(FOOTPRINT)
        self.assert_success(self.gifts.handle_request(0x3e80, self.raw), FOOTPRINT)
        self.now += 13
        self.mono += 13
        self.attach(FOOTPRINT)
        self.assert_replay(FOOTPRINT, {400496: (DURATION - 13) * 1000})

    def test_bliss_flower_cold_receipt_does_not_restart_expired_opening(self):
        self.attach(FLOWER)
        self.assert_success(self.gifts.handle_request(0x3e80, self.raw), FLOWER)
        self.now += 13
        self.mono += 13
        self.attach(FLOWER)
        self.assert_replay(FLOWER, {LINGERING: (86400 - 13) * 1000})

    def test_footprint_expired_receipt_removes_published_effect_without_renewal(self):
        self.attach(FOOTPRINT)
        self.assert_success(self.gifts.handle_request(0x3e80, self.raw), FOOTPRINT)
        self.now += DURATION
        packets = self.assert_replay(FOOTPRINT, {})
        removed, = [p for p in packets if opcode(p) == 0x162]
        self.assertEqual(struct.unpack_from('>I', removed, 28)[0], 400496)
        self.assertEqual(self.appearance.published, {})

    def test_existing_single_buff_receipt_still_syncs_current_state(self):
        self.attach(FRAGRANCE_ITEM)
        self.assert_success(self.gifts.handle_request(0x3e80, self.raw), FRAGRANCE_ITEM)
        self.now += 13
        self.mono += 13
        self.attach(FRAGRANCE_ITEM)
        self.assert_replay(FRAGRANCE_ITEM, {FRAGRANCE: (21600 - 13) * 1000})


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    unittest.main(verbosity=2)
