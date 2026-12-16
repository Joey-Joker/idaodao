"""卸板提交后异常及回执投影；交易仅写系统临时目录。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_hair_palette as hair
from native_purchase_store import PurchaseStore
from static.mall import test_hair_palette_five_agents_20261125 as fixtures
from static.mall.phase10_hair_activity_20261127_test import temp_writes_only


class UnmountReceiptBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.HairPaletteTransactionsTests.setUpClass()

    def setUp(self):
        self.f = fixtures.HairPaletteTransactionsTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.assertTrue(self.f.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.rid = self.f.redeem()
        self.f.seed(fixtures.MOUNT_ITEM, 10)
        self.f.seed(fixtures.UNMOUNT_ITEM, 2)
        self.assertEqual(self.f.apply(fixtures.mount_request(self.f.store.state, self.rid)[0]), 0)
        self.raw = fixtures.packet(hair.UNMOUNT, struct.pack('>Q', self.rid), 141400)
        self.key = sha256(self.raw).hexdigest()
        self.stock_before = self.f.stock(fixtures.UNMOUNT_ITEM)
        board = self.f.store.state.fashion_palettes[self.rid]
        item, self.cost = hair.costs()[hair.boards()[board][2]]['Unmount']
        self.assertEqual(item, fixtures.UNMOUNT_ITEM)

    def apply(self):
        return self.f.fashion.handle_request(hair.UNMOUNT, self.raw)

    def status(self, replies):
        ack, = [p for p in replies if int.from_bytes(p[4:8], 'big') == hair.UNMOUNT_RESULT]
        error, rid = struct.unpack_from('>iQ', ack, 12)
        self.assertEqual(rid, self.rid)
        return error

    def committed(self):
        state = self.f.store.state
        self.assertIn(self.rid, state.fashion_palettes)
        self.assertNotIn(self.rid, hair.mounted_palettes(state))
        self.assertTrue(any(self.key in rec.get('history', {}) for rec in state.fashion_dyes.values()))
        self.assertEqual(self.f.stock(fixtures.UNMOUNT_ITEM), self.stock_before - self.cost)
        cold = PurchaseStore(self.f.path, fixtures.ACTOR, self.f.policies, wall_clock=lambda: self.f.wall)
        self.assertEqual(cold.state, state)
        self.assertEqual(cold.persisted_sha256, self.f.store.persisted_sha256)

    def test_postcommit_stage_valueerror_is_not_rejected(self):
        class Stage:
            def install(stage):
                raise ValueError('phase14 committed effect install failure')

        caught, replies = None, None
        with patch.object(self.f.fashion, 'prepare_effects', return_value=Stage()):
            try:
                replies = self.apply()
            except ValueError as error:
                caught = str(error)
        self.committed()
        print('EVIDENCE_JSON=' + json.dumps({
            'case': self._testMethodName, 'saved_and_cold_verified': True,
            'returned_error': self.status(replies) if replies is not None else None,
            'propagated_error': caught,
        }, ensure_ascii=False), flush=True)
        self.assertEqual(caught, 'phase14 committed effect install failure')
        self.assertFalse(any(name == 'hair_palette_unmount_rejected' for name, _ in self.f.events))

    def test_postcommit_restore_failure_replay_repairs_live_bag(self):
        old = dict(self.f.mall.items.bag.items)
        with patch.object(self.f.mall, '_restore', side_effect=OSError('phase14 committed projection IO')):
            with self.assertRaisesRegex(OSError, '^phase14 committed projection IO$'):
                self.apply()
        self.committed()
        self.assertEqual(self.f.mall.items.bag.items, old)
        saved = self.f.path.read_bytes()
        with patch.object(self.f.store, '_commit', side_effect=AssertionError('receipt must not commit')):
            self.assertEqual(self.status(self.apply()), 0)
        expected = {(item.container, item.position): item for item in self.f.store.state.items}
        print('EVIDENCE_JSON=' + json.dumps({
            'case': self._testMethodName, 'saved_and_cold_verified': True,
            'replay_projection_matches': self.f.mall.items.bag.items == expected,
            'replay_save_unchanged': self.f.path.read_bytes() == saved,
        }), flush=True)
        self.assertEqual(self.f.mall.items.bag.items, expected)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.committed()

    def test_warm_and_cold_receipt_projection_errors_propagate(self):
        self.assertEqual(self.status(self.apply()), 0)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            if cold:
                self.f.reload()
            for kind in (ValueError, OSError):
                with self.subTest(cold=cold, error=kind.__name__):
                    error = kind('phase14 receipt projection failure')
                    caught = None
                    with patch.object(self.f.mall, '_restore', side_effect=error), \
                         patch.object(self.f.store, '_commit', side_effect=AssertionError('receipt must not commit')):
                        try:
                            self.apply()
                        except (ValueError, OSError) as actual:
                            caught = actual
                    self.assertEqual(self.f.path.read_bytes(), saved)
                    self.assertIs(caught, error)
        self.committed()

    def test_precommit_valueerror_rejects_without_write_then_retries_once(self):
        before = self.f.unchanged()
        with patch.object(self.f.store, '_serialize', side_effect=ValueError('phase14 serialization rejection')):
            self.assertEqual(self.status(self.apply()), -120008)
        self.f.assert_unchanged(before)
        self.assertEqual(self.status(self.apply()), 0)
        self.committed()
        saved, state = self.f.path.read_bytes(), deepcopy(self.f.store.state)
        self.assertEqual(self.status(self.apply()), 0)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.store.state, state)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    unittest.main(verbosity=2)
