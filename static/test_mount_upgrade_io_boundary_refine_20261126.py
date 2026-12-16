"""坐骑升级IO应答边界；真实Store，角色写入只允许系统Temp。"""
from copy import deepcopy
import errno
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_fashion_upgrade as upgrade
from fashion_protocol import UPGRADE, UPGRADE_INFO, build_upgrade_result
from native_purchase_store import Offer, PurchaseError, PurchaseStore
from static import test_native_fashion as fixture
from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only
from static.test_native_fashion_advance import wardrobe_request


class MountUpgradeIOBoundaryTests(unittest.TestCase):
    fresh = fixture.FashionTests.fresh

    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        fixture.FashionTests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.store = self.mall.store
        self.fashion.role.update(career=1, level=150, model='00000000')
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer(
            'fixture.mount-boundary-material', 1083952, 2, 'points', 0, 1), 1)
        proposed.fashion_owned[3587] = 0
        self.store._commit(proposed)
        self.mall._restore()
        self.raw = wardrobe_request(fixture.ACTOR, UPGRADE, struct.pack('>ii', 3587, 39605), 9605)
        self.success = build_upgrade_result(UPGRADE, 3587, 3588, 0, 39605)
        self.failure = build_upgrade_result(UPGRADE, 3587, 0, 0, 39605, error=-120008)
        self.wallets = deepcopy(self.store.state.wallets)
        self.receipts = deepcopy(self.store.state.receipts)

    def send(self, raw=None):
        return self.fashion.handle_request(0x48a, self.raw if raw is None else raw)

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.items.bag.items),
                self.store.persisted_sha256, self.store.path.read_bytes())

    def assert_paid(self):
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        for state in (self.store.state, cold.state):
            self.assertEqual(sum(i.count for i in state.items if i.template_id == 1083952), 1)
            self.assertEqual(state.fashion_owned[3588], 0)
            self.assertEqual(state.fashion_upgrades[3587],
                             [[hashlib.sha256(self.raw).hexdigest(), True]])
            self.assertEqual(state.wallets, self.wallets)
            self.assertEqual(state.receipts, self.receipts)

    def assert_exact_replay(self):
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('paid replay must not commit')):
            with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('paid replay must not roll')):
                self.assertIn(self.success, self.send())
        self.assertEqual(self.snapshot(), before)
        self.assert_paid()

    def observe_fault(self, label, fault):
        returned = caught = None
        try:
            returned = self.send()
        except OSError as error:
            caught = error
        print('MOUNT_BOUNDARY_OBSERVATION=' + json.dumps({
            'case': label, 'fault_injected': True, 'natural_os_failure': False,
            'exception_escaped': caught is fault,
            'returned_failure_ack': returned == [self.failure],
            'store_state_identity': id(self.store.state),
            'save_sha256': hashlib.sha256(self.store.path.read_bytes()).hexdigest()}, ensure_ascii=False))
        return returned, caught

    def test_paid_replay_success_encoders_oserror_propagate(self):
        with patch('native_fashion_upgrade.randbelow', return_value=0):
            self.assertIn(self.success, self.send())
        before = self.snapshot()
        paid_state = self.store.state
        real_result = upgrade.build_upgrade_result
        for encoder in ('snapshot', 'ack'):
            with self.subTest(encoder=encoder):
                fault = OSError(errno.EIO, 'injected paid ' + encoder + ' encoding')
                def success_encoder(*args, **kwargs):
                    if 'error' not in kwargs:
                        raise fault
                    return real_result(*args, **kwargs)
                target = (patch.object(self.mall, 'snapshot_packets', side_effect=fault)
                          if encoder == 'snapshot' else
                          patch('native_fashion_upgrade.build_upgrade_result', side_effect=success_encoder))
                with patch.object(self.store, '_commit', side_effect=AssertionError('paid replay must not commit')):
                    with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('paid replay must not roll')):
                        with target:
                            returned, caught = self.observe_fault('paid_' + encoder, fault)
                self.assertIs(self.store.state, paid_state, 'paid replay retains state identity')
                self.assertEqual(self.snapshot(), before)
                self.assert_paid()
                self.assertIs(caught, fault)
                self.assertIsNone(returned)
        self.assert_exact_replay()

    def test_postcommit_restore_oserror_propagates(self):
        before = self.store.state
        real_restore = self.mall._restore
        fault = OSError(errno.EIO, 'injected restore after durable commit')
        def restore():
            self.assertIsNot(self.store.state, before)
            self.assert_paid()
            real_restore()
            raise fault
        with patch.object(self.mall, '_restore', side_effect=restore) as publish:
            with patch('native_fashion_upgrade.randbelow', return_value=0) as roll:
                returned, caught = self.observe_fault('postcommit_restore', fault)
        publish.assert_called_once_with()
        roll.assert_called_once_with(upgrade.ROLL_SCALE)
        self.assert_paid()
        self.assertIs(caught, fault)
        self.assertIsNone(returned)
        self.assert_exact_replay()

    def test_postcommit_stage_install_oserror_propagates(self):
        before = self.store.state
        fault = OSError(errno.EIO, 'injected stage.install after durable commit')
        def install():
            self.assertIsNot(self.store.state, before)
            self.assert_paid()
            self.assertEqual(sum(i.count for i in self.items.bag.items.values() if i.template_id == 1083952), 1)
            raise fault
        stage = SimpleNamespace(install=Mock(side_effect=install))
        prepare = Mock(return_value=stage)
        with patch.object(self.fashion, 'prepare_effects', prepare):
            with patch.object(self.mall, '_restore', wraps=self.mall._restore) as restore:
                with patch('native_fashion_upgrade.randbelow', return_value=0) as roll:
                    returned, caught = self.observe_fault('postcommit_stage_install', fault)
        prepare.assert_called_once_with(self.store.state)
        restore.assert_called_once_with()
        stage.install.assert_called_once_with()
        roll.assert_called_once_with(upgrade.ROLL_SCALE)
        self.assert_paid()
        self.assertIs(caught, fault)
        self.assertIsNone(returned)
        self.assert_exact_replay()

    def test_uncommitted_replace_error_returns_original_ack_then_retry_once(self):
        before = self.snapshot()
        real_replace = os.replace
        targets = []
        def fail_role(source, target):
            if Path(target).resolve() == self.store.path.resolve():
                targets.append((str(source), str(target)))
                raise OSError(errno.EIO, 'injected uncommitted role replace', str(target))
            return real_replace(source, target)
        with patch('native_inventory_store.os.replace', side_effect=fail_role):
            with patch('native_fashion_upgrade.randbelow', return_value=0) as roll:
                with patch.object(self.mall, 'snapshot_packets', side_effect=AssertionError('failed use must not snapshot')):
                    self.assertEqual(self.send(), [self.failure])
        self.assertEqual(len(targets), 1)
        self.assertFalse(Path(targets[0][0]).exists())
        roll.assert_called_once_with(upgrade.ROLL_SCALE)
        self.assertEqual(self.snapshot(), before)
        with patch('native_fashion_upgrade.randbelow', return_value=0):
            self.assertIn(self.success, self.send())
        self.assert_paid()
        self.assert_exact_replay()

    def test_guard_io_and_purchase_errors_retain_original_rejection(self):
        for error in (OSError(errno.EIO, 'injected current-save read failure'),
                      PurchaseError('injected existing business rejection')):
            with self.subTest(error=type(error).__name__):
                before = self.snapshot()
                with patch.object(self.store, 'assert_current_save', side_effect=error):
                    with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('guard rejects before roll')):
                        self.assertEqual(self.send(), [self.failure])
                self.assertEqual(self.snapshot(), before)

    def test_info_success_encoder_oserror_propagates(self):
        raw = wardrobe_request(fixture.ACTOR, UPGRADE_INFO, struct.pack('>ii', 3587, 39605), 9606)
        before = self.snapshot()
        fault = OSError(errno.EIO, 'injected info response encoder')
        real_result = upgrade.build_upgrade_result
        def success_encoder(*args, **kwargs):
            if 'error' not in kwargs:
                raise fault
            return real_result(*args, **kwargs)
        with patch('native_fashion_upgrade.build_upgrade_result', side_effect=success_encoder):
            with self.assertRaises(OSError) as caught:
                self.send(raw)
        self.assertIs(caught.exception, fault)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
