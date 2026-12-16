"""type5 旧回执下限迁移与原目录 Gifts 提交；全部使用临时角色存档。"""
from copy import deepcopy
from dataclasses import asdict, replace
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_events import observe_request
from achievement_progress import Conditions
from achievement_state import ensure
from native_achievements import Achievements, handle_completion, initial_packets
from native_gifts import Gifts
from native_items import NormalItem, build_update, response
from native_purchase_store import ItemPolicy, Offer, PurchaseStore, State


ACTOR = 73
ITEM, REQUIREMENT = 88080, 1277
GIFT, GIFT_REQUIREMENT, REWARD = 2490518, 1810, 2490401
ROOT = Path(__file__).resolve().parents[1]


def request(mid, body, tick):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, ACTOR, mid) + body


def receipt_line(source, reward, quantity, index=0):
    return dict(asdict(Offer(f'use.{source}.1.{index}', reward, 1, 'points', 0, 1)),
                quantity=quantity)


def achievement_view(packets):
    completed, values, ready = {}, {}, set()
    for raw in packets:
        mid = int.from_bytes(raw[4:8], 'big')
        if mid == 0x1d6b:
            count, = struct.unpack_from('>I', raw, 20)
            completed.update(struct.unpack_from('>II', raw, 24 + 8 * i) for i in range(count))
            offset = 24 + 8 * count
            count, = struct.unpack_from('>i', raw, offset)
            offset += 4 + 12 * count
            count, = struct.unpack_from('>I', raw, offset)
            offset += 4
        elif mid == 0x1d6c:
            count, offset = 1, 12
        elif mid == 0x1d79:
            count, = struct.unpack_from('>i', raw, 12)
            ready.update(struct.unpack_from(f'>{count}I', raw, 16))
            continue
        else:
            continue
        for _ in range(count):
            rid, wide = struct.unpack_from('>Ii', raw, offset)
            values[rid], = struct.unpack_from('>Q' if wide else '>I', raw, offset + 8)
            offset += 16 if wide else 12
    return completed, values, ready


class ItemUseProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original = json.loads((ROOT / 'static/gifts/fixed_gift_catalog.json').read_bytes())
        cls.gift_catalog = {'items': {str(GIFT): original['items'][str(GIFT)]}, 'unsupported': {}}
        cls.requirements = catalog()['requirements']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement_item_use_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'temporary_role.json'
        self.wall, self.mono = 1900000000, 100.0
        self.policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for tid in (ITEM, GIFT, REWARD)}
        self.role = dict(actor_id=ACTOR, name='临时物品使用角色', career=5, level=150, model=bytes(4).hex())
        self.events = []
        self.store = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.wall,
                                   mono_clock=lambda: self.mono)
        self.legacy()

    def legacy(self, *, empty=False, counter=None, receipts=True):
        state = State([NormalItem(ITEM, 123, 5, 8, flags=1),
                       NormalItem(GIFT, 124, 5, 9, flags=1)],
                      {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        if not empty:
            progress = ensure(state)
            progress['login_days'] = 1
            if counter is not None:
                progress['counters'].update({'1277': counter, '1810': counter})
        if receipts:
            state.receipts['gift.legacy.item'] = receipt_line(ITEM, ITEM, 2)
            for i in range(2):
                state.receipts[f'gift.legacy.fixed.{i}'] = {
                    'lines': [receipt_line(GIFT, REWARD, 1)]}
        # 直接序列化旧档，避免夹具提交时就触发待测迁移。
        self.path.write_bytes(self.store._serialize(state))
        self.reload()

    def reload(self):
        self.store = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.wall,
                                   mono_clock=lambda: self.mono)
        bag = SimpleNamespace(items={})

        def restore():
            bag.items = {(item.container, item.position): item for item in self.store.state.items}

        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, items=SimpleNamespace(bag=bag),
                                    _restore=restore,
                                    snapshot_packets=lambda: [build_update(self.store.state.items)],
                                    money=lambda: response(0x6f5, b''))
        restore()
        self.gifts = Gifts(self.mall, self.role, 'item-use-progress', self.emit, catalog=self.gift_catalog)

    def emit(self, event, **data):
        self.events.append((event, data))

    def use_request(self, template=ITEM, quantity=3, tick=1):
        source = next(item for item in self.store.state.items if item.template_id == template)
        body = struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, quantity, 0, 0, tick)
        return request(0x3e80, body, tick)

    def consumption_proposal(self, raw, quantity=3):
        before = self.store.state
        draft = deepcopy(before)
        source = next(item for item in before.items if item.template_id == ITEM)
        draft.items = [replace(item, count=item.count - quantity) if item.guid == source.guid else item
                       for item in draft.items]
        token = self.gifts._request_token(raw)
        draft.receipts[token] = {'lines': [receipt_line(ITEM, ITEM, quantity)]}
        return draft

    def consume(self, quantity=3, tick=1):
        raw = self.use_request(quantity=quantity, tick=tick)
        draft = self.consumption_proposal(raw, quantity)
        with observe_request(self.store, 0x3e80, raw):
            self.store._commit(draft)
        self.mall._restore()
        return raw

    def open_gift(self, raw, *, observed=True):
        if observed:
            with observe_request(self.store, 0x3e80, raw):
                packets = self.gifts.handle_request(0x3e80, raw)
        else:
            packets = self.gifts.handle_request(0x3e80, raw)
        ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
        return packets

    def value(self, rid=REQUIREMENT):
        return Conditions(self.store.state, self.role).value(self.requirements[str(rid)])

    def synchronizer(self):
        attributes = {row['iAchvReqParam1']: 0 for row in self.requirements.values()
                      if row['eAchvReqType'] == 291}
        coordinator = SimpleNamespace(
            active=(None, None, self.mall), role=self.role, scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            profile={'_ratings': {'gongli': 0, 'zhanli': 0}, 'fight': attributes},
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        return Achievements(coordinator, self.emit)

    def test_legacy_empty_partial_low_and_high_projection_is_read_only(self):
        cases = ((True, None, 2), (False, None, 2), (False, 0, 2),
                 (False, 1, 2), (False, 7, 7))
        for empty, counter, expected in cases:
            with self.subTest(empty=empty, counter=counter):
                self.legacy(empty=empty, counter=counter)
                saved, state = self.path.read_bytes(), deepcopy(self.store.state)
                self.assertEqual(self.value(), expected)
                self.assertEqual(self.value(GIFT_REQUIREMENT), expected)
                conditions = Conditions(self.store.state, self.role)
                self.assertEqual(conditions.values()[REQUIREMENT], expected)
                self.assertTrue(conditions.eligible(catalog()['definitions']['26'], self.wall))
                self.assertTrue(conditions.eligible(catalog()['definitions']['2241'], self.wall))
                self.assertIn(REQUIREMENT, conditions.ready(self.wall))
                self.assertEqual(self.store.state, state)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_legacy_2_plus_observed_new_3_preserves_each_condition_floor(self):
        for empty, counter, expected in ((True, None, 5), (False, None, 5), (False, 0, 5),
                                         (False, 1, 5), (False, 7, 10)):
            with self.subTest(empty=empty, counter=counter):
                self.legacy(empty=empty, counter=counter)
                previous = deepcopy(self.store.state)
                self.consume()
                progress = self.store.state.achievements
                self.assertEqual(progress['counters']['1277'], expected)
                self.assertEqual(progress['counters']['1810'], max(2, counter or 0))
                self.assertEqual(progress['completed'], {})
                self.assertEqual(progress['login_days'], 0 if empty else 1)
                self.assertEqual(next(i.count for i in self.store.state.items if i.template_id == ITEM), 2)
                self.assertEqual(previous.receipts['gift.legacy.item']['quantity'], 2)
                self.reload()
                self.assertEqual(self.value(), expected)
                self.assertEqual(self.store.state.achievements['counters']['1277'], expected)

    def test_migration_on_unrelated_save_and_repeated_save_is_idempotent(self):
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.store.state.achievements['counters']['1277'], 2)
        saved = self.path.read_bytes()
        for _ in range(2):
            self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.path.read_bytes(), saved)
        self.consume()
        self.assertEqual(self.store.state.achievements['counters']['1277'], 5)
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.store.state.achievements['counters']['1277'], 5)

    def test_partial_conditions_migrate_independently_of_other_type5_counters(self):
        for high_rid in (REQUIREMENT, GIFT_REQUIREMENT):
            with self.subTest(high_rid=high_rid):
                self.legacy()
                draft = deepcopy(self.store.state)
                draft.achievements['counters'][str(high_rid)] = 9
                self.path.write_bytes(self.store._serialize(draft))
                self.reload()
                if high_rid == GIFT_REQUIREMENT:
                    self.consume()
                    self.assertEqual(self.store.state.achievements['counters']['1277'], 5)
                    self.assertEqual(self.store.state.achievements['counters']['1810'], 9)
                else:
                    self.open_gift(self.use_request(GIFT, 1, 400))
                    self.assertEqual(self.store.state.achievements['counters']['1277'], 9)
                    self.assertEqual(self.store.state.achievements['counters']['1810'], 3)

    def test_multi_reward_lines_count_one_use_receipt_and_ignore_other_tokens(self):
        draft = deepcopy(self.store.state)
        first = receipt_line(ITEM, ITEM, 2)
        first['pack_count'] = 9
        draft.receipts['gift.legacy.item'] = {'lines': [first, receipt_line(ITEM, REWARD, 2, 1)]}
        draft.receipts['shop.not-a-use'] = receipt_line(ITEM, ITEM, 20)
        draft.receipts['gift.not-a-use'] = dict(receipt_line(ITEM, ITEM, 20), product_id='shop.fixture')
        self.path.write_bytes(self.store._serialize(draft))
        self.reload()
        self.assertEqual(self.value(), 2)
        self.consume()
        self.assertEqual(self.store.state.achievements['counters']['1277'], 5)
        self.assertEqual(self.value(), 5)

    def test_failed_consumption_commit_can_retry_same_proposal_once(self):
        for counter, expected in ((0, 5), (7, 10)):
            with self.subTest(counter=counter):
                self.legacy(counter=counter)
                raw = self.use_request()
                draft = self.consumption_proposal(raw)
                proposed_achievements = deepcopy(draft.achievements)
                before, saved = deepcopy(self.store.state), self.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('item-use-write-failed')):
                    with self.assertRaisesRegex(OSError, 'item-use-write-failed'):
                        with observe_request(self.store, 0x3e80, raw):
                            self.store._commit(draft)
                self.assertEqual(self.store.state, before)
                self.assertEqual(draft.achievements, proposed_achievements)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.mall.items.bag.items[(2, 8)].count, 5)
                with observe_request(self.store, 0x3e80, raw):
                    self.store._commit(draft)
                self.assertEqual(self.store.state.achievements['counters']['1277'], expected)
                self.store._commit(deepcopy(self.store.state))
                self.assertEqual(self.store.state.achievements['counters']['1277'], expected)
                self.reload()
                self.assertEqual(self.value(), expected)

    def test_original_gifts_three_commits_replay_and_cold_replay(self):
        for observed in (True, False):
            with self.subTest(observed=observed):
                self.legacy(counter=1)
                opened = len([event for event, _ in self.events if event == 'gift_opened'])
                for index in range(3):
                    self.mono += 1
                    raw = self.use_request(GIFT, 1, 100 + index)
                    self.open_gift(raw, observed=observed)
                    self.assertEqual(self.store.state.achievements['counters']['1810'], 3 + index)
                    self.assertEqual(self.value(GIFT_REQUIREMENT), 3 + index)
                    saved, before = self.path.read_bytes(), deepcopy(self.store.state)
                    with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
                        self.open_gift(raw, observed=observed)
                        commit.assert_not_called()
                    self.assertEqual(self.path.read_bytes(), saved)
                    self.assertEqual(self.store.state, before)
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == REWARD), 3)
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == GIFT), 2)
                self.assertEqual(len([event for event, _ in self.events if event == 'gift_opened']) - opened, 3)
                self.reload()
                self.assertEqual(self.value(GIFT_REQUIREMENT), 5)
                self.assertEqual({i.guid: i for i in self.store.state.items},
                                 {i.guid: i for i in before.items})
                self.assertEqual(self.store.state.achievements, before.achievements)
                self.assertEqual(self.store.state.receipts, before.receipts)
                before = deepcopy(self.store.state)
                self.open_gift(raw, observed=observed)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.store.state, before)

    def test_original_gifts_failed_save_retry_and_replay_are_atomic(self):
        raw = self.use_request(GIFT, 1, 200)
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('gift-write-failed')):
            with observe_request(self.store, 0x3e80, raw):
                io_failed = self.gifts.handle_request(0x3e80, raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.mall.items.bag.items[(2, 9)].count, 5)
        self.assertFalse(any(event == 'gift_opened' for event, _ in self.events))
        self.open_gift(raw)
        self.assertEqual(self.store.state.achievements['counters']['1810'], 3)
        self.assertEqual(self.store.state.achievements['counters']['1277'], 2)
        saved = self.path.read_bytes()
        self.open_gift(raw)
        self.reload()
        self.open_gift(raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(GIFT_REQUIREMENT), 3)
        self.assertEqual(len([event for event, _ in self.events if event == 'gift_opened']), 1)

    def test_initial_and_incremental_sync_match_legacy_and_cold_saved_progress(self):
        saved, before = self.path.read_bytes(), deepcopy(self.store.state)
        _, initial, ready = achievement_view(initial_packets(self.store.state, self.role, now=self.wall))
        self.assertEqual((initial[REQUIREMENT], initial[GIFT_REQUIREMENT]), (2, 2))
        self.assertTrue({REQUIREMENT, GIFT_REQUIREMENT} <= ready)
        sync = self.synchronizer()
        _, values, _ = achievement_view(sync.sync(force=True))
        self.assertEqual(values[REQUIREMENT], 2)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.consume()
        _, values, ready = achievement_view(sync.sync(force=True))
        self.assertEqual(values[REQUIREMENT], 5)
        self.assertNotIn(GIFT_REQUIREMENT, values)
        self.assertNotIn(REQUIREMENT, ready)
        self.assertNotIn(REQUIREMENT, achievement_view(sync.sync(force=True))[1])
        saved = self.path.read_bytes()
        self.reload()
        _, initial, ready = achievement_view(initial_packets(self.store.state, self.role, now=self.wall))
        self.assertEqual(initial[REQUIREMENT], 5)
        self.assertIn(REQUIREMENT, ready)
        _, values, _ = achievement_view(self.synchronizer().sync(force=True))
        self.assertEqual(values[REQUIREMENT], 5)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_first_consumption_updates_original_eligibility_and_ready(self):
        self.legacy(receipts=False)
        sync = self.synchronizer()
        self.assertFalse(Conditions(self.store.state, self.role).eligible(catalog()['definitions']['26'], self.wall))
        _, values, ready = achievement_view(sync.sync(force=True))
        self.assertNotIn(REQUIREMENT, values)
        self.assertNotIn(REQUIREMENT, ready)
        self.consume(1)
        _, values, ready = achievement_view(sync.sync(force=True))
        self.assertEqual(values[REQUIREMENT], 1)
        self.assertIn(REQUIREMENT, ready)
        self.assertTrue(Conditions(self.store.state, self.role).eligible(catalog()['definitions']['26'], self.wall))
        self.assertEqual(self.store.state.achievements['completed'], {})

    def test_original_achievement_can_claim_legacy_uses_once_and_survive_cold_load(self):
        raw = request(0x1d6d, struct.pack('>I', 26), 300)
        packets = handle_completion(self.mall, self.role, self.emit, 0x1d6d, raw)
        ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d6e)
        self.assertEqual(struct.unpack_from('>i', ack, 16)[0], 0)
        self.assertEqual(self.store.state.achievements['completed']['26'], self.wall)
        self.assertEqual(self.store.state.achievements['titles']['4'], self.wall)
        self.assertEqual(self.store.state.achievements['counters']['1277'], 2)
        saved = self.path.read_bytes()
        self.reload()
        handle_completion(self.mall, self.role, self.emit, 0x1d6d, raw)
        completed, values, ready = achievement_view(initial_packets(self.store.state, self.role, now=self.wall))
        self.assertEqual(completed[26], self.wall)
        self.assertEqual(values[REQUIREMENT], 2)
        self.assertNotIn(REQUIREMENT, ready)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
