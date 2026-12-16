"""真实 Transfers 收发、临时 PurchaseStore 与进程退出窗口恢复回归。"""
from base64 import b64decode, b64encode
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch
import json
import os
import socket
import subprocess
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from career_profiles import load_profiles
from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE, has_pending, recover
import native_purchase_store as purchases
from native_entry_skills import EntrySkills
from native_player_combat_transfer import Prepared, TransferRejected, Transfers, UncommittedStoreError
from native_purchase_store import PurchaseError, PurchaseStore
from native_raid_team import Registry
from role_appearance_store import store_path

WINNER_ACTOR = 0x1000000000073
LOSER_ACTOR = WINNER_ACTOR + 1
CRASH_EXIT_CODE = 73


@contextmanager
def duel_recovery_fixture(root, *, elapsed_seconds=30, manor_event=None, save_paths=None, persist_initial=True):
    """root 由调用方的 TemporaryDirectory 提供；退出时仅释放测试 socket。"""
    root = Path(root)
    registry = Registry()
    transfers = Transfers(registry)
    profile = dict(load_profiles()[0], _ratings=dict(gongli=1, zhanli=1))
    trace = []
    if save_paths is None:
        save_paths = tuple(store_path(root, actor) for actor in (WINNER_ACTOR, LOSER_ACTOR))
    with ExitStack() as resources:
        def bind_owner(actor, name, path):
            connection, client = socket.socketpair()
            resources.callback(connection.close)
            resources.callback(client.close)
            store = PurchaseStore(path, actor, {},
                                  wall_clock=lambda: 1000., mono_clock=lambda: 100.)
            if persist_initial:
                store._commit(deepcopy(store.state))
            own_profile = deepcopy(profile)
            scope = (actor, 10001, 'duel-recovery-fixture', 0)
            entry = EntrySkills(actor, own_profile)
            entry.scope, entry.state = scope, {}
            member = dict(actor=actor, name=name, career=0, level=1, map_id=scope[1],
                          instance=scope[3], x=100, y=100, hp=100, max_hp=100,
                          mp=100, max_mp=100, gongli=1, zhanli=1)
            nonce = 'duel-recovery-' + str(actor)
            lease = registry.register(actor, nonce, connection, member,
                                      scene=scope[2], ready=True)
            coordinator = NS(connection=connection, session_nonce=nonce,
                             role=dict(actor_id=actor), profile=own_profile,
                             team=NS(registry=registry, lease=lease),
                             active=[NS(entry_skills=entry)])
            host = NS(c=coordinator, store=store)

            def prepare_target(request):
                trace.append(('target_prepare', actor, request.token))
                plan = ({'duel_defeat': True, 'duel_elapsed_seconds': elapsed_seconds}
                        if manor_event is None else {'killed': True, 'manor_achievement_event': manor_event})
                return Prepared(
                    deepcopy(store.state), lambda: None,
                    lambda: trace.append(('target_install', actor, request.token)),
                    {'plan': plan}, changes={})

            def prepare_source(request, ack):
                trace.append(('source_prepare', actor, request.token))
                return Prepared(
                    None, lambda: owner.validate_ack(request, ack),
                    lambda: trace.append(('source_install', actor, request.token)),
                    {}, changes={})

            owner = transfers.bind(
                lease, host, entry,
                snapshot=lambda: dict(scope=scope, state=deepcopy(entry.state)),
                validate_request=lambda request: None,
                prepare_target=prepare_target, prepare_source=prepare_source)
            return NS(actor=actor, store=store, entry=entry, owner=owner, lease=lease,
                      coordinator=coordinator, connection=connection, client=client)

        source = bind_owner(WINNER_ACTOR, '恢复胜方', save_paths[0])
        target = bind_owner(LOSER_ACTOR, '恢复受方', save_paths[1])
        # 禁止在资源清理中调用 Owner.close()：那会补存胜利，掩盖退出窗口。
        yield NS(root=root, registry=registry, transfers=transfers,
                 source=source, target=target, trace=trace)


