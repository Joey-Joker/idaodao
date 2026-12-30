"""原签到/周奖励真实碎银收入，与奖励和回执一并保存；仅临时角色。"""
import copy
from datetime import datetime, timedelta
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_welfare import Welfare
from native_weekly_calendar import WeeklyCalendar
from weekly_calendar_state import LOCAL_TIME, MAX_COUNTER
import calendar_protocol as weekly
import welfare_protocol as welfare

ACTOR = 281475032260659


def request(mid, value=0, serial=1):
    return struct.pack('>IIIIQIi', 32, mid, 0, serial, ACTOR, mid, value)


class Mall:
    def __init__(self, store):
        self.store, self.actor = store, store.actor

    def _restore(self):
        pass

    def snapshot_packets(self):
        return []

    def money(self):
        return weekly.response(0x6cd, bytes(8))


class Income(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.now = datetime(2026, 11, 9, 12, tzinfo=LOCAL_TIME)
        self.path = Path(temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_wallets={'bound_silver': 1234567}, wall_clock=lambda: self.now.timestamp())
        mall, role = Mall(self.store), dict(level=150, career=5)
        self.w = Welfare(mall, role, 'a' * 32, lambda *a, **k: None, clock=lambda: self.now.timestamp())
        self.q = WeeklyCalendar(mall, role, 'a' * 32, lambda *a, **k: None, clock=lambda: self.now.timestamp())
        self.q.initial()
        self.assertNotIn('4294', self.store.state.weekly_calendar['statistics'])

    def success(self, packets, mid):
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid)
        self.assertEqual(struct.unpack_from('>i', packet, 16)[0], 0)

    def fund_week_level(self):
        proposed = copy.deepcopy(self.store.state)
        self.q.prepare(proposed)['experience'] = 400
        self.store._commit(proposed)

    def test_actual_ten_million_week_reward_counts_once_and_unlocks_three_real_income_targets(self):
        self.fund_week_level()
        raw = request(weekly.WEEKLY_REWARD_REQ, 2113)
        self.success(self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw), weekly.WEEKLY_REWARD_RSP)
        self.assertEqual(self.store.state.wallets['bound_silver'], 11234567)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4294'], 10000000)
        saved = self.path.read_bytes()
        self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.store.state = PurchaseStore(self.path, ACTOR, self.policies).state
        self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        for identity in (20371, 20372, 20373):
            self.success(self.q.handle_request(weekly.WEEKLY_COMPLETE_REQ,
                request(weekly.WEEKLY_COMPLETE_REQ, identity)), weekly.WEEKLY_COMPLETE_RSP)
        self.assertEqual(self.store.state.weekly_calendar['experience'], 400 + 40 + 45 + 50)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4294'], 10000000)
        self.now += timedelta(days=7)
        self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw)
        self.assertEqual(self.store.state.weekly_calendar['statistics'].get('4294', 0), 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], 11234567)

    def test_real_seven_day_signin_cash_counts_once_and_save_failure_rolls_back_income(self):
        for day in range(6):
            self.w.initial()
            self.w.handle_request(welfare.SIGNIN, request(welfare.SIGNIN, serial=day + 1))
            self.now += timedelta(days=1)
        self.w.initial()
        before = copy.deepcopy(self.store.state)
        raw = request(welfare.SIGNIN, serial=7)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test failed disk')):
            self.w.handle_request(welfare.SIGNIN, raw)
        self.assertEqual(self.store.state, before)
        self.w.handle_request(welfare.SIGNIN, raw)
        self.assertEqual(self.store.state.wallets['bound_silver'], 1234567 + 2000000)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4294'], 2000000)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['7105'], 7)
        saved = self.path.read_bytes()
        self.w.handle_request(welfare.SIGNIN, raw)
        self.w.handle_request(welfare.SIGNIN, request(welfare.SIGNIN, serial=8))
        self.assertEqual(self.path.read_bytes(), saved)
        self.success(self.q.handle_request(weekly.WEEKLY_COMPLETE_REQ,
            request(weekly.WEEKLY_COMPLETE_REQ, 20371)), weekly.WEEKLY_COMPLETE_RSP)
        self.assertEqual(self.store.state.weekly_calendar['experience'], 40)

    def test_week_cash_and_progress_roll_back_together_on_disk_or_statistic_limit(self):
        self.fund_week_level()
        raw = request(weekly.WEEKLY_REWARD_REQ, 2113)
        before = copy.deepcopy(self.store.state)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test failed disk')):
            self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw)
        self.assertEqual(self.store.state, before)
        proposed = copy.deepcopy(self.store.state)
        proposed.weekly_calendar['statistics']['4294'] = MAX_COUNTER
        self.store._commit(proposed)
        before = copy.deepcopy(self.store.state)
        self.q.handle_request(weekly.WEEKLY_REWARD_REQ, raw)
        self.assertEqual(self.store.state, before)


if __name__ == '__main__':
    unittest.main()
