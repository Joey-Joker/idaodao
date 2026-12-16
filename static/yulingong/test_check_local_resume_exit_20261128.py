"""恢复/退出脚本的轻量预期与断言测试；不构造Coordinator，不打开角色存档。"""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.yulingong import check_local_resume_exit_20261128 as check
from native_items import EquipmentItem
from native_purchase_store import State
from native_ratings import make_basis
import yulingong_gear as gear
import yulingong_growth as growth
import yulingong_imprints as imprints
import yulingong_plans as plans
import yulingong_smelter as forge
from yulingong_protocol import IMPRINT_GET, IMPRINT_SELECT
from yulingong_state import ensure_local


class ResumeExitScriptTests(unittest.TestCase):
    def setUp(self):
        fight = [0] * 169
        fight[0], fight[1] = 1000000, 1000
        for index in (2, 3, 7, 8):
            fight[index] = 10000
        self.outside = dict(primary=[0] * 6, fight=fight, powers=[1000000, 1000, 0, 0],
                            _ratings=dict(gongli=1, zhanli=2**31 - 1),
                            _rating_basis=make_basis([0] * 6, fight))
        self.context = dict(id=71, phase='active', yulingong=dict(level=1, camp_pos=1))
        self.state = State(items=[EquipmentItem(4030111, 101, 3, 0)],
                           powers={0: (1000000, 1000000), 1: (1000, 1000)},
                           ready_at={}, wallets={forge.CURRENCY: 10000}, receipts={},
                           travel=dict(instance=self.context))

        # 这些夹具的真实源无主属性增量；只隔离无关职业派生表加载。
        def zero_derived(profile, primary):
            self.assertFalse(any(primary))
            return [0] * 169

        self.enterContext(patch('native_growth_profile.derived', side_effect=zero_derived))

    def keep_card(self, card):
        ensure_local(self.state.travel)
        req = dict(bag_type=2, bag_pos=card.position, forge_type=1, target_attr=0)
        forge.smelt(self.state, req)
        forge.save(self.state, dict(bag_type=2, bag_pos=card.position, is_save=1))

    def expected(self):
        return check.expected_local_profile(self.outside, self.state, self.context)

    def owners(self, expected):
        profiles = [copy.deepcopy(expected) for _ in range(5)]
        c = NS(profile=profiles[0], compose_live_profile=lambda state: profiles[1],
               active=[NS(entry_skills=NS(profile=profiles[2])), NS(profile=profiles[3])],
               gm=NS(profile=profiles[4]))
        for index in (0, 1):
            maximum = expected['powers'][index]
            self.state.powers[index] = (maximum // 2, maximum)
        return NS(c=c, store=NS(state=self.state)), profiles

    def relog_fixture(self):
        path = Path('temporary-role.json')
        fixture = NS(c=NS(session_nonce='before'), store=NS(state=self.state, path=path))
        replacement = NS(c=NS(session_nonce='after'),
                         store=NS(state=copy.deepcopy(self.state), path=path),
                         scene=dict(map_id=43001, instance=self.context['id']))

        def relog():
            fixture.c, fixture.store = replacement.c, replacement.store
            return replacement.scene

        fixture.relog = relog
        return fixture, replacement

    def test_cold_reconnect_rebuilds_objects_from_same_save(self):
        fixture, replacement = self.relog_fixture()
        self.assertIs(check.cold_relog(fixture), replacement.scene)
        self.assertIs(fixture.c, replacement.c)
        self.assertIs(fixture.store, replacement.store)
        self.assertEqual(fixture.store.state, self.state)

    def test_cold_reconnect_rejects_reused_objects_nonce_or_different_save(self):
        for defect in ('Coordinator', 'Store', 'State', 'nonce', 'save path'):
            with self.subTest(defect=defect):
                fixture, replacement = self.relog_fixture()
                if defect == 'Coordinator':
                    replacement.c = fixture.c
                elif defect == 'Store':
                    replacement.store = fixture.store
                elif defect == 'State':
                    replacement.store.state = fixture.store.state
                elif defect == 'nonce':
                    replacement.c.session_nonce = fixture.c.session_nonce
                else:
                    replacement.store.path = Path('different-role.json')
                with self.assertRaisesRegex(AssertionError, defect):
                    check.cold_relog(fixture)

    def test_active_cold_recovery_requires_same_instance_and_map(self):
        context = dict(self.context, map_id=43001, origin=dict(map_id=10001))
        check.assert_recovery_scene(dict(map_id=43001, instance=71), context)
        for scene in (dict(map_id=43001, instance=72), dict(map_id=10001, instance=0)):
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(AssertionError, 'active fire recovery'):
                    check.assert_recovery_scene(scene, context)

    def test_completed_fire_cold_recovery_requires_origin_without_instance(self):
        context = dict(self.context, phase='complete', map_id=43001, origin=dict(map_id=10001))
        check.assert_recovery_scene(dict(map_id=10001, instance=0), context)
        for scene in (dict(map_id=43001, instance=71), dict(map_id=10001, instance=71),
                      dict(map_id=10002, instance=0)):
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(AssertionError, 'complete fire recovery'):
                    check.assert_recovery_scene(scene, context)

    def test_fresh_card_includes_real_gear_and_level_one_without_writing_local(self):
        before, outside = copy.deepcopy(self.state), copy.deepcopy(self.outside)
        card_sources = gear.sources(self.state, ['101'])['sources']
        expected = self.expected()
        self.assertEqual(expected['fight'][0], self.outside['fight'][0] + 180
                         + sum(row['fight'][0] for row in card_sources))
        self.assertEqual(expected['fight'][7], self.outside['fight'][7] + 12
                         + sum(row['fight'][7] for row in card_sources))
        local = expected['_yulingong_local']
        self.assertEqual(local['loadout']['card_guids'], ['101'])
        self.assertEqual(local['smelter_guids'], [])
        self.assertEqual(local['sources'], [*growth.sources(self.state, self.context), *card_sources])
        self.assertEqual(expected['_ratings'], self.outside['_ratings'])
        self.assertEqual(expected['_rating_basis'], self.outside['_rating_basis'])
        self.assertEqual((self.state, self.outside), (before, outside))

    def test_entry_reads_committed_active_context_after_store_replacement(self):
        loading = dict(self.context, phase='loading')
        fixture = NS(c=object(), store=NS(state=NS(travel=dict(instance=loading))))
        packets = [b'loaded']

        def enter(coordinator):
            self.assertIs(coordinator, fixture.c)
            fixture.store.state = self.state
            return loading, packets

        fixture.game = NS(enter=enter)
        context, actual_packets = check.enter_loaded(fixture)
        self.assertIs(context, self.state.travel['instance'])
        self.assertIs(actual_packets, packets)
        self.assertEqual(loading['phase'], 'loading')
        self.assertEqual(check.expected_local_profile(self.outside, self.state, context), self.expected())
        self.assertNotEqual(check.profile_values(
            check.expected_local_profile(self.outside, self.state, loading)),
            check.profile_values(self.expected()))

    def test_real_smelt_keep_source_is_added_once(self):
        before = self.expected()
        card = self.state.items[0]
        self.keep_card(card)
        state_before_read = copy.deepcopy(self.state)
        source = forge.bonus(self.state, self.context)
        expected = self.expected()
        self.assertEqual(expected['_yulingong_local']['smelter_guids'], [card.guid])
        self.assertEqual([new - old for new, old in zip(expected['fight'], before['fight'])], source['fight'])
        self.assertNotEqual(check.profile_values(expected), check.profile_values(before))
        self.assertEqual(self.state, state_before_read)

    def test_explicit_plan_excludes_unselected_forged_card(self):
        other = EquipmentItem(4030111, 102, 4, 0)
        self.state.items.append(other)
        self.keep_card(other)
        self.assertEqual(plans.automatic_slots(self.state), {'card:1': '102'})
        plans.save(self.state, 1, slots={'card:1': '101'})
        plans.load(self.state, 1)
        expected = self.expected()
        local = expected['_yulingong_local']
        self.assertEqual(local['loadout']['selection'], 1)
        self.assertEqual(local['loadout']['card_guids'], ['101'])
        self.assertEqual(local['smelter_guids'], [])
        self.assertEqual(local['sources'], [*growth.sources(self.state, self.context),
                                          *gear.sources(self.state, ['101'])['sources']])

    def test_gear_set_and_growth_imprint_multipliers_are_applied_once(self):
        self.state.items = [EquipmentItem(4030111 + i, 201 + i, i, 0) for i in range(4)]
        growth.add_exp(self.state, 2**31 - 1)
        for tid in range(1, 49):
            growth.unlock_talent(self.state, tid)
        for index in range(3):
            imprints.apply(self.state, IMPRINT_GET, dict(level=1, camp_pos=0))
            imprints.apply(self.state, IMPRINT_SELECT, dict(level=1, camp_pos=0, index=index))
        selected_gear = gear.sources(self.state, [str(item.guid) for item in self.state.items])
        rows = [*growth.sources(self.state, self.context), *selected_gear['sources']]
        self.assertEqual(selected_gear['multipliers'], dict(max_hp_bp=0, attack_bp=500))
        expected = self.expected()
        flat_hp = self.outside['fight'][0] + sum(row['fight'][0] for row in rows)
        flat_attack = self.outside['fight'][7] + sum(row['fight'][7] for row in rows)
        self.assertEqual(expected['powers'][0], int(flat_hp * 1.01 * 1.25))
        self.assertEqual(expected['fight'][7], flat_attack * 10500 // 10000)
        local = expected['_yulingong_local']
        self.assertEqual(local['raw_fight'][0], flat_hp)
        self.assertEqual(local['raw_fight'][7], expected['fight'][7])
        self.assertAlmostEqual(local['multipliers']['outgoing_damage_multiplier'], 1.04 * 1.25)
        self.assertAlmostEqual(local['multipliers']['incoming_damage_multiplier'], 0.8 / 1.045)
        self.assertNotEqual(plans.rating(expected)['zhanli'], expected['_ratings']['zhanli'])

    def test_recalculation_tracks_growth_and_new_instance_without_stacking(self):
        first = self.expected()
        growth.add_exp(self.state, 4000)
        second = self.expected()
        self.assertEqual(second['powers'][0] - first['powers'][0], 180)
        self.assertGreater(plans.rating(second)['zhanli'], plans.rating(first)['zhanli'])
        self.context['id'], self.context['phase'] = 72, 'complete'
        reconnected = self.expected()
        self.assertEqual(check.profile_values(reconnected), check.profile_values(second))
        self.assertEqual(plans.rating(reconnected)['instance'], 72)
        self.assertEqual(self.expected(), reconnected)

    def test_all_profile_owners_use_plans_rating_instead_of_global_cache(self):
        self.keep_card(self.state.items[0])
        expected = self.expected()
        fixture, profiles = self.owners(expected)
        for index, profile in enumerate(profiles):
            profile['_ratings']['zhanli'] = index
        rating = check.assert_profile(fixture, expected, self.context['id'], 101)
        self.assertEqual(rating, plans.rating(expected))
        self.assertNotEqual(rating['zhanli'], expected['_ratings']['zhanli'])
        self.assertEqual(rating['scope'], 'yulingong')

    def test_each_stale_profile_owner_is_rejected(self):
        expected = self.expected()
        for index in range(5):
            with self.subTest(owner=index):
                fixture, profiles = self.owners(expected)
                profiles[index]['fight'][2] += 1
                with self.assertRaisesRegex(AssertionError, f'profile owner {index}'):
                    check.assert_profile(fixture, expected, self.context['id'])

    def test_stale_instance_rating_and_store_maximum_are_rejected(self):
        expected = self.expected()
        fixture, profiles = self.owners(expected)
        profiles[4]['_yulingong_local']['instance'] += 1
        with self.assertRaisesRegex(AssertionError, 'local rating owner 4'):
            check.assert_profile(fixture, expected, self.context['id'])
        fixture, _ = self.owners(expected)
        current, maximum = self.state.powers[0]
        self.state.powers[0] = (current, maximum - 1)
        with self.assertRaises(AssertionError):
            check.assert_profile(fixture, expected, self.context['id'])

    def test_exit_requires_world_attributes_and_world_rating_scope(self):
        fixture, profiles = self.owners(self.outside)
        self.assertEqual(check.assert_profile(fixture, self.outside), plans.rating(self.outside))
        self.assertEqual(plans.rating(self.outside)['scope'], 'world')
        profiles[3]['_yulingong_local'] = dict(instance=self.context['id'])
        with self.assertRaisesRegex(AssertionError, 'local rating owner 3'):
            check.assert_profile(fixture, self.outside)


if __name__ == '__main__':
    unittest.main()
