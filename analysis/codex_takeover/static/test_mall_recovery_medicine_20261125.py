"""商城恢复药的回执新鲜度、并发和跨重登结算；只使用系统临时存档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import native_recovery_medicine as medicine
from native_buff_protocol import build_buff_remove
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static.test_native_gifts import request as use_request
from static.test_native_mall import request as buy_request

ACTOR = 0x10000034FA033
HP, MP = 9554005, 9554006


class MallRecoveryMedicineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='mall_recovery_followup_')
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'role.json'
        self.wall = [1795120000.0]
        self.mono = [1000.0]
        self.events = []
        self.open('first-session')

    def open(self, nonce):
        effect = SimpleNamespace(powers={0: (100, 1000), 1: (100, 2000)}, ready_at={},
                                 clock=lambda: self.mono[0], received_heal=lambda amount: amount)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path,
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))

        def open_store(*args, **kwargs):
            kwargs.update(wall_clock=lambda: self.wall[0], mono_clock=lambda: self.mono[0])
            return PurchaseStore(*args, **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=open_store):
            self.mall = Mall(items, nonce, lambda event, **kw: self.events.append((event, kw)),
                             catalog=self.catalog, role={'level': 160})
        self.coordinator = SimpleNamespace(
            active=[SimpleNamespace(entry_skills=None), items, self.mall],
            player_combat=None, scene_ready=True, role={'actor_id': ACTOR})

    def buy(self, hp=0, mp=0, *, tick=1):
        lines = [(pid, count, price * count, 0) for pid, count, price in ((72, hp, 38), (20, mp, 57))
                 if count]
        reply = self.mall.handle_request(0x3A6B, buy_request(lines, tick=tick, actor=ACTOR))
        result = next(p for p in reply if int.from_bytes(p[4:8], 'big') == 0x3A6C)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)

    def packet(self, tid, tick):
        source = next(i for i in self.mall.store.state.items if i.template_id == tid)
        return use_request(slot=source.position, actor=ACTOR, tick=tick)

    def count(self, tid):
        return sum(i.count for i in self.mall.store.state.items if i.template_id == tid)

    def result(self, replies):
        return struct.unpack_from('>BiIi', replies[-1], 12)

    def newer_store(self):
        return PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies,
                             wall_clock=lambda: self.wall[0], mono_clock=lambda: self.mono[0])

    def test_stale_successful_replay_rejects_old_power_and_bag_snapshot(self):
        self.buy(hp=2)
        packet = self.packet(HP, 101)
        self.assertEqual(self.result(medicine.handle(self.coordinator, packet)), (3, 0, HP, 0))
        newer = self.newer_store()
        draft = deepcopy(newer.state)
        draft.powers[0] = (50, 1000)
        newer._commit(draft)
        saved = newer.path.read_bytes()
        self.assertEqual(self.mall.store.state.powers[0], (600, 1000))

        replies = medicine.handle(self.coordinator, packet)

        self.assertEqual(self.result(replies), (3, medicine.REJECTED, HP, 0))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (0x3E82, 0xDA3, 0x4269)
                             for p in replies))
        self.assertEqual(newer.path.read_bytes(), saved)
        self.assertEqual(newer.state.powers[0], (50, 1000))

    def test_successful_replay_read_failure_does_not_acknowledge_old_state(self):
        self.buy(mp=1)
        packet = self.packet(MP, 102)
        self.assertEqual(self.result(medicine.handle(self.coordinator, packet)), (3, 0, MP, 0))
        saved = self.mall.store.path.read_bytes()

        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('read interrupted')):
            replies = medicine.handle(self.coordinator, packet)

        self.assertEqual(self.result(replies), (3, medicine.REJECTED, MP, 0))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0xDA3 for p in replies))
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.events[-1][0], 'recovery_medicine_save_failed')

    def test_current_replay_survives_reused_slot_without_consuming_replacement(self):
        self.buy(hp=1)
        packet = self.packet(HP, 103)
        original_slot = next(i.position for i in self.mall.store.state.items if i.template_id == HP)
        medicine.handle(self.coordinator, packet)
        self.buy(mp=1, tick=2)
        replacement = next(i for i in self.mall.store.state.items if i.template_id == MP)
        self.assertEqual(replacement.position, original_slot)
        saved = self.mall.store.path.read_bytes()
        powers = deepcopy(self.mall.store.state.powers)

        self.assertEqual(self.result(medicine.handle(self.coordinator, packet)), (3, 0, HP, 0))
        self.assertEqual((self.count(HP), self.count(MP)), (0, 1))
        self.assertEqual(self.mall.store.state.powers, powers)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_failed_use_and_two_exact_retries_commit_only_one_dose(self):
        self.buy(hp=2)
        packet = self.packet(HP, 104)
        saved = self.mall.store.path.read_bytes()
        before = deepcopy(self.mall.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('dose interrupted')):
            replies = medicine.handle(self.coordinator, packet)
        self.assertEqual(self.result(replies), (3, medicine.REJECTED, HP, 0))
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.state, before)
        gate = Barrier(2)

        def resend():
            gate.wait(timeout=5)
            return medicine.handle(self.coordinator, packet)

        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(resend) for _ in range(2)]
            replies = [future.result(timeout=10) for future in futures]
        self.assertEqual([self.result(p) for p in replies], [(3, 0, HP, 0)] * 2)
        self.assertEqual(self.count(HP), 1)
        self.assertEqual(self.mall.store.state.powers[0], (600, 1000))
        self.assertEqual(len([token for token in self.mall.store.state.receipts
                              if token.startswith('recovery.')]), 1)

    def test_distinct_concurrent_clicks_observe_committed_cooldown(self):
        self.buy(mp=2)
        packets = [self.packet(MP, tick) for tick in (105, 106)]
        gate = Barrier(2)

        def click(packet):
            gate.wait(timeout=5)
            return medicine.handle(self.coordinator, packet)

        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(click, packet) for packet in packets]
            results = [self.result(future.result(timeout=10)) for future in futures]
        self.assertEqual(sorted(row[1] for row in results), [medicine.REJECTED, 0])
        self.assertEqual(self.count(MP), 1)
        self.assertEqual(self.mall.store.state.powers[1], (1100, 2000))
        self.assertEqual(self.mall.store.state.medicine_recoveries, {MP: 1795120015000})

    def test_offline_overdue_recovery_save_failure_retries_once_after_cooldown(self):
        self.buy(hp=2, mp=2)
        for tick, tid in enumerate((HP, MP), 110):
            self.assertEqual(self.result(medicine.handle(self.coordinator, self.packet(tid, tick)))[1], 0)
        self.wall[0] += 301
        self.mono[0] = 10.0
        self.open('after-restart')
        self.assertEqual(medicine.scene_buffs(self.mall), [])
        self.assertFalse(self.mall.store.state.ready_at)
        self.assertEqual(set(self.mall.store.state.medicine_recoveries), {HP, MP})
        saved = self.mall.store.path.read_bytes()
        before = deepcopy(self.mall.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('settlement interrupted')):
            self.assertEqual(medicine.poll(self.coordinator), [])
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.state, before)

        settled = medicine.poll(self.coordinator)

        for buff in (99005543, 99005544):
            self.assertIn(build_buff_remove(ACTOR, buff, buff), settled)
        self.assertEqual(self.mall.store.state.powers, {0: (1000, 1000), 1: (2000, 2000)})
        self.assertEqual(self.mall.store.state.medicine_recoveries, {})
        self.assertEqual((self.count(HP), self.count(MP)), (1, 1))
        saved = self.mall.store.path.read_bytes()
        self.assertEqual(medicine.poll(self.coordinator), [])
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.open('settled-relogin')
        self.assertEqual(self.mall.store.state.medicine_recoveries, {})
        self.assertEqual(self.mall.store.state.powers, {0: (1000, 1000), 1: (2000, 2000)})

    def test_stale_delayed_poll_keeps_newer_save_and_pending_state(self):
        self.buy(hp=1)
        medicine.handle(self.coordinator, self.packet(HP, 120))
        newer = self.newer_store()
        draft = deepcopy(newer.state)
        draft.powers[0] = (25, 1000)
        newer._commit(draft)
        saved = newer.path.read_bytes()
        self.wall[0] += 15
        self.mono[0] += 15

        self.assertEqual(medicine.poll(self.coordinator), [])
        self.assertEqual(newer.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.state.powers[0], (600, 1000))
        self.assertIn(HP, self.mall.store.state.medicine_recoveries)
        self.assertEqual(self.events[-1][0], 'recovery_medicine_settle_failed')


if __name__ == '__main__':
    unittest.main()
