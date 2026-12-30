"""掠夺战旧档的参与次数与庄园击杀恢复回归。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static')]

from achievement_catalog import catalog
from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE
from achievement_progress import Conditions
from achievement_state import ensure
from actor_activity_state import DAY
import family_manor_battle as battle
import family_manor_raid as raid
from native_inventory_store import save_state as save_inventory
from native_purchase_store import PurchaseStore
from native_role_store import load_roles, save_roles
from native_social import NativeSocial
from role_appearance_store import store_path
from weekly_calendar_state import week_start
import test_achievement_manor_raid_progress as raid_tests


class ManorRaidRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.case = raid_tests.ManorRaidAchievementProgressTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def legacy(self, social, *, counter=None):
        store = social.mall.store
        draft = deepcopy(store.state)
        counters = draft.achievements.get('counters', {})
        counters.pop('1722', None)
        if counter is not None:
            counters['1722'] = counter
        with patch('achievement_events.record_changes'):
            store._commit(draft)
        return PurchaseStore(store.path, store.actor, {}, wall_clock=lambda: self.case.now)

    def value(self, store):
        return Conditions(store.state, self.case.roles[store.actor]).value(
            catalog()['requirements']['1722'])

    def test_real_settlements_restore_both_sides_and_projection_is_readonly(self):
        for social in self.case.services[:2]:
            social.settle_manor_raid_rewards(self.case.now)
            cold = self.legacy(social)
            before, saved = deepcopy(cold.state), cold.path.read_bytes()
            self.assertEqual(self.value(cold), 1)
            self.assertEqual(self.value(cold), 1)
            self.assertEqual(cold.state, before)
            self.assertEqual(cold.path.read_bytes(), saved)
            self.assertTrue(Conditions(cold.state, social.role).eligible(
                catalog()['definitions']['21223'], self.case.now))

    def test_arrival_without_settlement_and_other_role_do_not_restore(self):
        for social in self.case.services:
            self.assertEqual(self.value(self.legacy(social)), 0)

    def test_higher_counter_survives_and_receipt_is_not_added_twice(self):
        social = self.case.services[0]
        social.settle_manor_raid_rewards(self.case.now)
        for counter, expected in ((0, 1), (1, 1), (7, 7)):
            with self.subTest(counter=counter):
                cold = self.legacy(social, counter=counter)
                self.assertEqual(self.value(cold), expected)

    def test_reentry_preserves_settlement_and_does_not_add_a_participation(self):
        import family_manor_battle as battle
        social = self.case.services[0]
        social.settle_manor_raid_rewards(self.case.now)
        draft = deepcopy(social.mall.store.state)
        battle.record_entry(draft.social, battle.CombatSide(
            self.case.day, 15, tuple(self.case.pair), 1, raid=True))
        social.mall.store._commit(draft)
        cold = self.legacy(social)
        self.assertTrue(cold.state.social['manor_combat'][self.case.key]['rewarded'])
        self.assertEqual(self.value(cold), 1)

    def test_entry_at_capacity_preserves_the_evicted_old_settlement(self):
        import family_manor_battle as battle

        social = self.case.services[0]
        social.settle_manor_raid_rewards(self.case.now)
        legacy = self.legacy(social)
        self.assertEqual(self.value(legacy), 1)
        draft = deepcopy(legacy.state)
        for week in range(1, 32):
            battle.record_entry(draft.social, battle.CombatSide(
                self.case.day + week * 7 * DAY, 15, tuple(self.case.pair), 1, raid=True))
        with patch('achievement_events.record_changes'):
            legacy._commit(draft)
        self.assertIn(self.case.key, legacy.state.social['manor_combat'])
        self.assertNotIn('1722', legacy.state.achievements['counters'])

        draft = deepcopy(legacy.state)
        battle.record_entry(draft.social, battle.CombatSide(
            self.case.day + 32 * 7 * DAY, 15, tuple(self.case.pair), 1, raid=True))
        legacy._commit(draft)
        cold = PurchaseStore(legacy.path, legacy.actor, {}, wall_clock=lambda: self.case.now)
        self.assertNotIn(self.case.key, cold.state.social['manor_combat'])
        self.assertEqual(self.value(cold), 1)
        self.assertEqual(cold.state.achievements['counters']['1722'], 1)


class ManorKillRecoveryTests(unittest.TestCase):
    winner, defender, other_defender, ally, unregistered = 101, 102, 103, 104, 105
    pair = (1001, 1002)

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='achievement-manor-kills-'))
        self.root = Path(directory).resolve()
        self.day = week_start(1800000000) + DAY
        self.fight_start = {True: self.day + raid.FIGHT_START,
                            False: self.day + DAY + battle.FIGHT_START}
        self.now = self.fight_start[False] + 600
        self.sides = {self.winner: 1, self.ally: 1, self.defender: 2,
                      self.other_defender: 2, self.unregistered: 2}
        self.outbox = self.root / OUTBOX_FILE
        roles_path = self.root / 'offline_roles.json'
        save_roles(roles_path, [dict(actor_id=actor, name='Manor' + str(actor), model=bytes(264).hex(),
                                     career=5, level=100, map_id=10001, map_x=269200, map_y=362800,
                                     create_time=self.day - 3 * DAY)
                                for actor in self.sides if actor != self.unregistered])
        self.roles = {role['actor_id']: role for role in load_roles(roles_path)}
        for actor, side in self.sides.items():
            store = self.store(actor)
            draft = deepcopy(store.state)
            draft.social.update(alliance_id=(5, 6)[side - 1], alliance_joined_at=self.day - 2 * DAY,
                                family_id=self.pair[side - 1], joined_at=self.day - DAY)
            store._commit(draft)

    def store(self, actor):
        return PurchaseStore(store_path(self.root, actor), actor, {}, wall_clock=lambda: self.now)

    def service(self, actor):
        return NativeSocial(SimpleNamespace(store=self.store(actor)), self.roles[actor], lambda *a, **kw: None)

    def defeat(self, victim, killer, *, is_raid, queued=None):
        store = self.store(victim)
        draft = deepcopy(store.state)
        side = battle.CombatSide(self.day, 15, self.pair, self.sides[victim], raid=is_raid)
        row = battle.record_entry(draft.social, side)
        stamp = self.fight_start[is_raid] + 60 * (len(row.get('losses', ())) + 1)
        self.assertTrue(side.open_at(stamp))
        if killer is not None:
            self.assertNotEqual(self.sides[killer], side.side)
        battle.record_defeat(draft.social, side, stamp, killer)
        if queued is None:
            store._commit(draft)
        else:
            token = f'{queued:032x}'
            event = battle.KILL_ACHIEVEMENT_EVENTS[is_raid]
            winner_save = store_path(self.root, killer).name
            store._commit(draft, manor_victory=(token, killer, event, winner_save))
            return token

    def counters(self, actor):
        counts = self.store(actor).state.achievements.get('counters', {})
        return counts.get('1764', 0), counts.get('1765', 0)

    def test_recovers_both_types_from_registered_victims_for_the_current_killer(self):
        self.defeat(self.defender, self.winner, is_raid=True)
        self.defeat(self.other_defender, self.winner, is_raid=True)
        self.defeat(self.defender, self.winner, is_raid=False)
        self.defeat(self.defender, self.ally, is_raid=False)
        self.defeat(self.other_defender, None, is_raid=True)
        self.defeat(self.unregistered, self.winner, is_raid=False)
        self.defeat(self.winner, self.defender, is_raid=False)
        other_paths = [store_path(self.root, actor) for actor in self.sides if actor != self.winner]
        unchanged = {path: path.read_bytes() for path in other_paths}
        self.assertEqual(self.counters(self.winner), (0, 0))

        self.service(self.winner).recover_combat_achievements()

        self.assertEqual(self.counters(self.winner), (2, 1))
        self.assertEqual({path: path.read_bytes() for path in unchanged}, unchanged)
        self.service(self.ally).recover_combat_achievements()
        self.assertEqual(self.counters(self.ally), (0, 1))
        self.assertEqual(self.counters(self.winner), (2, 1))

    def test_consumes_pending_before_applying_the_legacy_lower_bound(self):
        winner = self.store(self.winner)
        draft = deepcopy(winner.state)
        ensure(draft)['counters']['1765'] = 4
        winner._commit(draft)
        self.defeat(self.other_defender, self.winner, is_raid=True)
        raid_token = self.defeat(self.defender, self.winner, is_raid=True, queued=1)
        battle_token = self.defeat(self.defender, self.winner, is_raid=False, queued=2)
        other_token = self.defeat(self.defender, self.ally, is_raid=True, queued=3)
        queued = json.loads(self.outbox.read_bytes())
        self.assertEqual([row[0] for row in queued], [raid_token, battle_token, other_token])
        self.assertEqual(self.counters(self.winner), (0, 4))

        service = self.service(self.winner)
        service.recover_combat_achievements()

        self.assertEqual(self.counters(self.winner), (2, 5))
        self.assertEqual(self.counters(self.ally), (0, 0))
        self.assertEqual(json.loads(self.outbox.read_bytes()), queued[2:])
        winner_path = service.mall.store.path
        saved = winner_path.read_bytes(), self.outbox.read_bytes()
        self.service(self.winner).recover_combat_achievements()
        self.assertEqual((winner_path.read_bytes(), self.outbox.read_bytes()), saved)

    def test_failed_recovery_write_keeps_the_old_counts_and_queue_for_retry(self):
        winner = self.store(self.winner)
        draft = deepcopy(winner.state)
        ensure(draft)['counters']['1765'] = 7
        winner._commit(draft)
        self.defeat(self.defender, self.winner, is_raid=False)
        self.defeat(self.other_defender, self.winner, is_raid=True)
        self.defeat(self.defender, self.winner, is_raid=True, queued=1)
        service = self.service(self.winner)
        before = deepcopy(service.mall.store.state), winner.path.read_bytes(), self.outbox.read_bytes()

        with patch('native_inventory_store.atomic_replace', side_effect=OSError('manor recovery write')) as write:
            with self.assertRaisesRegex(OSError, 'manor recovery write'):
                service.recover_combat_achievements()

        write.assert_called_once()
        self.assertEqual(write.call_args.args[1], self.root / JOURNAL_FILE)
        self.assertEqual((service.mall.store.state, winner.path.read_bytes(), self.outbox.read_bytes()), before)
        self.assertEqual(self.counters(self.winner), (0, 7))
        self.assertFalse((self.root / JOURNAL_FILE).exists())

        self.service(self.winner).recover_combat_achievements()
        self.assertEqual(self.counters(self.winner), (2, 7))
        self.assertEqual(json.loads(self.outbox.read_bytes()), [])
        saved = winner.path.read_bytes(), self.outbox.read_bytes()
        self.service(self.winner).recover_combat_achievements()
        self.assertEqual((winner.path.read_bytes(), self.outbox.read_bytes()), saved)

    def test_foreign_victim_file_does_not_block_valid_history_or_pending_win(self):
        self.defeat(self.defender, self.winner, is_raid=False, queued=1)
        self.defeat(self.other_defender, self.winner, is_raid=True)
        foreign = self.store(self.other_defender)
        misplaced = store_path(self.root, self.defender)
        original = foreign.path.read_bytes()
        misplaced.write_bytes(original)
        service = self.service(self.winner)
        service.emit = Mock()

        service.recover_combat_achievements()

        self.assertEqual(self.counters(self.winner), (1, 1))
        self.assertEqual(json.loads(self.outbox.read_bytes()), [])
        self.assertEqual(misplaced.read_bytes(), original)
        self.assertEqual(foreign.path.read_bytes(), original)
        service.emit.assert_called_once()
        self.assertEqual(service.emit.call_args.args, ('achievement_manor_history_source_rejected',))
        self.assertEqual(service.emit.call_args.kwargs['victim'], self.defender)
        self.assertIn('角色不符', service.emit.call_args.kwargs['reason'])

    def test_registered_legacy_inventory_checks_owner_and_supplies_no_kill_evidence(self):
        self.defeat(self.defender, self.winner, is_raid=True)
        path = store_path(self.root, self.other_defender)
        powers = {0: (280, 280), 1: (500, 500)}
        save_inventory(path, self.defender, [], powers, {}, wall_now=self.now)
        wrong_owner = path.read_bytes()
        service = self.service(self.winner)
        service.emit = Mock()
        service.recover_combat_achievements()
        self.assertEqual(self.counters(self.winner), (1, 0))
        self.assertEqual(path.read_bytes(), wrong_owner)
        service.emit.assert_called_once()
        self.assertEqual(service.emit.call_args.kwargs['victim'], self.other_defender)
        self.assertIn('Save belongs to another actor', service.emit.call_args.kwargs['reason'])

        save_inventory(path, self.other_defender, [], powers, {}, wall_now=self.now)
        legacy = path.read_bytes()
        saved = service.mall.store.path.read_bytes()
        service.emit.reset_mock()
        service.recover_combat_achievements()
        service.emit.assert_not_called()
        self.assertEqual(self.counters(self.winner), (1, 0))
        self.assertEqual(service.mall.store.path.read_bytes(), saved)
        self.assertEqual(path.read_bytes(), legacy)


if __name__ == '__main__':
    unittest.main()
