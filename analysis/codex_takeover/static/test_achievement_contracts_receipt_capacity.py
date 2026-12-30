"""捕快五站与原始护镖道路的回执容量、取消、重放和原子写盘专项。

复用真实 Contracts、技能伤害和 PurchaseStore；导航及角色档均使用既有临时夹具。
捕快预留剩余入站与领奖；护镖预留领奖。取消、战斗保存和路点保存不追加回执。
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity_contracts import Contracts
from native_items import NormalItem
from native_purchase_store import PurchaseError, PurchaseStore
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe
from static.identity import test_native_identity_contracts as fixture


class ContractsReceiptCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ContractRuntimeTests.setUpClass()

    def setUp(self):
        self.case = fixture.ContractRuntimeTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.host.contracts = self.case.rt
        self.store = self.case.store

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(len(history), count):
            token = 'id_' + hashlib.sha256(
                f'contracts-capacity-{index}'.encode()).hexdigest()
            self.assertFalse(token in history, '容量夹具不得覆盖已有回执')
            history[token] = dict(operation='audit', command=dict(index=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)
        return deepcopy(history)

    def reload(self, *, new_runtime=False):
        cold = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, self.store.state)
        self.store = self.case.store = self.case.mall.store = cold
        if new_runtime:
            self.case.rt = Contracts(self.case.host, terrain=self.case.terrain,
                                     monotonic=self.case.clock)
            self.case.host.contracts = self.case.rt

    def assert_unchanged(self, before, saved):
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)

    def assert_history(self, previous, count):
        history = self.store.state.identity['history']
        self.assertEqual(len(history), count)
        self.assertEqual({key: history[key] for key in previous}, previous)

    def assert_no_rewards(self):
        self.assertFalse(self.case.rt.state['arrest']['completed'])
        self.assertFalse(self.case.rt.state['escort']['completed'])
        self.assertFalse(any(item.template_id == 1000049 for item in self.store.state.items))
        self.assertEqual(self.store.state.wallets.get('bound_silver', 0), 0)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][6]['practice_value'], 0)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][2]['practice_value'], 0)

    def ordinary_receipt(self):
        host = self.case.host
        return host._commit('capacity_probe', dict(action='ordinary'), b'contracts-ordinary',
                            host._plan(deepcopy(host.state)))

    def assert_ordinary_blocked(self):
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            self.ordinary_receipt()
        self.assert_unchanged(before, saved)

    def send_start(self, mid, raw):
        packets = list(self.case.rt.handle_request(mid, raw))
        for _ in range(100):
            if self.case.rt.pending is None:
                return packets
            self.case.terrain.complete()
            packets += self.case.rt.poll_replies()
        self.fail('原导航预检未在有限批次内完成')

    def arrest_raw(self):
        return fixture.request(
            0x515f, struct.pack('>BBBQB', 0, 3, 0, fixture.SERVICE, 1), 23000)

    def start_arrest(self):
        self.previous = self.seed_history(MAX_HISTORY - 7)
        self.raw = self.arrest_raw()
        packets = self.send_start(0x515f, self.raw)
        reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x5160]
        self.assertEqual(reply[12:], bytes(4))
        self.assertEqual(len(self.case.rt.state['arrest']['active']['stages']), 5)
        self.assert_arrest_stage(0)
        self.assertEqual(self.store.state.identity['vitality']['current'], 63200)

    def assert_arrest_stage(self, stage):
        self.assertEqual(self.case.rt.state['runtime']['stage'], stage)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 6 + stage)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)

    def configure_escort(self):
        self.case.choose(8)
        self.case.c.travel.location['map_id'] = 10012
        self.case.c.npcs.template = 1000013
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(10301007, 1234, 2, 0, flags=1)]
        self.store._commit(draft)
        self.eraw = fixture.request(
            0x48fa, struct.pack('>QiiBB', fixture.SERVICE, 90115, 1, 1, 0), 23001)

    def start_escort(self):
        self.configure_escort()
        self.previous = self.seed_history(MAX_HISTORY - 2)
        packets = self.send_start(0x48fa, self.eraw)
        reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x4903]
        self.assertEqual(reply[12:], bytes(4))
        self.assertTrue(self.case.rt.state['escort']['active'])
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.store.state.identity['vitality']['current'], 63600)
        self.assert_history(self.previous, MAX_HISTORY - 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)

    def assert_start_replay(self, mid, raw):
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                self.assertTrue(self.case.rt.handle_request(mid, raw))
                self.assertIsNone(self.case.rt.pending)
                self.assert_unchanged(before, saved)

    def assert_write_failure(self, action):
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        combat = deepcopy(self.case.rt.combat.state)
        visible = set(self.case.rt.combat.visible)
        visual = deepcopy(self.case.rt.escort_visual)
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('身份合同写盘失败')) as replace:
            with self.assertRaisesRegex(OSError, '身份合同写盘失败'):
                action()
        replace.assert_called_once()
        self.assert_unchanged(before, saved)
        self.assertEqual(self.store.persisted_sha256, digest)
        self.assertEqual(self.case.rt.combat.state, combat)
        self.assertEqual(set(self.case.rt.combat.visible), visible)
        self.assertEqual(self.case.rt.escort_visual, visual)
        self.reload()
        self.assert_unchanged(before, saved)

    def test_arrest_4090_and_4095_reject_before_any_fee_or_stage(self):
        for count in (MAX_HISTORY - 6, MAX_HISTORY - 1):
            self.seed_history(count)
            before = deepcopy(self.store.state)
            saved = self.case.path.read_bytes()
            for cold in (False, True):
                with self.subTest(history=count, cold_retry=cold):
                    if cold:
                        self.reload()
                    packets = self.send_start(0x515f, self.arrest_raw())
                    reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x5160]
                    self.assertNotEqual(reply[12:], bytes(4))
                    self.assert_unchanged(before, saved)
                    self.assertFalse(self.case.rt.state['runtime'])
                    self.assertFalse(self.case.rt.combat.visible)
                    self.assertEqual(self.store.state.identity['vitality']['current'], 64000)
                    self.assertTrue(any(event == 'identity_contract_preflight_rejected'
                                        and 'Identity receipts full' in fields['reason']
                                        for event, fields in self.case.events))

    def test_arrest_4089_real_five_stages_finish_failure_retry_and_cold_replay(self):
        self.start_arrest()
        self.assert_start_replay(0x515f, self.raw)
        self.assert_ordinary_blocked()
        for stage in range(1, 6):
            with self.subTest(stage=stage):
                self.case.enter()
                self.assert_arrest_stage(stage)
                self.assertTrue(self.case.rt.combat.visible)
                history = deepcopy(self.store.state.identity['history'])
                self.case.kill_current()
                self.assertEqual(self.store.state.identity['history'], history)
                self.assertTrue(self.case.rt.state['runtime']['progress'][-1]['completed_at'])
                self.assert_arrest_stage(stage)
                self.assert_ordinary_blocked()
                if stage == 3:
                    self.reload()
        cid = self.case.rt.state['arrest']['active']['id']
        self.assert_write_failure(lambda: self.case.rt.poll_replies())
        self.assert_arrest_stage(5)
        self.assert_no_rewards()
        packets = self.case.rt.poll_replies()
        self.assertIn(0x516c, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assertFalse(self.case.rt.state['runtime'])
        self.assertIn(cid, self.case.rt.state['arrest']['completed'])
        self.assert_history(self.previous, MAX_HISTORY)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 1000049), 1)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][6]['practice_value'], 1200)
        self.assertEqual(self.store.state.achievements['counters']['819'], 1)
        self.assertEqual(self.store.state.achievements['counters']['21041'], 1)
        added = self.store.state.identity['history'].keys() - self.previous.keys()
        self.assertEqual(sorted(self.store.state.identity['history'][key]['operation'] for key in added),
                         sorted(['arrest_start', 'arrest_finish'] + ['arrest_enter_' + str(i) for i in range(1, 6)]))
        self.assert_start_replay(0x515f, self.raw)
        self.reload(new_runtime=True)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        self.assertEqual(self.case.rt.poll_replies(), [])
        self.assertEqual(self.case.rt.close(), [])
        self.assert_unchanged(before, saved)

    def assert_arrest_cancel(self, stage, *, new_runtime=False):
        self.start_arrest()
        for index in range(1, stage + 1):
            self.case.enter()
            self.assert_arrest_stage(index)
            if index < stage:
                self.case.kill_current()
        before_history = deepcopy(self.store.state.identity['history'])
        vitality = deepcopy(self.store.state.identity['vitality'])
        if new_runtime:
            self.reload(new_runtime=True)
            self.case.rt.poll_replies()
        else:
            self.case.rt.close()
        self.assertFalse(self.case.rt.state['arrest']['active'])
        self.assertFalse(self.case.rt.state['runtime'])
        self.assertEqual(self.store.state.identity['history'], before_history)
        self.assertEqual(self.store.state.identity['vitality'], vitality)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 6 - stage)
        self.assertEqual(self.case.rt.state['arrest']['daily_used'], 1)
        self.assert_no_rewards()
        self.assertFalse(self.case.rt.combat.visible)
        self.assertTrue(self.ordinary_receipt())
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 5 - stage)
        self.assert_start_replay(0x515f, self.raw)
        self.assertFalse(self.case.rt.state['arrest']['active'])

    def test_arrest_cancel_before_entry_releases_all_six_reservations(self):
        self.assert_arrest_cancel(0)

    def test_arrest_cancel_second_stage_releases_four_without_refund(self):
        self.assert_arrest_cancel(2)

    def test_arrest_new_runtime_cold_load_cancels_old_session_without_receipt(self):
        self.assert_arrest_cancel(1, new_runtime=True)

    def test_arrest_start_write_failure_keeps_fee_and_capacity_for_retry(self):
        self.seed_history(MAX_HISTORY - 7)
        raw = self.arrest_raw()
        self.assert_write_failure(lambda: self.send_start(0x515f, raw))
        self.assertFalse(self.case.rt.state['runtime'])
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 7)
        self.send_start(0x515f, raw)
        self.assert_arrest_stage(0)
        self.assertEqual(self.store.state.identity['vitality']['current'], 63200)
        self.assertEqual(self.case.rt.state['arrest']['daily_used'], 1)

    def test_arrest_entry_write_failure_keeps_stage_and_combat_unpublished(self):
        self.start_arrest()
        self.assert_write_failure(lambda: self.case.enter())
        self.assert_arrest_stage(0)
        self.case.enter()
        self.assert_arrest_stage(1)
        self.assertTrue(self.case.rt.combat.visible)
        self.assertEqual(self.store.state.identity['vitality']['current'], 63200)

    def test_arrest_hit_write_failure_keeps_pools_cast_receipts_and_stage_budget(self):
        self.start_arrest()
        self.case.enter()
        target = next(iter(self.case.rt.combat.visible))
        raw = fixture.cast(17121901, 23002, target)
        self.assertIsNone(self.case.rt.preflight(0x172, raw))
        visual = build_cast_visual_probe(17121901, fixture.ACTOR, 23002, routine=0x101)
        self.assert_write_failure(lambda: self.case.rt.accepted([visual]))
        self.assert_arrest_stage(1)
        self.case.rt.accepted([visual])
        self.assert_arrest_stage(1)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        self.case.rt.accepted([visual])
        self.assert_unchanged(before, saved)

    def test_arrest_cancel_write_failure_keeps_reservations_and_visible_targets(self):
        self.start_arrest()
        self.case.enter()
        self.assert_write_failure(lambda: self.case.rt.close())
        self.assert_arrest_stage(1)
        self.case.rt.close()
        self.assertFalse(self.case.rt.state['runtime'])
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 5)
        self.assert_no_rewards()

    def test_arrest_close_stale_owner_continues_local_combat_cleanup(self):
        self.start_arrest()
        self.case.enter()
        visible = set(self.case.rt.combat.visible)
        self.assertTrue(visible)
        escort_rid = fixture.SERVICE
        self.case.rt.escort_visual = {'rids': [escort_rid]}

        current = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                                wall_clock=self.case.clock)
        proposed = deepcopy(current.state)
        proposed.identity['vitality']['current'] -= 100
        current._commit(proposed)
        owner_state = deepcopy(current.state)
        owner_save = self.case.path.read_bytes()

        packets = self.case.rt.close()

        self.assertEqual(len(packets), len(visible) + 1)
        self.assertFalse(self.case.rt.combat.visible)
        self.assertFalse(self.case.rt.combat.active())
        self.assertFalse(self.case.rt.escort_visual)
        self.assertEqual(current.state, owner_state)
        self.assertEqual(self.case.path.read_bytes(), owner_save)
        cold = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, owner_state)

    def test_arrest_close_propagates_nonstale_purchase_error(self):
        self.start_arrest()
        self.case.enter()
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        with patch.object(self.store, '_commit',
                          side_effect=PurchaseError('contracts close business constraint')):
            with self.assertRaisesRegex(PurchaseError, 'contracts close business constraint'):
                self.case.rt.close()
        self.assert_unchanged(before, saved)

    def test_escort_4095_rejected_without_flag_vitality_or_receipt_debit(self):
        self.configure_escort()
        self.seed_history(MAX_HISTORY - 1)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_retry=cold):
                if cold:
                    self.reload()
                packets = self.send_start(0x48fa, self.eraw)
                reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x4903]
                self.assertNotEqual(reply[12:], bytes(4))
                self.assert_unchanged(before, saved)
                self.assertFalse(self.case.rt.state['escort']['active'])
                self.assertFalse(self.case.rt.escort_visual)
                self.assertEqual(self.store.state.items[0].count, 2)
                self.assertEqual(self.store.state.identity['vitality']['current'], 64000)

    def test_escort_4094_real_route_progress_and_finish_failures_retry_once(self):
        self.start_escort()
        self.assert_start_replay(0x48fa, self.eraw)
        self.assert_ordinary_blocked()
        route = self.case.rt._escort_plan['route']
        self.assertEqual(len(route['points']), 36)
        cid = self.case.rt.state['escort']['active']['id']
        reward = self.case.rt.state['escort']['active']['reward_bound_silver']
        self.case.terrain.pos = (*self.case.rt.escort_visual['physical'], 0)
        self.case.clock.now += 1
        self.assert_write_failure(lambda: self.case.rt.poll_replies())
        self.assertEqual(self.case.rt.state['escort']['active']['index'], 0)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.case.clock.now += 1
        self.case.rt.poll_replies()
        self.assertEqual(self.case.rt.state['escort']['active']['index'], 1)
        failed_finish = False
        packets = []
        for _ in range(5000):
            active = self.case.rt.state['escort']['active']
            if not active:
                break
            self.case.terrain.pos = (*self.case.rt.escort_visual['physical'], 0)
            self.case.clock.now += 1
            if active['index'] == len(route['points']) - 1 and not failed_finish:
                before = deepcopy(self.store.state)
                saved = self.case.path.read_bytes()
                visual = deepcopy(self.case.rt.escort_visual)
                try:
                    with patch('native_purchase_store.os.replace',
                               side_effect=OSError('护镖领奖写盘失败')):
                        packets = self.case.rt.poll_replies()
                except OSError as error:
                    self.assertEqual(str(error), '护镖领奖写盘失败')
                    failed_finish = True
                    self.assert_unchanged(before, saved)
                    self.assertEqual(self.case.rt.escort_visual, visual)
                    self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
                    self.assert_no_rewards()
                    self.reload()
            else:
                packets = self.case.rt.poll_replies()
            if self.case.rt.state['escort']['active']:
                self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
                self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        else:
            self.fail('跟随原始36个路点后护镖仍未结束')
        self.assertTrue(failed_finish)
        self.assertIn(0x4906, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assertIn(cid, self.case.rt.state['escort']['completed'])
        self.assertEqual(self.store.state.wallets['bound_silver'], reward)
        self.assertEqual(reward, 30000)
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.case.rt.state['escort']['daily_used'], 1)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][2]['practice_value'], 800)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'4276': 1, '4177': 1, '4294': reward})
        self.assert_history(self.previous, MAX_HISTORY)
        added = self.store.state.identity['history'].keys() - self.previous.keys()
        self.assertEqual(sorted(self.store.state.identity['history'][key]['operation'] for key in added),
                         ['escort_finish', 'escort_start'])
        self.assert_start_replay(0x48fa, self.eraw)
        self.reload(new_runtime=True)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        self.assertEqual(self.case.rt.poll_replies(), [])
        self.assertEqual(self.case.rt.close(), [])
        self.assert_unchanged(before, saved)

    def assert_escort_cancel(self, *, new_runtime=False):
        self.start_escort()
        if not new_runtime:
            session = self.case.rt.state['escort']['active']['session_id']
            for mid, stopped in ((0x48fd, True), (0x48fe, False)):
                self.case.rt.handle_request(mid, fixture.request(mid, struct.pack('>Q', session), 23003))
                self.assertEqual(self.case.rt.state['escort']['active']['stopped'], stopped)
                self.assert_history(self.previous, MAX_HISTORY - 1)
                self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        history = deepcopy(self.store.state.identity['history'])
        vitality = deepcopy(self.store.state.identity['vitality'])
        if new_runtime:
            self.reload(new_runtime=True)
            self.case.rt.poll_replies()
        else:
            session = self.case.rt.state['escort']['active']['session_id']
            packets = self.case.rt.handle_request(
                0x48fc, fixture.request(0x48fc, struct.pack('>Q', session), 23004))
            self.assertIn(0x4907, [int.from_bytes(packet[4:8], 'big') for packet in packets])
        self.assertFalse(self.case.rt.state['escort']['active'])
        self.assertFalse(self.case.rt.escort_visual)
        self.assertEqual(self.store.state.identity['history'], history)
        self.assertEqual(self.store.state.identity['vitality'], vitality)
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.case.rt.state['escort']['daily_used'], 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 1)
        self.assert_no_rewards()
        self.assertTrue(self.ordinary_receipt())
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assert_start_replay(0x48fa, self.eraw)
        self.assertFalse(self.case.rt.state['escort']['active'])

    def test_escort_stop_continue_and_cancel_preserve_receipts_and_release_last_slot(self):
        self.assert_escort_cancel()

    def test_escort_new_runtime_cold_load_cancels_old_session_without_receipt(self):
        self.assert_escort_cancel(new_runtime=True)

    def test_escort_start_write_failure_keeps_flag_vitality_and_retry_budget(self):
        self.configure_escort()
        self.seed_history(MAX_HISTORY - 2)
        self.assert_write_failure(lambda: self.send_start(0x48fa, self.eraw))
        self.assertFalse(self.case.rt.state['escort']['active'])
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 2)
        self.send_start(0x48fa, self.eraw)
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.store.state.identity['vitality']['current'], 63600)
        self.assertEqual(self.case.rt.state['escort']['daily_used'], 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)

    def test_escort_cancel_write_failure_keeps_paid_activity_and_reserved_slot(self):
        self.start_escort()
        session = self.case.rt.state['escort']['active']['session_id']
        raw = fixture.request(0x48fc, struct.pack('>Q', session), 23004)
        self.assert_write_failure(lambda: self.case.rt.handle_request(0x48fc, raw))
        self.assertTrue(self.case.rt.state['escort']['active'])
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.case.rt.handle_request(0x48fc, raw)
        self.assertFalse(self.case.rt.state['escort']['active'])
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 1)
        self.assert_history(self.previous, MAX_HISTORY - 1)
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assert_no_rewards()

    def test_escort_close_stale_owner_leaves_real_cart_without_overwriting_save(self):
        self.start_escort()
        before = deepcopy(self.store.state)
        rids = list(self.case.rt.escort_visual['rids'])
        self.assertTrue(rids)
        self.assertIn(self.case.rt.state['escort']['active']['cart_rid'], rids)
        expected = [build_npc_leave(rid) for rid in rids]
        current = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                                wall_clock=self.case.clock)
        proposed = deepcopy(current.state)
        proposed.identity['vitality']['current'] -= 100
        current._commit(proposed)
        owner_state = deepcopy(current.state)
        owner_save = self.case.path.read_bytes()
        owner_digest = current.persisted_sha256

        self.assertEqual(self.case.rt.close(), expected)

        self.assertFalse(self.case.rt.escort_visual)
        self.assertEqual(self.store.state, before)
        self.assertEqual(current.state, owner_state)
        self.assertTrue(current.state.identity['activities']['contracts']['escort']['active'])
        self.assertEqual(current.persisted_sha256, owner_digest)
        self.assertEqual(self.case.path.read_bytes(), owner_save)
        cold = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, owner_state)
        self.assert_no_rewards()

    def test_escort_close_nonstale_purchase_error_preserves_cart_for_retry(self):
        self.start_escort()
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        visual = deepcopy(self.case.rt.escort_visual)
        self.assertTrue(visual['rids'])
        error = PurchaseError('escort close business constraint')
        with patch.object(self.store, '_commit', side_effect=error) as commit:
            with self.assertRaises(PurchaseError) as raised:
                self.case.rt.close()
        self.assertIs(raised.exception, error)
        commit.assert_called_once()
        self.assert_unchanged(before, saved)
        self.assertEqual(self.case.rt.escort_visual, visual)
        self.assertTrue(self.case.rt.state['escort']['active'])

        self.assertEqual(self.case.rt.close(),
                         [build_npc_leave(rid) for rid in visual['rids']])
        self.assertFalse(self.case.rt.escort_visual)
        self.assertFalse(self.case.rt.state['escort']['active'])
        self.assert_no_rewards()
        self.reload()

    def test_escort_close_oserror_preserves_cart_for_retry(self):
        self.start_escort()
        rids = list(self.case.rt.escort_visual['rids'])
        self.assertTrue(rids)
        self.assert_write_failure(lambda: self.case.rt.close())
        self.assertTrue(self.case.rt.state['escort']['active'])

        self.assertEqual(self.case.rt.close(),
                         [build_npc_leave(rid) for rid in rids])
        self.assertFalse(self.case.rt.escort_visual)
        self.assertFalse(self.case.rt.state['escort']['active'])
        self.assert_no_rewards()
        self.reload()


if __name__ == '__main__':
    unittest.main()
