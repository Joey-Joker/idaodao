"""本批共用机制与真实Gifts事务测试；父席装入hook后统一运行。"""
from copy import copy, deepcopy
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import gift_offline_drop_rules as drops
from gift_catalog import reward_grants
from gift_generic_rules import weight_at
from native_items import NormalItem
from native_gifts import Gifts
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

ACTOR = 281475032260659


def request(batch=1, sequence=1):
    body = struct.pack('>BBHB', 3, 2, 7, 0) + bytes(4) + struct.pack('>HHHi', batch, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3E80, 0, sequence, ACTOR, 0x3E80) + body


def result(packets):
    packet, = (p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3E81)
    return struct.unpack_from('>i', packet, 13)[0]


def state():
    return NS(items=[], equipped=[], fashion_owned={}, gift_generic={})


class OfflineDropMechanism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = drops.resources()
        cls.rules = drops.rules()

    def test_ten_exact_approved_sources_eight_compiled_two_preserved_pending(self):
        self.assertEqual(set(self.data['sources']), set(map(str, drops.SOURCE_IDS)))
        self.assertEqual(len(self.rules), 8)
        self.assertEqual(set(self.data['pending_sources']), {'2491510', '2491521'})
        for key, entry in self.data['sources'].items():
            self.assertEqual(len(entry['native']['row']), 233)
            self.assertEqual(entry['row']['other_effect'], entry['native']['row']['OtherEffect'])
            self.assertEqual(entry['row']['reward_id'], entry['native']['row']['nRewardID'])
        for key, rule in self.rules.items():
            row = self.data['sources'][key]['row']
            self.assertEqual(drops.compile_source(key, self.data), self.data['expected_rules'][key])
            self.assertEqual((rule['script'], rule['batch_max'], rule['cooldown_ms'], rule['min_level']),
                             (row['other_effect'], row['batch_max'], row['cooldown'], row['min_level']))
        for key, rid in (('2491510', 1906359), ('2491521', 1908130)):
            with self.assertRaisesRegex(ValueError, 'join unresolved'):
                drops.compile_source(key, self.data)
            fixed = self.data['extra_common_rewards'][str(rid)]['decoded_original_20_fields']
            self.assertEqual((fixed['m_nItemIdArray'], fixed['m_nItemNumArray'], fixed['m_nItemBindArray']),
                             ([2491484, 1801578], [1, 1], [1, 1]))
            self.assertEqual((fixed['m_nMoneyTypeArray'], fixed['m_nMoneyNumArray']), ([1], [3000000]))

    def test_every_original_interval_endpoint_rewards_money_binding_and_empty_branch(self):
        for rule in self.rules.values():
            for pool in rule['weighted_draws']:
                total = sum(weight_at(c, 1) for c in pool['choices'])
                start = 0
                for choice in pool['choices']:
                    weight = weight_at(choice, 1)
                    for ticket in (start, start + weight - 1):
                        with self.subTest(source=rule['id'], control=pool['control_id'], drop=choice['drop_id'], ticket=ticket):
                            seen = []
                            def randbelow(upper):
                                seen.append(upper)
                                return ticket
                            planned, outcomes, money = drops.draw(dict(rule, weighted_draws=[pool]), 1, state(), randbelow)
                            self.assertEqual(seen, [total])
                            self.assertEqual(outcomes[0]['drop_id'], choice['drop_id'])
                            self.assertEqual(planned, [(g, 1) for g in choice['grants']])
                            self.assertEqual(money, choice['wallet_grants'])
                            original = next(d for d in self.data['controls'][str(pool['control_id'])]['original_drops']
                                            if d['id'] == choice['drop_id'])
                            reward = self.data['controls'][str(pool['control_id'])]['original_common_rewards'][str(original['reward_id'])]
                            self.assertEqual([(g['template_id'], g['count'], int(g['bound'])) for g in choice['grants']],
                                             list(zip(reward['item_ids'], reward['item_counts'], reward['item_bind'], strict=True)))
                    start += weight

    def test_original_steps_reuse_inclusive_capped_local_formula_without_new_reset(self):
        for rule in self.rules.values():
            for pool in rule['weighted_draws']:
                for choice in pool['choices']:
                    if 'weight_step' not in choice:
                        continue
                    left, right, length, increment = choice['weight_step']
                    for n in (1, left + length - 1, left + length, right, right + 1000):
                        expected = choice['weight'] + max(0, min(n, right) - left) // length * increment
                        self.assertEqual(weight_at(choice, n), expected)
        progress = state()
        rule = self.rules['1801454']
        for n in range(8):
            drops.draw(rule, 1, progress, lambda upper: 24 if n == 0 else 0)
        self.assertEqual(progress.gift_generic['1011']['opened'], 8)
        self.assertEqual(weight_at(rule['weighted_draws'][0]['choices'][1], 8), 24)

    def test_mixed_finite_removes_only_four_original_rows_and_never_refills_them(self):
        progress = state()
        rule = self.rules['1801153']
        chosen = [drops.draw(rule, 1, progress, lambda upper: 0)[1][0]['drop_id'] for _ in range(7)]
        self.assertEqual(chosen, [10011, 10012, 10013, 10014, 10015, 10015, 10015])
        self.assertEqual(progress.gift_generic['1003']['received'], [10011, 10012, 10013, 10014])
        self.assertEqual(drops.validate_progress(progress.gift_generic), {})

    def test_generic_once_holding_exclusion_and_earliest_due(self):
        rule = self.rules['1801155']
        first = rule['weighted_draws'][0]['choices'][0]
        self.assertIn('wardrobe', first)
        progress = state()
        progress.items = [NS(template_id=first['grants'][0]['template_id'])]
        self.assertNotEqual(drops.draw(rule, 1, progress, lambda upper: 0)[1][0]['drop_id'], first['drop_id'])
        progress = state()
        progress.gift_generic['1004'] = dict(opened=299, received=[], counters={'10119': [299, 0]})
        outcome = drops.draw(rule, 1, progress, lambda upper: upper - 1)[1][0]
        self.assertEqual((outcome['drop_id'], outcome['guaranteed']), (10106, True))

    def test_repeatable_cyclic_and_noncyclic_guarantees_keep_original_cycle_flags(self):
        progress = state()
        rule = self.rules['1801155']
        once = [c['drop_id'] for c in rule['weighted_draws'][0]['choices'] if c['once']]
        progress.gift_generic['1004'] = dict(opened=299, received=once, counters={'10119': [299, 0]})
        self.assertEqual(drops.draw(rule, 1, progress, lambda upper: 0)[1][0]['drop_id'], 10119)
        self.assertEqual(progress.gift_generic['1004']['counters']['10119'], [0, 1])
        progress.gift_generic['1004'].update(opened=599, counters={'10119': [299, 1]})
        self.assertTrue(drops.draw(rule, 1, progress, lambda upper: 0)[1][0]['guaranteed'])
        self.assertEqual(progress.gift_generic['1004']['counters']['10119'], [0, 2])
        rule = self.rules['2220432']
        rule = dict(rule, weighted_draws=[rule['weighted_draws'][1]])
        progress = state()
        progress.gift_generic['1056'] = dict(opened=79, received=[], counters={'10516': [79, 0], '10517': [79, 0]})
        self.assertEqual(drops.draw(rule, 1, progress, lambda upper: upper - 1)[1][0]['drop_id'], 10516)
        progress.gift_generic['1056'].update(opened=159, counters={'10516': [0, 1], '10517': [159, 0]})
        self.assertEqual(drops.draw(rule, 1, progress, lambda upper: upper - 1)[1][0]['drop_id'], 10517)
        self.assertFalse(drops.draw(rule, 1, progress, lambda upper: upper - 1)[1][0]['guaranteed'])

    def test_two_control_batch_order_empty_outcomes_and_separate_fixed_money(self):
        rule = self.rules['2220432']
        progress = state()
        planned, outcomes, wallets = drops.draw(rule, 99, progress, lambda upper: upper - 1)
        self.assertEqual([o['control_id'] for o in outcomes], [1055] * 99 + [1056] * 99)
        self.assertEqual(sum(o['drop_id'] == 10522 for o in outcomes), 98)
        self.assertEqual(sum(o['drop_id'] == 10516 for o in outcomes), 1)
        self.assertEqual(sum(g['count'] * n for g, n in planned if g['template_id'] == 1801661), 297)
        self.assertEqual(wallets, [])
        self.assertEqual(rule['wallet_grants'], [dict(currency='bound_silver', count=2000000, batch_scaled=True)])
        self.assertEqual(drops.validate_progress(json.loads(json.dumps(progress.gift_generic))), {})

    def test_saved_boundary_validation_preserves_foreign_generic_controls(self):
        progress = state()
        drops.draw(self.rules['1801153'], 1, progress, lambda upper: 0)
        legacy = dict(opened=7, received=[11218])
        progress.gift_generic['1144'] = legacy
        self.assertEqual(drops.validate_progress(progress.gift_generic), {'1144': legacy})
        for changed in (dict(opened=True), dict(received=[10011, 10011]), dict(received=[10015]), dict(counters={'1': [0, 0]})):
            invalid = deepcopy(progress.gift_generic)
            invalid['1003'].update(changed)
            with self.assertRaises(ValueError):
                drops.validate_progress(invalid)


class OfflineDropAtomicBatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in drops.SOURCE_IDS})
        drops.apply_rules(cls.catalog)
        cls.mall_catalog = MallCatalog()

    def setUp(self):
        temporary = TemporaryDirectory(prefix='offline_drop10_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.wall, self.mono = [1796601600.0], [100.0]
        self.events = []

    def connect(self, source_id, *, label='', full=False, randbelow=lambda upper: upper - 1):
        import native_gifts
        self.assertIn(drops.MODE, native_gifts.WEIGHTED_MODES, '父席尚未装入本批运行时hook')
        rule = self.catalog['items'][str(source_id)]
        catalog = copy(self.mall_catalog)
        required = {source_id, 2002018, *(g['template_id'] for g in reward_grants(rule))}
        catalog.policies = {tid: self.mall_catalog.policies[tid] for tid in required}
        items = [NormalItem(source_id, 5, 200, 7)]
        if full:
            items.extend(NormalItem(2002018, 100 + pos, 9999, pos) for pos in range(32) if pos != 7)
        bag = NS(items={(i.container, i.position): i for i in items},
                 effect_handler=NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: self.mono[0]))
        owner = NS(actor=ACTOR, save_path=self.root / f'{source_id}-{label}.json',
                   bag=bag, transfers=NS(stack_limits={}))
        emit = lambda name, **fields: self.events.append((name, fields))
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kwargs:
                   PurchaseStore(*args, wall_clock=lambda: self.wall[0], **kwargs)):
            mall = Mall(owner, 'offline-drop10', emit, catalog=catalog)
        role = dict(actor_id=ACTOR, career=5, level=200, model=bytes(4).hex())
        gifts = Gifts(mall, role, 'offline-drop10', emit, catalog=self.catalog, clock=lambda: self.mono[0], randbelow=randbelow)
        return mall, gifts

    def reject_unchanged(self, mall, gifts, raw):
        before, disk = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0, self.events[-3:])
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), disk)

    def test_eight_real_requests_commit_hot_cold_replay_without_new_draw(self):
        for key in drops.rules():
            with self.subTest(source=key):
                calls = []
                def randbelow(upper):
                    calls.append(upper)
                    return upper - 1
                mall, gifts = self.connect(int(key), randbelow=randbelow)
                mall.persist()
                raw = request()
                self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0, self.events[-3:])
                saved, committed, n = mall.store.path.read_bytes(), deepcopy(mall.store.state), len(calls)
                self.assertTrue(committed.gift_generic)
                self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                self.assertEqual((mall.store.state, mall.store.path.read_bytes(), len(calls)), (committed, saved, n))
                cold, handler = self.connect(int(key), randbelow=randbelow)
                committed.items.sort(key=lambda i: i.position)
                self.assertEqual(cold.store.state, committed)
                self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                self.assertEqual((cold.store.state, cold.store.path.read_bytes(), len(calls)), (committed, saved, n))

    def test_eight_os_replace_failure_rolls_back_then_same_request_succeeds_once(self):
        for key in drops.rules():
            with self.subTest(source=key):
                mall, gifts = self.connect(int(key))
                mall.persist()
                with patch('native_purchase_store.os.replace', side_effect=OSError('isolated offline drop write failure')) as failed:
                    self.reject_unchanged(mall, gifts, request())
                self.assertTrue(failed.called)
                self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0, self.events[-3:])
                self.assertEqual(len(mall.store.state.receipts), 1)

    def test_batch99_money_and_both_counters_commit_together(self):
        mall, gifts = self.connect(2220432)
        before = mall.store.state.wallets.get('bound_silver', 0)
        self.assertEqual(result(gifts.handle_request(0x3E80, request(99))), 0, self.events[-3:])
        self.assertEqual(mall.store.state.wallets['bound_silver'] - before, 198000000)
        self.assertEqual([mall.store.state.gift_generic[k]['opened'] for k in ('1055', '1056')], [99, 99])
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 2220432), 101)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 1801661), 297)
        self.assertEqual(sum(1 for i in mall.store.state.items if i.template_id == 8105779), 1)

    def test_random_wallet_actual_amount_exact_capacity_and_one_over_roll_back(self):
        pool = self.catalog['items']['1801155']['weighted_draws'][0]
        for did in (10107, 10109):
            index, choice = next((n, c) for n, c in enumerate(pool['choices']) if c['drop_id'] == did)
            ticket = sum(weight_at(c, 1) for c in pool['choices'][:index])
            wallet, = choice['wallet_grants']
            currency, amount = wallet['currency'], wallet['count']
            cap = drops.resources()['capacity_checks'][currency]['maximum']
            for extra in (0, 1):
                with self.subTest(drop=did, one_over=extra):
                    mall, gifts = self.connect(1801155, label=f'wallet-{did}-{extra}', randbelow=lambda upper: ticket)
                    proposed = deepcopy(mall.store.state)
                    proposed.wallets[currency] = cap - amount + extra
                    mall.store._commit(proposed)
                    mall._restore()
                    if extra:
                        self.reject_unchanged(mall, gifts, request())
                    else:
                        self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0, self.events[-3:])
                        self.assertEqual(mall.store.state.wallets[currency], cap)

    def test_money_capacity_full_bag_level_batch_and_cooldown_reject_atomically(self):
        mall, gifts = self.connect(2220432)
        proposed = deepcopy(mall.store.state)
        proposed.wallets['bound_silver'] = drops.resources()['capacity_checks']['bound_silver']['maximum']
        mall.store._commit(proposed)
        mall._restore()
        self.reject_unchanged(mall, gifts, request())
        for key, rule in drops.rules().items():
            with self.subTest(source=key):
                full, handler = self.connect(int(key), label='full', full=True, randbelow=lambda upper: 0)
                full.persist()
                self.reject_unchanged(full, handler, request())
                clean, handler = self.connect(int(key), label='constraints')
                clean.persist()
                self.reject_unchanged(clean, handler, request(rule['batch_max'] + 1))
                if rule['min_level'] > 1:
                    handler.role['level'] = rule['min_level'] - 1
                    self.reject_unchanged(clean, handler, request())
                    handler.role['level'] = 200
                self.assertEqual(result(handler.handle_request(0x3E80, request())), 0)
                self.reject_unchanged(clean, handler, request(sequence=2))


if __name__ == '__main__':
    unittest.main()
