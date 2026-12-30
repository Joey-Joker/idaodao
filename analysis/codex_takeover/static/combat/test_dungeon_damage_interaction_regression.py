"""副本多段与群伤报价、致死截断及同批合并；仅使用内存，不触碰存档。"""
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import copy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import native_dungeon_combat as combat
from native_dungeon_damage import Combatant, CombatStats, POLICY, quote_attack

PLAYER = 0x10000034FA033
NPC = 0x2000000000049


def catalog(*children, delegated=False):
    root = dict(fields={}, selection=dict(distanceMax=500))
    if delegated:
        root['fields'] = dict(m_eLifeDamageType=1, m_nLifeDamageValue=999)
        operations = [dict(function='CastSkill', operands=[dict(offset=8, value='EventSource'),
                      dict(offset=24, value='EventTarget'), dict(offset=40, value=str(child))])
                      for child in children]
        root['functions'] = dict(LogicFunc=dict(frames=[dict(conditions=[], operations=operations)]))
    else:
        root['declared_subskills'] = list(children)
    return dict(nodes={'1': root, '2': dict(fields=dict(m_eLifeDamageType=1, m_nLifeDamageValue=60))})


class DungeonDamageInteractionTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(PLAYER, 'player', 1000, 1000, level=30)
        self.target = Combatant(NPC, 'npc', 100, 100, level=30, position=(100, 0, 0, 0),
                                broken_dingli_multiplier=1)
        self.data = catalog(2)

    def quote(self, target=None, caster=None, **kwargs):
        return quote_attack(1, caster or self.caster, target or self.target, policy=POLICY,
                            catalog_data=kwargs.pop('catalog_data', self.data),
                            rng=kwargs.pop('rng', lambda: .5), **kwargs)

    def sequential(self, target=None):
        target = target or self.target
        first = self.quote(target)
        second = self.quote(replace(target, hp=first['new_hp'][0], dingli=first['new_dingli'][0]))
        return first, second

    def merged(self, plans, combat_type=combat.conglongyu.Combat):
        # 精确派发到生产合并入口，只替换下游机关消费，保留实际伤害报价。
        staged = object.__new__(combat_type)
        with patch.object(combat_type, 'advance') as consume:
            combat.advance(staged, None, 'same-impact', plans, None)
        return consume.call_args.args[2]

    def assert_consistent(self, plan):
        self.assertEqual(plan['damage'], plan['expected_hp'][0] - plan['new_hp'][0])
        self.assertEqual(plan['dingli_damage'], plan['expected_dingli'][0] - plan['new_dingli'][0])
        self.assertEqual(sum(hit['damage'] for hit in plan['hits']), plan['damage'])
        self.assertEqual(sum(hit['dingli_damage'] for hit in plan['hits']), plan['dingli_damage'])
        feedback = plan['feedback']
        self.assertEqual(feedback['event37'], [
            (plan['target'], h['damage'], h['new_hp'], int(h['critical'])) for h in plan['hits']])
        self.assertEqual(feedback['power_sync']['powers'][0], plan['new_hp'])
        if plan['expected_dingli'][1]:
            self.assertEqual(feedback['power_sync']['powers'][3], plan['new_dingli'])
        self.assertEqual(feedback['unit_dead_actor'], plan['target'] if plan['killed'] else None)

    def test_repeated_castskill_hits_survive_without_parent_double_damage(self):
        plan = self.quote(replace(self.target, hp=500, max_hp=500), catalog_data=catalog(2, 2, delegated=True))
        self.assertEqual([hit['skill_id'] for hit in plan['hits']], [2, 2])
        self.assertEqual(plan['damage'], 120)
        self.assert_consistent(plan)

    def test_declared_multihit_retains_occurrences_and_honors_aggregate_switch(self):
        data = catalog(2, 2)
        plan = self.quote(replace(self.target, hp=500, max_hp=500), catalog_data=data)
        self.assertEqual([hit['damage'] for hit in plan['hits']], [60, 60])
        self.assert_consistent(plan)
        visual = self.quote(catalog_data=data, aggregate_combo=False)
        self.assertTrue(visual['non_damaging'])
        self.assertEqual(visual['damage'], 0)

    def test_lethal_multihit_clamps_once_and_skips_later_hits(self):
        plan = self.quote(catalog_data=catalog(2, 2, 2))
        self.assertEqual([(h['damage'], h['new_hp']) for h in plan['hits']], [(60, 40), (40, 0)])
        self.assertTrue(plan['killed'])
        self.assertIn('later_combo_hits_skipped_after_death', plan['notes'])
        self.assert_consistent(plan)

    def test_incoming_quote_keeps_unclamped_damage_for_existing_defence_pipeline(self):
        attacker = replace(self.target, position=(0, 0, 0, 0))
        defender = replace(self.caster, hp=100, max_hp=100, position=(100, 0, 0, 0))
        plan = self.quote(defender, attacker, incoming=True, catalog_data=catalog(2, 2, 2))
        self.assertEqual([h['damage'] for h in plan['hits']], [60, 40, 0])
        self.assertEqual(plan['incoming_damage'], 180)
        self.assertTrue(plan['incoming_complete'])
        self.assert_consistent(plan)

    def test_miss_block_and_critical_lethal_hits_share_the_same_hp_accounting(self):
        rolls = iter((.99, 0, 0, 0, .99, 0))
        plan = self.quote(replace(self.target, hp=110, max_hp=110, stats=CombatStats(block_rate=.5)),
                          replace(self.caster, stats=CombatStats(crit_rate=.5)),
                          catalog_data=catalog(2, 2, 2), rng=lambda: next(rolls))
        self.assertEqual([h['damage'] for h in plan['hits']], [0, 30, 80])
        self.assertEqual([h['critical'] for h in plan['hits']], [False, False, True])
        self.assert_consistent(plan)

    def test_same_target_batch_preserves_all_damage_and_final_death_feedback(self):
        for combat_type in (combat.conglongyu.Combat, combat.sisters.Combat, combat.heloumingyue.Combat):
            with self.subTest(combat_type=combat_type.__module__):
                plans = self.sequential(replace(self.target, dingli=40, max_dingli=40))
                before = copy.deepcopy(plans)
                merged, = self.merged(plans, combat_type)
                self.assertEqual(merged['damage'], 100)
                self.assertEqual(merged['incoming_damage'], 120)
                self.assertTrue(merged['dingli_broken'])
                self.assertEqual(merged['hits'], plans[0]['hits'] + plans[1]['hits'])
                self.assert_consistent(merged)
                self.assertEqual(plans, before)

    def test_interleaved_area_targets_keep_independent_hp_and_hit_order(self):
        a1, a2 = self.sequential()
        b1, b2 = self.sequential(replace(self.target, actor_id=NPC + 1, hp=250, max_hp=250))
        merged = self.merged([a1, b1, a2, b2])
        self.assertEqual([p['target'] for p in merged], [NPC, NPC + 1])
        self.assertEqual([p['damage'] for p in merged], [100, 120])
        self.assertEqual([p['killed'] for p in merged], [True, False])
        for plan in merged:
            self.assert_consistent(plan)

    def test_discontinuous_or_replayed_quote_rejects_before_mechanic_advance(self):
        first, second = self.sequential(replace(self.target, dingli=40, max_dingli=40))
        for field in ('expected_hp', 'expected_dingli', 'duplicate'):
            with self.subTest(field=field):
                later = copy.deepcopy(second)
                if field == 'duplicate':
                    later = copy.deepcopy(first)
                else:
                    later[field] = (later[field][0] + 1, later[field][1])
                staged = object.__new__(combat.conglongyu.Combat)
                with patch.object(combat.conglongyu.Combat, 'advance') as consume:
                    with self.assertRaisesRegex(ValueError, 'HP/DP'):
                        combat.advance(staged, None, 'bad-chain', [first, later], None)
                    consume.assert_not_called()

    def test_merged_terminal_pools_do_not_alias_input_lists(self):
        first, second = self.sequential()
        second['new_hp'] = list(second['new_hp'])
        second['new_dingli'] = list(second['new_dingli'])
        merged, = self.merged([first, second])
        second['new_hp'][0] = 99
        second['new_dingli'][0] = 99
        self.assertEqual(tuple(merged['new_hp']), (0, 100))
        self.assertEqual(tuple(merged['new_dingli']), (0, 0))

    def test_pool_only_dingli_effects_do_not_require_damage_or_feedback_fields(self):
        first = dict(target=NPC, expected_hp=(100, 100), new_hp=(100, 100),
                     expected_dingli=(50, 50), new_dingli=(40, 50), killed=False, dingli_only_effect=True)
        second = dict(first, expected_dingli=(40, 50), new_dingli=(30, 50))
        merged, = self.merged([first, second])
        self.assertEqual(merged['expected_dingli'], (50, 50))
        self.assertEqual(merged['new_dingli'], (30, 50))
        self.assertNotIn('hits', merged)
        self.assertNotIn('feedback', merged)


if __name__ == '__main__':
    unittest.main()
