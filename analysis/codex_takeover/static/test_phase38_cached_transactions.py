"""阶段38：师妹金色心法残页真实开包、零冷却与临时档原子事务。"""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_items import NormalItem
from static import test_phase31_cached_transactions as phase31_fixture

fixtures = phase31_fixture.fixtures
stock = phase31_fixture.stock
SOURCE = 1801033
REWARDS = (1084401, 1084402)
READY_PATH = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase38_READY_20261129.json'
REPORT_PATH = ROOT / 'static/mall/phase38_cached_transactions_20261129.json'
LOG_PATH = REPORT_PATH.with_suffix('.log')


class Phase38CachedTransactions(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        if not json.loads(READY_PATH.read_bytes())['ready']:
            raise AssertionError('Phase38生产尚未READY')
        cls.coverage = {}
        fixtures.GiftTests.setUpClass()

    def setUp(self):
        self.case = phase31_fixture.Phase31CachedTransactions()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base

    def open(self, label, *, flags, count=3, full=False, level=1):
        self.base.root = self.case.root / f'{flags}_{label}'
        self.base.root.mkdir()
        initial = [NormalItem(SOURCE, 5, count, 7, flags=flags)]
        if full:
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot != 7)
        mall, handler = self.case.attach(initial, level=level)
        draft = deepcopy(mall.store.state)
        draft.gift_pity = {'65003': [3, 2], '65004': [7, 4], '65005': [19, 5]}
        mall.store._commit(draft)
        mall._restore()
        self.assertEqual(mall.items.bag.items[2, 7].flags, flags)
        return mall, handler

    def draw(self, handler, index):
        handler.randbelow = Mock(return_value=index)
        return REWARDS[index], [call(2)]

    def assert_success(self, mall, handler, before, raw, index):
        state = mall.store.state
        source, = [item for item in before.items if item.template_id == SOURCE]
        reward_id = REWARDS[index]
        expected = stock(before)
        expected[SOURCE, source.flags] -= 1
        expected[reward_id, 1] += 1
        self.assertEqual(stock(state), +expected)
        current = {item.guid: item for item in state.items}
        for item in before.items:
            if item.guid == source.guid:
                if item.count == 1:
                    self.assertNotIn(item.guid, current)
                else:
                    self.assertEqual(current[item.guid], replace(item, count=item.count - 1))
            else:
                self.assertEqual(current[item.guid], item)
        awarded, = [item for item in state.items if item.template_id == reward_id]
        self.assertIs(type(awarded), NormalItem)
        self.assertEqual((awarded.count, awarded.flags), (1, 1))
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in state.items})
        token = handler._request_token(raw)
        self.assertNotIn(token, before.receipts)
        line = dict(product_id=f'use.{SOURCE}.1.0', template_id=reward_id,
                    pack_count=1, currency='points', unit_price=0, flags=1,
                    purchase_limit=None, quantity=1)
        self.assertEqual(state.receipts, {**before.receipts, token: dict(lines=[line])})
        self.assertEqual(state.gift_ready_at, {})
        untouched = deepcopy(state)
        for field in ('items', 'next_guid', 'receipts'):
            setattr(untouched, field, deepcopy(getattr(before, field)))
        self.assertEqual(untouched, before)
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['saved_at'], self.case.wall_clock())
        self.assertEqual(saved['receipts'], state.receipts)
        self.assertEqual(saved['gift_pity'], before.gift_pity)
        self.assertEqual(saved['gift_cooldowns'], {})
        opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
        self.assertEqual(opened['weighted_draws'], [dict(pool_id=9950,
            parcel_index=0, group_index=0, item_index=index)])
        self.assertEqual((opened['template_id'], opened['consumed']), (SOURCE, 1))

    def test_both_branches_deliver_bound_rewards_for_both_source_flag_values(self):
        tested = 0
        for flags in (0, 1):
            for index in range(2):
                with self.subTest(flags=flags, index=index):
                    mall, handler = self.open(f'choice_{index}', flags=flags)
                    before = deepcopy(mall.store.state)
                    raw = fixtures.request(tick=SOURCE + index, batch=1)
                    _, calls = self.draw(handler, index)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assertEqual(commit.call_args.args[0], mall.store.state)
                    self.assert_success(mall, handler, before, raw, index)
                    self.case.assert_cold(mall)
                    tested += 1
        self.assertEqual(tested, 4)
        self.__class__.coverage['bound_branches'] = dict(branches=2, source_flags=[0, 1],
            transactions=tested, reward_ids=list(REWARDS), reward_flags=1)

    def test_level_zero_rejects_one_accepts_and_batch_two_rejects_at_high_level(self):
        tested = 0
        for flags in (0, 1):
            for label, rejected_level, batch, accepted_level in (
                    ('level', 0, 1, 1), ('batch', 200, 2, 200)):
                with self.subTest(flags=flags, guard=label):
                    mall, handler = self.open(label, flags=flags, level=rejected_level)
                    baseline = self.case.snapshot(mall)
                    raw = fixtures.request(tick=SOURCE, batch=batch)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('拒绝请求不应抽奖')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('拒绝请求不应落盘')) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.case.assert_cold(mall)
                    handler.role = dict(handler.role, level=accepted_level)
                    raw = fixtures.request(tick=SOURCE, batch=1)
                    _, calls = self.draw(handler, flags)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, baseline[0], raw, flags)
                    self.case.assert_cold(mall)
                    tested += 1
        self.assertEqual(tested, 4)
        self.__class__.coverage['level_and_batch'] = dict(rejections=4, successful_requests=4,
            rejected_level=0, accepted_levels=[1, 200], rejected_batch=2, accepted_batch=1)

    def test_zero_cooldown_accepts_distinct_new_requests_at_the_same_clock(self):
        tested = 0
        for flags in (0, 1):
            with self.subTest(flags=flags):
                mall, handler = self.open('same_clock', flags=flags)
                fixed_now = self.base.now[0]
                requests = [fixtures.request(tick=SOURCE + index, batch=1) for index in range(2)]
                self.assertNotEqual(handler._request_token(requests[0]), handler._request_token(requests[1]))
                for index, raw in enumerate(requests):
                    before = deepcopy(mall.store.state)
                    _, calls = self.draw(handler, index)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, before, raw, index)
                    self.case.assert_cold(mall)
                    self.assertEqual(self.base.now[0], fixed_now)
                    tested += 1
                self.assertEqual(len(mall.store.state.receipts), 2)
                self.assertEqual(stock(mall.store.state)[SOURCE, flags], 1)
        self.assertEqual(tested, 4)
        self.__class__.coverage['zero_cooldown'] = dict(transactions=tested,
            distinct_requests_per_source_flags=2, clock_advanced=False, persisted_cooldowns={})

    def test_full_bag_rejects_both_rewards_without_consuming_the_source(self):
        tested = 0
        for flags in (0, 1):
            for index in range(2):
                with self.subTest(flags=flags, index=index):
                    mall, handler = self.open(f'full_{index}', flags=flags, full=True)
                    self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                    baseline = self.case.snapshot(mall)
                    _, calls = self.draw(handler, index)
                    with patch.object(mall.store, '_commit', side_effect=AssertionError('满包不应落盘')) as commit:
                        packets = handler.handle_request(0x3e80, fixtures.request(tick=SOURCE, batch=1))
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.case.assert_cold(mall)
                    tested += 1
        self.assertEqual(tested, 4)
        self.__class__.coverage['full_bag'] = dict(rejections=tested, source_count_retained=3)

    def test_last_source_releases_its_slot_for_either_bound_reward(self):
        tested = 0
        for flags in (0, 1):
            for index in range(2):
                with self.subTest(flags=flags, index=index):
                    mall, handler = self.open(f'last_{index}', flags=flags, count=1, full=True)
                    before = deepcopy(mall.store.state)
                    self.assertEqual(len(before.items), before.bag_slots)
                    raw = fixtures.request(tick=SOURCE, batch=1)
                    reward_id, calls = self.draw(handler, index)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, before, raw, index)
                    replacement = mall.items.bag.items[2, 7]
                    self.assertEqual((replacement.template_id, replacement.count, replacement.flags),
                                     (reward_id, 1, 1))
                    self.assertEqual(len(mall.store.state.items), before.bag_slots)
                    self.assertFalse(any(item.template_id == SOURCE for item in mall.store.state.items))
                    self.case.assert_cold(mall)
                    tested += 1
        self.assertEqual(tested, 4)
        self.__class__.coverage['last_source_slot'] = dict(transactions=tested,
            initially_full=True, reused_source_slot=7)

    def test_save_failure_rolls_back_state_bytes_and_bag_then_same_request_retries(self):
        tested = 0
        for flags in (0, 1):
            for index in range(2):
                with self.subTest(flags=flags, index=index):
                    mall, handler = self.open(f'io_{index}', flags=flags)
                    baseline = self.case.snapshot(mall)
                    raw = fixtures.request(tick=SOURCE, batch=1)
                    reward_id, calls = self.draw(handler, index)
                    opened_before = sum(event == 'gift_opened' for event, _ in self.base.events)
                    with patch('native_inventory_store.atomic_replace',
                               side_effect=OSError('Phase38临时存档原子替换失败')) as write, \
                         patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    write.assert_called_once()
                    commit.assert_called_once()
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    draft = commit.call_args.args[0]
                    self.assertIn(handler._request_token(raw), draft.receipts)
                    self.assertEqual(stock(draft)[SOURCE, flags], stock(baseline[0])[SOURCE, flags] - 1)
                    self.assertEqual(stock(draft)[reward_id, 1], 1)
                    self.assertEqual(draft.gift_ready_at, {})
                    self.assertEqual(draft.gift_pity, baseline[0].gift_pity)
                    self.case.assert_rejected(mall, packets, baseline)
                    self.assertNotIn(handler._request_token(raw), mall.store.state.receipts)
                    self.assertEqual(stock(mall.store.state)[reward_id, 1], 0)
                    self.assertEqual(sum(event == 'gift_opened' for event, _ in self.base.events), opened_before)
                    self.case.assert_cold(mall)
                    _, calls = self.draw(handler, index)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    retry.assert_called_once()
                    self.assert_success(mall, handler, baseline[0], raw, index)
                    self.case.assert_cold(mall)
                    tested += 1
        self.assertEqual(tested, 4)
        self.__class__.coverage['save_rollback'] = dict(failures_injected=tested,
            successful_same_request_retries=tested, full_state_bytes_bag_digest_restored=True,
            temporary_files_removed=True, success_events_on_failure=0)


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed_method_ids = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed_method_ids.append(test.id())


