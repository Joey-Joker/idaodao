"""Phase36两源砭石礼包混合绑定、持久回执与冲突后同请求重试。"""
from collections import Counter
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_phase35_cached_replay as phase35
from static import test_phase33_cached_replay as phase33
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase36-cached-replay'
CALLBACK = 317
REWARD_IDS = (
    110103, 110602, 110203, 110702, 110303, 110802, 110403, 110902,
    110503, 120602, 110601, 120702, 120703, 110701, 120803, 120802,
    110801, 120903, 120902, 110901, 121002, 121003, 120103, 130602,
    120203, 130702, 120303, 130802, 120403, 130902, 120503, 131002,
    131102, 120601, 131202, 120701, 120801, 120901, 121001, 130103,
    130203, 130303, 130403, 130503, 130601, 130701, 130801, 130901,
    131001, 131101, 131201, 140102,
)
GOLD_IDS = (120703, 120803, 120903, 121003)
GOLD_INDICES = (12, 14, 17, 21)
MEDIUM_INDICES = (1, 3, 5, 7, 9, 11, 15, 18, 20, 23, 25, 27, 29, 31, 32, 34)
SOURCES = {
    1001049: (9722, 4013, tuple(
        1 if i in GOLD_INDICES else 1200 if i == 51 else 100 if i in MEDIUM_INDICES else 39
        for i in range(52))),
    1001050: (9723, 4048, tuple(
        1 if i in GOLD_INDICES else 1200 if i == 51 else 64 if i == 50
        else 125 if i in MEDIUM_INDICES else 26 for i in range(52))),
}


