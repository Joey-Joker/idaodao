"""阶段37：两源31分支、源flags0/1显式绑奖及临时档原子事务。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))

from native_items import NormalItem
from static import test_phase31_cached_transactions as phase31_fixture

fixtures = phase31_fixture.fixtures
stock = phase31_fixture.stock
POOL_SOURCE = phase31_fixture.POOL_SOURCE
POLICY_SOURCE = phase31_fixture.POLICY_SOURCE
ROW_SOURCE = phase31_fixture.ROW_SOURCE
EVIDENCE_SOURCE = 'static/mall/phase36_candidate_audit_20261129.json'
REPORT_PATH = ROOT / 'static/mall/phase37_cached_transactions_20261129.json'
SOURCES = {1000723: (9516, 15, 1, 2), 1000812: (9342, 16, 10, 0)}
REWARD_IDS = {
    1000723: (110102, 110202, 110302, 110402, 110502, 120102, 120202, 120302,
              120402, 120502, 130102, 130202, 130302, 130402, 130502),
    1000812: (110602, 110702, 110802, 110902, 120602, 120702, 120802, 120902,
              121002, 130602, 130702, 130802, 130902, 131002, 131102, 131202),
}


class Phase37CachedTransactions(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.coverage = {}
        fixtures.GiftTests.setUpClass()
        raw = (ROOT / ROW_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499':
            raise AssertionError('Original gift row resource changed')
        cls.rows = json.loads(raw)['items']
        raw = (ROOT / POOL_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13':
            raise AssertionError('Original NPC pool resource changed')
        cls.pools = {pool['m_nId']: pool for pool in json.loads(raw)
                     if pool['m_nId'] in {spec[0] for spec in SOURCES.values()}}
        raw = (ROOT / POLICY_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != '6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb':
            raise AssertionError('Original item policy resource changed')
        cls.policies = json.loads(raw)

    def setUp(self):
        # 只组合复用固定墙钟、真实PurchaseStore及系统TemporaryDirectory夹具。
        self.case = phase31_fixture.Phase31CachedTransactions()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base

    def open(self, source, label, *, flags, count=3, full=False, level=None):
        self.base.root = self.case.root / f'{source}_{flags}_{label}'
        self.base.root.mkdir()
        initial = [NormalItem(source, 5, count, 7, flags=flags)]
        if full:
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot != 7)
        mall, handler = self.case.attach(initial, level=SOURCES[source][2] if level is None else level)
        draft = deepcopy(mall.store.state)
        draft.gift_pity = {'65003': [3, 2], '65004': [7, 4], '65005': [19, 5]}
        mall.store._commit(draft)
        mall._restore()
        self.assertEqual(mall.items.bag.items[2, 7].flags, flags)
        return mall, handler

    def specification(self, source):
        pool_id, size, minimum, binding = SOURCES[source]
        row = self.rows[str(source)]
        rule = self.base.gifts['items'][str(source)]
        self.assertEqual((row['min_level'], row['max_level'], row['batch_max'], row['cooldown'],
                          row['active_open'], row['condition'], row['other_effect'], row['use_num']),
                         (minimum, 0, 1, 200, 0, '', f'LuaActorUseRandomBox({pool_id})', 1))
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', minimum, 0, 1, 200, binding, [], []))
        self.assertEqual(rule['script'], row['other_effect'])
        self.assertEqual(self.policies[str(source)]['binding'], binding)
        pool = self.pools[pool_id]
        groups = []
        for pi, parcel in enumerate(pool['m_vecNpcDropParcels']):
            for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                numerator, denominator = float(group['m_fPosibility']).as_integer_ratio()
                choices = []
                for index, node in enumerate(group['m_vecNpcDropItems']):
                    self.assertEqual(node['m_enType'], 0)
                    tid = node['m_nItemId']
                    bound = bool(pool['m_bBound'] or parcel['m_bBound'] or
                                 group['m_bBound'] or node['m_bBound'])
                    self.assertIs(bound, True)
                    self.assertEqual(self.policies[str(tid)]['binding'], 0)
                    choices.append(dict(index=index, weight=node['m_nWeight'], grants=[dict(
                        template_id=tid, count=node['m_nCount'], bound=bound, binding=0)]))
                groups.append(dict(parcel_index=pi, group_index=gi, rounds=group['m_nRound'],
                    probability=dict(numerator=numerator, denominator=denominator),
                    total_weight=sum(choice['weight'] for choice in choices), choices=choices))
        self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=groups)])
        self.assertEqual(len(groups), 1)
        group, = groups
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, size))
        self.assertEqual(tuple(choice['weight'] for choice in group['choices']), (1,) * size)
        self.assertEqual(tuple(choice['grants'][0]['template_id'] for choice in group['choices']), REWARD_IDS[source])
        self.assertEqual([choice['grants'][0]['count'] for choice in group['choices']], [1] * size)
        return group

    def draw(self, handler, source, index=0, *, endpoint='end'):
        group = self.specification(source)
        choice = group['choices'][index]
        ticket = sum(c['weight'] for c in group['choices'][:index])
        if endpoint == 'end':
            ticket += choice['weight'] - 1

        def randbelow(bound):
            self.assertEqual(bound, group['total_weight'])
            return ticket

        handler.randbelow = Mock(side_effect=randbelow)
        return choice, [call(group['total_weight'])]

    def assert_success(self, mall, handler, before, raw, source, choice):
        state = mall.store.state
        source_item, = [item for item in before.items if item.template_id == source]
        grant, = choice['grants']
        expected_flags = 1
        self.assertIs(grant['bound'], bool(expected_flags))
        expected_stock = stock(before)
        expected_stock[source, source_item.flags] -= 1
        expected_stock[grant['template_id'], expected_flags] += grant['count']
        self.assertEqual(stock(state), +expected_stock)
        current = {item.guid: item for item in state.items}
        for item in before.items:
            if item.guid == source_item.guid:
                if item.count == 1:
                    self.assertNotIn(item.guid, current)
                else:
                    self.assertEqual(current[item.guid], replace(item, count=item.count - 1))
            else:
                self.assertEqual(current[item.guid], item)
        awarded, = [item for item in state.items if item.template_id == grant['template_id']]
        self.assertEqual((awarded.count, awarded.flags), (grant['count'], expected_flags))
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in state.items})
        token = handler._request_token(raw)
        self.assertNotIn(token, before.receipts)
        # binding0来源区分原堆叠flags；奖励始终使用池中的显式绑定。
        source_bound = int(bool(source_item.flags & 1) or SOURCES[source][3] in (1, 2))
        line = dict(product_id=f'use.{source}.{source_bound}.0', template_id=grant['template_id'],
            pack_count=grant['count'], currency='points', unit_price=0, flags=expected_flags,
            purchase_limit=None, quantity=1)
        self.assertEqual(state.receipts, {**before.receipts, token: dict(lines=[line])})
        ready = {tid: deadline for tid, deadline in before.gift_ready_at.items() if deadline > self.base.now[0]}
        ready[source] = self.base.now[0] + .2
        self.assertEqual(state.gift_ready_at, ready)
        untouched = deepcopy(state)
        for field in ('items', 'next_guid', 'receipts', 'gift_ready_at'):
            setattr(untouched, field, deepcopy(getattr(before, field)))
        self.assertEqual(untouched, before)
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['saved_at'], self.case.wall_clock())
        self.assertEqual(saved['receipts'], state.receipts)
        self.assertEqual(saved['gift_pity'], before.gift_pity)
        self.assertEqual(set(saved['gift_cooldowns']), {str(tid) for tid in ready})
        for tid, deadline in ready.items():
            self.assertAlmostEqual(saved['gift_cooldowns'][str(tid)] - saved['saved_at'],
                                   deadline - self.base.now[0], places=5)
        opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
        self.assertEqual(opened['weighted_draws'], [dict(pool_id=SOURCES[source][0],
                         parcel_index=0, group_index=0, item_index=choice['index'])])
        self.assertEqual((opened['template_id'], opened['consumed']), (source, 1))

    def test_all_31_equal_weight_branches_deliver_bound_rewards_for_both_source_flag_values(self):
        tested = Counter()
        branches = set()
        for source in SOURCES:
            group = self.specification(source)
            for source_flags in (0, 1):
                for choice in group['choices']:
                    with self.subTest(source=source, source_flags=source_flags, index=choice['index']):
                        mall, handler = self.open(source, f'choice_{choice["index"]}', flags=source_flags)
                        before = deepcopy(mall.store.state)
                        raw = fixtures.request(tick=source + choice['index'], batch=1)
                        selected, calls = self.draw(handler, source, choice['index'])
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(fixtures.error(packets), 0)
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        commit.assert_called_once()
                        self.assertEqual(commit.call_args.args[0], mall.store.state)
                        self.assert_success(mall, handler, before, raw, source, selected)
                        tested[source, source_flags] += 1
                        branches.add((source, choice['index']))
                self.case.assert_cold(mall)
        self.assertEqual(tested, Counter({(source, flags): SOURCES[source][1]
                                          for source in SOURCES for flags in (0, 1)}))
        self.assertEqual(len(branches), 31)
        self.assertEqual(sum(tested.values()), 62)
        self.__class__.coverage['all_branches'] = dict(branches=len(branches),
            source_flag_branch_transactions=sum(tested.values()),
            explicit_bound_transactions=sum(tested.values()), source_flags=[0, 1])

    def test_original_level_boundaries_and_batch_one_contract(self):
        for source in SOURCES:
            self.specification(source)
            minimum = SOURCES[source][2]
            for flags in (0, 1):
                with self.subTest(source=source, flags=flags, guard='minimum_level', minimum=minimum):
                    mall, handler = self.open(source, 'level', flags=flags, level=minimum - 1)
                    baseline = self.case.snapshot(mall)
                    raw = fixtures.request(tick=source, batch=1)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('Low level drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('Low level wrote')) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.case.assert_cold(mall)
                    # 1000812是9拒绝/10接受，1000723是0拒绝/1接受；重试原失败请求。
                    handler.role = dict(handler.role, level=minimum)
                    selected, calls = self.draw(handler, source)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, baseline[0], raw, source, selected)
                    self.case.assert_cold(mall)
                with self.subTest(source=source, flags=flags, guard='batch'):
                    mall, handler = self.open(source, 'batch', flags=flags)
                    baseline = self.case.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('Batch two drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('Batch two wrote')) as commit:
                        packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=2))
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.case.assert_cold(mall)

    def test_200ms_cooldown_rejects_before_deadline_and_accepts_at_exact_deadline(self):
        for source in SOURCES:
            for flags in (0, 1):
                with self.subTest(source=source, flags=flags):
                    mall, handler = self.open(source, 'cooldown', flags=flags)
                    before = deepcopy(mall.store.state)
                    first = fixtures.request(tick=source, batch=1)
                    selected, calls = self.draw(handler, source)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, first)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, before, first, source, selected)
                    deadline = self.base.now[0] + .2
                    self.case.assert_cold(mall)
                    self.base.now[0] = deadline - .001
                    second = fixtures.request(tick=source + 1, batch=1)
                    baseline = self.case.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('Cooldown drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('Cooldown wrote')) as commit:
                        packets = handler.handle_request(0x3e80, second)
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.base.now[0] = deadline
                    before = deepcopy(mall.store.state)
                    selected, calls = self.draw(handler, source, SOURCES[source][1] - 1)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, second)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, before, second, source, selected)
                    self.case.assert_cold(mall)

    def test_full_bag_rejects_first_and_last_rewards_without_consuming_source(self):
        for source in SOURCES:
            for flags in (0, 1):
                for index in (0, SOURCES[source][1] - 1):
                    with self.subTest(source=source, flags=flags, index=index):
                        mall, handler = self.open(source, f'full_{index}', flags=flags, full=True)
                        self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                        baseline = self.case.snapshot(mall)
                        _, calls = self.draw(handler, source, index)
                        with patch.object(mall.store, '_commit', side_effect=AssertionError('Full bag wrote')) as commit:
                            packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        commit.assert_not_called()
                        self.case.assert_rejected(mall, packets, baseline)
                        self.case.assert_cold(mall)

    def test_last_source_releases_one_slot_for_first_or_last_bound_reward(self):
        for source in SOURCES:
            for flags in (0, 1):
                for index in (0, SOURCES[source][1] - 1):
                    with self.subTest(source=source, flags=flags, index=index):
                        mall, handler = self.open(source, f'last_box_{index}', flags=flags, count=1, full=True)
                        before = deepcopy(mall.store.state)
                        self.assertEqual(len(before.items), before.bag_slots)
                        raw = fixtures.request(tick=source, batch=1)
                        selected, calls = self.draw(handler, source, index)
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(fixtures.error(packets), 0)
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        commit.assert_called_once()
                        self.assert_success(mall, handler, before, raw, source, selected)
                        grant, = selected['grants']
                        replacement = mall.items.bag.items[2, 7]
                        self.assertEqual((replacement.template_id, replacement.count, replacement.flags),
                            (grant['template_id'], grant['count'], 1))
                        self.assertEqual(len(mall.store.state.items), before.bag_slots)
                        self.assertFalse(any(item.template_id == source for item in mall.store.state.items))
                        self.case.assert_cold(mall)

    def test_save_failure_rolls_back_complete_state_bytes_and_bag_then_same_request_retries(self):
        for source in SOURCES:
            for flags in (0, 1):
                for index in (0, SOURCES[source][1] - 1):
                    with self.subTest(source=source, flags=flags, index=index):
                        mall, handler = self.open(source, f'io_{index}', flags=flags)
                        baseline = self.case.snapshot(mall)
                        raw = fixtures.request(tick=source, batch=1)
                        selected, calls = self.draw(handler, source, index)
                        with patch('native_inventory_store.atomic_replace',
                                   side_effect=OSError('Phase37 temporary save replacement failure')) as write, \
                             patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        write.assert_called_once()
                        commit.assert_called_once()
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        draft = commit.call_args.args[0]
                        self.assertIn(handler._request_token(raw), draft.receipts)
                        self.assertEqual(stock(draft)[source, flags], stock(baseline[0])[source, flags] - 1)
                        grant, = selected['grants']
                        expected_flags = 1
                        self.assertEqual(stock(draft)[grant['template_id'], expected_flags], grant['count'])
                        self.assertEqual(draft.gift_ready_at, {source: self.base.now[0] + .2})
                        self.assertEqual(draft.gift_pity, baseline[0].gift_pity)
                        self.case.assert_rejected(mall, packets, baseline)
                        self.assertNotIn(handler._request_token(raw), mall.store.state.receipts)
                        self.assertEqual(stock(mall.store.state)[grant['template_id'], expected_flags], 0)
                        self.case.assert_cold(mall)
                        selected, calls = self.draw(handler, source, index)
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(fixtures.error(packets), 0)
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        retry.assert_called_once()
                        self.assert_success(mall, handler, baseline[0], raw, source, selected)
                        self.case.assert_cold(mall)


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed_method_ids = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed_method_ids.append(test.id())


if __name__ == '__main__':
    if REPORT_PATH.exists():
        raise FileExistsError(f'Refusing to overwrite Phase37 transaction evidence: {REPORT_PATH}')
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', 'native_inventory_store.py',
             'native_items.py', 'gift_cooldowns.py', ROW_SOURCE, POOL_SOURCE, POLICY_SOURCE,
             EVIDENCE_SOURCE, 'static/test_native_gifts.py',
             'static/test_phase31_cached_transactions.py', 'static/test_phase37_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase37CachedTransactions)
    method_ids = [test.id() for test in suite]
    invocation = dict(argv=sys.orig_argv, cwd=str(Path.cwd()))
    started_at = datetime.now().astimezone().isoformat()
    print('PHASE37_COMMAND=' + json.dumps(invocation, ensure_ascii=False), flush=True)
    start = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout, resultclass=RecordedResult).run(suite)
    elapsed = time.perf_counter() - start
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    report = dict(schema='phase37-cached-transactions-v1', invocation=invocation,
        started_at=started_at, finished_at=datetime.now().astimezone().isoformat(),
        elapsed_seconds=elapsed, method_ids=method_ids, passed_method_ids=result.passed_method_ids,
        tests_run=result.testsRun, failures=[dict(test_id=test.id(), traceback=trace) for test, trace in result.failures],
        errors=[dict(test_id=test.id(), traceback=trace) for test, trace in result.errors],
        skipped=[dict(test_id=test.id(), reason=reason) for test, reason in result.skipped],
        coverage=Phase37CachedTransactions.coverage, input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after,
        storage_scope='system TemporaryDirectory', success=result.wasSuccessful() and before == after)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PHASE37_RESULT=' + json.dumps(report, ensure_ascii=False))
    sys.exit(0 if report['success'] else 1)

