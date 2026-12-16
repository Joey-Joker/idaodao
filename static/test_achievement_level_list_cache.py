"""A cached second-session role list must re-read a recovered offline level."""
import json
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from achievement_catalog import event_requirements
from native_raid_team import Registry
import test_achievement_level_recovery_owner as recovery_owner
from test_career_session_integration import CANDIDATE
import test_mall_wardrobe_achievements as wardrobe_fixtures


class AchievementLevelListCacheTests(unittest.TestCase):
    def setUp(self):
        self.fixture = wardrobe_fixtures.WardrobeAchievementTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.candidate = CANDIDATE
        self.registry = Registry()

    def _session(self, **kwargs):
        return recovery_owner.AchievementLevelRecoveryOwnerTests._session(self, **kwargs)

    def test_old_list_selection_uses_recovered_level_and_syncs_achievements(self):
        owner = self._session(select=True)
        store, key = recovery_owner.AchievementLevelRecoveryOwnerTests._pending(self, owner)
        previous = owner.role['level']

        cached_session = self._session(login=False)
        login = self.fixture.fixture.login(cached_session)
        cached_role = next(role for role in cached_session.roles.roles
                           if role['actor_id'] == store.actor)
        self.assertEqual(next(role['level'] for role in login['roles']
                              if role['actor_id'] == store.actor), previous)
        self.assertTrue(store.state.gm_history[key]['result']['_pending_role_write'])
        recovered = owner.experience.recover()
        self.assertTrue(recovered)
        target = previous + 1
        self.assertEqual(owner.role['level'], target)
        self.assertEqual(owner.profile['level'], target)
        self.assertEqual(store.state.actor_experience['level'], target)
        self.assertEqual(store.state.gm_history[key]['result']['_pending_role_write'], False)
        offline_roles = store.path.parent / 'offline_roles.json'
        offline_doc = json.loads(offline_roles.read_text(encoding='utf-8'))
        self.assertEqual(next(role['level'] for role in offline_doc['roles']
                              if role['actor_id'] == store.actor), target)

        owner.close()
        self.fixture.fixture.select(cached_session, cached_role)
        selected_store = cached_session.active[2].store
        self.assertEqual(cached_role['level'], target)
        self.assertEqual(cached_session.role['level'], target)
        self.assertEqual(cached_session.base_profile['level'], target)
        self.assertEqual(cached_session.profile['level'], target)
        self.assertEqual(selected_store.state.actor_experience['level'], target)
        offline_doc = json.loads(offline_roles.read_text(encoding='utf-8'))
        self.assertEqual(next(role['level'] for role in offline_doc['roles']
                              if role['actor_id'] == store.actor), target)

        packets = self.fixture.loaded(cached_session)
        self.assertIn(0x1D6B, (int.from_bytes(packet[4:8], 'big') for packet in packets))
        level_requirements = [row['dwAchvReqId'] for row in event_requirements().get(0, ())]
        synced_levels = [cached_session.achievements.values[requirement]
                         for requirement in level_requirements
                         if requirement in cached_session.achievements.values]
        self.assertTrue(synced_levels)
        self.assertTrue(all(value == target for value in synced_levels))


if __name__ == '__main__':
    unittest.main()