class Phase36CachedReplayTests(unittest.TestCase):
    setUp = phase35.Phase35CachedReplayTests.setUp
    assert_success_wire = phase35.Phase35CachedReplayTests.assert_success_wire
    assert_rejected = phase35.Phase35CachedReplayTests.assert_rejected
    assert_idle = phase35.Phase35CachedReplayTests.assert_idle
    cold_read = phase35.Phase35CachedReplayTests.cold_read
    open_once = phase35.Phase35CachedReplayTests.open_once

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertIn(str(source), self.rules['items'], f'{source}尚未接入最终目录')
        self.assertNotIn(str(source), self.rules['unsupported'], f'{source}仍在pending目录')
        pool_id, _, _ = SOURCES[source]
        rule = self.rules['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'], rule['script']),
                         ('native_cached_random', 1, 0, 1, 200, 2, f'LuaActorUseRandomBox({pool_id})'))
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
        self.assertIsNone(extra_index, '本轮两源均为单组')
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        group, = pool['groups']
        pool_id, total, weights = SOURCES[source]
        self.assertEqual(pool['pool_id'], pool_id)
        self.assertEqual(sum(weights), total)
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in group['choices']), weights)
        self.assertEqual([choice['grants'] for choice in group['choices']],
                         [[dict(template_id=tid, count=1, bound=tid not in GOLD_IDS, binding=0)]
                          for tid in REWARD_IDS])
        self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
        ticket = sum(weights[:main_index + 1]) - 1
        return Mock(side_effect=[ticket]), [call(total)], group['choices'][main_index]['grants']

    def assert_committed_result(self, mall, gifts, source, exact, packets, grants, *, remaining=0, flags=0):
        self.assert_success_wire(packets, mall, source)
        expected = Counter()
        for grant in grants:
            self.assertIs(grant['bound'], grant['template_id'] not in GOLD_IDS)
            expected[grant['template_id'], int(grant['bound'])] += grant['count']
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
                         [(grant['template_id'], grant['count'], 1, int(grant['bound']))
                          for grant in grants])
        # product_id中的1是源绑定，不得拿它覆盖奖励自己的显式非绑flags。
        self.assertEqual([line['product_id'] for line in lines],
                         [f'use.{source}.1.{i}' for i in range(len(grants))])
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], mall.store.state.receipts)
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count']) for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count) for item in mall.store.state.items))
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})
        self.assertAlmostEqual(gifts.ready_at[source], self.now + .2)

    def test_all_four_gold_rewards_keep_explicit_unbound_flags_in_hot_and_cold_replays(self):
        for source in SOURCES:
            for index in GOLD_INDICES:
                with self.subTest(source=source, reward=REWARD_IDS[index]):
                    name = f'gold-{source}-{index}'
                    mall, gifts, exact, packets = self.open_once(source, name, main_index=index, flags=1)
                    self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                    loaded, retry = self.cold_read(source, name, mall)
                    self.assert_idle(loaded, retry, source, exact, packets)

    def test_ordinary_rewards_remain_bound_with_either_source_flag_in_hot_and_cold_replays(self):
        for source in SOURCES:
            for index in (0, 51):
                for flags in (0, 1):
                    with self.subTest(source=source, reward=REWARD_IDS[index], source_flags=flags):
                        name = f'ordinary-{source}-{index}-{flags}'
                        mall, gifts, exact, packets = self.open_once(source, name, main_index=index, flags=flags)
                        self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                        loaded, retry = self.cold_read(source, name, mall)
                        self.assert_idle(loaded, retry, source, exact, packets)

    def test_remaining_source_and_old_receipt_after_new_open_never_duplicate_mixed_binding_rewards(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'remaining-old-{source}'
                mall, gifts, first, first_packets = self.open_once(source, name, main_index=12, count=3, flags=1)
                self.assert_idle(mall, gifts, source, first, first_packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, first, first_packets)
                second = request(tick=42, indices=(), amounts=(), callback=CALLBACK)
                self.assert_idle(loaded, retry, source, second, None, rejected=True, direct=False)
                self.assertEqual(self.events[-1][1]['reason'], 'item_cooldown')
                first_token = retry._request_token(first)
                old_receipt = copy.deepcopy(loaded.store.state.receipts[first_token])
                opened = sum(event == 'gift_opened' for event, _ in self.events)
                self.now += .201
                retry.randbelow, calls, _ = self.draw_fixture(source, main_index=51)
                second_packets = retry.handle_request(0x3e80, second)
                self.assertEqual(retry.randbelow.call_args_list, calls)
                self.assert_success_wire(second_packets, loaded, source)
                self.assertEqual(Counter((item.template_id, item.count, item.flags)
                                         for item in loaded.store.state.items),
                                 Counter({(source, 1, 1): 1, (120703, 1, 0): 1, (140102, 1, 1): 1}))
                second_token = retry._request_token(second)
                self.assertEqual(set(loaded.store.state.receipts), {first_token, second_token})
                self.assertEqual(loaded.store.state.receipts[first_token], old_receipt)
                lines = loaded.store._receipt_lines(loaded.store.state.receipts[second_token])
                self.assertEqual([(line['product_id'], line['template_id'], line['pack_count'],
                                   line['quantity'], line['flags']) for line in lines],
                                 [(f'use.{source}.1.0', 140102, 1, 1, 1)])
                self.assertAlmostEqual(retry.ready_at[source], self.now + .2)
                self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
                saved = json.loads(loaded.store.path.read_bytes())
                self.assertEqual(saved['receipts'], loaded.store.state.receipts)
                self.assertEqual({item['template_id']: (item['count'], item['flags']) for item in saved['items']},
                                 {source: (1, 1), 120703: (1, 0), 140102: (1, 1)})
                self.assert_idle(loaded, retry, source, first, first_packets)
                self.assert_idle(loaded, retry, source, second, second_packets, byte_identical=True)
                cold, replay = self.cold_read(source, name, loaded)
                self.assert_idle(cold, replay, source, first, first_packets)
                self.assert_idle(cold, replay, source, second, second_packets)

    def test_same_tick_conflicting_body_cannot_reuse_a_gold_success_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}',
                                                             main_index=14, count=2, flags=1)
                conflict = request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1)
                self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False,
                                 callback=CALLBACK + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_stale_gold_receipt_save_identity_rejects_until_same_packet_cold_reload(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, main_index=17, flags=1)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_failed_commit_discards_bound_or_unbound_proposal_then_same_packet_redraws_once(self):
        for source in SOURCES:
            for failed_index, retry_index in ((0, 21), (12, 51)):
                with self.subTest(source=source, failed=REWARD_IDS[failed_index], retry=REWARD_IDS[retry_index]):
                    # 显式传本轮索引，旧helper不读取其Phase33源表；最终flags使用本文件断言。
                    phase33.Phase33CachedReplayTests.conflict_then_retry(
                        self, source, f'retry-{source}-{failed_index}-{retry_index}',
                        failed_main=failed_index, retry_main=retry_index)


if __name__ == '__main__':
    unittest.main()
