"""暗杀回执容量专项：真实临时角色事务、原技能伤害与冷载。

容量夹具仅填充合法旧回执；接取、进模式、击杀和终态均由实际 runtime 执行。
已满4096条且仍有活动的旧档没有保留全部回执并追加终态的恢复空间。
"""
import copy
import hashlib
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'identity'))
import test_native_identity_assassination as assassination_fixture
import identity_assassination as rules
from achievement_catalog import catalog
from achievement_progress import Conditions
from identity_state import MAX_HISTORY
from native_identity_assassination import Assassination
from native_purchase_store import PurchaseError, PurchaseStore


class AssassinationReceiptCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assassination_fixture.AssassinationTests.setUpClass()

    def setUp(self):
        self.f = assassination_fixture.AssassinationTests(
            'test_native_mode_and_actual_combat_reward_exact_once')
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def fill_receipts(self, count):
        draft = copy.deepcopy(self.f.store.state)
        for index in range(len(draft.identity['history']), count):
            token = 'id_' + hashlib.sha256(
                ('assassination-capacity-fixture-' + str(index)).encode()).hexdigest()
            draft.identity['history'][token] = dict(
                operation='capacity_fixture', command={}, response=[])
        self.f.store._commit(draft)
        self.assertEqual(len(self.f.store.state.identity['history']), count)

    def prepare_accept(self, flow=1):
        f = self.f
        serial = rules.offer_serial(f.a.state, f.mall.actor, 35, int(f.clock()))
        raw = f.raw(0x4848, struct.pack('>QQQ', serial, 0, assassination_fixture.f.SERVICE), flow)
        self.assertEqual(f.a.handle_request(0x4848, raw), [])
        self.assertIsNotNone(f.a.pending)
        f.terrain.complete()
        return raw

    def assert_unchanged(self, before, saved):
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def assert_old_receipts_preserved(self, history):
        current = self.f.store.state.identity['history']
        for token, receipt in history.items():
            self.assertEqual(current[token], receipt)

    def assert_ordinary_transaction_blocked(self):
        f = self.f
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            f.host.tx.commit('capacity_probe', {}, b'assassination-capacity-probe',
                f.host._plan(copy.deepcopy(f.host.state)), int(f.clock()))
        self.assert_unchanged(before, saved)

    def cold_load(self):
        f = self.f
        cold = PurchaseStore(f.path, f.mall.actor, f.policies, wall_clock=f.clock)
        self.assertEqual(cold.state, f.store.state)
        return cold

    def assert_success(self, token, before):
        f = self.f
        state = f.store.state
        self.assertFalse(f.a.state['active'])
        self.assertEqual(f.a.state['completed'][token]['outcome'], 'success')
        self.assertEqual(len(state.identity['history']), MAX_HISTORY)
        terms = rules.terms(35, 130)
        for currency, amount in terms['wallet_grants'].items():
            self.assertEqual(state.wallets.get(currency, 0) - before.wallets.get(currency, 0), amount)
        for grant in terms['grants']:
            old = sum(item.count for item in before.items
                if item.template_id == grant['template_id'] and item.flags == grant['flags'])
            new = sum(item.count for item in state.items
                if item.template_id == grant['template_id'] and item.flags == grant['flags'])
            self.assertEqual(new - old, grant['amount'])
        requirements = catalog()['requirements']
        for rid in ('273', '805', '21036', '274'):
            self.assertEqual(Conditions(state, f.c.role).value(requirements[rid]), 1)
        self.assertEqual(sum(row['operation'] == 'assassination_success'
            for row in state.identity['history'].values()), 1)
        self.assert_old_receipts_preserved(before.identity['history'])
        cold = self.cold_load()
        for rid in ('273', '805', '21036', '274'):
            self.assertEqual(Conditions(cold.state, f.c.role).value(requirements[rid]), 1)

    def assert_giveup(self, enter_mode):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        if enter_mode:
            f.begin()
        active = copy.deepcopy(f.a.state['active'])
        before = copy.deepcopy(f.store.state)
        raw = f.raw(0x484A, struct.pack('>Q', active['serial']), 10)
        f.a.handle_request(0x484A, raw)
        self.assertFalse(f.a.state['active'])
        self.assertEqual(f.a.state['completed'][active['token']]['outcome'], 'giveup')
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - (not enter_mode))
        self.assertEqual(f.store.state.items, before.items)
        self.assertEqual(f.store.state.wallets, before.wallets)
        self.assertFalse(f.streak(f.store.state))
        self.assert_old_receipts_preserved(before.identity['history'])
        saved = f.path.read_bytes()
        f.a.handle_request(0x484A, raw)
        f.a.close()
        self.assertEqual(f.path.read_bytes(), saved)
        self.cold_load()

    def assert_restart(self, enter_mode):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        if enter_mode:
            f.begin()
        active = copy.deepcopy(f.a.state['active'])
        before = copy.deepcopy(f.store.state)
        f.store = self.cold_load()
        f.mall.store = f.store
        f.a = Assassination(f.host, terrain=f.terrain, monotonic=f.clock)
        f.a.initial()
        self.assertFalse(f.a.state['active'])
        self.assertEqual(f.a.state['completed'][active['token']]['outcome'], 'restart')
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - (not enter_mode))
        self.assertEqual(f.store.state.items, before.items)
        self.assertEqual(f.store.state.wallets, before.wallets)
        self.assertFalse(f.streak(f.store.state))
        self.assert_old_receipts_preserved(before.identity['history'])
        saved = f.path.read_bytes()
        f.a.initial()
        self.assertEqual(f.path.read_bytes(), saved)
        self.cold_load()

    def test_4094_and_4095_reject_accept_without_charge_active_or_receipt(self):
        f = self.f
        for count in (MAX_HISTORY - 2, MAX_HISTORY - 1):
            with self.subTest(history=count):
                self.fill_receipts(count)
                before = copy.deepcopy(f.store.state)
                saved = f.path.read_bytes()
                self.prepare_accept(flow=count)
                f.a.poll_replies()
                self.assert_unchanged(before, saved)
                self.assertFalse(f.a.state['active'])
                self.assertIsNone(f.a.pending)
                self.assertFalse(f.a.combat.visible)
                self.assertIn('Identity receipts full', f.events[-1][1]['reason'])

    def test_4093_real_accept_begin_kill_settle_cold_load_and_replay_once(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        old_history = copy.deepcopy(f.store.state.identity['history'])
        raw, _ = f.start()
        token = f.a.state['active']['token']
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - 2)
        self.assertFalse(f.a.state['active']['mode'])
        self.assertEqual(next(item.count for item in f.store.state.items
            if item.template_id == 40102007), 99)
        self.assert_ordinary_transaction_blocked()
        f.begin()
        self.assertTrue(f.a.state['active']['mode'])
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - 1)
        self.assert_ordinary_transaction_blocked()
        f.kill()
        self.assertTrue(f.a.state['active']['death_receipt'])
        self.assertEqual(f.a.state['active']['hp'][0], 0)
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - 1)
        before = copy.deepcopy(f.store.state)
        f.a.poll_replies()
        self.assert_success(token, before)
        self.assert_old_receipts_preserved(old_history)
        saved = f.path.read_bytes()
        f.a.poll_replies()
        f.a.handle_request(0x4848, raw)
        self.assertEqual(f.path.read_bytes(), saved)
        self.assertEqual(f.streak(f.store.state), 1)

    def test_giveup_before_mode_releases_unused_begin_reservation(self):
        self.assert_giveup(False)

    def test_giveup_after_mode_uses_last_receipt(self):
        self.assert_giveup(True)

    def test_cold_restart_before_mode_releases_unused_begin_reservation(self):
        self.assert_restart(False)

    def test_cold_restart_after_mode_uses_last_receipt(self):
        self.assert_restart(True)

    def test_accept_disk_failure_keeps_materials_and_same_request_retries_once(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        raw = self.prepare_accept()
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('accept disk failure')):
            with self.assertRaisesRegex(OSError, 'accept disk failure'):
                f.a.poll_replies()
        self.assert_unchanged(before, saved)
        self.assertFalse(f.a.state['active'])
        self.assertFalse(f.a.combat.visible)
        f.a.handle_request(0x4848, raw)
        f.terrain.complete()
        f.a.poll_replies()
        self.assertTrue(f.a.state['active'])
        self.assertEqual(f.a.state['daily_used'], 1)
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - 2)
        self.assertEqual(next(item.count for item in f.store.state.items
            if item.template_id == 40102007), 99)
        saved = f.path.read_bytes()
        f.a.handle_request(0x4848, raw)
        self.assertEqual(f.path.read_bytes(), saved)

    def test_begin_disk_failure_keeps_mode_and_same_request_retries_once(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        f.approach()
        raw = f.raw(0x4849, struct.pack('>Q', f.a.state['active']['target_rid']), 2)
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        combat = copy.deepcopy(f.a.combat.state)
        with patch('native_purchase_store.os.replace', side_effect=OSError('begin disk failure')):
            with self.assertRaisesRegex(OSError, 'begin disk failure'):
                f.a.handle_request(0x4849, raw)
        self.assert_unchanged(before, saved)
        self.assertEqual(f.a.combat.state, combat)
        self.assertFalse(f.a.state['active']['mode'])
        f.a.handle_request(0x4849, raw)
        self.assertTrue(f.a.state['active']['mode'])
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY - 1)
        saved = f.path.read_bytes()
        f.a.handle_request(0x4849, raw)
        self.assertEqual(f.path.read_bytes(), saved)

    def test_success_disk_failure_retains_true_death_and_retries_reward_once(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        f.begin()
        f.kill()
        token = f.a.state['active']['token']
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        combat = copy.deepcopy(f.a.combat.state)
        with patch('native_purchase_store.os.replace', side_effect=OSError('settlement disk failure')):
            with self.assertRaisesRegex(OSError, 'settlement disk failure'):
                f.a.poll_replies()
        self.assert_unchanged(before, saved)
        self.assertEqual(f.a.combat.state, combat)
        self.assertTrue(f.a.state['active']['death_receipt'])
        self.assertFalse(f.streak(f.store.state))
        f.a.poll_replies()
        self.assert_success(token, before)
        saved = f.path.read_bytes()
        f.a.poll_replies()
        self.assertEqual(f.path.read_bytes(), saved)

    def test_giveup_disk_failure_keeps_active_and_same_request_retries_once(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        f.begin()
        active = copy.deepcopy(f.a.state['active'])
        raw = f.raw(0x484A, struct.pack('>Q', active['serial']), 10)
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        combat = copy.deepcopy(f.a.combat.state)
        with patch('native_purchase_store.os.replace', side_effect=OSError('giveup disk failure')):
            with self.assertRaisesRegex(OSError, 'giveup disk failure'):
                f.a.handle_request(0x484A, raw)
        self.assert_unchanged(before, saved)
        self.assertEqual(f.a.combat.state, combat)
        f.a.handle_request(0x484A, raw)
        self.assertFalse(f.a.state['active'])
        self.assertEqual(f.a.state['completed'][active['token']]['outcome'], 'giveup')
        self.assertEqual(len(f.store.state.identity['history']), MAX_HISTORY)
        self.assertEqual(f.store.state.items, before.items)
        self.assertEqual(f.store.state.wallets, before.wallets)
        self.assert_old_receipts_preserved(before.identity['history'])
        saved = f.path.read_bytes()
        f.a.handle_request(0x484A, raw)
        self.assertEqual(f.path.read_bytes(), saved)

    def test_legacy_full_active_loads_but_cannot_append_success_cancel_or_restart(self):
        f = self.f
        self.fill_receipts(MAX_HISTORY - 3)
        f.start()
        f.begin()
        self.fill_receipts(MAX_HISTORY)
        f.kill()
        self.cold_load()
        before = copy.deepcopy(f.store.state)
        saved = f.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            f.a.poll_replies()
        self.assert_unchanged(before, saved)
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            f.a.close()
        self.assert_unchanged(before, saved)
        f.store = self.cold_load()
        f.mall.store = f.store
        f.a = Assassination(f.host, terrain=f.terrain, monotonic=f.clock)
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            f.a.initial()
        self.assert_unchanged(before, saved)


if __name__ == '__main__':
    unittest.main()
