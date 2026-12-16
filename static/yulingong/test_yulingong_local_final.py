"""终局纯内存验收：真实runtime节点、NPC属性适配与普攻报价；不启动Coordinator。"""
import copy
import json
import os
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from native_dungeon_damage import (POLICY, Combatant, CombatStats,
                                   npc_from_node, quote_npc_attack)
from native_dungeon_runtime import actor_id
from yulingong_catalog import resources
from yulingong_combat import apply_npc_row as local_base
import yulingong_final as final


def real_row(route_id, node_id, template_id=None):
    catalog = resources()
    node = catalog['node_catalog'][str(node_id)]
    scene = catalog['maps'][str(route_id)][node['PlaneId']]
    npcs = (catalog['wood_events'][node['PlaneId']]['npcs']
            if 'event_id' in scene else scene['npcs'])
    if template_id is None:
        template_id = next(member['template_id'] for group in scene['groups']
                           for member in group['templates'] if member['rate'] > 0)
    attrs = dict(npcs[str(template_id)]['attributes'])
    return dict(boss_id=1, template_id=template_id, name=attrs['szName'],
                level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']),
                node_buffs=tuple(int(n) for n in node.get('NpcBuffList', '').split(';') if n),
                original_definition=dict(attributes=attrs), basic_attack_skill=62105)


def fighter(row):
    dingli = int(row['original_definition']['attributes'].get('nMAX_DINGLI', 0))
    return npc_from_node(dict(actor=actor_id(123, row['boss_id']), row=row,
        hp=(row['max_hp'], row['max_hp']), dingli=(dingli, dingli), physical=(0, 0, 0, 0)))


