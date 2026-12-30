"""Phase35七源已持有临时夹具的回执重放、身份冲突与同请求重试。"""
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
from static import test_phase34_cached_replay as phase34
from static import test_phase33_cached_replay as phase33
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase35-cached-replay'
CALLBACK = 317
PURPLE_IDS = tuple(1080000 + group * 100 + item for group in (6, 7, 8, 9, 11, 12) for item in (1, 2, 3))
# pool、最低等级、原冷却、精确脚本、原权重、奖励模板、奖励policy绑定。
SOURCES = {
    88302: (217, 30, 0, 'LuaActorUseRandomBox(217)',
            (1,) * 3, (1080801, 1080802, 1080803), 0),
    1801057: (9953, 1, 200, 'LuaActorUseRandomBox(9953);',
              (1,) * 3, (1081001, 1081002, 1081003), 0),
    1801058: (9954, 1, 200, 'LuaActorUseRandomBox(9954);',
              (1,) * 3, (1081201, 1081202, 1081203), 0),
    2460008: (9952, 1, 200, 'LuaActorUseRandomBox(9952)',
              (10,) * 3, (1081201, 1081202, 1081203), 0),
    2490542: (9895, 1, 200, 'LuaActorUseRandomBox(9895)',
              (10,) * 3, (1081101, 1081102, 1081103), 0),
    2490667: (9919, 1, 200, 'LuaActorUseRandomBox(9919)',
              (100,) * 12 + (50,) * 3 + (25,) * 3, PURPLE_IDS, 0),
    2490757: (9894, 1, 200, 'LuaActorUseRandomBox(9894)',
              (2,) * 3, (1410012, 1410013, 1410014), 2),
}


class Phase35CachedReplayTests(unittest.TestCase):
    setUp = phase34.Phase34CachedReplayTests.setUp
    assert_success_wire = phase34.Phase34CachedReplayTests.assert_success_wire
    assert_rejected = phase34.Phase34CachedReplayTests.assert_rejected
    assert_idle = phase34.Phase34CachedReplayTests.assert_idle
    cold_read = phase34.Phase34CachedReplayTests.cold_read
    open_once = phase34.Phase34CachedReplayTests.open_once

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertTrue(str(source) in self.rules['items'], f'{source}尚未接入最终目录')
        self.assertFalse(str(source) in self.rules['unsupported'], f'{source}仍在pending目录')
        pool_id, minimum, cooldown, script, _, _, _ = SOURCES[source]
        rule = self.rules['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'], rule['script']),
                         ('native_cached_random', minimum, 0, 1, cooldown, 2, script))
        self.assertEqual(rule['cached_pools'][0]['pool_id'], pool_id)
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
        self.assertIsNone(extra_index, '本轮七源均为单组')
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        group, = pool['groups']
        pool_id, _, _, _, weights, templates, binding = SOURCES[source]
        total = sum(weights)
        self.assertEqual(pool['pool_id'], pool_id)
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in group['choices']), weights)
        self.assertEqual([choice['grants'] for choice in group['choices']],
                         [[dict(template_id=tid, count=1, bound=True, binding=binding)] for tid in templates])
        self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
        ticket = sum(weights[:main_index + 1]) - 1
        return Mock(side_effect=[ticket]), [call(total)], group['choices'][main_index]['grants']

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
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count']) for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count) for item in mall.store.state.items))
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})
        if SOURCES[source][2]:
            self.assertAlmostEqual(gifts.ready_at[source], self.now + SOURCES[source][2] / 1000)
        else:
            self.assertNotIn(source, gifts.ready_at)

    def test_seven_sources_hot_exact_replay_after_source_exhaustion_has_no_side_effects(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'hot-{source}')
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_seven_sources_cold_replay_preserves_last_reward_receipt_binding_and_cooldown(self):
        for source, (_, _, _, _, weights, _, _) in SOURCES.items():
            with self.subTest(source=source):
                name = f'cold-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, main_index=len(weights) - 1, flags=1)
                loaded, retry = self.cold_read(source, name, mall)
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

    def test_failed_commit_same_packet_redraws_once_and_persists_only_the_retry_reward(self):
        for source, (_, _, _, _, weights, _, _) in SOURCES.items():
            with self.subTest(source=source):
                # 显式传入本轮末索引，旧helper不读取其Phase33 SOURCES。
                phase33.Phase33CachedReplayTests.conflict_then_retry(
                    self, source, f'retry-{source}', failed_main=0, retry_main=len(weights) - 1)

    def test_remaining_source_obeys_real_cooldown_and_88302_new_tick_opens_again(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'remaining-{source}'
                mall, gifts, first, first_packets = self.open_once(source, name, count=2)
                self.assert_idle(mall, gifts, source, first, first_packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, first, first_packets)
                second = request(tick=42, indices=(), amounts=(), callback=CALLBACK)
                if source != 88302:
                    self.assert_idle(loaded, retry, source, second, None, rejected=True, direct=False)
                    self.assertEqual(self.events[-1][1]['reason'], 'item_cooldown')
                    continue
                old_receipt = copy.deepcopy(loaded.store.state.receipts[retry._request_token(first)])
                opened = sum(event == 'gift_opened' for event, _ in self.events)
                retry.randbelow, calls, _ = self.draw_fixture(source, main_index=2)
                second_packets = retry.handle_request(0x3e80, second)
                self.assertEqual(retry.randbelow.call_args_list, calls)
                self.assert_success_wire(second_packets, loaded, source)
                self.assertEqual(Counter((item.template_id, item.count, item.flags) for item in loaded.store.state.items),
                                 Counter({(1080801, 1, 1): 1, (1080803, 1, 1): 1}))
                self.assertEqual(set(loaded.store.state.receipts),
                                 {retry._request_token(first), retry._request_token(second)})
                self.assertEqual(loaded.store.state.receipts[retry._request_token(first)], old_receipt)
                lines = loaded.store._receipt_lines(loaded.store.state.receipts[retry._request_token(second)])
                self.assertEqual([(line['product_id'], line['template_id'], line['pack_count'],
                                   line['quantity'], line['flags']) for line in lines],
                                 [('use.88302.1.0', 1080803, 1, 1, 1)])
                self.assertNotIn(source, retry.ready_at)
                self.assertEqual(loaded.store.state.gift_pity, {})
                self.assertEqual(loaded.store.state.treasure_gift_draws, {})
                self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
                saved = json.loads(loaded.store.path.read_bytes())
                self.assertEqual(saved['receipts'], loaded.store.state.receipts)
                self.assert_idle(loaded, retry, source, first, first_packets)
                self.assert_idle(loaded, retry, source, second, second_packets, byte_identical=True)
                cold, replay = self.cold_read(source, name, loaded)
                self.assert_idle(cold, replay, source, first, first_packets)
                self.assert_idle(cold, replay, source, second, second_packets)


if __name__ == '__main__':
    unittest.main()
