"""执行生产方法体和真实属性/伤害计算；隔离Coordinator及无关场景投影。"""
import ast
import copy
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import native_dungeon_damage as damage
import native_growth_profile as profile_math
import yulingong_growth as growth
import yulingong_gear as gear
import yulingong_imprints as imprints
import yulingong_plans as plans
import yulingong_smelter as smelter
from native_items import EquipmentItem
from native_ratings import make_basis
from yulingong_catalog import resources
from yulingong_protocol import IMPRINT_GET, IMPRINT_SELECT

PLAYER = 0x10000034FA033
NPC = 0x2000000000049
ROUTE = int(next(iter(resources()['route_levels'])))


def method(filename, name, **globals_):
    tree = ast.parse((CORE / filename).read_text(encoding='utf8'))
    matches = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    if len(matches) != 1:
        raise AssertionError(f'{filename}:{name}: expected one production method')
    exec(compile(ast.Module(body=matches, type_ignores=[]), filename, 'exec'), globals_)
    return globals_[name]


COMPOSE = method('career_session.py', 'compose_live_profile')
PLAYER_FROM_RUNTIME = method('native_dungeon_runtime.py', '_player',
                             player_from_profile=damage.player_from_profile, replace=replace)


def state(*, full_growth=False, selected_imprints=False):
    context = dict(id=71, phase='active', yulingong=dict(level=ROUTE, camp_pos=1))
    proposed = NS(travel=dict(instance=context), items=[], equipped=[],
                  wallets={growth.CURRENCY: 10000})
    if full_growth:
        growth.add_exp(proposed, 2**31 - 1)
        for tid in range(1, 49):
            growth.unlock_talent(proposed, tid)
    if selected_imprints:
        req = dict(level=ROUTE, camp_pos=0)
        for index in range(3):
            imprints.apply(proposed, IMPRINT_GET, req)
            imprints.apply(proposed, IMPRINT_SELECT, dict(req, index=index))
    return proposed


