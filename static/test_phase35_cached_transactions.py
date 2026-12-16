"""阶段35：七源36分支、63种首末票与原始等级/冷却的临时档事务。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from static import test_phase31_cached_transactions as phase31_fixture

fixtures = phase31_fixture.fixtures
stock = phase31_fixture.stock
POOL_SOURCE = phase31_fixture.POOL_SOURCE
POLICY_SOURCE = phase31_fixture.POLICY_SOURCE
ROW_SOURCE = phase31_fixture.ROW_SOURCE
# pool, total weight, per-branch weights, minimum level, cooldown ms, exact script
SOURCES = {
    88302: (217, 3, (1,) * 3, 30, 0, 'LuaActorUseRandomBox(217)'),
    1801057: (9953, 3, (1,) * 3, 1, 200, 'LuaActorUseRandomBox(9953);'),
    1801058: (9954, 3, (1,) * 3, 1, 200, 'LuaActorUseRandomBox(9954);'),
    2460008: (9952, 30, (10,) * 3, 1, 200, 'LuaActorUseRandomBox(9952)'),
    2490542: (9895, 30, (10,) * 3, 1, 200, 'LuaActorUseRandomBox(9895)'),
    2490667: (9919, 1425, (100,) * 12 + (50,) * 3 + (25,) * 3,
              1, 200, 'LuaActorUseRandomBox(9919)'),
    2490757: (9894, 6, (2,) * 3, 1, 200, 'LuaActorUseRandomBox(9894)'),
}


class Phase35CachedTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()
        raw = (ROOT / ROW_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499':
            raise AssertionError('Original gift row resource changed')
        cls.rows = json.loads(raw)['items']
        raw = (ROOT / POOL_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13':
            raise AssertionError('Original NPC pool resource changed')
        cls.pools = {pool['m_nId']: pool for pool in json.loads(raw)
                     if pool['m_nId'] in {definition[0] for definition in SOURCES.values()}}
        raw = (ROOT / POLICY_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != '6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb':
            raise AssertionError('Original item policy resource changed')
        cls.policies = json.loads(raw)

    def setUp(self):
        # 组合使用固定墙钟与真实临时档夹具，不继承或收集旧测试。
        self.case = phase31_fixture.Phase31CachedTransactions()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base

    def specification(self, source):
        pool_id, total, weights, minimum, cooldown, script = SOURCES[source]
        row = self.rows[str(source)]
        rule = self.base.gifts['items'][str(source)]
        self.assertEqual((row['min_level'], row['max_level'], row['batch_max'], row['cooldown'],
                          row['active_open'], row['condition'], row['other_effect'], row['use_num']),
                         (minimum, 0, 1, cooldown, 0, '', script, 1))
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', minimum, 0, 1, cooldown, 2, [], []))
        self.assertEqual(self.policies[str(source)]['binding'], 2)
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
                    choices.append(dict(index=index, weight=node['m_nWeight'], grants=[dict(
                        template_id=tid, count=node['m_nCount'], bound=bound,
                        binding=self.policies[str(tid)]['binding'])]))
                groups.append(dict(parcel_index=pi, group_index=gi, rounds=group['m_nRound'],
                    probability=dict(numerator=numerator, denominator=denominator),
                    total_weight=sum(choice['weight'] for choice in choices), choices=choices))
        self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=groups)])
        self.assertEqual(len(groups), 1)
        self.assertEqual((groups[0]['probability'], groups[0]['rounds'], groups[0]['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in groups[0]['choices']), weights)
        self.assertEqual([choice['grants'][0]['count'] for choice in groups[0]['choices']],
                         [1] * len(weights))
        return rule, groups

    def draw(self, handler, source, index=0, *, endpoint='end'):
        _, groups = self.specification(source)
        group, = groups
        choice = group['choices'][index]
        ticket = sum(c['weight'] for c in group['choices'][:index])
        if endpoint == 'end':
            ticket += choice['weight'] - 1

        def randbelow(bound):
            self.assertEqual(bound, group['total_weight'])
            return ticket

        handler.randbelow = Mock(side_effect=randbelow)
        return [(group, choice)], [call(group['total_weight'])]

    def assert_success(self, mall, handler, before, raw, source, selected):
        state = mall.store.state
        expected_stock = stock(before)
        expected_stock[source, 1] -= 1
        lines, outcomes = [], []
        for index, (group, choice) in enumerate(selected):
            grant, = choice['grants']
            flags = int(grant['bound'] or grant['binding'] == 2)
            expected_stock[grant['template_id'], flags] += grant['count']
            lines.append(dict(product_id=f'use.{source}.1.{index}', template_id=grant['template_id'],
                pack_count=grant['count'], currency='points', unit_price=0, flags=flags,
                purchase_limit=None, quantity=1))
            outcomes.append(dict(pool_id=SOURCES[source][0], parcel_index=group['parcel_index'],
                                 group_index=group['group_index'], item_index=choice['index']))
        self.assertEqual(stock(state), +expected_stock)
        current = {item.guid: item for item in state.items}
        for item in before.items:
            if item.template_id == source:
                if item.count == 1:
                    self.assertNotIn(item.guid, current)
                else:
                    self.assertEqual(current[item.guid], replace(item, count=item.count - 1))
            else:
                self.assertEqual(current[item.guid], item)
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in state.items})
        token = handler._request_token(raw)
        self.assertNotIn(token, before.receipts)
        self.assertEqual(state.receipts, {**before.receipts, token: dict(lines=lines)})
        ready = {tid: deadline for tid, deadline in before.gift_ready_at.items() if deadline > self.base.now[0]}
        if SOURCES[source][4]:
            ready[source] = self.base.now[0] + SOURCES[source][4] / 1000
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
        self.assertEqual(opened['weighted_draws'], outcomes)
        self.assertEqual((opened['template_id'], opened['consumed']), (source, 1))

    def test_all_36_original_branches_at_63_distinct_weight_endpoints_consume_and_deliver(self):
        tested = Counter()
        branches = set()
        for source in SOURCES:
            _, groups = self.specification(source)
            for choice in groups[0]['choices']:
                # 权重1时首末为同一票，只执行一次真实事务。
                endpoints = ('start',) if choice['weight'] == 1 else ('start', 'end')
                for endpoint in endpoints:
                    with self.subTest(source=source, index=choice['index'], endpoint=endpoint):
                        mall, handler = self.case.open(source, f'choice_{choice["index"]}_{endpoint}',
                                                       level=SOURCES[source][3])
                        before = deepcopy(mall.store.state)
                        raw = fixtures.request(tick=source + choice['index'], batch=1)
                        selected, calls = self.draw(handler, source, choice['index'], endpoint=endpoint)
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(fixtures.error(packets), 0)
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        commit.assert_called_once()
                        self.assertEqual(commit.call_args.args[0], mall.store.state)
                        self.assert_success(mall, handler, before, raw, source, selected)
                        tested[source] += 1
                        branches.add((source, choice['index']))
            self.case.assert_cold(mall)
        self.assertEqual(tested, Counter({88302: 3, 1801057: 3, 1801058: 3, 2460008: 6,
                                         2490542: 6, 2490667: 36, 2490757: 6}))
        self.assertEqual(len(branches), 36)
        self.assertEqual(sum(tested.values()), 63)

    def test_original_minimum_level_boundary_and_batch_one_contract(self):
        for source in SOURCES:
            minimum = SOURCES[source][3]
            with self.subTest(source=source, guard='minimum_level'):
                self.specification(source)
                mall, handler = self.case.open(source, 'level', level=minimum - 1)
                baseline = self.case.snapshot(mall)
                raw = fixtures.request(tick=source, batch=1)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('Low level drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('Low level wrote')) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                rng.assert_not_called()
                commit.assert_not_called()
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)
                # 88302是29拒绝/30接受，其余六源是0拒绝/1接受；复用失败请求。
                handler.role = dict(handler.role, level=minimum)
                selected, calls = self.draw(handler, source)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_called_once()
                self.assert_success(mall, handler, baseline[0], raw, source, selected)
                self.case.assert_cold(mall)
            with self.subTest(source=source, guard='batch'):
                mall, handler = self.case.open(source, 'batch', level=minimum)
                baseline = self.case.snapshot(mall)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('Batch two drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('Batch two wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=2))
                rng.assert_not_called()
                commit.assert_not_called()
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)

    def test_zero_cooldown_accepts_distinct_requests_without_advancing_either_clock(self):
        source = 88302
        mall, handler = self.case.open(source, 'zero_cooldown', level=30)
        instant = (self.base.now[0], self.case.wall_clock())
        tokens = []
        for offset, index in enumerate((0, 2)):
            before = deepcopy(mall.store.state)
            raw = fixtures.request(tick=source + offset, batch=1)
            tokens.append(handler._request_token(raw))
            selected, calls = self.draw(handler, source, index)
            with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                packets = handler.handle_request(0x3e80, raw)
            self.assertEqual(fixtures.error(packets), 0)
            self.assertEqual(handler.randbelow.call_args_list, calls)
            commit.assert_called_once()
            self.assert_success(mall, handler, before, raw, source, selected)
            self.assertEqual(mall.store.state.gift_ready_at, {})
            self.assertEqual((self.base.now[0], self.case.wall_clock()), instant)
        self.assertNotEqual(*tokens)
        self.assertEqual(len(mall.store.state.receipts), 2)
        self.assertEqual(stock(mall.store.state)[source, 1], 1)
        self.case.assert_cold(mall)

    def test_other_six_200ms_cooldowns_reject_before_and_accept_at_exact_deadline(self):
        tested = set()
        for source in SOURCES:
            if SOURCES[source][4] == 0:
                continue
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'cooldown', level=SOURCES[source][3])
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
                self.assertEqual(mall.store.state.gift_ready_at, {source: deadline})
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
                selected, calls = self.draw(handler, source, len(SOURCES[source][2]) - 1)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, second)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_called_once()
                self.assert_success(mall, handler, before, second, source, selected)
                self.case.assert_cold(mall)
                tested.add(source)
        self.assertEqual(tested, set(SOURCES) - {88302})

    def test_full_bag_rejects_without_consuming_source_or_committing_any_state(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'full', full=True, level=SOURCES[source][3])
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                baseline = self.case.snapshot(mall)
                _, calls = self.draw(handler, source)
                with patch.object(mall.store, '_commit', side_effect=AssertionError('Full bag wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_not_called()
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)

    def test_last_source_in_full_bag_releases_exactly_one_reward_slot(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'last_box', count=1, full=True,
                                               level=SOURCES[source][3])
                before = deepcopy(mall.store.state)
                self.assertEqual(len(before.items), before.bag_slots)
                raw = fixtures.request(tick=source, batch=1)
                selected, calls = self.draw(handler, source, len(SOURCES[source][2]) - 1)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_called_once()
                self.assert_success(mall, handler, before, raw, source, selected)
                grant, = selected[0][1]['grants']
                replacement = mall.items.bag.items[2, 7]
                self.assertEqual((replacement.template_id, replacement.count, replacement.flags),
                                 (grant['template_id'], grant['count'], 1))
                self.assertEqual(len(mall.store.state.items), before.bag_slots)
                self.assertFalse(any(item.template_id == source for item in mall.store.state.items))
                self.case.assert_cold(mall)

    def test_save_failure_rolls_back_complete_state_bytes_and_bag_then_same_request_retries(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'io', level=SOURCES[source][3])
                baseline = self.case.snapshot(mall)
                raw = fixtures.request(tick=source, batch=1)
                selected, calls = self.draw(handler, source)
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('Phase35 temporary save replacement failure')) as write, \
                     patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                write.assert_called_once()
                commit.assert_called_once()
                self.assertEqual(handler.randbelow.call_args_list, calls)
                draft = commit.call_args.args[0]
                self.assertIn(handler._request_token(raw), draft.receipts)
                self.assertEqual(stock(draft)[source, 1], stock(baseline[0])[source, 1] - 1)
                for _, choice in selected:
                    grant, = choice['grants']
                    self.assertEqual(stock(draft)[grant['template_id'], 1], grant['count'])
                ready = {source: self.base.now[0] + .2} if SOURCES[source][4] else {}
                self.assertEqual(draft.gift_ready_at, ready)
                self.assertEqual(draft.gift_pity, baseline[0].gift_pity)
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)
                selected, calls = self.draw(handler, source)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                retry.assert_called_once()
                self.assert_success(mall, handler, baseline[0], raw, source, selected)
                self.case.assert_cold(mall)


if __name__ == '__main__':
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', 'native_inventory_store.py',
             'gift_cooldowns.py', ROW_SOURCE, POOL_SOURCE, POLICY_SOURCE, 'static/test_native_gifts.py',
             'static/test_phase31_cached_transactions.py', 'static/test_phase35_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase35CachedTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE35_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
