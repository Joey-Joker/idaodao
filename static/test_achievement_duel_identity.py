"""切磋待领取胜利绑定角色文件；恢复不得创建丢失角色或改写无关文件。"""
from base64 import b64encode
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE, recover
from native_purchase_store import PurchaseError, PurchaseStore, _save_digest


class AchievementDuelIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-duel-identity-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def _pending_victory(self, winner):
        loser = PurchaseStore(self.root / 'loser.json', 74, {})
        loser._commit(deepcopy(loser.state),
                      duel_victory=('d' * 32, winner.actor, 30, winner.path.name))
        return self.root / OUTBOX_FILE

    def test_other_filename_cannot_consume_same_actor_victory(self):
        winner = PurchaseStore(self.root / 'winner.json', 73, {})
        winner._commit(deepcopy(winner.state))
        winner_saved = winner.path.read_bytes()
        other = PurchaseStore(self.root / 'other.json', winner.actor, {})
        other._commit(deepcopy(other.state))
        other_saved = other.path.read_bytes()
        outbox = self._pending_victory(winner)
        pending = outbox.read_bytes()

        cold_other = PurchaseStore(other.path, winner.actor, {})
        cold_other.recover_duel_victories()
        self.assertEqual(cold_other.state.achievements, other.state.achievements)
        self.assertEqual(other.path.read_bytes(), other_saved)
        self.assertEqual(outbox.read_bytes(), pending)
        cold_other._commit(deepcopy(cold_other.state))
        self.assertEqual(cold_other.state.achievements, other.state.achievements)
        self.assertEqual(outbox.read_bytes(), pending)
        missing_other = self.root / 'another.json'
        empty = PurchaseStore(missing_other, winner.actor, {})
        empty.recover_duel_victories()
        self.assertEqual(empty.state.achievements, {})
        self.assertFalse(missing_other.exists())
        self.assertEqual(outbox.read_bytes(), pending)

        cold_winner = PurchaseStore(winner.path, winner.actor, {})
        self.assertEqual(cold_winner.state.achievements, winner.state.achievements)
        self.assertEqual(winner.path.read_bytes(), winner_saved)
        self.assertEqual(outbox.read_bytes(), pending)
        winner.assert_current_save()
        cold_winner.recover_duel_victories()
        self.assertEqual(cold_winner.state.achievements['counters']['8'], 1)
        self.assertEqual(json.loads(outbox.read_bytes()), [])
        recovered = winner.path.read_bytes()
        cold_winner.recover_duel_victories()
        self.assertEqual(winner.path.read_bytes(), recovered)
        reloaded = PurchaseStore(winner.path, winner.actor, {})
        reloaded.recover_duel_victories()
        self.assertEqual(reloaded.state.achievements, cold_winner.state.achievements)
        self.assertEqual(winner.path.read_bytes(), recovered)

    def test_missing_winner_file_is_not_created_or_removed_from_outbox(self):
        winner = PurchaseStore(self.root / 'winner.json', 73, {})
        winner._commit(deepcopy(winner.state))
        outbox = self._pending_victory(winner)
        pending = outbox.read_bytes()
        winner.path.unlink()

        with self.assertRaises(PurchaseError):
            PurchaseStore(winner.path, winner.actor, {})

        self.assertFalse(winner.path.exists())
        self.assertEqual(outbox.read_bytes(), pending)
        self.assertFalse((self.root / JOURNAL_FILE).exists())

    def test_journal_rejects_unrelated_file_without_changing_any_target(self):
        unrelated = self.root / 'unrelated.json'
        before = json.dumps(dict(mode='original')).encode('ascii')
        after = json.dumps(dict(mode='changed')).encode('ascii')
        unrelated.write_bytes(before)
        outbox_data = b'[]'
        rows = [
            [unrelated.name, _save_digest(before), _save_digest(after),
             b64encode(after).decode('ascii')],
            [OUTBOX_FILE, None, _save_digest(outbox_data),
             b64encode(outbox_data).decode('ascii')],
        ]
        journal = self.root / JOURNAL_FILE
        journal_data = json.dumps(rows).encode('ascii')
        journal.write_bytes(journal_data)

        with self.assertRaisesRegex(PurchaseError, '角色存档身份'):
            recover(self.root)

        self.assertEqual(unrelated.read_bytes(), before)
        self.assertFalse((self.root / OUTBOX_FILE).exists())
        self.assertEqual(journal.read_bytes(), journal_data)


if __name__ == '__main__':
    unittest.main()
