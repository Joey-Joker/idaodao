"""257可选本地metadata与256临时Store无损升级；不启动Coordinator。"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]

import native_purchase_store as purchase_store
import native_yulingong_hunyuan as hunyuan_host
import travel_state
import yulingong_cycles as cycles
import yulingong_final as final
import yulingong_growth as growth
import yulingong_gear as gear
import yulingong_history as history
import yulingong_hunyuan as hunyuan
import yulingong_plans as plans
import yulingong_season as season
import yulingong_state as state
from native_items import EquipmentItem, NormalItem
from native_dungeon_runtime import actor_id
from static import test_native_shenbing as fixture
from static.yulingong.test_yulingong_local_state import challenge_context, packet_hex
from yulingong_catalog import node_at, resources, scene as yulingong_scene


def final_context(*, route=11, phase='active', training=False):
    context = challenge_context(phase=phase, training=training)
    node = node_at(route, 1, 1)
    scene = yulingong_scene(route, int(node['PlaneId']))
    context.update(plane_id=scene['plane_id'], map_id=scene['activity_map_id'])
    context['location']['map_id'] = scene['activity_map_id']
    context['yulingong'].update(level=route, node_id=int(node['Id']),
                               wave=scene['groups'][0]['wave'])
    context['yulingong']['final'] = final.snapshot({}, route, int(node['Id']))
    return context


def hunyuan_context(*, phase='loading', layer=1, drop_index=0, now=None, result=None):
    if now is None:
        now = hunyuan.catalog()['season']['starts_at']
    context = challenge_context(phase=phase)
    del context['yulingong']
    context.update(id=2**64 - 1, map_id=20501, plane_id=20501, created=now)
    context['location']['map_id'] = 20501
    context['hunyuan'] = dict(layer=layer, drop_index=drop_index, result=result)
    return context


def start_hunyuan(proposed, *, phase='loading', drop_index=0, now=None):
    local = state.ensure_local(proposed.travel)
    local['hunyuan'] = hunyuan.initial()
    context = hunyuan_context(phase=phase, drop_index=drop_index, now=now)
    waves = [[actor_id(context['id'], index)] for index in range(1, hunyuan.WAVES + 1)]
    hunyuan.challenge(proposed, 1, drop_index, now=context['created'],
                      instance_id=context['id'], waves=waves)
    proposed.travel['instance'] = context
    return context


def hunyuan_reservation(context, amount):
    return dict(location=copy.deepcopy(context['origin']), history={}, instance=context,
                pending=dict(token='b' * 64, scope='instance_enter', previous_instance=None,
                             origin=copy.deepcopy(context['origin']),
                             target=copy.deepcopy(context['location']), costs={},
                             teleport_id=0, skip_cd=0, yulingong_stamina=amount))


class YulingongCampaignStateTests(unittest.TestCase):
    def test_versions_and_ensure_campaign_preserve_the_original_four_fields(self):
        self.assertEqual(state.LOCAL_SAVE_VERSION, 256)
        self.assertEqual(state.CAMPAIGN_SAVE_VERSION, 257)
        self.assertGreaterEqual(purchase_store.VERSION, state.CAMPAIGN_SAVE_VERSION)
        travel = {}
        local = state.ensure_local(travel)
        self.assertEqual(set(local), {'nodes', 'camps', 'forge', 'receipts'})
        local['forge']['roll'] = 3
        original = copy.deepcopy(local)
        self.assertIs(state.ensure_campaign(travel), local)
        self.assertEqual({key: local[key] for key in original}, original)
        self.assertEqual(local['season'], season.initial())
        self.assertEqual(local['cycles'], cycles.initial())
        self.assertNotIn('final', local)
        self.assertEqual(set(state.local_initial()), set(original))

    def test_ensure_campaign_adds_only_missing_metadata_and_reuses_existing_records(self):
        for existing in ('season', 'cycles', None):
            with self.subTest(existing=existing):
                travel = {}
                local = state.ensure_local(travel)
                if existing == 'season':
                    local['season'] = dict(season.initial(),
                                           observed=dict(highest_level=2, highest_zhanli=345))
                elif existing == 'cycles':
                    local['cycles'] = {}
                    cycles.ensure_cycle(SimpleNamespace(travel=travel), 1, now=1000,
                                        node_ids=[1, 2, 3, 4, 5, 6], can_reset=True)
                    local['cycles']['1']['boss_failures']['6'] = 2
                previous = copy.deepcopy(local)
                state.ensure_campaign(travel)
                for key, value in previous.items():
                    self.assertEqual(local[key], value)
                season_record, cycle_record = local['season'], local['cycles']
                self.assertIs(state.ensure_campaign(travel), local)
                self.assertIs(local['season'], season_record)
                self.assertIs(local['cycles'], cycle_record)
        a, b = state.ensure_campaign({}), state.ensure_campaign({})
        a['season']['claims']['claim'] = {}
        a['cycles']['1'] = {}
        self.assertEqual(b['season'], season.initial())
        self.assertEqual(b['cycles'], {})

    def test_each_metadata_combination_is_optional_at_257_and_gated_at_256(self):
        fields = dict(season=season.initial(), cycles=cycles.initial(), final=final.initial(),
                      growth=growth.initial(), history=history.initial(),
                      gear=gear.initial(), plans=plans.initial(), hunyuan=hunyuan.initial())
        for mask in range(1 << len(fields)):
            with self.subTest(mask=mask):
                local = state.local_initial()
                local.update({key: copy.deepcopy(value)
                              for i, (key, value) in enumerate(fields.items()) if mask & (1 << i)})
                value = dict(state.initial(1000), local=local)
                before = copy.deepcopy(value)
                state.validate(value, source_version=257)
                self.assertEqual(value, before)
                if mask:
                    with self.assertRaises(ValueError):
                        state.validate(value, source_version=256)
                    with self.assertRaises(ValueError):
                        state.validate_local(local, source_version=256)
                else:
                    state.validate(value, source_version=256)

    def test_real_metadata_validators_are_read_only_and_do_not_run_period_actions(self):
        travel = travel_state.default_progress()
        local = state.ensure_campaign(travel)
        proposed = SimpleNamespace(travel=travel)
        season.observe(proposed, 2, 345)
        growth.add_exp(proposed, 4000)
        local['history'] = history.initial()
        local['gear'] = gear.initial()
        local['plans'] = plans.initial()
        local['hunyuan'] = hunyuan.initial()
        cycles.ensure_cycle(proposed, 1, now=1000, node_ids=[1, 2, 3, 4, 5, 6], can_reset=True)
        final.configure(local, 11, 3501, [], 25)
        before = copy.deepcopy(travel)
        with patch.object(season, 'validate_season', wraps=season.validate_season) as sv, \
                patch.object(cycles, 'validate_cycles', wraps=cycles.validate_cycles) as cv, \
                patch.object(final, 'validate_final', wraps=final.validate_final) as fv, \
                patch.object(growth, 'validate_growth', wraps=growth.validate_growth) as gv, \
                patch.object(history, 'validate_history', wraps=history.validate_history) as hv, \
                patch.object(gear, 'validate_gear', wraps=gear.validate_gear) as gearv, \
                patch.object(plans, 'validate_plans', wraps=plans.validate_plans) as pv, \
                patch.object(hunyuan, 'validate_hunyuan', wraps=hunyuan.validate_hunyuan) as uv, \
                patch.object(season, 'observe', side_effect=AssertionError('observe during validation')), \
                patch.object(season, 'settle', side_effect=AssertionError('settle during validation')), \
                patch.object(cycles, 'ensure_cycle', side_effect=AssertionError('roll during validation')):
            state.validate(travel['yulingong'])
            sv.assert_called_once_with(local['season'])
            cv.assert_called_once_with(local['cycles'])
            fv.assert_called_once_with(local['final'])
            gv.assert_called_once_with(local['growth'])
            hv.assert_called_once_with(local['history'])
            gearv.assert_called_once_with(local['gear'])
            pv.assert_called_once_with(local['plans'])
            uv.assert_called_once_with(local['hunyuan'])
            migrated = travel_state.migrate_progress(travel, 257, actor=fixture.ACTOR, player_hp=280)
        self.assertEqual(travel, before)
        self.assertEqual(migrated, before)
        self.assertIsNot(migrated, travel)

    def test_malformed_metadata_is_rejected_by_each_real_validator(self):
        invalid = [('season', None), ('season', dict(season.initial(), claims={'claim': {}})),
                   ('cycles', []), ('cycles', {'1': {}}),
                   ('final', []), ('final', {'not-a-node': {}}),
                   ('growth', None), ('growth', {}),
                   ('growth', dict(level=True, exp=0, talents={})),
                   ('growth', dict(level=1, exp=-1, talents={})),
                   ('growth', dict(level=100, exp=1, talents={})),
                   ('growth', dict(level=1, exp=0, talents={'1': 1})),
                   ('history', None), ('history', {}),
                   ('history', dict(history.initial(), highest_level=True)),
                   ('history', dict(history.initial(), first_pass={'1': dict(route_id=11, at=1)})),
                   ('history', dict(history.initial(), first_pass={'1': dict(route_id=1, at=True)})),
                   ('gear', None), ('gear', dict(items={}, roll=True)),
                   ('plans', None), ('plans', dict(plans.initial(), selected=1)),
                   ('hunyuan', None), ('hunyuan', dict(hunyuan.initial(), highest_layer=1)),
                   ('extra', {})]
        for field, value in invalid:
            with self.subTest(field=field, value=value):
                local = dict(state.local_initial(), **{field: value})
                with self.assertRaises(ValueError):
                    state.validate(dict(state.initial(), local=local))

    def test_metadata_validator_io_errors_are_not_swallowed(self):
        for field, module, validator in (('season', season, 'validate_season'),
                                         ('cycles', cycles, 'validate_cycles'),
                                         ('final', final, 'validate_final'),
                                         ('growth', growth, 'validate_growth'),
                                         ('history', history, 'validate_history'),
                                         ('gear', gear, 'validate_gear'),
                                         ('plans', plans, 'validate_plans'),
                                         ('hunyuan', hunyuan, 'validate_hunyuan')):
            with self.subTest(field=field):
                local = dict(state.local_initial(), **{field: module.initial()})
                with patch.object(module, validator, side_effect=OSError('campaign schema read')):
                    with self.assertRaisesRegex(OSError, 'campaign schema read'):
                        state.validate(dict(state.initial(), local=local))

    def test_cycle_result_requires_finished_phase_and_matching_training_semantics(self):
        for training in (False, True):
            for phase in ('loading', 'active', 'complete'):
                for result in ('win', 'loss', 'training'):
                    with self.subTest(training=training, phase=phase, result=result):
                        context = challenge_context(training=training, phase=phase)
                        context['yulingong']['cycle_result'] = result
                        before = copy.deepcopy(context)
                        valid = phase == 'complete' and (result == 'training') == training
                        if valid:
                            travel_state.instance(context, source_version=257)
                        else:
                            with self.assertRaises(ValueError):
                                travel_state.instance(context, source_version=257)
                        self.assertEqual(context, before)

    def test_cycle_result_version_gate_and_invalid_values(self):
        context = challenge_context(phase='complete')
        for result in (None, True, 0, [], {}, '', 'won', 'WIN'):
            with self.subTest(result=result):
                context['yulingong']['cycle_result'] = result
                with self.assertRaises(ValueError):
                    travel_state.instance(context, source_version=257)
        context['yulingong']['cycle_result'] = 'win'
        with self.assertRaises(ValueError):
            travel_state.instance(context, source_version=256)
        del context['yulingong']['cycle_result']
        for version in (253, 254, 255, 256, 257):
            travel_state.instance(context, source_version=version)

    def test_record_result_outputs_are_persistable_and_replay_does_not_advance(self):
        for training in (False, True):
            for won in (False, True):
                with self.subTest(training=training, won=won):
                    travel = travel_state.default_progress()
                    local = state.ensure_campaign(travel)
                    proposed = SimpleNamespace(travel=travel)
                    cycles.ensure_cycle(proposed, 1, now=1000,
                                        node_ids=[1, 2, 3, 4, 5, 6], can_reset=True)
                    before_cycles = copy.deepcopy(local['cycles'])
                    travel['instance'] = challenge_context(training=training, phase='complete')
                    result = cycles.record_result(proposed, won=won, boss_id=6, leader_ids=[1, 2, 3, 4, 5])
                    self.assertTrue(result['changed'])
                    self.assertEqual(travel['instance']['yulingong']['cycle_result'],
                                     'training' if training else 'win' if won else 'loss')
                    travel_state.validate(travel, source_version=257)
                    if training:
                        self.assertEqual(local['cycles'], before_cycles)
                    completed = copy.deepcopy(travel)
                    self.assertEqual(cycles.record_result(proposed, won=won, boss_id=6,
                                                         leader_ids=[1, 2, 3, 4, 5]), dict(changed=False))
                    self.assertEqual(travel, completed)
                    self.assertEqual(travel['yulingong']['forge_total_score'], 0)


class YulingongFinalSnapshotStateTests(unittest.TestCase):
    def test_actual_snapshot_is_read_only_and_valid_at_each_instance_phase(self):
        for phase in ('loading', 'active', 'complete'):
            for training in (False, True):
                with self.subTest(phase=phase, training=training):
                    context = final_context(phase=phase, training=training)
                    before = copy.deepcopy(context)
                    with patch.object(final, '_validate_snapshot',
                                      wraps=final._validate_snapshot) as validator:
                        travel_state.instance(context, source_version=257)
                    validator.assert_called_once_with(context['yulingong']['final'])
                    self.assertEqual(context, before)

    def test_snapshot_is_rejected_before_257_but_stays_optional(self):
        context = final_context()
        with self.assertRaises(ValueError):
            travel_state.instance(context, source_version=256)
        del context['yulingong']['final']
        travel_state.instance(context, source_version=256)
        travel_state.instance(context, source_version=257)

    def test_snapshot_rejects_missing_extra_and_malformed_fields(self):
        context = final_context()
        valid = context['yulingong']['final']
        invalid = [None, [], {}, dict(valid, extra=True),
                   *[{key: value for key, value in valid.items() if key != missing}
                     for missing in valid],
                   dict(valid, affixes=''), dict(valid, affixes=[-1]),
                   dict(valid, boss_value=True), dict(valid, boss_value=-1),
                   dict(valid, boss_value=101), dict(valid, route_id=True),
                   dict(valid, node_id=str(valid['node_id']))]
        for run in invalid:
            with self.subTest(run=run):
                rejected = copy.deepcopy(context)
                rejected['yulingong']['final'] = run
                with self.assertRaises(ValueError):
                    travel_state.instance(rejected, source_version=257)

    def test_valid_snapshot_for_another_route_or_node_is_rejected(self):
        context = final_context()
        same_node = context['yulingong']['node_id']
        other_node = next(node_id for node_id in resources()['level_nodes']['11']
                          if node_id and node_id != same_node)
        for run in (final.snapshot({}, 102, same_node), final.snapshot({}, 11, other_node)):
            with self.subTest(run=run):
                final._validate_snapshot(run)
                context['yulingong']['final'] = run
                with self.assertRaisesRegex(ValueError, '当前路线或节点'):
                    travel_state.instance(context, source_version=257)
        ordinary = challenge_context()
        ordinary['yulingong']['final'] = final.snapshot({}, 11, same_node)
        with self.assertRaisesRegex(ValueError, '当前路线或节点'):
            travel_state.instance(ordinary, source_version=257)

    def test_snapshot_stays_independent_from_later_local_configuration(self):
        context = final_context()
        travel = dict(travel_state.default_progress(), instance=context)
        local = state.ensure_local(travel)
        node_id = context['yulingong']['node_id']
        final.configure(local, 11, node_id, [], 10)
        context['yulingong']['final'] = final.snapshot(local, 11, node_id)
        final.configure(local, 11, node_id, [], 80)
        before = copy.deepcopy(travel)
        travel_state.validate(travel, source_version=257)
        self.assertEqual(context['yulingong']['final']['boss_value'], 10)
        self.assertEqual(travel, before)

    def test_snapshot_validation_io_errors_propagate(self):
        with patch.object(final, '_validate_snapshot', side_effect=OSError('final catalog read')):
            with self.assertRaisesRegex(OSError, 'final catalog read'):
                travel_state.instance(final_context(), source_version=257)


class YulingongHunyuanInstanceStateTests(unittest.TestCase):
    def test_run_can_persist_during_loading_and_active_without_mutation(self):
        for phase in ('loading', 'active'):
            with self.subTest(phase=phase):
                proposed = SimpleNamespace(travel=travel_state.default_progress())
                context = start_hunyuan(proposed, phase=phase)
                before = copy.deepcopy(proposed.travel)
                travel_state.validate(proposed.travel, source_version=257)
                self.assertEqual(context['id'], 2**64 - 1)
                self.assertEqual(proposed.travel, before)

    def test_travel_rejects_missing_foreign_wrong_scene_and_finished_run_instances(self):
        proposed = SimpleNamespace(travel=travel_state.default_progress())
        start_hunyuan(proposed)
        for change in ('missing', 'id', 'map', 'plane', 'complete', 'marker', 'layer', 'drop_index'):
            with self.subTest(change=change):
                travel = copy.deepcopy(proposed.travel)
                context = travel['instance']
                if change == 'missing':
                    travel['instance'] = None
                elif change == 'id':
                    context['id'] = 42
                elif change == 'map':
                    context['map_id'] = context['location']['map_id'] = 10012
                elif change == 'plane':
                    context['plane_id'] = 10012
                elif change == 'complete':
                    context['phase'] = 'complete'
                    context['hunyuan']['result'] = 'loss'
                elif change == 'marker':
                    del context['hunyuan']
                else:
                    context['hunyuan'][change] = 2 if change == 'layer' else 1
                with self.assertRaisesRegex(ValueError, '魂渊'):
                    travel_state.validate(travel, source_version=257)

    def test_local_validator_owns_shape_and_travel_validator_owns_instance_binding(self):
        proposed = SimpleNamespace(travel=travel_state.default_progress())
        start_hunyuan(proposed)
        proposed.travel['instance'] = None
        state.validate_local(proposed.travel['yulingong']['local'], source_version=257)
        with self.assertRaisesRegex(ValueError, '魂渊当前挑战与存档实例不匹配'):
            travel_state.validate(proposed.travel, source_version=257)

    def test_finish_failure_releases_binding_for_closed_instance_or_exit(self):
        for exiting in (False, True):
            with self.subTest(exiting=exiting):
                proposed = SimpleNamespace(travel=travel_state.default_progress())
                context = start_hunyuan(proposed, phase='active')
                hunyuan.finish_failure(proposed, instance_id=context['id'])
                context['phase'] = 'complete'
                context['hunyuan']['result'] = 'loss'
                if exiting:
                    proposed.travel['instance'] = None
                travel_state.validate(proposed.travel, source_version=257)
                self.assertIsNone(proposed.travel['yulingong']['local']['hunyuan']['current_run'])


class YulingongHunyuanHostSchemaTests(unittest.TestCase):
    def test_actual_host_validator_handles_all_phases_and_results_read_only(self):
        for phase, result, drop_index in (('loading', None, 0), ('active', None, 1),
                                          ('complete', 'loss', 1), ('complete', 'win', 1),
                                          ('complete', 'training', 0)):
            with self.subTest(phase=phase, result=result):
                context = hunyuan_context(phase=phase, result=result, drop_index=drop_index)
                if result in ('win', 'training'):
                    context['dead'] = [actor_id(context['id'], n) for n in range(1, 11)]
                    context['hp'] = {str(n): [0, 100] for n in context['dead']}
                before = copy.deepcopy(context)
                with patch.object(hunyuan_host, 'validate_context',
                                  wraps=hunyuan_host.validate_context) as validator:
                    travel_state.instance(context, source_version=257)
                    validator.assert_called_once_with(context['hunyuan'], context)
                self.assertEqual(context, before)

    def test_host_marker_is_257_only_and_generic_combat_shapes_validate_first(self):
        with self.assertRaises(ValueError):
            travel_state.instance(hunyuan_context(), source_version=256)
        for field in ('hp', 'dead'):
            with self.subTest(field=field):
                context = hunyuan_context()
                context[field] = None
                with patch.object(hunyuan_host, 'validate_context') as validator:
                    with self.assertRaises(ValueError):
                        travel_state.instance(context, source_version=257)
                    validator.assert_not_called()

    def test_rejects_invalid_marker_scene_locked_mode_and_foreign_combat_evidence(self):
        base = hunyuan_context()
        markers = [None, {}, dict(base['hunyuan'], extra=0),
                   dict(base['hunyuan'], layer=True), dict(base['hunyuan'], layer=0),
                   dict(base['hunyuan'], layer=1000), dict(base['hunyuan'], drop_index=True),
                   dict(base['hunyuan'], drop_index=4), dict(base['hunyuan'], result='loss')]
        invalid = [dict(copy.deepcopy(base), hunyuan=marker) for marker in markers]
        invalid.extend([hunyuan_context(drop_index=2), hunyuan_context(layer=101, drop_index=2),
                        hunyuan_context(phase='complete'),
                        hunyuan_context(phase='complete', result='win', drop_index=0),
                        hunyuan_context(phase='complete', result='training', drop_index=1),
                        hunyuan_context(phase='complete', result='win', drop_index=1)])
        for field in ('map_id', 'plane_id', 'hp', 'dead'):
            context = copy.deepcopy(base)
            context[field] = {'map_id': 10012, 'plane_id': 10012,
                              'hp': {'1': [1, 100]}, 'dead': [1]}[field]
            if field == 'map_id':
                context['location']['map_id'] = context['map_id']
            invalid.append(context)
        for index, context in enumerate(invalid):
            with self.subTest(index=index), self.assertRaises(ValueError):
                travel_state.instance(context, source_version=257)

    def test_pending_previous_instance_uses_host_validator(self):
        previous = hunyuan_context(phase='complete', result='loss')
        travel = hunyuan_reservation(previous, 15)
        del travel['pending']['yulingong_stamina']
        travel['instance'] = None
        travel['pending'].update(scope='instance_exit', previous_instance=previous)
        travel_state.validate(travel, source_version=257)
        previous['hunyuan']['layer'] = False
        with self.assertRaises(ValueError):
            travel_state.validate(travel, source_version=257)

    def test_reservation_matches_frozen_layer_and_drop_cost(self):
        now = hunyuan.catalog()['season']['starts_at'] + 56 * 86400
        for drop_index, expected in ((1, 15), (2, 45), (3, 75)):
            with self.subTest(drop_index=drop_index):
                context = hunyuan_context(drop_index=drop_index, now=now)
                travel = hunyuan_reservation(context, expected)
                before = copy.deepcopy(travel)
                travel_state.validate(travel, source_version=257)
                self.assertEqual(travel, before)
                for amount in (0, True, expected - 1, expected + 1):
                    invalid = copy.deepcopy(travel)
                    invalid['pending']['yulingong_stamina'] = amount
                    with self.subTest(amount=amount), self.assertRaises(ValueError):
                        travel_state.validate(invalid, source_version=257)
                for scope in ('world', 'instance_exit'):
                    invalid = copy.deepcopy(travel)
                    invalid['pending']['scope'] = scope
                    with self.subTest(scope=scope), self.assertRaises(ValueError):
                        travel_state.validate(invalid, source_version=257)

    def test_training_and_unrewarded_layers_cannot_reserve_positive_stamina(self):
        for layer, drop_index in ((1, 0), (101, 0), (101, 1), (999, 1)):
            with self.subTest(layer=layer, drop_index=drop_index):
                travel = hunyuan_reservation(hunyuan_context(layer=layer, drop_index=drop_index), 15)
                with self.assertRaises(ValueError):
                    travel_state.validate(travel, source_version=257)
                del travel['pending']['yulingong_stamina']
                travel_state.validate(travel, source_version=257)

    def test_host_validator_io_errors_propagate(self):
        with patch.object(hunyuan_host, 'validate_context', side_effect=OSError('hunyuan catalog read')):
            with self.assertRaisesRegex(OSError, 'hunyuan catalog read'):
                travel_state.instance(hunyuan_context(), source_version=257)


class YulingongCampaignStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'campaign-role.json'
        self.policies = dict(fixture.POLICIES)
        mall = fixture.TestMall(self.path, items=[NormalItem(100, 40, 7, 0)])
        proposed = copy.deepcopy(mall.store.state)
        proposed.travel['yulingong'] = dict(state.initial(1000), stamina=73,
                                             cleared_nodes=[1, 2], forge_total_score=71)
        local = state.ensure_local(proposed.travel)
        local['nodes']['1'] = dict(attempts=2, refreshes=1, quality=0, affixes=[])
        local['camps']['1:0'] = dict(imprints=[[1, 1]], candidates=[], selected=0, spent=100, roll=1)
        local['forge']['roll'] = 3
        local['receipts']['a' * 64] = [packet_hex(), packet_hex()]
        mall.store._commit(proposed)
        self.expected = copy.deepcopy(mall.store.state)
        self.legacy_document = json.loads(self.path.read_bytes())
        self.legacy_document['version'] = 256
        self.path.write_text(json.dumps(self.legacy_document), encoding='utf8')
        self.legacy_bytes = self.path.read_bytes()

    def reopen(self):
        return fixture.TestMall(self.path, policies=self.policies).store

    def test_actual_256_store_load_and_normal_commit_upgrade_without_losing_any_state(self):
        with patch.object(purchase_store, '_replace_purchase_bytes',
                          wraps=purchase_store._replace_purchase_bytes) as writer:
            restored = self.reopen()
            writer.assert_not_called()
            self.assertEqual(restored.state, self.expected)
            self.assertEqual(self.path.read_bytes(), self.legacy_bytes)
            restored._commit(copy.deepcopy(restored.state))
            self.assertEqual(writer.call_count, 1)
        self.assertEqual(json.loads(self.path.read_bytes()),
                         dict(self.legacy_document, version=purchase_store.VERSION))
        for _ in range(2):
            restored = self.reopen()
            self.assertEqual(restored.state, self.expected)
            self.assertEqual(set(restored.state.travel['yulingong']['local']),
                             {'nodes', 'camps', 'forge', 'receipts'})
            restored._commit(copy.deepcopy(restored.state))
            self.assertEqual(restored.state.travel['yulingong']['forge_total_score'], 71)

    def test_campaign_metadata_and_cycle_receipt_round_trip_with_original_progress(self):
        restored = self.reopen()
        proposed = copy.deepcopy(restored.state)
        local = state.ensure_campaign(proposed.travel)
        season.observe(proposed, 2, 345)
        growth.add_exp(proposed, 4000)
        cycles.ensure_cycle(proposed, 1, now=1000, node_ids=[1, 2, 3, 4, 5, 6], can_reset=True)
        self.assertEqual(local['cycles']['1']['cleared_nodes'], [1, 2])
        final.configure(local, 11, 3501, [], 25)
        proposed.travel['instance'] = challenge_context(phase='complete')
        cycles.record_result(proposed, won=True, boss_id=6, leader_ids=[1, 2, 3, 4, 5])
        history.record_victory(proposed, now=1100)
        self.assertIsNone(local['history']['first_pass']['1']['at'])
        restored._commit(proposed)
        saved = self.path.read_bytes()
        with patch.object(cycles, 'ensure_cycle', side_effect=AssertionError('roll while loading')), \
                patch.object(season, 'observe', side_effect=AssertionError('observe while loading')), \
                patch.object(season, 'settle', side_effect=AssertionError('settle while loading')):
            reloaded = self.reopen()
        self.assertEqual(reloaded.state, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        old_progress = self.expected.travel['yulingong']
        self.assertEqual({key: reloaded.state.travel['yulingong'][key]
                          for key in old_progress if key != 'local'},
                         {key: value for key, value in old_progress.items() if key != 'local'})
        for key, value in old_progress['local'].items():
            self.assertEqual(reloaded.state.travel['yulingong']['local'][key], value)

    def test_current_store_accepts_each_metadata_independently_without_adding_other_keys(self):
        for field, module in (('season', season), ('cycles', cycles), ('final', final),
                              ('growth', growth), ('history', history), ('gear', gear),
                              ('plans', plans), ('hunyuan', hunyuan)):
            with self.subTest(field=field):
                document = copy.deepcopy(self.legacy_document)
                document['version'] = purchase_store.VERSION
                document['travel']['yulingong']['local'][field] = module.initial()
                self.path.write_text(json.dumps(document), encoding='utf8')
                before = self.path.read_bytes()
                restored = self.reopen()
                local = restored.state.travel['yulingong']['local']
                self.assertEqual(set(local), {'nodes', 'camps', 'forge', 'receipts', field})
                self.assertEqual(self.path.read_bytes(), before)

    def test_256_store_rejects_campaign_metadata_without_rewriting_the_file(self):
        for field, module in (('season', season), ('cycles', cycles), ('final', final),
                              ('growth', growth), ('history', history), ('gear', gear),
                              ('plans', plans), ('hunyuan', hunyuan)):
            with self.subTest(field=field):
                document = copy.deepcopy(self.legacy_document)
                document['travel']['yulingong']['local'][field] = module.initial()
                self.path.write_text(json.dumps(document), encoding='utf8')
                before = self.path.read_bytes()
                with self.assertRaises(purchase_store.PurchaseError):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), before)

    def test_final_snapshot_round_trips_and_mismatched_commit_keeps_existing_save(self):
        restored = self.reopen()
        proposed = copy.deepcopy(restored.state)
        proposed.travel['instance'] = final_context()
        restored._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(self.reopen().state, proposed)
        rejected = copy.deepcopy(proposed)
        run = rejected.travel['instance']['yulingong']['final']
        run['route_id'] = 102
        with self.assertRaises(purchase_store.PurchaseError):
            restored._commit(rejected)
        self.assertEqual(restored.state, proposed)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_real_gear_and_selected_shared_plan_round_trip_with_large_guid(self):
        template = next(int(tid) for tid, row in gear.catalog()['cards'].items() if row['slot'] == 1)
        self.policies[template] = purchase_store.ItemPolicy('equipment', 1, 0)
        restored = self.reopen()
        proposed = copy.deepcopy(restored.state)
        guid = 2**53 + 1
        item = EquipmentItem(template, guid, 1, 0)
        proposed.items.append(item)
        proposed.next_guid = guid + 1
        gear.apply(proposed, 'initialize', dict(item_guid=str(guid), bag_pos=1),
                   occupied_guids=restored.inventory_guids(proposed))
        plans.save(proposed, 1, {'card:1': str(guid)}, '临时Store实际战牌')
        plans.load(proposed, 1)
        plans.share(proposed, 1)
        restored._commit(proposed)
        saved = self.path.read_bytes()
        reloaded = self.reopen()
        self.assertEqual(reloaded.state, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        local = reloaded.state.travel['yulingong']['local']
        self.assertIn(str(guid), local['gear']['items'])
        self.assertEqual(local['plans']['entries']['1']['slots']['card:1']['guid'], str(guid))
        self.assertTrue(local['plans']['shared_snapshot']['read_only'])
        self.assertEqual(local['plans']['selected'], 1)

    def test_hunyuan_run_round_trip_and_foreign_instance_commit_rejected(self):
        restored = self.reopen()
        proposed = copy.deepcopy(restored.state)
        context = start_hunyuan(proposed)
        restored._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(self.reopen().state, proposed)
        rejected = copy.deepcopy(proposed)
        rejected.travel['instance']['id'] = 42
        with self.assertRaises(purchase_store.PurchaseError):
            restored._commit(rejected)
        self.assertEqual(restored.state, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        finished = copy.deepcopy(proposed)
        hunyuan.finish_failure(finished, instance_id=context['id'])
        finished.travel['instance'] = None
        restored._commit(finished)
        self.assertEqual(self.reopen().state, finished)

    def test_hunyuan_host_reservation_round_trip_and_failed_commit_preserve_save(self):
        restored = self.reopen()
        proposed = copy.deepcopy(restored.state)
        now = hunyuan.catalog()['season']['starts_at'] + 56 * 86400
        context = start_hunyuan(proposed, drop_index=3, now=now)
        reservation = hunyuan_reservation(context, 75)
        proposed.travel.update(location=reservation['location'], pending=reservation['pending'])
        restored._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(self.reopen().state, proposed)
        for change in ('layer', 'drop_index', 'reservation'):
            with self.subTest(change=change):
                rejected = copy.deepcopy(proposed)
                marker = rejected.travel['instance']['hunyuan']
                if change == 'reservation':
                    marker['drop_index'] = 2
                    rejected.travel['yulingong']['local']['hunyuan']['current_run']['drop_index'] = 2
                else:
                    marker[change] = 2
                with self.assertRaises(purchase_store.PurchaseError):
                    restored._commit(rejected)
                self.assertEqual(restored.state, proposed)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_new_metadata_invalid_reload_never_rewrites_the_file(self):
        for field, invalid in (('gear', dict(items={'01': {}}, roll=0)),
                               ('plans', dict(plans.initial(), selected=1)),
                               ('hunyuan', dict(hunyuan.initial(), highest_layer=1))):
            with self.subTest(field=field):
                document = copy.deepcopy(self.legacy_document)
                document['version'] = purchase_store.VERSION
                document['travel']['yulingong']['local'][field] = invalid
                self.path.write_text(json.dumps(document), encoding='utf8')
                saved = self.path.read_bytes()
                with self.assertRaises(purchase_store.PurchaseError):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), saved)

    def test_failed_upgrade_keeps_256_disk_state_and_digest_then_retry_commits_once(self):
        restored = self.reopen()
        before = restored.state
        digest = restored.persisted_sha256
        proposed = copy.deepcopy(before)
        local = state.ensure_campaign(proposed.travel)
        local.update(gear=gear.initial(), plans=plans.initial(), hunyuan=hunyuan.initial())
        season.observe(proposed, 2, 345)
        cycles.ensure_cycle(proposed, 1, now=1000, node_ids=[1, 2, 3, 4, 5, 6], can_reset=True)
        with patch('native_purchase_store.os.replace', side_effect=OSError('campaign disk failure')):
            with self.assertRaisesRegex(OSError, 'campaign disk failure'):
                restored._commit(proposed)
        self.assertIs(restored.state, before)
        self.assertEqual(restored.state, self.expected)
        self.assertEqual(restored.persisted_sha256, digest)
        self.assertEqual(self.path.read_bytes(), self.legacy_bytes)
        self.assertFalse(restored._noop_commit_eligible)
        self.assertEqual(list(self.path.parent.glob(self.path.name + '.*.tmp')), [])
        restored._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(json.loads(saved)['version'], purchase_store.VERSION)
        self.assertEqual(self.reopen().state, proposed)
        restored._commit(copy.deepcopy(restored.state))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(restored.state.travel['yulingong']['forge_total_score'], 71)

    def test_invalid_metadata_commit_leaves_existing_state_and_256_file_unchanged(self):
        restored = self.reopen()
        before = restored.state
        for field, invalid in (('cycles', {'1': {}}), ('growth', {}), ('history', {}),
                               ('gear', {}), ('plans', {}), ('hunyuan', {})):
            with self.subTest(field=field):
                proposed = copy.deepcopy(before)
                state.ensure_campaign(proposed.travel)[field] = invalid
                with self.assertRaises(purchase_store.PurchaseError):
                    restored._commit(proposed)
                self.assertIs(restored.state, before)
                self.assertEqual(self.path.read_bytes(), self.legacy_bytes)


if __name__ == '__main__':
    unittest.main()
