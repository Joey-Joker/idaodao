from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from achievement_catalog import catalog
from achievement_progress import Conditions
from actor_activity_state import DAY
import family_manor as manor
import family_manor_battle as battle
import family_manor_raid as raid
from native_purchase_store import PurchaseStore
from native_social import NativeSocial
from role_appearance_store import store_path
from weekly_calendar_state import week_start


class ManorRaidAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.day = week_start(1800000000) + DAY
        self.now = self.day + raid.FIGHT_START + raid.ELITE_SECONDS + raid.SHORTAGE_SECONDS
        self.pair = [1001, 1002]
        self.key = str(raid.instance_id(self.day, 15))
        self.roles = {actor: dict(actor_id=actor, career=5, level=100) for actor in (101, 102, 103)}
        self.services = []
        for side, role in enumerate(self.roles.values(), 1):
            store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'], {},
                                  wall_clock=lambda: self.now)
            draft = deepcopy(store.state)
            if side <= 2:
                battle.record_entry(draft.social, battle.CombatSide(self.day, 15, tuple(self.pair), side, raid=True))
            store._commit(draft)
            self.services.append(NativeSocial(SimpleNamespace(store=store), role, lambda *a, **kw: None))
        self.match = dict(day=self.day, site=15, source=10, pair=self.pair.copy(), reserve=[0, 0],
                          names=['攻方', '守方'], honor=[0, 0], closed=self.now, winner=2,
                          short_since=[self.day + raid.FIGHT_START + raid.ELITE_SECONDS, 0],
                          ranking=[[101, 1, 0, 0, 0], [102, 2, 0, 0, 0]])

        def world(root, families, now):
            matches = {self.key: deepcopy(self.match)}
            raid.validate_matches(matches, manor.sites())
            return {'raids': matches}

        self.world = self.enterContext(patch('native_social.family_manor.world', side_effect=world))

    def assert_progress(self, store, expected):
        counters = store.state.achievements.get('counters', {})
        self.assertEqual(counters.get('1722', 0), expected)
        self.assertEqual((counters.get('1723', 0), counters.get('1724', 0)), (0, 0))
        conditions = Conditions(store.state, self.roles[store.actor])
        self.assertEqual(conditions.term(1722, 1), bool(expected))
        self.assertEqual(conditions.eligible(catalog()['definitions']['21223'], self.now), bool(expected))

    def test_arrival_waits_for_closed_matching_raid(self):
        closed_match = deepcopy(self.match)
        for social in self.services[:2]:
            store = social.mall.store
            self.assert_progress(store, 0)
            saved = store.path.read_bytes()
            for closed, pair in ((0, self.pair), (self.now, [1001, 1003])):
                with self.subTest(actor=store.actor, closed=closed, pair=pair):
                    self.match = dict(closed_match, closed=closed, pair=pair, winner=2 if closed else 0)
                    if not closed:
                        self.match.pop('ranking')
                        self.match.pop('short_since')
                    self.assertEqual(social.settle_manor_raid_rewards(self.now), [])
                    self.assert_progress(store, 0)
                    self.assertNotIn('rewarded', store.state.social['manor_combat'][self.key])
                    self.assertEqual(store.path.read_bytes(), saved)

    def test_world_close_failure_does_not_publish_participation(self):
        self.now = self.day + raid.FIGHT_END
        self.match.update(closed=0, winner=0)
        self.match.pop('ranking')
        social = self.services[0]
        store = social.mall.store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        with patch('native_social._world', return_value=({}, {})), \
                patch.object(social, '_settle_manor_bids', side_effect=OSError('raid close write')) as close:
            with self.assertRaisesRegex(OSError, 'raid close write'):
                social.settle_manor_raid_rewards(self.now)
        close.assert_called_once()
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assert_progress(store, 0)

    def test_failed_write_retry_cold_load_and_replay_count_participation_once(self):
        loser, winner, spectator = self.services
        store = loser.mall.store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('raid reward write')):
            with self.assertRaisesRegex(OSError, 'raid reward write'):
                loser.settle_manor_raid_rewards(self.now)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertNotIn('rewarded', store.state.social['manor_combat'][self.key])
        self.assert_progress(store, 0)
        self.assert_progress(PurchaseStore(store.path, store.actor, {}, wall_clock=lambda: self.now), 0)
        self.assert_progress(winner.mall.store, 0)

        for social in (loser, winner):
            store = social.mall.store
            renown = deepcopy(store.state.renown)
            self.assertEqual(social.settle_manor_raid_rewards(self.now), [(0, None, False)])
            self.assertTrue(store.state.social['manor_combat'][self.key]['rewarded'])
            self.assert_progress(store, 1)
            self.assertEqual(store.state.wallets, {})
            self.assertEqual(store.state.renown, renown)
            self.assertEqual(store.state.social['item_contributions'], {})
            cold = PurchaseStore(store.path, store.actor, {}, wall_clock=lambda: self.now)
            self.assertTrue(cold.state.social['manor_combat'][self.key]['rewarded'])
            self.assert_progress(cold, 1)
            saved = store.path.read_bytes()
            self.assertEqual(social.settle_manor_raid_rewards(self.now), [])
            reloaded = NativeSocial(SimpleNamespace(store=cold), social.role, social.emit)
            self.assertEqual(reloaded.settle_manor_raid_rewards(self.now), [])
            self.assert_progress(store, 1)
            self.assert_progress(cold, 1)
            self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(spectator.settle_manor_raid_rewards(self.now), [])
        self.assert_progress(spectator.mall.store, 0)

    def test_closed_raid_does_not_count_role_without_arrival(self):
        social = self.services[2]
        store = social.mall.store
        saved = store.path.read_bytes()
        self.assertEqual(social.settle_manor_raid_rewards(self.now), [])
        self.assert_progress(store, 0)
        self.assertEqual(store.state.social['manor_combat'], {})
        self.assertEqual(store.path.read_bytes(), saved)
        self.world.assert_not_called()


if __name__ == '__main__':
    unittest.main()
