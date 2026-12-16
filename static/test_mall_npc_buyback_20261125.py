"""NPC出售失败原子性与回购边界；角色存档仅位于系统临时目录。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT))
from native_item_lifetime import initial_fields, rules
from native_items import NormalItem
from native_npc_shops import LEGACY_MEMBERSHIP_VOUCHERS, MALL_ITEM_TRADE_INS, NpcShops
from native_pet_shop_sales import ACTIVITY
from native_purchase_store import MAX_MONEY, MAX_RECEIPTS, Offer, PurchaseStore, VERSION
from niuyin_exchange import WAIST
from gem_fragment_exchange import TICKET
from tie_dye_exchange import PATTERN_SALES
from static import test_npc_shops as fixture
from static.identity import test_native_pet_shop_sales as portable_fixture


def request(actor, sequence, body, mid=0x37de):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


def sale_reply(packets):
    return next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x37dd and p[12] == 3)


def sale_error(packets):
    return struct.unpack_from('>i', sale_reply(packets), 29)[0]


class NpcBuybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ShopTests.setUpClass()

    def setUp(self):
        self.case = fixture.ShopTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.mall = self.case.mall
        self.store = self.mall.store
        self.case.open()

    def seed(self, *items, **balances):
        state = deepcopy(self.store.state)
        state.items.extend(items)
        state.wallets.update(balances)
        self.store._commit(state)
        self.mall._restore()

    def sell_packet(self, position, sequence=200):
        return request(self.mall.actor, sequence, struct.pack('>BQIIB', 3, fixture.NPC, 2, position, 0))

    def send(self, packet):
        return self.case.handler.handle_request(0x37de, packet)

    def reload(self, nonce):
        self.mall.store = self.store = PurchaseStore(self.store.path, self.mall.actor, self.store.policies)
        self.mall._restore()
        self.case.handler = NpcShops(self.case.world, self.mall, nonce, lambda *a, **kw: None,
                                     catalog=self.case.catalog)

    def assert_unchanged(self, before, saved):
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_partial_reward_delivery_failure_preserves_source_guid_and_receipt(self):
        item = NormalItem(1801417, 0x711001, 9999, 0, flags=1)
        self.seed(item)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        raw = self.sell_packet(0)
        self.assertEqual(sale_error(self.send(raw)), -1)
        self.assert_unchanged(before, saved)
        # 9999 * 50 rewards exceed the actual bag; reducing to one proves retry is not receipted.
        state = deepcopy(self.store.state)
        state.items = [replace(item, count=1)]
        self.store._commit(state)
        self.assertEqual(sale_error(self.send(raw)), 0)
        reward, = self.store.state.items
        self.assertEqual((reward.template_id, reward.count, reward.flags), (1801418, 50, 1))
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_wallet_overflow_and_disk_failure_do_not_consume_membership_voucher(self):
        item = NormalItem(9554002, 0x711002, 1, 0, flags=1)
        self.seed(item, bound_points=MAX_MONEY - 1349)
        raw = self.sell_packet(0)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertEqual(sale_error(self.send(raw)), -1)
        self.assert_unchanged(before, saved)
        self.seed(bound_points=MAX_MONEY - 1350)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC sale injected write failure')) as failed:
            self.assertEqual(sale_error(self.send(raw)), -1)
        self.assertTrue(failed.called)
        self.assert_unchanged(before, saved)
        self.assertEqual(sale_error(self.send(raw)), 0)
        self.assertEqual(self.store.state.wallets['bound_points'], MAX_MONEY)
        self.assertEqual(self.store.state.items, [])
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertEqual(sale_error(self.send(raw)), 0)
        self.assert_unchanged(before, saved)

    def test_replay_does_not_sell_reused_slot_and_receipt_survives_cold_load(self):
        self.seed(NormalItem(2490683, 0x711003, 2, 0))
        raw = self.sell_packet(0)
        reply = sale_reply(self.send(raw))
        self.assertEqual(sale_error([reply]), 0)
        state = deepcopy(self.store.state)
        state.items = [replace(i, position=1) for i in state.items]
        new_item = NormalItem(2490684, 0x711004, 3, 0, flags=1)
        state.items.append(new_item)
        state.items.sort(key=lambda i: i.position)
        self.store._commit(state)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertEqual(sale_reply(self.send(raw)), reply)
        self.assert_unchanged(before, saved)
        self.reload('testsession')
        self.assertIsNone(self.case.handler.opened)
        self.assertEqual(sale_reply(self.send(raw)), reply)
        self.assert_unchanged(before, saved)
        self.reload('fresh-login')
        self.assertEqual(sale_error(self.send(raw)), -1)
        self.assert_unchanged(before, saved)
        self.case.open()
        self.assertEqual(sale_error(self.send(self.sell_packet(0, 201))), 0)
        self.assertNotIn(new_item, self.store.state.items)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1801584), 5)

    def test_voucher_retry_does_not_sell_new_ordinary_goods_in_reused_slot(self):
        self.seed(NormalItem(9554001, 0x711011, 1, 7, flags=1))
        raw = self.sell_packet(7)
        reply = sale_reply(self.send(raw))
        self.assertEqual(sale_error([reply]), 0)
        item = NormalItem(30102001, 0x711012, 2, 7, flags=1)
        self.seed(item)
        self.reload('testsession')
        self.case.handler.role = dict(level=120)
        self.case.open()
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertEqual(sale_reply(self.send(raw)), reply)
        self.assert_unchanged(before, saved)
        self.assertEqual(sale_error(self.send(self.sell_packet(7, 201))), 0)
        self.assertNotIn(item, self.store.state.items)

    def test_stale_store_sale_preserves_other_session_commit(self):
        self.seed(NormalItem(2490683, 0x711005, 1, 0, flags=1))
        stale = deepcopy(self.store.state)
        other = PurchaseStore(self.store.path, self.mall.actor, self.store.policies)
        state = deepcopy(other.state)
        state.wallets['points'] += 1
        other._commit(state)
        saved = self.store.path.read_bytes()
        self.assertEqual(sale_error(self.send(self.sell_packet(0))), -1)
        self.assertEqual(self.store.state, stale)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.reload('fresh-login')
        self.case.open()
        self.assertEqual(sale_error(self.send(self.sell_packet(0))), 0)
        self.assertEqual(self.store.state.wallets['points'], other.state.wallets['points'])

    def test_actual_receipt_cap_rejects_new_sale_but_allows_exact_replay(self):
        self.seed(*(NormalItem(2490683, 0x712000 + n, 1, n, flags=1) for n in range(3)))
        first = self.sell_packet(0)
        reply = sale_reply(self.send(first))
        state = deepcopy(self.store.state)
        receipt = next(iter(state.receipts.values()))
        for n in range(MAX_RECEIPTS - 2):
            state.receipts['capacity-fixture.' + str(n)] = deepcopy(receipt)
        self.store._commit(state)
        self.assertEqual(len(self.store.state.receipts), MAX_RECEIPTS - 1)
        self.assertEqual(sale_error(self.send(self.sell_packet(1, 202))), 0)
        self.assertEqual(len(self.store.state.receipts), MAX_RECEIPTS)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertEqual(sale_error(self.send(self.sell_packet(2, 203))), -1)
        self.assert_unchanged(before, saved)
        self.assertEqual(sale_reply(self.send(first)), reply)
        self.assert_unchanged(before, saved)
        self.assertNotIn(ACTIVITY, self.store.state.identity['activities'])

    def test_pending_sale_receipt_and_portable_sold_record_do_not_enable_npc_buyback(self):
        self.seed(NormalItem(1801417, 0x711006, 1, 0, flags=1))
        reply = sale_reply(self.send(self.sell_packet(0)))
        self.assertEqual(sale_error([reply]), 0)
        self.assertEqual(reply[-2:], bytes((0, 0)))
        receipt, = self.store.state.receipts.values()
        self.assertEqual(set(receipt), {'lines'})
        self.assertEqual(receipt['lines'][0]['template_id'], 1801418)
        from native_purchase_store import row
        state = deepcopy(self.store.state)
        state.identity['activities'][ACTIVITY] = [row(NormalItem(30102001, 0x711007, 2, 4, flags=1))]
        self.store._commit(state)
        self.reload('fresh-login')
        self.case.open()
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertFalse(hasattr(self.case.handler, 'buyback'))
        for index in (0, 19, 20, 2**32 - 1):
            raw = request(self.mall.actor, 204, struct.pack('>BQIB', 4, fixture.NPC, index, 0))
            self.assertIsNone(self.send(raw))
        for mid in (0x37e1, 0x37e3):
            self.assertIsNone(self.case.handler.handle_request(mid, request(self.mall.actor, 205, bytes(1), mid)))
        self.assert_unchanged(before, saved)

    def test_current_npc_sale_whitelist_has_no_recovered_timed_template(self):
        templates = set(MALL_ITEM_TRADE_INS) | set(LEGACY_MEMBERSHIP_VOUCHERS) | set(WAIST) | set(PATTERN_SALES) | {TICKET}
        self.assertEqual(len(templates), 33)
        self.assertEqual({str(t) for t in templates} & rules().keys(), set())
        self.assertTrue(all(initial_fields(t, 1795536000) == (0, 0) for t in templates))


class ExistingSoldRecordTests(unittest.TestCase):
    def setUp(self):
        self.case = portable_fixture.ShopSalesTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.enable_shop_pet()
        self.case.shop_open()

    def test_persisted_sold_record_buyback_write_failure_retry_and_reload(self):
        case = self.case
        item = NormalItem(30102001, 0x713000, 3, 4, flags=1)
        case.seed(item, bound_silver=0)
        case.handle_request(0x37de, case.sell_request(item.position))
        case.enter()
        case.shop_open()
        case.send(0x37e3, bytes(1))
        raw = case.buyback_request(0)
        before, saved = deepcopy(case.store.state), case.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('persisted buyback write failure')):
            reply = case.trade_reply(case.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.store.path.read_bytes(), saved)
        reply = case.trade_reply(case.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        restored, = case.store.state.items
        self.assertEqual(restored, replace(item, position=0))
        self.assertEqual(case.store.state.wallets['bound_silver'], 0)
        saved = case.store.path.read_bytes()
        case.handle_request(0x37de, raw)
        self.assertEqual(case.store.path.read_bytes(), saved)
        case.enter()
        self.assertEqual(case.store.state.items, [restored])
        self.assertEqual(case.store.state.identity['activities'][ACTIVITY], [])

    def test_synthetic_persisted_expiry_never_rebinds_old_index_or_resurrects_on_reload(self):
        # Boundary fixture only: no currently recovered money-sale template has a timed original rule.
        case = self.case
        deadline = int(case.fixture.clock()) + 10
        expiring = NormalItem(30102001, 0x713001, 2, 0, flags=1, expire_time=deadline)
        permanent = NormalItem(30102001, 0x713002, 3, 1)
        case.seed(expiring, permanent, bound_silver=0)
        for item in (expiring, permanent):
            reply = case.trade_reply(case.handle_request(0x37de, case.sell_request(item.position)), 3)
            self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(case.store.state.wallets['bound_silver'], 5)
        case.fixture.clock.now = deadline
        raw = case.buyback_request(0)
        before, saved = deepcopy(case.store.state), case.store.path.read_bytes()
        reply = case.trade_reply(case.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.store.path.read_bytes(), saved)
        case.enter()
        case.shop_open()
        case.send(0x37e3, bytes(1))
        self.assertEqual(case.host.pet_shop.sales.visible_guids, (permanent.guid,))
        reply = case.trade_reply(case.handle_request(0x37de, case.buyback_request(0)), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(case.store.state.items, [replace(permanent, position=0)])
        self.assertEqual(case.store.state.wallets['bound_silver'], 2)
        self.assertEqual(case.store.state.identity['activities'][ACTIVITY], [])
        case.enter()
        self.assertEqual(case.store.state.items, [replace(permanent, position=0)])


if __name__ == '__main__':
    print('NPC buyback verification store VERSION=' + str(VERSION), flush=True)
    unittest.main()
