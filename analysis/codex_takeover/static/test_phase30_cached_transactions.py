"""三种新增缓存池礼包：原分支发奖、容量、冷却和临时档原子回滚。"""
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
from native_purchase_store import PurchaseStore
from static import test_native_gifts as gifts_fixture
from static import test_phase28_gift_transactions as transactions_fixture


SOURCES = {1000724: (9517, 31, 200), 1000725: (9518, 16, 200), 2490098: (9782, 6, 50)}
POOL_SOURCE = 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
POLICY_SOURCE = 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags] += item.count
    return result


class CachedGiftTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        transactions_fixture.Phase28GiftTransactions.setUpClass()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.pools = {pool['m_nId']: pool for pool in json.loads((ROOT / POOL_SOURCE).read_bytes())
                     if pool['m_nId'] in {spec[0] for spec in SOURCES.values()}}
        cls.policies = json.loads((ROOT / POLICY_SOURCE).read_bytes())

    def setUp(self):
        self.transaction = transactions_fixture.Phase28GiftTransactions()
        self.transaction.setUp()
        self.addCleanup(self.transaction.doCleanups)
        self.base = self.transaction.base
        self.root = self.base.root
        self.wall_origin = time.time() - self.base.now[0]

    def rule_and_choices(self, source):
        pool_id, size, cooldown = SOURCES[source]
        rule = self.base.gifts['items'][str(source)]
        row = self.rows[str(source)]
        self.assertEqual((row['min_level'], row['batch_max'], row['cooldown'], row['other_effect']),
                         (1, 1, cooldown, f'LuaActorUseRandomBox({pool_id})'))
        self.assertEqual((rule['mode'], rule['min_level'], rule['batch_max'], rule['cooldown_ms']),
                         ('native_cached_random', 1, 1, cooldown))
        self.assertEqual(rule['binding'], self.policies[str(source)]['binding'])
        self.assertEqual(rule['grants'], [])
        self.assertEqual(rule['wallet_grants'], [])
        compiled_pool, = rule['cached_pools']
        group, = compiled_pool['groups']
        self.assertEqual(compiled_pool['pool_id'], pool_id)
        self.assertEqual((group['probability'], group['rounds'], len(group['choices'])),
                         (dict(numerator=1, denominator=1), 1, size))
        original = self.pools[pool_id]
        parcel, = original['m_vecNpcDropParcels']
        raw_group, = parcel['m_vecNpcDropItemGroups']
        self.assertEqual((raw_group['m_fPosibility'], raw_group['m_nRound']), (1, 1))
        self.assertEqual(len(raw_group['m_vecNpcDropItems']), size)
        choices, start = [], 0
        for index, (node, compiled) in enumerate(zip(raw_group['m_vecNpcDropItems'],
                                                   group['choices'], strict=True)):
            self.assertEqual(node['m_enType'], 0)
            tid, count, weight = node['m_nItemId'], node['m_nCount'], node['m_nWeight']
            bound = bool(original['m_bBound'] or parcel['m_bBound'] or
                         raw_group['m_bBound'] or node['m_bBound'])
            binding = self.policies[str(tid)]['binding']
            grant = dict(template_id=tid, count=count, bound=bound, binding=binding)
            self.assertEqual((compiled['index'], compiled['weight'], compiled['grants']),
                             (index, weight, [grant]))
            choices.append(dict(index=index, grant=grant, flags=int(bound or binding == 2),
                                start=start, end=start + weight - 1))
            start += weight
        self.assertEqual(group['total_weight'], start)
        return rule, choices, start

    def attach(self, initial=None):
        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: self.wall_origin + self.base.now[0], **kwargs)
        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = self.base.attach(initial)
        return mall, self.base.handler_for(mall)

    def open(self, source, label, *, count=3, full=False, target_stack=None):
        self.base.root = self.root / f'{source}_{label}'
        self.base.root.mkdir()
        flags = int(self.policies[str(source)]['binding'] in (1, 2))
        initial = [NormalItem(source, 5, count, 7, flags=flags)]
        if full:
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot != 7 and not (target_stack and slot == 0))
        if target_stack is not None:
            initial.append(target_stack)
        mall, handler = self.attach(initial)
        proposed = deepcopy(mall.store.state)
        proposed.gift_pity = {'65003': [3, 2], '65004': [7, 4], '65005': [19, 5]}
        mall.store._commit(proposed)
        mall._restore()
        return mall, handler

    def snapshot(self, mall):
        return self.transaction.snapshot(mall)

    def assert_cold(self, mall):
        cold, _ = self.attach()
        self.transaction.assert_cold(cold, mall)
        self.assertEqual(cold.store.state.gift_ready_at, mall.store.state.gift_ready_at)
        self.assertEqual(cold.store.state.treasure_gift_draws, mall.store.state.treasure_gift_draws)

    def set_rng(self, handler, total, ticket):
        def draw(bound):
            self.assertEqual(bound, total)
            return ticket
        handler.randbelow = Mock(side_effect=draw)

    def assert_success(self, mall, handler, before, raw, source, choice):
        rule, _, _ = self.rule_and_choices(source)
        state = mall.store.state
        grant, flags = choice['grant'], choice['flags']
        expected = stock(before)
        source_flags = int(rule['binding'] in (1, 2))
        expected[source, source_flags] -= 1
        expected[grant['template_id'], flags] += grant['count']
        self.assertEqual(stock(state), +expected)
        self.assertEqual(state.wallets, before.wallets)
        self.assertEqual(state.gift_pity, before.gift_pity)
        self.assertEqual(state.treasure_gift_draws, before.treasure_gift_draws)
        cooldown = rule['cooldown_ms'] / 1000
        self.assertEqual(state.gift_ready_at, {source: self.base.now[0] + cooldown})
        token = handler._request_token(raw)
        self.assertEqual(set(state.receipts) - set(before.receipts), {token})
        for old_token, receipt in before.receipts.items():
            self.assertEqual(state.receipts[old_token], receipt)
        line, = mall.store._receipt_lines(state.receipts[token])
        self.assertEqual((line['product_id'], line['template_id'], line['pack_count'],
                          line['quantity'], line['flags'], line['unit_price']),
                         (f'use.{source}.{source_flags}.0', grant['template_id'], grant['count'], 1, flags, 0))
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], state.receipts)
        self.assertEqual(saved['gift_pity'], state.gift_pity)
        self.assertAlmostEqual(saved['gift_cooldowns'][str(source)] - saved['saved_at'], cooldown, places=5)

    def test_every_original_blue_purple_and_dye_choice_endpoint_delivers_exact_count_and_binding(self):
        tested = Counter()
        for source in SOURCES:
            _, choices, total = self.rule_and_choices(source)
            for choice in choices:
                for ticket in sorted({choice['start'], choice['end']}):
                    with self.subTest(source=source, choice=choice['index'], ticket=ticket):
                        mall, handler = self.open(source, f'choice_{choice["index"]}_{ticket}')
                        before = deepcopy(mall.store.state)
                        raw = gifts_fixture.request(tick=source + ticket, batch=1)
                        self.set_rng(handler, total, ticket)
                        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                            packets = handler.handle_request(0x3e80, raw)
                        self.assertEqual(gifts_fixture.error(packets), 0)
                        handler.randbelow.assert_called_once_with(total)
                        commit.assert_called_once()
                        self.assert_success(mall, handler, before, raw, source, choice)
                        self.assertEqual(stock(commit.call_args.args[0]), stock(mall.store.state))
                        opened = next(fields for event, fields in reversed(self.base.events) if event == 'gift_opened')
                        self.assertEqual(opened['weighted_draws'], [dict(
                            pool_id=SOURCES[source][0], parcel_index=0, group_index=0, item_index=choice['index'])])
                        tested[source] += 1
        self.assertEqual(tested, Counter({1000724: 31, 1000725: 16, 2490098: 12}))

    def test_full_bag_retains_each_source_and_does_not_commit_or_advance_state(self):
        for source in SOURCES:
            with self.subTest(source=source):
                _, choices, total = self.rule_and_choices(source)
                choice = max(choices, key=lambda item: item['grant']['count'])
                mall, handler = self.open(source, 'full', full=True)
                self.assertEqual(len(mall.store.state.items), mall.store.state.bag_slots)
                baseline = self.snapshot(mall)
                raw = gifts_fixture.request(tick=source + 1, batch=1)
                self.set_rng(handler, total, choice['start'])
                with patch.object(mall.store, '_commit', side_effect=AssertionError('full bag wrote')) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual([gifts_fixture.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(gifts_fixture.error(packets), -120008)
                handler.randbelow.assert_called_once_with(total)
                commit.assert_not_called()
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)

    def test_last_box_releases_its_only_reward_slot_and_persists(self):
        for source in SOURCES:
            with self.subTest(source=source):
                _, choices, total = self.rule_and_choices(source)
                choice = max(choices, key=lambda item: item['grant']['count'])
                mall, handler = self.open(source, 'last', count=1, full=True)
                before = deepcopy(mall.store.state)
                self.assertEqual(len(before.items), before.bag_slots)
                raw = gifts_fixture.request(tick=source + 2, batch=1)
                self.set_rng(handler, total, choice['end'])
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), 0)
                commit.assert_called_once()
                self.assert_success(mall, handler, before, raw, source, choice)
                replacement = mall.items.bag.items[2, 7]
                self.assertEqual((replacement.template_id, replacement.count, replacement.flags),
                                 (choice['grant']['template_id'], choice['grant']['count'], choice['flags']))
                self.assertFalse(any(item.template_id == source for item in mall.store.state.items))
                self.assertEqual(len(mall.store.state.items), before.bag_slots)
                self.assert_cold(mall)

    def test_replace_failure_rolls_back_complete_draft_then_same_request_retries_once(self):
        for source in SOURCES:
            with self.subTest(source=source):
                _, choices, total = self.rule_and_choices(source)
                choice = max(choices, key=lambda item: item['grant']['count'])
                mall, handler = self.open(source, 'io')
                baseline = self.snapshot(mall)
                raw = gifts_fixture.request(tick=source + 3, batch=1)
                self.set_rng(handler, total, choice['start'])
                with patch('native_inventory_store.atomic_replace',
                           side_effect=OSError('phase30 temporary save replacement failure')) as write, \
                     patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual([gifts_fixture.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(gifts_fixture.error(packets), -120008)
                write.assert_called_once()
                commit.assert_called_once()
                handler.randbelow.assert_called_once_with(total)
                draft = commit.call_args.args[0]
                self.assertIn(handler._request_token(raw), draft.receipts)
                self.assertEqual(stock(draft)[choice['grant']['template_id'], choice['flags']], choice['grant']['count'])
                self.assertNotEqual(draft.gift_ready_at, baseline[0].gift_ready_at)
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)
                self.set_rng(handler, total, choice['start'])
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as retry_commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), 0)
                retry_commit.assert_called_once()
                handler.randbelow.assert_called_once_with(total)
                self.assert_success(mall, handler, baseline[0], raw, source, choice)
                self.assert_cold(mall)

    def test_dye_partial_stack_failure_discards_already_staged_quantity(self):
        source = 2490098
        _, choices, total = self.rule_and_choices(source)
        choice = max(choices, key=lambda item: item['grant']['count'])
        grant, flags = choice['grant'], choice['flags']
        self.assertGreater(grant['count'], 1)
        policy = self.base.catalog.policies[grant['template_id']]
        target = NormalItem(grant['template_id'], 6, policy.stack_limit - 1, 0, flags=flags)
        mall, handler = self.open(source, 'partial', full=True, target_stack=target)
        baseline = self.snapshot(mall)
        raw = gifts_fixture.request(tick=source + 4, batch=1)
        self.set_rng(handler, total, choice['start'])
        with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
             patch.object(mall.store, '_commit', side_effect=AssertionError('partial stack wrote')) as commit:
            packets = handler.handle_request(0x3e80, raw)
        self.assertEqual(gifts_fixture.error(packets), -120008)
        delivery.assert_called_once()
        commit.assert_not_called()
        self.assertEqual(stock(delivery.call_args.args[0])[grant['template_id'], flags], policy.stack_limit)
        self.assertEqual(self.snapshot(mall), baseline)
        self.assert_cold(mall)

    def test_batch_two_rejects_without_draw_or_write_for_all_three_sources(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.rule_and_choices(source)
                mall, handler = self.open(source, 'batch')
                baseline = self.snapshot(mall)
                raw = gifts_fixture.request(tick=source + 5, batch=2)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('invalid batch drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('invalid batch wrote')) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                self.assertEqual(gifts_fixture.error(packets), -120008)
                rng.assert_not_called()
                commit.assert_not_called()
                self.assertEqual(self.snapshot(mall), baseline)

    def test_original_cooldown_blocks_distinct_click_then_allows_exact_deadline(self):
        for source in SOURCES:
            with self.subTest(source=source):
                _, choices, total = self.rule_and_choices(source)
                choice = choices[0]
                mall, handler = self.open(source, 'cooldown')
                first = gifts_fixture.request(tick=source + 6, batch=1)
                self.set_rng(handler, total, choice['start'])
                self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80, first)), 0)
                deadline = mall.store.state.gift_ready_at[source]
                self.assertEqual(deadline, self.base.now[0] + SOURCES[source][2] / 1000)
                self.base.now[0] = deadline - .001
                second = gifts_fixture.request(tick=source + 7, batch=1)
                baseline = self.snapshot(mall)
                with patch.object(handler, 'randbelow', side_effect=AssertionError('cooldown drew')) as rng, \
                     patch.object(mall.store, '_commit', side_effect=AssertionError('cooldown wrote')) as commit:
                    packets = handler.handle_request(0x3e80, second)
                self.assertEqual(gifts_fixture.error(packets), -120008)
                rng.assert_not_called()
                commit.assert_not_called()
                self.assertEqual(self.snapshot(mall), baseline)
                self.base.now[0] = deadline
                before = deepcopy(mall.store.state)
                self.set_rng(handler, total, choice['end'])
                self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80, second)), 0)
                self.assert_success(mall, handler, before, second, source, choice)
                self.assert_cold(mall)


if __name__ == '__main__':
    names = ('native_gifts.py', 'gift_cached_random_rules.py', 'gift_decoded_cached_rules.py',
             'gift_catalog.py', 'native_purchase_store.py', POOL_SOURCE, POLICY_SOURCE)
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CachedGiftTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    print('PHASE30_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
