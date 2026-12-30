"""迎宾礼真实购买及开盒链；所有角色状态只写系统临时目录。"""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from functools import partial
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from mall_period_policy import LOCAL_TIME
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as gift_fixture
from static import test_native_mall as mall_fixture


ACTOR = gift_fixture.ACTOR
ROLE = dict(gift_fixture.ROLE, level=150, model='00000001')
SOURCE = 2491234


def stock(mall):
    result = Counter()
    for item in mall.store.state.items:
        result[item.template_id, item.flags] += item.count if isinstance(item, NormalItem) else 1
    return result


class WelcomeCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = 100.
        self.wall = datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()
        self.events = []
        self.rule = self.gift_catalog['items'][str(SOURCE)]
        self.assertEqual((self.rule['mode'], self.rule['progress_key'], self.rule['batch_max']),
                         ('offline_progressive_pity', '65006', 1))
        self.mall, self.gifts = self.attach(self.root)
        self.mall.persist()

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def attach(self, root, nonce='phase28-welcome'):
        root.mkdir(exist_ok=True)
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={},
                                 clock=lambda: self.now)
        bag = SimpleNamespace(items={}, effect_handler=effect)
        items = SimpleNamespace(actor=ACTOR, save_path=root / 'role.json', bag=bag,
                                transfers=SimpleNamespace(stack_limits={}))
        # 注入保存时钟，冷读也使用相同墙钟；库存与事务仍为真实实现。
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            mall = Mall(items, nonce, self.emit, catalog=self.catalog, role=ROLE,
                        wallets=dict(points=0, bound_points=0, score=0))
        gifts = Gifts(mall, ROLE, nonce, self.emit, catalog=self.gift_catalog,
                      clock=lambda: self.now)
        return mall, gifts

    def order(self, tick=10, count=1):
        return mall_fixture.request([(3499, count, 0, 1)], tick=tick, actor=ACTOR)

    def buy(self, mall, raw):
        return mall_fixture.MallTests.error(self, mall.handle_request(0x3a6b, raw))

    def open_request(self, mall, template, tick=20, batch=0):
        item = next(item for item in mall.store.state.items if item.template_id == template)
        return gift_fixture.request(tick=tick, slot=item.position, actor=ACTOR, batch=batch)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def assert_money(self, packets, mall):
        money = [packet for packet in packets if gift_fixture.op(packet) == 0x6cd]
        self.assertEqual(len(money), 1)
        for currency, index in (('bound_silver', 1), ('bound_points', 2),
                                ('score', 3), ('langwen_smelt_points', 19)):
            self.assertEqual(struct.unpack_from('>Q', money[0], 20 + index * 8)[0],
                             mall.store.state.wallets.get(currency, 0), currency)

    def assert_open_failure(self, raw, reason, *, draws=False):
        before = self.snapshot(self.mall)
        self.gifts.randbelow = Mock(side_effect=(lambda bound: 0) if draws
                                    else AssertionError('rejected request drew a reward'))
        replies = self.gifts.handle_request(0x3e80, raw)
        self.assertEqual(gift_fixture.error(replies), -120008)
        self.assertEqual(self.events[-1][0], 'gift_use_rejected')
        self.assertEqual(self.events[-1][1]['reason'], reason)
        self.assertEqual(self.snapshot(self.mall), before)
        self.assertFalse(any(gift_fixture.op(packet) == 0x3e84 for packet in replies))
        if draws:
            self.assertEqual(self.gifts.randbelow.call_count, 2)
        else:
            self.gifts.randbelow.assert_not_called()

    def assert_replays(self, mall, gifts, order, opened):
        before = self.snapshot(mall)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('purchase replay requoted')), \
                patch.object(mall.store, 'purchase_cart', side_effect=AssertionError('purchase replay charged')), \
                patch.object(mall.store, '_commit', side_effect=AssertionError('replay committed')), \
                patch.object(gifts, 'randbelow', side_effect=AssertionError('replay drew a reward')):
            self.assertEqual(self.buy(mall, order), 0)
            for template, raw in opened:
                for entry in (gifts.handle_request, gifts.replay_request):
                    replies = entry(0x3e80, raw) if entry == gifts.handle_request else entry(raw)
                    self.assertEqual(gift_fixture.error(replies), 0)
                    if template == SOURCE:
                        self.assert_money(replies, mall)
                    self.assertEqual(self.snapshot(mall), before)
        self.assertEqual(self.snapshot(mall), before)

    def test_free_daily_purchase_keeps_original_limit_and_exact_receipt(self):
        row = self.catalog.products[3499]
        self.assertEqual(row['items'], [dict(template_id=SOURCE, count=1)])
        self.assertEqual(tuple(row[key] for key in (
            'price', 'currency_id', 'is_free', 'use_discount', 'discount', 'bound',
            'personal_limit_period', 'personal_limit_count', 'off_sell',
            'sell_duration', 'sell_time_type', 'buy_condition', 'buy_exec')),
            (0, 1, 1, 0, 0, 1, 3, 1, 0, 0, 0, '', ''))
        order = self.order()
        self.assertEqual(self.buy(self.mall, order), 0)
        self.assertEqual(stock(self.mall), Counter({(SOURCE, 1): 1}))
        self.assertEqual(self.mall.store.state.wallets, dict(points=0, bound_points=0, score=0))
        self.assertEqual(self.mall.personal_counts(), {3499: 1})
        for raw in (self.order(11), self.order(12, 2),
                    mall_fixture.request([(3499, 1, 0, 1)] * 2, tick=13, actor=ACTOR)):
            before = self.snapshot(self.mall)
            self.assertEqual(self.buy(self.mall, raw), -68524)
            self.assertEqual(self.snapshot(self.mall), before)
        self.assert_replays(self.mall, self.gifts, order, [])
        cold, gifts = self.attach(self.root)
        self.assertEqual(cold.personal_counts(), {3499: 1})
        self.assert_replays(cold, gifts, order, [])
        self.now += 86400
        self.wall += 86400
        relogged, _ = self.attach(self.root, nonce='phase28-next-login')
        self.assertEqual(relogged.personal_counts().get(3499, 0), 0)
        self.assertEqual(self.buy(relogged, self.order(14)), 0)
        self.assertEqual(relogged.personal_counts(), {3499: 1})
        self.assertEqual(stock(relogged), Counter({(SOURCE, 1): 2}))
        self.assertEqual(relogged.store.state.wallets, dict(points=0, bound_points=0, score=0))
        before = self.snapshot(relogged)
        self.assertEqual(self.buy(relogged, self.order(15)), -68524)
        self.assertEqual(self.snapshot(relogged), before)

    def test_checkout_fixed_wallet_random_downstream_and_hot_cold_replay(self):
        order = self.order()
        self.assertEqual(self.buy(self.mall, order), 0)
        raw = self.open_request(self.mall, SOURCE)
        self.gifts.randbelow = Mock(return_value=0)
        replies = self.gifts.handle_request(0x3e80, raw)
        self.assertEqual(gift_fixture.error(replies), 0)
        self.assertEqual([call.args[0] for call in self.gifts.randbelow.call_args_list], [10000, 5])
        self.assertEqual(stock(self.mall), Counter({(10701029, 1): 20, (2490057, 1): 1, (2460146, 1): 1}))
        self.assertEqual(self.mall.store.state.wallets, dict(
            points=0, bound_points=0, score=0, bound_silver=500000, langwen_smelt_points=50))
        self.assertEqual(self.mall.store.state.gift_pity, {'65006': [0, 1]})
        self.assertEqual(self.events[-1][1]['weighted_draws'], [dict(
            choice_id=1, rare=True, guaranteed=False, probability_bp=500)])
        self.assert_money(replies, self.mall)
        opened = [(SOURCE, raw)]
        self.assert_replays(self.mall, self.gifts, order, opened)
        relief = self.open_request(self.mall, 2490057, tick=21)
        self.gifts.randbelow = Mock(return_value=0)
        self.assertEqual(gift_fixture.error(self.gifts.handle_request(0x3e80, relief)), 0)
        self.assertEqual([call.args[0] for call in self.gifts.randbelow.call_args_list], [3])
        self.assertEqual(self.events[-1][1]['weighted_draws'], [dict(
            pool_id=9706, parcel_index=0, group_index=0, item_index=0)])
        opened.append((2490057, relief))
        night = self.open_request(self.mall, 2460146, tick=22)
        self.gifts.randbelow = Mock(side_effect=AssertionError('fixed night box drew a reward'))
        self.assertEqual(gift_fixture.error(self.gifts.handle_request(0x3e80, night)), 0)
        self.gifts.randbelow.assert_not_called()
        opened.append((2460146, night))
        self.assertEqual(stock(self.mall), Counter({(10701029, 1): 20, (9554047, 1): 1, (581001, 1): 1}))
        self.assertEqual(self.mall.store.state.gift_pity, {'65006': [0, 1]})
        self.assertEqual(len(self.mall.store.state.receipts), 4)
        self.assert_replays(self.mall, self.gifts, order, opened)
        saved = self.mall.store.path.read_bytes()
        expected = deepcopy(self.mall.store.state)
        expected.items.sort(key=lambda item: (item.container, item.position))
        cold, gifts = self.attach(self.root)
        self.assertEqual(cold.store.state, expected)
        self.assert_replays(cold, gifts, order, opened)
        relogged, _ = self.attach(self.root, nonce='phase28-real-relogin')
        self.assertEqual(relogged.store.state, expected)
        self.assertEqual(relogged.personal_counts(), {3499: 1})
        self.assertEqual(relogged.store.path.read_bytes(), saved)

    def test_both_common_random_items_keep_fixed_rewards_binding_and_counter(self):
        for template, ticket, choice in ((2490908, 0, 0), (40103050, 200, 2)):
            with self.subTest(template=template):
                self.mall, self.gifts = self.attach(self.root / str(template))
                self.mall.persist()
                self.assertEqual(self.buy(self.mall, self.order()), 0)
                raw = self.open_request(self.mall, SOURCE)
                self.gifts.randbelow = Mock(side_effect=(9999, ticket))
                replies = self.gifts.handle_request(0x3e80, raw)
                self.assertEqual(gift_fixture.error(replies), 0)
                self.assertEqual([call.args[0] for call in self.gifts.randbelow.call_args_list], [10000, 800])
                self.assertEqual(stock(self.mall), Counter({(10701029, 1): 20, (2490057, 1): 1, (template, 1): 1}))
                self.assertEqual(self.mall.store.state.wallets, dict(
                    points=0, bound_points=0, score=0, bound_silver=500000, langwen_smelt_points=50))
                self.assertEqual(self.mall.store.state.gift_pity, {'65006': [1, 0]})
                self.assertEqual(self.events[-1][1]['weighted_draws'], [dict(
                    choice_id=choice, rare=False, guaranteed=False, probability_bp=500)])
                self.assert_money(replies, self.mall)
                self.assert_replays(self.mall, self.gifts, self.order(), [(SOURCE, raw)])

    def test_source_quantity_shortage_does_not_draw_or_write(self):
        self.assertEqual(self.buy(self.mall, self.order()), 0)
        self.assert_open_failure(self.open_request(self.mall, SOURCE, batch=2),
                                 'selection_batch_out_of_bounds')

    def test_purchase_full_bag_does_not_spend_daily_allowance(self):
        self.mall.items.bag.items = {(2, slot): NormalItem(2002018, 100 + slot, 9999, slot)
                                     for slot in range(32)}
        self.mall.persist()
        order = self.order()
        before = self.snapshot(self.mall)
        self.assertEqual(self.buy(self.mall, order), -68527)
        self.assertEqual(self.snapshot(self.mall), before)
        self.assertEqual(self.mall.personal_counts(), {})
        del self.mall.items.bag.items[(2, 0)]
        self.mall.persist()
        self.assertEqual(self.buy(self.mall, order), 0)
        self.assertEqual(self.mall.personal_counts(), {3499: 1})
        self.assertEqual(stock(self.mall)[SOURCE, 1], 1)

    def test_open_partial_bag_fit_rolls_back_source_wallet_random_and_receipt(self):
        self.assertEqual(self.buy(self.mall, self.order()), 0)
        source = next(item for item in self.mall.store.state.items if item.template_id == SOURCE)
        self.mall.items.bag.items.update({
            (2, slot): NormalItem(2002018, 100 + slot, 9999, slot)
            for slot in range(32) if slot != source.position})
        self.mall.persist()
        self.assert_open_failure(self.open_request(self.mall, SOURCE), 'Bag is full', draws=True)
        self.assertEqual(self.mall.store.state.gift_pity, {})
        self.assertEqual(self.mall.personal_counts(), {3499: 1})
        self.assertEqual(stock(self.mall)[SOURCE, 1], 1)

    def test_each_fixed_wallet_capacity_rolls_back_then_exact_capacity_succeeds(self):
        checks = {row['currency']: row for row in self.rule['wallet_capacity_checks']}
        self.assertEqual(set(checks), {'bound_silver', 'langwen_smelt_points'})
        for currency, reward in (('bound_silver', 500000), ('langwen_smelt_points', 50)):
            with self.subTest(currency=currency):
                self.mall, self.gifts = self.attach(self.root / currency)
                self.mall.persist()
                self.assertEqual(self.buy(self.mall, self.order()), 0)
                maximum = checks[currency]['maximum']
                self.mall.store.state.wallets[currency] = maximum - reward + 1
                self.mall.persist()
                raw = self.open_request(self.mall, SOURCE)
                self.assert_open_failure(raw, 'reward_currency_capacity_exceeded', draws=True)
                self.assertEqual(self.mall.store.state.gift_pity, {})
                self.mall.store.state.wallets[currency] -= 1
                self.mall.persist()
                self.gifts.randbelow = Mock(return_value=0)
                replies = self.gifts.handle_request(0x3e80, raw)
                self.assertEqual(gift_fixture.error(replies), 0)
                self.assertEqual(self.mall.store.state.wallets[currency], maximum)
                self.assertEqual(self.mall.store.state.gift_pity, {'65006': [0, 1]})
                self.assertEqual(len(self.mall.store.state.receipts), 2)
                self.assert_money(replies, self.mall)


if __name__ == '__main__':
    unittest.main(verbosity=2)