if __name__ == '__main__':
    if not json.loads(READY_PATH.read_bytes())['ready']:
        raise AssertionError('Phase38生产尚未READY')
    for output in (REPORT_PATH, LOG_PATH):
        if output.exists():
            raise FileExistsError(f'拒绝覆盖Phase38事务证据：{output}')
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', 'native_inventory_store.py',
             'native_items.py', 'gift_cooldowns.py', phase31_fixture.ROW_SOURCE,
             phase31_fixture.POOL_SOURCE, phase31_fixture.POLICY_SOURCE,
             'static/mall/phase37_candidate_audit_20261129.json',
             'static/test_native_gifts.py', 'static/test_phase31_cached_transactions.py',
             'static/test_phase37_cached_transactions.py', 'static/test_phase38_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    before[str(READY_PATH)] = hashlib.sha256(READY_PATH.read_bytes()).hexdigest()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase38CachedTransactions)
    method_ids = [test.id() for test in suite]
    invocation = dict(argv=sys.orig_argv, cwd=str(Path.cwd()))
    started_at = datetime.now().astimezone().isoformat()
    command_line = 'PHASE38_COMMAND=' + json.dumps(invocation, ensure_ascii=False)
    print(command_line, flush=True)
    stream = io.StringIO()
    start = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2, stream=stream, resultclass=RecordedResult).run(suite)
    elapsed = time.perf_counter() - start
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    after[str(READY_PATH)] = hashlib.sha256(READY_PATH.read_bytes()).hexdigest()
    report = dict(schema='phase38-cached-transactions-v1', invocation=invocation,
        ready_path=str(READY_PATH), started_at=started_at,
        finished_at=datetime.now().astimezone().isoformat(), elapsed_seconds=elapsed,
        method_ids=method_ids, passed_method_ids=result.passed_method_ids, tests_run=result.testsRun,
        failures=[dict(test_id=test.id(), traceback=trace) for test, trace in result.failures],
        errors=[dict(test_id=test.id(), traceback=trace) for test, trace in result.errors],
        skipped=[dict(test_id=test.id(), reason=reason) for test, reason in result.skipped],
        coverage=Phase38CachedTransactions.coverage, input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after,
        storage_scope='system TemporaryDirectory', success=result.wasSuccessful() and before == after)
    report_text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    result_line = 'PHASE38_RESULT=' + json.dumps(report, ensure_ascii=False)
    REPORT_PATH.write_text(report_text, encoding='utf-8')
    LOG_PATH.write_text(command_line + '\n' + stream.getvalue() + result_line + '\n', encoding='utf-8')
    print(stream.getvalue(), end='')
    print(result_line)
    sys.exit(0 if report['success'] else 1)
