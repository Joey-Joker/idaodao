"""阶段33：三种神兵福袋的原分支、独立组和临时档事务回滚。"""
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
SOURCES = {
    2490712: (9925, 5808, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 9),
    2490868: (9963, 375, (13,) * 15 + (10,) * 15 + (5,) * 6),
    2490871: (9968, 585, (35,) * 15 + (12,) * 3 + (8,) * 3),
}
BONUS_REWARDS = (1081501, 1081502, 1081503, 1081601, 1081602, 1081603)


class Phase33CachedTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()
        cls.rows = json.loads((ROOT / ROW_SOURCE).read_bytes())['items']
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
        # 组合复用固定墙钟、真实存档及完整快照夹具，不继承或收集旧方法。
        self.case = phase31_fixture.Phase31CachedTransactions()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base

    def specification(self, source):
        pool_id, total, weights = SOURCES[source]
        row = self.rows[str(source)]
        rule = self.base.gifts['items'][str(source)]
        self.assertEqual((row['min_level'], row['max_level'], row['batch_max'], row['cooldown'],
                          row['active_open'], row['condition'], row['other_effect']),
                         (1, 0, 1, 200, 0, '', f'LuaActorUseRandomBox({pool_id})'))
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', 1, 0, 1, 200, 2, [], []))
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
        self.assertEqual((groups[0]['probability'], groups[0]['rounds'], groups[0]['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in groups[0]['choices']), weights)
        self.assertEqual(len(groups), 2 if source == 2490871 else 1)
        self.assertEqual([choice['grants'][0]['count'] for choice in groups[0]['choices']],
                         [1] * len(weights))
        if source == 2490871:
            self.assertEqual(groups[1], dict(parcel_index=0, group_index=1, rounds=1,
                probability=dict(numerator=5368709, denominator=268435456), total_weight=12,
                choices=[dict(index=index, weight=2, grants=[dict(
                    template_id=tid, count=1, bound=True, binding=0)])
                    for index, tid in enumerate(BONUS_REWARDS)]))
            self.assertEqual([(choice['grants'][0]['template_id'], choice['grants'][0]['count'],
                               choice['grants'][0]['binding']) for choice in groups[0]['choices'][-3:]],
                             [(1801183, 1, 2), (1801184, 1, 2), (1801185, 1, 2)])
        return rule, groups

    def draw(self, handler, source, index=0, *, bonus_index=None, bonus_endpoint='end'):
        _, groups = self.specification(source)
        main = groups[0]
        # 每个主分支的末个权重票；独立组另外覆盖每项的首末两票。
        ticket = sum(choice['weight'] for choice in main['choices'][:index + 1]) - 1
        sequence = [(main['total_weight'], ticket)]
        selected = [(main, main['choices'][index])]
        if source == 2490871:
            extra = groups[1]
            chance = extra['probability']
            sequence.append((chance['denominator'],
                             chance['numerator'] if bonus_index is None else chance['numerator'] - 1))
            if bonus_index is not None:
                choice = extra['choices'][bonus_index]
                extra_ticket = sum(c['weight'] for c in extra['choices'][:bonus_index])
                if bonus_endpoint == 'end':
                    extra_ticket += choice['weight'] - 1
                sequence.append((extra['total_weight'], extra_ticket))
                selected.append((extra, choice))
        position = 0

        def randbelow(bound):
            nonlocal position
            self.assertLess(position, len(sequence), 'Unexpected extra random draw')
            expected_bound, result = sequence[position]
            self.assertEqual(bound, expected_bound)
            position += 1
            return result

        handler.randbelow = Mock(side_effect=randbelow)
        return selected, [call(bound) for bound, _ in sequence]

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
        token = handler._request_token(raw)
        self.assertNotIn(token, before.receipts)
        self.assertEqual(state.receipts, {**before.receipts, token: dict(lines=lines)})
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
        self.assertEqual(opened['weighted_draws'], outcomes)

    def test_all_93_original_main_branches_consume_one_and_deliver_bound_exact_count(self):
        tested = Counter()
        for source in SOURCES:
            _, groups = self.specification(source)
            for choice in groups[0]['choices']:
                with self.subTest(source=source, index=choice['index']):
                    mall, handler = self.case.open(source, f'choice_{choice["index"]}')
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
                    tested[source] += 1
            self.case.assert_cold(mall)
        self.assertEqual(tested, Counter({2490712: 36, 2490868: 36, 2490871: 21}))

    def test_9968_all_six_bonus_choices_at_both_weight_endpoints_and_probability_miss(self):
        source = 2490871
        cases = [(20, index, endpoint) for index in range(6) for endpoint in ('start', 'end')]
        cases.extend([(0, None, 'end'), (20, None, 'end')])
        tested_hits, tested_misses = Counter(), 0
        for number, (index, bonus_index, endpoint) in enumerate(cases):
            with self.subTest(index=index, bonus_index=bonus_index, endpoint=endpoint):
                mall, handler = self.case.open(source, f'bonus_{index}_{bonus_index}_{endpoint}')
                before = deepcopy(mall.store.state)
                raw = fixtures.request(tick=source + number, batch=1)
                selected, calls = self.draw(handler, source, index, bonus_index=bonus_index,
                                             bonus_endpoint=endpoint)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_called_once()
                self.assert_success(mall, handler, before, raw, source, selected)
                actual_bonus = +Counter({tid: stock(mall.store.state)[tid, 1] for tid in BONUS_REWARDS})
                expected_bonus = Counter([BONUS_REWARDS[bonus_index]]) if bonus_index is not None else Counter()
                self.assertEqual(actual_bonus, expected_bonus)
                self.case.assert_cold(mall)
                if bonus_index is None:
                    tested_misses += 1
                else:
                    tested_hits[bonus_index] += 1
        self.assertEqual(tested_hits, Counter({index: 2 for index in range(6)}))
        self.assertEqual(tested_misses, 2)

    def test_9968_bonus_capacity_failure_rolls_back_already_staged_main_reward(self):
        source = 2490871
        mall, handler = self.case.open(source, 'second_group_full', count=1, full=True)
        baseline = self.case.snapshot(mall)
        selected, calls = self.draw(handler, source, bonus_index=5)
        grant, = selected[0][1]['grants']
        with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
             patch.object(mall.store, '_commit', side_effect=AssertionError('Partial reward wrote')) as commit:
            packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
        self.assertEqual(handler.randbelow.call_args_list, calls)
        self.assertEqual(delivery.call_count, 2)
        draft = delivery.call_args_list[0].args[0]
        self.assertEqual(stock(draft)[source, 1], 0)
        self.assertEqual(stock(draft)[grant['template_id'], 1], grant['count'])
        self.assertEqual(stock(draft)[BONUS_REWARDS[5], 1], 0)
        commit.assert_not_called()
        self.case.assert_rejected(mall, packets, baseline)
        self.case.assert_cold(mall)

    def test_original_minimum_level_and_batch_reject_before_random_or_write(self):
        for source in SOURCES:
            for level, batch in ((0, 1), (1, 2)):
                with self.subTest(source=source, level=level, batch=batch):
                    self.specification(source)
                    mall, handler = self.case.open(source, f'limit_{level}_{batch}', level=level)
                    baseline = self.case.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('Invalid use drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('Invalid use wrote')) as commit:
                        packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=batch))
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.case.assert_rejected(mall, packets, baseline)
                    self.case.assert_cold(mall)

    def test_200ms_cooldown_rejects_before_deadline_and_accepts_exact_deadline(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'cooldown')
                self.draw(handler, source)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))), 0)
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

    def test_full_bag_rejects_without_consuming_source_or_committing_any_state(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'full', full=True)
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                baseline = self.case.snapshot(mall)
                _, calls = self.draw(handler, source, bonus_index=5 if source == 2490871 else None)
                with patch.object(mall.store, '_commit', side_effect=AssertionError('Full bag wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_not_called()
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)

    def test_save_failure_rolls_back_complete_state_bytes_and_bag_then_same_request_retries(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.case.open(source, 'io')
                baseline = self.case.snapshot(mall)
                raw = fixtures.request(tick=source, batch=1)
                selected, calls = self.draw(handler, source, bonus_index=5 if source == 2490871 else None)
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('Phase33 temporary save replacement failure')) as write, \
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
                self.assertEqual(draft.gift_ready_at, {source: self.base.now[0] + .2})
                self.assertEqual(draft.gift_pity, baseline[0].gift_pity)
                self.case.assert_rejected(mall, packets, baseline)
                self.case.assert_cold(mall)
                selected, calls = self.draw(handler, source, bonus_index=5 if source == 2490871 else None)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                retry.assert_called_once()
                self.assert_success(mall, handler, baseline[0], raw, source, selected)
                self.case.assert_cold(mall)


if __name__ == '__main__':
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', 'gift_cooldowns.py', ROW_SOURCE,
             POOL_SOURCE, POLICY_SOURCE, 'static/test_native_gifts.py',
             'static/test_phase31_cached_transactions.py', 'static/test_phase33_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase33CachedTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE33_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
