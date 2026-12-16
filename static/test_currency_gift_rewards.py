"""天魁/胜负补给礼：原请求到账、限额、重登与原子失败；只用临时档。"""
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
import copy
import struct
import re
import unittest

import test_simple_gift_rewards as fixtures
from native_items import NormalItem
from money_protocol import build_money_sync
from native_mall_catalog import CatalogError

CASES = [(2490145, 'tiankui', 9, 2072), (2490147, 'native_money_6', 6, 2074)]


def result(packets):
    return struct.unpack_from('>i', packets[-1], 13)[0]


class CurrencyGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.SimpleRewardsTests.setUpClass()
        cls.catalog = fixtures.SimpleRewardsTests.catalog
        cls.gifts = fixtures.SimpleRewardsTests.gifts

    def setUp(self):
        fixtures.SimpleRewardsTests.setUp(self)

    attach = fixtures.SimpleRewardsTests.attach

    def test_all_original_min_level_conditions_and_unknown_scripts(self):
        checked = 0
        for product in self.catalog.products.values():
            match = re.fullmatch(r'\s*return\s+CheckActorMinLevel\(\s*([1-9]\d*)\s*\)\s*;?\s*', product['buy_condition'])
            if match is None or product['buy_exec']:
                continue
            checked += 1
            minimum = int(match[1])
            price = 0 if product['is_free'] else product['discount'] if product['use_discount'] else product['price']
            row = dict(commodity_id=product['id'], count=1, price=price, price_type=product['currency_id'])
            with self.assertRaisesRegex(CatalogError, '^actor_level_required$'):
                self.catalog.quote(row)
            with self.assertRaisesRegex(CatalogError, '^actor_level_too_low$'):
                self.catalog.quote(row, level=minimum-1)
            try:
                self.catalog.quote(row, level=minimum)
            except CatalogError as error:
                self.assertNotIn(str(error), ('actor_level_required', 'actor_level_too_low', 'scripted_or_unknown_condition'))
        self.assertEqual(checked, 58)
        for condition in ['return CheckActorMinLevel(41) or true', 'return CheckActorMinLevel(41); LuaAddActorMoney(2,100)',
                          'return CheckActorMinLevel(41,1)', 'return OtherCheck(41)']:
            product = dict(self.catalog.products[2072], buy_condition=condition)
            with patch.dict(self.catalog.products, {2072: product}):
                with self.assertRaisesRegex(CatalogError, '^scripted_or_unknown_condition$'):
                    self.catalog.quote(dict(commodity_id=2072, count=1, price=50, price_type=1), level=200)

    def test_purchase_gate_live_level_retry_and_original_weekly_limit(self):
        for tid, _, _, product in CASES:
            mall, handler = self.attach(150020, 1, name=f'gate-{tid}')
            mall.role = handler.role
            mall.role['level'] = 40
            mall.store._commit(copy.deepcopy(mall.store.state))
            before = copy.deepcopy(mall.store.state)
            saved = mall.store.path.read_bytes()
            body = struct.pack('>BiiiiB', 0, 1, product, 60, 3000, 1) + bytes(5) + struct.pack('>ii', -1, 0)
            raw = struct.pack('>IIIIQI', 28+len(body), 0x3a6b, 0, 1, fixtures.ACTOR, 0x3a6b) + body
            packets = mall.handle_request(0x3a6b, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -68520)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            mall.role['level'] = 41
            packets = mall.handle_request(0x3a6b, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == tid), 60)
            self.assertEqual(mall.store.state.wallets['bound_points'], before.wallets['bound_points']-3000)
            saved = mall.store.path.read_bytes()
            body = struct.pack('>BiiiiB', 0, 1, product, 1, 50, 1) + bytes(5) + struct.pack('>ii', -1, 0)
            raw = struct.pack('>IIIIQI', 28+len(body), 0x3a6b, 0, 2, fixtures.ACTOR, 0x3a6b) + body
            packets = mall.handle_request(0x3a6b, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -68524)
            self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_treasure_missing_open_rules_reject_before_charge(self):
        for product_id in (11603, 11604):
            mall, handler = self.attach(150020, 1, name=f'pending-{product_id}')
            mall.role = handler.role
            mall.store._commit(copy.deepcopy(mall.store.state))
            before = copy.deepcopy(mall.store.state)
            saved = mall.store.path.read_bytes()
            product = self.catalog.products[product_id]
            price = 0 if product['is_free'] else product['discount'] if product['use_discount'] else product['price']
            row = dict(commodity_id=product_id, count=1, price=price, price_type=product['currency_id'])
            body = struct.pack('>BiiiiB', 0, 1, product_id, 1, price, product['currency_id']) + bytes(5) + struct.pack('>ii', -1, 0)
            raw = struct.pack('>IIIIQI', 28+len(body), 0x3a6b, 0, 1, fixtures.ACTOR, 0x3a6b) + body
            with patch('gift_weighted_rules.load_treasure_rules',return_value={}):
                with self.assertRaisesRegex(CatalogError, '^item_consumer_not_recovered$'):
                    self.catalog.quote(row, level=200)
                packets = mall.handle_request(0x3a6b, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -68520)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_original_mall_purchase_then_use_preserves_exact_payment(self):
        for tid, currency, _, product in CASES:
            mall, handler = self.attach(150020, 1, name=f'buy-{tid}')
            mall.role = handler.role
            before = copy.deepcopy(mall.store.state)
            body = struct.pack('>BiiiiB', 0, 1, product, 2, 100, 1) + bytes(5) + struct.pack('>ii', -1, 0)
            raw = struct.pack('>IIIIQI', 28+len(body), 0x3a6b, 0, 1, fixtures.ACTOR, 0x3a6b) + body
            packets = mall.handle_request(0x3a6b, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            source = next(i for i in mall.store.state.items if i.template_id == tid)
            self.assertEqual(source.count, 2)
            expected_wallets = dict(before.wallets)
            expected_wallets['bound_points'] -= 100
            self.assertEqual(mall.store.state.wallets, expected_wallets)
            self.assertEqual(result(handler.handle_request(0x3e80, fixtures.request(slot=source.position))), 0)
            expected_wallets[currency] = 100
            self.assertEqual(mall.store.state.wallets, expected_wallets)
            self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == tid), 1)

    def test_caps_and_levels_leave_full_state_untouched_on_rejection(self):
        for tid, currency, _, _ in CASES:
            for balance, level, batch in [(49901, 41, 1), (50000, 41, 1), (0, 40, 1), (0, 41, 2)]:
                with self.subTest(tid=tid, balance=balance, level=level, batch=batch):
                    mall, handler = self.attach(tid, 2, name=f'reject-{tid}-{balance}-{level}-{batch}')
                    proposed = copy.deepcopy(mall.store.state)
                    proposed.wallets[currency] = balance
                    mall.store._commit(proposed)
                    handler.role['level'] = level
                    before = copy.deepcopy(mall.store.state)
                    saved = mall.store.path.read_bytes()
                    packets = handler.handle_request(0x3e80, fixtures.request(batch=batch))
                    self.assertNotEqual(result(packets), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_exact_cap_current_money_metadata_and_reload_replay(self):
        for tid, currency, index, _ in CASES:
            for flags in (0, 1):
                with self.subTest(tid=tid, flags=flags):
                    name = f'cap-{tid}-{flags}'
                    mall, handler = self.attach(tid, 2, name=name, flags=flags)
                    proposed = copy.deepcopy(mall.store.state)
                    proposed.wallets[currency] = 49900
                    mall.store._commit(proposed)
                    mall.money_template = build_money_sync(fixtures.ACTOR, list(range(38)),
                        negative=list(range(100, 138)), weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                        accumulated=[(i, i+6, i+7, i+8, i+9) for i in range(38)])
                    expected_packet = bytearray(mall.money())
                    struct.pack_into('>Q', expected_packet, 20+index*8, 50000)
                    raw = fixtures.request()
                    packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(result(packets), 0)
                    money = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6cd)
                    self.assertEqual(money, expected_packet)
                    self.assertEqual(mall.store.state.wallets[currency], 50000)
                    self.assertEqual(mall.store.state.items, [NormalItem(tid, 5, 1, 7, flags=flags)])
                    saved = mall.store.path.read_bytes()
                    reloaded, again = self.attach(tid, 2, name=name, flags=flags)
                    self.assertEqual(reloaded.store.state.wallets[currency], 50000)
                    self.assertEqual(result(again.handle_request(0x3e80, raw)), 0)
                    self.assertEqual(reloaded.store.path.read_bytes(), saved)
                    self.assertNotEqual(result(again.handle_request(0x3e80, fixtures.request(tick=2))), 0)
                    self.assertEqual(reloaded.store.path.read_bytes(), saved)

    def test_cooldown_and_second_real_click_after_reload(self):
        for tid, currency, _, _ in CASES:
            name = f'cooldown-{tid}'
            mall, handler = self.attach(tid, 2, name=name)
            self.assertEqual(result(handler.handle_request(0x3e80, fixtures.request())), 0)
            saved = mall.store.path.read_bytes()
            reloaded, handler = self.attach(tid, 2, name=name)
            self.assertNotEqual(result(handler.handle_request(0x3e80, fixtures.request(tick=2))), 0)
            self.assertEqual(reloaded.store.path.read_bytes(), saved)
            self.now += .3
            self.assertEqual(result(handler.handle_request(0x3e80, fixtures.request(tick=2))), 0)
            self.assertEqual(reloaded.store.state.wallets[currency], 200)
            self.assertEqual(reloaded.store.state.items, [])

    def test_failed_save_leaves_no_debit_credit_receipt_or_success(self):
        for tid, currency, _, _ in CASES:
            mall, handler = self.attach(tid, 2, name=f'fail-{tid}')
            mall.store._commit(copy.deepcopy(mall.store.state))
            before = copy.deepcopy(mall.store.state)
            saved = mall.store.path.read_bytes()
            raw = fixtures.request()
            with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                io_failed = handler.handle_request(0x3e80, raw)
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.assertEqual(result(handler.handle_request(0x3e80, raw)), 0)
            self.assertEqual(mall.store.state.wallets[currency], 100)

    def test_complete_reported_role_copy_preserves_other_progress(self):
        for tid, currency, _, _ in CASES:
            name = f'complete-{tid}'
            fixture = Path(__file__).parent/'items/reported_discard_input_20261111.json'
            (self.root/(name+'.mall.json')).write_bytes(fixture.read_bytes())
            mall, handler = self.attach(tid, 2, name=name)
            proposed = copy.deepcopy(mall.store.state)
            proposed.items = [i for i in proposed.items if (i.container, i.position) != (2, 7)]
            guid = max(i.guid for i in [*proposed.items, *proposed.equipped, *proposed.installed_bags]) + 1
            source = NormalItem(tid, guid, 2, 7, flags=1)
            proposed.items.append(source)
            proposed.wallets[currency] = 17
            mall.store._commit(proposed)
            mall._restore()
            before = copy.deepcopy(mall.store.state)
            self.assertEqual(result(handler.handle_request(0x3e80, fixtures.request())), 0)
            expected = copy.deepcopy(before)
            expected.items = [replace(i, count=1) if i.guid == guid else i for i in before.items]
            expected.wallets[currency] = 117
            counter = {'tiankui':'1619', 'native_money_6':'1763'}[currency]
            expected.achievements['counters'][counter] = expected.achievements['counters'].get(counter, 0)+100
            actual = copy.deepcopy(mall.store.state)
            self.assertEqual(len(actual.receipts), len(before.receipts)+1)
            actual.receipts = before.receipts
            self.assertEqual(actual.gift_ready_at[tid], self.now+.2)
            actual.gift_ready_at = before.gift_ready_at
            self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
