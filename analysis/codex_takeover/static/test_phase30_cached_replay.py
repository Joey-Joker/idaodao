"""三源缓存礼盒精确回执的冷热重放、原生物品协议及进度隔离。"""
from collections import Counter
import copy
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
import offline_gift_probability
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase30-cached-replay'
CALLBACK = 317
SOURCES = {1000724: (9517, 200), 1000725: (9518, 200), 2490098: (9782, 50)}
REGISTRY = {2491252: '65000', 2491253: '65001', 1801419: '65002',
            19231: '65003', 19232: '65004', 19724: '65005', 2491234: '65006'}
PITY = {key: [index, index + 2] for index, key in enumerate(REGISTRY.values())}
PITY['10635'] = [17, 1]
TREASURE = {'1164': 3, '1165': 2}


class CachedReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = 100.
        self.events = []

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertTrue(str(source) in self.rules['items'], f'{source} 尚未注册完整cached规则')
        initial = {} if cold else {(2, 7): NormalItem(source, 5, count, 7, flags=flags)}
        effect = NS(powers={0: (280, 280), 1: (500, 500)},
                    ready_at={}, clock=lambda: self.now)
        owner = NS(actor=ACTOR, save_path=self.root / f'{name}.json',
                   bag=NS(items=initial, effect_handler=effect),
                   transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=140, model='00000001')
        emit = lambda event, **details: self.events.append((event, details))

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795838400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, NONCE, emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, NONCE, emit, catalog=self.rules, clock=lambda: self.now)
        if not cold:
            proposed = copy.deepcopy(mall.store.state)
            proposed.gift_pity = copy.deepcopy(PITY)
            proposed.treasure_gift_draws = dict(TREASURE)
            mall.store._commit(proposed)
        return mall, gifts

    def assert_progress_unchanged(self, state):
        self.assertEqual(state.gift_pity, PITY)
        self.assertEqual(state.treasure_gift_draws, TREASURE)
        self.assertEqual(offline_gift_probability.COUNTER_KEYS, REGISTRY)
        self.assertEqual(offline_gift_probability.ENABLED, frozenset(REGISTRY))

    def assert_wire(self, packets, mall, source):
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x6f5, 0x3e82, 0x3e84, 0x3e81])
        for packet in packets:
            length, mid, mirror = struct.unpack_from('>III', packet)
            self.assertEqual(length, len(packet))
            self.assertEqual(mid, mirror)
        self.assertEqual(packets[-2][12:], struct.pack('>iiB', source, 1, 1))
        self.assertEqual(packets[-1][12:], struct.pack('>BiIi', 3, 0, source, CALLBACK))

        packet = packets[1]
        quiet, count = struct.unpack_from('>BI', packet, 12)
        self.assertEqual(quiet, 1)
        offset, occupied, cleared = 17, {}, set()
        for _ in range(count):
            position, container = struct.unpack_from('>HB', packet, offset)
            offset += 3
            key = container, position
            self.assertNotIn(key, occupied)
            self.assertNotIn(key, cleared)
            kind = packet[offset]
            if kind == 0:
                self.assertEqual(packet[offset:offset + 40], bytes(40))
                cleared.add(key)
                offset += 40
                continue
            self.assertEqual(kind, 2, '本组只允许原生普通物品记录')
            common = struct.unpack_from('>BBIQIIBBiHiiB', packet, offset)
            offset += 39
            amount, subtype, creator, param, extra, reserved, fish = struct.unpack_from('>HBQiBii', packet, offset)
            self.assertEqual((subtype, creator, param, extra, reserved), (0, 0, 0, 0, 0))
            offset += 24
            occupied[key] = (common[2], common[3], amount, common[1],
                             common[4], common[5], subtype, common[9], fish)
        self.assertEqual(offset, len(packet))
        expected = {(item.container, item.position):
                    (item.template_id, item.guid, item.count, item.flags,
                     item.expire_time, item.expire_duration, item.subtype,
                     item.use_count, item.fish_weight) for item in mall.store.state.items}
        self.assertEqual(occupied, expected)
        self.assertEqual(set(mall.items.bag.items), set(expected))
        return occupied

    def open_once(self, source, name, *, last=False, count=1, flags=0, batch=1):
        mall, gifts = self.attach(source, name, count=count, flags=flags)
        row = self.rules['items'][str(source)]
        pool, = row['cached_pools']
        group, = pool['groups']
        choice = group['choices'][-1 if last else 0]
        expected = Counter()
        for grant in (*row['grants'], *choice['grants']):
            bound = grant['bound']
            if bound is None:
                bound = bool(flags & 1) or row['binding'] in (1, 2)
            expected[grant['template_id'], int(bool(bound) or grant['binding'] == 2)] += grant['count']
        if count > 1:
            expected[source, flags] += count - 1
        before_doc = json.loads(mall.store.path.read_bytes())
        original_fields = set(vars(mall.store.state))
        gifts.randbelow = Mock(return_value=group['total_weight'] - 1 if last else 0)
        exact = request(tick=41, batch=batch, indices=(), amounts=(), callback=CALLBACK)
        packets = gifts.handle_request(0x3e80, exact)
        self.assert_wire(packets, mall, source)
        self.assertEqual(gifts.randbelow.call_args_list, [call(group['total_weight'])])
        actual = Counter()
        for item in mall.store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, expected)
        self.assertEqual(sum(item.count for item in mall.store.state.items
                             if item.template_id == source), count - 1)
        self.assertEqual(len(mall.store.state.receipts), 1)
        self.assertAlmostEqual(gifts.ready_at[source], self.now + SOURCES[source][1] / 1000)
        self.assert_progress_unchanged(mall.store.state)
        after_doc = json.loads(mall.store.path.read_bytes())
        self.assertEqual(after_doc['version'], before_doc['version'])
        self.assertEqual(set(after_doc), set(before_doc))
        self.assertEqual(set(vars(mall.store.state)), original_fields)
        self.assertEqual(after_doc['gift_pity'], before_doc['gift_pity'])
        self.assertEqual(after_doc['treasure_gift_draws'], before_doc['treasure_gift_draws'])
        return mall, gifts, exact, packets

    def assert_idle_replay(self, mall, gifts, exact, original, *, byte_identical):
        source = int.from_bytes(original[-2][12:16], 'big', signed=True)
        state = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        saved = mall.store.path.read_bytes()
        mtime = mall.store.path.stat().st_mtime_ns
        events = len([event for event, _ in self.events if event == 'gift_opened'])
        gifts.randbelow = Mock(side_effect=AssertionError('精确回执重放不得再次随机'))
        with (patch.object(mall.store, '_commit', side_effect=AssertionError('重放不得提交存档')) as commit,
              patch.object(mall.store, '_deliver', side_effect=AssertionError('重放不得再次交付')) as deliver,
              patch.object(mall, 'persist', side_effect=AssertionError('重放不得保存物品')) as persist,
              patch('native_purchase_store._replace_purchase_bytes',
                    side_effect=AssertionError('重放不得替换存档')) as replace_file,
              patch('native_inventory_store.atomic_replace',
                    side_effect=AssertionError('重放不得原子写盘')) as atomic):
            for direct in (False, True):
                with self.subTest(direct_replay_api=direct):
                    packets = gifts.replay_request(exact) if direct else gifts.handle_request(0x3e80, exact)
                    self.assert_wire(packets, mall, source)
                    self.assertEqual(packets[-2:], original[-2:])
                    if byte_identical:
                        self.assertEqual(packets, original)
            for guarded in (gifts.randbelow, commit, deliver, persist, replace_file, atomic):
                guarded.assert_not_called()
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assertEqual(len([event for event, _ in self.events if event == 'gift_opened']), events)
        self.assert_progress_unchanged(mall.store.state)

    def cold_read(self, source, name, previous):
        saved = previous.store.path.read_bytes()
        mtime = previous.store.path.stat().st_mtime_ns
        mall, gifts = self.attach(source, name, cold=True)
        normalize = lambda state: replace(state, items=sorted(state.items, key=lambda item: item.guid))
        self.assertEqual(normalize(mall.store.state), normalize(previous.store.state))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assert_progress_unchanged(mall.store.state)
        return mall, gifts

    def test_complete_cached_registration_keeps_original_cooldowns_and_seven_local_keys(self):
        rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        self.assertEqual(offline_gift_probability.COUNTER_KEYS, REGISTRY)
        self.assertEqual(offline_gift_probability.ENABLED, frozenset(REGISTRY))
        for source, (pool_id, cooldown) in SOURCES.items():
            with self.subTest(source=source):
                self.assertFalse(str(source) in self.rules['unsupported'], f'{source} 仍为pending')
                self.assertTrue(str(source) in self.rules['items'], f'{source} 尚未注册完整cached规则')
                row = self.rules['items'][str(source)]
                self.assertEqual((row['mode'], row['batch_max'], row['cooldown_ms'], row['binding']),
                                 ('native_cached_random', 1, cooldown, 2))
                self.assertNotIn('progress_key', row)
                self.assertNotIn('pity_rules', row)
                self.assertEqual(row['script'], rows[str(source)]['other_effect'])
                pool, = row['cached_pools']
                self.assertEqual(pool['pool_id'], pool_id)
                group, = pool['groups']
                self.assertEqual(group['probability'], dict(numerator=1, denominator=1))
                self.assertEqual(group['rounds'], 1)
                self.assertTrue(group['choices'])

    def test_hot_exact_receipt_after_source_exhaustion_has_no_side_effects(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'hot-{source}')
                self.assert_idle_replay(mall, gifts, exact, packets, byte_identical=True)

    def test_cold_exact_receipt_preserves_item_protocol_binding_count_and_progress(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'cold-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, last=True, flags=1)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle_replay(loaded, retry, exact, packets, byte_identical=False)

    def test_exact_receipt_with_source_remaining_bypasses_but_does_not_reset_cooldown(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'remaining-{source}', count=2)
                self.assert_idle_replay(mall, gifts, exact, packets, byte_identical=True)
                before = copy.deepcopy(mall.store.state)
                saved = mall.store.path.read_bytes()
                next_click = request(tick=42, indices=(), amounts=(), callback=CALLBACK)
                result = gifts.handle_request(0x3e80, next_click)
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in result], [0x3e81])
                self.assertEqual(result[0][12:], struct.pack('>BiIi', 3, -120008, source, CALLBACK))
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                gifts.randbelow.assert_not_called()

    def test_batch_zero_normalizes_to_one_for_hot_and_cold_exact_used_receipts(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'zero-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, batch=0)
                self.assert_idle_replay(mall, gifts, exact, packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle_replay(loaded, retry, exact, packets, byte_identical=False)

    def test_batch_above_one_rejects_without_source_receipt_or_counter_changes(self):
        for source in SOURCES:
            for batch in (2, 65535):
                with self.subTest(source=source, batch=batch):
                    mall, gifts = self.attach(source, f'batch-{source}-{batch}', count=2)
                    state = copy.deepcopy(mall.store.state)
                    bag = copy.deepcopy(mall.items.bag.items)
                    saved = mall.store.path.read_bytes()
                    mtime = mall.store.path.stat().st_mtime_ns
                    gifts.randbelow = Mock(side_effect=AssertionError('超批量请求不得抽取'))
                    packets = gifts.handle_request(0x3e80, request(batch=batch, indices=(), amounts=(), callback=CALLBACK))
                    self.assertEqual(len(packets), 1)
                    self.assertEqual(packets[0][12:], struct.pack('>BiIi', 3, -120008, source, CALLBACK))
                    self.assertEqual(mall.store.state, state)
                    self.assertEqual(mall.items.bag.items, bag)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
                    gifts.randbelow.assert_not_called()
                    self.assert_progress_unchanged(mall.store.state)


if __name__ == '__main__':
    unittest.main()
