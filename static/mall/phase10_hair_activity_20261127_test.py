"""绘板分解提交边界；只使用系统临时角色档，不涉及抽奖概率。"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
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
            raise PermissionError('phase10 hair test writes must stay under system Temp: ' + str(path))


import native_hair_palette as hair
import native_inventory_store
from native_items import response
from native_purchase_store import PurchaseStore
from static.mall import test_hair_palette_five_agents_20261125 as fixtures


class HairDecomposeCommitBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.HairPaletteTransactionsTests.setUpClass()

    def setUp(self):
        self.f = fixtures.HairPaletteTransactionsTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.assertTrue(self.f.path.resolve().is_relative_to(TEMP_ROOT))
        proposed = deepcopy(self.f.store.state)
        self.rid = hair.unlock(self.f.store, proposed, hair.FIRST_BOARD)
        self.f.store._commit(proposed)
        self.f.mall._restore()
        rule = hair.costs()[hair.boards()[hair.FIRST_BOARD][2]]
        self.assertNotIn('DecomposeRandom', rule)
        self.reward, self.amount = rule['Decompose']
        self.raw = fixtures.packet(hair.DECOMPOSE, struct.pack('>iQ', 1, self.rid), 1940)
        self.key = 'palette.decompose.' + sha256(self.raw).hexdigest()

    def apply(self):
        return self.f.fashion.handle_request(hair.DECOMPOSE, self.raw)

    def assert_success(self, replies):
        result, = [raw for raw in replies if int.from_bytes(raw[4:8], 'big') == hair.DECOMPOSE_RESULT]
        self.assertEqual(struct.unpack_from('>iiQi', result, 12), (0, 1, self.rid, 1))
        self.assertEqual(struct.unpack_from('>ii', result, 32), (self.reward, self.amount))
        self.assertIn(hair.snapshot(self.f.store.state), replies)

    def assert_committed(self):
        store = self.f.store
        self.assertNotIn(self.rid, store.state.fashion_palettes)
        self.assertIn(self.key, store.state.receipts)
        self.assertEqual(self.f.stock(self.reward), self.amount)
        cold = PurchaseStore(self.f.path, fixtures.ACTOR, self.f.policies, wall_clock=lambda: self.f.wall)
        self.assertEqual(cold.persisted_sha256, store.persisted_sha256)
        self.assertEqual(cold.state, store.state)

    def test_postcommit_restore_error_propagates_and_replay_installs_projection(self):
        before = self.f.path.read_bytes()
        caught, replies = None, None
        with patch.object(self.f.mall, '_restore', side_effect=OSError('phase10 committed restore failure')):
            try:
                replies = self.apply()
            except OSError as error:
                caught = str(error)
        self.assertNotEqual(self.f.path.read_bytes(), before)
        self.assert_committed()
        committed = self.f.path.read_bytes()
        with patch.object(hair, 'randbelow', side_effect=AssertionError('receipt replay must not roll')):
            replay = self.apply()
        self.assert_success(replay)
        self.assertEqual(self.f.path.read_bytes(), committed)
        self.assert_committed()
        projected = dict(self.f.mall.items.bag.items)
        expected = {(item.container, item.position): item for item in self.f.store.state.items}
        print('EVIDENCE_JSON=' + json.dumps({
            'case': self._testMethodName, 'system_temp_only': True,
            'fault_injection': 'Mall._restore after real PurchaseStore._commit',
            'save_committed': True, 'cold_state_matches': True,
            'returned_failure_after_commit': replies == [hair._decompose_result(-120008)],
            'propagated_error': caught, 'replay_reward_granted_once': True,
            'replay_installed_projection': projected == expected,
        }, ensure_ascii=False, sort_keys=True), flush=True)
        self.assertEqual(caught, 'phase10 committed restore failure')
        self.assertEqual(projected, expected)

    def test_replay_repairs_stale_projection_without_changing_save(self):
        old_projection = dict(self.f.mall.items.bag.items)
        self.assert_success(self.apply())
        self.assert_committed()
        saved = self.f.path.read_bytes()
        self.f.mall.items.bag.items = old_projection
        self.assert_success(self.apply())
        expected = {(item.container, item.position): item for item in self.f.store.state.items}
        self.assertEqual(self.f.mall.items.bag.items, expected)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.f.reload()
        self.assert_success(self.apply())
        self.assert_committed()
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_postcommit_valueerror_is_not_business_rejection(self):
        with patch.object(self.f.mall, '_restore', side_effect=ValueError('phase10 projection contract failure')):
            with self.assertRaisesRegex(ValueError, '^phase10 projection contract failure$'):
                self.apply()
        self.assert_committed()

    def test_precommit_io_failure_preserves_state_and_allows_one_retry(self):
        before = self.f.unchanged()
        writer = native_inventory_store.atomic_replace
        targets = []

        def fail_role_once(source, target):
            destination = Path(target).resolve()
            self.assertTrue(destination.is_relative_to(TEMP_ROOT))
            if destination == self.f.path.resolve() and not targets:
                targets.append(str(destination))
                raise OSError('phase10 precommit role write failure')
            return writer(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_role_once):
            self.assertEqual(self.apply(), [hair._decompose_result(-120008)])
        self.assertEqual(len(targets), 1)
        self.f.assert_unchanged(before)
        self.assert_success(self.apply())
        self.assert_committed()

    def test_unowned_palette_still_rejected_without_write(self):
        before = self.f.unchanged()
        self.raw = fixtures.packet(hair.DECOMPOSE, struct.pack('>iQ', 1, self.rid + 1000), 1941)
        self.assertEqual(self.apply(), [response(hair.DECOMPOSE_RESULT, struct.pack('>iii', -120008, 0, 0))])
        self.f.assert_unchanged(before)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    unittest.main(verbosity=2)
