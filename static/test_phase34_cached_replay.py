"""Phase34六源缓存抽取的真实回执重放、冲突拒绝和失败后同请求重试。"""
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
from static import test_phase33_cached_replay as phase33
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase34-cached-replay'
CALLBACK = 317
PURPLE_IDS = tuple(1080000 + group * 100 + item for group in (6, 7, 8, 9, 11) for item in (1, 2, 3))
BLUE_IDS = tuple(1080000 + group * 100 + item for group in range(1, 6) for item in (1, 2, 3))
SOURCES = {
    1001450: (9951, 6, (2,) * 3, (1081301, 1081302, 1081303), 0),
    2490509: (9894, 6, (2,) * 3, (1410012, 1410013, 1410014), 2),
    2490395: (9886, 780, (100,) * 6 + (25,) * 6 + (10,) * 3, PURPLE_IDS, 0),
    2490560: (9901, 1689, (160,) * 6 + (85,) * 6 + (73,) * 3, PURPLE_IDS, 0),
    2490396: (9887, 6750, (450,) * 15, BLUE_IDS, 0),
    2490561: (9902, 6750, (450,) * 15, BLUE_IDS, 0),
}


class Phase34CachedReplayTests(unittest.TestCase):
    setUp = phase33.Phase33CachedReplayTests.setUp
    assert_success_wire = phase33.Phase33CachedReplayTests.assert_success_wire
    assert_rejected = phase33.Phase33CachedReplayTests.assert_rejected
    assert_idle = phase33.Phase33CachedReplayTests.assert_idle
    cold_read = phase33.Phase33CachedReplayTests.cold_read
    assert_committed_result = phase33.Phase33CachedReplayTests.assert_committed_result
    open_once = phase33.Phase33CachedReplayTests.open_once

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
        self.assertEqual(rule['script'], f'LuaActorUseRandomBox({SOURCES[source][0]})')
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
        self.assertIsNone(extra_index, '本轮六源均为单组，不能添加独立概率门')
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        group, = pool['groups']
        pool_id, total, weights, templates, binding = SOURCES[source]
        self.assertEqual(pool['pool_id'], pool_id)
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in group['choices']), weights)
        self.assertEqual([choice['grants'] for choice in group['choices']],
                         [[dict(template_id=tid, count=1, bound=True, binding=binding)] for tid in templates])
        self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
        ticket = sum(weights[:main_index + 1]) - 1
        return (Mock(side_effect=[ticket]), [call(total)], group['choices'][main_index]['grants'])

    def test_six_sources_hot_exact_replay_after_source_exhaustion_has_no_side_effects(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'hot-{source}')
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_six_sources_cold_replay_preserves_last_reward_binding_count_and_receipt(self):
        for source, (_, _, weights, _, _) in SOURCES.items():
            with self.subTest(source=source):
                name = f'cold-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, main_index=len(weights) - 1, flags=1)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_receipt_with_source_remaining_neither_consumes_again_nor_resets_cooldown(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'remaining-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, count=2)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, exact, packets)
                new_click = request(tick=42, indices=(), amounts=(), callback=CALLBACK)
                self.assert_idle(loaded, retry, source, new_click, None, rejected=True, direct=False)
                self.assertEqual(self.events[-1][1]['reason'], 'item_cooldown')
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_same_tick_conflicting_body_cannot_reuse_an_existing_success_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}', count=2)
                conflict = request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1)
                self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False,
                                 callback=CALLBACK + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_stale_receipt_save_identity_rejects_until_same_packet_cold_reload(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_failed_commit_same_packet_redraws_once_and_only_retry_reward_persists(self):
        for source, (_, _, weights, _, _) in SOURCES.items():
            with self.subTest(source=source):
                # 显式给本轮末索引，复用helper不会读取Phase33的旧SOURCES。
                phase33.Phase33CachedReplayTests.conflict_then_retry(
                    self, source, f'retry-{source}', failed_main=0, retry_main=len(weights) - 1)


if __name__ == '__main__':
    unittest.main()
