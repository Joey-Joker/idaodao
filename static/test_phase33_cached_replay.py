"""Phase33神兵福袋回执重放、9968独立六分支与失败后同请求重抽。"""
import copy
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
from static import test_phase32_cached_replay as phase32
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase33-cached-replay'
CALLBACK = 317
SOURCES = {
    2490712: (9925, 5808, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 9),
    2490868: (9963, 375, (13,) * 15 + (10,) * 15 + (5,) * 6),
    2490871: (9968, 585, (35,) * 15 + (12,) * 3 + (8,) * 3),
}
STANDARD_IDS = tuple(1080000 + group * 100 + item
                     for group in (*range(1, 10), 11, 12, 10) for item in (1, 2, 3))
MAIN_9968 = tuple(1080000 + group * 100 + item
                  for group in (6, 7, 8, 9, 11, 12) for item in (1, 2, 3)) + (1801183, 1801184, 1801185)
EXTRA_9968 = (1081501, 1081502, 1081503, 1081601, 1081602, 1081603)


class Phase33CachedReplayTests(unittest.TestCase):
    setUp = phase32.Phase32CachedReplayTests.setUp
    assert_success_wire = phase32.Phase32CachedReplayTests.assert_success_wire
    assert_rejected = phase32.Phase32CachedReplayTests.assert_rejected
    assert_idle = phase32.Phase32CachedReplayTests.assert_idle
    cold_read = phase32.Phase32CachedReplayTests.cold_read
    assert_committed_result = phase32.Phase32CachedReplayTests.assert_committed_result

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

    def draw_fixture(self, source, *, main_index=0, extra_index=None):
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        pool_id, total, weights = SOURCES[source]
        self.assertEqual(pool['pool_id'], pool_id)
        base = pool['groups'][0]
        self.assertEqual((base['probability'], base['rounds'], base['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in base['choices']), weights)
        templates = MAIN_9968 if source == 2490871 else STANDARD_IDS
        self.assertEqual([choice['grants'] for choice in base['choices']],
                         [[dict(template_id=tid, count=1, bound=True,
                                binding=2 if tid in (1801183, 1801184, 1801185) else 0)]
                          for tid in templates])
        tickets = [sum(weights[:main_index + 1]) - 1]
        calls = [call(total)]
        grants = [*rule['grants'], *base['choices'][main_index]['grants']]
        if source == 2490871:
            self.assertEqual(len(pool['groups']), 2)
            independent = pool['groups'][1]
            self.assertEqual((independent['probability'], independent['rounds'], independent['total_weight']),
                             (dict(numerator=5368709, denominator=268435456), 1, 12))
            self.assertEqual([(choice['weight'], choice['grants']) for choice in independent['choices']],
                             [(2, [dict(template_id=tid, count=1, bound=True, binding=0)])
                              for tid in EXTRA_9968])
            # 阈值前一格命中，恰好阈值未中；六分支必须另取randbelow(12)。
            tickets.append(5368709 if extra_index is None else 5368708)
            calls.append(call(268435456))
            if extra_index is not None:
                tickets.append(extra_index * 2 + 1)
                calls.append(call(12))
                grants.extend(independent['choices'][extra_index]['grants'])
        else:
            self.assertEqual(len(pool['groups']), 1)
        return Mock(side_effect=tickets), calls, grants

    def open_once(self, source, name, *, main_index=0, extra_index=None, count=1, flags=0):
        mall, gifts = self.attach(source, name, count=count, flags=flags)
        gifts.randbelow, calls, grants = self.draw_fixture(source, main_index=main_index, extra_index=extra_index)
        exact = request(tick=41, indices=(), amounts=(), callback=CALLBACK)
        packets = gifts.handle_request(0x3e80, exact)
        self.assertEqual(gifts.randbelow.call_args_list, calls)
        self.assert_committed_result(mall, gifts, source, exact, packets, grants,
                                     remaining=count - 1, flags=flags)
        return mall, gifts, exact, packets

    def test_three_sources_hot_and_cold_replay_do_not_draw_consume_deliver_or_write_again(self):
        for source, (_, _, weights) in SOURCES.items():
            with self.subTest(source=source):
                name = f'hot-cold-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, main_index=len(weights) - 1, flags=1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_9968_six_independent_branches_and_miss_are_durable_and_never_rerolled(self):
        for extra_index in (None, *range(6)):
            with self.subTest(extra_index=extra_index):
                name = f'9968-extra-{extra_index}'
                main_index = 18 if extra_index is None else 18 + extra_index % 3
                mall, gifts, exact, packets = self.open_once(2490871, name, main_index=main_index,
                                                             extra_index=extra_index)
                self.assert_idle(mall, gifts, 2490871, exact, packets, byte_identical=True)
                loaded, retry = self.cold_read(2490871, name, mall)
                actual = {item.template_id: item.count for item in loaded.store.state.items
                          if item.template_id in EXTRA_9968}
                self.assertEqual(actual, {} if extra_index is None else {EXTRA_9968[extra_index]: 1})
                self.assertEqual(sum(item.count for item in loaded.store.state.items
                                     if item.template_id == MAIN_9968[main_index]), 1)
                self.assert_idle(loaded, retry, 2490871, exact, packets)

    def test_same_tick_conflicting_body_cannot_bypass_validation_using_an_old_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}', count=2)
                conflict = request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1)
                self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False,
                                 callback=CALLBACK + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_stale_receipt_save_identity_rejects_then_same_packet_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name,
                                                             extra_index=5 if source == 2490871 else None)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def conflict_then_retry(self, source, name, *, failed_main=0, retry_main=None,
                            failed_extra=None, retry_extra=None):
        mall, gifts = self.attach(source, name)
        exact = request(tick=71, indices=(), amounts=(), callback=CALLBACK)
        before = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        opened = sum(event == 'gift_opened' for event, _ in self.events)
        gifts.randbelow, failed_calls, _ = self.draw_fixture(source, main_index=failed_main, extra_index=failed_extra)
        current_save_check = mall.store.assert_current_save
        competing = []

        def competing_commit():
            # 真实保存无关钱包变更，使礼包草稿在最终身份检查处失败；不模拟IO失败。
            proposed = copy.deepcopy(mall.store.state)
            proposed.wallets['points'] += 1
            mall.store._commit(proposed)
            competing.append((copy.deepcopy(mall.store.state), mall.store.path.read_bytes(),
                              mall.store.path.stat().st_mtime_ns))
            current_save_check()

        with patch.object(mall.store, 'assert_current_save', side_effect=competing_commit) as check:
            failed = gifts.handle_request(0x3e80, exact)
        check.assert_called_once_with()
        self.assert_rejected(failed, source)
        self.assertEqual(gifts.randbelow.call_args_list, failed_calls)
        self.assertEqual(len(competing), 1)
        expected, saved, mtime = competing[0]
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.state.items, before.items)
        self.assertEqual(mall.store.state.next_guid, before.next_guid)
        self.assertEqual(mall.store.state.receipts, before.receipts)
        self.assertEqual(mall.store.state.gift_ready_at, before.gift_ready_at)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)
        self.assertEqual(self.events[-1][0], 'gift_use_rejected')
        self.assertEqual(self.events[-1][1]['reason'], '礼包使用期间角色存档已更新。')
        self.assertIsNone(gifts.replay_request(exact))
        if retry_main is None:
            retry_main = len(SOURCES[source][2]) - 1
        gifts.randbelow, retry_calls, grants = self.draw_fixture(source, main_index=retry_main, extra_index=retry_extra)
        packets = gifts.handle_request(0x3e80, exact)
        self.assertEqual(gifts.randbelow.call_args_list, retry_calls)
        self.assert_committed_result(mall, gifts, source, exact, packets, grants)
        self.assertEqual(mall.store.state.wallets, expected.wallets)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
        self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
        loaded, retry = self.cold_read(source, name, mall)
        self.assert_idle(loaded, retry, source, exact, packets)

    def test_three_sources_failed_commit_retains_source_then_same_request_redraws_once(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.conflict_then_retry(source, f'retry-{source}', retry_extra=0 if source == 2490871 else None)

    def test_9968_failed_main_and_extra_rewards_are_discarded_before_retry_miss_or_different_hit(self):
        for retry_extra in (None, 5):
            with self.subTest(retry_extra=retry_extra):
                self.conflict_then_retry(2490871, f'retry-9968-hit-{retry_extra}',
                                         failed_main=18, failed_extra=0, retry_main=20, retry_extra=retry_extra)


if __name__ == '__main__':
    unittest.main()