class GrowthProfileIntegrationTests(unittest.TestCase):
    def setUp(self):
        fight = [0] * 169
        fight[0], fight[1], fight[37], fight[41] = 1000000, 1000, 10000, 1000
        for index in (2, 3, 7, 8):
            fight[index] = 10000
        self.base = dict(level=100, primary=[0] * 6, fight=fight,
                         powers=[fight[0], fight[1], 0, 0],
                         _rating_basis=make_basis([0] * 6, fight, gongli=23, zhanli=29),
                         _ratings=dict(gongli=1234, zhanli=5678))
        self.coordinator = NS(base_profile=self.base, profile=self.base, dungeon=None,
                              active=[None, None, NS(store=NS(wall_clock=lambda: 1234))])
        self.enterContext(patch.dict(sys.modules, {
            'family_manor_imprints': NS(active_selection=lambda state, now: ()),
            'family_tech': NS(active_command_battle=lambda state, now: False),
            'native_dungeon_mechanics': NS(project=lambda owner, player: player),
        }))
        self.compose_base = self.enterContext(patch.object(
            profile_math, 'compose_profile', side_effect=lambda base, state, **kw: copy.deepcopy(base)))

        def derived(base, primary):
            result = [0] * 169
            result[0], result[7] = primary[0] * 2, primary[0] * 3
            return result

        self.derived = self.enterContext(patch.object(profile_math, 'derived', side_effect=derived))

    def compose(self, proposed):
        return COMPOSE(self.coordinator, proposed)

    def combatant(self, proposed, *, profile=None, entry=None):
        profile = self.compose(proposed) if profile is None else profile
        proposed.powers = {0: (profile['powers'][0], profile['powers'][0])}
        runtime = NS(c=NS(profile=profile, active=[NS(entry_skills=entry)]),
                     mall=NS(actor=PLAYER), store=NS(state=proposed),
                     effect=NS(powers={}), context=proposed.travel.get('instance'))
        return PLAYER_FROM_RUNTIME(runtime, (0, 0, 0, 0))

    def test_growth_smelter_and_imprints_compose_once_without_mutating_inputs(self):
        proposed = state(full_growth=True, selected_imprints=True)
        card = EquipmentItem(4030111, 101, 3, 0)
        unselected = EquipmentItem(4030111, 102, 4, 0)
        proposed.items = [card, unselected]
        proposed.travel['yulingong']['local']['forge']['items'] = {
            str(card.guid): {'21011': 2}, str(unselected.guid): {'21011': 7}}
        plans.save(proposed, 1, slots={'card:1': str(card.guid)})
        plans.load(proposed, 1)
        before, base = copy.deepcopy(proposed), copy.deepcopy(self.base)
        context = proposed.travel['instance']
        selected_gear = gear.sources(proposed, [str(card.guid)])
        selected_view = copy.copy(proposed)
        selected_view.items = [card]
        forge_source = smelter.bonus(selected_view, context)
        rows = [*growth.sources(proposed, context), *selected_gear['sources'], forge_source]
        self.assertGreater(sum(r['fight'][0] for r in selected_gear['sources']), 0)
        self.assertGreater(sum(r['fight'][7] for r in selected_gear['sources']), 0)
        with patch.object(profile_math, 'apply_sources', wraps=profile_math.apply_sources) as apply, \
             patch.object(gear, 'apply_multipliers', wraps=gear.apply_multipliers) as multiply:
            actual = self.compose(proposed)
        apply.assert_called_once()
        multiply.assert_called_once()
        self.derived.assert_called_once()
        self.assertEqual(apply.call_args.args[1], rows)
        expected = gear.apply_multipliers(profile_math.apply_sources(base, rows), selected_gear['multipliers'])
        expected_hp = int(expected['powers'][0] * 1.01 * 1.25)
        self.assertEqual((actual['fight'][0], actual['powers'][0]), (expected_hp, expected_hp))
        self.assertEqual(actual['fight'][1:], expected['fight'][1:])
        self.assertEqual(actual['primary'], expected['primary'])
        self.assertEqual(actual['primary_cache'], expected['primary_cache'])
        local = actual['_yulingong_local']
        self.assertEqual(local['sources'], rows)
        self.assertEqual(local['loadout']['selection'], 1)
        self.assertEqual(local['loadout']['card_guids'], [str(card.guid)])
        self.assertEqual(local['raw_fight'], expected['fight'])
        self.assertEqual(local['fight_delta'], [value - old for value, old in zip(expected['fight'], base['fight'])])
        self.assertEqual(actual['_rating_basis'], base['_rating_basis'])
        self.assertEqual(actual['_ratings'], base['_ratings'])
        self.assertEqual(actual['_yulingong_local']['smelter_guids'], [card.guid])
        self.assertEqual(actual['_yulingong_local']['growth'], growth.combat_bonuses(proposed, proposed.travel['instance']))
        self.assertEqual((proposed, self.base), (before, base))

    def test_real_gear_set_attack_enters_damage_stats_once_before_growth_multipliers(self):
        proposed = state(full_growth=True, selected_imprints=True)
        proposed.items = [EquipmentItem(4030111 + i, 201 + i, i, 0) for i in range(4)]
        guids = [str(item.guid) for item in proposed.items]
        context = proposed.travel['instance']
        selected_gear = gear.sources(proposed, guids)
        self.assertEqual(selected_gear['multipliers'], dict(max_hp_bp=0, attack_bp=500))
        rows = [*growth.sources(proposed, context), *selected_gear['sources']]
        flat = profile_math.apply_sources(self.base, rows)
        expected = gear.apply_multipliers(flat, selected_gear['multipliers'])
        for index in (2, 3, 7, 8):
            self.assertEqual(expected['fight'][index], flat['fight'][index] * 10500 // 10000)
        actual = self.compose(proposed)
        local = actual['_yulingong_local']
        self.assertEqual(local['loadout']['card_guids'], guids)
        self.assertEqual(local['smelter_guids'], [])
        self.assertEqual(local['sources'], rows)
        self.assertEqual(local['raw_fight'], expected['fight'])
        self.assertEqual(local['fight_delta'], [value - old for value, old in zip(expected['fight'], self.base['fight'])])
        self.assertEqual(actual['fight'][1:], expected['fight'][1:])
        self.assertEqual(actual['powers'][0], int(expected['powers'][0] * 1.01 * 1.25))
        player = self.combatant(proposed, profile=actual)
        self.assertEqual(player.stats.external_attack, (expected['fight'][7], expected['fight'][8]))
        self.assertEqual(player.stats.internal_attack, (expected['fight'][2], expected['fight'][3]))
        self.assertAlmostEqual(player.outgoing_hp_multiplier, 1.04 * 1.25)
        self.assertAlmostEqual(player.hp_damage_multiplier, 0.8 / 1.045)
        npc = damage.Combatant(NPC, 'npc', 100000000, 100000000, level=100,
                               position=(100, 0, 0, 0), stats=damage.CombatStats())
        opts = dict(policy=damage.POLICY, rng=lambda: 0.5)
        neutral = replace(player, outgoing_hp_multiplier=1)
        baseline = damage.quote_player_attack(17105001, neutral, npc, **opts)
        quote = damage.quote_player_attack(17105001, player, npc, **opts)
        self.assertGreater(baseline['damage'], 0)
        self.assertEqual(quote['damage'], int(baseline['damage'] * (1.04 * 1.25)))
        self.assertEqual(actual['_rating_basis'], self.base['_rating_basis'])
        self.assertEqual(actual['_ratings'], self.base['_ratings'])

    def test_local_raw_effects_and_multipliers_leave_global_rating_basis_unchanged(self):
        proposed = state(full_growth=True, selected_imprints=True)
        before = copy.deepcopy(proposed)
        actual = self.compose(proposed)
        local = actual['_yulingong_local']
        rows = growth.sources(proposed, proposed.travel['instance'])
        raw = [base + sum(r['fight'][i] for r in rows)
               for i, base in enumerate(self.base['fight'])]
        self.assertEqual(local['sources'], rows)
        self.assertEqual(local['raw_fight'], raw)
        self.assertEqual(local['fight_delta'], [value - base for value, base in zip(raw, self.base['fight'])])
        self.assertEqual(local['multipliers'], {
            key: local['imprints'][key] * local['growth'][key] for key in local['imprints']})
        self.assertNotEqual(actual['fight'][0], local['raw_fight'][0])
        self.assertEqual(actual['fight'][0],
                         int(raw[0] * local['imprints']['max_hp_multiplier'] * local['growth']['max_hp_multiplier']))
        self.assertEqual(actual['_rating_basis'], self.base['_rating_basis'])
        self.assertEqual(actual['_ratings'], self.base['_ratings'])
        for mode in ('gongli', 'zhanli'):
            self.assertEqual(actual['_rating_basis']['modes'][mode]['fight'], self.base['fight'])
        hp = actual['fight'][0]
        local['raw_fight'][0] = -1
        local['sources'][0]['fight'][0] = -1
        self.assertEqual(actual['fight'][0], hp)
        self.assertEqual(growth.sources(proposed, proposed.travel['instance']), rows)
        self.assertEqual(proposed, before)

    def test_missing_local_uses_level_one_without_creating_saved_fields(self):
        for travel in ({}, {'yulingong': {}}):
            with self.subTest(travel=travel):
                proposed = state()
                proposed.travel.update(copy.deepcopy(travel))
                before = copy.deepcopy(proposed)
                actual = self.compose(proposed)
                self.assertEqual(actual['fight'][0], self.base['fight'][0] + 180)
                self.assertEqual(actual['fight'][2], self.base['fight'][2] + 12)
                self.assertEqual(proposed, before)

    def test_recompose_and_reconnect_do_not_stack_previous_profile(self):
        proposed = state(full_growth=True, selected_imprints=True)
        first = self.compose(proposed)
        self.coordinator.profile = first
        self.assertEqual(self.compose(proposed), first)
        proposed.travel['instance']['phase'] = 'complete'
        self.assertEqual(self.compose(proposed), first)

    def test_outside_or_inactive_yulingong_has_no_growth_or_imprint_residue(self):
        proposed = state(full_growth=True, selected_imprints=True)
        self.coordinator.profile = self.compose(proposed)
        for context in (None, dict(phase='active'),
                        dict(phase='pending', yulingong={}), dict(phase='failed', yulingong={})):
            with self.subTest(context=context):
                proposed.travel['instance'] = context
                actual = self.compose(proposed)
                self.assertEqual(actual, self.base)
                self.assertNotIn('_yulingong_local', actual)

    def test_hp_overflow_rejects_without_changing_base_or_state(self):
        proposed = state(full_growth=True)
        # 平面属性仍合法，溢出仅由本地生命倍率触发。
        self.base['fight'][0] = self.base['powers'][0] = 1800000000
        before, base = copy.deepcopy(proposed), copy.deepcopy(self.base)
        with self.assertRaisesRegex(ValueError, '羽林宫本地生命上限'):
            self.compose(proposed)
        self.assertEqual((proposed, self.base), (before, base))

    def test_real_damage_quotes_apply_growth_and_imprints_each_once(self):
        proposed = state(full_growth=True, selected_imprints=True)
        entry = NS(modify_combatant=lambda player, **kw: replace(
            player, outgoing_hp_multiplier=1.1, hp_damage_multiplier=0.7))
        player = self.combatant(proposed, entry=entry)
        self.assertAlmostEqual(player.outgoing_hp_multiplier, 1.1 * 1.04 * 1.25)
        self.assertAlmostEqual(player.hp_damage_multiplier, 0.7 / 1.045 * 0.8)
        npc = damage.Combatant(NPC, 'npc', 100000000, 100000000, level=100,
                               position=(100, 0, 0, 0),
                               stats=damage.CombatStats(external_attack=(10000, 10000),
                                                        internal_attack=(10000, 10000), hit_rate=10))
        neutral = replace(player, outgoing_hp_multiplier=1, hp_damage_multiplier=1)
        opts = dict(policy=damage.POLICY, rng=lambda: 0.5)
        outgoing_base = damage.quote_player_attack(17105001, neutral, npc, **opts)
        outgoing = damage.quote_player_attack(17105001, player, npc, **opts)
        incoming_base = damage.quote_npc_attack(17105001, npc, neutral, incoming=True, **opts)
        incoming = damage.quote_npc_attack(17105001, npc, player, incoming=True, **opts)
        self.assertGreater(outgoing_base['damage'], 0)
        self.assertGreater(incoming_base['damage'], 0)
        self.assertEqual(outgoing['damage'], int(outgoing_base['damage'] * player.outgoing_hp_multiplier))
        self.assertEqual(incoming['damage'], int(incoming_base['damage'] * player.hp_damage_multiplier))

    def test_damage_rebuild_is_stable_and_complete_phase_still_applies(self):
        proposed = state(full_growth=True)
        profile = self.compose(proposed)
        first = self.combatant(proposed, profile=profile)
        self.assertEqual(first.outgoing_hp_multiplier, 1.25)
        self.assertEqual(first.hp_damage_multiplier, 0.8)
        self.assertEqual(self.combatant(proposed, profile=profile), first)
        proposed.travel['instance']['phase'] = 'complete'
        self.assertEqual(self.combatant(proposed, profile=profile), first)
        self.compose_base.assert_called_once()

    def test_damage_neutral_growth_preserves_imprints_and_other_projection(self):
        proposed = state(selected_imprints=True)
        entry = NS(modify_combatant=lambda player, **kw: replace(
            player, outgoing_hp_multiplier=2, hp_damage_multiplier=0.5))
        player = self.combatant(proposed, entry=entry)
        self.assertAlmostEqual(player.outgoing_hp_multiplier, 2 * 1.04)
        self.assertAlmostEqual(player.hp_damage_multiplier, 0.5 / 1.045)

    def test_damage_outside_or_inactive_yulingong_preserves_projection_only(self):
        proposed = state(full_growth=True, selected_imprints=True)
        entry = NS(modify_combatant=lambda player, **kw: replace(
            player, outgoing_hp_multiplier=2, hp_damage_multiplier=0.5))
        for context in (None, dict(phase='active'),
                        dict(phase='pending', yulingong={}), dict(phase='failed', yulingong={})):
            with self.subTest(context=context):
                proposed.travel['instance'] = context
                player = self.combatant(proposed, entry=entry)
                self.assertEqual((player.outgoing_hp_multiplier, player.hp_damage_multiplier), (2, 0.5))

    def test_transaction_callback_binds_after_yulingong_construction(self):
        tree = ast.parse((CORE / 'career_session.py').read_text(encoding='utf8'))
        activate = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_activate_owned')
        index = next(i for i, n in enumerate(activate.body) if isinstance(n, ast.Assign)
                     and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)
                     and n.value.func.id == 'Yulingong')
        constructed = NS(prepare_runtime_commit=lambda proposed: None)
        coordinator = NS(yulingong_dungeon=NS(yulingong_transaction=None),
                         prepare_yulingong_profile=lambda proposed: None,
                         install_yulingong_profile=lambda profile: ['installed'])
        namespace = dict(self=coordinator, emit=lambda *args: None,
                         Yulingong=lambda *args, **kwargs: constructed)
        exec(compile(ast.Module(body=activate.body[index:index + 2], type_ignores=[]),
                     'career_session.py', 'exec'), namespace)
        self.assertIs(coordinator.yulingong, constructed)
        self.assertEqual(coordinator.yulingong_dungeon.yulingong_transaction,
                         (constructed.prepare_runtime_commit, coordinator.install_yulingong_profile))


if __name__ == '__main__':
    unittest.main()
