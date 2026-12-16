"""祈年福袋：真实临时档批量提交、精确重放和完整失败回滚。"""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_items import NormalItem
from native_purchase_store import MAX_LINES, PurchaseStore
from static import test_native_gifts as gifts_fixture
from static import test_phase28_gift_transactions as transactions_fixture


SOURCE, FIXED, CONTROL = 2491497, 2491498, 1146
WEIGHTS = (120, 35, 3, 1, 841)
TICKETS = (0, 120, 155, 158, 159)
TARGETS = (2491498, 2491499, 2491500, 2491501, None)
REWARDS = (1906313, 1906314, 1906315, 1906316, 1904387)
stock = transactions_fixture.stock


class QinianGiftTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        transactions_fixture.Phase28GiftTransactions.setUpClass()
        cls.rule = gifts_fixture.GiftTests.gifts['items'][str(SOURCE)]
        if (cls.rule['mode'], cls.rule['batch_max'], cls.rule['cooldown_ms'],
                cls.rule['min_level'], cls.rule['binding']) != ('native_weighted_normal', 999, 500, 1, 2):
            raise AssertionError('祈年原批量、冷却、等级或绑定契约不符')
        pool, = cls.rule['weighted_draws']
        if (pool['control_id'], pool['total_weight'], pool['batch_scaled']) != (CONTROL, 1000, True):
            raise AssertionError('祈年抽取控制契约不符')
        if tuple(choice['weight'] for choice in pool['choices']) != WEIGHTS:
            raise AssertionError('祈年原权重或空分支顺序变化')
        for index, choice in enumerate(pool['choices']):
            expected = [] if TARGETS[index] is None else [
                dict(template_id=TARGETS[index], count=1, bound=True, binding=2)]
            if (choice['drop_id'], choice['reward_id'], choice['grants']) != (
                    11241 + index, REWARDS[index], expected):
                raise AssertionError('祈年原分支奖励或绑定变化')
        if cls.rule['grants'] != [dict(template_id=FIXED, count=1, bound=True,
                                      batch_scaled=True, binding=2)]:
            raise AssertionError('祈年每盒固定奖励变化')
        if cls.rule['wallet_grants']:
            raise AssertionError('祈年不应直接发放货币')

    def setUp(self):
        self.transaction = transactions_fixture.Phase28GiftTransactions()
        self.transaction.setUp()
        self.addCleanup(self.transaction.doCleanups)
        self.base = self.transaction.base
        self.root = self.base.root
        self.wall_origin = time.time() - self.base.now[0]

    def attach(self, initial=None):
        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: self.wall_origin + self.base.now[0], **kwargs)
        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = self.base.attach(initial)
        return mall, self.base.handler_for(mall)

    def open(self, label, *, count=3, free_slots=None):
        self.base.root = self.root / label
        self.base.root.mkdir()
        initial = [NormalItem(SOURCE, 5, count, 7, flags=1)]
        if free_slots is not None:
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot != 7 and slot not in free_slots)
        mall, handler = self.attach(initial)
        proposed = deepcopy(mall.store.state)
        proposed.gift_pity = {'65003': [3, 2], '65004': [7, 4], '65005': [19, 5]}
        mall.store._commit(proposed)
        mall._restore()
        return mall, handler

    def snapshot(self, mall):
        return self.transaction.snapshot(mall)

    def assert_cold(self, mall):
        cold, handler = self.attach()
        self.transaction.assert_cold(cold, mall)
        self.assertEqual(cold.store.state.gift_ready_at, mall.store.state.gift_ready_at)
        self.assertEqual(cold.store.state.treasure_gift_draws, mall.store.state.treasure_gift_draws)
        return cold, handler

    def rng(self, handler, branches):
        tickets = iter(TICKETS[index] for index in branches)
        def draw(bound):
            self.assertEqual(bound, 1000)
            return next(tickets)
        handler.randbelow = Mock(side_effect=draw)

    def assert_transaction(self, mall, handler, before, raw, branches):
        state = mall.store.state
        batch = len(branches)
        expected_rewards = Counter({FIXED: batch})
        for index in branches:
            if TARGETS[index] is not None:
                expected_rewards[TARGETS[index]] += 1
        expected = stock(before)
        expected[SOURCE] -= batch
        expected.update(expected_rewards)
        self.assertEqual(stock(state), +expected)
        self.assertEqual(state.wallets, before.wallets)
        self.assertEqual(state.gift_pity, before.gift_pity)
        self.assertEqual(state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(state.gift_ready_at, {SOURCE: self.base.now[0] + .5})
        self.assertTrue(all(item.flags == 1 for item in state.items
                            if item.template_id in expected_rewards))
        token = handler._request_token(raw)
        self.assertEqual(set(state.receipts) - set(before.receipts), {token})
        for old_token, receipt in before.receipts.items():
            self.assertEqual(state.receipts[old_token], receipt)
        lines = mall.store._receipt_lines(state.receipts[token])
        self.assertLessEqual(len(lines), MAX_LINES)
        actual_rewards = Counter()
        for index, line in enumerate(lines):
            self.assertEqual(line['product_id'], f'use.{SOURCE}.1.{index}')
            self.assertEqual((line['flags'], line['currency'], line['unit_price']), (1, 'points', 0))
            actual_rewards[line['template_id']] += line['pack_count'] * line['quantity']
        self.assertEqual(actual_rewards, expected_rewards)
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], state.receipts)
        self.assertEqual(saved['gift_pity'], state.gift_pity)
        self.assertEqual(saved['gift_cooldowns'], {str(SOURCE): self.wall_origin + self.base.now[0] + .5})
        return lines

    def test_fixed_reward_plus_each_original_branch_including_empty_commits_atomically(self):
        for branch in range(5):
            with self.subTest(branch=branch):
                mall, handler = self.open(f'branch_{branch}')
                before = deepcopy(mall.store.state)
                raw = gifts_fixture.request(tick=2900 + branch, batch=1)
                self.rng(handler, [branch])
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), 0)
                commit.assert_called_once()
                handler.randbelow.assert_called_once_with(1000)
                lines = self.assert_transaction(mall, handler, before, raw, [branch])
                self.assertEqual(len(lines), 1 if branch == 4 else 2)
                self.assertEqual(stock(commit.call_args.args[0]), stock(mall.store.state))
                self.assertEqual(commit.call_args.args[0].receipts, mall.store.state.receipts)
                opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
                self.assertEqual(opened['weighted_draws'], [dict(
                    control_id=CONTROL, drop_id=11241 + branch, reward_id=REWARDS[branch])])
                self.assert_cold(mall)

    def test_999_nonempty_draws_all_branches_and_mixed_preserve_totals_with_bounded_receipt(self):
        scenarios = [[branch] * 999 for branch in range(4)]
        scenarios.append([index % 4 for index in range(999)])
        for index, branches in enumerate(scenarios):
            with self.subTest(scenario=index):
                mall, handler = self.open(f'batch999_{index}', count=999)
                before = deepcopy(mall.store.state)
                raw = gifts_fixture.request(tick=2910 + index, batch=999)
                self.rng(handler, branches)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), 0)
                commit.assert_called_once()
                self.assertEqual(handler.randbelow.call_count, 999)
                self.assert_transaction(mall, handler, before, raw, branches)
                self.assertEqual(stock(mall.store.state)[SOURCE], 0)
                opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
                self.assertEqual(len(opened['weighted_draws']), 999)
                self.assertEqual([row['drop_id'] for row in opened['weighted_draws']],
                                 [11241 + branch for branch in branches])
                self.assert_cold(mall)

    def test_exact_line_bound_keeps_original_short_receipt_lines(self):
        batch = MAX_LINES - 1
        mall, handler = self.open('line_bound', count=batch)
        before = deepcopy(mall.store.state)
        raw = gifts_fixture.request(tick=2920, batch=batch)
        branches = [0] * batch
        self.rng(handler, branches)
        self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80, raw)), 0)
        lines = self.assert_transaction(mall, handler, before, raw, branches)
        self.assertEqual(len(lines), MAX_LINES)
        self.assertEqual((lines[0]['pack_count'], lines[0]['quantity']), (1, batch))
        self.assertTrue(all((line['pack_count'], line['quantity']) == (1, 1) for line in lines[1:]))

    def test_hot_and_cold_exact_replay_neither_draws_delivers_nor_commits(self):
        for batch in (1, 999):
            with self.subTest(batch=batch):
                mall, handler = self.open(f'replay_{batch}', count=batch)
                before = deepcopy(mall.store.state)
                raw = gifts_fixture.request(tick=2921 + batch, batch=batch)
                branches = [1] * batch
                self.rng(handler, branches)
                self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80, raw)), 0)
                self.assert_transaction(mall, handler, before, raw, branches)
                self.assertEqual(stock(mall.store.state)[SOURCE], 0)
                receipt = deepcopy(mall.store.state.receipts[handler._request_token(raw)])
                nonce = handler.nonce
                for cold in (False, True):
                    if cold:
                        mall, handler = self.assert_cold(mall)
                    self.assertEqual(handler.nonce, nonce)
                    baseline = self.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('replay drew')) as rng, \
                         patch.object(mall.store, '_deliver', side_effect=AssertionError('replay delivered')) as delivery, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('replay wrote')) as commit:
                        for entry in ('handle_request', 'replay_request'):
                            packets = (handler.handle_request(0x3e80, raw) if entry == 'handle_request'
                                       else handler.replay_request(raw))
                            self.assertEqual(gifts_fixture.error(packets), 0)
                            self.assertTrue(all(packet in packets for packet in mall.snapshot_packets()))
                            self.assertEqual(self.snapshot(mall), baseline)
                            self.assertEqual(mall.store.state.receipts[handler._request_token(raw)], receipt)
                    rng.assert_not_called()
                    delivery.assert_not_called()
                    commit.assert_not_called()

    def test_full_bag_keeps_source_receipts_cooldown_and_all_progress_unchanged(self):
        for batch in (1, 999):
            with self.subTest(batch=batch):
                mall, handler = self.open(f'full_{batch}', count=batch + 1, free_slots=())
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                before = self.snapshot(mall)
                raw = gifts_fixture.request(tick=2930 + batch, batch=batch)
                self.rng(handler, [1] * batch)
                with patch.object(mall.store, '_commit', side_effect=AssertionError('full bag committed')) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual([gifts_fixture.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(gifts_fixture.error(packets), -120008)
                commit.assert_not_called()
                self.assertEqual(self.snapshot(mall), before)
                self.assert_cold(mall)

    def test_second_real_delivery_full_bag_discards_first_staged_reward(self):
        for batch in (1, 999):
            with self.subTest(batch=batch):
                mall, handler = self.open(f'partial_{batch}', count=batch + 1, free_slots=(0,))
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots - 1)
                self.assertGreaterEqual(mall.store.policies[FIXED].stack_limit, batch)
                before = self.snapshot(mall)
                raw = gifts_fixture.request(tick=2940 + batch, batch=batch)
                self.rng(handler, [1] * batch)
                with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('partial reward committed')) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), -120008)
                self.assertEqual(delivery.call_count, 2)
                draft = delivery.call_args.args[0]
                self.assertEqual(stock(draft)[FIXED], batch)
                self.assertEqual(stock(draft)[SOURCE], 1)
                self.assertEqual(stock(draft)[TARGETS[1]], 0)
                self.assertEqual(self.snapshot(mall), before)
                commit.assert_not_called()
                self.assertTrue(any(event == 'gift_use_rejected' and fields['reason'] == 'Bag is full'
                                    for event, fields in self.base.events))
                self.assert_cold(mall)

    def test_replace_failure_discards_complete_draft_and_same_request_can_retry(self):
        for batch in (1, 999):
            with self.subTest(batch=batch):
                mall, handler = self.open(f'io_{batch}', count=batch + 1)
                baseline = self.snapshot(mall)
                raw = gifts_fixture.request(tick=2950 + batch, batch=batch)
                branches = [1] * batch
                self.rng(handler, branches)
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('phase29 temporary save replacement failure')) as write, \
                     patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual([gifts_fixture.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(gifts_fixture.error(packets), -120008)
                write.assert_called_once()
                commit.assert_called_once()
                draft = commit.call_args.args[0]
                self.assertEqual((stock(draft)[SOURCE], stock(draft)[FIXED], stock(draft)[TARGETS[1]]),
                                 (1, batch, batch))
                self.assertIn(handler._request_token(raw), draft.receipts)
                self.assertEqual(draft.gift_ready_at[SOURCE], self.base.now[0] + .5)
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)
                self.rng(handler, branches)
                self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80, raw)), 0)
                self.assert_transaction(mall, handler, baseline[0], raw, branches)
                self.assert_cold(mall)


if __name__ == '__main__':
    names = ('native_gifts.py', 'gift_weighted_rules.py', 'gift_catalog.py', 'native_purchase_store.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(QinianGiftTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE29_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
