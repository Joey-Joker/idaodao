"""旧真人困百骸七杀租约不再放大实际话本NPC来袭伤害。"""
import copy
import importlib
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from career_profiles import load_profiles
from native_entry_skills import EntrySkills
class TangmenBindNpcIncomingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        importlib.import_module('static.dungeons.test_dungeon_runtime').RuntimeTests.setUpClass()

    def runtime(self, *, qisha):
        fixture = importlib.import_module('static.dungeons.test_dungeon_runtime').RuntimeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        profile = copy.deepcopy(load_profiles(130)[4])
        profile['_description_semantics_enabled'] = True
        fixture.c.profile = profile
        entry = EntrySkills(fixture.mall.actor, profile, fixture.clock)
        scope = (fixture.mall.actor, fixture.rt.context['map_id'], fixture.c.npcs.scene,
                 fixture.rt.context['id'])
        entry.scope = scope
        entry.state = entry.fresh_state(scope)
        if qisha:
            from native_player_combat_tangmen_bind import QISHA_LEASES
            entry.state['status'][QISHA_LEASES] = {'legacy-qisha': dict(
                target=fixture.mall.actor, source_actor=fixture.mall.actor + 1,
                source_entry_id=fixture.mall.actor + 2, target_entry_id=id(entry),
                scope=scope, until=fixture.clock() + 5, multiplier=1.3,
                source_event='legacy-qisha', policy='test obsolete player Qisha lease')}
        fixture.c.active[0].entry_skills = entry
        entry._dungeon_control_owner = fixture.rt
        from native_entry_runtime import authority
        entry.bind_authority(lambda action, proposal: authority(fixture.rt, action, proposal))
        fixture.rt.scene_loaded(10940)
        fixture.rt.poll_replies()
        fixture.terrain.complete()
        fixture.rt.poll_replies()
        self.assertIsNotNone(fixture.rt.boss)
        boss = fixture.rt.boss
        x, y, _, layer = boss['physical']
        fixture.terrain.point = (x + 100, y, 1000, layer)
        boss['aggro'] = True
        boss['next_attack'] = fixture.clock()
        fixture.rt.rng.seed(0)
        state = copy.deepcopy(fixture.store.state)
        state.powers[0] = (state.powers[0][1], state.powers[0][1])
        fixture.store._commit(state)
        return fixture, entry

    def strike(self, *, qisha, fail_store=False):
        fixture, entry = self.runtime(qisha=qisha)
        observed = []
        from native_dungeon_damage import quote_npc_attack

        def quote(*args, **kwargs):
            plan = quote_npc_attack(*args, **kwargs)
            observed.append((args[2].hp_damage_multiplier, plan))
            return plan

        before = fixture.store.state.powers[0]
        with patch('native_dungeon_runtime.quote_npc_attack', side_effect=quote):
            if fail_store:
                with patch.object(fixture.store, '_commit', side_effect=OSError('injected incoming Store failure')):
                    with self.assertRaisesRegex(OSError, 'injected incoming Store failure'):
                        fixture.rt._attack(fixture.terrain.point)
                self.assertEqual(fixture.store.state.powers[0], before)
                failed_quote_count = len(observed)
                self.assertGreater(failed_quote_count, 0)
                self.assertTrue(all(factor == 1. for factor, _ in observed))
                fixture.rt.rng.seed(0)
            packets = fixture.rt._attack(fixture.terrain.point)
            self.assertTrue(packets)
            self.assertTrue(observed)
            self.assertEqual(fixture.store.state.powers[0][0], observed[-1][1]['new_hp'][0])
            committed = fixture.store.state.powers[0]
            fixture.rt.poll_replies()
            self.assertEqual(fixture.store.state.powers[0], committed)
        if fail_store:
            self.assertEqual(len(observed), failed_quote_count * 2)
        return before, observed, fixture, entry

    def test_npc_attack_ignores_legacy_player_qisha_lease_and_keeps_base_damage(self):
        normal_before, normal, _, _ = self.strike(qisha=False)
        bound_before, bound, _, _ = self.strike(qisha=True)
        self.assertEqual(normal_before, bound_before)
        self.assertEqual(normal[0][0], 1.)
        self.assertEqual(bound[0][0], 1.)
        self.assertTrue(normal[0][1]['hits'][0]['hit'])
        self.assertTrue(bound[0][1]['hits'][0]['hit'])
        self.assertEqual(bound[0][1]['damage'], normal[0][1]['damage'])

    def test_failed_target_store_retries_without_legacy_qisha_bonus_or_double_damage(self):
        before, observed, fixture, _ = self.strike(qisha=True, fail_store=True)
        self.assertEqual(len(observed) % 2, 0)
        self.assertTrue(all(factor == 1. for factor, _ in observed))
        self.assertLess(fixture.store.state.powers[0][0], before[0])


if __name__ == '__main__':
    unittest.main()
