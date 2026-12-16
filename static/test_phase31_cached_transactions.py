"""阶段31：三种原客户端缓存池礼包的真实临时档事务与原子回滚。"""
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

from native_items import NormalItem
from native_purchase_store import PurchaseStore
from static import test_native_gifts as fixtures


SOURCES = {1801200: (9980, 3, 0), 1001234: (30074, 15, 200),
           2490380: (9883, 30, 200)}
POOL_SOURCE = 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
POLICY_SOURCE = 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
ROW_SOURCE = 'static/gifts/item_gift_rows.json'
WALL_ORIGIN = 1795824000.0


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags] += item.count
    return result


class Phase31CachedTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()
        cls.rows = json.loads((ROOT / ROW_SOURCE).read_bytes())['items']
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
        self.base = fixtures.GiftTests()
        with patch('native_mall.PurchaseStore', side_effect=self.store):
            self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.root = self.base.root

    def wall_clock(self):
        return WALL_ORIGIN + self.base.now[0]

    def store(self, *args, **kwargs):
        return PurchaseStore(*args, wall_clock=self.wall_clock, **kwargs)

    def attach(self, initial=None, *, level=1):
        with patch('native_mall.PurchaseStore', side_effect=self.store):
            mall = self.base.attach(initial)
        return mall, self.base.handler_for(mall, dict(fixtures.ROLE, level=level))

    def open(self, source, label, *, count=3, full=False, level=1):
        self.base.root = self.root / f'{source}_{label}'
        self.base.root.mkdir()
        initial = [NormalItem(source, 5, count, 7, flags=1)]
        if full:
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot != 7)
        mall, handler = self.attach(initial, level=level)
        proposed = deepcopy(mall.store.state)
        proposed.gift_pity = {'65003': [3, 2], '65004': [7, 4], '65005': [19, 5]}
        mall.store._commit(proposed)
        mall._restore()
        return mall, handler

    def specification(self, source):
        pool_id, size, cooldown = SOURCES[source]
        row = self.rows[str(source)]
        rule = self.base.gifts['items'][str(source)]
        self.assertEqual((row['min_level'], row['max_level'], row['batch_max'],
                          row['cooldown'], row['active_open'], row['condition'], row['other_effect']),
                         (1, 0, 1, cooldown, 0, '', f'LuaActorUseRandomBox({pool_id})'))
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', 1, 0, 1, cooldown, 2, [], []))
        self.assertEqual(self.policies[str(source)]['binding'], 2)
        original = self.pools[pool_id]
        expected_groups = []
        for pi, parcel in enumerate(original['m_vecNpcDropParcels']):
            for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                numerator, denominator = float(group['m_fPosibility']).as_integer_ratio()
                choices = []
                for index, node in enumerate(group['m_vecNpcDropItems']):
                    self.assertEqual(node['m_enType'], 0)
                    tid = node['m_nItemId']
                    bound = bool(original['m_bBound'] or parcel['m_bBound'] or
                                 group['m_bBound'] or node['m_bBound'])
                    grant = dict(template_id=tid, count=node['m_nCount'], bound=bound,
                                 binding=self.policies[str(tid)]['binding'])
                    self.assertIs(bound, True)
                    choices.append(dict(index=index, weight=node['m_nWeight'], grants=[grant]))
                expected_groups.append(dict(parcel_index=pi, group_index=gi,
                    probability=dict(numerator=numerator, denominator=denominator),
                    rounds=group['m_nRound'], total_weight=sum(c['weight'] for c in choices),
                    choices=choices))
        self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=expected_groups)])
        main = expected_groups[0]
        self.assertEqual((main['probability'], main['rounds'], len(main['choices'])),
                         (dict(numerator=1, denominator=1), 1, size))
        if source == 2490380:
            self.assertEqual([c['weight'] for c in main['choices']],
                             [450] * 15 + [100] * 6 + [25] * 6 + [10] * 3)
            self.assertEqual(len(expected_groups), 2)
            bonus = expected_groups[1]
            self.assertEqual((bonus['probability'], bonus['rounds'], bonus['total_weight']),
                             (dict(numerator=13421773, denominator=134217728), 1, 1))
            self.assertEqual(bonus['choices'], [dict(index=0, weight=1, grants=[dict(
                template_id=1082001, count=50, bound=True, binding=0)])])
        else:
            self.assertEqual(len(expected_groups), 1)
            self.assertEqual([c['weight'] for c in main['choices']], [1] * size)
        return rule, expected_groups

    def draw(self, handler, source, index=0, *, endpoint='start', bonus=False):
        _, groups = self.specification(source)
        main = groups[0]
        start = sum(c['weight'] for c in main['choices'][:index])
        ticket = start if endpoint == 'start' else start + main['choices'][index]['weight'] - 1
        expected_calls = [(main['total_weight'], ticket)]
        selected = [(main, main['choices'][index])]
        if source == 2490380:
            extra = groups[1]
            chance = extra['probability']
            expected_calls.append((chance['denominator'], chance['numerator'] - 1 if bonus else chance['numerator']))
            if bonus:
                expected_calls.append((extra['total_weight'], 0))
                selected.append((extra, extra['choices'][0]))
        position = 0

        def randbelow(bound):
            nonlocal position
            self.assertLess(position, len(expected_calls), 'Unexpected extra random draw')
            expected_bound, result = expected_calls[position]
            self.assertEqual(bound, expected_bound)
            position += 1
            return result

        handler.randbelow = Mock(side_effect=randbelow)
        return selected, [call(bound) for bound, _ in expected_calls]

    def snapshot(self, mall):
        files = {str(path.relative_to(mall.store.path.parent)): path.read_bytes()
                 for path in mall.store.path.parent.rglob('*') if path.is_file()}
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.persisted_sha256, files)

    def assert_cold(self, mall):
        cold, _ = self.attach()
        actual, expected = deepcopy(cold.store.state), deepcopy(mall.store.state)
        # 保存编码按槽位排序；只规范列表顺序，比较所有状态字段与完整物品。
        actual.items.sort(key=lambda item: item.guid)
        expected.items.sort(key=lambda item: item.guid)
        self.assertEqual(actual, expected)
        self.assertEqual(cold.items.bag.items, mall.items.bag.items)
        self.assertEqual(cold.store.persisted_sha256, mall.store.persisted_sha256)
        self.assertEqual(cold.store.path.read_bytes(), mall.store.path.read_bytes())

    def assert_rejected(self, mall, packets, baseline):
        self.assertEqual([fixtures.op(packet) for packet in packets], [0x3e81])
        self.assertEqual(fixtures.error(packets), -120008)
        self.assertEqual(self.snapshot(mall), baseline)

    def assert_success(self, mall, handler, before, raw, source, selected):
        rule, _ = self.specification(source)
        state = mall.store.state
        expected_stock = stock(before)
        expected_stock[source, 1] -= 1
        expected_lines, outcomes = [], []
        for index, (group, choice) in enumerate(selected):
            grant, = choice['grants']
            flags = int(grant['bound'] or grant['binding'] == 2)
            expected_stock[grant['template_id'], flags] += grant['count']
            expected_lines.append(dict(product_id=f'use.{source}.1.{index}',
                template_id=grant['template_id'], pack_count=grant['count'], currency='points',
                unit_price=0, flags=flags, purchase_limit=None, quantity=1))
            outcomes.append(dict(pool_id=SOURCES[source][0], parcel_index=group['parcel_index'],
                                 group_index=group['group_index'], item_index=choice['index']))
        self.assertEqual(stock(state), +expected_stock)
        previous_items = {item.guid: item for item in before.items}
        current_items = {item.guid: item for item in state.items}
        for guid, item in previous_items.items():
            if item.template_id == source:
                if item.count == 1:
                    self.assertNotIn(guid, current_items)
                else:
                    self.assertEqual(current_items[guid], replace(item, count=item.count - 1))
            else:
                self.assertEqual(current_items[guid], item)
        token = handler._request_token(raw)
        self.assertNotIn(token, before.receipts)
        self.assertEqual(state.receipts, dict(before.receipts, **{token: dict(lines=expected_lines)}))
        ready = {tid: deadline for tid, deadline in before.gift_ready_at.items() if deadline > self.base.now[0]}
        if rule['cooldown_ms']:
            ready[source] = self.base.now[0] + rule['cooldown_ms'] / 1000
        self.assertEqual(state.gift_ready_at, ready)
        untouched = deepcopy(state)
        for field in ('items', 'next_guid', 'receipts', 'gift_ready_at'):
            setattr(untouched, field, deepcopy(getattr(before, field)))
        self.assertEqual(untouched, before)
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['saved_at'], self.wall_clock())
        self.assertEqual(saved['receipts'], state.receipts)
        self.assertEqual(saved['gift_pity'], state.gift_pity)
        self.assertEqual(set(saved['gift_cooldowns']), {str(tid) for tid in ready})
        for tid, deadline in ready.items():
            self.assertAlmostEqual(saved['gift_cooldowns'][str(tid)] - saved['saved_at'],
                                   deadline - self.base.now[0], places=5)
        opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
        self.assertEqual(opened['weighted_draws'], outcomes)

    def test_three_xinfa_and_fifteen_shenbing_choices_deliver_original_bound_rewards(self):
        tested = Counter()
        for source in (1801200, 1001234):
            _, groups = self.specification(source)
            for choice in groups[0]['choices']:
                with self.subTest(source=source, choice=choice['index']):
                    mall, handler = self.open(source, f'choice_{choice["index"]}')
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
                    self.assert_cold(mall)
                    tested[source] += 1
        self.assertEqual(tested, Counter({1801200: 3, 1001234: 15}))

    def test_lucky_bag_first_last_weight_endpoints_and_independent_bonus_hit_miss(self):
        source = 2490380
        tested = 0
        for index in (0, 29):
            for endpoint in ('start', 'end'):
                for bonus in (False, True):
                    with self.subTest(index=index, endpoint=endpoint, bonus=bonus):
                        mall, handler = self.open(source, f'{index}_{endpoint}_{bonus}')
                        before = deepcopy(mall.store.state)
                        raw = fixtures.request(tick=source + tested, batch=1)
                        selected, calls = self.draw(handler, source, index, endpoint=endpoint, bonus=bonus)
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(fixtures.error(packets), 0)
                        self.assertEqual(handler.randbelow.call_args_list, calls)
                        commit.assert_called_once()
                        self.assertEqual(commit.call_args.args[0], mall.store.state)
                        self.assert_success(mall, handler, before, raw, source, selected)
                        self.assertEqual(stock(mall.store.state)[1082001, 1], 50 if bonus else 0)
                        self.assert_cold(mall)
                        tested += 1
        self.assertEqual(tested, 8)

    def test_level_below_original_minimum_rejects_without_random_or_write(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.specification(source)
                mall, handler = self.open(source, 'level', level=0)
                baseline = self.snapshot(mall)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('Low level drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('Low level wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
                rng.assert_not_called()
                commit.assert_not_called()
                self.assert_rejected(mall, packets, baseline)
                self.assert_cold(mall)

    def test_batch_two_rejects_without_random_or_write_for_all_sources(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.specification(source)
                mall, handler = self.open(source, 'batch')
                baseline = self.snapshot(mall)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('Invalid batch drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('Invalid batch wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=2))
                rng.assert_not_called()
                commit.assert_not_called()
                self.assert_rejected(mall, packets, baseline)
                self.assert_cold(mall)

    def test_full_bag_rejects_and_retains_complete_state_for_all_sources(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.open(source, 'full', full=True)
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                baseline = self.snapshot(mall)
                _, calls = self.draw(handler, source, bonus=source == 2490380)
                with patch.object(mall.store, '_commit', side_effect=AssertionError('Full bag wrote')) as commit:
                    packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_not_called()
                self.assert_rejected(mall, packets, baseline)
                self.assert_cold(mall)

    def test_bonus_capacity_failure_discards_main_reward_already_staged(self):
        source = 2490380
        mall, handler = self.open(source, 'bonus_full', count=1, full=True)
        baseline = self.snapshot(mall)
        selected, calls = self.draw(handler, source, bonus=True)
        grant, = selected[0][1]['grants']
        with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
             patch.object(mall.store, '_commit', side_effect=AssertionError('Partial reward wrote')) as commit:
            packets = handler.handle_request(0x3e80, fixtures.request(tick=source, batch=1))
        self.assertEqual(handler.randbelow.call_args_list, calls)
        self.assertEqual(delivery.call_count, 2)
        draft = delivery.call_args_list[0].args[0]
        self.assertEqual(stock(draft)[grant['template_id'], 1], grant['count'])
        self.assertEqual(stock(draft)[source, 1], 0)
        self.assertEqual(stock(draft)[1082001, 1], 0)
        commit.assert_not_called()
        self.assert_rejected(mall, packets, baseline)
        self.assert_cold(mall)

    def test_replace_failure_rolls_back_whole_draft_and_same_request_can_retry(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.open(source, 'io')
                baseline = self.snapshot(mall)
                raw = fixtures.request(tick=source, batch=1)
                selected, calls = self.draw(handler, source, bonus=source == 2490380)
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('Phase31 temporary save replacement failure')) as write, \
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
                self.assertEqual(draft.gift_pity, baseline[0].gift_pity)
                expected_ready = ({source: self.base.now[0] + SOURCES[source][2] / 1000}
                                  if SOURCES[source][2] else {})
                self.assertEqual(draft.gift_ready_at, expected_ready)
                self.assert_rejected(mall, packets, baseline)
                self.assert_cold(mall)
                selected, calls = self.draw(handler, source, bonus=source == 2490380)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(fixtures.error(packets), 0)
                retry.assert_called_once()
                self.assertEqual(handler.randbelow.call_args_list, calls)
                self.assert_success(mall, handler, baseline[0], raw, source, selected)
                self.assert_cold(mall)

    def test_original_zero_and_200ms_cooldowns_keep_their_exact_boundaries(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler = self.open(source, 'cooldown')
                first = fixtures.request(tick=source, batch=1)
                self.draw(handler, source)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, first)), 0)
                second = fixtures.request(tick=source + 1, batch=1)
                cooldown = SOURCES[source][2]
                if cooldown:
                    deadline = self.base.now[0] + .2
                    self.assertEqual(mall.store.state.gift_ready_at[source], deadline)
                    self.base.now[0] = deadline - .001
                    baseline = self.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('Cooldown drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('Cooldown wrote')) as commit:
                        packets = handler.handle_request(0x3e80, second)
                    rng.assert_not_called()
                    commit.assert_not_called()
                    self.assert_rejected(mall, packets, baseline)
                    self.base.now[0] = deadline
                else:
                    self.assertEqual(mall.store.state.gift_ready_at, {})
                before = deepcopy(mall.store.state)
                selected, calls = self.draw(handler, source, SOURCES[source][1] - 1)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, second)
                self.assertEqual(fixtures.error(packets), 0)
                self.assertEqual(handler.randbelow.call_args_list, calls)
                commit.assert_called_once()
                self.assert_success(mall, handler, before, second, source, selected)
                self.assert_cold(mall)


if __name__ == '__main__':
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', 'gift_cooldowns.py', ROW_SOURCE,
             POOL_SOURCE, POLICY_SOURCE, 'static/test_phase31_cached_transactions.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase31CachedTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE31_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
