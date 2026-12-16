"""料理盒实际Identity owner的I/O与已付回执修复契约；角色写入仅Temp。"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import ctypes
import hashlib
import json
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import identity_cooking_protocol as wire
import native_identity_cook_boxes as boxes
from native_items import response
from native_items import build_update
from native_identity import Identity
from native_purchase_store import Offer, PurchaseError, PurchaseStore
import native_inventory_store
from static.identity import test_native_identity_cook_boxes as fixture
from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only

BOX, REWARD = 2220400, 2210001
OBSERVATIONS = {}
INPUTS = [
    'native_identity_cook_boxes.py', 'native_identity.py', 'identity_transaction.py',
    'identity_cooking.py', 'identity_cooking_protocol.py', 'identity_vitality_items.py',
    'native_purchase_store.py', 'native_inventory_store.py',
    'static/identity/test_native_identity_cook_boxes.py',
    'static/identity/test_native_identity_contracts.py',
    'static/test_mall_gift_receipt_freshness_20261126.py',
    'static/identity/cooking_catalog.json', 'static/identity/cooking_box_resources.json',
]
INPUTS += [row['file'] for row in json.loads((ROOT / 'static/identity/cooking_box_resources.json').read_bytes())['sources']]


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


@contextmanager
def hold_file(path, sharing):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                  ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    handle = kernel.CreateFileW(str(path), 0x80000000, sharing, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        if not kernel.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


class CookBoxIOFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CookBoxTests.setUpClass()

    def setUp(self):
        self.assertEqual(os.name, 'nt')
        self.base = fixture.CookBoxTests()
        self.addCleanup(self.base.doCleanups)
        self.base.setUp()
        self.base.stock(BOX, 2, 0)
        self.host, self.store = self.base.h, self.base.store
        self.raw = fixture.request(box=BOX, count=1, selected=(REWARD,), flow=926)
        original = boxes.resources()['items'][str(BOX)]
        self.assertTrue(original['native_verified'])
        self.assertEqual((original['use_num'], original['count_limit_id']), (1, 0))
        self.assertIs(self.host.cook_boxes.h, self.host)

    def files(self):
        root = self.store.path.parent
        return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}

    def state(self):
        return deepcopy(self.store.state), self.store.persisted_sha256

    def send(self):
        return self.host.handle_request(wire.OPEN_BOX_REQ, self.raw)

    def assert_success_once(self, packets, store=None):
        store = self.store if store is None else store
        ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == wire.OPEN_BOX_RSP]
        self.assertEqual(wire.parse_open_box_response(ack[12:]),
                         dict(ret=0, box_id=BOX, box_pos=0, count=1))
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == BOX), 1)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == REWARD), 18)
        self.assertEqual(len(store.state.identity['history']), 1)
        self.assertTrue(all(not i.flags for i in store.state.items if i.template_id in (BOX, REWARD)))

    def assert_failure_ack_only(self, packets):
        expected = response(wire.OPEN_BOX_RSP, wire.open_box_response(-1, BOX, 0, 0))
        self.assertEqual(packets, [expected])

    def test_new_open_real_replace_failure_returns_only_failure_ack_and_exact_retry_succeeds(self):
        before = self.state(), self.files()
        # 真实允许读写，但不共享DELETE；spy仍调用真实写盘方法。
        with hold_file(self.store.path, 0x1 | 0x2):
            with patch.object(self.host.cook_boxes, 'handle_request', wraps=self.host.cook_boxes.handle_request) as routed:
                with patch.object(self.host.tx, 'commit', wraps=self.host.tx.commit) as transaction:
                    with patch.object(self.store, '_deliver', wraps=self.store._deliver) as delivered:
                        with patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as replaced:
                            self.assert_failure_ack_only(self.send())
            self.assertEqual(routed.call_count, 1)
            self.assertEqual(transaction.call_count, 1)
            self.assertEqual(delivered.call_count, 1)
            self.assertEqual(replaced.call_count, 1)
        self.assertEqual((self.state(), self.files()), before)
        self.assertFalse(any(kind == 'identity_cook_box_opened' for kind, _ in self.base.events))
        rejected = [fields for kind, fields in self.base.events if kind == 'identity_cook_box_rejected']
        self.assertEqual(len(rejected), 1)
        self.assertIn('[WinError 5]', rejected[0]['reason'])
        self.assert_success_once(self.send())
        saved = self.state(), self.files()
        self.assert_success_once(self.send())
        self.assertEqual((self.state(), self.files()), saved)
        OBSERVATIONS[self._testMethodName] = dict(
            status='passed', actual_owner='native_identity.Identity.handle_request',
            fault='真实CreateFileW共享模式阻止os.replace', fault_injected=False, actual_winerror=5,
            native_ack=dict(ret=-1, box_id=BOX, box_pos=0, count=0),
            only_failure_ack=True, owner_raised_oserror=False,
            production_adapter_calls=1, production_transaction_calls=1, real_reward_delivery_staged=1,
            source_items_wallets_identity_receipt_guid_and_files_unchanged=True,
            after_release_exact_retry_success=True, subsequent_paid_replay_no_redelivery=True,
            rejection_reason=rejected[0]['reason'])

    def test_paid_receipt_unreadable_returns_only_failure_ack_and_recovers_without_redelivery(self):
        self.assert_success_once(self.send())
        before = self.state(), self.files()
        with hold_file(self.store.path, 0):
            # 先用同一路径真实read证实磁盘读边界确实失败。
            with self.assertRaises(OSError) as denied:
                self.store.path.read_bytes()
            self.assertIsInstance(denied.exception, PermissionError)
            self.assertEqual(denied.exception.errno, 13)
            with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as freshness:
                with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
                    with patch.object(self.host.cook_boxes, '_quote', wraps=self.host.cook_boxes._quote) as quoted:
                        packets = self.send()
            self.assertEqual(freshness.call_count, 1)
            self.assertEqual(committed.call_count, 0)
            self.assertEqual(quoted.call_count, 0)
            self.assert_failure_ack_only(packets)
        self.assertEqual((self.state(), self.files()), before)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as retried_commit:
            with patch.object(self.store, '_deliver', wraps=self.store._deliver) as retried_delivery:
                self.assert_success_once(self.send())
        self.assertEqual(retried_commit.call_count, 0)
        self.assertEqual(retried_delivery.call_count, 0)
        self.assertEqual((self.state(), self.files()), before)
        OBSERVATIONS[self._testMethodName] = dict(
            status='passed', actual_owner='native_identity.Identity.handle_request',
            fault='真实CreateFileW独占导致角色文件read_bytes失败', fault_injected=False,
            demonstrated_read_errno=denied.exception.errno,
            demonstrated_read_winerror=denied.exception.winerror, production_owner_raised_oserror=False,
            returned_ack=wire.parse_open_box_response(packets[0][12:]), only_failure_ack=True,
            assert_current_save_calls=1, commit_calls=0, quote_calls=0,
            state_and_disk_unchanged=True, no_redelivery=True,
            after_release_exact_retry_success=True, recovered_commit_calls=0, recovered_delivery_calls=0)

    def test_external_commit_rejects_old_receipt_and_cold_owner_replays_current_state(self):
        self.assertTrue(issubclass(PurchaseError, ValueError))
        self.assert_success_once(self.send())
        old_live = self.state()
        peer = PurchaseStore(self.store.path, fixture.ACTOR, self.base.policies, wall_clock=self.base.clock)
        proposed = deepcopy(peer.state)
        self.assertNotIn('bound_points', proposed.wallets)
        proposed.wallets['bound_points'] = 13
        peer._deliver(proposed, Offer('cook_box.external', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(proposed)
        external_files = self.files()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as freshness:
            with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
                with patch.object(self.host.mall, 'snapshot_packets', wraps=self.host.mall.snapshot_packets) as snapshot:
                    self.assert_failure_ack_only(self.send())
        self.assertEqual(freshness.call_count, 1)
        self.assertEqual(committed.call_count, 0)
        self.assertEqual(snapshot.call_count, 0)
        self.assertEqual(self.state(), old_live)
        self.assertEqual(self.files(), external_files)

        loaded = PurchaseStore(self.store.path, fixture.ACTOR, self.base.policies, wall_clock=self.base.clock)
        mall = SimpleNamespace(actor=fixture.ACTOR, store=loaded, _restore=lambda: None,
                               snapshot_packets=lambda: [build_update(loaded.state.items)], money=self.host.mall.money)
        coordinator = SimpleNamespace(active=[SimpleNamespace(), SimpleNamespace(), mall],
            role=deepcopy(self.host.role), session_nonce=self.host.c.session_nonce, scene_ready=True)
        cold_events = []
        cold = Identity(coordinator, lambda kind, **fields: cold_events.append((kind, fields)), clock=self.base.clock)
        self.assertEqual(self.files(), external_files)
        current = deepcopy(loaded.state), loaded.persisted_sha256
        with patch.object(loaded, 'assert_current_save', wraps=loaded.assert_current_save) as cold_freshness:
            with patch.object(loaded, '_commit', wraps=loaded._commit) as cold_commit:
                with patch.object(loaded, '_deliver', wraps=loaded._deliver) as cold_delivery:
                    packets = cold.handle_request(wire.OPEN_BOX_REQ, self.raw)
        self.assert_success_once(packets, store=loaded)
        self.assertEqual(cold_freshness.call_count, 1)
        self.assertEqual(cold_commit.call_count, 0)
        self.assertEqual(cold_delivery.call_count, 0)
        self.assertIn(build_update(loaded.state.items), packets)
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == 1001305), 1)
        self.assertEqual(loaded.state.wallets['bound_points'], 13)
        self.assertEqual((loaded.state, loaded.persisted_sha256), current)
        self.assertEqual(self.files(), external_files)
        OBSERVATIONS[self._testMethodName] = dict(status='passed', peer_real_commit=True,
            old_owner_only_failure_ack=True, old_owner_freshness_calls=1, old_owner_snapshot_calls=0,
            old_owner_state_unchanged=True, peer_item=1001305, peer_item_count=1, peer_bound_points_added=13,
            cold_actual_identity_owner=True, same_nonce_and_exact_request=True,
            cold_freshness_calls=1, cold_commit_calls=0, cold_delivery_calls=0,
            cold_current_inventory_packet_verified=True, peer_progress_preserved=True,
            source_remaining=1, reward_count=18, paid_receipt_count=1, disk_unchanged=True)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    initial = hashes()
    names = sys.argv[1:]
    suite = (unittest.defaultTestLoader.loadTestsFromNames(names, module=sys.modules[__name__])
             if names else unittest.defaultTestLoader.loadTestsFromTestCase(CookBoxIOFollowupTests))
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    final = hashes()
    print('COOK_BOX_IO_RESULT=' + json.dumps(dict(tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), selected_tests=names,
        input_sha256_before=initial, input_sha256_after=final, inputs_unchanged=initial == final,
        observations=OBSERVATIONS), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and initial == final else 1)
