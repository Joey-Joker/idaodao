"""钓鱼阶段回执预留：真实适配器、临时角色档和原子写盘失败回归。

waiting/bitten/pulling 分别还需咬钩、开始收杆、结算中的三/二/一条回执。
企鹅辅助、扣饵、练历练与奖励并入阶段事务；鱼群查询不追加身份回执。
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fashion_pet_fishing import ASSIST, ROOT
from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity import Identity
from native_items import EquipmentItem, build_update
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_fishing as fixture


class FishingReceiptCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.NativeFishingTests.setUpClass()

    def setUp(self):
        self.case = fixture.NativeFishingTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.store = self.case.mall.store
        draft = deepcopy(self.store.state)
        draft.equipped.append(EquipmentItem(
            4024010, 501, 6, 0, container=7, use_count=7))
        self.store._commit(draft)
        self.vitality = self.store.state.identity['vitality']['current']
        self.raws = {}

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(len(history), count):
            token = 'id_' + hashlib.sha256(
                f'fishing-capacity-{index}'.encode()).hexdigest()
            self.assertFalse(token in history, '容量夹具不得覆盖已有回执')
            history[token] = dict(operation='audit', command=dict(index=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)
        return deepcopy(history)

    def reload(self, *, reconnect=False):
        cold = PurchaseStore(
            self.case.path, fixture.ACTOR, self.case.policies,
            wall_clock=lambda: self.case.now, mono_clock=lambda: 100)
        self.assertEqual(cold.state, self.store.state)
        self.store = self.case.mall.store = cold
        self.case.mall.snapshot = lambda: build_update(self.store.state.items)
        if reconnect:
            self.case.c.session_nonce = 'fishing-capacity-reconnected'
            self.case.c.npcs.scene = 'fishing-capacity-new-scene'
        self.case.identity = Identity(
            self.case.c, lambda *args, **fields: self.case.events.append((args, fields)),
            clock=lambda: self.case.now, rng=SimpleNamespace(randrange=lambda bound: 0))

    def assert_unchanged(self, before, saved):
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)

    def assert_unspent(self):
        self.assertEqual(self.store.state.identity['vitality']['current'], self.vitality)
        self.assertEqual(next(item.use_count for item in self.store.state.equipped
                              if item.guid == 501), 7)
        self.assertEqual(self.store.state.items, [])

    def assert_budget(self, phase, history, available=0):
        self.assertEqual(self.case.identity.fishing.state['session']['phase'], phase)
        self.assertEqual(len(self.store.state.identity['history']), history)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), available)

    def cast(self):
        raw, packets = self.case.cast(22000)
        self.raws[0x172] = raw
        self.assertIn(0x6409, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assert_budget('waiting', MAX_HISTORY - 3)
        self.assert_unspent()
        return packets

    def bite(self):
        self.case.now = self.case.identity.fishing.state['session']['bite_at']
        packets = self.case.identity.fishing.poll_replies()
        self.assertIn(0x640b, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assert_budget('bitten', MAX_HISTORY - 2)
        self.assert_unspent()
        return packets

    def pull(self):
        raw = fixture.request(0x6401, bytes(4), 22001)
        packets = self.case.identity.handle_request(0x6401, raw)
        self.raws[0x6401] = raw
        reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x6402]
        self.assertEqual(reply[12:], bytes(4))
        self.assert_budget('pulling', MAX_HISTORY - 1)
        self.assert_unspent()
        return packets

    def reach(self, phase, *, cold=False, primary_failure=False):
        self.previous = self.seed_history(MAX_HISTORY - 4)
        if primary_failure:
            self.case.identity.fishing.runtime.draw = lambda bound: bound - 1 if bound == 100 else 0
        self.cast()
        if cold:
            self.reload()
        if phase == 'waiting':
            return
        self.bite()
        if cold:
            self.reload()
        if phase == 'bitten':
            return
        self.pull()
        if cold:
            self.reload()

    def finish(self, *, force=None):
        self.case.now += 1
        fish = self.case.identity.fishing.runtime.c.fish(
            self.case.identity.fishing.state['session']['fish_id'])
        if force is None:
            force = int(fish['nStandardForce'])
        raw = fixture.request(0x6403, struct.pack('>i', force), 22002)
        self.raws[0x6403] = raw
        packets = self.case.identity.handle_request(0x6403, raw)
        self.assertIn(0x640d, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assert_budget('completed', MAX_HISTORY)
        session = self.case.identity.fishing.state['session']
        cost = int(fish['nSuccHuoliCost' if session['primary_success'] else 'nFailHuoliCost'])
        self.assertEqual(self.store.state.identity['vitality']['current'], self.vitality - cost)
        self.assertEqual(next(item.use_count for item in self.store.state.equipped
                              if item.guid == 501), 6)
        self.assertEqual(self.case.identity.fishing.state['completed'], 1)
        self.assertEqual(sum(item.count for item in self.store.state.items), 1)
        self.assertEqual(sum(item.fish_weight * item.count for item in self.store.state.items),
                         session['caught_weight'])
        self.assertEqual(self.store.state.achievements['counters']['1668'], session['caught_weight'])
        return packets

    def choose_identity(self):
        packets = self.case.identity.handle_request(
            0xc27, fixture.request(0xc27, bytes((9, 1)), 22100))
        reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0xc28]
        return int.from_bytes(reply[12:], 'big', signed=True)

    def assert_early_exit(self, phase, action):
        self.reach(phase)
        before_history = deepcopy(self.store.state.identity['history'])
        raw = fixture.request(0x6405, bytes(4), 22003)
        if action == 'cancel':
            packets = self.case.identity.handle_request(0x6405, raw)
            reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x6406]
            self.assertEqual(reply[12:], bytes(4))
        elif action == 'timeout':
            self.case.now = self.case.identity.fishing.state['session']['pull_deadline'] + 1
            packets = self.case.identity.fishing.poll_replies()
            self.assertIn(0x640c, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        elif action == 'close':
            self.case.identity.fishing.close()
        elif action == 'reconnect':
            self.reload(reconnect=True)
            self.case.identity.fishing.poll_replies()
        elif action == 'missing_position':
            self.case.c.movement.sampled = False
            self.case.identity.fishing.poll_replies()
        terminal = 'timeout' if action == 'timeout' else 'cancelled'
        count = len(before_history) + 1
        self.assert_budget(terminal, count, MAX_HISTORY - count)
        self.assert_unspent()
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in before_history}, before_history)
        if count < MAX_HISTORY:
            self.assertEqual(self.choose_identity(), 0, '提前结束释放的容量应可用于普通身份操作')
            self.assertEqual(len(self.store.state.identity['history']), count + 1)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                if action == 'cancel':
                    self.case.identity.handle_request(0x6405, raw)
                self.assertEqual(self.case.identity.fishing.poll_replies(), [])
                self.assertEqual(self.case.identity.fishing.close(), [])
                self.assert_unchanged(before, saved)

    def assert_failed_write_then_retry(self, action):
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with patch('native_purchase_store.os.replace', side_effect=OSError('钓鱼回执写盘失败')):
            with self.assertRaisesRegex(OSError, '钓鱼回执写盘失败'):
                action()
        self.assert_unchanged(before, saved)
        self.assertEqual(self.store.persisted_sha256, digest)
        self.reload()
        self.assert_unchanged(before, saved)
        return action()

    def test_4095_and_other_insufficient_budgets_reject_cast_without_debit(self):
        for count in (MAX_HISTORY - 3, MAX_HISTORY - 2, MAX_HISTORY - 1):
            self.seed_history(count)
            before = deepcopy(self.store.state)
            saved = self.case.path.read_bytes()
            for cold in (False, True):
                with self.subTest(history=count, cold_retry=cold):
                    if cold:
                        self.reload()
                    _, packets = self.case.cast(22000)
                    self.assertNotIn(0x6409, [int.from_bytes(packet[4:8], 'big') for packet in packets])
                    self.assertIn(0x17d, [int.from_bytes(packet[4:8], 'big') for packet in packets])
                    self.assertEqual(self.case.identity.fishing.state['session'], {})
                    self.assert_unchanged(before, saved)
                    self.assert_unspent()
                    self.assertTrue(any(args[0] == 'identity_fishing_rejected'
                                        and 'Identity receipts full' in fields['reason']
                                        for args, fields in self.case.events))

    def test_4092_full_round_cold_load_and_replay_finish_at_4096(self):
        self.reach('pulling', cold=True)
        self.finish()
        session = self.case.identity.fishing.state['session']
        self.assertTrue(session['primary_success'])
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in self.previous}, self.previous)
        added = history.keys() - self.previous.keys()
        scope = session['server_session']
        self.assertEqual(sorted(history[key]['operation'] for key in added), sorted((
            'fish_cast', 'fish_' + scope + '_bitten',
            'fish_' + scope + '_25601', 'fish_' + scope + '_25603')))
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                for mid, raw in self.raws.items():
                    self.case.identity.handle_request(mid, raw)
                    self.assert_unchanged(before, saved)
                self.assertEqual(self.case.identity.fishing.poll_replies(), [])
                self.assertEqual(self.case.identity.fishing.close(), [])
                changed = fixture.request(0x6403, self.raws[0x6403][28:], 22999)
                packets = self.case.identity.handle_request(0x6403, changed)
                self.assertNotIn(0x640d, [int.from_bytes(packet[4:8], 'big') for packet in packets])
                self.assert_unchanged(before, saved)
        self.reload(reconnect=True)
        packets = self.case.identity.handle_request(0x6403, self.raws[0x6403])
        self.assertNotIn(0x640d, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assert_unchanged(before, saved)

    def test_ordinary_identity_operation_cannot_take_any_active_phase_reservation(self):
        self.reach('waiting')
        for phase in ('waiting', 'bitten', 'pulling'):
            with self.subTest(phase=phase):
                if phase == 'bitten':
                    self.bite()
                elif phase == 'pulling':
                    self.pull()
                self.reload()
                before = deepcopy(self.store.state)
                saved = self.case.path.read_bytes()
                self.assertNotEqual(self.choose_identity(), 0)
                self.assert_unchanged(before, saved)
                self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)

    def test_cancel_waiting_releases_two_unused_receipts(self):
        self.assert_early_exit('waiting', 'cancel')

    def test_cancel_bitten_releases_one_unused_receipt(self):
        self.assert_early_exit('bitten', 'cancel')

    def test_cancel_pulling_uses_last_reserved_receipt(self):
        self.assert_early_exit('pulling', 'cancel')

    def test_timeout_waiting_releases_two_unused_receipts(self):
        self.assert_early_exit('waiting', 'timeout')

    def test_timeout_bitten_releases_one_unused_receipt(self):
        self.assert_early_exit('bitten', 'timeout')

    def test_timeout_pulling_uses_last_reserved_receipt(self):
        self.assert_early_exit('pulling', 'timeout')

    def test_disconnect_close_has_one_terminal_receipt(self):
        self.assert_early_exit('waiting', 'close')

    def test_reconnected_scene_cancels_cold_bitten_session(self):
        self.assert_early_exit('bitten', 'reconnect')

    def test_invalid_context_cancels_pulling_with_last_receipt(self):
        self.assert_early_exit('pulling', 'missing_position')

    def test_group_query_does_not_need_or_append_identity_receipt(self):
        self.reach('waiting')
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        packets = self.case.identity.handle_request(
            0x641b, fixture.request(0x641b, struct.pack('>i', 10011), 22004))
        self.assertIn(0x641c, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assert_unchanged(before, saved)

    def test_penguin_assisted_round_still_needs_only_four_receipts(self):
        self.reach('bitten')
        entry = SimpleNamespace(
            actor=fixture.ACTOR, scope=(fixture.ACTOR, 10011, self.case.c.npcs.scene, 0),
            state={'buffs': {str(fixture.ACTOR): {str(ASSIST): dict(
                literal_book_source=ROOT, until=self.case.now + 100)}}},
            clock=lambda: self.case.now)
        self.case.c.active[0] = SimpleNamespace(entry_skills=entry)
        self.pull()
        self.assertTrue(self.case.identity.fishing.state['session']['penguin_assist'])
        self.finish()
        self.assertEqual(len(self.store.state.identity['history']) - len(self.previous), 4)

    def test_primary_failure_fallback_also_finishes_with_last_receipt(self):
        self.reach('pulling', primary_failure=True)
        self.finish(force=0)
        self.assertFalse(self.case.identity.fishing.state['session']['primary_success'])
        self.assertEqual(len(self.store.state.identity['history']) - len(self.previous), 4)

    def test_cast_write_failure_keeps_empty_session_and_retry_capacity(self):
        self.seed_history(MAX_HISTORY - 4)
        self.assert_failed_write_then_retry(self.cast)
        self.assert_budget('waiting', MAX_HISTORY - 3)

    def test_bite_write_failure_keeps_three_reservations_until_retry(self):
        self.reach('waiting')
        self.case.now = self.case.identity.fishing.state['session']['bite_at']
        self.assert_failed_write_then_retry(self.bite)
        self.assert_budget('bitten', MAX_HISTORY - 2)

    def test_pull_write_failure_keeps_two_reservations_until_retry(self):
        self.reach('bitten')
        self.assert_failed_write_then_retry(self.pull)
        self.assert_budget('pulling', MAX_HISTORY - 1)

    def test_finish_write_failure_keeps_ticket_bait_vitality_and_awards_atomic(self):
        self.reach('pulling')
        self.assert_failed_write_then_retry(self.finish)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        self.case.identity.handle_request(0x6403, self.raws[0x6403])
        self.assert_unchanged(before, saved)

    def test_cancel_write_failure_does_not_release_capacity_before_commit(self):
        self.reach('waiting')
        raw = fixture.request(0x6405, bytes(4), 22003)
        self.assert_failed_write_then_retry(
            lambda: self.case.identity.handle_request(0x6405, raw))
        self.assert_budget('cancelled', MAX_HISTORY - 2, 2)
        self.assert_unspent()

    def test_timeout_write_failure_does_not_release_capacity_before_commit(self):
        self.reach('bitten')
        self.case.now = self.case.identity.fishing.state['session']['pull_deadline'] + 1
        self.assert_failed_write_then_retry(lambda: self.case.identity.fishing.poll_replies())
        self.assert_budget('timeout', MAX_HISTORY - 1, 1)
        self.assert_unspent()


if __name__ == '__main__':
    unittest.main()
