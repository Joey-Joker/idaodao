"""本地递增概率的批量边界、逐抽状态及临时背包集成。"""
from collections import Counter
import copy
from pathlib import Path
from random import Random
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from offline_gift_probability import COUNTER_KEYS, MODE, draw


SOURCES = (2491252, 2491253)
ACTOR = 281475032260659


def item_totals(planned):
    totals = Counter()
    for grant, multiplier in planned:
        totals[grant['template_id']] += grant['count'] * multiplier
    return totals


def wallet_totals(wallets):
    totals = Counter()
    for grant in wallets:
        totals[grant['currency']] += grant['count']
    return totals


def rule_for(source):
    def grant(tid, count):
        return dict(template_id=tid, count=count, bound=True, binding=0)

    return dict(
        id=source, mode=MODE, progress_key=COUNTER_KEYS[source], batch_max=99,
        grants=[grant(100, 2)], wallet_grants=[],
        progressive_choices=[
            dict(choice_id=1, weight=2, rare=False, grants=[grant(101, 1)],
                 wallets=[dict(currency='silver', count=3)]),
            dict(choice_id=2, weight=5, rare=False, grants=[grant(102, 2)],
                 wallets=[dict(currency='silver', count=5)]),
            dict(choice_id=3, weight=3, rare=True, grants=[grant(103, 3)],
                 wallets=[dict(currency='bound_silver', count=7)]),
            dict(choice_id=4, weight=8, rare=True, grants=[grant(104, 4)],
                 wallets=[dict(currency='bound_silver', count=11)]),
        ])


class ProgressiveGiftBatchCoreTests(unittest.TestCase):
    def test_threshold_increases_five_points_per_miss_and_hit_resets(self):
        for source in SOURCES:
            rule = rule_for(source)
            for misses in range(19):
                threshold = 500 * (misses + 1)
                for ticket, rare in ((threshold - 1, True), (threshold, False)):
                    with self.subTest(source=source, misses=misses, ticket=ticket):
                        values = iter((ticket, 0))
                        bounds = []

                        def randbelow(bound):
                            bounds.append(bound)
                            value = next(values)
                            self.assertLess(value, bound)
                            return value

                        progress = {rule['progress_key']: [misses, 2]}
                        planned, outcomes, wallets = draw(rule, 1, progress, randbelow)
                        self.assertEqual(bounds, [10000, 11 if rare else 7])
                        self.assertEqual(progress[rule['progress_key']],
                                         [0, 3] if rare else [misses + 1, 2])
                        self.assertEqual(item_totals(planned),
                                         Counter({100: 2, 103: 3} if rare else {100: 2, 101: 1}))
                        self.assertEqual(wallet_totals(wallets),
                                         Counter({'bound_silver': 7} if rare else {'silver': 3}))
                        self.assertEqual(len(outcomes), 1)

    def test_twentieth_draw_is_forced_without_probability_roll_then_resets(self):
        for source in SOURCES:
            with self.subTest(source=source):
                rule = rule_for(source)
                progress = {}
                bounds = []

                def randbelow(bound):
                    bounds.append(bound)
                    return bound - 1

                planned, outcomes, wallets = draw(rule, 20, progress, randbelow)
                self.assertEqual(bounds, [10000, 7] * 19 + [11])
                self.assertEqual(progress, {rule['progress_key']: [0, 1]})
                self.assertEqual(item_totals(planned), Counter({100: 40, 102: 38, 104: 4}))
                self.assertEqual(wallet_totals(wallets), Counter({'silver': 95, 'bound_silver': 11}))
                self.assertEqual(len(outcomes), 20)
                values = iter((500, 0))
                planned, _, _ = draw(rule, 1, progress, lambda bound: next(values))
                self.assertEqual(progress[rule['progress_key']], [1, 1])
                self.assertEqual(item_totals(planned), Counter({100: 2, 101: 1}))

    def test_hit_resets_probability_before_next_draw_inside_batch(self):
        for source in SOURCES:
            with self.subTest(source=source):
                rule = rule_for(source)
                # 第一次500未中，第二次999在10%内命中；随后500应在重置后的5%外。
                values = iter((500, 0, 999, 0, 500, 0, 1500, 0))
                progress = {}
                planned, outcomes, wallets = draw(rule, 4, progress, lambda bound: next(values))
                self.assertEqual(progress, {rule['progress_key']: [2, 1]})
                self.assertEqual(item_totals(planned), Counter({100: 8, 101: 3, 103: 3}))
                self.assertEqual(wallet_totals(wallets), Counter({'silver': 9, 'bound_silver': 7}))
                self.assertEqual(len(outcomes), 4)

    def test_99_batch_equals_99_single_draws_with_same_random_stream(self):
        for source in SOURCES:
            with self.subTest(source=source):
                rule = rule_for(source)
                original = copy.deepcopy(rule)
                progress = {rule['progress_key']: [7, 2]}
                single_progress = copy.deepcopy(progress)
                batch_rng, single_rng = Random(20261128), Random(20261128)
                planned, outcomes, wallets = draw(rule, 99, progress, batch_rng.randrange)
                single_items, single_outcomes, single_wallets = [], [], []
                for _ in range(99):
                    items, results, money = draw(rule, 1, single_progress, single_rng.randrange)
                    single_items.extend(items)
                    single_outcomes.extend(results)
                    single_wallets.extend(money)
                self.assertEqual(item_totals(planned), item_totals(single_items))
                self.assertEqual(item_totals(planned)[100], 198)
                self.assertEqual(outcomes, single_outcomes)
                self.assertEqual(wallet_totals(wallets), wallet_totals(single_wallets))
                self.assertEqual(progress, single_progress)
                self.assertEqual(batch_rng.getstate(), single_rng.getstate())
                self.assertEqual(rule, original)


class ProgressiveGiftNativeBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gift_catalog import load_catalog
        from native_mall_catalog import MallCatalog

        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = []

    def attach(self, source):
        from native_gifts import Gifts
        from native_items import NormalItem
        from native_mall import Mall
        from native_purchase_store import PurchaseStore

        effect = NS(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: 100.)
        item = NormalItem(source, 5, 100, 7, flags=1)
        owner = NS(actor=ACTOR, save_path=self.root/f'{source}.json',
                   bag=NS(items={(2, 7): item}, effect_handler=effect),
                   transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=140, model='00000001')

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795838400., **kwargs)

        emit = lambda event, **details: self.events.append((event, details))
        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, 'progressive-batch', emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, 'progressive-batch', emit, catalog=self.rules, clock=lambda: 100.)
        mall.persist()
        return mall, gifts

    def test_both_sources_accept_99_and_apply_every_draw_and_fixed_reward(self):
        from static.test_native_select_gifts import error, request

        for source in SOURCES:
            with self.subTest(source=source):
                rule = self.rules['items'][str(source)]
                self.assertEqual((rule['mode'], rule['progress_key'], rule['batch_max']),
                                 ('offline_progressive_pity', COUNTER_KEYS[source], 99))
                self.assertEqual({choice['rare'] for choice in rule['progressive_choices']}, {False, True})
                mall, gifts = self.attach(source)
                before_wallets = dict(mall.store.state.wallets)
                expected_progress = copy.deepcopy(mall.store.state.gift_pity)
                expected_bounds = []

                def expected_random(bound):
                    expected_bounds.append(bound)
                    return bound - 1

                planned, outcomes, money = draw(rule, 99, expected_progress, expected_random)
                actual_bounds = []

                def actual_random(bound):
                    actual_bounds.append(bound)
                    return bound - 1

                gifts.randbelow = actual_random
                packets = gifts.handle_request(0x3e80, request(batch=99, indices=(), amounts=()))
                self.assertEqual(error(packets), 0)
                self.assertEqual(actual_bounds, expected_bounds)
                self.assertEqual(expected_progress[COUNTER_KEYS[source]], [19, 4])
                self.assertEqual(mall.store.state.gift_pity, expected_progress)
                actual_items = Counter()
                for item in mall.store.state.items:
                    actual_items[item.template_id] += item.count
                expected_items = item_totals(planned)
                expected_items[source] += 1
                self.assertEqual(actual_items, expected_items)
                expected_wallets = wallet_totals(money)
                for grant in rule.get('wallet_grants', []):
                    expected_wallets[grant['currency']] += grant['count'] * 99
                actual_wallets = Counter({key: mall.store.state.wallets.get(key, 0) - before_wallets.get(key, 0)
                                          for key in mall.store.state.wallets.keys() | before_wallets.keys()})
                self.assertEqual(actual_wallets, expected_wallets)
                opened = next(details for event, details in reversed(self.events) if event == 'gift_opened')
                self.assertEqual((opened['consumed'], opened['weighted_draws']), (99, outcomes))

    def test_100_exceeds_batch_limit_without_consuming_or_drawing(self):
        from static.test_native_select_gifts import error, request

        for source in SOURCES:
            with self.subTest(source=source):
                rule = self.rules['items'][str(source)]
                self.assertEqual((rule['mode'], rule['batch_max']), ('offline_progressive_pity', 99))
                mall, gifts = self.attach(source)
                before = copy.deepcopy(mall.store.state)
                saved = mall.store.path.read_bytes()
                bag = copy.deepcopy(mall.items.bag.items)
                gifts.randbelow = lambda bound: self.fail('超量请求不得进入抽取')
                packets = gifts.handle_request(0x3e80, request(batch=100, indices=(), amounts=()))
                self.assertLess(error(packets), 0)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.items.bag.items, bag)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertFalse(any(event == 'gift_opened' for event, _ in self.events))


if __name__ == '__main__':
    unittest.main()
