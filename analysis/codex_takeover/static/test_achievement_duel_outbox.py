"""切磋与庄园持久事件的真实 Store 契约。所有存档均在独立临时目录。"""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from achievement_duel_store import JOURNAL_FILE, MAX_PENDING, OUTBOX_FILE
from achievement_progress import Conditions
from achievement_state import ensure, initial
import native_purchase_store as purchases
from native_purchase_store import PurchaseError, PurchaseStore
from progression_state import align_powers


class AchievementDuelOutboxTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-duel-outbox-')
        self.addCleanup(directory.cleanup)
        self.fixture = Path(directory.name)
        self.root = self.fixture / 'saves'
        self.root.mkdir()
        self.winner = PurchaseStore(self.root / '甲方任意名称.fixture', 0x1000000000073, {})
        self.loser = PurchaseStore(self.root / 'other-player-not-an-actor-id.data',
                                   0x1000000000074, {})
        self.event_serial = 0
        for store in (self.winner, self.loser):
            store.recover_duel_victories()
            store._commit(deepcopy(store.state))

    def lose(self, store, winner_actor, elapsed_seconds):
        self.event_serial += 1
        winner = next(player for player in (self.winner, self.loser)
                      if player.actor == winner_actor)
        store._commit(deepcopy(store.state), duel_victory=(
            f'{self.event_serial:032x}', winner_actor, elapsed_seconds, winner.path.name))

    def snapshot_files(self):
        return {path.relative_to(self.fixture).as_posix(): path.read_bytes()
                for path in self.fixture.rglob('*') if path.is_file()}

    def fail_outbox_replace(self):
        replace = purchases._replace_purchase_bytes

        def write(path, data):
            if path.name == OUTBOX_FILE:
                raise OSError('outbox 替换失败')
            replace(path, data)

        return patch.object(purchases, '_replace_purchase_bytes', side_effect=write)

    def make_version_248(self, store):
        proposed = deepcopy(store.state)
        progress = ensure(proposed)
        progress['completed']['201'] = 1700000000
        progress['counters'].update({'8': 7, '253': 2, '5': 2, '6': 0, '254': 50})
        progress['experience_receipts']['a' * 32 + '.' + 'b' * 64] = [201]
        progress['last_login_day'], progress['login_days'] = 20261125, 2
        store._commit(proposed)
        document = json.loads(store.path.read_bytes())
        document['version'] = 248
        store.path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n',
                              encoding='utf-8')
        return deepcopy(document['achievements'])

    def assert_duel(self, store, *, wins, losses, win_streak, loss_streak, best):
        counters = store.state.achievements.get('counters', {})
        self.assertEqual({key: counters.get(key, 0) for key in ('8', '253', '5', '6')},
                         {'8': wins, '253': losses, '5': win_streak, '6': loss_streak})
        if best is None:
            self.assertNotIn('254', counters)
        else:
            self.assertEqual(counters['254'], best)
        saved = json.loads(store.path.read_bytes())
        self.assertEqual(saved.get('achievements', {}), store.state.achievements)
        if store.state.achievements:
            self.assertEqual(store.state.achievements.keys(), initial().keys())

    def test_fixture_uses_real_stores_with_arbitrary_basenames(self):
        for store in (self.winner, self.loser):
            with self.subTest(path=store.path.name):
                self.assertIs(type(store), PurchaseStore)
                self.assertEqual(store.path.parent, self.root)
                self.assertEqual(json.loads(store.path.read_bytes())['actor_id'], store.actor)
                cold = PurchaseStore(store.path, store.actor, {})
                self.assertEqual(cold.state, store.state)
                self.assert_duel(cold, wins=0, losses=0, win_streak=0,
                                 loss_streak=0, best=None)

    def test_fixture_version_248_round_trips_existing_progress(self):
        expected = self.make_version_248(self.winner)
        self.assertEqual(json.loads(self.winner.path.read_bytes())['version'], 248)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(cold.state.achievements, expected)
        cold._commit(deepcopy(cold.state))
        self.assertEqual(PurchaseStore(cold.path, cold.actor, {}).state.achievements, expected)

    def test_loss_is_saved_and_explicit_recovery_consumes_queued_win(self):
        winner_bytes = self.winner.path.read_bytes()
        self.lose(self.loser, self.winner.actor, 30.001)
        self.assert_duel(self.loser, wins=0, losses=1, win_streak=0,
                         loss_streak=1, best=31)
        self.assertEqual(self.winner.path.read_bytes(), winner_bytes)
        self.winner = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.winner.recover_duel_victories()
        self.assert_duel(self.winner, wins=1, losses=0, win_streak=1,
                         loss_streak=0, best=31)
        self.assertNotIn('7', self.winner.state.achievements['counters'])

    def test_constructor_does_not_consume_or_expire_online_store(self):
        self.lose(self.loser, self.winner.actor, 26)
        before = self.snapshot_files()
        projection = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(projection.state, self.winner.state)
        self.assertEqual(projection.persisted_sha256, self.winner.persisted_sha256)
        self.assertEqual(self.snapshot_files(), before)
        self.assert_duel(projection, wins=0, losses=0, win_streak=0,
                         loss_streak=0, best=None)
        proposed = deepcopy(self.winner.state)
        proposed.wallets['silver'] = 1234
        self.winner._commit(proposed)
        self.assert_duel(self.winner, wins=1, losses=0, win_streak=1,
                         loss_streak=0, best=26)
        self.assertEqual(self.winner.state.wallets['silver'], 1234)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])

    def test_plain_commit_consumes_old_win_and_preserves_current_proposal(self):
        self.lose(self.loser, self.winner.actor, 42)
        proposed = deepcopy(self.winner.state)
        proposed.wallets['silver'] = 1234
        self.winner._commit(proposed)
        self.assert_duel(self.winner, wins=1, losses=0, win_streak=1,
                         loss_streak=0, best=42)
        self.assertEqual(self.winner.state.wallets['silver'], 1234)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(cold.state.wallets['silver'], 1234)
        self.assertEqual(cold.state.achievements, self.winner.state.achievements)

    def test_alignment_before_team_registration_leaves_pending_for_explicit_recovery(self):
        self.lose(self.loser, self.winner.actor, 26)
        projection = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertFalse(projection._duel_recovery_enabled)
        outbox = self.root / OUTBOX_FILE
        pending = outbox.read_bytes()
        saved = projection.path.read_bytes()
        achievements = deepcopy(projection.state.achievements)
        powers = projection.state.powers
        profile = {'powers': {0: powers[0][1] + 1, 1: powers[1][1]}, 'level': 1}
        mall = SimpleNamespace(store=projection, actor=projection.actor, _restore=lambda: None)
        self.assertTrue(align_powers(mall, profile, lambda *args, **kwargs: None))
        self.assertEqual(projection.state.powers[0][1], profile['powers'][0])
        self.assertNotEqual(projection.path.read_bytes(), saved)
        self.assertEqual(outbox.read_bytes(), pending)
        self.assertEqual(projection.state.achievements, achievements)
        self.assertFalse(projection._duel_recovery_enabled)
        self.assert_duel(projection, wins=0, losses=0, win_streak=0,
                         loss_streak=0, best=None)
        projection.recover_duel_victories()
        self.assertTrue(projection._duel_recovery_enabled)
        self.assert_duel(projection, wins=1, losses=0, win_streak=1,
                         loss_streak=0, best=26)
        self.assertEqual(json.loads(outbox.read_bytes()), [])

    def test_explicit_defeat_consumes_old_win_even_before_recovery_is_enabled(self):
        self.lose(self.loser, self.winner.actor, 33)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertFalse(cold._duel_recovery_enabled)
        self.lose(cold, self.loser.actor, 40)
        self.assert_duel(cold, wins=1, losses=1, win_streak=0, loss_streak=1, best=33)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [
            [f'{self.event_serial:032x}', self.loser.actor, 40, self.loser.path.name]])

    def test_pending_win_precedes_current_loss_then_next_win(self):
        self.lose(self.loser, self.winner.actor, 33)
        # 同一个仍在线的 Store 先领取旧胜利，再记录本次失败。
        self.lose(self.winner, self.loser.actor, 40)
        self.assert_duel(self.winner, wins=1, losses=1, win_streak=0,
                         loss_streak=1, best=33)
        self.lose(self.loser, self.winner.actor, 12.25)
        self.assert_duel(self.loser, wins=1, losses=2, win_streak=0,
                         loss_streak=1, best=13)
        self.winner._commit(deepcopy(self.winner.state))
        self.assert_duel(self.winner, wins=2, losses=1, win_streak=1,
                         loss_streak=0, best=13)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(cold.state.achievements, self.winner.state.achievements)

    def test_explicit_recovery_applies_every_pending_win_without_collapsing_by_actor(self):
        for elapsed in (60, 30.001, 29.9):
            self.lose(self.loser, self.winner.actor, elapsed)
        self.assert_duel(self.loser, wins=0, losses=3, win_streak=0,
                         loss_streak=3, best=30)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=3, losses=0, win_streak=3, loss_streak=0, best=30)

    def test_version_248_winner_consumes_pending_without_losing_old_fields(self):
        expected = self.make_version_248(self.winner)
        self.lose(self.loser, self.winner.actor, 30.001)
        self.assertEqual(json.loads(self.winner.path.read_bytes())['version'], 248)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(cold.state.achievements, expected)
        cold.recover_duel_victories()
        expected['counters'].update({'8': 8, '5': 3, '6': 0, '254': 31})
        self.assertEqual(cold.state.achievements, expected)
        self.assert_duel(cold, wins=8, losses=2, win_streak=3, loss_streak=0, best=31)
        self.assertEqual(PurchaseStore(cold.path, cold.actor, {}).state.achievements, expected)

    def test_version_248_loser_records_loss_and_queues_opponents_win(self):
        expected = self.make_version_248(self.loser)
        self.loser = PurchaseStore(self.loser.path, self.loser.actor, {})
        self.lose(self.loser, self.winner.actor, 20)
        expected['counters'].update({'253': 3, '5': 0, '6': 1, '254': 20})
        self.assertEqual(self.loser.state.achievements, expected)
        self.assert_duel(self.loser, wins=7, losses=3, win_streak=0, loss_streak=1, best=20)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, losses=0, win_streak=1, loss_streak=0, best=20)

    def test_completed_consumption_is_not_recounted_by_relogin_or_plain_commit(self):
        self.lose(self.loser, self.winner.actor, 25)
        outbox = self.root / OUTBOX_FILE
        self.assertEqual(json.loads(outbox.read_bytes()),
                         [[f'{self.event_serial:032x}', self.winner.actor, 25,
                           self.winner.path.name]])
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, losses=0, win_streak=1, loss_streak=0, best=25)
        self.assertEqual(json.loads(outbox.read_bytes()), [])
        expected = deepcopy(cold.state.achievements)
        self.assertEqual(expected['experience_receipts'], {})
        for attempt in range(3):
            with self.subTest(relogin=attempt):
                cold = PurchaseStore(cold.path, cold.actor, {})
                cold.recover_duel_victories()
                self.assertEqual(cold.state.achievements, expected)
                cold._commit(deepcopy(cold.state))
                self.assertEqual(cold.state.achievements, expected)
                self.assert_duel(cold, wins=1, losses=0, win_streak=1,
                                 loss_streak=0, best=25)
                self.assertEqual(json.loads(outbox.read_bytes()), [])
        # 旧条目消费完后，新 token 的胜利仍须正常入队、领取。
        self.lose(self.loser, cold.actor, 40)
        cold = PurchaseStore(cold.path, cold.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=2, losses=0, win_streak=2, loss_streak=0, best=25)
        again = PurchaseStore(cold.path, cold.actor, {})
        again.recover_duel_victories()
        self.assertEqual(again.state.achievements, cold.state.achievements)
        self.assertEqual(json.loads(outbox.read_bytes()), [])

    def test_manor_defeat_is_durable_at_the_journal_and_recovers_both_files(self):
        victory = ('a' * 32, self.winner.actor, 200251, self.winner.path.name)
        committed = self.loser.state
        proposed = deepcopy(committed)
        proposed.powers[0] = (0, committed.powers[0][1])
        before = self.snapshot_files()
        with patch.object(purchases, '_replace_purchase_bytes', side_effect=OSError('journal 写入失败')):
            with self.assertRaisesRegex(OSError, 'journal 写入失败'):
                self.loser._commit(proposed, manor_victory=victory)
        self.assertIs(self.loser.state, committed)
        self.assertEqual(self.snapshot_files(), before)

        with self.fail_outbox_replace():
            self.loser._commit(proposed, manor_victory=victory)
        outbox = self.root / OUTBOX_FILE
        journal = self.root / JOURNAL_FILE
        self.assertTrue(journal.is_file())
        self.assertFalse(outbox.exists())
        self.assertEqual(self.winner.path.read_bytes(), before[f'saves/{self.winner.path.name}'])

        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.assertEqual(cold.state.achievements, {})
        self.assertFalse(journal.exists())
        self.assertEqual(json.loads(outbox.read_bytes()), [[*victory, 'manor']])
        loser = PurchaseStore(self.loser.path, self.loser.actor, {})
        self.assertEqual(loser.state.powers[0], proposed.powers[0])
        self.assertEqual(loser.state.achievements, committed.achievements)
        cold.recover_duel_victories()
        self.assertEqual(cold.state.achievements['counters'], {'1764': 1})

    def test_manor_winner_must_have_qualified_store_and_exact_actor_and_filename(self):
        victory = ('a' * 32, self.winner.actor, 200261, self.winner.path.name)
        self.loser._commit(deepcopy(self.loser.state), manor_victory=victory)
        outbox = self.root / OUTBOX_FILE
        pending = outbox.read_bytes()
        with self.assertRaisesRegex(PurchaseError, 'Foreign actor save'):
            PurchaseStore(self.winner.path, self.loser.actor, {})
        self.loser.recover_duel_victories()
        other_file = PurchaseStore(self.root / 'alternate.fixture', self.winner.actor, {})
        other_file.recover_duel_victories()
        self.assertEqual(self.loser.state.achievements, {})
        self.assertEqual(other_file.state.achievements, {})
        self.assertEqual(outbox.read_bytes(), pending)

        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold._commit(deepcopy(cold.state))
        self.assertEqual(cold.state.achievements, {})
        self.assertEqual(outbox.read_bytes(), pending)
        cold.recover_duel_victories()
        self.assertEqual(cold.state.achievements['counters'], {'1765': 1})
        self.assertEqual(json.loads(outbox.read_bytes()), [])

    def test_manor_and_old_duel_events_survive_mixed_journal_and_consume_once(self):
        self.make_version_248(self.winner)
        self.lose(self.loser, self.winner.actor, 28)
        manor_rows = []
        for token, event in (('a' * 32, 200251), ('b' * 32, 200261)):
            victory = (token, self.winner.actor, event, self.winner.path.name)
            self.loser._commit(deepcopy(self.loser.state), manor_victory=victory)
            manor_rows.append([*victory, 'manor'])
        outbox = self.root / OUTBOX_FILE
        self.assertEqual(json.loads(outbox.read_bytes()), [
            [f'{1:032x}', self.winner.actor, 28, self.winner.path.name], *manor_rows])

        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        self.lose(cold, self.loser.actor, 35)
        self.assert_duel(cold, wins=8, losses=3, win_streak=0, loss_streak=1, best=28)
        pending_duel = [f'{2:032x}', self.loser.actor, 35, self.loser.path.name]
        self.assertEqual(json.loads(outbox.read_bytes()), [*manor_rows, pending_duel])
        self.assertNotIn('1764', cold.state.achievements['counters'])
        self.assertNotIn('1765', cold.state.achievements['counters'])

        expected = deepcopy(cold.state.achievements)
        expected['counters'].update({'1764': 1, '1765': 1})
        with self.fail_outbox_replace():
            cold.recover_duel_victories()
        self.assertTrue((self.root / JOURNAL_FILE).is_file())
        self.assertEqual(cold.state.achievements, expected)
        self.assertEqual(json.loads(outbox.read_bytes()), [*manor_rows, pending_duel])
        again = PurchaseStore(cold.path, cold.actor, {})
        again.recover_duel_victories()
        again._commit(deepcopy(again.state))
        self.assertEqual(again.state.achievements, expected)
        conditions = Conditions(again.state, {'actor_id': again.actor, 'career': 5, 'level': 100})
        for requirement in (1764, 1765):
            self.assertTrue(conditions.term(requirement, 1))
            self.assertFalse(conditions.term(requirement, 2))
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.assertEqual(json.loads(outbox.read_bytes()), [pending_duel])

    def test_manor_validates_scene_event_and_rejects_pending_token_reuse(self):
        token, winner, filename = 'a' * 32, self.winner.actor, self.winner.path.name
        before = self.snapshot_files()
        for event in (0, 200271, 200251.0, '200251'):
            with self.subTest(event=event), self.assertRaisesRegex(PurchaseError, '庄园结算事件错误'):
                self.loser._commit(deepcopy(self.loser.state), manor_victory=(token, winner, event, filename))
        self.assertEqual(self.snapshot_files(), before)

        self.loser._commit(deepcopy(self.loser.state), manor_victory=(token, winner, 200251, filename))
        queued = self.snapshot_files()
        for kwargs in ({'manor_victory': (token, winner, 200261, filename)},
                       {'duel_victory': (token, winner, 30, filename)}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(PurchaseError, '事件已提交'):
                self.loser._commit(deepcopy(self.loser.state), **kwargs)
        self.assertEqual(self.snapshot_files(), queued)

    def test_stale_online_store_cannot_overwrite_consumed_win_or_append_another(self):
        stale = self.winner
        proposed = deepcopy(stale.state)
        proposed.wallets['silver'] = 1234
        stale_state = deepcopy(stale.state)
        self.lose(self.loser, stale.actor, 25)
        cold = PurchaseStore(stale.path, stale.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, losses=0, win_streak=1, loss_streak=0, best=25)
        saved = cold.path.read_bytes()
        for kwargs in ({}, {'duel_victory': (
                'f' * 32, self.loser.actor, 10, self.loser.path.name)}):
            with self.subTest(duel_victory='duel_victory' in kwargs):
                with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                    stale._commit(deepcopy(proposed), **kwargs)
                self.assertEqual(stale.state, stale_state)
                self.assertEqual(cold.path.read_bytes(), saved)
                self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        opponent = PurchaseStore(self.loser.path, self.loser.actor, {})
        self.assert_duel(opponent, wins=0, losses=1, win_streak=0, loss_streak=1, best=25)
        cold._commit(deepcopy(cold.state))
        self.assertEqual(PurchaseStore(cold.path, cold.actor, {}).state.achievements,
                         cold.state.achievements)

    def test_unrelated_actor_does_not_take_pending_win(self):
        self.lose(self.loser, self.winner.actor, 27)
        third = PurchaseStore(self.root / '第三人.任意后缀', 0x1000000000075, {})
        third._commit(deepcopy(third.state))
        third = PurchaseStore(third.path, third.actor, {})
        third.recover_duel_victories()
        self.assert_duel(third, wins=0, losses=0, win_streak=0, loss_streak=0, best=None)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, losses=0, win_streak=1, loss_streak=0, best=27)

    def test_same_actor_in_another_save_root_does_not_take_pending_win(self):
        self.lose(self.loser, self.winner.actor, 28)
        with TemporaryDirectory(prefix='achievement-duel-outbox-other-') as folder:
            other = PurchaseStore(Path(folder) / self.winner.path.name, self.winner.actor, {})
            other._commit(deepcopy(other.state))
            other = PurchaseStore(other.path, other.actor, {})
            other.recover_duel_victories()
            self.assert_duel(other, wins=0, losses=0, win_streak=0, loss_streak=0, best=None)
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        cold.recover_duel_victories()
        self.assert_duel(cold, wins=1, losses=0, win_streak=1, loss_streak=0, best=28)

    def test_full_outbox_rejects_loss_without_changing_files_or_state(self):
        rows = [[f'{index:032x}', self.winner.actor, 30, self.winner.path.name]
                for index in range(1, MAX_PENDING + 1)]
        (self.root / OUTBOX_FILE).write_bytes(
            json.dumps(rows, separators=(',', ':')).encode('ascii'))
        before = self.snapshot_files()
        state = deepcopy(self.loser.state)
        proposed = deepcopy(state)
        proposed.wallets['silver'] = 1234
        original_proposal = deepcopy(proposed)
        with self.assertRaisesRegex(PurchaseError, '待领取事件已满'):
            self.loser._commit(proposed, duel_victory=(
                f'{MAX_PENDING + 1:032x}', self.winner.actor, 20, self.winner.path.name))
        self.assertEqual(self.loser.state, state)
        self.assertEqual(proposed, original_proposal)
        self.assertEqual(self.snapshot_files(), before)

    def test_corrupt_outbox_is_rejected_without_writing_other_files(self):
        valid = ['a' * 32, self.winner.actor, 30, self.winner.path.name]
        cases = {
            'invalid-json': b'[',
            'wrong-container': b'{}',
            'duplicate-token': json.dumps([valid, valid]).encode('ascii'),
            'invalid-elapsed': json.dumps([valid[:2] + [0, valid[3]]]).encode('ascii'),
            'invalid-manor-event': json.dumps([[*valid, 'manor']]).encode('ascii'),
            'unknown-event-kind': json.dumps([[*valid, 'unknown']]).encode('ascii'),
        }
        winner_state, loser_state = deepcopy(self.winner.state), deepcopy(self.loser.state)
        for label, raw in cases.items():
            (self.root / OUTBOX_FILE).write_bytes(raw)
            before = self.snapshot_files()
            operations = (
                ('recover', self.winner.recover_duel_victories),
                ('commit', lambda: self.lose(self.loser, self.winner.actor, 20)),
            )
            for operation, invoke in operations:
                with self.subTest(case=label, operation=operation):
                    with self.assertRaises(ValueError):
                        invoke()
                    self.assertEqual(self.snapshot_files(), before)
                    self.assertEqual(self.winner.state, winner_state)
                    self.assertEqual(self.loser.state, loser_state)

    def test_invalid_journal_paths_are_rejected_before_any_file_write(self):
        (self.fixture / 'outside.fixture').write_bytes(b'outside sentinel')
        (self.root / 'unrelated.fixture').write_bytes(b'unrelated sentinel')
        outbox = self.root / OUTBOX_FILE
        outbox.write_bytes(b'[]')
        proposed = deepcopy(self.winner.state)
        proposed.wallets['silver'] = 1234
        payloads = (self.winner._serialize(proposed), json.dumps([
            ['a' * 32, self.winner.actor, 30, self.winner.path.name]
        ]).encode('ascii'))
        rows = [[path.name, sha256(path.read_bytes()).hexdigest(),
                 sha256(data).hexdigest(), b64encode(data).decode('ascii')]
                for path, data in zip((self.winner.path, outbox), payloads)]
        cases = [(0, name) for name in (
            '../outside.fixture', 'nested/save.fixture', r'nested\save.fixture',
            'C:save.fixture', '.', '..', JOURNAL_FILE, OUTBOX_FILE)]
        cases.append((1, 'unrelated.fixture'))
        state = deepcopy(self.winner.state)
        for row_index, filename in cases:
            damaged = deepcopy(rows)
            damaged[row_index][0] = filename
            (self.root / JOURNAL_FILE).write_bytes(json.dumps(damaged).encode('ascii'))
            before = self.snapshot_files()
            operations = (
                ('constructor', lambda: PurchaseStore(self.winner.path, self.winner.actor, {})),
                ('recover', self.winner.recover_duel_victories),
                ('commit', lambda: self.winner._commit(deepcopy(state))),
            )
            for operation, invoke in operations:
                with self.subTest(target=row_index, filename=filename, operation=operation):
                    with self.assertRaisesRegex(PurchaseError, '事务(记录|路径)错误'):
                        invoke()
                    self.assertEqual(self.snapshot_files(), before)
                    self.assertEqual(self.winner.state, state)


if __name__ == '__main__':
    unittest.main()
