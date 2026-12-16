"""真实 Transfers 绑定目录/文件边界，以及显式领取与安装契约专项。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch
import json
import os
import socket
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

import native_purchase_store as purchases
from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_player_combat_transfer import (
    CommittedTransferError, Prepared, TransferRejected, Transfers,
)
from native_purchase_store import PurchaseError, PurchaseStore
from native_raid_team import Registry

WINNER = 0x1000000000073
LOSER = WINNER + 1


class AchievementDuelBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = dict(load_profiles()[0], _ratings=dict(gongli=1, zhanli=1))

    def setUp(self):
        folder = TemporaryDirectory(prefix='achievement-duel-binding-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.registry = Registry()
        self.transfers = Transfers(self.registry)
        self.calls = []

    def bind_owner(self, actor, path, *, persist=True):
        path.parent.mkdir(parents=True, exist_ok=True)
        connection, client = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(client.close)
        store = PurchaseStore(path, actor, {}, wall_clock=lambda: 1000.,
                              mono_clock=lambda: 100.)
        if persist:
            store._commit(deepcopy(store.state))
        profile = deepcopy(self.profile)
        scope = (actor, 10001, 'duel-binding-fixture', 0)
        entry = EntrySkills(actor, profile)
        entry.scope, entry.state = scope, {}
        member = dict(actor=actor, name='绑定专项' + str(actor), career=0,
                      level=1, map_id=scope[1], instance=scope[3], x=100, y=100,
                      hp=100, max_hp=100, mp=100, max_mp=100, gongli=1, zhanli=1)
        nonce = 'duel-binding-' + str(actor)
        lease = self.registry.register(actor, nonce, connection, member,
                                       scene=scope[2], ready=True)
        coordinator = NS(connection=connection, session_nonce=nonce,
                         role=dict(actor_id=actor), profile=profile,
                         team=NS(registry=self.registry, lease=lease),
                         active=[NS(entry_skills=entry)])
        host = NS(c=coordinator, store=store)

        def prepare_target(request):
            self.calls.append(('target_prepare', actor, request.token))
            proposed = deepcopy(store.state)
            proposed.wallets['silver'] = 137
            return Prepared(
                proposed, lambda: None,
                lambda: self.calls.append(('target_install', actor, request.token)),
                {'plan': {'duel_defeat': True, 'duel_elapsed_seconds': 30.001}},
                changes={})

        def prepare_source(request, ack):
            self.calls.append(('source_prepare', actor, request.token))
            return Prepared(
                None, lambda: owner.validate_ack(request, ack),
                lambda: self.calls.append(('source_install', actor, request.token)),
                {}, changes={})

        owner = self.transfers.bind(
            lease, host, entry,
            snapshot=lambda: dict(scope=scope, state=deepcopy(entry.state)),
            validate_request=lambda request: self.calls.append(
                ('validate', actor, request.token)),
            prepare_target=prepare_target, prepare_source=prepare_source)
        return NS(actor=actor, store=store, owner=owner, lease=lease,
                  coordinator=coordinator, connection=connection, client=client)

    def same_root_pair(self):
        return (self.bind_owner(WINNER, self.root / '胜方.自定存档.json'),
                self.bind_owner(LOSER, self.root / '受方.另一文件.save'))

    def snapshot_files(self):
        return {path.relative_to(self.root).as_posix():
                (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.root.rglob('*') if path.is_file()}

    def assert_duel(self, store, *, wins=0, losses=0, win_streak=0, loss_streak=0):
        counters = store.state.achievements.get('counters', {})
        self.assertEqual({key: counters.get(key, 0) for key in ('8', '253', '5', '6')},
                         {'8': wins, '253': losses, '5': win_streak, '6': loss_streak})

    def commit_target(self, source, target):
        source.owner.preflight(target.lease)
        token = source.owner.submit('binding-lethal', target.lease, {},
                                    deadline=self.registry.clock() + 60)
        self.assertEqual(target.owner.poll(), ())
        job = self.transfers.jobs[token]
        self.assertTrue(job.target_committed)
        self.assertEqual(job.status, 'acknowledged')
        self.assertTrue(job.ack.accepted)
        self.assertEqual(source.owner.active, token)
        self.assert_duel(target.store, losses=1, loss_streak=1)
        self.assertEqual(target.store.state.wallets['silver'], 137)
        self.assertFalse((target.store.path.parent / JOURNAL_FILE).exists())
        return token, job

    def assert_rejected_without_effects(self, source, target, message):
        before = self.snapshot_files()
        states = [deepcopy(peer.store.state) for peer in (source, target)]
        digests = [peer.store.persisted_sha256 for peer in (source, target)]
        with patch.object(purchases, '_replace_purchase_bytes',
                          wraps=purchases._replace_purchase_bytes) as write:
            for left, right in ((source, target), (target, source)):
                for operation in ('preflight', 'submit'):
                    with self.subTest(source=left.actor, operation=operation):
                        with self.assertRaisesRegex(TransferRejected, message):
                            if operation == 'preflight':
                                left.owner.preflight(right.lease)
                            else:
                                left.owner.submit(
                                    'rejected-binding', right.lease, {},
                                    deadline=self.registry.clock() + 60)
                        self.assertEqual(self.snapshot_files(), before)
            write.assert_not_called()
        for peer, state, digest in zip((source, target), states, digests):
            self.assertEqual(peer.store.state, state)
            self.assertEqual(peer.store.persisted_sha256, digest)
            self.assertIsNone(peer.owner.active)
            self.assertEqual(peer.owner.history, {})
            self.assertEqual(list(peer.owner.outbox), [])
            self.assertEqual(peer.owner.pending_combat_victories, [])
        self.assertEqual(self.transfers.jobs, {})
        self.assertEqual(self.transfers.reserved, {})
        self.assertEqual(self.transfers.inbox, {})
        self.assertEqual(self.transfers.faults, {})
        self.assertEqual(self.calls, [])

    def test_different_roots_reject_preflight_and_submit_without_writes(self):
        source = self.bind_owner(WINNER, self.root / 'left' / 'winner.json')
        target = self.bind_owner(LOSER, self.root / 'right' / 'loser.json')
        self.assertNotEqual(source.owner.binding.save_root, target.owner.binding.save_root)
        self.assert_rejected_without_effects(source, target, '同一存档目录')

    def test_same_root_same_filename_rejects_before_creating_either_save(self):
        # 两个不同 actor 的未落盘 Store 可真实绑定；不能等 ACK 后才发现文件冲突。
        path = self.root / 'shared.json'
        source = self.bind_owner(WINNER, path, persist=False)
        target = self.bind_owner(LOSER, path, persist=False)
        self.assert_rejected_without_effects(source, target, '同一角色存档文件')
        self.assertFalse(path.exists())

    def test_same_root_case_alias_filename_is_also_rejected(self):
        source = self.bind_owner(WINNER, self.root / 'shared.json', persist=False)
        target = self.bind_owner(LOSER, self.root / 'SHARED.JSON', persist=False)
        self.assert_rejected_without_effects(source, target, '同一角色存档文件')

    def test_distinct_filenames_complete_real_transfer_and_constructor_is_read_only(self):
        source, target = self.same_root_pair()
        for peer in (source, target):
            self.assertEqual(peer.owner.binding.save_root,
                             os.path.normcase(str(self.root.resolve())))
            self.assertEqual(peer.owner.binding.save_name, peer.store.path.name)
        source_bytes = source.store.path.read_bytes()
        token, job = self.commit_target(source, target)
        self.assertEqual(source.store.path.read_bytes(), source_bytes)
        self.assert_duel(source.store)
        outbox = self.root / OUTBOX_FILE
        self.assertEqual(json.loads(outbox.read_bytes()),
                         [[token, WINNER, 31, source.store.path.name]])
        before = self.snapshot_files()
        projection = PurchaseStore(source.store.path, WINNER, {})
        self.assertEqual(projection.state, source.store.state)
        self.assertEqual(projection.persisted_sha256, source.store.persisted_sha256)
        self.assertEqual(self.snapshot_files(), before)

        # 仍由原 source owner 真实 poll 领取；构造投影不能令它摘要过期。
        self.assertEqual(source.owner.poll(), ())
        self.assertEqual(job.status, 'settled')
        self.assertIsNone(source.owner.active)
        self.assertEqual(self.transfers.reserved, {})
        self.assertEqual(source.owner.pending_combat_victories, [])
        self.assert_duel(source.store, wins=1, win_streak=1)
        self.assertEqual(source.store.state.achievements['counters']['254'], 31)
        self.assertEqual(json.loads(outbox.read_bytes()), [])
        saved = self.snapshot_files()
        stages = [stage for stage, _, _ in self.calls if stage != 'validate']
        self.assertEqual(stages, ['target_prepare', 'target_install',
                                  'source_prepare', 'source_install'])
        self.assertEqual(source.owner.submit('binding-lethal', target.lease, {},
                                            deadline=self.registry.clock() + 60), token)
        source.owner.poll()
        target.owner.poll()
        source.owner.close()
        self.assertEqual(self.snapshot_files(), saved)
        self.assertEqual([stage for stage, _, _ in self.calls if stage != 'validate'], stages)
        for peer in (source, target):
            cold = PurchaseStore(peer.store.path, peer.actor, {})
            self.assertEqual(cold.state, peer.store.state)

    def test_only_named_file_explicitly_recovers_same_actor_pending_victory(self):
        source, target = self.same_root_pair()
        self.commit_target(source, target)
        other = PurchaseStore(self.root / '同actor另一档案.json', WINNER, {})
        pending = (self.root / OUTBOX_FILE).read_bytes()
        other.recover_duel_victories()
        other._commit(deepcopy(other.state))
        self.assert_duel(other)
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), pending)
        before = self.snapshot_files()
        cold = PurchaseStore(source.store.path, WINNER, {})
        self.assert_duel(cold)
        self.assertEqual(self.snapshot_files(), before)
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, win_streak=1)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        self.assertEqual(other.path.read_bytes(), before[other.path.name][0])
        saved = self.snapshot_files()
        again = PurchaseStore(cold.path, WINNER, {})
        again.recover_duel_victories()
        self.assertEqual(again.state, cold.state)
        self.assertEqual(self.snapshot_files(), saved)

    def test_missing_original_file_with_pending_is_rejected_without_writes(self):
        source, target = self.same_root_pair()
        self.commit_target(source, target)
        source.store.path.unlink()
        before = self.snapshot_files()
        with self.assertRaisesRegex(PurchaseError, '角色存档缺失'):
            PurchaseStore(source.store.path, WINNER, {})
        other = PurchaseStore(self.root / '并非原胜方.json', WINNER, {})
        other.recover_duel_victories()
        self.assert_duel(other)
        self.assertFalse(other.path.exists())
        self.assertEqual(self.snapshot_files(), before)

    def test_real_receive_preserves_other_fields_when_merging_old_win_then_new_loss(self):
        source, target = self.same_root_pair()
        previous = PurchaseStore(self.root / '前次受方.save', LOSER + 1, {})
        previous._commit(deepcopy(previous.state), duel_victory=(
            'e' * 32, LOSER, 45, target.store.path.name))
        source.owner.preflight(target.lease)
        token = source.owner.submit('binding-ordered', target.lease, {},
                                    deadline=self.registry.clock() + 60)
        target.owner.poll()
        job = self.transfers.jobs[token]
        self.assertTrue(job.ack.accepted)
        self.assert_duel(target.store, wins=1, losses=1, loss_streak=1)
        self.assertEqual(target.store.state.wallets['silver'], 137)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()),
                         [[token, WINNER, 31, source.store.path.name]])
        source.owner.poll()
        self.assertEqual(job.status, 'settled')
        self.assert_duel(source.store, wins=1, win_streak=1)
        cold = PurchaseStore(target.store.path, LOSER, {})
        self.assertEqual(cold.state, target.store.state)

    def test_postcommit_install_cannot_hide_mutation_of_another_store_field(self):
        source, target = self.same_root_pair()
        prepare = target.owner.prepare_target

        def bad_prepare(request):
            draft = prepare(request)

            def bad_install():
                draft.install()
                target.store.state.wallets['silver'] += 1

            return replace(draft, install=bad_install)

        target.owner.prepare_target = bad_prepare
        token = source.owner.submit('binding-bad-install', target.lease, {},
                                    deadline=self.registry.clock() + 60)
        with self.assertRaisesRegex(CommittedTransferError, '不能再次写入或修改Store'):
            target.owner.poll()
        job = self.transfers.jobs[token]
        self.assertTrue(job.target_committed)
        self.assertEqual(job.status, 'target_fault')
        self.assertIsNone(job.ack)
        self.assertTrue(job.target_finished.is_set())
        cold = PurchaseStore(target.store.path, LOSER, {})
        self.assertEqual(cold.state.wallets['silver'], 137)
        self.assert_duel(cold, losses=1, loss_streak=1)
        saved = self.snapshot_files()
        with self.assertRaises(CommittedTransferError):
            target.owner.poll()
        self.assertEqual(self.snapshot_files(), saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
