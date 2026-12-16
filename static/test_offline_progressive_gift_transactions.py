"""User-authorized progressive gifts through real temporary-save transactions."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from native_items import NormalItem
from static import test_native_gifts as fixtures


MODE = 'offline_progressive_pity'
COUNTER_KEYS = {2491252: '65000', 2491253: '65001', 1801419: '65002'}


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id] += item.count if isinstance(item, NormalItem) else 1
    return result


class OfflineProgressiveGiftTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()

    def setUp(self):
        self.base = fixtures.GiftTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.root = self.base.root
        self.wall_time = time.time()

    def source(self, template, count=3):
        rule = self.base.gifts['items'].get(str(template))
        self.assertIsNotNone(rule, f'{template}: progressive rule has not been integrated')
        self.assertEqual(rule['mode'], MODE)
        self.assertEqual(rule['progress_key'], COUNTER_KEYS[template])
        self.assertTrue(any(choice['rare'] for choice in rule['progressive_choices']))
        self.assertTrue(any(not choice['rare'] for choice in rule['progressive_choices']))
        self.base.root = self.root / str(template)
        self.base.root.mkdir()
        mall = self.base.attach([NormalItem(template, 5, count, 7, flags=1)])
        mall.store.wall_clock = lambda: self.wall_time
        role = dict(fixtures.ROLE, level=max(1, rule['min_level']))
        handler = self.base.handler_for(mall, role)
        mall.store._commit(deepcopy(mall.store.state))
        mall._restore()
        return mall, handler, rule

    def reload(self, role):
        mall = self.base.attach()
        mall.store.wall_clock = lambda: self.wall_time
        return mall, self.base.handler_for(mall, role)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.persisted_sha256, mall.store.path.read_bytes())

    def assert_rewards(self, before, after, rule, choice, batch=1):
        expected = stock(before)
        expected[rule['id']] -= batch
        for grant in [*rule['grants'], *choice['grants']]:
            expected[grant['template_id']] += grant['count'] * batch
        self.assertEqual(stock(after), +expected)
        wallets = dict(before.wallets)
        for grant in [*rule.get('wallet_grants', []), *choice['wallets']]:
            currency = grant['currency']
            wallets[currency] = wallets.get(currency, 0) + grant['count'] * batch
        self.assertEqual(after.wallets, wallets)

    def assert_new_receipt(self, before, after, token):
        self.assertEqual(set(after.receipts) - set(before.receipts), {token})
        for key, receipt in before.receipts.items():
            self.assertEqual(after.receipts[key], receipt)

    def assert_cold_transaction(self, cold, live):
        self.assertEqual({item.guid: item for item in cold.store.state.items},
                         {item.guid: item for item in live.store.state.items})
        self.assertEqual(cold.store.state.wallets, live.store.state.wallets)
        self.assertEqual(cold.store.state.gift_pity, live.store.state.gift_pity)
        self.assertEqual(cold.store.state.receipts, live.store.state.receipts)
        self.assertEqual(cold.store.persisted_sha256, live.store.persisted_sha256)
        self.assertEqual(cold.store.path.read_bytes(), live.store.path.read_bytes())

    def test_each_source_commits_consumption_rewards_counter_and_receipt_together(self):
        for template, key in COUNTER_KEYS.items():
            with self.subTest(source=template):
                mall, handler, rule = self.source(template)
                before = deepcopy(mall.store.state)
                raw = fixtures.request(tick=template)
                token = handler._request_token(raw)
                handler.randbelow = Mock(side_effect=lambda n: n - 1)
                common = [choice for choice in rule['progressive_choices'] if not choice['rare']][-1]
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertGreater(handler.randbelow.call_count, 0)
                commit.assert_called_once()
                proposed = commit.call_args.args[0]
                self.assertEqual(proposed.gift_pity, {key: [1, 0]})
                self.assertEqual(mall.store.state.gift_pity, {key: [1, 0]})
                self.assert_rewards(before, mall.store.state, rule, common)
                self.assert_new_receipt(before, mall.store.state, token)
                saved = json.loads(mall.store.path.read_bytes())
                self.assertEqual(saved['gift_pity'], {key: [1, 0]})
                self.assertEqual(saved['receipts'][token], mall.store.state.receipts[token])
                cold, _ = self.reload(handler.role)
                self.assert_cold_transaction(cold, mall)

    def test_exact_replay_warm_and_cold_does_not_draw_commit_or_advance(self):
        for template, key in COUNTER_KEYS.items():
            with self.subTest(source=template):
                mall, handler, rule = self.source(template, count=1)
                before = deepcopy(mall.store.state)
                raw = fixtures.request(tick=template + 1)
                tickets = iter((0, 0))
                handler.randbelow = Mock(side_effect=lambda n: next(tickets, n - 1))
                rare = next(choice for choice in rule['progressive_choices'] if choice['rare'])
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                self.assertGreater(handler.randbelow.call_count, 0)
                self.assertEqual(mall.store.state.gift_pity, {key: [0, 1]})
                self.assertEqual(stock(mall.store.state)[template], 0)
                self.assert_rewards(before, mall.store.state, rule, rare)
                token = handler._request_token(raw)
                self.assert_new_receipt(before, mall.store.state, token)
                receipt = deepcopy(mall.store.state.receipts[token])
                for cold in (False, True):
                    if cold:
                        mall, handler = self.reload(handler.role)
                    baseline = self.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('replay drew again')) as rng:
                        with patch.object(mall.store, '_commit', side_effect=AssertionError('replay committed again')) as commit:
                            for entry in ('handle_request', 'replay_request'):
                                with self.subTest(source=template, cold=cold, entry=entry):
                                    packets = (handler.handle_request(0x3e80, raw) if entry == 'handle_request'
                                               else handler.replay_request(raw))
                                    self.assertIsNotNone(packets)
                                    self.assertEqual(fixtures.error(packets), 0)
                                    self.assertEqual(self.snapshot(mall), baseline)
                                    self.assertEqual(mall.store.state.receipts[token], receipt)
                        commit.assert_not_called()
                    rng.assert_not_called()

    def test_cold_reload_continues_previous_misses_on_a_new_request(self):
        for template, key in COUNTER_KEYS.items():
            with self.subTest(source=template):
                mall, handler, rule = self.source(template)
                handler.randbelow = lambda n: n - 1
                first = fixtures.request(tick=template + 2)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, first)), 0)
                old_receipts = deepcopy(mall.store.state.receipts)
                mall, handler = self.reload(handler.role)
                self.assertEqual(mall.store.state.gift_pity[key], [1, 0])
                self.base.now[0] += rule['cooldown_ms'] / 1000 + 1
                handler.randbelow = lambda n: n - 1
                before = deepcopy(mall.store.state)
                second = fixtures.request(tick=template + 3)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, second)), 0)
                self.assertEqual(mall.store.state.gift_pity[key], [2, 0])
                common = [choice for choice in rule['progressive_choices'] if not choice['rare']][-1]
                self.assert_rewards(before, mall.store.state, rule, common)
                self.assert_new_receipt(before, mall.store.state, handler._request_token(second))
                for token, receipt in old_receipts.items():
                    self.assertEqual(mall.store.state.receipts[token], receipt)
                cold, _ = self.reload(handler.role)
                self.assert_cold_transaction(cold, mall)

    def test_twentieth_opening_resets_misses_and_persists_hit(self):
        for template, key in COUNTER_KEYS.items():
            with self.subTest(source=template):
                mall, handler, rule = self.source(template)
                proposed = deepcopy(mall.store.state)
                proposed.gift_pity[key] = [19, 4]
                mall.store._commit(proposed)
                mall._restore()
                before = deepcopy(mall.store.state)
                handler.randbelow = Mock(side_effect=lambda n: n - 1)
                raw = fixtures.request(tick=template + 4)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                cached_calls = sum(
                    int(0 < group['probability']['numerator'] < group['probability']['denominator'])
                    + (group['rounds'] if group['probability']['numerator'] == group['probability']['denominator'] else 0)
                    for pool in rule.get('cached_pools', []) for group in pool['groups'])
                self.assertEqual(handler.randbelow.call_count, 1 + cached_calls)
                self.assertEqual(mall.store.state.gift_pity[key], [0, 5])
                rare = [choice for choice in rule['progressive_choices'] if choice['rare']][-1]
                self.assert_rewards(before, mall.store.state, rule, rare)
                cold, _ = self.reload(handler.role)
                self.assertEqual(cold.store.state.gift_pity[key], [0, 5])
                self.assert_cold_transaction(cold, mall)

    def test_batch_counters_remain_independent_for_all_three_sources(self):
        mall, handler, _ = self.source(2491252, count=4)
        proposed = deepcopy(mall.store.state)
        for index, template in enumerate((2491253, 1801419), start=1):
            proposed.items.append(NormalItem(template, 5 + index, 4, 7 + index, flags=1))
        proposed.next_guid = max(proposed.next_guid, 8)
        mall.store._commit(proposed)
        mall._restore()
        expected_progress = {}
        for index, (template, key) in enumerate(COUNTER_KEYS.items()):
            with self.subTest(source=template):
                rule = handler.catalog['items'][str(template)]
                self.assertEqual(rule['mode'], MODE)
                self.assertEqual(rule['progress_key'], key)
                batch = min(3, rule['batch_max'])
                self.assertGreaterEqual(batch, 1)
                handler.role = dict(fixtures.ROLE, level=max(1, rule['min_level']))
                handler.randbelow = Mock(side_effect=lambda n: n - 1)
                raw = fixtures.request(tick=template + 5, slot=7 + index, batch=batch)
                before = deepcopy(mall.store.state)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                commit.assert_called_once()
                expected_progress[key] = [batch, 0]
                self.assertEqual(mall.store.state.gift_pity, expected_progress)
                common = [choice for choice in rule['progressive_choices'] if not choice['rare']][-1]
                self.assert_rewards(before, mall.store.state, rule, common, batch=batch)
                self.assert_new_receipt(before, mall.store.state, handler._request_token(raw))
        cold, _ = self.reload(handler.role)
        self.assertEqual(cold.store.state.gift_pity, expected_progress)
        self.assert_cold_transaction(cold, mall)

    def test_commit_io_failure_keeps_source_counter_receipts_and_live_inventory(self):
        for template, key in COUNTER_KEYS.items():
            with self.subTest(source=template):
                mall, handler, rule = self.source(template)
                proposed = deepcopy(mall.store.state)
                proposed.gift_pity[key] = [3, 2]
                mall.store._commit(proposed)
                mall._restore()
                baseline = self.snapshot(mall)
                raw = fixtures.request(tick=template + 6)
                handler.randbelow = Mock(side_effect=lambda n: n - 1)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('progressive fixture save failure')) as write:
                    packets = handler.handle_request(0x3e80, raw)
                write.assert_called_once()
                self.assertGreater(handler.randbelow.call_count, 0)
                self.assertEqual([fixtures.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(fixtures.error(packets), -120008)
                self.assertEqual(self.snapshot(mall), baseline)
                cold, _ = self.reload(handler.role)
                self.assertEqual(cold.store.state, baseline[0])
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                self.assertEqual(mall.store.state.gift_pity[key], [4, 2])
                common = [choice for choice in rule['progressive_choices'] if not choice['rare']][-1]
                self.assert_rewards(baseline[0], mall.store.state, rule, common)
                self.assert_new_receipt(baseline[0], mall.store.state, handler._request_token(raw))


if __name__ == '__main__':
    unittest.main(verbosity=2)
