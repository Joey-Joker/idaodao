"""原Force独立声望、真实存档及189D/E逐字段；只用临时角色。"""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
from force_calendar_protocol import build_info
import force_reputation as f
from native_purchase_store import PurchaseStore, PurchaseError
from native_force_calendar import ForceCalendar


class ForceReputation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, 281475032260659, {}, initial_wallets={'silver': 123})
        self.mall = SimpleNamespace(store=self.store, actor=self.store.actor)
        self.service = ForceCalendar(self.mall, dict(level=150), lambda *a, **k: None, clock=lambda: 1794448800)

    def decode(self, packet):
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3ab4cd0), (0, len(packet) - 12))
        return cpu

    def test_exact_original_cumulative_grade_boundaries_and_top_999_is_not_cap(self):
        starts = (0, 2500, 7500, 15500, 25500, 40500, 70500)
        for force in (1, 2, 3):
            for grade, start in enumerate(starts):
                self.assertEqual(f.level(force, start), grade)
                if start:
                    self.assertEqual(f.level(force, start - 1), grade - 1)
            self.assertEqual(f.level(force, 70500 + 999 + 10000), 6)
            self.assertEqual(f.level(force, f.MAX_POINT), 6)

    def test_initial_and_durable_change_emit_correct_native_info_and_update(self):
        packets = self.service.initial()
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x189c, 0x189d])
        cpu = self.decode(packets[1])
        self.assertEqual(cpu.read(OUTPUT, 1), 3)
        self.assertEqual(cpu.read(OUTPUT + 0xb4, 1), 1)
        tasks = self.store.state.force_calendar['tasks']
        self.assertEqual(cpu.read(OUTPUT + 0xb4 + 5, 1), len(tasks))
        for index, identity in enumerate((1, 2, 3)):
            self.assertEqual(cpu.read(OUTPUT + 1 + 9 * index, 4), identity)
            self.assertEqual(cpu.read(OUTPUT + 5 + 9 * index, 1), 0)
            self.assertEqual(cpu.read(OUTPUT + 6 + 9 * index, 4), 0)
        proposed = copy.deepcopy(self.store.state)
        f.credit(proposed, 1, 2500)
        f.credit(proposed, 2, 7500)
        self.store._commit(proposed)
        update, = self.service.poll_replies()
        self.assertEqual(int.from_bytes(update[4:8], 'big'), 0x189e)
        cpu = self.decode(update)
        self.assertEqual(cpu.read(OUTPUT + 5, 1), 1)
        self.assertEqual(cpu.read(OUTPUT + 6, 4), 2500)
        self.assertEqual(cpu.read(OUTPUT + 14, 1), 2)
        self.assertEqual(cpu.read(OUTPUT + 15, 4), 7500)
        self.assertEqual(self.service.poll_replies(), [])
        loaded = PurchaseStore(self.path, self.store.actor, {})
        self.assertEqual(f.rows(loaded.state.wallets), ((1, 1, 2500), (2, 2, 7500), (3, 0, 0)))
        self.assertEqual(loaded.state.wallets['silver'], 123)

    def test_credit_and_atomic_failure_preserve_other_balances_and_persisted_points(self):
        self.service.initial()
        before = self.path.read_bytes()
        proposed = copy.deepcopy(self.store.state)
        f.credit(proposed, 3, 300)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test force save failure')):
            with self.assertRaises(OSError):
                self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(f.rows(self.store.state.wallets), ((1, 0, 0), (2, 0, 0), (3, 0, 0)))
        self.store._commit(proposed)
        self.assertEqual(f.rows(self.store.state.wallets)[2], (3, 0, 300))
        self.assertEqual(self.store.state.wallets['silver'], 123)

    def test_native_bounds_and_invalid_persisted_points_are_rejected_before_write(self):
        for value in (-1, True, 2**31):
            proposed = copy.deepcopy(self.store.state)
            proposed.wallets['native_force_1'] = value
            with self.assertRaises(PurchaseError):
                self.store._commit(proposed)
        proposed = copy.deepcopy(self.store.state)
        f.credit(proposed, 1, f.MAX_POINT)
        with self.assertRaises(ValueError):
            f.credit(proposed, 1, 1)
        self.assertEqual(proposed.wallets['native_force_1'], f.MAX_POINT)
        with self.assertRaises(ValueError):
            f.credit(proposed, 4, 100)
        with self.assertRaises(ValueError):
            f.credit(proposed, True, 100)
        for kwargs in (dict(forces=[(1, 0, 0)] * 7), dict(completed_events=[1]*31), dict(tasks=[(1, 1, 0)]*41)):
            arguments = dict(forces=(), end_time=0)
            arguments.update(kwargs)
            with self.assertRaises(ValueError):
                build_info(**arguments)

    def test_full_summary_and_empty_body_use_original_codec(self):
        packet = build_info(((1, 1, 2500),), 1794535200, completed_events=(11021,), refreshed_at=1794448800,
            tasks=((203, 1, 1794708000),), alliance_daily=(1801, 1, 0), force_daily=(44015, 2, 1),
            commerce_task=(44009, 3, 4), offline_reward_index=-1)
        cpu = self.decode(packet)
        base = OUTPUT + 0xb4
        for offset, size, expected in ((0x16e, 4, 1801), (0x172, 1, 1), (0x173, 1, 0),
                (0x174, 4, 44015), (0x178, 1, 2), (0x179, 1, 1), (0x17a, 4, 44009),
                (0x17e, 1, 3), (0x17f, 1, 4), (0x180, 4, 0xffffffff)):
            self.assertEqual(cpu.read(base + offset, size), expected)
        empty = build_info((), 0, initialized=0)
        self.assertEqual(len(empty) - 12, 34)
        self.decode(empty)


if __name__ == '__main__':
    unittest.main()
