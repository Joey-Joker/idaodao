"""石母本地进度的持久化、原生快照隔离及真实使用边界。"""
import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gift_pity_rules
from offline_gift_probability import COUNTER_KEYS, ENABLED, LIMIT, MODE
from native_purchase_store import PurchaseError, PurchaseStore


ACTOR = 281475032260659
STONE_KEYS = {19231: '65003', 19232: '65004', 19724: '65005'}
TARGETS = {19231: 19301, 19232: 19302, 19724: 19303}
LOCAL_KEYS = tuple(str(key) for key in range(65000, 65007))
NATIVE_KEYS = (*range(11398, 11404), *range(11406, 11412))
OLD_RECORDS = {'65000': [2, 11], '65001': [9, 12], '65002': [19, 65535],
               '65006': [6, 4], '10635': [17, 1]}


def snapshot_rows(test, progress):
    packet = gift_pity_rules.snapshot(progress)
    test.assertEqual(int.from_bytes(packet[4:8], 'big'), gift_pity_rules.SNAPSHOT)
    kind, count = struct.unpack_from('>ii', packet, 12)
    test.assertEqual(kind, gift_pity_rules.PITY_TYPE)
    test.assertEqual(len(packet), 20 + 6 * count)
    return list(struct.iter_unpack('>HHH', packet[20:]))


class TemporaryStateCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def store(self, path=None, policies=None):
        return PurchaseStore(path or self.root / 'state.json', ACTOR,
                             {} if policies is None else policies,
                             wall_clock=lambda: 1795838400., mono_clock=lambda: 100.)


