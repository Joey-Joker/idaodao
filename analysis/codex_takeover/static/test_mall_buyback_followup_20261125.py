"""原物品换物出售与已接通货币回购的隔离核查；不推断原服回购规则。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT))
from native_items import NormalItem
from native_npc_shops import NpcShops
from native_pet_shop_sales import ACTIVITY, quote, sale_catalog
from native_purchase_store import Offer, PurchaseError, PurchaseStore, VERSION
from static import test_native_market as market_fixture
from static.identity import test_native_pet_shop_sales as sales_fixture

NPC = 0x2000000000123


def request(actor, sequence, body):
    return struct.pack('>IIIIQI', 28 + len(body), 0x37de, 0, sequence, actor, 0x37de) + body


def sale_reply(packets):
    return next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x37dd and p[12] == 3)


class ItemTradeInFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        market_fixture.MarketTests.setUpClass()

    def setUp(self):
        self.case = market_fixture.MarketTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.mall = self.case.mall
        self.store = self.mall.store
        state = deepcopy(self.store.state)
        self.store._deliver(state, Offer('fixture.bound-dye-token', 2490841, 1, 'points', 0, 1), 1)
        self.store._deliver(state, Offer('fixture.unbound-dye-token', 2490841, 2, 'points', 0, 0), 1)
        self.store._commit(state)
        self.mall._restore()
        self.case.open(4194)
        self.buy = request(self.mall.actor, 110, struct.pack('>BQIiI', 2, 0, 4194, 6583, 2))

    def stock(self, template):
        return sum(i.count for i in self.mall.store.state.items if i.template_id == template)

    def test_dye_purchase_sale_binding_retransmission_and_reload_keep_buyback_pending(self):
        original = json.loads((ROOT / 'static/mall/mall_item_trade_in_original_20261120.json').read_bytes())['items']['2490683']
        self.assertEqual((original['nSellCost'], original['nSellItem'], original['nSellItemNum']), (0, 1801584, 1))
        offer = self.case.market.offers[6583]
        self.assertEqual((offer.currency, offer.unit_price, offer.flags), ('item.2490841', 1, 1))
        wallets = dict(self.store.state.wallets)
        self.assertEqual(market_fixture.error(self.case.market.handle_request(0x37de, self.buy)), 0)
        dye, = [i for i in self.store.state.items if i.template_id == 2490683]
        self.assertEqual((dye.count, dye.flags), (2, 1))
        tokens = [(i.count, i.flags) for i in self.store.state.items if i.template_id == 2490841]
        self.assertEqual(tokens, [(1, 0)])
        bought = self.store.path.read_bytes()
        self.assertEqual(market_fixture.error(self.case.market.handle_request(0x37de, self.buy)), 0)
        self.assertEqual(self.store.path.read_bytes(), bought)

        self.case.base.open()
        sell = request(self.mall.actor, 111, struct.pack('>BQIIB', 3, NPC, 2, dye.position, 0))
        reply = sale_reply(self.case.base.handler.handle_request(0x37de, sell))
        self.assertEqual(struct.unpack_from('>i', reply, 29), (0,))
        self.assertEqual(reply[-2:], bytes((0, 0)))
        self.assertEqual((self.stock(2490683), self.stock(1801584)), (0, 2))
        self.assertTrue(all(i.flags == 1 for i in self.store.state.items if i.template_id == 1801584))
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertFalse(self.store.state.identity['activities'].get(ACTIVITY, []))
        sold = self.store.path.read_bytes()
        receipts = deepcopy(self.store.state.receipts)
        self.assertEqual(sale_reply(self.case.base.handler.handle_request(0x37de, sell)), reply)
        self.assertEqual(self.store.path.read_bytes(), sold)

        self.mall.store = PurchaseStore(self.store.path, self.mall.actor, self.store.policies)
        self.mall._restore()
        cold_vendor = NpcShops(self.case.base.world, self.mall, 'testsession', lambda *args, **kw: None, catalog=self.case.base.catalog)
        self.assertEqual(sale_reply(cold_vendor.handle_request(0x37de, sell)), reply)
        self.assertEqual(market_fixture.error(self.case.market.handle_request(0x37de, self.buy)), 0)
        self.assertEqual((self.stock(2490683), self.stock(1801584), self.stock(2490841)), (0, 2, 1))
        self.assertEqual(self.mall.store.state.wallets, wallets)
        self.assertEqual(self.mall.store.state.receipts, receipts)
        self.assertEqual(self.store.path.read_bytes(), sold)
        buyback = request(self.mall.actor, 112, struct.pack('>BQIB', 4, NPC, 0, 0))
        self.assertIsNone(self.case.market.handle_request(0x37de, buyback))
        self.assertIsNone(cold_vendor.handle_request(0x37de, buyback))
        self.assertEqual(self.store.path.read_bytes(), sold)

    def test_original_item_paid_sale_is_not_treated_as_zero_money_sale(self):
        wallets = dict(self.store.state.wallets)
        self.assertEqual(market_fixture.error(self.case.market.handle_request(0x37de, self.buy)), 0)
        dye, = [i for i in self.store.state.items if i.template_id == 2490683]
        with self.assertRaisesRegex(PurchaseError, '此物品没有已核实的货币出售和回购规则'):
            quote(dye)
        pending = (1801391, 1801417, *range(2490683, 2490689))
        self.assertTrue(all(str(tid) not in sale_catalog()['rows'] for tid in pending))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_dye_purchase_and_sale_write_failures_do_not_advance_receipts(self):
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('buyback-followup disk failure')):
            with self.assertRaisesRegex(OSError, 'buyback-followup disk failure'):
                self.case.market.handle_request(0x37de, self.buy)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(market_fixture.error(self.case.market.handle_request(0x37de, self.buy)), 0)
        dye, = [i for i in self.store.state.items if i.template_id == 2490683]
        self.case.base.open()
        sell = request(self.mall.actor, 113, struct.pack('>BQIIB', 3, NPC, 2, dye.position, 0))
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('buyback-followup disk failure')):
            with self.assertRaisesRegex(OSError, 'buyback-followup disk failure'):
                self.case.base.handler.handle_request(0x37de, sell)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack_from('>i', sale_reply(self.case.base.handler.handle_request(0x37de, sell)), 29), (0,))


class MoneyBuybackControlTests(unittest.TestCase):
    def test_portable_money_sale_buyback_binding_prices_replays_and_reload(self):
        case = sales_fixture.ShopSalesTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.enable_shop_pet()
        case.shop_open()
        case.seed(bound_silver=1500)
        buy = case.buy_request(3003, 3)
        self.assertEqual(case.error(case.handle_request(0x37de, buy)), 0)
        item, = case.store.state.items
        self.assertEqual((item.template_id, item.count, item.flags), (30102001, 3, 1))
        self.assertEqual(quote(item), (2, 3))
        self.assertEqual(case.store.state.wallets['bound_silver'], 0)
        sell = case.sell_request(item.position)
        reply = case.trade_reply(case.handle_request(0x37de, sell), 3)
        case.original_decode(reply)
        self.assertEqual(struct.unpack_from('>i', reply, 29), (0,))
        self.assertEqual(reply[-2:], bytes((1, 0)))
        self.assertEqual(case.store.state.wallets['bound_silver'], 3)
        saved = case.store.path.read_bytes()
        case.handle_request(0x37de, sell)
        self.assertEqual(case.store.path.read_bytes(), saved)
        case.enter()
        case.shop_open()
        case.send(0x37e3, bytes(1))
        self.assertEqual(case.store.state.identity['activities'][ACTIVITY][0]['guid'], item.guid)
        buyback = case.buyback_request(0)
        reply = case.trade_reply(case.handle_request(0x37de, buyback), 4)
        case.original_decode(reply)
        self.assertEqual(struct.unpack_from('>i', reply, 29), (0,))
        self.assertEqual(case.store.state.items, [item])
        self.assertEqual(case.store.state.wallets['bound_silver'], 0)
        self.assertEqual(case.store.state.identity['activities'][ACTIVITY], [])
        saved = case.store.path.read_bytes()
        case.handle_request(0x37de, buyback)
        self.assertEqual(case.store.path.read_bytes(), saved)
        case.enter()
        self.assertEqual(case.store.state.items, [item])
        self.assertEqual(case.store.state.wallets['bound_silver'], 0)


if __name__ == '__main__':
    print('Buyback followup store VERSION=' + str(VERSION), flush=True)
    unittest.main()
