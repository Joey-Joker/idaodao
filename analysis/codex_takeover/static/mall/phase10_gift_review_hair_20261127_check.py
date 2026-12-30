"""绘板分解提交边界的独立小检查；复用临时档，不运行原测试套件。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from static.mall import phase10_hair_activity_20261127_test as original
from native_purchase_store import PurchaseError


class HairCommitReviewChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original.HairDecomposeCommitBoundaryTests.setUpClass()

    def setUp(self):
        self.case = original.HairDecomposeCommitBoundaryTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_precommit_delivery_and_commit_errors_reject_without_projection(self):
        f = self.case.f
        for method, error in (('_deliver', PurchaseError('review delivery rejection')),
                              ('_commit', ValueError('review serialization rejection'))):
            with self.subTest(method=method):
                before = f.unchanged()
                with patch.object(f.store, method, side_effect=error), patch.object(f.mall, '_restore') as restore:
                    self.assertEqual(self.case.apply(), [original.hair._decompose_result(-120008)])
                    restore.assert_not_called()
                f.assert_unchanged(before)

    def test_warm_and_cold_receipts_neither_deliver_nor_commit_but_restore_projection(self):
        self.case.assert_success(self.case.apply())
        self.case.assert_committed()
        f = self.case.f
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    f.reload()
                f.mall.items.bag.items = {}
                before = f.path.read_bytes(), deepcopy(f.store.state)
                with (patch.object(f.store, '_deliver', side_effect=AssertionError('receipt must not deliver')),
                      patch.object(f.store, '_commit', side_effect=AssertionError('receipt must not commit')),
                      patch.object(original.hair, 'randbelow', side_effect=AssertionError('receipt must not draw')),
                      patch.object(f.mall, '_restore', wraps=f.mall._restore) as restore):
                    self.case.assert_success(self.case.apply())
                    restore.assert_called_once_with()
                self.assertEqual((f.path.read_bytes(), f.store.state), before)
                self.assertEqual(f.mall.items.bag.items, {(i.container, i.position): i for i in f.store.state.items})
                self.assertEqual(f.stock(self.case.reward), self.case.amount)

    def test_committed_receipt_projection_errors_propagate_without_redelivery_or_rejection(self):
        self.case.assert_success(self.case.apply())
        self.case.assert_committed()
        f = self.case.f
        for error in (OSError('review receipt projection IO'), ValueError('review receipt projection contract')):
            with self.subTest(error=type(error).__name__):
                before = f.unchanged()
                events = deepcopy(f.events)
                with (patch.object(f.store, '_deliver', side_effect=AssertionError('receipt must not deliver')),
                      patch.object(f.store, '_commit', side_effect=AssertionError('receipt must not commit')),
                      patch.object(f.mall, '_restore', side_effect=error)):
                    with self.assertRaises(type(error)) as caught:
                        self.case.apply()
                    self.assertIs(caught.exception, error)
                f.assert_unchanged(before)
                self.assertEqual(f.events, events)


if __name__ == '__main__':
    sys.addaudithook(original.temp_writes_only)
    unittest.main(verbosity=2)