class StoneProgressStateTests(TemporaryStateCase):
    def test_local_keys_are_registered_without_reassigning_old_sources(self):
        expected = {2491252: '65000', 2491253: '65001', 1801419: '65002',
                    **STONE_KEYS, 2491234: '65006'}
        self.assertEqual(MODE, 'offline_progressive_pity')
        self.assertEqual(LIMIT, 20)
        for source, key in expected.items():
            with self.subTest(source=source):
                self.assertIn(source, ENABLED)
                self.assertEqual(COUNTER_KEYS[source], key)
                self.assertEqual(gift_pity_rules.LIMITS[key], 20)
        self.assertEqual(len(set(expected.values())), len(expected))

    def test_all_local_miss_counts_zero_through_nineteen_are_valid(self):
        for misses in range(20):
            for hits in (0, 65535):
                with self.subTest(misses=misses, hits=hits):
                    progress = {key: [misses, hits] for key in LOCAL_KEYS}
                    before = copy.deepcopy(progress)
                    gift_pity_rules.validate(progress)
                    self.assertEqual(progress, before)

    def test_invalid_counter_types_shapes_and_bounds_are_rejected(self):
        invalid = ([-1, 0], [20, 0], [True, 0], [False, 0], [1.0, 0],
                   ['1', 0], [None, 0], [0, -1], [0, 65536], [0, True],
                   [0, 1.0], [0, '1'], [], [0], [0, 0, 0], (0, 0),
                   {'misses': 0, 'hits': 0}, None)
        for key in LOCAL_KEYS:
            for record in invalid:
                with self.subTest(key=key, record=record):
                    with self.assertRaisesRegex(ValueError, 'Invalid gift pity counter'):
                        gift_pity_rules.validate({key: record})

    def test_unknown_key_and_invalid_progress_container_are_rejected(self):
        for progress in ([], None, {'not-a-drop': [0, 0]}, {65003: [0, 0]}):
            with self.subTest(progress=progress):
                with self.assertRaisesRegex(ValueError, 'Invalid gift pity progress'):
                    gift_pity_rules.validate(progress)

    def test_cold_read_preserves_new_keys_and_existing_records(self):
        store = self.store()
        for misses, hits in ((0, 0), (19, 65535)):
            proposed = copy.deepcopy(store.state)
            expected = copy.deepcopy(OLD_RECORDS)
            expected.update({key: [misses, hits] for key in STONE_KEYS.values()})
            proposed.gift_pity = expected
            store._commit(proposed)
            saved = store.path.read_bytes()
            self.assertEqual(json.loads(saved)['gift_pity'], expected)
            restored = self.store(store.path)
            self.assertEqual(restored.state.gift_pity, expected)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertIsNot(restored.state.gift_pity, store.state.gift_pity)

    def test_save_without_gift_pity_remains_compatible(self):
        store = self.store()
        store._commit(copy.deepcopy(store.state))
        saved = store.path.read_bytes()
        self.assertNotIn('gift_pity', json.loads(saved))
        self.assertEqual(self.store(store.path).state.gift_pity, {})
        self.assertEqual(store.path.read_bytes(), saved)

    def test_invalid_local_records_cannot_commit_or_change_saved_state(self):
        store = self.store()
        proposed = copy.deepcopy(store.state)
        proposed.gift_pity = copy.deepcopy(OLD_RECORDS)
        store._commit(proposed)
        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        for key in (*STONE_KEYS.values(), '65006'):
            for record in ([-1, 0], [20, 0], [0, 65536], [True, 0]):
                with self.subTest(key=key, record=record):
                    proposed = copy.deepcopy(store.state)
                    proposed.gift_pity[key] = record
                    with self.assertRaisesRegex(PurchaseError, 'Invalid gift pity counter'):
                        store._commit(proposed)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)

    def test_invalid_on_disk_records_are_rejected_without_rewriting(self):
        store = self.store()
        store._commit(copy.deepcopy(store.state))
        doc = json.loads(store.path.read_bytes())
        for key in (*STONE_KEYS.values(), '65006'):
            for record in ([-1, 0], [20, 0], [0, 65536], [0, True]):
                with self.subTest(key=key, record=record):
                    doc['gift_pity'] = {key: record}
                    invalid = json.dumps(doc).encode('utf-8')
                    store.path.write_bytes(invalid)
                    with self.assertRaisesRegex(PurchaseError, 'Invalid gift pity counter'):
                        self.store(store.path)
                    self.assertEqual(store.path.read_bytes(), invalid)
        doc['gift_pity'] = {'not-a-drop': [0, 0]}
        invalid = json.dumps(doc).encode('utf-8')
        store.path.write_bytes(invalid)
        with self.assertRaisesRegex(PurchaseError, 'Invalid gift pity progress'):
            self.store(store.path)
        self.assertEqual(store.path.read_bytes(), invalid)

    def test_native_snapshot_hides_all_seven_local_keys_without_mutation(self):
        progress = {key: [19, 65535] for key in LOCAL_KEYS}
        progress['10635'] = [17, 1]
        before = copy.deepcopy(progress)
        self.assertEqual(snapshot_rows(self, progress), [(10635, 17, 1)])
        self.assertEqual(progress, before)
        self.assertEqual(snapshot_rows(self, {key: [0, 0] for key in LOCAL_KEYS}), [])

    def test_new_native_gift_keys_persist_and_remain_visible(self):
        progress = {str(key): [0, 0] for key in NATIVE_KEYS}
        progress.update({key: [19, 65535] for key in LOCAL_KEYS})
        gift_pity_rules.validate(progress)
        store = self.store()
        proposed = copy.deepcopy(store.state)
        proposed.gift_pity = copy.deepcopy(progress)
        store._commit(proposed)
        restored = self.store(store.path)
        self.assertEqual(restored.state.gift_pity, progress)
        self.assertEqual(snapshot_rows(self, restored.state.gift_pity),
                         [(key, 0, 0) for key in NATIVE_KEYS])


