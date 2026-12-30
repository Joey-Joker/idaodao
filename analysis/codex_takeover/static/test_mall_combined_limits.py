"""Original two-SKU weekly quotas and the delivered supply-box chain."""
import copy
import struct
import unittest
from datetime import datetime
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from native_role_store import save_roles
from test_mall_fashion_gender import fixture, result
import test_native_mall as mall_fixture
from test_native_mall import request as purchase
from test_native_select_gifts import request as select


GROUPS = (
    ((10493, 680, 1), (10494, 380, 0)),
    ((10495, 1680, 1), (10496, 780, 0)),
)
BEFORE_RESET = datetime(2026, 11, 15, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp()


def row(offer, count):
    product, unit, currency = offer
    return product, count, unit * count, currency


class CombinedMallQuotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mall_fixture.MallTests.setUpClass()

    def test_cross_currency_counts_persist_and_reset_per_independent_weekly_group(self):
        for first, second in GROUPS:
            for a, b in ((first, second), (second, first)):
                with self.subTest(first=a[0]):
                    case = mall_fixture.MallTests()
                    case.setUp()
                    self.addCleanup(case.tearDown)
                    mall = case.attach(ordinary_history=False)
                    now = [BEFORE_RESET]
                    mall.store.wall_clock = lambda: now[0]
                    payload = purchase([row(a, 14)], 1)
                    self.assertEqual(case.error(mall.handle_request(0x3a6b, payload)), 0)
                    cold = case.attach(ordinary_history=False)
                    cold.store.wall_clock = lambda: now[0]
                    self.assertEqual(cold.personal_counts().get(a[0]), 14)
                    saved = cold.store.path.read_bytes()
                    before = copy.deepcopy(cold.store.state)
                    other = GROUPS[1][0] if first[0] == 10493 else GROUPS[0][0]
                    rejected = purchase([row(other, 1), row(b, 2)], 2)
                    self.assertEqual(case.error(cold.handle_request(0x3a6b, rejected)), -68524)
                    self.assertEqual(cold.store.state, before)
                    self.assertEqual(cold.store.path.read_bytes(), saved)
                    final = purchase([row(b, 1), row(other, 15)], 3)
                    self.assertEqual(case.error(cold.handle_request(0x3a6b, final)), 0)
                    self.assertEqual({k: cold.personal_counts()[k] for k in (a[0], b[0], other[0])},
                                     {a[0]: 14, b[0]: 1, other[0]: 15})
                    saved = cold.store.path.read_bytes()
                    self.assertEqual(case.error(cold.handle_request(0x3a6b, purchase([row(b, 1)], 4))), -68524)
                    self.assertEqual(cold.store.path.read_bytes(), saved)
                    now[0] += 1
                    self.assertEqual(cold.personal_counts()[a[0]], 0)
                    self.assertEqual(cold.personal_counts()[b[0]], 0)
                    self.assertEqual(case.error(cold.handle_request(0x3a6b, final)), 0)
                    self.assertEqual(cold.store.path.read_bytes(), saved)
                    self.assertEqual(case.error(cold.handle_request(0x3a6b, purchase([row(a, 7), row(b, 8)], 5))), 0)

    def test_same_cart_applies_shared_quota_and_failed_save_keeps_slots_free(self):
        for a, b in GROUPS:
            with self.subTest(group=a[0]):
                case = mall_fixture.MallTests()
                case.setUp()
                self.addCleanup(case.tearDown)
                mall = case.attach(ordinary_history=False)
                mall.persist()
                before = copy.deepcopy(mall.store.state)
                saved = mall.store.path.read_bytes()
                for rows in ([row(a, 8), row(b, 8)], [row(a, 6), row(b, 5), row(a, 5)]):
                    self.assertEqual(case.error(mall.handle_request(0x3a6b, purchase(rows))), -68524)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                valid = purchase([row(a, 7), row(b, 8)], 21)
                with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                    with self.assertRaises(OSError):
                        mall.handle_request(0x3a6b, valid)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(case.error(mall.handle_request(0x3a6b, valid)), 0)
                saved = mall.store.path.read_bytes()
                self.assertEqual(case.error(mall.handle_request(0x3a6b, valid)), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_four_products_buy_open_and_use_guaranteed_choice_boxes_in_session(self):
        case = fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], level=130)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        mall = session.active[2]
        wallets = dict(mall.store.state.wallets)
        offers = [offer for group in GROUPS for offer in group]
        packet = purchase([row(offer, 1) for offer in offers], 11, actor=role['actor_id'])
        self.assertEqual(result(session.handle_request(0x3a6b, packet), 0x3a6c), 0)
        self.assertEqual(mall.store.state.wallets, {
            **wallets, 'points': wallets['points'] - 1160,
            'bound_points': wallets['bound_points'] - 2360,
        })
        def quantity(tid):
            return sum(item.count for item in mall.store.state.items if item.template_id == tid)
        now = [100.]
        handler = session.gifts
        handler.clock = lambda: now[0]
        for index, (parent, child) in enumerate(((45110101, 45110002), (45110102, 45110003))):
            self.assertEqual(quantity(parent), 2)
            for turn in range(2):
                now[0] += 1
                optional = quantity(45110201)
                guaranteed = quantity(child)
                handler.randbelow = (lambda size: 0) if turn else (lambda size: size - 1)
                item = next(item for item in mall.store.state.items if item.template_id == parent)
                raw = select(30 + index * 10 + turn, item.position, actor=role['actor_id'], indices=(), amounts=())
                replies = session.handle_request(0x3e80, raw)
                self.assertEqual(result(replies, 0x3e81, 13), 0,
                                 [event for event in case.events if event[0] and event[0][0] == 'gift_use_rejected'][-1:])
                self.assertEqual(quantity(child), guaranteed + 4)
                self.assertEqual(quantity(45110201), optional + turn)
            self.assertEqual(quantity(parent), 0)
            self.assertGreater(quantity(child), 0)
            choices = handler.catalog['items'][str(child)]['choices']
            for turn, choice in enumerate(choices):
                now[0] += 1
                item = next(item for item in mall.store.state.items if item.template_id == child)
                previous = quantity(child)
                expected = {grant['template_id']: (quantity(grant['template_id']), grant['count'])
                            for grant in choice['grants']}
                raw = select(70 + index * 10 + turn, item.position, actor=role['actor_id'], indices=(turn,))
                replies = session.handle_request(0x3e80, raw)
                self.assertEqual(result(replies, 0x3e81, 13), 0,
                                 [event for event in case.events if event[0] and event[0][0] == 'gift_use_rejected'][-1:])
                self.assertEqual(quantity(child), previous - 1)
                for tid, (before, count) in expected.items():
                    self.assertEqual(quantity(tid), before + count)