class YulingongLocalFinalTests(unittest.TestCase):
    def test_optional_defaults_are_fresh_and_read_only(self):
        local = {'nodes': {'1': {'attempts': 4}}, 'receipts': {}}
        before = copy.deepcopy(local)
        info = final.node_info(local, 11, 3501)
        self.assertEqual(info, dict(affixes=[], boss_value=0, highest_score=0, best_run=None))
        info['affixes'].append(220842)
        self.assertEqual(final.snapshot(local, 11, 3501),
                         dict(route_id=11, node_id=3501, affixes=[], boss_value=0))
        self.assertEqual(local, before)
        a = final.initial()
        a['x'] = 1
        self.assertEqual(final.initial(), {})
        final.validate_final({})

    def test_all_real_final_routes_and_node_groups_use_only_executable_candidates(self):
        catalog = resources()
        routes = [int(k) for k, v in catalog['route_levels'].items() if v == 11]
        self.assertEqual(routes, [11, *range(102, 111)])
        checked = 0
        for route_id in routes:
            for node_id in filter(None, catalog['level_nodes'][str(route_id)]):
                with self.subTest(route=route_id, node=node_id):
                    node = catalog['node_catalog'][str(node_id)]
                    definitions = catalog['affix_catalog']['definitions']
                    expected = tuple(int(item['affix_id'])
                        for item in catalog['affix_catalog']['groups'][node['AffixGroupId']]['weighted_affixes']
                        if item['weight'] > 0
                        and definitions[item['affix_id']]['Type'] == 'E_MAP_AFFIX_MONSTER_BUFF'
                        and int(definitions[item['affix_id']]['BuffId']) in final._NPC_EFFECTS)
                    self.assertEqual(final.candidates(route_id, node_id), expected)
                    self.assertIn(len(expected), (3, 4))
                    local = {}
                    final.configure(local, route_id, node_id, list(expected), 100)
                    final.validate_final(local['final'])
                    checked += 1
        self.assertEqual(checked, 60)

    def test_route_and_node_identity_are_checked_without_unlock_or_save_mutation(self):
        local = {}
        for route_id, node_id in ((1, 1), (10, 316), (12, 3501), ('11', 3501),
                                  (True, 3501), (11, 0), (11, 3502), (102, 3501),
                                  (11, '3501'), (11, True)):
            with self.subTest(route=route_id, node=node_id):
                with self.assertRaises(ValueError):
                    final.configure(local, route_id, node_id, [], 0)
                self.assertEqual(local, {})
        self.assertTrue(final.candidates(102, 3502))

    def test_boss_value_and_list_boundary_rejections_leave_local_unchanged(self):
        local = {'final': {}, 'nodes': {'sentinel': 1}}
        before = copy.deepcopy(local)
        for value in (-1, 101, 2**31, True, 1.5, '10', None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'boss_value'):
                    final.configure(local, 11, 3501, [], value)
                self.assertEqual(local, before)
        for ids in (None, (), {}, '220842', [220842] * 41):
            with self.subTest(ids=ids):
                with self.assertRaisesRegex(ValueError, '40'):
                    final.configure(local, 11, 3501, ids, 0)
                self.assertEqual(local, before)

    def test_duplicate_unknown_unimplemented_and_wrong_node_affixes_are_rejected(self):
        for ids in ([220842, 220842], [True], ['220842'], [999999],
                    [220801], [220231], [220872]):
            with self.subTest(ids=ids):
                local = {}
                with self.assertRaises(ValueError):
                    final.configure(local, 11, 3501, ids, 0)
                self.assertEqual(local, {})
        self.assertIn(220872, final.candidates(11, 359))
        self.assertNotIn(220872, final.candidates(11, 3501))

    def test_existing_symmetric_group_and_one_way_exclusion_rules_are_enforced(self):
        definitions = resources()['affix_catalog']['definitions']
        original = copy.deepcopy({k: definitions[k] for k in ('220821', '220842')})
        changes = [
            {'220821': dict(original['220821'], MutuallyExclusiveGroupId='77'),
             '220842': dict(original['220842'], MutuallyExclusiveGroupId='77')},
            {'220821': dict(original['220821'], MutuallyExclusiveGroupId='77'),
             '220842': dict(original['220842'], MutuallyExclusiveGroupList='77')},
        ]
        for changed in changes:
            with patch.dict(definitions, changed):
                for ids in ([220821, 220842], [220842, 220821]):
                    local = {}
                    with self.assertRaisesRegex(ValueError, '互斥'):
                        final.configure(local, 11, 3501, ids, 0)
                    self.assertEqual(local, {})
        self.assertEqual({k: definitions[k] for k in original}, original)

    def test_configure_isolated_by_route_and_never_replaces_other_local_sections(self):
        local = {'nodes': {'343': {'affixes': [220231]}}, 'camps': {'sentinel': 1},
                 'forge': {'pending': {'guid': 7}}, 'receipts': {'sentinel': 2}}
        before = copy.deepcopy(local)
        chosen = [220842]
        returned = final.configure(local, 11, 343, chosen, 0)
        chosen.clear()
        returned['affixes'].clear()
        final.configure(local, 102, 343, [220843], 100)
        self.assertEqual(final.node_info(local, 11, 343)['affixes'], [220842])
        self.assertEqual(final.node_info(local, 102, 343)['affixes'], [220843])
        self.assertEqual({k: v for k, v in local.items() if k != 'final'}, before)
        final.validate_final(local['final'])

    def test_snapshot_survives_later_configure_and_roundtrips_as_json(self):
        local = {}
        final.configure(local, 11, 3501, [220842, 220843], 50)
        run = final.snapshot(local, 11, 3501)
        final.configure(local, 11, 3501, [], 0)
        self.assertEqual(run, dict(route_id=11, node_id=3501, affixes=[220842, 220843], boss_value=50))
        self.assertEqual(json.loads(json.dumps(run)), run)
        run['affixes'].clear()
        self.assertEqual(final.node_info(local, 11, 3501)['affixes'], [])
        default = final.snapshot({}, 11, 3501)
        default['affixes'].append(220842)
        self.assertEqual(final.snapshot({}, 11, 3501)['affixes'], [])

    def test_real_boss_hp_and_attack_change_in_actual_npc_adapter_and_basic_attack(self):
        raw = real_row(11, 3501)
        original = copy.deepcopy(raw)
        base = local_base(raw)
        local = {}
        final.configure(local, 11, 3501, [220842, 220843], 50)
        run = final.snapshot(local, 11, 3501)
        changed = final.apply_npc_row(base, run)
        plain_npc, changed_npc = fighter(base), fighter(changed)
        self.assertEqual(plain_npc.max_hp, 3000)
        self.assertEqual(changed_npc.max_hp, 4950)
        self.assertEqual(changed['original_definition']['attributes']['nMAX_HP'], '4950')
        self.assertEqual(plain_npc.stats.external_attack, (300, 450))
        self.assertEqual(changed_npc.stats.external_attack, (315, 472.5))
        self.assertEqual(changed['node_buffs'], (982202, 982203))
        target = Combatant((1 << 48) | 1, 'player', 60000, 60000, level=150, stats=CombatStats())
        quotes = [quote_npc_attack(62105, npc, target, policy=POLICY,
                                  rng=NS(random=lambda: .5), incoming=True)
                  for npc in (plain_npc, changed_npc)]
        self.assertGreater(quotes[0]['damage'], 0)
        self.assertGreater(quotes[1]['damage'], quotes[0]['damage'])
        self.assertEqual(raw, original)
        self.assertEqual(base['max_hp'], 3000)
        changed['original_definition']['attributes']['nMAX_HP'] = '9'
        self.assertEqual(base['original_definition']['attributes']['nMAX_HP'], '3000')

    def test_empty_selection_preserves_existing_no_affix_battle_row(self):
        base = local_base(real_row(11, 3501))
        before = copy.deepcopy(base)
        result = final.apply_npc_row(base, final.snapshot({}, 11, 3501))
        self.assertEqual(result, before)
        self.assertEqual(fighter(result), fighter(base))
        self.assertIsNot(result, base)
        self.assertIsNot(result['original_definition']['attributes'], base['original_definition']['attributes'])

    def test_boss_hp_value_does_not_increase_normal_mob_hp(self):
        base = local_base(real_row(11, 343))
        self.assertIn(base['original_definition']['attributes']['enumNpcType'], ('ET_NORMAL', 'ET_ELITE'))
        local = {}
        final.configure(local, 11, 343, [], 100)
        self.assertEqual(final.apply_npc_row(base, final.snapshot(local, 11, 343)), base)

    def test_capture_trees_remain_identical_and_wood_boss_receives_real_effects(self):
        local = {}
        final.configure(local, 11, 359, [220872], 100)
        run = final.snapshot(local, 11, 359)
        for template in (2692001, 2692002):
            with self.subTest(template=template):
                tree = real_row(11, 359, template)
                before = copy.deepcopy(tree)
                self.assertEqual(final.apply_npc_row(tree, run), before)
                self.assertEqual(tree, before)
        boss = local_base(real_row(11, 359, 2692003))
        self.assertEqual(boss['original_definition']['attributes']['enumNpcType'], 'ET_ELITE')
        changed = final.apply_npc_row(boss, run)
        self.assertEqual(fighter(changed).max_hp, boss['max_hp'] * 3)
        self.assertIn(982215, changed['node_buffs'])

    def test_hp_percent_rounds_down_caps_int32_and_respects_restored_base_values(self):
        local = {}
        final.configure(local, 11, 3501, [], 1)
        run = final.snapshot(local, 11, 3501)
        for hp, expected in ((101, 102), (2**31 - 1, 2**31 - 1)):
            base = local_base(real_row(11, 3501))
            base['max_hp'] = hp
            base['original_definition']['attributes']['nMAX_HP'] = str(hp)
            changed = final.apply_npc_row(base, run)
            self.assertEqual(changed['max_hp'], expected)
            self.assertEqual(changed['original_definition']['attributes']['nMAX_HP'], str(expected))
            self.assertEqual(base['max_hp'], hp)

    def test_wins_use_frozen_selection_and_keep_monotonic_highest_and_best_run(self):
        local = {}
        final.configure(local, 11, 3501, [220842, 220843], 50)
        run = final.snapshot(local, 11, 3501)
        final.configure(local, 11, 3501, [], 0)
        result = final.record_victory(local, run)
        self.assertEqual(result, dict(score=70, highest_score=70,
            best_run=dict(affixes=[220842, 220843], boss_value=50, score=70), improved=True))
        self.assertEqual(final.node_info(local, 11, 3501)['affixes'], [])
        before = copy.deepcopy(local)
        self.assertFalse(final.record_victory(local, run)['improved'])
        self.assertFalse(final.record_victory(local, final.snapshot(local, 11, 3501))['improved'])
        self.assertEqual(local, before)
        result['best_run']['affixes'].clear()
        self.assertEqual(local, before)
        final.configure(local, 11, 3501, [220821, 220842, 220843], 100)
        better = final.record_victory(local, final.snapshot(local, 11, 3501))
        self.assertEqual(better['highest_score'], 130)
        self.assertTrue(better['improved'])
        self.assertEqual(better['best_run']['score'], 130)
        final.validate_final(json.loads(json.dumps(local['final'])))

    def test_training_never_initializes_or_replaces_record_and_zero_win_is_valid(self):
        local = {}
        run = final.snapshot(local, 11, 3501)
        self.assertFalse(final.record_victory(local, run, training=True)['improved'])
        self.assertEqual(local, {})
        self.assertTrue(final.record_victory(local, run)['improved'])
        final.validate_final(local['final'])
        before = copy.deepcopy(local)
        stronger = dict(run, affixes=[220842], boss_value=100)
        self.assertFalse(final.record_victory(local, stronger, training=True)['improved'])
        self.assertEqual(local, before)
        with self.assertRaises(ValueError):
            final.record_victory(local, run, training=1)
        self.assertEqual(local, before)

    def test_persistence_validator_rejects_bad_keys_fields_types_and_forged_scores(self):
        local = {}
        final.configure(local, 11, 3501, [220842], 1)
        final.record_victory(local, final.snapshot(local, 11, 3501))
        good = local['final']
        invalid = [[], None, {3501: good['11:3501']}, {'011:3501': good['11:3501']},
                   {'11:03501': good['11:3501']}, {'１１:3501': good['11:3501']},
                   {'1:1': good['11:3501']}, {'11:3502': good['11:3501']},
                   {'11:3501': {}}, {'11:3501': dict(good['11:3501'], extra=0)}]
        for field, value in (('affixes', [220842, 220842]), ('boss_value', True),
                             ('highest_score', True), ('highest_score', -1),
                             ('highest_score', 501), ('best_run', None),
                             ('best_run', {}), ('best_run', dict(affixes=[], boss_value=0, score=11)),
                             ('best_run', dict(affixes=[220842], boss_value=1, score=True)),
                             ('best_run', dict(affixes=[220842], boss_value=1, score=12))):
            invalid.append({'11:3501': dict(good['11:3501'], **{field: value})})
        for value in invalid:
            with self.subTest(value=value):
                before = copy.deepcopy(value)
                with self.assertRaises(ValueError):
                    final.validate_final(value)
                self.assertEqual(value, before)
        final.validate_final(good)

    def test_panel_snapshot_lists_every_real_final_node_and_exact_candidates_without_initializing_state(self):
        state = NS(travel={})
        before = copy.deepcopy(state)
        view = final.panel_snapshot(state)
        self.assertEqual(set(view), {'policy', 'rules', 'max_affixes', 'boss_value_range', 'routes'})
        self.assertEqual(view['policy'], 'local-yulingong-final-v1')
        self.assertIn('本地', view['rules'])
        self.assertEqual((view['max_affixes'], view['boss_value_range']), (40, [0, 100]))
        self.assertEqual([r['route_id'] for r in view['routes']], [11, *range(102, 111)])
        count = 0
        for route in view['routes']:
            route_id = route['route_id']
            self.assertEqual([n['node_id'] for n in route['nodes']],
                             list(filter(None, resources()['level_nodes'][str(route_id)])))
            for node in route['nodes']:
                self.assertEqual(set(node), {'node_id', 'title', 'candidates', 'affixes',
                                             'boss_value', 'highest_score', 'best_run'})
                self.assertEqual(node['candidates'], list(final.candidates(route_id, node['node_id'])))
                self.assertEqual((node['affixes'], node['boss_value'], node['highest_score'], node['best_run']),
                                 ([], 0, 0, None))
                count += 1
        self.assertEqual(count, 60)
        self.assertEqual(json.loads(json.dumps(view, ensure_ascii=False)), view)
        self.assertEqual(state, before)

    def test_panel_snapshot_exposes_current_selection_and_best_history_as_detached_route_scoped_values(self):
        local = {}
        final.configure(local, 11, 343, [220842], 20)
        final.record_victory(local, final.snapshot(local, 11, 343))
        final.configure(local, 11, 343, [220843], 0)
        final.configure(local, 102, 343, [], 100)
        state = NS(travel={'yulingong': {'local': local}})
        before = copy.deepcopy(state)
        view = final.panel_snapshot(state)
        first = view['routes'][0]['nodes'][0]
        other = view['routes'][1]['nodes'][0]
        self.assertEqual((first['affixes'], first['boss_value'], first['highest_score']), ([220843], 0, 30))
        self.assertEqual(first['best_run'], dict(affixes=[220842], boss_value=20, score=30))
        self.assertEqual((other['affixes'], other['boss_value'], other['highest_score']), ([], 100, 0))
        first['affixes'].clear()
        first['best_run']['affixes'].clear()
        first['candidates'].clear()
        view['boss_value_range'][1] = -1
        self.assertEqual(state, before)
        self.assertTrue(final.panel_snapshot(state)['routes'][0]['nodes'][0]['candidates'])

    def test_invalid_snapshot_does_not_change_local_or_row(self):
        local = {}
        base = local_base(real_row(11, 3501))
        before = copy.deepcopy(base)
        good = final.snapshot(local, 11, 3501)
        for bad in (None, {}, dict(good, extra=1), dict(good, route_id=1),
                    dict(good, node_id=3502), dict(good, affixes=[220842, 220842]),
                    dict(good, boss_value=101)):
            with self.subTest(run=bad):
                with self.assertRaises(ValueError):
                    final.record_victory(local, bad)
                with self.assertRaises(ValueError):
                    final.apply_npc_row(base, bad)
                self.assertEqual(local, {})
                self.assertEqual(base, before)


