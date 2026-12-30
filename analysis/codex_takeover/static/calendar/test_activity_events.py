"""签到、购买、荡寇的真实提交与周目标联动，只写临时存档。"""
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from native_purchase_store import PurchaseStore, Offer, PurchaseError
from native_mall_catalog import MallCatalog
from native_welfare import Welfare
from native_weekly_calendar import WeeklyCalendar
from native_daily_calendar import DailyCalendar
from native_activity_calendar import ActivityCalendar
from native_items import NormalItem
import welfare_protocol as welfare
import calendar_protocol as weekly

ACTOR = 281475032260659


def request(mid, value=0, sequence=1):
    return struct.pack('>IIIIQIi', 32, mid, 0, sequence, ACTOR, mid, value)


class ActivityEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.now = datetime(2026, 11, 11, 12, tzinfo=timezone(timedelta(hours=8))).timestamp()
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
                                   initial_wallets={'points': 100, 'bound_points': 1000},
                                   initial_items=[NormalItem(9554048, 1001, 2, 0, flags=1)],
                                   wall_clock=lambda: self.now)
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None,
                                    snapshot_packets=lambda: [], money=lambda: b'money')
        self.role = dict(level=150, career=5)
        self.signin = Welfare(self.mall, self.role, 'a' * 32, lambda *a, **k: None,
                              clock=lambda: self.now)
        self.weekly = WeeklyCalendar(self.mall, self.role, 'b' * 32, lambda *a, **k: None,
                                     clock=lambda: self.now)
        self.signin.initial()

    def claim(self, sequence=1):
        return self.signin.handle_request(welfare.SIGNIN, request(welfare.SIGNIN, sequence=sequence))

    def test_signin_success_retries_next_day_reload_and_weekly_reward(self):
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {})
        self.claim()
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7105': 1})
        saved = self.path.read_bytes()
        self.claim(); self.claim(2); self.weekly.initial()
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 86400
        self.claim(3)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7105': 2})
        self.weekly.handle_request(weekly.WEEKLY_COMPLETE_REQ, request(weekly.WEEKLY_COMPLETE_REQ, 20021))
        self.assertIn(20021, self.store.state.weekly_calendar['claimed'])
        self.assertEqual(self.store.state.weekly_calendar['experience'], 25)
        loaded = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.now)
        self.assertEqual(loaded.state.weekly_calendar, self.store.state.weekly_calendar)

    def test_signin_disk_failure_and_registered_login_never_count(self):
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('test disk failure')):
            self.claim()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.weekly.initial()
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {})
        self.claim()
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7105': 1})

    def test_prior_success_today_reconciles_once_without_backfilling_login_days(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.welfare['claimed_day'] = 20261111
        self.store._commit(proposed)
        packets = self.weekly.initial()
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7105': 1})
        stat = [struct.unpack('>IiI', p[12:]) for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d6c]
        self.assertIn((7105, 0, 1), stat)
        self.weekly.initial()
        self.now += 7 * 86400
        self.weekly.initial()
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {})

    def test_purchase_counts_orders_not_quantity_and_excludes_other_carts(self):
        offer = Offer('calendar-test.shop', 9554048, 1, 'points', 1, 1)
        self.store.purchase_cart([(offer, 5)], 'shop-1', weekly_level=150)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7094': 1})
        saved = self.path.read_bytes()
        self.assertFalse(self.store.purchase_cart([(offer, 5)], 'shop-1', weekly_level=150))
        self.assertEqual(self.path.read_bytes(), saved)
        self.store.purchase_cart([(offer, 1)], 'unrelated-cart')
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7094': 1})
        with self.assertRaises(PurchaseError):
            self.store.purchase_cart([(offer, 1000)], 'unpaid', weekly_level=150)
        before = copy.deepcopy(self.store.state)
        with patch('native_purchase_store.os.replace', side_effect=OSError('test disk failure')):
            with self.assertRaises(OSError):
                self.store.purchase_cart([(offer, 1)], 'shop-2', weekly_level=150)
        self.assertEqual(self.store.state, before)
        for i in range(2, 6):
            self.store.purchase_cart([(offer, 1)], f'shop-{i}', weekly_level=150)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7094': 5})
        self.weekly.handle_request(weekly.WEEKLY_COMPLETE_REQ, request(weekly.WEEKLY_COMPLETE_REQ, 20381))
        self.assertIn(20381, self.store.state.weekly_calendar['claimed'])
        self.assertEqual(self.store.state.weekly_calendar['experience'], 40)

    def test_native_npc_and_market_callers_pass_role_to_atomic_purchase(self):
        import test_npc_shops as shop
        from native_market import Market
        shop.ShopTests.setUpClass()
        base = shop.ShopTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.mall.store.wall_clock = lambda: self.now
        base.handler.role = self.role
        base.open(); base.buy(count=5)
        self.assertEqual(base.mall.store.state.weekly_calendar['statistics'], {'7094': 1})
        base.buy(count=5)
        self.assertEqual(base.mall.store.state.weekly_calendar['statistics'], {'7094': 1})
        market = Market(base.mall, 'market-event', lambda *a, **k: None, role=self.role)
        market.handle_request(0x37de, shop.req(1, 0, 4190))
        market.handle_request(0x37de, shop.req(2, 0, 4190, 10253, 1, sequence=5))
        self.assertEqual(base.mall.store.state.weekly_calendar['statistics'], {'7094': 2})
        market.handle_request(0x37de, shop.req(2, 0, 4190, 10253, 1, sequence=5))
        self.assertEqual(base.mall.store.state.weekly_calendar['statistics'], {'7094': 2})

    def test_monster_reward_pushes_actual_weekly_value_and_replay_never_counts(self):
        coordinator = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': 10009}))
        daily = DailyCalendar(coordinator, self.mall, self.role, 'c' * 32, lambda *a, **k: None,
                              clock=lambda: self.now)
        service = ActivityCalendar(self.path.parent, ACTOR, lambda *a, **k: None,
                                   weekly=self.weekly, daily=daily)
        service.initial()
        proposed = copy.deepcopy(self.store.state)
        proposed.daily_calendar['exp_pool'][0] = 12345
        self.store._commit(proposed)
        body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
        inner = struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, 1, ACTOR, 0x3e80) + body
        packets = service.handle_request(0x3e80, inner)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7088': 12345})
        self.assertEqual(self.store.state.actor_experience['current'], 12345)
        stats = [struct.unpack('>IiI', p[12:]) for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d6c]
        self.assertIn((7088, 0, 12345), stats)
        saved = self.path.read_bytes()
        service.handle_request(0x3e80, inner)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_real_coordinator_pushes_signin_and_market_progress_without_reopening_calendar(self):
        import test_career_session_integration as integration
        import test_npc_shops as shop
        base = integration.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        session = base.session
        role = session.roles.roles[0]
        role['level'] = 150
        base.select(session, role)
        session.welfare.clock = session.calendar.weekly.clock = lambda: self.now
        session.active[2].store.wall_clock = lambda: self.now
        actor = role['actor_id']
        def owned_request(mid, value=0):
            return struct.pack('>IIIIQIi', 32, mid, 0, 1, actor, mid, value)
        packets = session.handle_request(welfare.SIGNIN, owned_request(welfare.SIGNIN))
        self.assertEqual(session.active[2].store.state.weekly_calendar['statistics'], {'7105': 1})
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == weekly.WEEKLY_RSP for p in packets))
        def market_request(action, *values, sequence=1):
            raw = shop.req(action, *values, sequence=sequence)
            return raw[:16] + struct.pack('>Q', actor) + raw[24:]
        session.handle_request(0x37de, market_request(1, 0, 4190))
        proposed = copy.deepcopy(session.active[2].store.state)
        proposed.wallets['bound_silver'] = 100000
        session.active[2].store._commit(proposed)
        packets = session.handle_request(0x37de, market_request(2, 0, 4190, 10253, 1, sequence=7))
        self.assertEqual(session.active[2].store.state.weekly_calendar['statistics'], {'7105': 1, '7094': 1})
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == weekly.WEEKLY_RSP for p in packets))


if __name__ == '__main__':
    unittest.main()