class StoneNativeUseStateTests(TemporaryStateCase):
    @classmethod
    def setUpClass(cls):
        from gift_catalog import load_catalog
        from native_mall_catalog import MallCatalog
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def attach(self, source, *, level=120, progress=None):
        from native_gifts import Gifts
        from native_items import NormalItem
        from native_mall import Mall
        effect = NS(powers={0: (280, 280), 1: (500, 500)},
                    ready_at={}, clock=lambda: 100.)
        owner = NS(actor=ACTOR, save_path=self.root / f'{source}-{level}.json',
                   bag=NS(items={(2, 7): NormalItem(source, 5, 2, 7, flags=0)},
                          effect_handler=effect), transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=level, model='00000001')
        self.events = []
        emit = lambda event, **details: self.events.append((event, details))

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795838400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, 'phase28-stone-state', emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, 'phase28-stone-state', emit, catalog=self.rules,
                      clock=lambda: 100.)
        proposed = copy.deepcopy(mall.store.state)
        proposed.gift_pity = copy.deepcopy(OLD_RECORDS if progress is None else progress)
        mall.store._commit(proposed)
        return mall, gifts

    def assert_rejected_unchanged(self, mall, gifts, packet, reason):
        from static.test_native_select_gifts import error
        before = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        saved = mall.store.path.read_bytes()
        gifts.randbelow = lambda bound: self.fail('拒绝请求不得进入抽取')
        self.assertLess(error(gifts.handle_request(0x3e80, packet)), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        rejected = [details for event, details in self.events if event == 'gift_use_rejected']
        self.assertEqual(rejected[-1]['reason'], reason)
        self.assertFalse(any(event == 'gift_opened' for event, _ in self.events))

    def test_catalog_preserves_original_single_use_and_level_120(self):
        rows = json.loads((Path(__file__).resolve().parent / 'gifts/item_gift_rows.json').read_bytes())['items']
        for source, key in STONE_KEYS.items():
            with self.subTest(source=source):
                row = self.rules['items'][str(source)]
                original = rows[str(source)]
                self.assertEqual((row['mode'], row['progress_key']), (MODE, key))
                self.assertEqual((row['batch_max'], row['min_level'], row['max_level']), (1, 120, 0))
                self.assertEqual((original['batch_max'], original['min_level'], original['max_level']), (1, 120, 0))
                self.assertEqual(row['script'], original['other_effect'])
                self.assertNotIn(str(source), self.rules['unsupported'])

    def test_batch_above_one_rejected_without_consuming_or_advancing(self):
        from static.test_native_select_gifts import request
        for source in STONE_KEYS:
            for batch in (2, 65535):
                with self.subTest(source=source, batch=batch):
                    mall, gifts = self.attach(source)
                    self.assert_rejected_unchanged(mall, gifts,
                        request(batch=batch, indices=(), amounts=()), 'selection_batch_out_of_bounds')

    def test_level_119_rejected_without_consuming_or_advancing(self):
        from static.test_native_select_gifts import request
        for source in STONE_KEYS:
            with self.subTest(source=source):
                mall, gifts = self.attach(source, level=119)
                self.assert_rejected_unchanged(mall, gifts,
                    request(indices=(), amounts=()), 'level_restricted')

    def test_level_120_miss_then_guarantee_cold_read_keeps_other_records(self):
        from static.test_native_select_gifts import error, request
        for source, key in STONE_KEYS.items():
            with self.subTest(source=source):
                expected = copy.deepcopy(OLD_RECORDS)
                expected.update({'65003': [3, 2], '65004': [11, 5], '65005': [7, 1]})
                expected[key] = [18, 7]
                mall, gifts = self.attach(source, progress=expected)
                gifts.randbelow = lambda bound: bound - 1
                for tick, record, source_count, reward_count in (
                        (1, [19, 7], 1, 1), (2, [0, 8], 0, 6)):
                    result = gifts.handle_request(0x3e80, request(tick=tick, indices=(), amounts=()))
                    self.assertEqual(error(result), 0)
                    expected[key] = record
                    self.assertEqual(mall.store.state.gift_pity, expected)
                    restored = self.store(mall.store.path, self.catalog.policies)
                    self.assertEqual(restored.state.gift_pity, expected)
                    self.assertEqual(sum(item.count for item in restored.state.items
                                         if item.template_id == source), source_count)
                    self.assertEqual(sum(item.count for item in restored.state.items
                                         if item.template_id == TARGETS[source]), reward_count)
                    self.assertEqual(snapshot_rows(self, restored.state.gift_pity), [(10635, 17, 1)])


if __name__ == '__main__':
    unittest.main()