@unittest.skipUnless(os.environ.get('YULINGONG_FINAL_HOST') == '1',
                     '终局宿主专项须显式启用；待主线程gm_final/schema/入场/胜利接线后运行')
class YulingongFinalHostTransactionTests(unittest.TestCase):
    """显式启用才初始化真实临时Coordinator；不伪造通关解锁或战斗结果。

    配置事务复用 LocalCoordinatorFixture；真实终局入场还需要通过合法流程已解锁
    route11大统领的临时fixture。默认fixture从空进度开始，该用例明确skip，
    不能把skip算作终局通关验证，也不以seed_progress填入通关节点。
    """

    def setUp(self):
        # 延迟导入，默认纯模块测试和面板快照不加载Coordinator资源。
        from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
        guard = patch('gm_core.backup_store')
        guard.start()
        self.addCleanup(guard.stop)
        self.host = LocalCoordinatorFixture()
        self.addCleanup(self.host.doCleanups)
        self.host.setUp()
        self.sequence = 0
        self._ready()

    def _ready(self):
        f = self.host
        if not f.c.scene_ready:
            f.game.load(f.c, f.c.travel.location['map_id'])
        self.assertTrue(f.store.path.resolve().is_relative_to(f.game.fixture.f.root.resolve()))

    def _command(self, **changes):
        result = dict(action='yulingong_final', operation='configure',
                      route_id=11, node_id=3501, affix_ids=[220842, 220843], boss_value=50)
        result.update(changes)
        return result

    def _call(self, command, request_id=None):
        if request_id is None:
            self.sequence += 1
            request_id = format(self.sequence, '032x')
        result, packets = self.host.c.yulingong.gm_final(command, request_id)
        self.assertIsInstance(result, dict)
        self.assertIsInstance(packets, list)
        self.assertTrue(all(isinstance(packet, bytes) for packet in packets))
        self.assertEqual(self.host.store.state.gm_history[request_id]['command'], command)
        self.host.assert_saved()
        return request_id, result, packets

    def test_host_gm_configure_receipt_replay_and_reconnect_preserve_config_without_cost(self):
        f = self.host
        command = self._command()
        items, wallets = copy.deepcopy(f.store.state.items), copy.deepcopy(f.store.state.wallets)
        receipt_id, result, _ = self._call(command)
        record = copy.deepcopy(f.store.state.travel['yulingong']['local']['final']['11:3501'])
        self.assertEqual((record['affixes'], record['boss_value'], record['highest_score'], record['best_run']),
                         ([220842, 220843], 50, 0, None))
        self.assertEqual((f.store.state.items, f.store.state.wallets), (items, wallets))
        before = f.snapshot()
        self.assertEqual(self._call(command, receipt_id)[1], result)
        f.assert_unchanged(before)
        scene = f.relog()
        f.game.load(f.c, scene['map_id'])
        self._ready()
        before = f.snapshot()
        self.assertEqual(self._call(command, receipt_id)[1], result)
        f.assert_unchanged(before)
        self.assertEqual(f.store.state.travel['yulingong']['local']['final']['11:3501'], record)

    def test_host_same_request_id_cannot_be_reused_for_another_configuration(self):
        f = self.host
        receipt_id, _, _ = self._call(self._command())
        before = f.snapshot()
        with self.assertRaises(ValueError):
            self._call(self._command(boss_value=51), receipt_id)
        f.assert_unchanged(before)

    def test_host_invalid_selection_is_rejected_before_save_or_receipt(self):
        f = self.host
        for changes in (dict(affix_ids=[220842, 220842]), dict(affix_ids=[220801]),
                        dict(affix_ids=[220872]), dict(boss_value=101),
                        dict(boss_value=True), dict(route_id=1, node_id=1)):
            with self.subTest(changes=changes):
                before = f.snapshot()
                with self.assertRaises(ValueError):
                    self._call(self._command(**changes))
                f.assert_unchanged(before)

    def test_host_disk_failure_rolls_back_config_and_gm_receipt_then_retry_commits_once(self):
        f = self.host
        command, request_id = self._command(), 'f' * 32
        before = f.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('final host disk failure')):
            with self.assertRaisesRegex(OSError, 'final host disk failure'):
                self._call(command, request_id)
        f.assert_unchanged(before)
        self.assertNotIn(request_id, f.store.state.gm_history)
        self._call(command, request_id)
        committed = f.snapshot()
        self._call(command, request_id)
        f.assert_unchanged(committed)

    def test_host_legal_final_entry_freezes_snapshot_and_real_cast_victory_records_score_once(self):
        from native_dungeon_units import position
        from static.dungeons.test_dungeon_runtime import request as cast_request
        from yulingong_catalog import challenge_node
        import yulingong_protocol as wire

        f = self.host
        cleared = f.store.state.travel['yulingong']['cleared_nodes']
        if challenge_node(11, 6, 5, cleared) is None:
            self.skipTest('需要合法流程解锁route11大统领的临时fixture；不seed通关解锁')
        self._call(self._command())
        expected = dict(route_id=11, node_id=3501, affixes=[220842, 220843], boss_value=50)
        packets = f.send(wire.CHALLENGE, struct.pack('>4iB', 11, 5, 4, 0, 0))
        reply = f.reply(packets, wire.CHALLENGE_REPLY)
        self.assertEqual(struct.unpack_from('>4iQ', reply, 12), (11, 5, 4, 0, f.actor))
        context = copy.deepcopy(f.store.state.travel['instance'])
        self.assertEqual(context['yulingong']['final'], expected)
        f.arrive(context)
        f.relog()
        f.game.load(f.c, context['map_id'])
        self.assertEqual(f.store.state.travel['instance']['yulingong']['final'], expected)
        runtime = f.c._dungeon_runtime()
        self.assertEqual(len(runtime.rows), 1)
        self.assertEqual(runtime.rows[0]['max_hp'], 4950)
        self.assertEqual(fighter(runtime.rows[0]).stats.external_attack, (315, 472.5))
        finish_packets = []
        for index in range(120):
            if runtime.context['phase'] == 'complete':
                break
            row = runtime.rows[0]
            f.game.sample(f.c, row['position']['x'] - 2000, row['position']['y'], context['map_id'])
            for _ in range(6):
                f.c.poll_replies()
                if runtime.dungeon_units:
                    break
            self.assertEqual(len(runtime.dungeon_units), 1)
            unit = next(iter(runtime.dungeon_units.values()))
            f.game.clock.advance(2)
            f.game.wall_clock.advance(2)
            physical, _ = position(unit, f.game.clock())
            f.game.sample(f.c, physical[0] - 100, physical[1], context['map_id'])
            replies = f.c.handle_request(0x172, cast_request(17100001, 9000 + index,
                                         unit['actor'], actor=f.actor))
            self.assertTrue(f.c.active[0].entry_skills.last_result['accepted'])
            f.game.clock.advance(1)
            f.game.wall_clock.advance(1)
            replies.extend(f.c.poll_replies())
            replies.extend(f.c.poll_replies())
            finish_packets.extend(packet for packet in replies
                                  if int.from_bytes(packet[4:8], 'big') == wire.FINISH)
        self.assertEqual(runtime.context['phase'], 'complete', '120次真实施法内未完成终局首领')
        self.assertEqual(len(runtime.context['dead']), 1)
        self.assertTrue(finish_packets)
        data = f.store.state.travel['yulingong']['local']['final']['11:3501']
        self.assertEqual(data['highest_score'], 70)
        self.assertEqual(data['best_run'], dict(affixes=[220842, 220843], boss_value=50, score=70))
        f.assert_saved()
        before = copy.deepcopy(data)
        for _ in range(4):
            f.c.poll_replies()
        self.assertEqual(f.store.state.travel['yulingong']['local']['final']['11:3501'], before)
        f.quit(runtime.context)
        f.assert_saved()


if __name__ == '__main__':
    unittest.main()
