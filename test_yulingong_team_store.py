"""仅临时真实PurchaseStore的多角色writer故障/恢复验证。"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import native_purchase_store as saves
from native_yulingong_team_store import commit
from role_appearance_store import store_path


class YulingongTeamStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.stores = [self.open(actor) for actor in (101, 102)]
        for store in self.stores:
            store._commit(deepcopy(store.state))
        self.proposals = []
        for store in self.stores:
            draft = deepcopy(store.state)
            draft.wallets['coin'] -= 20
            draft.powers[0] = (200, 280)
            draft.travel['location'] = dict(map_id=10004, x=123, y=200, z=0,
                                            direction=0., layer=0)
            self.proposals.append((store, store.state, draft))
        self.before = [(deepcopy(store.state), store.persisted_sha256,
                        store.social_revision, store.path.read_bytes())
                       for store in self.stores]

    def open(self, actor):
        return saves.PurchaseStore(store_path(self.root, actor), actor, {},
            initial_wallets={'coin': 100}, wall_clock=lambda: 1000.,
            mono_clock=lambda: 100.)

    def assert_unchanged(self):
        for store, (state, digest, revision, raw) in zip(self.stores, self.before):
            self.assertEqual(store.state, state)
            self.assertEqual(store.persisted_sha256, digest)
            self.assertEqual(store.social_revision, revision)
            self.assertEqual(store.path.read_bytes(), raw)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())

    def assert_committed(self):
        for store, (_, before, draft) in zip(self.stores, self.proposals):
            self.assertEqual(store.state, draft)
            self.assertIsNot(store.state, draft)
            self.assertIsNot(store.state, before)
            self.assertEqual(store.state._social_revision, store.social_revision)
            self.assertEqual(store.state.wallets['coin'], 80)
            self.assertEqual(store.state.travel['location']['x'], 123.)
            self.assertEqual(store.state.powers[0], (200, 280))

    def test_one_common_journal_commit_and_full_source_publication(self):
        writes = []
        replace = saves._replace_purchase_bytes

        def observe(path, data):
            writes.append(path)
            if path.name == saves._FAMILY_JOURNAL:
                self.assert_unchanged()
                rows = json.loads(data)
                self.assertEqual([row[0] for row in rows], [101, 102])
            return replace(path, data)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=observe), \
                patch.object(saves.PurchaseStore, '_commit',
                             side_effect=AssertionError('no individual commits')):
            self.assertIsNone(commit(self.proposals))
        self.assertEqual(writes, [self.root / saves._FAMILY_JOURNAL,
                                 *(store.path for store in self.stores)])
        self.assert_committed()
        for store in self.stores:
            self.assertEqual(self.open(store.actor).state, store.state)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())

    def test_other_live_store_keeps_travel_powers_and_cannot_write_old_state(self):
        peer = self.open(101)
        peer_before = deepcopy(peer.state)
        digest = peer.persisted_sha256
        commit(self.proposals)
        self.assert_committed()
        self.assertEqual(peer.state, peer_before)
        self.assertEqual(peer.persisted_sha256, digest)
        self.assertNotEqual(peer.state._social_revision, peer.social_revision)
        with self.assertRaises(saves.PurchaseError):
            peer._commit(deepcopy(peer.state))
        self.assertEqual(self.open(101).state, self.stores[0].state)

    def test_second_draft_validation_fails_before_any_journal_or_publication(self):
        self.proposals[1][2].wallets['coin'] = -1
        with patch.object(saves, '_replace_purchase_bytes') as replace:
            with self.assertRaises(saves.PurchaseError):
                commit(self.proposals)
        replace.assert_not_called()
        self.assert_unchanged()

    def test_journal_write_failure_does_not_deduct_or_publish(self):
        with patch.object(saves, '_replace_purchase_bytes',
                          side_effect=OSError('journal unavailable')):
            with self.assertRaisesRegex(OSError, 'journal unavailable'):
                commit(self.proposals)
        self.assert_unchanged()
        commit(self.proposals)
        self.assert_committed()

    def test_after_journal_failure_recovers_all_images_via_existing_store_reader(self):
        replace = saves._replace_purchase_bytes

        def interrupt(path, data):
            if path == self.stores[0].path:
                raise OSError('member unavailable')
            return replace(path, data)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=interrupt):
            with self.assertRaises(saves.FamilySavePending):
                commit(self.proposals)
        self.assert_committed()
        self.assertTrue((self.root / saves._FAMILY_JOURNAL).exists())
        for store, (_, _, _, raw) in zip(self.stores, self.before):
            self.assertEqual(store.path.read_bytes(), raw)
        for store in self.stores:
            self.assertEqual(self.open(store.actor).state, store.state)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())

    def test_partial_member_flush_recovers_without_second_deduction(self):
        replace = saves._replace_purchase_bytes

        def interrupt(path, data):
            if path == self.stores[1].path:
                raise OSError('second member unavailable')
            return replace(path, data)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=interrupt):
            with self.assertRaises(saves.FamilySavePending):
                commit(self.proposals)
        self.assert_committed()
        first_bytes = self.stores[0].path.read_bytes()
        self.assertNotEqual(first_bytes, self.before[0][3])
        self.assertEqual(self.stores[1].path.read_bytes(), self.before[1][3])
        self.assertEqual(self.open(102).state, self.stores[1].state)
        self.assertEqual(self.stores[0].path.read_bytes(), first_bytes)
        with self.assertRaisesRegex(ValueError, 'source'):
            commit(self.proposals)
        for store in self.stores:
            self.assertEqual(self.open(store.actor).state.wallets['coin'], 80)

    def test_source_identity_and_revision_cas_reject_before_write(self):
        self.stores[1].state = deepcopy(self.stores[1].state)
        with self.assertRaisesRegex(ValueError, 'source'):
            commit(self.proposals)
        self.stores[1].state = self.proposals[1][1]
        self.proposals[1][2]._social_revision += 1
        with self.assertRaisesRegex(ValueError, '社会版本'):
            commit(self.proposals)
        self.assert_unchanged()

    def test_disk_cas_rejects_external_writer_without_touching_first_member(self):
        other = self.open(102)
        draft = deepcopy(other.state)
        draft.wallets['coin'] = 99
        other._commit(draft)
        external = other.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes') as replace:
            with self.assertRaises(saves.PurchaseError):
                commit(self.proposals)
        replace.assert_not_called()
        self.assertEqual(self.stores[0].path.read_bytes(), self.before[0][3])
        self.assertEqual(self.stores[1].path.read_bytes(), external)
        for store, (state, digest, revision, _) in zip(self.stores, self.before):
            self.assertEqual(store.state, state)
            self.assertEqual(store.persisted_sha256, digest)
            self.assertEqual(store.social_revision, revision)

    def test_root_actor_canonical_path_and_detached_draft_checks(self):
        first = self.proposals[0]
        with self.assertRaisesRegex(ValueError, '重复'):
            commit([first, first])
        with self.assertRaisesRegex(ValueError, '未分离'):
            commit([(first[0], first[1], first[1])])
        path = self.stores[1].path
        try:
            for invalid in (self.root / 'sub' / path.name, self.root / 'custom.json'):
                self.stores[1].path = invalid
                with self.assertRaisesRegex(ValueError, '同根规范'):
                    commit(self.proposals)
        finally:
            self.stores[1].path = path
        self.assert_unchanged()

    def test_unsaved_source_rejected_instead_of_unrecoverable_none_digest(self):
        unsaved = self.open(103)
        with self.assertRaisesRegex(ValueError, '已持久'):
            commit([*self.proposals, (unsaved, unsaved.state, deepcopy(unsaved.state))])
        self.assert_unchanged()
        self.assertFalse(unsaved.path.exists())

    def test_empty_or_over_capacity_rejected(self):
        for proposals in ([], [self.proposals[0]] * (saves.MAX_ROLES + 1)):
            with self.assertRaisesRegex(ValueError, '容量'):
                commit(proposals)
        self.assert_unchanged()


if __name__ == '__main__':
    unittest.main()
