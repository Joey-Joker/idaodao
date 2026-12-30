"""钥匙箱完整业务路由的真实替换失败边界；角色文件仅系统Temp。"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import ctypes
import hashlib
import json
import os
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import key_box_protocol as wire
import native_inventory_store
from gm_core import execute
from native_local_server import ReplaySession
from native_purchase_store import PurchaseStore
from static import test_career_session_integration as fixture
from static.test_key_boxes import request
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only

BOX, KEY, REWARD = 1001638, 180960, 432130101
OBSERVATIONS = {}
INPUTS = [
    'native_key_boxes.py', 'key_box_protocol.py', 'key_box_catalog.py',
    'native_mall.py', 'native_purchase_store.py', 'native_inventory_store.py',
    'career_session.py', 'native_local_server.py', 'gm_core.py',
    'native_identity_cook_boxes.py', 'identity_vitality_items.py', 'gift_catalog.py',
    'static/test_key_boxes.py', 'static/test_career_session_integration.py',
    'static/test_mall_key_box_receipt_freshness_20261126.py',
    'static/mall/original_resource_audit_20261111.json',
    'static/mall/item_catalog.json', 'static/gifts/item_gift_rows.json',
    'static/identity/cooking_box_resources.json',
]


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


@contextmanager
def deny_replace(path):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                  ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    handle = kernel.CreateFileW(str(path), 0x80000000, 0x1 | 0x2, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        if not kernel.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


class KeyBoxIOBoundaryTests(unittest.TestCase):
    def test_complete_route_real_replace_failure_ack_atomicity_and_exact_retry(self):
        self.assertEqual(os.name, 'nt')
        base = fixture.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        session = base.session
        self.addCleanup(session.close)
        role = session.roles.roles[0]
        role['level'] = 130
        base.select(session, role)
        mall = session.active[2]
        store = mall.store
        self.assertTrue(store.path.resolve().is_relative_to(base.root.resolve()))
        execute(mall, dict(action='grant', template_id=BOX, count=2, bound=1), 'e' * 32)
        execute(mall, dict(action='grant', template_id=KEY, count=2, bound=1), 'f' * 32)
        handler = session.key_boxes
        self.assertIs(handler.mall.store, store)
        row = handler.catalog['items'][str(BOX)]
        branch, = [k for k in row['keys'] if k['template_id'] == KEY]
        self.assertEqual((branch['cost'], branch['total_weight']), (1, 100))
        self.assertEqual((branch['choices'][0]['template_id'], branch['choices'][0]['count']),
                         (REWARD, 3))
        self.assertGreater(branch['choices'][0]['weight'], 0)
        # 沿既有fixture固定票据0；不改原权重或概率。
        handler.randbelow = lambda total: 0
        now = time.time()
        handler.clock = store.wall_clock = lambda: now
        session.advance_ranking()
        box, = [i for i in store.state.items if i.template_id == BOX]
        raw = request(box_pos=box.position, count=1, key=KEY, bound=1,
                      tick=9261126, actor=role['actor_id'])
        command = wire.decode_request(raw, role['actor_id'])
        token = 'keybox.' + session.session_nonce + '.' + hashlib.sha256(raw).hexdigest()
        replay = ReplaySession(fixture.CANDIDATE, handlers=[session])

        def files():
            return {str(p.relative_to(base.root)): p.read_bytes()
                    for p in base.root.rglob('*') if p.is_file()}

        def live():
            return deepcopy(store.state), deepcopy(mall.items.bag.items), store.persisted_sha256

        def count(template_id):
            return sum(i.count for i in store.state.items if i.template_id == template_id)

        before = live(), files()
        before_counts = {tid: count(tid) for tid in (BOX, KEY, REWARD)}
        self.assertEqual((before_counts[BOX], before_counts[KEY]), (2, 2))
        self.assertNotIn(token, store.state.receipts)
        actual_io = []
        original_replace = native_inventory_store.atomic_replace

        def observe_real_replace(source, target):
            try:
                return original_replace(source, target)
            except OSError as error:
                actual_io.append(dict(type=type(error).__name__, errno=error.errno,
                                      winerror=error.winerror, target=str(Path(target).resolve())))
                raise

        with deny_replace(store.path):
            with patch.object(session, 'handle_request', wraps=session.handle_request) as routed:
                with patch.object(handler, '_open', wraps=handler._open) as opened:
                    with patch.object(store, '_commit', wraps=store._commit) as committed:
                        with patch.object(store, '_deliver', wraps=store._deliver) as delivered:
                            with patch('native_inventory_store.atomic_replace', side_effect=observe_real_replace) as replaced:
                                failed = replay.respond(raw)
            self.assertEqual(routed.call_count, 1)
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(committed.call_count, 1)
            self.assertEqual(delivered.call_count, 1)
            self.assertEqual(replaced.call_count, 1)
        self.assertEqual(failed, [wire.result(command, -120008)])
        self.assertEqual(len(actual_io), 1)
        self.assertEqual(actual_io[0]['winerror'], 5)
        self.assertEqual(Path(actual_io[0]['target']), store.path.resolve())
        self.assertEqual((live(), files()), before)
        self.assertNotIn(token, store.state.receipts)
        rejected = [fields for args, fields in base.events if args == ('key_box_open_rejected',)]
        self.assertEqual(len(rejected), 1)
        self.assertIn('[WinError 5]', rejected[0]['reason'])
        self.assertFalse(any(args == ('key_box_opened',) for args, _ in base.events))

        with patch.object(store, '_commit', wraps=store._commit) as retry_commit:
            with patch.object(handler, 'randbelow', wraps=handler.randbelow) as retry_draw:
                recovered = replay.respond(raw)
        self.assertEqual(retry_commit.call_count, 1)
        retry_draw.assert_called_once_with(100)
        self.assertEqual([p for p in recovered if int.from_bytes(p[4:8], 'big') == wire.RESPONSE],
                         [wire.result(command)])
        self.assertEqual((count(BOX), count(KEY), count(REWARD)),
                         (1, 1, before_counts[REWARD] + 3))
        self.assertEqual(store.state.wallets, before[0][0].wallets)
        self.assertEqual(len(store.state.receipts), len(before[0][0].receipts) + 1)
        self.assertIn(token, store.state.receipts)
        self.assertEqual(store.state.identity['activities']['vitality_items']['counts']['27']['week_count'], 1)
        loaded = PurchaseStore(store.path, role['actor_id'], mall.catalog.policies, wall_clock=lambda: now)
        self.assertEqual(loaded.state, store.state)
        saved = live(), files()
        with patch.object(store, '_commit', wraps=store._commit) as replay_commit:
            with patch.object(store, '_deliver', wraps=store._deliver) as replay_delivery:
                with patch.object(handler, 'randbelow', wraps=handler.randbelow) as replay_draw:
                    paid = replay.respond(raw)
        self.assertEqual([p for p in paid if int.from_bytes(p[4:8], 'big') == wire.RESPONSE],
                         [wire.result(command)])
        self.assertEqual((replay_commit.call_count, replay_delivery.call_count, replay_draw.call_count), (0, 0, 0))
        self.assertEqual((live(), files()), saved)
        OBSERVATIONS[self._testMethodName] = dict(status='passed',
            route='ReplaySession.respond -> real Coordinator.handle_request -> KeyBoxes._open -> PurchaseStore._commit -> real atomic_replace',
            fixture_box=BOX, fixture_key=KEY, fixed_existing_fixture_ticket=0,
            original_weights_unchanged=[choice['weight'] for choice in branch['choices']],
            actual_io=actual_io, raised_oserror_mocked=False,
            failure_packet_hex=failed[0].hex(), failure_error=-120008, failure_ack_only=True,
            coordinator_calls=1, adapter_open_calls=1, commit_attempts=1, staged_reward_deliveries=1,
            failure_whole_state_bag_wallet_counter_receipts_guid_sha_and_temp_files_unchanged=True,
            failure_has_no_success_event=True, rejection_reason=rejected[0]['reason'],
            identical_request_recovers_after_handle_release=True, recovered_commit_calls=1,
            recovered_box_remaining=1, recovered_key_remaining=1, recovered_reward_added=3,
            durable_receipt_added=1, durable_cold_store_verified=True, shared_week_count=1,
            subsequent_exact_replay_commit_delivery_draw_calls=[0, 0, 0], paid_replay_state_and_files_unchanged=True)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    initial = hashes()
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(KeyBoxIOBoundaryTests))
    final = hashes()
    print('KEY_BOX_IO_BOUNDARY_RESULT=' + json.dumps(dict(tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        input_sha256_before=initial, input_sha256_after=final, inputs_unchanged=initial == final,
        observations=OBSERVATIONS), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and initial == final else 1)
