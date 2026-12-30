"""原附赠/首购总价、收据迁移、原64字节协议、重放与原子失败。"""
from collections import Counter
import copy
from datetime import datetime
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from mall_protocol import build_first_buy_info
from native_mall_catalog import MallCatalog, CatalogError
from native_items import NormalItem
import test_native_mall as fixtures

ACTOR = fixtures.ACTOR


def totals(items):
    out = Counter()
    for item in items:
        out[item.template_id, item.flags] += getattr(item, 'count', 1)
    return out


class PromotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    setUp = fixtures.MallTests.setUp
    tearDown = fixtures.MallTests.tearDown
    error = fixtures.MallTests.error

    def attach(self, nonce='fresh', wallets=None):
        return fixtures.MallTests.attach(self, nonce, wallets, ordinary_history=False)

    def price_row(self, tid, count=1, first=False):
        product = self.catalog.products[tid]
        price = 0 if product['is_free'] else product['discount'] if product['use_discount'] else product['price']
        if first:
            total = self.catalog.promotions[tid]['first']['price']+price*(count-1)
        else:
            total = price*count
        return tid, count, total, product['currency_id']

    def test_all_6_current_regular_bonuses_purchase_reload_and_replay(self):
        for tid in (311, 4207, 4209, 9579, 10651, 10652):
            for count in (1, 3):
                with self.subTest(product=tid, count=count):
                    self.path = Path(self.tmp.name)/f'bonus-{tid}-{count}.json'
                    mall = self.attach(); initial = totals(mall.store.state.items)
                    row = self.price_row(tid, count)
                    limit = self.catalog.products[tid]['personal_limit_count']
                    if limit and count>limit:
                        before = copy.deepcopy(mall.store.state)
                        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), -68524)
                        self.assertEqual(mall.store.state, before)
                        self.assertFalse(mall.store.path.exists())
                        continue
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0)
                    product = self.catalog.products[tid]; promo = self.catalog.promotions[tid]
                    expected = Counter(initial)
                    for item in product['items']:
                        expected[item['template_id'], int(product['bound'])] += item['count']*count
                    expected[promo['bonus_item'], int(product['bound'])] += promo['bonus_count']*count
                    self.assertEqual(totals(mall.store.state.items), expected)
                    currency = {0:'points', 1:'bound_points', 2:'score'}[row[3]]
                    self.assertEqual(mall.store.state.wallets[currency], 1000000-row[2])
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    loaded = self.attach('reload')
                    self.assertEqual(totals(loaded.store.state.items), expected)

    def test_free_first_unit_plus_original_price_remaining_and_bonus_once(self):
        mall = self.attach(); row = self.price_row(313, 3, first=True)
        self.assertEqual(row, (313, 3, 16000, 1))
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0)
        self.assertEqual(mall.store.state.wallets['bound_points'], 984000)
        have = totals(mall.store.state.items)
        self.assertEqual(have[150300, 1], 3)
        self.assertEqual(have[9554047, 1], 1)
        self.assertEqual(mall.first_buy_info()[12+2//8] & (1<<(2%8)), 1<<2)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313)], tick=21))), 0)
        self.assertEqual(mall.store.state.wallets['bound_points'], 976000)
        self.assertEqual(totals(mall.store.state.items)[9554047, 1], 1)

    def test_all_21_current_first_products_deliver_bundle_and_one_first_bonus(self):
        checked = []
        for tid, promo in self.catalog.promotions.items():
            if 'first' not in promo:
                continue
            row = self.price_row(tid, 1, first=True)
            try:
                self.catalog.quote(dict(commodity_id=tid, count=row[1], price=row[2], price_type=row[3]), level=200, first_buy=True)
            except CatalogError:
                continue
            checked.append(tid)
            self.path = Path(self.tmp.name)/f'first-{tid}.json'
            mall = self.attach(); mall.role = {'level':200}
            before = totals(mall.store.state.items)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0, tid)
            product = self.catalog.products[tid]
            expected = Counter(before)
            for item in product['items']:
                expected[item['template_id'], int(product['bound'])] += item['count']
            expected[promo['first_bonus_item'], int(product['bound'])] += promo['first_bonus_count']
            self.assertEqual(totals(mall.store.state.items), expected, tid)
            self.assertIn(tid, mall.first_bought())
        self.assertEqual(len(checked), 21)
        type(self).verified_first_products = checked

    def test_duplicate_cart_rows_use_first_only_once(self):
        mall = self.attach()
        rows = [self.price_row(313, first=True), self.price_row(313, 2)]
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request(rows))), 0)
        self.assertEqual(mall.store.state.wallets['bound_points'], 984000)
        self.assertEqual(totals(mall.store.state.items)[150300, 1], 3)
        self.assertEqual(totals(mall.store.state.items)[9554047, 1], 1)
        self.path = Path(self.tmp.name)/'repeated-free.json'; mall = self.attach()
        before = copy.deepcopy(mall.store.state)
        self.assertLess(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313, first=True)]*2))), 0)
        self.assertEqual(mall.store.state, before)
        self.assertFalse(mall.store.path.exists())

    def test_cold_reload_retry_and_ordinary_price_after_first(self):
        mall = self.attach(); packet = fixtures.request([self.price_row(333, first=True)])
        self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        state = copy.deepcopy(mall.store.state); saved = mall.store.path.read_bytes()
        loaded = self.attach()
        self.assertEqual(self.error(loaded.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(totals(loaded.store.state.items), totals(state.items))
        self.assertLess(self.error(loaded.handle_request(0x3a6b, fixtures.request([self.price_row(333, first=True)], tick=20))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.error(loaded.handle_request(0x3a6b, fixtures.request([self.price_row(333)], tick=21))), 0)
        self.assertEqual(loaded.store.state.wallets['bound_points'], 991200)

    def test_old_single_line_receipt_marks_first_used_without_rewriting(self):
        mall = self.attach()
        receipt = dict(product_id='c313.0', template_id=150300, quantity=2, pack_count=1,
                       currency='bound_points', unit_price=8000, flags=1, purchase_limit=None)
        state = copy.deepcopy(mall.store.state); state.receipts['old-version-2'] = receipt
        mall.store._commit(state)
        loaded = self.attach('migrated')
        self.assertEqual(loaded.store.state.receipts['old-version-2'], receipt)
        self.assertIn(313, loaded.first_bought())
        self.assertEqual(self.error(loaded.handle_request(0x3a6b, fixtures.request([self.price_row(313)]))), 0)
        self.assertEqual(totals(loaded.store.state.items)[9554047, 1], 0)

    def test_positive_first_discount_is_authoritative(self):
        mall = self.attach(); row = self.price_row(421, first=True)
        mall.role = {'level':200}
        self.assertEqual(row, (421, 1, 12800, 1))
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0)
        self.assertEqual(mall.store.state.wallets['bound_points'], 987200)
        self.assertEqual(totals(mall.store.state.items)[6007021, 1], 1)

    def test_complete_104_slot_snapshot_preserves_every_other_progress_field(self):
        self.path = Path(self.tmp.name)/'complete.json'
        fixture = Path(__file__).resolve().parent/'items/reported_discard_input_20261111.json'
        self.path.with_suffix('.mall.json').write_bytes(fixture.read_bytes())
        mall = self.attach()
        self.assertEqual(mall.store.state.bag_slots, 104)
        self.assertNotIn(333, mall.first_bought())
        before = copy.deepcopy(mall.store.state)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(333, first=True)]))), 0)
        after = copy.deepcopy(mall.store.state)
        self.assertEqual(after.wallets, before.wallets)
        after.items = before.items; after.receipts = before.receipts; after.next_guid = before.next_guid
        self.assertEqual(after, before)

    def test_calendar_reset_does_not_reset_first_or_undercount_first_units(self):
        product = dict(self.catalog.products[313], personal_limit_period=3, personal_limit_count=3)
        stamp = lambda value: datetime.fromisoformat(value).replace(tzinfo=LOCAL_TIME).timestamp()
        with patch.dict(self.catalog.products, {313:product}):
            mall = self.attach(); mall.store.wall_clock = lambda: stamp('2026-11-12T12:00')
            self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313, 3, first=True)]))), 0)
            self.assertEqual(mall.personal_counts()[313], 3)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313)], tick=20))), -68524)
            mall.store.wall_clock = lambda: stamp('2026-11-13T00:00')
            self.assertEqual(mall.personal_counts()[313], 0)
            self.assertIn(313, mall.first_bought())
            self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313)], tick=21))), 0)
            self.assertEqual(mall.personal_counts()[313], 1)
            self.assertEqual(totals(mall.store.state.items)[9554047, 1], 1)

    def test_disk_failure_or_insufficient_money_preserves_first_and_all_state(self):
        mall = self.attach(); state = copy.deepcopy(mall.store.state)
        packet = fixtures.request([self.price_row(313, first=True)])
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            with self.assertRaises(OSError):
                mall.handle_request(0x3a6b, packet)
        self.assertEqual(mall.store.state, state)
        self.assertNotIn(313, mall.first_bought())
        self.assertFalse(mall.store.path.exists())
        self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        self.path = Path(self.tmp.name)/'no-money.json'; mall = self.attach(wallets=dict(points=0, bound_points=0, score=0))
        before = copy.deepcopy(mall.store.state)
        self.assertLess(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(421, first=True)]))), 0)
        self.assertEqual(mall.store.state, before)

    def test_bonus_capacity_failure_is_atomic_and_free_first_not_consumed(self):
        mall = self.attach()
        # Main item can merge, but its first bonus has no slot available.
        state = copy.deepcopy(mall.store.state)
        state.items = [NormalItem(150300, 10, 1, 0, flags=1)]+[
            NormalItem(2220250, 100+position, 9999, position) for position in range(1, state.bag_slots)]
        mall.store._commit(state); mall._restore(); saved = mall.store.path.read_bytes()
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixtures.request([self.price_row(313, first=True)]))), -68527)
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertNotIn(313, mall.first_bought())

    def test_protocol_bitmap_query_login_and_native_decoder(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent/'mall'))
        from emulate_empty_actor import CPU, OUTPUT, STREAM
        for ids in [[], [2,3,7,8,93,511], list(range(512))]:
            packet = build_first_buy_info(ids)
            self.assertEqual(struct.unpack_from('>III', packet), (76, 0x3a71, 0x3a71))
            cpu = CPU(packet[12:]); cpu.reg.update(rdx=0x3a71, r8=STREAM)
            self.assertEqual(cpu.run(0x3a60a60), (0, 64))
            self.assertEqual(cpu.bytes(OUTPUT, 64), packet[12:])
            for first_id in range(512):
                self.assertEqual(bool(packet[12+first_id//8] & (1<<(first_id%8))), first_id in ids)
            short = CPU(packet[12:-1]); short.reg.update(rdx=0x3a71, r8=STREAM)
            self.assertNotEqual(short.run(0x3a60a60)[0], 0)
        for ids in [[-1], [512], [True]]:
            with self.assertRaises(ValueError):
                build_first_buy_info(ids)
        mall = self.attach()
        self.assertEqual(mall.first_buy_info()[12:], bytes(64))
        query = struct.pack('>IIIIQI', 32, 0x3a67, 0, 1, ACTOR, 0x3a67)+bytes(4)
        self.assertIn(mall.first_buy_info(), mall.handle_request(0x3a67, query))
        self.assertIn(mall.first_buy_info(), mall.decorate_replies(0x320, []))


if __name__ == '__main__':
    unittest.main()