def crash_after_target_commit(root):
    """真实受方完成保存和 ACK 后直接退出，源方从未 poll/close。"""
    with duel_recovery_fixture(root) as duel:
        token = duel.source.owner.submit(
            'duel-recovery-lethal', duel.target.lease, {},
            deadline=duel.registry.clock() + 60)
        duel.target.owner.poll()
        job = duel.transfers.jobs[token]
        assert job.target_committed and job.status == 'acknowledged', job.status
        assert job.ack.accepted and duel.source.owner.active == token
        assert [stage for stage, _, _ in duel.trace] == ['target_prepare', 'target_install']
        print(json.dumps(dict(stage='target_committed_before_source_poll',
                              pid=os.getpid(), request=token,
                              winner=WINNER_ACTOR, loser=LOSER_ACTOR)), flush=True)
        os._exit(CRASH_EXIT_CODE)


def crash_after_replace(root, stage):
    """实际文件替换成功后退出；不读取或伪造 journal 的内部字段。"""
    with duel_recovery_fixture(root) as duel:
        token = duel.source.owner.submit(
            'duel-recovery-lethal', duel.target.lease, {},
            deadline=duel.registry.clock() + 60)
        if stage in ('winner_save', 'winner_outbox'):
            duel.target.owner.poll()
            assert duel.transfers.jobs[token].ack.accepted
        boundary = {
            'target_journal': duel.root / JOURNAL_FILE,
            'target_save': duel.target.store.path,
            'winner_save': duel.source.store.path,
            'winner_outbox': duel.root / OUTBOX_FILE,
        }[stage]
        replace = purchases._replace_purchase_bytes

        def replace_then_exit(path, data):
            replace(path, data)
            if Path(path) == boundary:
                assert (duel.root / JOURNAL_FILE).is_file()
                print(json.dumps(dict(stage=stage, pid=os.getpid(), request=token)),
                      flush=True)
                os._exit(CRASH_EXIT_CODE)

        with patch.object(purchases, '_replace_purchase_bytes', side_effect=replace_then_exit):
            if stage in ('target_journal', 'target_save'):
                duel.target.owner.poll()
            else:
                duel.source.owner.poll()
        raise AssertionError('未到达真实切磋文件替换退出点：' + stage)


def run_fixture_process(root, body, *, timeout=30):
    """在独立 -B 解释器执行阶段脚本；退出码与 stdout/stderr 均交给断言检查。"""
    preamble = (
        'from pathlib import Path\n'
        'import os, sys\n'
        'from static.test_achievement_duel_recovery import '
        'duel_recovery_fixture, crash_after_target_commit, crash_after_replace, '
        'WINNER_ACTOR, LOSER_ACTOR\n'
        'root = Path(sys.argv[1])\n'
    )
    return subprocess.run(
        [sys.executable, '-B', '-c', preamble + body, str(Path(root).resolve())],
        cwd=CORE, env=dict(os.environ, PYTHONIOENCODING='utf-8',
                           PYTHONDONTWRITEBYTECODE='1'),
        capture_output=True, text=True, encoding='utf-8', timeout=timeout, check=False)


class AchievementDuelRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-duel-recovery-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_manor_victory_ack_restores_the_winners_exact_condition_once(self):
        for event, requirement in ((200251, '1764'), (200261, '1765')):
            with self.subTest(event=event), TemporaryDirectory(dir=self.root) as folder:
                with duel_recovery_fixture(folder, manor_event=event) as fight:
                    token = fight.source.owner.submit(
                        'manor-lethal', fight.target.lease, {}, deadline=fight.registry.clock() + 60)
                    fight.target.owner.poll()
                    job = fight.transfers.jobs[token]
                    self.assertTrue(job.target_committed)
                    self.assertTrue(job.ack.accepted)
                    self.assertTrue(has_pending(fight.root, fight.source.actor, fight.source.store.path.name))
                    self.assertNotIn(requirement, fight.target.store.state.achievements.get('counters', {}))
                    self.assertNotIn('7', fight.target.store.state.achievements.get('counters', {}))

                    fight.source.owner.poll()
                    winner = PurchaseStore(fight.source.store.path, fight.source.actor, {})
                    counters = winner.state.achievements['counters']
                    self.assertEqual(counters.get(requirement), 1)
                    self.assertNotIn('8', counters)
                    self.assertFalse(has_pending(fight.root, winner.actor, winner.path.name))
                    saved = winner.path.read_bytes()
                    fight.source.owner.poll()
                    self.assertEqual(winner.path.read_bytes(), saved)

    def assert_crashed(self, body, stage):
        result = run_fixture_process(self.root, body)
        self.assertEqual(result.returncode, CRASH_EXIT_CODE,
                         (result.stdout, result.stderr))
        marker = json.loads(result.stdout)
        self.assertEqual(marker['stage'], stage)
        self.assertNotEqual(marker['pid'], os.getpid())
        self.assertRegex(marker['request'], r'^[0-9a-f]{32}$')
        return marker

    def assert_cold_recovery_once(self):
        body = (
            'import json\n'
            'from copy import deepcopy\n'
            'from native_purchase_store import PurchaseStore\n'
            'from role_appearance_store import store_path\n'
            'from achievement_duel_store import has_pending, JOURNAL_FILE\n'
            'winner = PurchaseStore(store_path(root, WINNER_ACTOR), WINNER_ACTOR, {},\n'
            '                       wall_clock=lambda: 1000., mono_clock=lambda: 100.)\n'
            'winner.recover_duel_victories()\n'
            'loser = PurchaseStore(store_path(root, LOSER_ACTOR), LOSER_ACTOR, {},\n'
            '                      wall_clock=lambda: 1000., mono_clock=lambda: 100.)\n'
            'loser.recover_duel_victories()\n'
            'before = (winner.path.read_bytes(), loser.path.read_bytes())\n'
            'winner._commit(deepcopy(winner.state))\n'
            'loser._commit(deepcopy(loser.state))\n'
            'assert before == (winner.path.read_bytes(), loser.path.read_bytes())\n'
            'assert winner.state.receipts == loser.state.receipts == {}\n'
            'print(json.dumps(dict(pid=os.getpid(),\n'
            '    winner=winner.state.achievements["counters"],\n'
            '    loser=loser.state.achievements["counters"],\n'
            '    pending=has_pending(root, WINNER_ACTOR),\n'
            '    journal=(root / JOURNAL_FILE).exists())))\n'
        )
        previous = None
        for _ in range(2):
            result = run_fixture_process(self.root, body)
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            state = json.loads(result.stdout)
            self.assertNotEqual(state['pid'], os.getpid())
            self.assertEqual(state['winner'], {'8': 1, '5': 1, '6': 0, '254': 30})
            self.assertEqual(state['loser'], {'253': 1, '6': 1, '5': 0, '254': 30})
            self.assertFalse(state['pending'])
            self.assertFalse(state['journal'])
            saved = tuple(store_path(self.root, actor).read_bytes()
                          for actor in (WINNER_ACTOR, LOSER_ACTOR))
            if previous is not None:
                self.assertEqual(saved, previous)
            previous = saved

    def test_target_commits_then_process_exits_before_source_poll(self):
        self.assert_crashed('crash_after_target_commit(root)',
                            'target_committed_before_source_poll')
        self.assertTrue((self.root / OUTBOX_FILE).is_file())
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.assert_cold_recovery_once()

    def test_process_exits_after_target_journal_is_durable(self):
        self.assert_crashed('crash_after_replace(root, "target_journal")', 'target_journal')
        self.assertTrue((self.root / JOURNAL_FILE).is_file())
        self.assert_cold_recovery_once()

    def test_process_exits_after_target_save_before_outbox_replace(self):
        self.assert_crashed('crash_after_replace(root, "target_save")', 'target_save')
        self.assertTrue((self.root / JOURNAL_FILE).is_file())
        self.assert_cold_recovery_once()

    def test_process_exits_after_winner_save_before_outbox_replace(self):
        self.assert_crashed('crash_after_replace(root, "winner_save")', 'winner_save')
        self.assertTrue((self.root / JOURNAL_FILE).is_file())
        self.assert_cold_recovery_once()

    def test_process_exits_after_winner_outbox_replace_before_journal_unlink(self):
        self.assert_crashed('crash_after_replace(root, "winner_outbox")', 'winner_outbox')
        self.assertTrue((self.root / JOURNAL_FILE).is_file())
        self.assert_cold_recovery_once()

    def test_journal_write_failure_has_no_target_commit_or_ack_then_retry_is_once(self):
        with duel_recovery_fixture(self.root) as duel:
            before_states = deepcopy((duel.source.store.state, duel.target.store.state))
            before_bytes = (duel.source.store.path.read_bytes(),
                            duel.target.store.path.read_bytes())
            token = duel.source.owner.submit(
                'duel-journal-write-failure', duel.target.lease, {},
                deadline=duel.registry.clock() + 60)
            writes = []
            replace = purchases._replace_purchase_bytes

            def fail_journal(path, data):
                writes.append(Path(path))
                if Path(path) == self.root / JOURNAL_FILE:
                    raise OSError('fixture duel journal write failure')
                return replace(path, data)

            with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_journal):
                with self.assertRaisesRegex(UncommittedStoreError, 'duel journal write failure'):
                    duel.target.owner.poll()
            job = duel.transfers.jobs[token]
            self.assertEqual(writes, [self.root / JOURNAL_FILE])
            self.assertFalse(job.target_committed)
            self.assertIsNone(job.ack)
            self.assertEqual(job.status, 'pending')
            self.assertTrue(job.target_finished.is_set())
            self.assertEqual(duel.source.owner.active, token)
            self.assertEqual(tuple(duel.source.owner.outbox), ())
            self.assertEqual(tuple(duel.target.owner.outbox), ())
            self.assertEqual((duel.source.store.state, duel.target.store.state), before_states)
            self.assertEqual((duel.source.store.path.read_bytes(),
                              duel.target.store.path.read_bytes()), before_bytes)
            self.assertEqual([stage for stage, _, _ in duel.trace], ['target_prepare'])
            self.assertFalse((self.root / JOURNAL_FILE).exists())
            self.assertFalse((self.root / OUTBOX_FILE).exists())

            duel.target.owner.poll()
            self.assertTrue(job.target_committed and job.ack.accepted)
            duel.source.owner.poll()
            self.assertEqual(job.status, 'settled')
            self.assertEqual(duel.source.owner.pending_combat_victories, [])
        self.assert_cold_recovery_once()


    def assert_repeated_polls_are_once(self, duel):
        before = (duel.source.store.path.read_bytes(), duel.target.store.path.read_bytes())
        for _ in range(2):
            self.assertEqual(duel.source.owner.poll(), ())
            self.assertEqual(duel.target.owner.poll(), ())
        self.assertEqual((duel.source.store.path.read_bytes(),
                          duel.target.store.path.read_bytes()), before)
        self.assertEqual(duel.source.store.state.achievements['counters'],
                         {'8': 1, '5': 1, '6': 0, '254': 30})
        self.assertEqual(duel.target.store.state.achievements['counters'],
                         {'253': 1, '6': 1, '5': 0, '254': 30})
        self.assertEqual([stage for stage, _, _ in duel.trace],
                         ['target_prepare', 'target_install', 'source_prepare', 'source_install'])
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.assertFalse(has_pending(self.root, WINNER_ACTOR))

    def test_target_finish_write_failure_still_installs_exact_draft_and_ack(self):
        with duel_recovery_fixture(self.root) as duel:
            store, owner = duel.target.store, duel.target.owner
            before_state = store.state
            before_bytes = store.path.read_bytes()
            token = duel.source.owner.submit(
                'duel-target-finish-failure', duel.target.lease, {},
                deadline=duel.registry.clock() + 60)
            drafts, writes = [], []
            prepare, replace = owner.prepare_target, purchases._replace_purchase_bytes

            def capture_draft(request):
                draft = prepare(request)
                drafts.append(draft)
                return draft

            def fail_target_save(path, data):
                writes.append(Path(path))
                if Path(path) == store.path:
                    self.assertTrue((self.root / JOURNAL_FILE).is_file())
                    self.assertIs(store.state, drafts[0].store)
                    raise OSError('fixture target finish write failure')
                return replace(path, data)

            with patch.object(owner, 'prepare_target', side_effect=capture_draft), \
                 patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_target_save):
                self.assertEqual(owner.poll(), ())
            job = duel.transfers.jobs[token]
            self.assertEqual(writes, [self.root / JOURNAL_FILE, store.path])
            self.assertEqual(len(drafts), 1)
            self.assertIsNot(store.state, before_state)
            self.assertIs(store.state, drafts[0].store)
            self.assertTrue(job.target_committed and job.target_finished.is_set())
            self.assertEqual(job.status, 'acknowledged')
            self.assertTrue(job.ack.accepted)
            self.assertIsNone(job.ack.error)
            self.assertEqual(job.ack.value, drafts[0].value)
            self.assertEqual(job.ack.value['plan'],
                             {'duel_defeat': True, 'duel_elapsed_seconds': 30})
            self.assertIsNone(owner.fault)
            self.assertEqual(duel.source.owner.active, token)
            self.assertEqual([stage for stage, _, _ in duel.trace],
                             ['target_prepare', 'target_install'])
            self.assertEqual(store.path.read_bytes(), before_bytes)
            self.assertTrue((self.root / JOURNAL_FILE).is_file())
            self.assertFalse((self.root / OUTBOX_FILE).exists())
            expected = store._serialize(drafts[0].store)
            self.assertNotEqual(expected, before_bytes)

            # 公共读取入口必须先完成 journal，不能返回仍在磁盘上的旧受方存档。
            self.assertEqual(purchases.read_purchase_save(store.path), expected)
            self.assertEqual(store.path.read_bytes(), expected)
            self.assertEqual(store.persisted_sha256, purchases._save_digest(expected))
            self.assertFalse((self.root / JOURNAL_FILE).exists())
            self.assertTrue(has_pending(self.root, WINNER_ACTOR))
            self.assertIs(store.state, drafts[0].store)

            # 只读投影不能抢领在线胜方的事件，也不能让其原 Store 的摘要过期。
            winner = duel.source.store
            winner_state, winner_digest = winner.state, winner.persisted_sha256
            winner_bytes = winner.path.read_bytes()
            queued = (self.root / OUTBOX_FILE).read_bytes()
            projection = PurchaseStore(winner.path, WINNER_ACTOR, {},
                                       wall_clock=lambda: 1000., mono_clock=lambda: 100.)
            self.assertEqual(projection.state, winner_state)
            self.assertEqual(winner.path.read_bytes(), winner_bytes)
            self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), queued)
            self.assertIs(winner.state, winner_state)
            self.assertEqual(winner.persisted_sha256, winner_digest)
            winner.assert_current_save()
            self.assertTrue(has_pending(self.root, WINNER_ACTOR, winner.path.name))
            ack = job.ack
            duel.source.owner.poll()
            self.assertIs(job.ack, ack)
            self.assertEqual(job.status, 'settled')
            self.assert_repeated_polls_are_once(duel)
        self.assert_cold_recovery_once()

    def test_winner_finish_failure_is_committed_but_failed_begin_is_not_swallowed(self):
        with duel_recovery_fixture(self.root) as duel:
            token = duel.source.owner.submit(
                'duel-winner-finish-failure', duel.target.lease, {},
                deadline=duel.registry.clock() + 60)
            duel.target.owner.poll()
            job = duel.transfers.jobs[token]
            ack = job.ack
            self.assertTrue(job.target_committed and ack.accepted)
            store, owner = duel.source.store, duel.source.owner
            before_state, before_digest = store.state, store.persisted_sha256
            before_bytes = store.path.read_bytes()
            outbox_bytes = (self.root / OUTBOX_FILE).read_bytes()
            target_bytes = duel.target.store.path.read_bytes()
            proposed, writes = [], []
            commit, replace = store._commit, purchases._replace_purchase_bytes

            def capture_proposal(state, **kwargs):
                proposed.append(state)
                return commit(state, **kwargs)

            def fail_journal(path, data):
                writes.append(Path(path))
                if Path(path) == self.root / JOURNAL_FILE:
                    raise OSError('fixture winner begin write failure')
                return replace(path, data)

            def fail_winner_save(path, data):
                writes.append(Path(path))
                if Path(path) == store.path:
                    self.assertTrue((self.root / JOURNAL_FILE).is_file())
                    self.assertIs(store.state, proposed[-1])
                    raise OSError('fixture winner finish write failure')
                return replace(path, data)

            with patch.object(store, '_commit', side_effect=capture_proposal):
                with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_journal):
                    with self.assertRaisesRegex(UncommittedStoreError, 'winner begin write failure'):
                        owner.poll()
                self.assertEqual(writes, [self.root / JOURNAL_FILE])
                self.assertIs(store.state, before_state)
                self.assertEqual(store.persisted_sha256, before_digest)
                self.assertEqual(store.path.read_bytes(), before_bytes)
                self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), outbox_bytes)
                self.assertFalse((self.root / JOURNAL_FILE).exists())
                self.assertEqual(owner.pending_combat_victories, [30])
                self.assertFalse(owner.combat_achievement_updated)
                self.assertEqual(job.status, 'settled')
                self.assertIsNone(owner.active)
                self.assertIs(job.ack, ack)

                writes.clear()
                with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_winner_save):
                    self.assertEqual(owner.poll(), ())
            self.assertEqual(writes, [self.root / JOURNAL_FILE, store.path])
            self.assertEqual(len(proposed), 2)
            self.assertIs(store.state, proposed[1])
            self.assertIsNot(store.state, proposed[0])
            self.assertEqual(owner.pending_combat_victories, [])
            self.assertTrue(owner.combat_achievement_updated)
            self.assertIsNone(owner.fault)
            self.assertIs(job.ack, ack)
            self.assertTrue(job.target_committed and job.ack.accepted)
            self.assertEqual(job.status, 'settled')
            self.assertEqual([stage for stage, _, _ in duel.trace],
                             ['target_prepare', 'target_install', 'source_prepare', 'source_install'])
            self.assertEqual(store.path.read_bytes(), before_bytes)
            self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), outbox_bytes)
            self.assertTrue((self.root / JOURNAL_FILE).is_file())
            expected = store._serialize(proposed[1])
            self.assertNotEqual(expected, before_bytes)

            self.assertEqual(purchases.read_purchase_save(store.path), expected)
            self.assertEqual(store.path.read_bytes(), expected)
            self.assertEqual(store.persisted_sha256, purchases._save_digest(expected))
            self.assertEqual(duel.target.store.path.read_bytes(), target_bytes)
            self.assertFalse((self.root / JOURNAL_FILE).exists())
            self.assertFalse(has_pending(self.root, WINNER_ACTOR))
            self.assertIs(store.state, proposed[1])
            self.assert_repeated_polls_are_once(duel)
        self.assert_cold_recovery_once()

    def test_reserved_winner_filenames_are_rejected_before_durable_commit(self):
        names = (OUTBOX_FILE, JOURNAL_FILE, 'offline_roles.json', 'OFFLINE_ROLES.JSON',
                 'offline_family_leadership.pending.json', 'CON.mall.json',
                 'COM1.mall.json', 'LPT9.mall.json', 'COM¹.mall.json', 'LPT².mall.json',
                 'CONIN$', 'NUL .json', 'winner.mall.json.', 'winner.mall.json ',
                 '../winner.mall.json', 'sub\\winner.mall.json', 'winner.mall.json:stream')
        for name in names:
            with self.subTest(name=name), TemporaryDirectory(dir=self.root) as folder:
                root = Path(folder)
                store = PurchaseStore(store_path(root, LOSER_ACTOR), LOSER_ACTOR, {},
                                      wall_clock=lambda: 1000., mono_clock=lambda: 100.)
                store._commit(deepcopy(store.state))
                before_state, before_digest = store.state, store.persisted_sha256
                before_bytes = store.path.read_bytes()
                with self.assertRaises(PurchaseError):
                    store._commit(deepcopy(store.state),
                                  duel_victory=('a' * 32, WINNER_ACTOR, 30, name))
                self.assertIs(store.state, before_state)
                self.assertEqual(store.persisted_sha256, before_digest)
                self.assertEqual(store.path.read_bytes(), before_bytes)
                self.assertFalse((root / JOURNAL_FILE).exists())
                self.assertFalse((root / OUTBOX_FILE).exists())

    def test_real_bindings_reject_shared_filename_or_different_root_before_submit(self):
        cases = (('same_filename', 'shared.mall.json', 'shared.mall.json', '同一角色存档文件'),
                 ('same_casefold_filename', 'shared.mall.json', 'SHARED.mall.json', '同一角色存档文件'),
                 ('different_root', 'source/winner.mall.json', 'target/loser.mall.json', '同一存档目录'))
        for name, source_name, target_name, reason in cases:
            with self.subTest(name=name), TemporaryDirectory(dir=self.root) as folder:
                root = Path(folder)
                paths = (root / source_name, root / target_name)
                with duel_recovery_fixture(root, save_paths=paths, persist_initial=False) as duel:
                    source, target = duel.source.owner, duel.target.owner
                    self.assertEqual(source.binding.save_name, paths[0].name)
                    self.assertEqual(target.binding.save_name, paths[1].name)
                    self.assertEqual(source.binding.save_root,
                                     os.path.normcase(str(paths[0].parent.resolve())))
                    self.assertEqual(target.binding.save_root,
                                     os.path.normcase(str(paths[1].parent.resolve())))
                    with self.assertRaisesRegex(TransferRejected, reason):
                        source.preflight(duel.target.lease)
                    with self.assertRaisesRegex(TransferRejected, reason):
                        source.submit('duel-invalid-save-binding', duel.target.lease, {},
                                      deadline=duel.registry.clock() + 60)
                    self.assertEqual(duel.transfers.jobs, {})
                    self.assertEqual(duel.transfers.reserved, {})
                    self.assertFalse(any(duel.transfers.inbox.values()))
                    self.assertIsNone(source.active)
                    self.assertIsNone(target.active)
                    self.assertEqual(duel.trace, [])
                    self.assertEqual(list(root.iterdir()), [])

    def test_pending_victory_requires_original_filename_and_missing_save_is_rejected(self):
        with duel_recovery_fixture(self.root) as duel:
            sibling_path = self.root / 'same-actor-other.mall.json'
            sibling = PurchaseStore(sibling_path, WINNER_ACTOR, {},
                                    wall_clock=lambda: 1000., mono_clock=lambda: 100.)
            sibling._commit(deepcopy(sibling.state))
            token = duel.source.owner.submit(
                'duel-filename-bound-recovery', duel.target.lease, {},
                deadline=duel.registry.clock() + 60)
            duel.target.owner.poll()
            self.assertTrue(duel.transfers.jobs[token].ack.accepted)
            winner = duel.source.store
            before = {path: path.read_bytes() for path in
                      (winner.path, duel.target.store.path, sibling_path, self.root / OUTBOX_FILE)}
            projection = PurchaseStore(sibling_path, WINNER_ACTOR, {},
                                       wall_clock=lambda: 1000., mono_clock=lambda: 100.)
            projection.recover_duel_victories()
            self.assertEqual({path: path.read_bytes() for path in before}, before)
            self.assertEqual(projection.state, sibling.state)
            self.assertTrue(has_pending(self.root, WINNER_ACTOR, winner.path.name))
            self.assertFalse(has_pending(self.root, WINNER_ACTOR, sibling_path.name))
            winner.assert_current_save()

            winner.path.unlink()
            with self.assertRaisesRegex(PurchaseError, '角色存档缺失'):
                PurchaseStore(winner.path, WINNER_ACTOR, {})
            self.assertFalse(winner.path.exists())
            self.assertEqual((self.root / OUTBOX_FILE).read_bytes(),
                             before[self.root / OUTBOX_FILE])
            self.assertFalse((self.root / JOURNAL_FILE).exists())
            winner.path.write_bytes(before[winner.path])
            duel.source.owner.poll()
            self.assert_repeated_polls_are_once(duel)
        self.assert_cold_recovery_once()

    def test_journal_rejects_wrong_new_or_previous_role_identity_before_writing(self):
        self.assert_crashed('crash_after_replace(root, "target_journal")', 'target_journal')
        path = store_path(self.root, LOSER_ACTOR)
        winner_path = store_path(self.root, WINNER_ACTOR)
        original = {file: file.read_bytes() for file in
                    (path, winner_path, self.root / JOURNAL_FILE)}
        rows = json.loads(original[self.root / JOURNAL_FILE])
        cases = (('new_schema', {'schema': 'not-a-purchase-save'}, {}),
                 ('new_bool_actor', {'actor_id': True}, {}),
                 ('new_zero_actor', {'actor_id': 0}, {}),
                 ('new_other_actor', {'actor_id': WINNER_ACTOR}, {}),
                 ('previous_schema', {}, {'schema': 'not-a-purchase-save'}),
                 ('previous_other_actor', {}, {'actor_id': WINNER_ACTOR}))
        for name, changes, previous_changes in cases:
            with self.subTest(name=name):
                pending = deepcopy(rows)
                role = json.loads(b64decode(rows[0][3], validate=True))
                role.update(changes)
                data = json.dumps(role).encode('utf-8')
                pending[0][2:] = [purchases._save_digest(data),
                                   b64encode(data).decode('ascii')]
                previous = json.loads(original[path])
                previous.update(previous_changes)
                previous_data = json.dumps(previous).encode('utf-8')
                path.write_bytes(previous_data)
                pending[0][1] = purchases._save_digest(previous_data)
                (self.root / JOURNAL_FILE).write_text(json.dumps(pending), encoding='ascii')
                before = {file: file.read_bytes() for file in original}
                with self.assertRaises(PurchaseError):
                    recover(self.root)
                self.assertEqual({file: file.read_bytes() for file in before}, before)
                self.assertFalse((self.root / OUTBOX_FILE).exists())
        for file, data in original.items():
            file.write_bytes(data)
        self.assert_cold_recovery_once()


if __name__ == '__main__':
    unittest.main()
