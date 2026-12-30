"""绘板卸下提交后IO异常边界；所有角色存档限系统临时目录。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT / 'static/mall'))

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
            raise PermissionError('hair palette test writes must stay under system Temp: ' + str(path))


sys.addaudithook(temp_writes_only)

from native_hair_palette import UNMOUNT, UNMOUNT_RESULT, boards, costs
import native_inventory_store
from native_items import response
from native_purchase_store import PurchaseStore
from static.test_mall_hair_palette_followup_20261126 import HairPaletteConsumerFollowupTests
from static.mall.test_hair_palette_five_agents_20261125 import ACTOR, packet


class HairPalettePostCommitIOTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        HairPaletteConsumerFollowupTests.setUpClass()

    def setUp(self):
        fixture = HairPaletteConsumerFollowupTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture
        self.assertTrue(fixture.f.store.path.resolve().is_relative_to(TEMP_ROOT))
        self.rid, self.raw = fixture.prepare(UNMOUNT)
        board = fixture.f.store.state.fashion_palettes[self.rid]
        self.unmount_item, self.unmount_amount = costs()[boards()[board][2]]['Unmount']

    def unmount_stock(self):
        return sum(item.count for item in self.f.f.store.state.items
                   if item.template_id == self.unmount_item)

    def apply(self):
        return self.f.apply(self.raw)

    def test_unmount_stage_install_oserror_after_commit(self):
        f = self.f.f
        store = f.store
        before_state = deepcopy(store.state)
        before_saved = store.path.read_bytes()
        before_items = deepcopy(store.state.items)
        stock_before = self.unmount_stock()

        def fail_install():
            raise OSError('isolated postcommit palette stage failure')

        with patch.object(f.fashion, 'prepare_effects', return_value=SimpleNamespace(install=fail_install)):
            with self.assertRaisesRegex(OSError, '^isolated postcommit palette stage failure$'):
                self.apply()

        self.assertNotEqual(store.state, before_state)
        self.assertNotEqual(store.path.read_bytes(), before_saved)
        self.assertNotEqual(store.state.items, before_items)
        self.assertEqual(self.unmount_stock(), stock_before - self.unmount_amount)
        cold = PurchaseStore(store.path, ACTOR, f.policies, wall_clock=lambda: f.wall)
        self.assertEqual(cold.persisted_sha256, store.persisted_sha256)
        self.assertEqual(cold.state.fashion_palettes, store.state.fashion_palettes)
        self.assertEqual(cold.state.fashion_dyes, store.state.fashion_dyes)
        self.assertEqual(sorted(cold.state.items, key=lambda item: (item.container, item.position)),
                         sorted(store.state.items, key=lambda item: (item.container, item.position)))
        print('EVIDENCE_JSON=' + json.dumps({
            'status': 'repaired_postcommit_stage_oserror_propagated',
            'entry': 'HairPaletteConsumerFollowupTests.apply -> Fashion.handle_request -> unmount',
            'owner_class': type(f.fashion).__name__,
            'store_class': type(store).__name__,
            'store_path': str(store.path),
            'system_temp_only': store.path.resolve().is_relative_to(TEMP_ROOT),
            'fault_point': 'Fashion.commit_proposal.stage.install after Store._commit and Mall._restore',
            'request_opcode': UNMOUNT,
            'postcommit_oserror_propagated': True,
            'unmount_material_debited_once': self.unmount_stock() == stock_before - self.unmount_amount,
            'store_state_changed': store.state != before_state,
            'role_file_changed': store.path.read_bytes() != before_saved,
            'unmount_items_changed': store.state.items != before_items,
            'cold_store_matches_committed_state': cold.persisted_sha256 == store.persisted_sha256
                and cold.state.fashion_palettes == store.state.fashion_palettes
                and cold.state.fashion_dyes == store.state.fashion_dyes
                and sorted(cold.state.items, key=lambda item: (item.container, item.position))
                    == sorted(store.state.items, key=lambda item: (item.container, item.position)),
            'production_sha256': hashlib.sha256((ROOT / 'native_hair_palette.py').read_bytes()).hexdigest(),
        }, ensure_ascii=False, sort_keys=True), flush=True)

    def test_unmount_restore_oserror_after_commit(self):
        f = self.f.f
        store = f.store
        before_state = deepcopy(store.state)
        before_saved = store.path.read_bytes()
        before_items = deepcopy(store.state.items)
        stock_before = self.unmount_stock()

        with patch.object(f.mall, '_restore', side_effect=OSError('isolated postcommit palette restore failure')):
            with self.assertRaisesRegex(OSError, '^isolated postcommit palette restore failure$'):
                self.apply()

        self.assertNotEqual(store.state, before_state)
        self.assertNotEqual(store.path.read_bytes(), before_saved)
        self.assertNotEqual(store.state.items, before_items)
        self.assertEqual(self.unmount_stock(), stock_before - self.unmount_amount)
        cold = PurchaseStore(store.path, ACTOR, f.policies, wall_clock=lambda: f.wall)
        self.assertEqual(cold.persisted_sha256, store.persisted_sha256)
        self.assertEqual(cold.state.fashion_palettes, store.state.fashion_palettes)
        self.assertEqual(cold.state.fashion_dyes, store.state.fashion_dyes)
        self.assertEqual(sorted(cold.state.items, key=lambda item: (item.container, item.position)),
                         sorted(store.state.items, key=lambda item: (item.container, item.position)))
        print('EVIDENCE_JSON=' + json.dumps({
            'status': 'repaired_postcommit_restore_oserror_propagated',
            'fault_point': 'native_mall.Mall._restore after Store._commit',
            'postcommit_oserror_propagated': True,
            'unmount_material_debited_once': self.unmount_stock() == stock_before - self.unmount_amount,
            'store_state_changed': store.state != before_state,
            'role_file_changed': store.path.read_bytes() != before_saved,
            'cold_store_matches_committed_state': cold.persisted_sha256 == store.persisted_sha256,
            'store_path': str(store.path),
            'system_temp_only': store.path.resolve().is_relative_to(TEMP_ROOT),
            'production_sha256': hashlib.sha256((ROOT / 'native_hair_palette.py').read_bytes()).hexdigest(),
        }, ensure_ascii=False, sort_keys=True), flush=True)

    def test_uncommitted_oserror_and_valueerror_keep_failure_ack(self):
        f = self.f.f
        store = f.store
        before_state = deepcopy(store.state)
        before_saved = store.path.read_bytes()
        stock_before = self.unmount_stock()
        writer = native_inventory_store.atomic_replace
        failed_targets = []

        def guarded(source, target):
            target_path = Path(target).resolve()
            self.assertTrue(target_path.is_relative_to(TEMP_ROOT), str(target_path))
            if target_path == store.path.resolve() and not failed_targets:
                failed_targets.append(str(target_path))
                raise OSError('isolated precommit palette save failure')
            return writer(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=guarded):
            failed = self.apply()
        expected = response(UNMOUNT_RESULT, struct.pack('>iQ', -120008, self.rid))
        self.assertEqual(failed, [expected])
        self.assertEqual(len(failed_targets), 1)
        self.assertEqual(store.state, before_state)
        self.assertEqual(store.path.read_bytes(), before_saved)
        self.assertEqual(self.unmount_stock(), stock_before)

        succeeded = self.apply()
        success = next(raw for raw in succeeded if int.from_bytes(raw[4:8], 'big') == UNMOUNT_RESULT)
        self.assertEqual(struct.unpack_from('>i', success, 12)[0], 0)
        self.assertEqual(self.unmount_stock(), stock_before - self.unmount_amount)
        after_success = deepcopy(store.state)
        saved_after_success = store.path.read_bytes()

        invalid = packet(UNMOUNT, struct.pack('>Q', self.rid + 0x1000), 900 + UNMOUNT)
        rejected = f.fashion.handle_request(UNMOUNT, invalid)
        self.assertEqual(rejected, [response(UNMOUNT_RESULT,
                                             struct.pack('>iQ', -120008, self.rid + 0x1000))])
        self.assertEqual(store.state, after_success)
        self.assertEqual(store.path.read_bytes(), saved_after_success)
        print('EVIDENCE_JSON=' + json.dumps({
            'status': 'uncommitted_io_and_business_valueerror_ack_preserved',
            'fault_target_argument': 'target',
            'fault_target_path': failed_targets,
            'precommit_failure_preserved_state_and_save': True,
            'retry_debited_material_once': self.unmount_stock() == stock_before - self.unmount_amount,
            'invalid_palette_business_failure_ack_preserved': True,
            'invalid_request_state_and_save_unchanged': True,
            'production_sha256': hashlib.sha256((ROOT / 'native_hair_palette.py').read_bytes()).hexdigest(),
        }, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
