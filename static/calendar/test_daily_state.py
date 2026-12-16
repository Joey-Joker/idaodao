"""每日十点周期、离线累积、改级与持久化边界的定向验证。"""
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import daily_calendar_state as daily

ZONE = timezone(timedelta(hours=8))
CATALOG = {'growth': {
    '150': dict(ullKillMonsterExpPoolSupply=800000, ullKillMonsterExpPoolMax=5600000,
                iPaoZaoExpDaily=400000, iPaoZaoExpPoolMax=1200000,
                iPaoZaoXiuWeiDaily=10000, iPaoZaoXiuWeiPoolMax=30000),
    '151': dict(ullKillMonsterExpPoolSupply=100000, ullKillMonsterExpPoolMax=500000,
                iPaoZaoExpDaily=200000, iPaoZaoExpPoolMax=600000,
                iPaoZaoXiuWeiDaily=2000, iPaoZaoXiuWeiPoolMax=6000)}}


def stamp(text):
    return datetime.fromisoformat(text).replace(tzinfo=ZONE).timestamp()


class DailyStateTests(unittest.TestCase):
    def setUp(self):
        self.state = SimpleNamespace(daily_calendar=daily.initial())
        self.now = stamp('2026-11-11T10:00:00')

    def test_first_cycle_fills_only_one_daily_share(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        self.assertEqual(result['exp_pool'], [800000, 0, 0, 0, 0, 400000])
        self.assertEqual(result['xiuwei_pool'], [0, 0, 0, 0, 0, 10000])
        self.assertIs(daily.prepare(self.state, 150, self.now + 100, CATALOG), result)
        daily.validate(result)

    def test_ten_oclock_boundary_and_negative_epoch_cycle(self):
        result = daily.prepare(self.state, 150, self.now - 1, CATALOG)
        self.assertEqual(result['day'], self.now - 86400)
        self.assertIs(daily.prepare(self.state, 150, self.now - .001, CATALOG), result)
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        self.assertEqual(result['exp_pool'][0], 1600000)
        self.assertEqual(result['day'], self.now)
        old = SimpleNamespace(daily_calendar=daily.initial())
        result = daily.prepare(old, 150, 1000, CATALOG)
        self.assertEqual(result['day'], -79200)
        daily.validate(result)

    def test_seven_missed_days_clamp_original_limits(self):
        daily.prepare(self.state, 150, self.now, CATALOG)
        result = daily.prepare(self.state, 150, self.now + 7 * 86400, CATALOG)
        self.assertEqual((result['exp_pool'][0], result['exp_pool'][5], result['xiuwei_pool'][5]),
                         (5600000, 1200000, 30000))

    def test_level_change_clamps_without_refill_then_uses_new_daily(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        result['exp_pool'][0] = 50000
        result['exp_pool'][5] = 25000
        result['xiuwei_pool'][5] = 9000
        result = daily.prepare(self.state, 151, self.now + 1, CATALOG)
        self.assertEqual((result['exp_pool'][0], result['exp_pool'][5], result['xiuwei_pool'][5]),
                         (50000, 25000, 6000))
        result = daily.prepare(self.state, 151, self.now + 86400, CATALOG)
        self.assertEqual((result['exp_pool'][0], result['exp_pool'][5]), (150000, 225000))

    def test_late_level_alignment_uses_previous_level_for_elapsed_days(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        result['exp_pool'][5] = 0
        result = daily.prepare(self.state, 151, self.now + 86400, CATALOG)
        self.assertEqual(result['exp_pool'][5], 400000)
        self.assertEqual(result['level'], 151)

    def test_other_slots_and_receipts_survive_days_and_level_changes(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        result['exp_pool'][2] = daily.MAX_POOL
        result['xiuwei_pool'][0] = 72
        result['ready_at']['800021'] = int((self.now + 99) * 1000)
        key = 'a' * 32 + '.' + 'b' * 64
        result['history'][key] = dict(template_id=800021, bound=1,
            result_hex=struct.pack('>IIIi', 16, 0x1234, 0x1234, 0).hex())
        saved = copy.deepcopy(result)
        result = daily.prepare(self.state, 151, self.now + 86400, CATALOG)
        self.assertEqual((result['exp_pool'][2], result['xiuwei_pool'][0]), (daily.MAX_POOL, 72))
        self.assertEqual((result['ready_at'], result['history']), (saved['ready_at'], saved['history']))
        daily.validate(result)

    def test_backward_clock_and_invalid_catalog_do_not_mutate_saved_state(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        result['exp_pool'][0] = 123
        saved = copy.deepcopy(result)
        bad = copy.deepcopy(CATALOG)
        bad['growth']['151']['iPaoZaoExpDaily'] = -1
        for level, now, catalog in ((150, self.now - 1, CATALOG),
                                    (151, self.now + 86400, bad),
                                    (True, self.now, CATALOG), (150, float('nan'), CATALOG)):
            with self.subTest(level=level, now=now), self.assertRaises(ValueError):
                daily.prepare(self.state, level, now, catalog)
            self.assertIs(self.state.daily_calendar, result)
            self.assertEqual(self.state.daily_calendar, saved)

    def test_validate_rejects_corrupt_persistence(self):
        result = daily.prepare(self.state, 150, self.now, CATALOG)
        cases = (dict(day=int(self.now) + 1), dict(day=True), dict(level=True),
                 dict(exp_pool=[0] * 5), dict(xiuwei_pool=[0, 0, 0, 0, 0, -1]),
                 dict(exp_pool=[0, 0, 0, 0, 0, 2**64]),
                 dict(ready_at={'01': 1}), dict(ready_at={'2': True}),
                 dict(history={'bad': {}}), dict(extra=1))
        for changes in cases:
            broken = copy.deepcopy(result)
            broken.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                daily.validate(broken)
        key = 'a' * 32 + '.' + 'b' * 64
        for receipt in (dict(template_id=1, bound=True, result_hex='00' * 12),
                        dict(template_id=1, bound=1, result_hex=struct.pack('>III', 13, 1, 1).hex())):
            broken = copy.deepcopy(result)
            broken['history'][key] = receipt
            with self.assertRaises(ValueError):
                daily.validate(broken)
        empty = daily.initial()
        empty['exp_pool'][0] = 1
        with self.assertRaises(ValueError):
            daily.validate(empty)


if __name__ == '__main__':
    unittest.main()
