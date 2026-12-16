"""两款商城减负令的真实消费、跨消费者重传和故障原子性；仅用临时角色。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_activity_calendar import ActivityCalendar
from native_daily_calendar import DailyCalendar
from native_force_quick import ForceQuick
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
from native_sailing_quests import CHART, PORT_CHART
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.test_native_gifts import request as use_request
from static.test_native_mall import request as buy_request

ACTOR = 0x10000034FA033
DAILY, FORCE = 9554047, 9554049


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class MallCalendarFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='mall_calendar_followup_')
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'role.json'
        self.now = 1795053700.0
        self.events = []
        self.role = dict(actor_id=ACTOR, name='减负核查', model=bytes(264).hex(), level=150, career=5)
        self.open('a' * 32)

    def open(self, nonce):
        effect = SimpleNamespace(powers={0: (100, 1000), 1: (100, 2000)}, ready_at={},
                                 clock=lambda: 1000.0)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path,
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))

        def open_store(*args, **kwargs):
            kwargs['wall_clock'] = lambda: self.now
            return PurchaseStore(*args, **kwargs)

        emit = lambda event, **row: self.events.append((event, row))
        with patch('native_mall.PurchaseStore', side_effect=open_store):
            self.mall = Mall(items, nonce, emit, catalog=self.catalog, role=self.role)
        self.c = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': 10009}))
        self.daily = DailyCalendar(self.c, self.mall, self.role, nonce, emit, clock=lambda: self.now)
        self.force = ForceQuick(self.c, self.mall, self.role, nonce, emit, clock=lambda: self.now)
        self.daily.initial()
        self.force.initial()
        self.calendar = ActivityCalendar(self.tmp.name, ACTOR, emit, daily=self.daily, force_quick=self.force)

    def buy_packet(self, daily=0, force=0, tick=1):
        return buy_request([(pid, count, 100 * count, 1)
                            for pid, count in ((320, daily), (321, force)) if count], tick=tick, actor=ACTOR)

    def buy(self, daily=0, force=0, tick=1):
        packets = self.mall.handle_request(0x3A6B, self.buy_packet(daily, force, tick))
        self.assertEqual(struct.unpack_from('>i', next(p for p in packets if opcode(p) == 0x3A6C), 12)[0], 0)
        return packets

    def packet(self, tid, tick):
        source = next(i for i in self.mall.store.state.items if i.template_id == tid)
        return use_request(slot=source.position, actor=ACTOR, tick=tick)

    def use(self, packet):
        return self.calendar.handle_request(0x3E80, packet)

    def success(self, packets, tid):
        result = next(p for p in packets if opcode(p) == 0x3E81)
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, tid, 0))

    def no_success(self, packets):
        self.assertFalse(any(opcode(p) == 0x3E84 for p in packets))
        self.assertFalse(any(opcode(p) == 0x3E81 and struct.unpack_from('>i', p, 13)[0] == 0
                             for p in packets))

    def count(self, tid):
        return sum(i.count for i in self.mall.store.state.items if i.template_id == tid)

    def test_original_cart_consumes_one_each_and_executes_real_rewards_and_native_sync(self):
        wallet = self.mall.store.state.wallets['bound_points']
        self.buy(daily=2, force=2)
        self.assertEqual(self.mall.store.state.wallets['bound_points'], wallet - 400)
        original = deepcopy(self.mall.store.state)
        request = self.packet(DAILY, 101)
        # action 后的使用子结构由原 3B0B140 解码，末尾 callback 属于外层请求。
        cpu = CPU(request[29:-4])
        self.assertEqual(cpu.run(0x3B0B140), (0, len(request) - 33))
        self.assertEqual(cpu.read(OUTPUT, 1), 2)
        self.assertEqual(cpu.read(OUTPUT + 1, 2), next(i.position for i in original.items if i.template_id == DAILY))
        daily_packets = self.use(request)
        self.success(daily_packets, DAILY)
        self.assertEqual(self.mall.store.state.actor_experience['current'], 400000)
        self.assertEqual(self.mall.store.state.wallets['xiuwei'], 400000)
        for mid, field in ((0xD36, 'exp_pool'), (0xD3A, 'xiuwei_pool')):
            wire = next(p for p in daily_packets if opcode(p) == mid)
            cpu = CPU(wire[12:])
            self.assertEqual(cpu.run(0x3A8EAD0), (0, 48))
            self.assertEqual([cpu.read(OUTPUT + i * 8, 8) for i in range(6)],
                             self.mall.store.state.daily_calendar[field])
            self.assertEqual(self.mall.store.state.daily_calendar[field][5], 0)
        self.assertIn((50001, 100), [tuple(row['pending_side_event']) for event, row in self.events
                                    if event == 'daily_calendar_committed'])
        packets = self.use(self.packet(FORCE, 102))
        self.success(packets, FORCE)
        state = self.mall.store.state
        receipt, = state.force_completion['history'].values()
        self.assertEqual((self.count(DAILY), self.count(FORCE)), (1, 1))
        self.assertEqual((len(receipt['tasks']), receipt['rounds'], receipt['guild_no_recipient']), (2, 1, 150000))
        self.assertEqual((state.force_completion['rounds'], state.force_completion['count']), (1, 0))
        self.assertEqual((state.actor_activity['active'], state.actor_activity['daily']), (150, 150))
        rewards = [self.force.catalog['tasks'][str(row['id'])]['rewards'] for row in receipt['tasks']]
        for kind, key in ((0, 'silver'), (1, 'bound_silver'), (6, 'native_money_6'),
                          (9, 'tiankui'), (11, 'native_money_11')):
            self.assertEqual(state.wallets.get(key, 0) - original.wallets.get(key, 0),
                             sum(r['money'].get(str(kind), 0) for r in rewards))
        for kind in (1, 2, 3):
            key = 'native_force_' + str(kind)
            self.assertEqual(state.wallets.get(key, 0) - original.wallets.get(key, 0),
                             sum(r['force_points'].get(str(kind), 0) for r in rewards))
        expected_items = {18020010: 200}
        for reward in rewards:
            for item in reward['items']:
                expected_items[item['id']] = expected_items.get(item['id'], 0) + item['count']
        for tid, count in expected_items.items():
            self.assertEqual(sum(i.count for i in state.items if i.template_id == tid and i.flags & 1), count)
        for mid, decoder in ((0x189C, 0x3AB5310), (0x189E, 0x3AB4CD0),
                             (0xF3D, 0x3ADFE70), (0x6C3, 0x3ACE3A0)):
            wire = next(p for p in packets if opcode(p) == mid)
            cpu = CPU(wire[12:])
            self.assertEqual(cpu.run(decoder), (0, len(wire) - 12))
        self.assertNotIn('4', {str(row['id']) for row in receipt['tasks']})

    def test_checkout_write_failure_and_same_order_retry_charge_once(self):
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        packet = self.buy_packet(daily=2, force=2)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('checkout interrupted')):
            failed = self.mall.handle_request(0x3A6B, packet)
        self.assertEqual([opcode(p) for p in failed], [0x3A6C])
        self.assertEqual(struct.unpack_from('>i', failed[0], 12)[0], -68520)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.buy(daily=2, force=2)
        saved = self.mall.store.path.read_bytes()
        self.buy(daily=2, force=2)
        self.assertEqual((self.count(DAILY), self.count(FORCE)), (2, 2))
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_daily_receipt_read_failure_returns_rejection_then_replays_without_reward(self):
        self.buy(daily=2)
        packet = self.packet(DAILY, 103)
        self.success(self.use(packet), DAILY)
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('receipt read interrupted')):
            replies = self.use(packet)
        self.no_success(replies)
        self.assertTrue(any('已完成的减负事务暂时无法同步'.encode() in p for p in replies))
        self.assertFalse(any('未消耗'.encode() in p for p in replies))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.success(self.use(packet), DAILY)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_next_day_old_daily_receipt_write_failure_recovers_quota_without_reward(self):
        self.buy(daily=2)
        packet = self.packet(DAILY, 104)
        self.success(self.use(packet), DAILY)
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        self.now += 86400
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('rollover interrupted')):
            replies = self.use(packet)
        self.no_success(replies)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.success(self.use(packet), DAILY)
        self.assertEqual(self.count(DAILY), 1)
        self.assertEqual(self.mall.store.state.actor_experience, before.actor_experience)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        for field in ('exp_pool', 'xiuwei_pool'):
            self.assertEqual(self.mall.store.state.daily_calendar[field][5], 400000)
        self.assertEqual(len(self.mall.store.state.daily_calendar['history']), 1)

    def test_daily_retransmit_after_slot_reused_by_force_order_never_consumes_force(self):
        self.buy(daily=1)
        packet = self.packet(DAILY, 105)
        slot = next(i.position for i in self.mall.store.state.items if i.template_id == DAILY)
        self.success(self.use(packet), DAILY)
        self.buy(force=1, tick=2)
        self.assertEqual(next(i.position for i in self.mall.store.state.items if i.template_id == FORCE), slot)
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        self.success(self.use(packet), DAILY)
        self.assertEqual(self.count(FORCE), 1)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.success(self.use(self.packet(FORCE, 115)), FORCE)
        self.assertEqual(self.count(FORCE), 0)

    def test_both_successful_receipts_reject_stale_save_before_emitting_snapshots(self):
        self.buy(daily=2, force=2)
        packets = [self.packet(tid, tick) for tid, tick in ((DAILY, 106), (FORCE, 107))]
        for tid, packet in zip((DAILY, FORCE), packets):
            self.success(self.use(packet), tid)
        newer = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now)
        draft = deepcopy(newer.state)
        draft.wallets['silver'] = draft.wallets.get('silver', 0) + 1
        newer._commit(draft)
        saved = newer.path.read_bytes()
        for packet in packets:
            with self.subTest(packet=packet.hex()):
                replies = self.use(packet)
                self.no_success(replies)
                self.assertFalse(any(opcode(p) in (0x3E82, 0xD36, 0x189C) for p in replies))
                self.assertTrue(any('角色存档已在其他会话更新'.encode() in p for p in replies))
                self.assertEqual(newer.path.read_bytes(), saved)

    def test_force_retransmit_after_slot_reused_by_daily_order_preserves_daily(self):
        self.buy(force=1)
        packet = self.packet(FORCE, 201)
        slot = next(i.position for i in self.mall.store.state.items if i.template_id == FORCE)
        self.success(self.use(packet), FORCE)
        self.buy(daily=1, tick=2)
        draft = deepcopy(self.mall.store.state)
        item = next(i for i in draft.items if i.template_id == DAILY)
        occupied = next((i for i in draft.items if i.position == slot and i is not item), None)
        draft.items.remove(item)
        if occupied:
            draft.items.remove(occupied)
            draft.items.append(replace(occupied, position=item.position))
        draft.items.append(replace(item, position=slot))
        self.mall.store._commit(draft)
        self.mall._restore()
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        self.success(self.use(packet), FORCE)
        self.assertEqual(self.count(DAILY), 1)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_calendar_receipts_never_consume_replacement_chart_or_advance_sailing(self):
        for tid in (DAILY, FORCE):
            with self.subTest(tid=tid):
                self.setUp()
                self.buy(**({'daily': 1} if tid == DAILY else {'force': 1}))
                packet = self.packet(tid, 202)
                slot = next(i.position for i in self.mall.store.state.items if i.template_id == tid)
                self.success(self.use(packet), tid)
                draft = deepcopy(self.mall.store.state)
                draft.sailing_quests = dict(quest=CHART, since=int(self.now), bits=0)
                self.mall.store._deliver(draft, Offer('calendar-slot-chart-fixture', PORT_CHART, 1, 'points', 0, 0), 1)
                item = next(i for i in draft.items if i.template_id == PORT_CHART)
                occupied = next((i for i in draft.items if i.position == slot and i is not item), None)
                draft.items.remove(item)
                if occupied:
                    draft.items.remove(occupied)
                    draft.items.append(replace(occupied, position=item.position))
                draft.items.append(replace(item, position=slot))
                self.mall.store._commit(draft)
                self.mall._restore()
                self.c.npcs = SimpleNamespace(map_id=10009)
                before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
                self.success(self.use(packet), tid)
                self.assertEqual(self.count(PORT_CHART), 1)
                self.assertEqual(self.mall.store.state.sailing_quests['bits'], 0)
                self.assertEqual(self.mall.store.state, before)
                self.assertEqual(self.mall.store.path.read_bytes(), saved)
                # 新请求仍走海图原消费者，不改变它的使用条件或揭图效果。
                self.success(self.use(self.packet(PORT_CHART, 203)), PORT_CHART)
                self.assertEqual(self.count(PORT_CHART), 0)
                self.assertEqual(self.mall.store.state.sailing_quests['bits'], 1)

    def test_force_receipt_read_and_next_day_write_failure_preserve_completed_reward(self):
        self.buy(force=2)
        packet = self.packet(FORCE, 204)
        self.success(self.use(packet), FORCE)
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('force receipt read interrupted')):
            self.no_success(self.use(packet))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.now += 86400
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('force rollover interrupted')):
            self.no_success(self.use(packet))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.success(self.use(packet), FORCE)
        self.assertEqual(self.count(FORCE), 1)
        self.assertEqual(self.mall.store.state.items, before.items)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.actor_experience, before.actor_experience)
        self.assertEqual(len(self.mall.store.state.force_completion['history']), 1)
        self.assertEqual(self.mall.store.state.force_completion['rounds'], 0)

    def test_each_consumer_failed_write_and_concurrent_exact_retries_commit_once(self):
        self.buy(daily=2, force=2)
        for tid, tick in ((DAILY, 108), (FORCE, 109)):
            with self.subTest(tid=tid):
                packet = self.packet(tid, tick)
                before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('use interrupted')):
                    self.no_success(self.use(packet))
                self.assertEqual(self.mall.store.state, before)
                self.assertEqual(self.mall.store.path.read_bytes(), saved)
                gate = Barrier(2)

                def resend():
                    gate.wait(timeout=5)
                    return self.use(packet)

                with ThreadPoolExecutor(max_workers=2) as workers:
                    futures = [workers.submit(resend) for _ in range(2)]
                    for future in futures:
                        self.success(future.result(timeout=15), tid)
                self.assertEqual(self.count(tid), 1)
                progress = self.mall.store.state.daily_calendar if tid == DAILY else self.mall.store.state.force_completion
                self.assertEqual(len(progress['history']), 1)

    def test_reload_receipts_and_new_session_respect_committed_quota_and_cooldown(self):
        self.buy(daily=2, force=2)
        packets = [self.packet(tid, tick) for tid, tick in ((DAILY, 110), (FORCE, 111))]
        for tid, packet in zip((DAILY, FORCE), packets):
            self.success(self.use(packet), tid)
        saved = self.mall.store.path.read_bytes()
        self.open('a' * 32)
        for tid, packet in zip((DAILY, FORCE), packets):
            self.success(self.use(packet), tid)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.open('b' * 32)
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        for packet in packets:
            self.no_success(self.use(packet))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_alliance_only_remaining_preserves_ticket_without_fabricated_reward(self):
        self.buy(force=3)
        draft = deepcopy(self.mall.store.state)
        draft.social['alliance_id'] = 5
        self.mall.store._commit(draft)
        for tick in (112, 113):
            self.success(self.use(self.packet(FORCE, tick)), FORCE)
            self.now += 10
        self.assertIn('4', self.mall.store.state.force_calendar['tasks'])
        self.assertEqual(self.force.eligible(self.mall.store.state), [])
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        packets = self.use(self.packet(FORCE, 114))
        self.no_success(packets)
        self.assertTrue(any('剩余的盟会日常暂不能用减负令完成'.encode() in p for p in packets))
        self.assertEqual(self.count(FORCE), 1)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
