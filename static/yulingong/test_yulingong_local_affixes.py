"""纯内存验证本地洗炼费用、挑战计数及真实战斗数值，无存档/客户端操作。"""
import copy
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from native_items import EquipmentItem, NormalItem
from native_dungeon_damage import (POLICY, Combatant, CombatStats, npc_from_content,
                                   npc_from_node, quote_npc_attack)
from story_dialogue import SceneWave
import yulingong_affixes as affixes
import native_yulingong as yulingong
from yulingong_catalog import resources


def draft(items=(), cleared=()):
    return NS(items=list(items), travel={'yulingong': {
        'stamina': 100, 'stamina_at': 100, 'cleared_nodes': list(cleared),
        'forge_total_score': 0, 'local': {'nodes': {}, 'camps': {},
            'forge': {'pending': None, 'items': {}, 'roll': 0}, 'receipts': {}}}})


REQUEST = dict(level=1, camp_pos=1, node_pos=1)


def battle_context(camp_pos, node_pos):
    node, scene = yulingong.challenge_node(1, camp_pos, node_pos, [17])
    return dict(id=123, map_id=scene['activity_map_id'], plane_id=scene['plane_id'], hp={},
                yulingong=dict(level=1, node_id=int(node['Id']), wave=0))


class YulingongLocalAffixesTests(unittest.TestCase):
    def test_node_info_defaults_without_initializing_optional_local(self):
        travel = {'yulingong': {'cleared_nodes': []}}
        before = copy.deepcopy(travel)
        info = affixes.node_info(travel, 1)
        self.assertEqual(info, dict(attempts=0, quality=0, affixes=[]))
        info['affixes'].append(220231)
        self.assertEqual(affixes.node_info({}, 1)['affixes'], [])
        self.assertEqual(travel, before)

    def test_admitted_counts_nontraining_only_and_preserves_other_local_sections(self):
        proposed = draft()
        before = copy.deepcopy(proposed)
        affixes.admitted(proposed, 1, True)
        self.assertEqual(proposed, before)
        for count in range(1, 4):
            self.assertEqual(affixes.admitted(proposed, 1, False)['attempts'], count)
        nodes = proposed.travel['yulingong']['local']['nodes']
        self.assertEqual(nodes['1'], dict(attempts=3, refreshes=0, quality=0, affixes=[]))
        self.assertEqual(proposed.items, [])
        self.assertEqual(proposed.travel['yulingong']['local']['forge'], before.travel['yulingong']['local']['forge'])
        affixes.validate_nodes(nodes)

    def test_admitted_stops_at_int32_max_and_training_does_not_increment(self):
        proposed = draft()
        nodes = proposed.travel['yulingong']['local']['nodes']
        nodes['1'] = dict(attempts=2**31 - 2, refreshes=0, quality=0, affixes=[])
        self.assertEqual(affixes.admitted(proposed, 1, False)['attempts'], 2**31 - 1)
        affixes.validate_nodes(nodes)
        before = copy.deepcopy(proposed)
        self.assertEqual(affixes.admitted(proposed, 1, True)['attempts'], 2**31 - 1)
        self.assertEqual(proposed, before)
        with self.assertRaisesRegex(ValueError, 'int32'):
            affixes.admitted(proposed, 1, False)
        self.assertEqual(proposed, before)

    def test_recon_charges_first_then_repeat_material_and_preserves_attempts(self):
        proposed = draft([NormalItem(19201, 1, 2, 0), NormalItem(19202, 2, 2, 1)])
        affixes.admitted(proposed, 1, False)
        first = affixes.recon(proposed, REQUEST)
        self.assertEqual([item.count for item in proposed.items], [1, 2])
        second = affixes.recon(proposed, REQUEST)
        self.assertEqual([item.count for item in proposed.items], [1, 1])
        self.assertEqual(first['attempts'], second['attempts'])
        self.assertEqual(second['attempts'], 1)
        self.assertNotEqual(first['affixes'], second['affixes'])
        self.assertEqual(proposed.travel['yulingong']['local']['nodes']['1']['refreshes'], 2)
        self.assertEqual(set(second), {'attempts', 'quality', 'affixes'})
        affixes.validate_nodes(proposed.travel['yulingong']['local']['nodes'])
        second['affixes'].clear()
        self.assertTrue(affixes.node_info(proposed.travel, 1)['affixes'])

    def test_single_item_is_removed_and_bound_stack_is_consumed_first(self):
        unbound = NormalItem(19201, 1, 5, 0)
        bound = NormalItem(19201, 2, 1, 8, flags=1)
        other = NormalItem(100, 3, 7, 2)
        proposed = draft([unbound, bound, other])
        affixes.recon(proposed, REQUEST)
        self.assertEqual(proposed.items, [unbound, other])

    def test_missing_or_wrong_material_does_not_mutate_draft(self):
        for items in ([], [NormalItem(19202, 1, 2, 0)],
                      [NormalItem(19201, 1, 2, 0, container=3)],
                      [NormalItem(19201, 1, 2, 0, subtype=1)],
                      [EquipmentItem(19201, 1, 0, 10)]):
            with self.subTest(items=items):
                proposed = draft(items)
                before = copy.deepcopy(proposed)
                with self.assertRaisesRegex(ValueError, '19201'):
                    affixes.recon(proposed, REQUEST)
                self.assertEqual(proposed, before)

    def test_repeat_never_substitutes_first_material(self):
        proposed = draft([NormalItem(19201, 1, 3, 0)])
        affixes.recon(proposed, REQUEST)
        before = copy.deepcopy(proposed)
        with self.assertRaisesRegex(ValueError, '19202'):
            affixes.recon(proposed, REQUEST)
        self.assertEqual(proposed, before)

    def test_recon_stops_at_int32_max_before_rolling_or_spending(self):
        proposed = draft([NormalItem(19202, 1, 2, 0)])
        nodes = proposed.travel['yulingong']['local']['nodes']
        nodes['1'] = dict(attempts=7, refreshes=2**31 - 2, quality=0, affixes=[])
        result = affixes.recon(proposed, REQUEST)
        self.assertEqual(nodes['1']['refreshes'], 2**31 - 1)
        self.assertEqual(result['attempts'], 7)
        self.assertEqual(proposed.items[0].count, 1)
        affixes.validate_nodes(nodes)
        before = copy.deepcopy(proposed)
        with patch.object(affixes, '_roll', return_value=(0, [220231])) as roll:
            with self.assertRaisesRegex(ValueError, 'int32'):
                affixes.recon(proposed, REQUEST)
            roll.assert_not_called()
        self.assertEqual(proposed, before)

    def test_recon_rejects_expired_and_future_timed_materials_without_mutation(self):
        for refreshes, template in ((0, 19201), (1, 19202)):
            for expiry in (1, 2**31 - 1):
                with self.subTest(refreshes=refreshes, expire_time=expiry):
                    proposed = draft([NormalItem(template, 1, 2, 0, expire_time=expiry)])
                    proposed.travel['yulingong']['local']['nodes']['1'] = dict(
                        attempts=7, refreshes=refreshes, quality=0, affixes=[])
                    before = copy.deepcopy(proposed)
                    with patch.object(affixes, '_roll', return_value=(0, [220231])) as roll:
                        with self.assertRaisesRegex(ValueError, '永久'):
                            affixes.recon(proposed, REQUEST)
                        roll.assert_not_called()
                    self.assertEqual(proposed, before)

    def test_recon_uses_permanent_stack_instead_of_bound_timed_stack(self):
        for refreshes, template in ((0, 19201), (1, 19202)):
            with self.subTest(refreshes=refreshes):
                timed = NormalItem(template, 1, 2, 0, flags=1, expire_time=2**31 - 1)
                permanent = NormalItem(template, 2, 2, 1)
                proposed = draft([timed, permanent])
                proposed.travel['yulingong']['local']['nodes']['1'] = dict(
                    attempts=7, refreshes=refreshes, quality=0, affixes=[])
                affixes.recon(proposed, REQUEST)
                self.assertEqual(proposed.items, [timed, NormalItem(template, 2, 1, 1)])
                self.assertEqual(proposed.travel['yulingong']['local']['nodes']['1']['refreshes'],
                                 refreshes + 1)

    def test_locked_and_invalid_coordinates_reject_without_spending(self):
        for request in (dict(REQUEST, node_pos=2), dict(REQUEST, camp_pos=0),
                        dict(REQUEST, level=999), dict(REQUEST, node_pos=True)):
            with self.subTest(request=request):
                proposed = draft([NormalItem(19201, 1, 2, 0)])
                before = copy.deepcopy(proposed)
                with self.assertRaisesRegex(ValueError, '未解锁'):
                    affixes.recon(proposed, request)
                self.assertEqual(proposed, before)
        proposed = draft([NormalItem(19201, 1, 1, 0)], cleared=[1])
        self.assertTrue(affixes.recon(proposed, dict(REQUEST, node_pos=2))['affixes'])

    def test_deterministic_sequence_changes_and_uses_executable_runtime_ids(self):
        original = draft([NormalItem(19201, 1, 1, 0), NormalItem(19202, 2, 100, 1)])
        left, right = copy.deepcopy(original), copy.deepcopy(original)
        previous = []
        for refresh in range(30):
            a, b = affixes.recon(left, REQUEST), affixes.recon(right, REQUEST)
            self.assertEqual(a, b)
            self.assertNotEqual(a['affixes'], previous)
            self.assertTrue(0 <= a['quality'] <= 4)
            self.assertLessEqual(len(a['affixes']), 40)
            self.assertEqual(len(a['affixes']), len(set(a['affixes'])))
            for buff in affixes.npc_buffs(a['affixes']):
                self.assertIn(buff, affixes._NPC_EFFECTS)
            previous = a['affixes']
        self.assertEqual(left, right)

    def test_master_without_group_and_final_branch_zero_weights_are_playable(self):
        catalog = resources()
        all_nodes = [int(key) for key in catalog['node_catalog']]
        for req, node in ((dict(level=1, camp_pos=6, node_pos=5), 21),
                          (dict(level=102, camp_pos=6, node_pos=5), 3502)):
            with self.subTest(req=req):
                proposed = draft([NormalItem(19201, 1, 1, 0)], cleared=all_nodes)
                result = affixes.recon(proposed, req)
                self.assertTrue(result['affixes'])
                self.assertIn(str(node), proposed.travel['yulingong']['local']['nodes'])

    def test_every_connected_route_slot_can_refresh_twice_with_real_materials(self):
        catalog = resources()
        all_nodes = [int(key) for key in catalog['node_catalog']]
        for route, slots in catalog['level_nodes'].items():
            for index, node_id in enumerate(slots):
                if not node_id:
                    continue
                camp, pos = divmod(index, 5)
                req = dict(level=int(route), camp_pos=camp + 1, node_pos=pos + 1)
                with self.subTest(route=route, node=node_id):
                    proposed = draft([NormalItem(19201, 1, 1, 0),
                                      NormalItem(19202, 2, 1, 1)], cleared=all_nodes)
                    first = affixes.recon(proposed, req)
                    second = affixes.recon(proposed, req)
                    self.assertTrue(first['affixes'])
                    self.assertNotEqual(first['affixes'], second['affixes'])
                    self.assertEqual(proposed.items, [])
                    affixes.validate_nodes(proposed.travel['yulingong']['local']['nodes'])

    def test_validate_nodes_rejects_bad_keys_fields_types_and_bounds(self):
        valid = dict(attempts=0, refreshes=0, quality=0, affixes=[])
        affixes.validate_nodes({})
        affixes.validate_nodes({'1': dict(valid, quality=4, affixes=[220231] * 40)})
        invalid = [[], {1: valid}, {'999999': valid}, {'01': valid}, {'1': []},
                   {'1': {**valid, 'extra': 0}}, {'1': {'attempts': 0}}]
        for field in ('attempts', 'refreshes', 'quality'):
            for value in (-1, True, 1.0, '1', None):
                invalid.append({'1': dict(valid, **{field: value})})
        for value in (5, 100):
            invalid.append({'1': dict(valid, quality=value)})
        for value in ((), [220231] * 41, [True], [-1], [0], [999999], ['220231']):
            invalid.append({'1': dict(valid, affixes=value)})
        for nodes in invalid:
            with self.subTest(nodes=nodes), self.assertRaises(ValueError):
                affixes.validate_nodes(nodes)

    def test_validate_nodes_enforces_int32_count_bounds(self):
        valid = dict(attempts=2**31 - 1, refreshes=2**31 - 1, quality=0, affixes=[])
        affixes.validate_nodes({'1': valid})
        for field in ('attempts', 'refreshes'):
            for value in (2**31, 2**63):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, 'int32'):
                    affixes.validate_nodes({'1': dict(valid, **{field: value})})

    def test_business_failures_and_oserror_leave_items_and_nodes_untouched(self):
        proposed = draft([NormalItem(19201, 1, 2, 0)])
        before = copy.deepcopy(proposed)
        for error in (ValueError('no candidates'), OSError('read failure')):
            with self.subTest(error=error), patch.object(affixes, '_roll', side_effect=error):
                with self.assertRaises(type(error)):
                    affixes.recon(proposed, REQUEST)
                self.assertEqual(proposed, before)
        with patch.object(affixes, 'resources', side_effect=OSError('runtime read failure')):
            with self.assertRaises(OSError):
                affixes.npc_buffs([220231])

    def test_npc_buffs_filter_actor_types_and_deduplicate_ids(self):
        self.assertEqual(affixes.npc_buffs([220011, 220111, 220301, 220203, 220231, 220251]),
                         (780140, 780190))
        self.assertEqual(affixes.npc_buffs(()), ())
        for ids in ([True], [-1], [999999], [220231] * 41):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                affixes.npc_buffs(ids)

    def test_stats_hook_changes_real_combat_stats_without_mutating_base(self):
        base = CombatStats(external_attack=(100, 200), internal_attack=(50, 100),
                           external_defense=100, internal_defense=80,
                           fengmang_defense=100, hit_rate=1, crit_rate=0, crit_damage=1.5)
        result = affixes.apply_npc_stats(base, [220231, 220221, 220261, 220291])
        self.assertEqual(result.external_attack, (110, 220))
        self.assertEqual(result.internal_attack, (55, 110))
        self.assertEqual(result.fengmang_defense, 108)
        self.assertAlmostEqual(result.crit_damage, 1.65)
        self.assertEqual(result.crit_rate, .1)
        self.assertEqual(base.external_attack, (100, 200))
        self.assertEqual(affixes.apply_npc_stats(base, []), base)

    def test_row_hook_changes_spawn_hp_and_real_damage_adapter_inputs(self):
        row = dict(max_hp=1000, node_buffs=(920011,), level=120,
                   original_definition={'attributes': {
                       'nMAX_HP': '1000', 'nLevel': '120', 'nWAIGONG_ATK_MIN': '100',
                       'nWAIGONG_ATK_MAX': '200', 'nNEIGONG_ATK_MIN': '50',
                       'nNEIGONG_ATK_MAX': '100', 'nWAIGONG_DEF': '100',
                       'nNEIGONG_DEF': '80', 'fCriticalHitRate': '0'}})
        before = copy.deepcopy(row)
        ids = [220231, 220251, 220291]
        changed = affixes.apply_npc_row(row, ids)
        self.assertEqual(row, before)
        self.assertEqual(changed['max_hp'], 1100)
        self.assertEqual(changed['original_definition']['attributes']['nMAX_HP'], '1100')
        self.assertEqual(changed['node_buffs'], (920011, 780140, 780190, 780110))
        npc = npc_from_content(changed, (2 << 48) | 1, position=(0, 0, 0, 0))
        self.assertEqual((npc.hp, npc.max_hp), (1100, 1100))
        self.assertEqual(npc.stats.external_attack, (110, 220))
        self.assertEqual(npc.stats.crit_rate, .1)
        base = npc_from_content(row, npc.actor_id, position=npc.position)
        target = Combatant((1 << 48) | 1, 'player', 1000000, 1000000,
                           level=120, position=npc.position)
        quotes = [quote_npc_attack(62105, source, target, policy=POLICY,
                                  rng=NS(random=lambda: .5), incoming=True)
                  for source in (base, npc)]
        self.assertEqual([quote['damage'] for quote in quotes], [225, 247])
        self.assertEqual([quote['hits'][0]['raw_damage'] for quote in quotes], [225, 247.5])
        self.assertEqual(target.hp, 1000000)

    def test_native_battle_rows_affixes_reach_spawned_npc_stats_and_buff_packets(self):
        ids = [220211, 220231, 220251, 220261, 220291]
        expected_buffs = (780121, 780140, 780190, 780200, 780110)
        for camp, pos in ((1, 1), (5, 2)):
            with self.subTest(camp=camp, node=pos):
                context = battle_context(camp, pos)
                before = copy.deepcopy(context)
                baseline = yulingong.battle_rows(context)
                modified = copy.deepcopy(context)
                modified['yulingong']['affixes'] = ids.copy()
                changed = yulingong.battle_rows(modified)
                self.assertEqual(context, before)
                self.assertEqual(modified['yulingong']['affixes'], ids)
                self.assertEqual(yulingong.battle_rows(context), baseline)
                self.assertEqual(len(changed), len(baseline))
                if camp == 5:
                    self.assertEqual(changed, yulingong.wood_battle_rows(modified))
                    self.assertEqual({row['template_id'] for row in changed},
                                     {2692001, 2692002, 2692003})
                else:
                    self.assertTrue(any(new['max_hp'] > old['max_hp']
                                        for old, new in zip(baseline, changed)))
                originals = {row['boss_id']: row for row in baseline}
                selected = list({row['template_id']: row for row in changed}.values())
                owners = []
                # 仅替换地形应答及持久化提交；建怪、NPC适配和Buff包均使用生产实现。
                for rows in ([originals[row['boss_id']] for row in selected], selected):
                    answer = dict(scene=7, points=[dict(key=str(row['boss_id']), ok=True,
                                                       wire_z=100, physical_z=0) for row in rows])
                    owner = NS(context=context, instance=context['id'], scene=7,
                               mall=NS(actor=(1 << 48) | 1), clock=lambda: 10,
                               store=NS(state=NS(travel={'instance': copy.deepcopy(context)})),
                               terrain=NS(request=Mock(return_value=1), take=Mock(return_value=answer)),
                               _commit=Mock())
                    wave = SceneWave(owner, 0)
                    self.assertEqual(wave.spawn(rows, 100), [])
                    self.assertEqual(len(wave.spawn(rows, 100)), 2 * len(rows))
                    owner._commit.assert_called_once()
                    self.assertEqual(owner.store.state.travel['instance']['hp'], {})
                    owners.append(owner)
                self.assertTrue(owners[1].dungeon_units)
                for actor, node in owners[1].dungeon_units.items():
                    old = owners[0].dungeon_units[actor]
                    base, npc = npc_from_node(old), npc_from_node(node)
                    self.assertEqual(npc.max_hp, min(2**31 - 1, base.max_hp * 11 // 10))
                    self.assertEqual(node['hp'], (npc.max_hp, npc.max_hp))
                    self.assertEqual(node['row']['original_definition']['attributes']['nMAX_HP'],
                                     str(npc.max_hp))
                    for name in ('external_attack', 'internal_attack'):
                        for before_value, after_value in zip(getattr(base.stats, name), getattr(npc.stats, name)):
                            self.assertAlmostEqual(after_value, before_value * 1.1)
                    self.assertAlmostEqual(npc.stats.hit_rate, base.stats.hit_rate + .08)
                    self.assertAlmostEqual(npc.stats.crit_rate, base.stats.crit_rate + .1)
                    self.assertAlmostEqual(npc.stats.crit_damage, base.stats.crit_damage * 1.1)
                    self.assertEqual(npc.position, base.position)
                    original_packets = yulingong.npc_spawn_buffs(actor, old['row'])
                    packets = yulingong.npc_spawn_buffs(actor, node['row'])
                    self.assertEqual(packets[:len(original_packets)], original_packets)
                    self.assertEqual(len(packets), len(original_packets) + len(expected_buffs))
                    for index, (buff, packet) in enumerate(zip(expected_buffs, packets[len(original_packets):])):
                        self.assertEqual(struct.unpack_from('>IIIQi', packet),
                                         (len(packet), 0x161, 0x161, actor, 1))
                        self.assertEqual(struct.unpack_from('>IQIBIHB', packet, 24),
                                         (buff, actor, 0x594c4720 + len(original_packets) + index,
                                          1, 0, 1, 0))
                target = Combatant((1 << 48) | 1, 'player', 1000000, 1000000,
                                   level=npc.level, position=npc.position)
                quotes = [quote_npc_attack(62105, source, target, policy=POLICY,
                                          rng=NS(random=lambda: .5), incoming=True)
                          for source in (base, npc)]
                self.assertGreater(quotes[1]['hits'][0]['hit_chance'], quotes[0]['hits'][0]['hit_chance'])
                self.assertAlmostEqual(quotes[1]['hits'][0]['crit_chance'],
                                       quotes[0]['hits'][0]['crit_chance'] + .1)

    def test_missing_and_empty_affixes_preserve_legacy_native_rows_stats_and_buffs(self):
        for camp, pos in ((1, 1), (5, 2)):
            with self.subTest(camp=camp, node=pos):
                context = battle_context(camp, pos)
                before = copy.deepcopy(context)
                with patch.object(affixes, 'apply_npc_row', side_effect=lambda row, ids: row):
                    legacy = yulingong.battle_rows(context)
                without_affixes = yulingong.battle_rows(context)
                context['yulingong']['affixes'] = []
                empty_affixes = yulingong.battle_rows(context)
                del context['yulingong']['affixes']
                self.assertEqual(context, before)
                self.assertTrue(legacy)
                self.assertEqual(without_affixes, legacy)
                self.assertEqual(empty_affixes, legacy)
                actor = (2 << 48) | 1
                for rows in (without_affixes, empty_affixes):
                    self.assertEqual(npc_from_content(rows[0], actor, position=(0, 0, 0, 0)),
                                     npc_from_content(legacy[0], actor, position=(0, 0, 0, 0)))
                    self.assertEqual(yulingong.npc_spawn_buffs(actor, rows[0]),
                                     yulingong.npc_spawn_buffs(actor, legacy[0]))


if __name__ == '__main__':
    unittest.main()
