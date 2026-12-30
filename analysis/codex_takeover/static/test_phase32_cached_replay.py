"""Phase32神兵福袋回执重放与提交冲突；仅复用旧夹具方法，不继承旧测试类。"""
from collections import Counter
import copy
import json
from pathlib import Path
import sys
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
from static import test_phase31_cached_replay as phase31
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase32-cached-replay'
CALLBACK = 317
SOURCES = {
    2490554: (9900, 8439, (450,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490592: (9906, 5634, (263,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490615: (9912, 5637, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 6),
}
BONUS = 1082001


class Phase32CachedReplayTests(unittest.TestCase):
    setUp = phase31.Phase31CachedReplayTests.setUp
    assert_success_wire = phase31.Phase31CachedReplayTests.assert_success_wire
    assert_rejected = phase31.Phase31CachedReplayTests.assert_rejected
    open_once = phase31.Phase31CachedReplayTests.open_once
    assert_idle = phase31.Phase31CachedReplayTests.assert_idle
    cold_read = phase31.Phase31CachedReplayTests.cold_read
    conflict_then_retry = phase31.Phase31CachedReplayTests.conflict_then_retry

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertTrue(str(source) in self.rules['items'], f'{source}尚未接入最终目录')
        self.assertFalse(str(source) in self.rules['unsupported'], f'{source}仍在pending目录')
        rule = self.rules['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 1, 0, 1, 200, 2))
        self.assertEqual(rule['cached_pools'][0]['pool_id'], SOURCES[source][0])
        self.assertNotIn('progress_key', rule)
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
            mall.store._commit(copy.deepcopy(mall.store.state))
        return mall, gifts

    def draw_fixture(self, source, *, last=False, bonus=False):
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        pool_id, total, weights = SOURCES[source]
        self.assertEqual(pool['pool_id'], pool_id)
        base = pool['groups'][0]
        self.assertEqual((base['probability'], base['rounds'], base['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in base['choices']), weights)
        if source == 2490615:
            self.assertEqual([choice['grants'][0]['template_id'] for choice in base['choices'][-3:]],
                             [1081201, 1081202, 1081203])
        choice = base['choices'][-1 if last else 0]
        terminal = 1081203 if source == 2490615 else 1081103
        self.assertEqual(choice['grants'],
                         [dict(template_id=terminal if last else 1080101,
                               count=1, bound=True, binding=0)])
        tickets = [total - 1 if last else 0]
        calls = [call(total)]
        grants = [*rule['grants'], *choice['grants']]
        if source == 2490554:
            self.assertEqual(len(pool['groups']), 2)
            independent = pool['groups'][1]
            self.assertEqual((independent['probability'], independent['rounds'], independent['total_weight']),
                             (dict(numerator=13421773, denominator=134217728), 1, 1))
            extra, = independent['choices']
            self.assertEqual((extra['weight'], extra['grants']),
                             (1, [dict(template_id=BONUS, count=50, bound=True, binding=0)]))
            # 原float分数阈值前一格命中，恰好阈值未中；命中才再消费组内ticket。
            tickets.append(13421772 if bonus else 13421773)
            calls.append(call(134217728))
            if bonus:
                tickets.append(0)
                calls.append(call(1))
                grants.extend(extra['grants'])
        else:
            self.assertEqual(len(pool['groups']), 1)
        return Mock(side_effect=tickets), calls, grants

    def assert_committed_result(self, mall, gifts, source, exact, packets, grants, *, remaining=0, flags=0):
        self.assert_success_wire(packets, mall, source)
        expected = Counter()
        for grant in grants:
            self.assertIs(grant['bound'], True)
            expected[grant['template_id'], 1] += grant['count']
        if remaining:
            expected[source, flags] += remaining
        actual = Counter()
        for item in mall.store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, expected)
        token = gifts._request_token(exact)
        self.assertEqual(set(mall.store.state.receipts), {token})
        lines = mall.store._receipt_lines(mall.store.state.receipts[token])
        self.assertEqual([(line['template_id'], line['pack_count'], line['quantity'], line['flags'])
                          for line in lines],
                         [(grant['template_id'], grant['count'], 1, 1) for grant in grants])
        self.assertEqual([line['product_id'] for line in lines],
                         [f'use.{source}.1.{i}' for i in range(len(grants))])
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], mall.store.state.receipts)
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count'])
                                 for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count)
                                 for item in mall.store.state.items))
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})
        self.assertAlmostEqual(gifts.ready_at[source], self.now + .2)

    def test_three_sources_hot_receipt_replay_has_no_random_inventory_or_save_effects(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'hot-{source}')
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_cold_replay_preserves_9900_bonus_hit_miss_and_9912_terminal_1081203(self):
        for source in SOURCES:
            for bonus in ((False, True) if source == 2490554 else (False,)):
                with self.subTest(source=source, independent_hit=bonus):
                    name = f'cold-{source}-{bonus}'
                    mall, gifts, exact, packets = self.open_once(source, name, last=True, bonus=bonus, flags=1)
                    self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                    loaded, retry = self.cold_read(source, name, mall)
                    self.assertEqual(sum(item.count for item in loaded.store.state.items
                                         if item.template_id == BONUS), 50 if bonus else 0)
                    if source == 2490615:
                        self.assertEqual(sum(item.count for item in loaded.store.state.items
                                             if item.template_id == 1081203), 1)
                    self.assert_idle(loaded, retry, source, exact, packets)

    def test_same_tick_conflicting_body_rejects_without_reusing_the_original_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}', count=2)
                conflict = request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1)
                self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False,
                                 callback=CALLBACK + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_receipt_save_identity_conflict_rejects_then_same_packet_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, bonus=source == 2490554)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_same_packet_after_commit_conflict_redraws_once_then_hot_and_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.conflict_then_retry(source, f'retry-{source}', retry_bonus=source == 2490554)

    def test_failed_9900_bonus_hit_can_retry_as_miss_without_pinning_the_discarded_award(self):
        self.conflict_then_retry(2490554, 'retry-9900-hit-to-miss', failed_bonus=True, retry_bonus=False)


if __name__ == '__main__':
    unittest.main()
