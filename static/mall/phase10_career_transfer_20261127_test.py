"""Isolated transfer transaction fixtures; no business migration acceptance."""
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from career_transfer_protocol import TransferRequest
from career_transfer_rules import confirmation_issue
from career_transfer_store import prepare_and_commit, recover_store
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from native_role_store import load_roles, save_roles


class TransferTransactionTests(unittest.TestCase):
    ACTOR = 0x1000000001234
    NOW = 1795057200

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='phase10_career_transfer_')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.role_path = self.root / 'offline_roles.json'
        self.model = (struct.pack('>I', 1) + bytes(260)).hex()
        self.role = dict(actor_id=self.ACTOR, name='transfer fixture', career=6,
                         model=self.model, level=80, map_id=10001,
                         map_x=0, map_y=0, create_time=self.NOW - 7200)
        save_roles(self.role_path, [self.role])
        self.policies = {tid: ItemPolicy('normal', 99, allowed_flags=(1,))
                         for tid in (180958, 180956)}
        self.store = self.reload()
        proposed = deepcopy(self.store.state)
        proposed.items = [NormalItem(180958, 1, 2, 0, flags=1),
                          NormalItem(180956, 2, 1, 1, flags=1,
                                     expire_time=self.NOW + 86400)]
        proposed.career_transfer = dict(
            before=dict(career=0, model=self.model),
            after=dict(career=6, model=self.model),
            pending=False, at=self.NOW - 3600, returning=False,
            equipment=[], fashion=[])
        self.store._commit(proposed)
        # Deliberate draft-only callback, not an implementation of type1/2.
        self.progress = Mock()

    def reload(self):
        return PurchaseStore(self.root / 'stock.json', self.ACTOR, self.policies,
                             wall_clock=lambda: self.NOW)

    def commit(self, *, target=0, pill=2):
        return prepare_and_commit(self.store, self.role, target, self.model,
                                  pill, {}, self.progress)

    def snapshot(self):
        return (self.store.path.read_bytes(), self.role_path.read_bytes(),
                deepcopy(self.store.state))

    def test_return_confirmation_cannot_be_committed_with_forward_pill(self):
        command = TransferRequest(1, self.ACTOR, 0, bytes.fromhex(self.model), ())
        self.assertIsNone(confirmation_issue(self.role, self.store.state, command, self.NOW))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '丹药'):
            self.commit(pill=1)
        self.assertEqual(self.snapshot(), before)
        self.progress.assert_not_called()

    def test_return_without_backward_pill_preserves_state(self):
        proposed = deepcopy(self.store.state)
        proposed.items = proposed.items[:1]
        self.store._commit(proposed)
        command = TransferRequest(1, self.ACTOR, 0, bytes.fromhex(self.model), ())
        self.assertIn('初心丹', confirmation_issue(
            self.role, self.store.state, command, self.NOW)[1])
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '丹药'):
            self.commit(pill=1)
        self.assertEqual(self.snapshot(), before)
        self.progress.assert_not_called()

    def test_valid_return_consumes_backward_pill_and_clears_origins(self):
        self.assertEqual(self.commit(), dict(career=0, model=self.model))
        reloaded = self.reload()
        self.assertEqual(reloaded.state.items, [NormalItem(180958, 1, 2, 0, flags=1)])
        journal = reloaded.state.career_transfer
        self.assertTrue(journal['returning'])
        self.assertFalse(journal['pending'])
        self.assertEqual((journal['equipment'], journal['fashion']), ([], []))
        self.assertEqual(load_roles(self.role_path), [dict(self.role, career=0)])
        self.progress.assert_called_once()
        before = self.snapshot()
        self.assertIsNone(recover_store(self.store))
        self.assertEqual(self.snapshot(), before)

    def test_forward_to_other_career_still_uses_forward_pill(self):
        self.assertEqual(self.commit(target=1, pill=1), dict(career=1, model=self.model))
        reloaded = self.reload()
        self.assertEqual([i.count for i in reloaded.state.items], [1, 1])
        self.assertFalse(reloaded.state.career_transfer['returning'])
        self.assertEqual(reloaded.state.career_transfer['before']['career'], 6)

    def test_progress_failure_is_atomic(self):
        before = self.snapshot()
        self.progress.side_effect = ValueError('migration fixture failure')
        with self.assertRaisesRegex(ValueError, 'migration fixture failure'):
            self.commit()
        self.assertEqual(self.snapshot(), before)

    def test_role_write_failure_cold_recovery_does_not_consume_twice(self):
        with patch('career_transfer_store.save_roles', side_effect=OSError('role fixture failure')):
            with self.assertRaisesRegex(OSError, 'role fixture failure'):
                self.commit()
        self.assertEqual(load_roles(self.role_path), [self.role])
        reloaded = self.reload()
        self.assertTrue(reloaded.state.career_transfer['pending'])
        items = deepcopy(reloaded.state.items)
        self.assertEqual(recover_store(reloaded), dict(career=0, model=self.model))
        self.assertEqual(self.reload().state.items, items)
        self.assertIsNone(recover_store(reloaded))
        self.progress.assert_called_once()

    def test_final_mark_failure_retries_without_role_rewrite(self):
        original_commit = self.store._commit

        def fail_final(proposed):
            if not proposed.career_transfer['pending']:
                raise OSError('final fixture failure')
            original_commit(proposed)

        with patch.object(self.store, '_commit', side_effect=fail_final):
            with self.assertRaisesRegex(OSError, 'final fixture failure'):
                self.commit()
        self.assertEqual(load_roles(self.role_path), [dict(self.role, career=0)])
        reloaded = self.reload()
        self.assertTrue(reloaded.state.career_transfer['pending'])
        with patch('career_transfer_store.save_roles') as write_roles:
            self.assertEqual(recover_store(reloaded), dict(career=0, model=self.model))
            write_roles.assert_not_called()
        self.assertFalse(self.reload().state.career_transfer['pending'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
