"""真实减负令、每日池和阅历/修为的临时存档事务验证。"""
import copy
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from native_daily_calendar import DailyCalendar
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import NormalItem
from emulate_empty_actor import CPU, OUTPUT

ACTOR = 281475032260659
NOW = 1794400000


def request(slot=0, sequence=1, actor=ACTOR, batch=1):
    body = struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, batch, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, sequence, actor, 0x3e80) + body


class DailyService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.now = NOW
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
                                   initial_items=[NormalItem(9554047, 1001, 2, 0, flags=1),
                                                  NormalItem(9554048, 1002, 2, 1, flags=1)],
                                   wall_clock=lambda: self.now)
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None, snapshot_packets=lambda: [])
        self.c = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': 10009}))
        self.role = {'level': 150, 'career': 5}
        self.events = []
        self.daily = DailyCalendar(self.c, self.mall, self.role, 'a' * 32,
                                   lambda kind, **kw: self.events.append((kind, kw)), clock=lambda: self.now)
        self.daily.initial()

    def test_meditation_original_pools_and_complete_reward_reload(self):
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][5], 400000)
        packets = self.daily.handle_request(0x3e80, request())
        self.assertEqual(next(i for i in self.store.state.items if i.position == 0).count, 1)
        self.assertEqual(self.store.state.actor_experience['current'], 400000)
        self.assertEqual(self.store.state.wallets['xiuwei'], 400000)
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][5], 0)
        self.assertEqual(self.store.state.daily_calendar['xiuwei_pool'][5], 0)
        pool = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0xd36)
        cpu = CPU(pool[12:])
        self.assertEqual(cpu.run(0x3a8ead0), (0, 48))
        self.assertEqual(cpu.read(OUTPUT, 8), 800000)
        self.assertEqual(cpu.read(OUTPUT + 5 * 8, 8), 0)
        loaded = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.now)
        current = copy.deepcopy(self.store.state)
        current.items.sort(key=lambda item: item.position)
        self.assertEqual(loaded.state, current)

    def test_same_request_replay_before_and_after_daily_reset_does_not_consume(self):
        inner = request()
        self.daily.handle_request(0x3e80, inner)
        before = self.path.read_bytes()
        self.daily.handle_request(0x3e80, inner)
        self.assertEqual(self.path.read_bytes(), before)
        self.now += 86400
        self.daily.handle_request(0x3e80, inner)
        self.assertEqual(next(i for i in self.store.state.items if i.position == 0).count, 1)
        self.assertEqual(self.store.state.actor_experience['current'], 400000)
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][5], 400000)
        self.daily.handle_request(0x3e80, request(sequence=2))
        self.assertFalse(any(i.position == 0 for i in self.store.state.items))
        self.assertEqual(self.store.state.actor_experience['current'], 800000)

    def test_monster_reward_and_partial_quota_use_actual_remaining(self):
        self.daily.handle_request(0x3e80, request(slot=1))
        self.assertEqual(self.store.state.actor_experience['current'], 800000)
        proposed = copy.deepcopy(self.store.state)
        proposed.daily_calendar['exp_pool'][5] = 12345
        proposed.daily_calendar['xiuwei_pool'][5] = 9000
        self.store._commit(proposed)
        self.daily.handle_request(0x3e80, request(sequence=2))
        self.assertEqual(self.store.state.actor_experience['current'], 812345)
        self.assertEqual(self.store.state.wallets['xiuwei'], 9000)

    def test_no_quota_wrong_map_and_wrong_owner_never_consume(self):
        self.c.travel.location['map_id'] = 260003
        before = self.path.read_bytes()
        self.daily.handle_request(0x3e80, request())
        self.assertEqual(self.path.read_bytes(), before)
        self.c.travel.location['map_id'] = 10009
        self.assertEqual(self.daily.handle_request(0x3e80, request(actor=ACTOR + 1)), [])
        self.assertEqual(self.path.read_bytes(), before)
        self.daily.handle_request(0x3e80, request())
        self.now += 1
        before = self.path.read_bytes()
        self.daily.handle_request(0x3e80, request(sequence=2))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(next(i for i in self.store.state.items if i.position == 0).count, 1)

    def test_save_failure_rolls_back_item_quota_xp_and_receipt(self):
        before = copy.deepcopy(self.store.state)
        raw = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk failed')):
            self.daily.handle_request(0x3e80, request())
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)
        self.daily.handle_request(0x3e80, request())
        self.assertEqual(self.store.state.actor_experience['current'], 400000)
        self.assertEqual(len(self.store.state.daily_calendar['history']), 1)

    def test_online_daily_rollover_pushes_once(self):
        before = self.path.read_bytes()
        self.assertEqual(self.daily.poll_replies(), [])
        self.assertEqual(self.path.read_bytes(), before)
        self.now += 86400
        packets = self.daily.poll_replies()
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0xd36, 0xd3a, 0xd35])
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][5], 800000)
        before = self.path.read_bytes()
        self.assertEqual(self.daily.poll_replies(), [])
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
