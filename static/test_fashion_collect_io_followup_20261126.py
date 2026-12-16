"""收藏IO原生失败ACK：完整会话、一次替换故障、恢复及精确重传。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
INPUTS = (
    'native_fashion.py', 'fashion_protocol.py', 'career_session.py',
    'native_purchase_store.py', 'native_inventory_store.py', 'native_mall.py',
    'native_gifts.py', 'native_local_server.py',
    'static/test_career_session_integration.py', 'static/test_mall_fashion_gender.py',
    'static/test_native_mall.py', 'static/mall/fashion_resources/fashion_catalog.json',
    'static/mall/gift_io_transport_boundary_20261126.json',
)


def source_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


BEFORE = source_hashes()
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if ((isinstance(mode, str) and any(c in mode for c in 'wax+'))
                or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for path in paths:
        if (isinstance(path, (str, bytes, os.PathLike))
                and not Path(os.fsdecode(path)).resolve().is_relative_to(TEMP_ROOT)):
            raise PermissionError('收藏IO探针禁止写系统临时目录外：' + str(path))


sys.addaudithook(temp_writes_only)

import native_inventory_store
from fashion_protocol import build_collect_result, build_set_wire
from role_fashion_projection import project_role_fashion
import test_mall_fashion_gender as gender_fixture
import test_native_fashion as native_fixture
from test_mall_fashion_gender import result
from test_native_mall import request as purchase


class FashionCollectIOFollowupTests(unittest.TestCase):
    def test_single_write_failure_preserves_state_then_retry_and_replay_once(self):
        case = gender_fixture.GenderFashionPurchaseTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        session, role = case.enter(1, 2804)
        mall, fashion = session.active[2], session.fashion
        store = mall.store
        self.assertTrue(store.path.resolve().is_relative_to(TEMP_ROOT))
        raw_purchase = purchase([(2804, 1, 21800, 0)], actor=role['actor_id'])
        self.assertEqual(result(session.handle_request(0x3a6b, raw_purchase), 0x3a6c), 0)
        gift = next(i for i in store.state.items if i.template_id == 2490241)
        packet = lambda sequence, body: case.packet(role, 0x48a, sequence, body)
        opening = case.packet(role, 0x3e80, 20,
            struct.pack('>BBHBIHHHi', 3, 2, gift.position, 0, 0, 1, 0, 0, 77))
        self.assertEqual(result(session.handle_request(0x3e80, opening), 0x3e81, 13), 0)

        head = next(i for i in store.state.items if i.template_id == 6000346)
        self.assertEqual(result(session.handle_request(0x48a,
            packet(30, struct.pack('>BBHi', 1, 2, head.position, 77))), 0x48b), 0)
        slots = [0] * 35
        slots[0] = 1867
        wire = build_set_wire(slots, name='芳姿')
        self.assertEqual(result(session.handle_request(0x48a,
            packet(40, b'\x02\x01' + wire + struct.pack('>i', 77))), 0x48b), 0)
        self.assertEqual(result(session.handle_request(0x48a,
            packet(41, b'\x03\x01' + bytes(4))), 0x48b), 0)
        appearance = project_role_fashion(store.state)
        self.assertEqual(appearance['equipment'][16], 6000346)

        material = next(i for i in store.state.items if i.template_id == 6000347)
        raw = packet(50, struct.pack('>BBHi', 1, 2, material.position, 19026))
        key = hashlib.sha256(raw).hexdigest()
        before = deepcopy(store.state)
        before_bag = dict(mall.items.bag.items)
        before_equipment = deepcopy(mall.items.equipment)
        before_profile = deepcopy(session.profile)
        before_completed = dict(fashion.completed)
        saved = store.path.read_bytes()
        writer = native_inventory_store.atomic_replace
        attempts, failures = [], []

        def guarded(source, target):
            target_path = Path(target).resolve()
            self.assertTrue(target_path.is_relative_to(TEMP_ROOT), str(target_path))
            attempts.append(str(target_path))
            if target_path == store.path.resolve() and not failures:
                failures.append(str(target_path))
                raise OSError('fashion collect single isolated atomic replacement failure')
            return writer(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=guarded):
            failure_packets = session.handle_request(0x48a, raw)
        self.assertEqual(len(failures), 1)
        self.assertEqual(failure_packets, [build_collect_result(0, 19026, error=-120008)])
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(mall.items.bag.items, before_bag)
        self.assertEqual(mall.items.equipment, before_equipment)
        self.assertEqual(session.profile, before_profile)
        self.assertEqual(fashion.completed, before_completed)
        self.assertEqual(project_role_fashion(store.state), appearance)
        self.assertEqual(store.state.fashion_owned, {1867: 0})
        self.assertNotIn(key, fashion.completed)

        retry = session.handle_request(0x48a, raw)
        self.assertIn(build_collect_result(1868, 19026), retry)
        self.assertEqual(store.state.fashion_owned, {1867: 0, 1868: 0})
        self.assertFalse(any(i.guid == material.guid for i in store.state.items))
        self.assertEqual(len(before.receipts), 2)  # 真实商城购买和开礼包各有一条receipt。
        self.assertEqual(store.state.receipts, before.receipts)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.fashion_sets, before.fashion_sets)
        self.assertEqual(store.state.fashion_active, before.fashion_active)
        self.assertEqual(project_role_fashion(store.state), appearance)
        after_retry = deepcopy(store.state)
        after_saved = store.path.read_bytes()
        replay = session.handle_request(0x48a, raw)
        self.assertIn(build_collect_result(1868, 19026), replay)
        self.assertEqual(store.state, after_retry)
        self.assertEqual(store.path.read_bytes(), after_saved)
        self.assertEqual(fashion.completed[key], (1868, 6000347))
        after = source_hashes()
        print('EVIDENCE_JSON=' + json.dumps({
            'status': 'repaired_native_failure_ack_and_atomic_retry_verified',
            'entry': 'complete CareerSession.Coordinator.handle_request',
            'role_actor': role['actor_id'], 'temporary_root': str(case.case.root),
            'purchase_store_path': str(store.path), 'temp_only_audit_hook': True,
            'atomic_replace_guarded_parameter': 'target',
            'product': 2804, 'price': 21800, 'gift': 2490241,
            'active_head': {'template': 6000346, 'fashion_id': 1867},
            'collect': {'template': 6000347, 'fashion_id': 1868,
                        'guid': material.guid, 'position': material.position,
                        'request_hex': raw.hex(), 'callback': 19026},
            'fault_count': len(failures), 'replacement_attempts': attempts,
            'returned_failure_packet_hex': [p.hex() for p in failure_packets],
            'existing_native_failure_hex': build_collect_result(0, 19026, error=-120008).hex(),
            'failure_preserved': ['entire Store state', 'raw purchase save', 'live bag',
                'equipment', 'profile', 'owned', 'active outfit and projection',
                'purchase receipt and wallet', 'Fashion.completed'],
            'purchase_receipts_before_after': [len(before.receipts), len(store.state.receipts)],
            'retry_collect_ack_hex': build_collect_result(1868, 19026).hex(),
            'retry_consumed_source_guid_once': True,
            'precise_replay_no_state_or_file_change': True,
            'before_save_sha256': hashlib.sha256(saved).hexdigest(),
            'retry_save_sha256': hashlib.sha256(after_saved).hexdigest(),
            'sha256_before': BEFORE, 'sha256_after': after,
            'input_hashes_unchanged_during_run': after == BEFORE,
            'scope': 'one new permanent ordinary-fashion collect; no socket/service restart; all runtime writes Temp-only',
        }, ensure_ascii=False, sort_keys=True), flush=True)


class FashionCollectExceptionBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.case = native_fixture.FashionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.fashion, self.store = self.case.fashion, self.case.mall.store
        self.raw = native_fixture.collect(self.case.body_position())

    def send(self):
        return self.fashion.handle_request(0x48a, self.raw)

    def test_non_io_commit_error_is_exposed_without_mutation(self):
        state, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=ValueError('collect internal invariant')):
            with self.assertRaisesRegex(ValueError, '^collect internal invariant$'):
                self.send()
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.fashion.completed, {})

    def test_success_encoder_oserror_is_exposed_after_commit(self):
        with patch('native_fashion.build_collect_result', side_effect=OSError('collect success encoder')):
            with self.assertRaisesRegex(OSError, '^collect success encoder$'):
                self.send()
        self.assertEqual(self.store.state.fashion_owned, {8048: 0})
        self.assertFalse(any(i.template_id == 8109959 for i in self.store.state.items))
        self.assertIn(hashlib.sha256(self.raw).hexdigest(), self.fashion.completed)

    def test_replay_encoder_oserror_is_exposed_without_new_commit(self):
        self.send()
        state, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch('native_fashion.build_collect_result', side_effect=OSError('collect replay encoder')):
            with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
                with self.assertRaisesRegex(OSError, '^collect replay encoder$'):
                    self.send()
                commit.assert_not_called()
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_post_commit_stage_oserror_is_exposed(self):
        def install():
            raise OSError('collect committed stage installation')
        stage = SimpleNamespace(install=install)
        with patch.object(self.fashion, 'prepare_effects', return_value=stage):
            with self.assertRaisesRegex(OSError, '^collect committed stage installation$'):
                self.send()
        self.assertEqual(self.store.state.fashion_owned, {8048: 0})
        self.assertFalse(any(i.template_id == 8109959 for i in self.store.state.items))
        self.assertNotIn(hashlib.sha256(self.raw).hexdigest(), self.fashion.completed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
