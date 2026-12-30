import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from static.yulingong import build_catalog as builder


CATALOG = json.loads(Path(__file__).with_name('runtime.json').read_text(encoding='utf8'))


class YulingongCatalogTests(unittest.TestCase):
    def test_routes_preserve_difficulty_and_final_branch_identity(self):
        self.assertEqual(CATALOG['schema'], 'yulingong-source-catalog-v4')
        self.assertEqual(CATALOG['route_levels']['1'], 1)
        self.assertEqual(CATALOG['route_levels']['102'], 11)
        self.assertEqual(CATALOG['maps']['11']['45001']['node_id'], 3501)
        self.assertEqual(CATALOG['maps']['102']['45001']['node_id'], 3502)
        self.assertEqual(CATALOG['maps']['110']['45001']['node_id'], 3510)

    def test_first_node_resolves_to_its_authored_plane_and_all_respawn_groups(self):
        scene = CATALOG['maps']['1']['43001']
        self.assertEqual((scene['activity_map_id'], scene['scene_map_id'],
                          scene['plane_id'], scene['transfer_id']),
                         (43001, 13977, 43001, 43001))
        self.assertEqual(scene['node_id'], 1)
        self.assertEqual(len(scene['groups']), 12)
        self.assertEqual(sum(group['total'] for group in scene['groups']), 170)
        self.assertEqual({group['wave'] for group in scene['groups']}, {0})

    def test_entry_coordinates_follow_the_transfer_table_for_each_element(self):
        expected = {
            '41004': (121128, 234652, 22595, 180.0),
            '43001': (208639, 293454, 65372, 0.0),
            '43003': (208639, 293454, 65372, 0.0),
            '40050': (164557, 145426, 29314, 0.0),
        }
        for route_id, plane_id in (('1', '43001'), ('11', '43003'),
                                   ('1', '40050'), ('1', '41004')):
            with self.subTest(route=route_id, plane=plane_id):
                scene = CATALOG['maps'][route_id][plane_id]
                self.assertEqual((scene['entry']['x'], scene['entry']['y'],
                                  scene['entry']['z'], scene['entry']['direction']),
                                 expected[plane_id])

    def test_every_spawn_group_uses_a_source_region_and_resolved_npc_templates(self):
        scene = CATALOG['maps']['1']['43001']
        for group in scene['groups']:
            self.assertIn(group['region']['shape'], ('circle', 'rectangle'))
            self.assertGreater(group['region']['radius'], 0)
            self.assertTrue(group['templates'])
            for member in group['templates']:
                self.assertGreater(member['rate'], 0)
                self.assertIn(str(member['template_id']), scene['npcs'])

    def test_water_respawn_rows_define_twelve_waves_and_gold_boss_groups_follow_guards(self):
        water = CATALOG['maps']['1']['40050']['groups']
        self.assertEqual({group['wave'] for group in water}, set(range(12)))
        gold = CATALOG['maps']['1']['40001']['groups']
        self.assertEqual({group['wave'] for group in gold}, {0, 1})
        self.assertEqual({group['wave'] for group in CATALOG['maps']['1']['43004']['groups']}, {0})

    def test_catalog_records_region_geometry_without_claiming_exact_npc_points(self):
        scene = CATALOG['maps']['1']['43001']
        self.assertIn('no per-NPC spawn points are asserted', scene['spawn_coordinates'])
        self.assertEqual(scene['groups'][0]['region']['id'], 80004)
        self.assertEqual((scene['groups'][0]['region']['x'], scene['groups'][0]['region']['y'],
                          scene['groups'][0]['region']['radius']), (209974, 299022, 300))

    def test_level_topology_resolves_the_first_unlocked_node_to_the_supported_scene(self):
        self.assertEqual(len(CATALOG['node_catalog']), 398)
        self.assertEqual(CATALOG['level_nodes']['1'][0], 1)
        node = CATALOG['node_catalog']['1']
        self.assertEqual((node['PlaneId'], node['TransferId'], node['Locked']),
                         ('43001', '43001', '0'))

    def test_node_npc_buff_lists_are_preserved_from_the_original_table(self):
        self.assertNotIn('NpcBuffList', CATALOG['node_catalog']['17'])
        self.assertEqual(CATALOG['node_catalog']['18']['NpcBuffList'], '780026')
        self.assertEqual(CATALOG['node_catalog']['19']['NpcBuffList'], '780027')
        self.assertEqual(CATALOG['node_catalog']['20']['NpcBuffList'], '780028')

    def test_node_reward_references_and_multipliers_are_preserved(self):
        node = CATALOG['node_catalog']['17']
        self.assertEqual(node['RewardId'], '9701')
        self.assertEqual(node['RandomReward1Id'], '9871;9876;9876;9876;9876')
        self.assertEqual(node['RandomReward2Id'], '9880;9880;9880;9880;9880')
        self.assertEqual(node['MultiDropTime'], '0;28;56')
        self.assertEqual(node['MultiDrop'], '150;200;250')

    def test_fixed_node_rewards_resolve_to_authoritative_common_reward_currency(self):
        self.assertEqual(len(CATALOG['common_rewards']), 57)
        for node in CATALOG['node_catalog'].values():
            reward = CATALOG['common_rewards'][node['RewardId']]
            self.assertEqual(reward['m_nMoneyTypeArray'], [27])
            self.assertEqual(len(reward['m_nMoneyNumArray']), 1)
            self.assertGreater(reward['m_nMoneyNumArray'][0], 0)
            self.assertFalse(reward['m_nItemIdArray'])

    def test_node_combat_modifiers_and_forge_thresholds_are_preserved(self):
        wood = CATALOG['node_catalog']['17']
        self.assertEqual((wood['AffixGroupId'], wood['AffixNumWeight']),
                         ('220101', '65;30;5;0;0;0'))
        self.assertEqual((wood['basicZhanLi'], wood['NpcNumDeco']), ('40950', '-15'))
        self.assertEqual((wood['zyBuffStr'], wood['xrBuffStr']),
                         ('怪物伤害增加5%', '怪物伤害减少4%'))
        first = CATALOG['node_catalog']['1']
        self.assertEqual((first['FirstPassForgeScore'], first['PassForgeScore']),
                         ('10', '10;15;20'))

    def test_node_affix_groups_resolve_weighted_source_definitions(self):
        catalog = CATALOG['affix_catalog']
        groups = catalog['groups']
        definitions = catalog['definitions']
        self.assertEqual(catalog['source_tables']['groups'], {
            'table_class': 'YulingongMapAffixGroupTable', 'source_row_count': 168})
        self.assertEqual(catalog['source_tables']['affixes'], {
            'table_class': 'YulingongMapAffixTable', 'source_row_count': 314})
        node_group_ids = {node['AffixGroupId'] for node in CATALOG['node_catalog'].values()
                          if node.get('AffixGroupId')}
        self.assertEqual(set(groups), node_group_ids)
        self.assertEqual(len(groups), 28)
        self.assertEqual(len(definitions), 128)

        referenced_affixes = set()
        for node in CATALOG['node_catalog'].values():
            group_id = node.get('AffixGroupId')
            if group_id:
                self.assertIn(group_id, groups)
                self.assertTrue(node['AffixNumWeight'])
        for group_id, group in groups.items():
            with self.subTest(group=group_id):
                ids = [value.strip() for value in group['AffixId'].split(';') if value.strip()]
                weights = [value.strip() for value in group['AffixWeight'].split(';') if value.strip()]
                self.assertEqual(len(ids), len(weights))
                self.assertEqual(group['weighted_affixes'], [
                    {'affix_id': affix_id, 'weight': int(weight)}
                    for affix_id, weight in zip(ids, weights)])
                referenced_affixes.update(ids)
        self.assertEqual(set(definitions), referenced_affixes)
        for affix_id, definition in definitions.items():
            self.assertEqual(definition['Id'], affix_id)
            self.assertTrue(definition['AffixName'])

        node = CATALOG['node_catalog']['17']
        self.assertEqual(node['AffixGroupId'], '220101')
        group = groups[node['AffixGroupId']]
        self.assertEqual(len(group['weighted_affixes']), 37)
        self.assertEqual(group['weighted_affixes'][0], {'affix_id': '220011', 'weight': 10})
        self.assertIn('MutuallyExclusiveGroupId', definitions['220011'])

    def test_every_route_advertises_only_complete_source_backed_scenes(self):
        for route_id, slots in CATALOG['level_nodes'].items():
            with self.subTest(route=route_id):
                scenes = CATALOG['maps'][route_id]
                expected_planes = {CATALOG['node_catalog'][str(node_id)]['PlaneId']
                                   for node_id in slots if node_id}
                self.assertEqual(set(scenes), expected_planes)
                for plane_id, scene in scenes.items():
                    self.assertIn(scene['node_id'], slots)
                    self.assertEqual(CATALOG['node_catalog'][str(scene['node_id'])]['PlaneId'], plane_id)
                    if 'event_id' in scene:
                        self.assertIn(plane_id, CATALOG['wood_events'])
                    else:
                        self.assertTrue(scene['groups'])
                        self.assertTrue(scene['npcs'])


class YulingongProgressionCatalogTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads(builder.TABLES.read_text(encoding='utf8'))
        self.forge = copy.deepcopy(next(table for table in self.document
                                       if table['table_class'] == 'YulingongForgeTable'))
        self.seasons = [copy.deepcopy(table) for table in self.document
                        if table['table_class'] == 'YulingongSeasonTable']

    def test_all_six_forge_levels_preserve_every_original_field(self):
        levels = builder.forge_levels(self.document)
        self.assertEqual(CATALOG['forge_levels'], levels)
        self.assertEqual(list(levels), ['1', '2', '3', '4', '5', '6'])
        self.assertEqual(levels, {row['attr']['iForgeLevel']: row['attr']
                                 for row in self.forge['rows']})
        self.assertEqual([row['iNeedScoreToUpGrade'] for row in levels.values()],
                         ['0', '270', '900', '1890', '3240', '4950'])
        self.assertEqual([row['iForgeCuiLianRate'] for row in levels.values()],
                         ['30', '36', '44', '52', '62', '75'])
        self.assertEqual(levels['6']['iForgeCuiLianAddLevel'], '3')
        for level in levels.values():
            self.assertTrue(all(type(value) is str for value in level.values()))
            for element, template in zip(('Jin', 'Mu', 'Shui', 'Huo', 'Tu'),
                                          ('19805', '19806', '19807', '19808', '19809')):
                self.assertEqual(level[f'iForgeCostItem_{element}'], template)

    def test_forge_consistent_candidates_ignore_partial_tables(self):
        partial = copy.deepcopy(self.forge)
        partial['rows'].pop()
        partial['rows'][0]['attr']['fixture_only'] = 'partial'
        duplicate = copy.deepcopy(self.forge)
        duplicate['rows'].reverse()
        self.assertEqual(builder.forge_levels([partial, self.forge, duplicate]),
                         builder.forge_levels([self.forge]))

    def test_conflicting_forge_candidates_are_rejected_in_both_orders(self):
        altered = copy.deepcopy(self.forge)
        altered['rows'][-1]['attr']['iForgeMaterial_Jin'] = 'conflicting-source-value'
        for candidates in ([self.forge, altered], [altered, self.forge]):
            with self.subTest(original_first=candidates[0] is self.forge):
                with self.assertRaisesRegex(ValueError, 'YulingongForgeTable.*冲突'):
                    builder.forge_levels(candidates)

    def test_season_variants_preserve_each_source_identity_and_every_raw_field(self):
        variants = builder.season_catalog_variants(self.document)
        self.assertEqual(CATALOG['season_catalog_variants'], variants)
        self.assertNotIn('season_catalog', CATALOG)
        self.assertEqual(len(variants), 2)
        indices = [i for i, table in enumerate(self.document)
                   if table['table_class'] == 'YulingongSeasonTable']
        self.assertEqual([variant['source']['document_index'] for variant in variants], indices)
        self.assertEqual(len({variant['source']['table_sha256'] for variant in variants}), 2)
        for index, variant in zip(indices, variants):
            with self.subTest(source_index=index):
                source = variant['source']
                table = self.document[index]
                self.assertEqual(source['file'], builder.TABLES.name)
                self.assertEqual(source['metadata'],
                                 {key: value for key, value in table.items() if key != 'rows'})
                self.assertEqual(source['table_sha256'], hashlib.sha256(json.dumps(
                    table, ensure_ascii=False, sort_keys=True).encode('utf8')).hexdigest())
                self.assertEqual(list(variant['seasons']), ['1', '2', '3', '4', '5', '6'])
                self.assertEqual(variant['seasons'],
                                 {row['attr']['Id']: row['attr'] for row in table['rows']})
                self.assertTrue(all(type(value) is str
                                    for row in variant['seasons'].values() for value in row.values()))
                final = variant['seasons']['6']
                self.assertEqual(final['bHasFinalGame'], 'TRUE')
                self.assertEqual(final['iMaxLevelMasterNode'],
                                 '3501;3502;3503;3504;3505;3506;3507;3508;3509;3510')
                self.assertEqual(final['iTeamNpcBuff'], '780020;780021;780022;780023;780024;')
        self.assertEqual([variant['seasons']['6']['StartTime'] for variant in variants],
                         ['2026;06;29;10;00;00', '2026;06;18;10;00;00'])

    def test_season_variants_ignore_partial_candidates_and_keep_distinct_sources(self):
        table = self.seasons[0]
        partial = copy.deepcopy(table)
        partial['rows'].pop()
        duplicate = copy.deepcopy(table)
        duplicate['obj_name'] = 'fixture-source'
        duplicate['rows'].reverse()
        variants = builder.season_catalog_variants([partial, table, duplicate])
        self.assertEqual([variant['source']['document_index'] for variant in variants], [1, 2])
        self.assertEqual(variants[0]['seasons'], variants[1]['seasons'])
        self.assertEqual(variants[1]['source']['metadata']['obj_name'], 'fixture-source')
        self.assertNotEqual(variants[0]['source']['table_sha256'],
                            variants[1]['source']['table_sha256'])
        self.assertEqual(builder.season_catalog_conflicts(variants), {})

    def test_all_season_conflicts_are_exposed_in_either_source_order(self):
        expected = {
            '1': ['ClientUIEndTime', 'EndTime', 'StartTime', 'iSeasonReward', 'iSeasonRewardTime'],
            '2': ['StartTime'],
            '3': ['ClientUIEndTime', 'EndTime', 'StartTime', 'bShowEndTime', 'iSeasonRewardTime'],
            '4': ['ClientUIEndTime', 'EndTime', 'StartTime', 'iSeasonRewardTime'],
            '5': ['ClientUIEndTime', 'EndTime', 'StartTime', 'iSeasonRewardTime'],
            '6': ['StartTime'],
        }
        self.assertEqual(CATALOG['season_catalog_conflicts'], expected)
        for candidates in (self.seasons, list(reversed(self.seasons))):
            with self.subTest(original_first=candidates[0] is self.seasons[0]):
                variants = builder.season_catalog_variants(candidates)
                self.assertEqual(builder.season_catalog_conflicts(variants), expected)
                self.assertEqual([variant['seasons'] for variant in variants], [
                    {row['attr']['Id']: row['attr'] for row in table['rows']}
                    for table in candidates])

    def test_missing_records_duplicate_keys_and_missing_fields_are_rejected(self):
        for table, extract, missing_field in (
                (self.forge, builder.forge_levels, 'iForgeCostItem_Mu'),
                (self.seasons[0], builder.season_catalog_variants, 'iTiliRefreshInterval')):
            for fault, message in (('missing_record', '缺少被引用的记录: .*6'),
                                   ('duplicate_key', '含重复'), ('missing_field', '缺少字段')):
                with self.subTest(table=table['table_class'], fault=fault):
                    invalid = copy.deepcopy(table)
                    if fault == 'missing_record':
                        invalid['rows'].pop()
                    elif fault == 'duplicate_key':
                        invalid['rows'].append(copy.deepcopy(invalid['rows'][0]))
                    else:
                        del invalid['rows'][0]['attr'][missing_field]
                    with self.assertRaisesRegex(ValueError, message):
                        extract([invalid])
                    if table['table_class'] == 'YulingongSeasonTable' and fault != 'missing_record':
                        with self.assertRaisesRegex(ValueError, message):
                            extract([table, invalid])
            with self.assertRaisesRegex(ValueError, '缺少被引用的记录'):
                extract([])


if __name__ == '__main__':
    unittest.main()
