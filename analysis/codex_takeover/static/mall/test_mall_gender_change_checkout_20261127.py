"""照性会话不满足边界：真实拒购/拒用、混合车原子性及历史已付回执兼容。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from build_create_role_probe import Reader
from native_purchase_store import Offer
from native_mall_catalog import GENDER_CHANGE_SESSION_UNAVAILABLE
from native_role_face import (CHANGE_GENDER, CHANGE_GENDER_RESULT,
                              REJECTED, gender_target_available)
from native_role_store import load_roles, save_roles
from native_system_chat import build_system_chat
from static import test_career_session_integration as role_fixtures
from static import test_native_mall as mall_fixtures

PILL = 2490231
PRODUCTS = {2796: ('points', 0, 0), 2797: ('bound_points', 1, 1)}


class GenderChangeCheckoutBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.case = role_fixtures.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        # 此组明确构造不在新支持子集内的career0；保留完整捕获model及原表合法目标。
        original = dict(self.case.session.roles.roles[0], career=0, level=160)
        self.actor = original['actor_id']
        self.roles_path = self.case.root / 'offline_roles.json'
        save_roles(self.roles_path, [original])
        self.case.session.close()
        self.session = self.case.fresh()
        self.addCleanup(lambda: self.session.close())
        self.case.login(self.session)
        self.case.select(self.session, original)
        self.attach_store()
        self.initial = bytes.fromhex(self.session.role['model'])
        reader = Reader(self.initial)
        self.assertEqual(reader.model()[0], self.initial)
        reader.end()
        self.old_gender, = struct.unpack_from('>i', self.initial)
        config = json.loads((ROOT / 'static/mall/gender_change_commit_evidence_20261127.json').read_bytes())
        allowed = config['tables']['current_sfc_config']['available_genders'][str(original['career'])]
        target = next(gender for gender in allowed if gender != self.old_gender)
        self.target = struct.pack('>i', target) + self.initial[4:]
        # 原表目标存在只证明目标配置，不建立组队/战斗/易容或实体owner资格。
        self.assertTrue(gender_target_available(self.session.role))
        self.assertEqual(self.session.role['career'], 0)
        self.assertIsNotNone(self.session.gender_change_issue())
        self.assertEqual(self.count(PILL), 0)
        self.assertTrue(self.store.path.is_relative_to(self.case.root))

    error = mall_fixtures.MallTests.error

    def attach_store(self):
        self.mall = self.session.active[2]
        self.store = self.mall.store
        stamp = int(self.store.wall_clock())
        self.store.wall_clock = lambda: stamp

    def count(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def saved(self):
        return (self.roles_path.read_bytes(), self.store.path.read_bytes(),
                deepcopy(self.store.state), dict(self.mall.items.bag.items), deepcopy(self.session.role))

    def row(self, product):
        currency, currency_id, flags = PRODUCTS[product]
        row = self.mall.catalog.products[product]
        self.assertEqual(row['items'], [dict(template_id=PILL, count=1)])
        self.assertEqual((row['price'], row['use_discount'], row['discount'], row['effective_base_price']),
                         (28800, 1, 22800, 22800))
        self.assertEqual((row['currency_id'], row['bound'], row['buy_condition'], row['buy_exec'], row['off_sell']),
                         (currency_id, flags, '', '', 0))
        self.assertNotIn(product, self.mall.catalog.promotions)
        return product, 1, 22800, currency_id

    def buy(self, packet, *, error=-68520, reason=GENDER_CHANGE_SESSION_UNAVAILABLE):
        replies = self.session.handle_request(0x3a6b, packet)
        self.assertEqual(self.error(replies), error)
        event = next(fields for args, fields in reversed(self.case.events) if args == ('mall_purchase',))
        self.assertEqual(event['reason'], reason)
        if error:
            self.assertFalse(event['new_commit'])
            self.assertIn(build_system_chat(self.session.gender_change_issue() + '本次未扣款。',
                                           server_time=int(self.store.wall_clock())), replies)
        return event

    def gender_request(self, tick, *, item=PILL, actor=None, unlocks=()):
        actor = self.actor if actor is None else actor
        body = self.target + struct.pack('>ii', item, len(unlocks))
        body += b''.join(struct.pack('>i', value) for value in unlocks)
        return struct.pack('>IIQQI', 28 + len(body), CHANGE_GENDER, tick, actor, CHANGE_GENDER) + body

    def use_rejected(self, packet):
        replies = self.session.handle_request(CHANGE_GENDER, packet)
        result, = [reply for reply in replies if role_fixtures.op(reply) == CHANGE_GENDER_RESULT]
        self.assertEqual(result[12:], struct.pack('>Qii', self.actor, self.old_gender, REJECTED) + self.initial)
        self.assertIn(build_system_chat(self.session.gender_change_issue(),
                                       server_time=int(self.store.wall_clock())), replies)
        self.assertFalse(any(role_fixtures.op(reply) in (0x4268, 0x4269) for reply in replies))

    def historical_paid_fixture(self, tick):
        # 仅重建临时档中的历史已付交易；不调用或放宽当前商城quote拒购规则。
        packet = mall_fixtures.request([self.row(product) for product in PRODUCTS],
                                       tick=tick, actor=self.actor)
        token = self.mall.nonce + ':' + hashlib.sha256(packet).hexdigest()
        entries = [(Offer(f'c{product}.0', PILL, 1, currency, 22800, flags), 1)
                   for product, (currency, _, flags) in PRODUCTS.items()]
        wallets = dict(self.store.state.wallets)
        self.assertTrue(self.store.purchase_cart(entries, token, record_family_rebate=True))
        self.mall._restore()
        wallets['points'] -= 22800
        wallets['bound_points'] -= 22800
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertEqual(self.count(PILL), 2)
        self.assertEqual({item.flags for item in self.store.state.items if item.template_id == PILL}, {0, 1})
        return packet, token

    def cold_login(self):
        nonce = self.mall.nonce
        self.session.close()
        self.session = self.case.fresh()
        login = self.case.login(self.session)
        role, = load_roles(self.roles_path)
        self.assertEqual(login['roles'][0]['model'], self.initial)
        self.case.select(self.session, role)
        self.attach_store()
        self.assertNotEqual(self.mall.nonce, nonce)
        self.assertEqual(self.session.role['model'], self.initial.hex())

    def test_original_target_does_not_allow_either_new_mall_purchase(self):
        before = self.saved()
        for tick, product in enumerate(PRODUCTS, 900):
            with self.subTest(product=product):
                packet = mall_fixtures.request([self.row(product)], tick=tick, actor=self.actor)
                with patch.object(self.mall.catalog, 'quote', wraps=self.mall.catalog.quote) as quote:
                    self.buy(packet)
                quote.assert_called_once()
                self.assertEqual(quote.call_args.kwargs['role_model'], self.initial.hex())
                self.assertIs(quote.call_args.kwargs['gender_change_available'], False)
                self.assertEqual(self.saved(), before)
        self.assertFalse(list(self.case.root.glob('*.pending.json')))

    def test_direct_use_rejects_held_pills_replays_and_invalid_owner_without_writes(self):
        self.historical_paid_fixture(910)
        # 2490232无本商城商品；只声明历史持有的临时前置资产，不声明正常获取链。
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('preowned.2490232', 2490232, 1, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.mall._restore()
        before = self.saved()
        for item, unlocks in ((2490231, ()), (2490232, tuple(range(27101, 27111)))):
            packet = self.gender_request(911, item=item, unlocks=unlocks)
            for _ in range(2):
                self.use_rejected(packet)
                self.assertEqual(self.saved(), before)
        self.assertEqual(self.session.handle_request(CHANGE_GENDER,
                         self.gender_request(912, actor=self.actor + 1)), [])
        malformed = self.gender_request(913)[:-1]
        malformed = struct.pack('>I', len(malformed)) + malformed[4:]
        self.assertEqual(self.session.handle_request(CHANGE_GENDER, malformed), [])
        self.assertEqual(self.saved(), before)
        self.assertEqual((self.count(2490231), self.count(2490232)), (2, 1))
        self.cold_login()
        self.assertEqual((self.count(2490231), self.count(2490232)), (2, 1))
        restored = self.saved()
        self.use_rejected(self.gender_request(914))
        self.assertEqual(self.saved(), restored)
        self.assertFalse(list(self.case.root.glob('*.pending.json')))

    def test_mixed_carts_preserve_wallet_items_and_receipts_in_either_order(self):
        ordinary = (256, 1, 6800, 0)
        # 先通过真实会话证明普通商品可买，再检查每种顺序均不能部分提交。
        self.buy(mall_fixtures.request([ordinary], tick=920, actor=self.actor), error=0, reason=None)
        before = self.saved()
        for index, product in enumerate(PRODUCTS):
            for reverse in (False, True):
                rows = [ordinary, self.row(product)]
                if reverse:
                    rows.reverse()
                with self.subTest(product=product, reverse=reverse):
                    self.buy(mall_fixtures.request(rows, tick=921 + 2 * index + reverse, actor=self.actor))
                    self.assertEqual(self.saved(), before)
        self.assertFalse(list(self.case.root.glob('*.pending.json')))

    def test_historical_paid_receipt_replays_once_but_new_nonce_stays_session_unavailable(self):
        packet, token = self.historical_paid_fixture(930)
        before = self.saved()
        with patch.object(self.mall.catalog, 'quote', wraps=self.mall.catalog.quote) as quote:
            for _ in range(2):
                self.assertFalse(self.buy(packet, error=0, reason=None)['new_commit'])
        quote.assert_not_called()
        self.assertEqual(self.saved(), before)
        wallets = dict(self.store.state.wallets)
        receipt = deepcopy(self.store.state.receipts[token])
        self.cold_login()
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertEqual(self.store.state.receipts[token], receipt)
        self.assertEqual(self.count(PILL), 2)
        restored = self.saved()
        self.buy(packet)
        self.buy(mall_fixtures.request([self.row(2796)], tick=931, actor=self.actor))
        self.use_rejected(self.gender_request(932))
        self.assertEqual(self.saved(), restored)
        self.assertFalse(list(self.case.root.glob('*.pending.json')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
