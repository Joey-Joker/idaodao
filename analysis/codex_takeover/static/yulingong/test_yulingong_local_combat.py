"""羽林宫本地基础战斗专项：纯内存行、真实NPC适配和真实普攻报价。"""
import copy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from career_profiles import load_profiles
from native_dungeon_content import content
from native_dungeon_damage import (POLICY, npc_from_node, player_from_profile,
                                   quote_npc_attack)
from native_dungeon_runtime import actor_id
import native_yulingong as yulingong
import yulingong_affixes as affixes
import yulingong_combat as combat
from yulingong_catalog import resources


def context(camp, pos):
    node, scene = yulingong.challenge_node(1, camp, pos, [17])
    return dict(id=123, map_id=scene['activity_map_id'], plane_id=scene['plane_id'],
                yulingong=dict(level=1, node_id=int(node['Id']), wave=0))


def raw_rows(ctx):
    # 主线程尚未接线时与已接线时均取得原始生产行，明确测试基础补全→词缀顺序。
    with patch.object(affixes, 'apply_npc_row', side_effect=lambda row, ids: row), \
            patch.object(combat, 'apply_npc_row', side_effect=lambda row: row):
        return yulingong.battle_rows(ctx)


def npc(row):
    node = dict(actor=actor_id(123, row['boss_id']), row=row,
                hp=(row['max_hp'],) * 2,
                dingli=(int(row['original_definition']['attributes']['nMAX_DINGLI']),) * 2,
                physical=(0, 0, 0, 0))
    return npc_from_node(node)


class YulingongLocalCombatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.regular = raw_rows(context(1, 1))[0]
        cls.wood = raw_rows(context(5, 2))

    def test_explicit_level_rule_for_observed_placeholders_and_zero_attack(self):
        for level in (120, 140, 150):
            for hp in (0, 1, 100):
                with self.subTest(level=level, hp=hp):
                    row = copy.deepcopy(self.regular)
                    row.update(level=level, max_hp=hp)
                    row['original_definition']['attributes'].update(nLevel=str(level), nMAX_HP=str(hp))
                    for name in combat._ATTACK_FIELDS:
                        row['original_definition']['attributes'][name] = '0'
                    result = combat.apply_npc_row(row)
                    fighter = npc(result)
                    self.assertEqual(fighter.max_hp, 20 * level)
                    self.assertEqual(fighter.stats.external_attack, (2 * level, 3 * level))
                    self.assertEqual(fighter.stats.internal_attack, (0, 0))
                    self.assertEqual(result['original_definition']['attributes']['nMAX_HP'], str(20 * level))

    def test_restored_external_or_internal_attack_is_not_replaced_or_supplemented(self):
        for restored in (dict(nWAIGONG_ATK_MIN='123.5', nWAIGONG_ATK_MAX='234.5'),
                         dict(nNEIGONG_ATK_MIN='80', nNEIGONG_ATK_MAX='120')):
            with self.subTest(restored=restored):
                row = copy.deepcopy(self.regular)
                attrs = row['original_definition']['attributes']
                attrs.update(restored)
                original_attack = {name: attrs.get(name) for name in combat._ATTACK_FIELDS}
                result = combat.apply_npc_row(row)
                self.assertEqual({name: result['original_definition']['attributes'].get(name)
                                  for name in combat._ATTACK_FIELDS}, original_attack)
                self.assertEqual(result['max_hp'], 20 * row['level'])

    def test_nonplaceholder_hp_and_other_combat_fields_are_preserved(self):
        for hp in (50, 101, 3000, 12345):
            with self.subTest(hp=hp):
                row = copy.deepcopy(self.regular)
                row['max_hp'] = hp
                attrs = row['original_definition']['attributes']
                attrs.update(nMAX_HP=str(hp), nWAIGONG_DEF='1200', nNEIGONG_DEF='900',
                             fHitRate='1.2', fCriticalHitRate='.15', fCriticalHitTimes='2')
                result = combat.apply_npc_row(row)
                self.assertEqual(result['max_hp'], hp)
                self.assertEqual(result['original_definition']['attributes']['nMAX_HP'], str(hp))
                for name in ('nWAIGONG_DEF', 'nNEIGONG_DEF', 'fHitRate',
                             'fCriticalHitRate', 'fCriticalHitTimes'):
                    self.assertEqual(result['original_definition']['attributes'][name], attrs[name])
                self.assertGreater(npc(result).stats.external_attack[0], 0)

    def test_capture_trees_rewards_and_other_dungeon_rows_remain_unchanged(self):
        reward_context = dict(plane_id=41002,
                              yulingong=dict(wood=dict(phase='complete', reward_tier='high')))
        excluded = list({row['template_id']: row for row in self.wood
                         if row['template_id'] in (2692001, 2692002)}.values())
        excluded.extend((yulingong.wood_reward_row(reward_context), content(10940)['bosses'][0]))
        self.assertEqual({row['template_id'] for row in excluded[:2]}, {2692001, 2692002})
        for row in excluded:
            with self.subTest(template=row['template_id']):
                before = copy.deepcopy(row)
                result = combat.apply_npc_row(row)
                self.assertIsNot(result, row)
                self.assertEqual(result, before)
                self.assertEqual(row, before)

    def test_output_attributes_are_detached_and_runtime_resources_are_unchanged(self):
        catalog = resources()
        attrs = catalog['maps']['1']['43001']['npcs'][str(self.regular['template_id'])]['attributes']
        source = copy.deepcopy(attrs)
        row = copy.deepcopy(self.regular)
        row['original_definition']['attributes'] = attrs
        before = copy.deepcopy(row)
        result = combat.apply_npc_row(row)
        self.assertIsNot(result, row)
        self.assertIsNot(result['original_definition'], row['original_definition'])
        self.assertIsNot(result['original_definition']['attributes'], attrs)
        result['original_definition']['attributes']['nWAIGONG_ATK_MIN'] = '999'
        self.assertEqual(row, before)
        self.assertEqual(attrs, source)

    def test_base_completion_is_idempotent_and_precedes_affix_multipliers(self):
        base = combat.apply_npc_row(self.regular)
        self.assertEqual(combat.apply_npc_row(base), base)
        changed = affixes.apply_npc_row(base, [220231, 220251])
        fighter = npc(changed)
        self.assertEqual(fighter.max_hp, 3300)
        self.assertEqual(fighter.stats.external_attack, (330, 495))
        self.assertEqual(combat.apply_npc_row(changed), changed)
        self.assertEqual(changed['node_buffs'], (*self.regular['node_buffs'], 780140, 780190))

    def test_actual_regular_and_wood_boss_basic_attacks_damage_existing_character_profile(self):
        profile = load_profiles(130, career_id=5)[5]
        defender = player_from_profile(profile, (1 << 48) | 1)
        boss = next(row for row in self.wood if row['template_id'] == 2692003)
        for raw in (self.regular, boss):
            with self.subTest(template=raw['template_id']):
                before = copy.deepcopy(raw)
                base = combat.apply_npc_row(raw)
                enhanced = affixes.apply_npc_row(base, [220231, 220251])
                fighters = [npc(row) for row in (raw, base, enhanced)]
                quotes = [quote_npc_attack(raw['basic_attack_skill'], fighter, defender,
                                          policy=POLICY, rng=NS(random=lambda: .5), incoming=True)
                          for fighter in fighters]
                self.assertEqual(quotes[0]['damage'], 0)
                self.assertGreater(quotes[1]['damage'], 0)
                self.assertGreater(quotes[2]['damage'], quotes[1]['damage'])
                self.assertLess(quotes[2]['damage'], defender.max_hp)
                self.assertGreater(quotes[1]['hits'][0]['raw_damage'], 0)
                self.assertEqual(fighters[1].max_hp, base['max_hp'])
                self.assertEqual(fighters[2].max_hp, enhanced['max_hp'])
                self.assertEqual(raw, before)

    def test_all_runtime_maps_produce_nonzero_combat_attacks_except_capture_trees(self):
        catalog = resources()
        defender = player_from_profile(load_profiles(130, career_id=5)[5], (1 << 48) | 1)
        map_count = row_count = capture_count = combat_count = 0
        templates = set()
        damage_range = []
        candidates = {}

        def check_combat_row(row, route, plane):
            with self.subTest(route=route, plane=plane, slot=row['boss_id'],
                              template=row['template_id']):
                fighter = npc(row)
                external, internal = fighter.stats.external_attack, fighter.stats.internal_attack
                self.assertGreater(external[0] + internal[0], 0)
                self.assertGreater(external[1] + internal[1], 0)
                self.assertGreater(fighter.max_hp, 0)
                self.assertEqual(fighter.max_hp, row['max_hp'])
                self.assertEqual(fighter.max_hp,
                                 int(row['original_definition']['attributes']['nMAX_HP']))
                quote = quote_npc_attack(row['basic_attack_skill'], fighter, defender,
                                         policy=POLICY, rng=NS(random=lambda: .5), incoming=True)
                self.assertGreater(quote['damage'], 0)
                damage_range.append(quote['damage'])
            templates.add(row['template_id'])

        for route, scenes in catalog['maps'].items():
            for plane, scene in scenes.items():
                for group in scene.get('groups', ()):
                    offset = 0
                    for member in group['templates']:
                        if group['total'] and member['rate'] > 0:
                            candidates.setdefault(member['template_id'], (route, plane, scene, offset))
                            offset += member['rate']
                ctx = dict(id=123, map_id=scene['activity_map_id'], plane_id=int(plane),
                           yulingong=dict(level=int(route), node_id=scene['node_id'], wave=0))
                rows = yulingong.battle_rows(ctx)
                with self.subTest(route=route, plane=plane):
                    self.assertTrue(rows)
                    if 'groups' in scene:
                        self.assertEqual(len(rows), sum(group['total'] for group in scene['groups']))
                        self.assertEqual({row['wave'] for row in rows},
                                         {group['wave'] for group in scene['groups'] if group['total']})
                map_count += 1
                row_count += len(rows)
                for row in rows:
                    if row['template_id'] in yulingong.WOOD_CAPTURE_TEMPLATES:
                        capture_count += 1
                        continue
                    check_combat_row(row, route, plane)
                    combat_count += 1
        sampled_templates = len(templates)
        missing = sorted(set(candidates) - templates)
        for template in missing:
            route, plane, scene, offset = candidates[template]
            ctx = dict(id=123, map_id=scene['activity_map_id'], plane_id=int(plane),
                       yulingong=dict(level=int(route), node_id=scene['node_id'], wave=0))
            rng = yulingong.random.Random(123)
            # 只控制加权选择，令未抽中的真实候选经过完整生产构造、基础补全和词缀路径。
            with patch.object(yulingong.random, 'Random', return_value=rng), \
                    patch.object(rng, 'randrange', side_effect=lambda total: min(offset, total - 1)):
                rows = yulingong.battle_rows(ctx)
            selected = [row for row in rows if row['template_id'] == template]
            self.assertTrue(selected, (route, plane, template))
            check_combat_row(selected[0], route, plane)
        wood_templates = {point['template_id'] for event in catalog['wood_events'].values()
                          for point in event['points'].values() if point['template_id'] == 2692003}
        self.assertEqual(templates, set(candidates) | wood_templates)
        self.assertEqual(map_count, sum(len(scenes) for scenes in catalog['maps'].values()))
        self.assertEqual(row_count, capture_count + combat_count)
        self.assertGreater(capture_count, 0)
        self.assertGreater(combat_count, 0)
        print('runtime combat coverage:', dict(maps=map_count, rows=row_count,
              capture_rows=capture_count, combat_rows=combat_count,
              sampled_templates=sampled_templates, targeted_candidates=len(missing),
              combat_templates=len(templates), damage_min=min(damage_range),
              damage_max=max(damage_range)))


if __name__ == '__main__':
    unittest.main()
