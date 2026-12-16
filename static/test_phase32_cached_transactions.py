"""阶段32：三种神兵福袋的原分支、独立组和临时档事务回滚。"""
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
    2490554: (9900, 8439, (450,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490592: (9906, 5634, (263,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490615: (9912, 5637, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 6),
}


class Phase32CachedTransactions(unittest.TestCase):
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
        self.assertEqual(len(groups), 2 if source == 2490554 else 1)
        if source == 2490554:
            self.assertEqual(groups[1], dict(parcel_index=0, group_index=1, rounds=1,
                probability=dict(numerator=13421773, denominator=134217728), total_weight=1,
                choices=[dict(index=0, weight=1, grants=[dict(
                    template_id=1082001, count=50, bound=True, binding=0)])]))
        if source == 2490615:
            self.assertEqual([choice['grants'][0]['template_id'] for choice in groups[0]['choices'][-3:]],
                             [1081201, 1081202, 1081203])
        return rule, groups

    def draw(self, handler, source, index=0, *, bonus=False):
        _, groups = self.specification(source)
        main = groups[0]
        # 每个分支的末个权重票，含整个池的最后一票。
        ticket = sum(choice['weight'] for choice in main['choices'][:index + 1]) - 1
        sequence = [(main['total_weight'], ticket)]
        selected = [(main, main['choices'][index])]
        if source == 2490554:
            extra = groups[1]
            chance = extra['probability']
            sequence.append((chance['denominator'], chance['numerator'] - 1 if bonus else chance['numerator']))
            if bonus:
                sequence.append((extra['total_weight'], 0))
                selected.append((extra, extra['choices'][0]))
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
        self.assertEqual(tested, Counter({2490554: 30, 2490592: 30, 2490615: 33}))

    def test_9900_bonus_threshold_hit_miss_preserves_both_first_and_last_main_rewards(self):
        source = 2490554
        for index in (0, 29):
            for bonus in (False, True):
                with self.subTest(index=index, bonus=bonus):
                    mall, handler = self.case.open(source, f'bonus_{index}_{bonus}')
                    before = deepcopy(mall.store.state)
                    raw = fixtures.request(tick=source + index, batch=1)
                    selected, calls = self.draw(handler, source, index, bonus=bonus)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    self.assertEqual(handler.randbelow.call_args_list, calls)
                    commit.assert_called_once()
                    self.assert_success(mall, handler, before, raw, source, selected)
                    self.assertEqual(stock(mall.store.state)[1082001, 1], 50 if bonus else 0)
                    self.case.assert_cold(mall)

    def test_9900_second_group_capacity_failure_rolls_back_already_staged_first_reward(self):
        source = 2490554
        mall, handler = self.case.open(source, 'second_group_full', count=1, full=True)
        baseline = self.case.snapshot(mall)
        selected, calls = self.draw(handler, source, bonus=True)
        grant, = selected[0][1]['grants']
        with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
             patch.object(mall.store, '_commit', side_effect=AssertionError('Partial reward wrote')) as commit:
            packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
        self.assertEqual(handler.randbelow.call_args_list, calls)
        self.assertEqual(delivery.call_count, 2)
        draft = delivery.call_args_list[0].args[0]
        self.assertEqual(stock(draft)[source, 1], 0)
        self.assertEqual(stock(draft)[grant['template_id'], 1], grant['count'])
        self.assertEqual(stock(draft)[1082001, 1], 0)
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
                _, calls = self.draw(handler, source, bonus=source == 2490554)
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
                selected, calls = self.draw(handler, source, bonus=source == 2490554)
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('Phase32 temporary save replacement failure')) as write, \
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
                selected, calls = self.draw(handler, source, bonus=source == 2490554)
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
             'static/test_phase31_cached_transactions.py', 'static/test_phase32_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase32CachedTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE32_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
