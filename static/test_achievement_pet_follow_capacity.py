"""真实跟随请求必须保留终态回执容量，冷加载和轮询不能因此中断。

仅用临时角色档；following 和繁殖 pending 均经真实适配器生成。
容量不足时允许开始跟随直接拒绝，不要求恢复手工构造的旧坏档。
"""
import hashlib
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import identity_hunting_pet_protocol as wire
from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity_pets import NativePets
from native_items import NormalItem
from native_purchase_store import PurchaseStore
import pet_lifetime
from static.identity import test_native_identity_pet_propagation as fixture


class PetFollowCapacityTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.Production()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.store = self.case.f.store
        self.host = self.case.f.host
        self.rt = self.host.pets
        draft = deepcopy(self.store.state)
        draft.items.append(NormalItem(30101001, draft.next_guid, 1, 0, flags=1))
        draft.next_guid += 1
        self.store._commit(draft)
        previous = set(self.rt.state['owned'])
        raw = fixture.request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77), 27000)
        self.rt.handle_request(0x3e80, raw)
        key, = self.rt.state['owned'].keys() - previous
        self.rid = self.rt.state['owned'][key]['rid']
        self.assertEqual(self.store.state.items, [])

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(count - len(history)):
            token = 'id_' + hashlib.sha256(f'pet-follow-capacity-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='pet_follow_tick',
                                  command=dict(action='fixture', index=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)

    def reserve_pending(self):
        commit = self.store._commit
        calls = []

        def fail_settlement(draft):
            calls.append(draft)
            if len(calls) == 2:
                raise OSError('繁殖结算写盘失败')
            return commit(draft)

        with patch.object(self.store, '_commit', side_effect=fail_settlement):
            packets = self.case.send(self.case.raw(27001))
        self.assertEqual(fixture.error(packets), fixture.SYS_BUSY)
        self.assertEqual(len(calls), 2)
        ticket, = self.case.state()['tickets'].values()
        self.assertEqual(ticket['status'], 'pending')
        self.assertEqual(self.case.cages(), [])
        self.assertEqual(self.store.state.wallets['silver'], 5000)

    def start_follow(self):
        raw = fixture.request(0x48db, b'\x04' + struct.pack('>iQiiiQ', 1, self.rid, 0, 90011, 0, fixture.ACTOR), 27002)
        return self.rt.handle_request(0x48db, raw)

    def reload_pets(self):
        cold = PurchaseStore(self.case.f.path, fixture.ACTOR, self.case.f.policies,
                             wall_clock=self.case.f.clock)
        self.assertEqual(cold.state, self.store.state)
        self.store = self.case.f.store = self.host.mall.store = cold
        self.host.tx.nonce = 'pet-follow-cold'
        self.rt = self.case.rt = self.host.pets = NativePets(self.host)

    def assert_history_preserved(self, previous):
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.assertLessEqual(len(history), MAX_HISTORY)

    def assert_cold_initial(self):
        previous = deepcopy(self.store.state.identity['history'])
        vitality = deepcopy(self.rt.state['owned'][str(self.rid)]['vitality'])
        pending = deepcopy(self.case.state())
        self.case.f.clock.now += 600
        self.reload_pets()
        packets = self.rt.initial()
        self.assertFalse(self.rt.state['following'])
        pet = self.rt.state['owned'][str(self.rid)]
        self.assertEqual(pet['vitality'], vitality, '冷加载不得追扣旧连接的宠物活力')
        self.assertFalse(pet['status_mask'] & pet_lifetime.CARRY_MASK)
        self.assertGreater(pet['frozen_time'], 0)
        self.assertIn(wire.pet_bag(self.rt.state['owned'].values()), packets)
        self.assertEqual(self.case.state(), pending)
        self.assert_history_preserved(previous)
        saved = self.case.f.path.read_bytes()
        self.reload_pets()
        self.rt.initial()
        self.assertEqual(self.case.f.path.read_bytes(), saved)

    def assert_pending_settles(self):
        packets = self.case.send(self.case.raw(27003))
        self.assertEqual(fixture.error(packets), 0)
        ticket, = self.case.state()['tickets'].values()
        self.assertEqual(ticket['status'], 'complete')
        self.assertTrue(self.case.cages())
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assertEqual(self.store.state.achievements['counters']['780'], 1)

    def test_follow_start_rejects_4095_receipts_atomically(self):
        self.seed_history(MAX_HISTORY - 1)
        before = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        packets = self.start_follow()
        self.assertNotEqual(fixture.error(packets), 0, '开始跟随必须同时留下关闭跟随的回执位')
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.f.path.read_bytes(), saved)

    def test_follow_start_cannot_take_pending_terminal_slot(self):
        self.seed_history(MAX_HISTORY - 3)
        self.reserve_pending()
        before = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        packets = self.start_follow()
        self.assertNotEqual(fixture.error(packets), 0, '已有繁殖预留后，跟随仍须另留自己的终态位')
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.f.path.read_bytes(), saved)

    def test_cold_initial_after_capacity_limited_follow_request_does_not_abort(self):
        self.seed_history(MAX_HISTORY - 3)
        self.reserve_pending()
        # 修复前接受此真实请求后会令 initial 抛错；修复后可直接拒绝开始跟随。
        self.start_follow()
        self.assert_cold_initial()

    def test_cold_initial_uses_last_follow_terminal_slot(self):
        self.seed_history(MAX_HISTORY - 2)
        self.assertEqual(fixture.error(self.start_follow()), 0)
        self.assert_cold_initial()
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)

    def test_pending_and_follow_each_keep_their_terminal_slot_on_cold_load(self):
        self.seed_history(MAX_HISTORY - 4)
        self.reserve_pending()
        self.assertEqual(fixture.error(self.start_follow()), 0)
        self.assert_cold_initial()
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.assert_pending_settles()

    def test_parent_follow_and_pending_keep_capacity_on_cold_load(self):
        self.rid = self.case.male['rid']
        self.seed_history(MAX_HISTORY - 4)
        self.assertEqual(fixture.error(self.start_follow()), 0)
        self.reserve_pending()
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.assert_cold_initial()
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        # 仅验证容量与清理；父本 pause 后的 generation 匹配由独立专项验证。

    def test_poll_clock_rollback_preserves_follow_terminal_slot(self):
        self.seed_history(MAX_HISTORY - 2)
        self.assertEqual(fixture.error(self.start_follow()), 0)
        before = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        now = self.case.f.clock.now
        self.case.f.clock.now = now - 1
        self.assertEqual(self.rt.poll_replies(), [])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.f.path.read_bytes(), saved)
        self.case.f.clock.now = now + 60
        self.rt.poll_replies()
        self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.rt.state['owned'][str(self.rid)]['vitality'],
                         before.identity['activities']['pets']['owned'][str(self.rid)]['vitality'])
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)

    def exercise_poll(self, *, pending):
        self.seed_history(MAX_HISTORY - (4 if pending else 2))
        if pending:
            self.reserve_pending()
        self.assertEqual(fixture.error(self.start_follow()), 0)
        history = deepcopy(self.store.state.identity['history'])
        vitality = deepcopy(self.rt.state['owned'][str(self.rid)]['vitality'])
        polls = []
        for _ in range(2):
            self.case.f.clock.now += 60
            polls.append(self.rt.poll_replies())
        self.assertFalse(self.rt.state['following'], '普通容量耗尽时应关闭跟随，而不是继续扣活力')
        self.assertIn(wire.skill_reply(self.rid, 90041, fixture.ACTOR), polls[0])
        self.assertEqual(polls[1], [])
        self.assertEqual(self.rt.state['owned'][str(self.rid)]['vitality'], vitality)
        self.assert_history_preserved(history)
        self.assertEqual(len(self.store.state.identity['history']), len(history) + 1)
        self.reload_pets()
        self.assertFalse(self.rt.state['following'])
        if pending:
            self.assert_pending_settles()

    def test_poll_stops_at_last_follow_terminal_slot_without_debit(self):
        self.exercise_poll(pending=False)

    def test_poll_preserves_pending_settlement_capacity_without_debit(self):
        self.exercise_poll(pending=True)


if __name__ == '__main__':
    unittest.main()
