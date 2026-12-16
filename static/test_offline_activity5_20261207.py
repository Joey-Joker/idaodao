"""活动5整批入口；只使用临时档，由父席统一运行，不代表自然NPC验收。"""
from copy import copy, deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gift_offline_activity_rules as activity
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseError, PurchaseStore

ACTOR = 281475032260659
TARGET = (2 << 48) | 947


def request(*, tick=1, batch=1, target=None, target_type=None):
    kind = (0 if target is None else 1) if target_type is None else target_type
    size = {0: 4, 1: 8, 2: 16, 3: 8, 4: 4}[kind]
    body = (struct.pack('>BBHB', 3, 2, 7, kind) + (target or 0).to_bytes(size, 'big')
            + struct.pack('>HHHi', batch, 0, 0, 77))
    return struct.pack('>IIIIQI', 28 + len(body), 0x3E80, 0, tick, ACTOR, 0x3E80) + body


def result(packets):
    ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3E81)
    return struct.unpack_from('>i', ack, 13)[0]


class ActivityGiftBatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = {'items': {}, 'unsupported': {str(key): {} for key in activity.SOURCE_IDS}}
        activity.apply_rules(cls.catalog)
        cls.mall_catalog = MallCatalog()

    def setUp(self):
        temporary = TemporaryDirectory(prefix='offline_activity5_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.wall, self.mono = [1796601600.0], [100.0]
        self.events = []

    def connect(self, source_id, *, label='', count=2, flags=0, full=False):
        rule = self.catalog['items'][str(source_id)]
        catalog = copy(self.mall_catalog)
        required = {*activity.SOURCE_IDS, 2002018, *(grant['template_id'] for grant in rule['grants'])}
        catalog.policies = {tid: self.mall_catalog.policies[tid] for tid in required}
        deadline = int(self.wall[0]) + 7200 if source_id != 2470021 else 0
        items = [NormalItem(source_id, 5, count, 7, flags=flags, expire_time=deadline)]
        if full:
            items.extend(NormalItem(2002018, 100 + pos, 9999, pos) for pos in range(32) if pos != 7)
        bag = NS(items={(item.container, item.position): item for item in items},
                 effect_handler=NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: self.mono[0]))
        owner = NS(actor=ACTOR, save_path=self.root / f'{source_id}-{flags}-{label}.json',
                   bag=bag, transfers=NS(stack_limits={}))
        emit = lambda name, **fields: self.events.append((name, fields))
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kwargs:
                   PurchaseStore(*args, wall_clock=lambda: self.wall[0], **kwargs)):
            mall = Mall(owner, 'offline-activity5', emit, catalog=catalog)
        role = dict(actor_id=ACTOR, career=5, level=30, model=bytes(4).hex())
        gifts = Gifts(mall, role, 'offline-activity5', emit, catalog=self.catalog, clock=lambda: self.mono[0])
        # 仅提供原目标校验器的隔离契约；不伪称世界中已有醉三千出生点。
        point = dict(template_id=2400947)
        npcs = NS(interaction_point=lambda actor: point if actor == TARGET else None)
        context = NS(scene_ready=True, active=(None, None, mall), npcs=npcs)
        gifts.region_context = context
        return mall, gifts, context

    def raw(self, source_id, **kwargs):
        return request(target=TARGET if source_id == 2470021 else None, **kwargs)

    def reject_unchanged(self, mall, gifts, raw):
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0, self.events[-3:])
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_frozen_five_scripts_rewards_bindings_condition_and_one_runtime_hook(self):
        data = activity.resources()
        self.assertEqual(set(self.catalog['items']), set(data['items']))
        self.assertFalse(self.catalog['unsupported'])
        for source_id in activity.SOURCE_IDS:
            with self.subTest(source_id=source_id):
                row = self.catalog['items'][str(source_id)]
                original = data['items'][str(source_id)]
                self.assertEqual(row['script'], original['other_effect'])
                self.assertEqual((row['min_level'], row['max_level'], row['cooldown_ms'], row['batch_max']),
                                 (original['min_level'], original['max_level'], original['cooldown'], 1))
                grant, = row['grants']
                self.assertEqual((grant['bound'], grant['binding']), (True, 2))
        wine = self.catalog['items']['2470021']
        self.assertEqual(wine['npc_gift_target'], 2400947)
        self.assertEqual(wine['condition'], data['items']['2470021']['condition'])
        source = (ROOT / 'native_gifts.py').read_text(encoding='utf-8-sig')
        self.assertIn('record_activity_gift(proposed,row,request,self.region_context)', source)

    def test_parent_public_registration_and_original_date_policy(self):
        from gift_catalog import load_catalog
        from native_item_lifetime import initial_fields, rules
        public = load_catalog()
        for key, row in self.catalog['items'].items():
            self.assertEqual(public['items'][key], row, key)
            self.assertNotIn(key, public['unsupported'])
        for key, lifetime in activity.date_lifetimes().items():
            self.assertEqual(rules()[key], lifetime, key)
            self.assertEqual(initial_fields(int(key), self.wall[0]), (0, 0), key)

    def test_five_atomic_reward_counter_once_hot_cold_replay_and_original_lifetimes(self):
        for source_id in activity.SOURCE_IDS:
            for flags in (0, 1):
                with self.subTest(source_id=source_id, flags=flags):
                    label = 'atomic'
                    mall, gifts, context = self.connect(source_id, flags=flags, label=label)
                    mall.persist()
                    raw = self.raw(source_id)
                    rule = self.catalog['items'][str(source_id)]
                    before = deepcopy(mall.store.state)
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0, self.events[-3:])
                    stat = rule['offline_activity_stat']
                    self.assertEqual(activity.activity_value(mall.store.state, stat['activity_id']), stat['amount'])
                    grant, = rule['grants']
                    reward = [item for item in mall.store.state.items if item.template_id == grant['template_id']]
                    self.assertEqual(sum(item.count for item in reward), grant['count'])
                    self.assertTrue(all(item.flags == 1 for item in reward))
                    source, = [item for item in mall.store.state.items if item.template_id == source_id]
                    self.assertEqual((source.count, source.expire_time), (1, before.items[0].expire_time))
                    self.assertEqual(mall.store.state.wallets, before.wallets)
                    self.assertEqual(len(mall.store.state.receipts), len(before.receipts) + 1)
                    saved, state = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                    context.scene_ready = False
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (state, saved))
                    cold, handler, _ = self.connect(source_id, flags=flags, label=label)
                    expected_cold = deepcopy(state)
                    expected_cold.items.sort(key=lambda item: item.position)
                    self.assertEqual(cold.store.state, expected_cold)
                    self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                    self.assertEqual((cold.store.state, cold.store.path.read_bytes()), (expected_cold, saved))

    def test_five_real_replace_failure_rolls_back_counter_goods_source_receipt_then_retries(self):
        for source_id in activity.SOURCE_IDS:
            with self.subTest(source_id=source_id):
                mall, gifts, _ = self.connect(source_id)
                mall.persist()
                with patch('native_purchase_store.os.replace', side_effect=OSError('activity5 isolated disk failure')) as failed:
                    self.reject_unchanged(mall, gifts, self.raw(source_id))
                self.assertTrue(failed.called)
                self.assertEqual(result(gifts.handle_request(0x3E80, self.raw(source_id))), 0)

    def test_five_overflow_and_full_bag_keep_source_counter_and_disk(self):
        for source_id in activity.SOURCE_IDS:
            with self.subTest(source_id=source_id):
                mall, gifts, _ = self.connect(source_id)
                stat = self.catalog['items'][str(source_id)]['offline_activity_stat']
                proposed = deepcopy(mall.store.state)
                proposed.identity['activities'][activity.COUNTER_SECTION] = {f"{stat['activity_id']}:0": activity.MAX_COUNTER}
                mall.store._commit(proposed)
                mall._restore()
                self.reject_unchanged(mall, gifts, self.raw(source_id))
                full, handler, _ = self.connect(source_id, label='full', full=True)
                full.persist()
                self.reject_unchanged(full, handler, self.raw(source_id))

    def test_five_expiry_level_batch_and_foreign_target_preserved(self):
        for source_id in activity.SOURCE_IDS:
            with self.subTest(source_id=source_id):
                mall, gifts, _ = self.connect(source_id)
                mall.persist()
                self.reject_unchanged(mall, gifts, self.raw(source_id, batch=2))
                gifts.role['level'] = 29
                self.reject_unchanged(mall, gifts, self.raw(source_id))
                gifts.role['level'] = 30
                proposed = deepcopy(mall.store.state)
                proposed.items = [replace(proposed.items[0], expire_time=int(self.wall[0]))]
                mall.store._commit(proposed)
                mall._restore()
                self.reject_unchanged(mall, gifts, self.raw(source_id))
        for source_id in activity.SOURCE_IDS[:-1]:
            mall, gifts, _ = self.connect(source_id, label='foreign-target')
            mall.persist()
            self.reject_unchanged(mall, gifts, request(target=TARGET))

    def test_wine_wrong_npc_target_missing_scene_death_travel_and_commit_recheck(self):
        mall, gifts, context = self.connect(2470021)
        mall.persist()
        for kind, target in ((0, 0), (1, 0), (1, ACTOR), (1, TARGET + 1), (2, 0), (3, TARGET), (4, 0)):
            self.reject_unchanged(mall, gifts, request(target=target, target_type=kind))
        raw = self.raw(2470021)
        context.scene_ready = False
        self.reject_unchanged(mall, gifts, raw)
        context.scene_ready = True
        context.npcs.interaction_point = lambda actor: dict(template_id=2400948)
        self.reject_unchanged(mall, gifts, raw)
        context.npcs.interaction_point = lambda actor: dict(template_id=2400947) if actor == TARGET else None
        gifts.region_context = None
        self.reject_unchanged(mall, gifts, raw)
        gifts.region_context = context
        health = mall.store.state.powers[0]
        mall.store.state.powers[0] = (0, health[1])
        self.reject_unchanged(mall, gifts, raw)
        mall.store.state.powers[0] = health
        pending = mall.store.state.travel['pending']
        mall.store.state.travel['pending'] = {'isolated_transition': True}
        self.reject_unchanged(mall, gifts, raw)
        mall.store.state.travel['pending'] = pending
        # 先验通过、锁内目标消失：整笔失败，不能只把物品发出。
        calls = []
        def disappearing_target(actor):
            calls.append(actor)
            return dict(template_id=2400947) if len(calls) == 1 else None
        context.npcs.interaction_point = disappearing_target
        self.reject_unchanged(mall, gifts, raw)
        self.assertEqual(len(calls), 2)

    def test_shared_activity_slot_cross_source_accumulation_and_reader_validation(self):
        mall, _, _ = self.connect(2410238)
        proposed = deepcopy(mall.store.state)
        proposed.items = [NormalItem(tid, 100 + pos, 1, pos, expire_time=int(self.wall[0]) + 7200)
                          for pos, tid in enumerate(activity.SOURCE_IDS[:-1])]
        for tid in activity.SOURCE_IDS[:-1]:
            activity.record(proposed, self.catalog['items'][str(tid)], {}, None)
        self.assertEqual(activity.activity_value(proposed, 1278), 18)
        self.assertEqual(activity.activity_value(proposed, 1611), 0)
        mall.store._commit(proposed)
        cold, _, _ = self.connect(2410238)
        self.assertEqual(activity.activity_value(cold.store.state, 1278), 18)
        with self.assertRaises(ValueError):
            activity.activity_value(cold.store.state, 1337)
        for invalid in ({'1278:0': True}, {'1278:0': -1}, {'1611:0': activity.MAX_COUNTER + 1}, {'1337:0': 1}):
            with self.assertRaises(PurchaseError):
                activity.validate_counters(invalid)


if __name__ == '__main__':
    unittest.main()
