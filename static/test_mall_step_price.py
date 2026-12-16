"""3514 checkout from its original price tiers through Shenbing consumption."""
import copy
import struct
import unittest
from datetime import datetime
from unittest.mock import patch

import test_career_session_integration as fixture
import test_native_mall as mall_fixture
from mall_period_policy import LOCAL_TIME
from native_role_store import save_roles
from test_mall_fashion_gender import result


PRODUCT = 3514
MATERIAL = 1082002
BEFORE_RESET = datetime(2026, 11, 15, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp()


def row(count, total):
    return PRODUCT, count, total, 1


def quantity(store):
    return sum(item.count for item in store.state.items if item.template_id == MATERIAL)


class StepPriceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mall_fixture.MallTests.setUpClass()

    def setUp(self):
        self.case = mall_fixture.MallTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.now = BEFORE_RESET
        self.mall = self.attach()

    def attach(self, wallets=None):
        mall = self.case.attach(wallets=wallets, ordinary_history=False)
        mall.store.wall_clock = lambda: self.now
        return mall

    def send(self, rows, tick=19):
        raw = mall_fixture.request(rows, tick=tick)
        return self.case.error(self.mall.handle_request(0x3a6b, raw))

    def test_all_tier_boundaries_and_tail(self):
        cases = [
            (0, 1, 300), (0, 10, 3000), (0, 60, 102500),
            (9, 2, 1050), (19, 2, 1950), (29, 2, 3200),
            (39, 2, 5000), (49, 3, 9000), (50, 1, 3000),
            (9998, 1, 3000),
        ]
        for previous, count, total in cases:
            with self.subTest(previous=previous, count=count):
                request = dict(commodity_id=PRODUCT, count=count, price=total, price_type=1)
                offers = self.mall.catalog.quote(request, now=self.now, purchased_count=previous)
                self.assertEqual(sum(offer.unit_price * count for offer, count in offers), total)
                self.assertEqual(sum(count for _, count in offers), count)
                self.assertTrue(all(o.template_id == MATERIAL and o.flags == 1 for o, _ in offers))

    def test_duplicate_cart_rows_share_tier_cursor_and_charge_exactly(self):
        self.mall.persist()
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        for rows in ([row(9, 2700), row(3, 900)], [row(9, 2700), row(3, 2250)]):
            self.assertEqual(self.send(rows), -68520)
            self.assertEqual(self.mall.store.state, before)
            self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.send([row(9, 2700), row(3, 1800)]), 0)
        self.assertEqual(self.mall.store.state.wallets['bound_points'], before.wallets['bound_points'] - 4500)
        self.assertEqual(quantity(self.mall.store), 12)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 12)
        receipts = next(iter(self.mall.store.state.receipts.values()))['lines']
        self.assertEqual([(line['quantity'], line['unit_price']) for line in receipts], [(9, 300), (1, 300), (2, 750)])
        self.assertEqual(len({line['product_id'] for line in receipts}), 2)

    def test_week_reset_tail_and_paid_request_replay(self):
        self.assertEqual(self.send([row(49, 69500)], 1), 0)
        self.mall = self.attach()
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 49)
        self.assertEqual(self.send([row(3, 9000)], 2), 0)
        self.assertEqual(self.send([row(1, 3000)], 3), 0)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 53)
        self.assertEqual(quantity(self.mall.store), 53)
        saved = self.mall.store.path.read_bytes()
        self.now += 1
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 0)
        self.assertEqual(self.send([row(3, 9000)], 2), 0)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.send([row(1, 300)], 4), 0)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 1)
        self.assertEqual(quantity(self.mall.store), 54)

    def test_original_weekly_limit_remains_effective_after_tier_split(self):
        self.mall = self.attach(wallets={'points': 1000000, 'bound_points': 100000000, 'score': 1000000})
        self.assertEqual(self.send([row(9999, 29919500)]), 0)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 9999)
        self.assertEqual(quantity(self.mall.store), 9999)
        saved = self.mall.store.path.read_bytes()
        self.mall = self.attach()
        self.assertEqual(self.send([row(1, 3000)], 20), -68524)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_failed_save_does_not_advance_tier(self):
        self.assertEqual(self.send([row(9, 2700)]), 0)
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            with self.assertRaises(OSError):
                self.send([row(2, 1050)], 20)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 9)
        self.assertEqual(self.send([row(2, 1050)], 20), 0)
        self.assertEqual(self.mall.personal_counts()[PRODUCT], 11)

    def test_session_purchase_material_then_use_it_to_upgrade_shenbing(self):
        case = fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=130)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.shenbing = dict(rows={1: dict(level=0, zhiliao={}, zhuhun=0)}, qls_enabled=0, last_toggle=0)
        mall.store._commit(state)
        mall._restore()
        self.assertEqual(quantity(mall.store), 0)
        packet = mall_fixture.request([row(11, 3750)], actor=role['actor_id'])
        self.assertEqual(result(session.handle_request(0x3a6b, packet), 0x3a6c), 0)
        self.assertEqual(quantity(mall.store), 11)
        self.assertEqual(mall.store.state.wallets['bound_points'], state.wallets['bound_points'] - 3750)
        upgrade = struct.pack('>IIQQIi', 32, 0x76c5, 21, role['actor_id'], 0x76c5, 1)
        replies = session.handle_request(0x76c5, upgrade)
        self.assertEqual(result(replies, 0x76c6), 0)
        self.assertEqual(mall.store.state.shenbing['rows'][1]['level'], 1)
        self.assertEqual(quantity(mall.store), 10)
        self.assertEqual(mall.personal_counts()[PRODUCT], 11)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        cold_mall = cold.active[2]
        self.assertEqual(cold_mall.store.state.shenbing['rows'][1]['level'], 1)
        self.assertEqual(quantity(cold_mall.store), 10)
        self.assertEqual(cold_mall.personal_counts()[PRODUCT], 11)
