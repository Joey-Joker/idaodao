"""羽林宫胜利、成长与赛季成就的边界回归。"""
import copy
import struct
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_protocol import BATCH_COMPLETE_REQ, COMPLETE_REQ
from achievement_state import ensure as ensure_achievements
from dungeon_journal import claim, reward_key
from native_achievements import handle_completion, initial_packets
from native_dungeon_runtime import actor_id
from native_items import EquipmentItem, NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State
from native_yulingong import Yulingong, battle_rows, prepare_death, random_reward_items, wood_reward_row
from native_yulingong_reward import handle_talk
from static.test_native_shenbing import ACTOR, POLICIES, TestMall
from yulingong_catalog import node_at, resources, scene
from yulingong_gear import catalog as gear_catalog
from yulingong_growth import add_exp, unlock_talent
from yulingong_plans import sources as plan_sources
from yulingong_season import stone_window
from yulingong_state import initial, progress


class YulingongAchievementBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.requirements = [row for row in catalog()['requirements'].values()
                            if 390 <= row['eAchvReqType'] <= 400]
        cls.requirement_ids = {row['dwAchvReqId'] for row in cls.requirements}
        cls.definitions = [row for row in catalog()['definitions'].values()
                           if any(rid in cls.requirement_ids for rid, _ in row['terms'])]
        cls.policies = dict(MallCatalog().policies)
        cls.policies.update(POLICIES)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.mall = TestMall(self.path, policies=self.policies)
        self.mall.store.wall_clock = lambda: 1700000000

    def assert_yulingong_achievements(self, state, *, reached_growth=()):
        conditions = Conditions(state, dict(career=0, level=150))
        reached = set(reached_growth)
        for row in self.requirements:
            rid = row['dwAchvReqId']
            with self.subTest(requirement=rid):
                value = conditions.value(row)
                if rid in reached:
                    self.assertEqual(value, 1)
                elif reached and row['eAchvReqType'] == 399:
                    self.assertIn(value, (None, 0))
                else:
                    self.assertIsNone(value)
        values = conditions.values()
        self.assertEqual(self.requirement_ids.intersection(values), reached)
        for row in self.definitions:
            self.assertEqual(conditions.eligible(row, 1700000000),
                             any(rid in reached for rid, _ in row['terms']), row['dwAchvId'])
        self.assertFalse({str(rid) for rid in self.requirement_ids}.intersection(
            state.achievements.get('counters', {})))

    def victory_proposal(self, *, training=False, camp=1):
        proposed = copy.deepcopy(self.mall.store.state)
        node = node_at(1, camp, 1)
        target = scene(1, node['PlaneId'])
        map_id = target['activity_map_id']
        context = dict(id=123, map_id=map_id, plane_id=target['plane_id'],
            origin=dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0),
            location=dict(map_id=map_id, **target['entry']),
            created=1700000000, phase='active', session='ylg-achievement-test',
            hp={}, dead=[], casts=[], yulingong=dict(level=1, camp_pos=camp,
                node_pos=1, node_id=int(node['Id']), training=training, double_drop=0, wave=0))
        proposed.travel['instance'] = context
        rows = battle_rows(context)
        for row in rows:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']),
                          now=1700000000)
        self.assertEqual(context['phase'], 'complete')
        return proposed

    def cold_store(self):
        return PurchaseStore(self.path, ACTOR, self.policies,
                             wall_clock=lambda: 1700000000, mono_clock=lambda: 100)

    def test_current_special_conditions_and_role_power_do_not_prove_yulingong_power(self):
        counts = Counter(row['eAchvReqType'] for row in self.requirements
                         if 390 <= row['eAchvReqType'] <= 398)
        self.assertEqual(counts, {390: 1, 391: 2, 392: 1, 393: 4, 394: 10,
                                  396: 2, 397: 1, 398: 4})
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.assert_yulingong_achievements(state)
        conditions = Conditions(state, dict(career=0, level=150), zhanli=999999)
        for row in self.requirements:
            if row['eAchvReqType'] == 398:
                self.assertIsNone(conditions.value(row))

    def test_power_achievements_preserve_only_verified_profile_for_current_instance(self):
        role = dict(actor_id=ACTOR, career=0, level=150)
        coordinator = SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role)
        host = Yulingong(coordinator, lambda *_args, **_kwargs: None, wall_clock=lambda: 1700000000,
                         prepare_profile=lambda proposed: (coordinator.profile, proposed.powers))
        rows = catalog()['requirements']
        requirements = [rows[str(key)] for key in (19113, 19147, 19124, 19136)]

        def profile(hp, instance=None):
            value = dict(primary=[0] * 6, fight=[hp] + [0] * 168, _ratings={'zhanli': 999999})
            if instance is not None:
                value['_yulingong_local'] = {'instance': instance}
            return value

        def values(store):
            conditions = Conditions(store.state, role)
            return [conditions.value(row) for row in requirements]

        coordinator.profile = profile(2400000)
        host._snapshot(1)
        cold = self.cold_store()
        observed = cold.state.travel['yulingong']['local']['season']['observed']
        self.assertEqual(observed['highest_zhanli'], 240000)
        self.assertEqual(values(cold), [None] * 4)

        proposed = self.victory_proposal(camp=2)
        proposed.equipped.clear()
        self.mall.store._commit(proposed)
        active_id = proposed.travel['instance']['id']
        for current, expected in ((profile(2400000, active_id + 1), None),
                                  (profile(1100000, active_id), 110000),
                                  (profile(2100000, active_id), 210000),
                                  (profile(1100000, active_id), 210000)):
            coordinator.profile = current
            proposed = copy.deepcopy(self.mall.store.state)
            host.prepare_inventory_commit(proposed)
            self.mall.store._commit(proposed)
            self.assertEqual(values(self.cold_store()), [expected] * 4)
        self.mall.store = self.cold_store()
        request = struct.pack('>IIIIQII', 32, COMPLETE_REQ, 0, 1, ACTOR, COMPLETE_REQ, 29036)
        responses = handle_completion(self.mall, role, lambda *_args, **_kwargs: None,
                                      COMPLETE_REQ, request)
        self.assertEqual(struct.unpack_from('>IiI', responses[0], 12), (29036, 0, 1700000000))

    def test_top_level_save_contract_keeps_local_growth_separate(self):
        from yulingong_state import validate

        value = initial(1700000000)
        self.assertEqual(set(value), {'stamina', 'stamina_at', 'cleared_nodes',
                                      'forge_total_score'})
        validate(value)
        for key in ('talents', 'equipment', 'imprints', 'level', 'season', 'zhanli'):
            with self.subTest(field=key):
                with self.assertRaisesRegex(ValueError, '东陵羽林宫存档字段错误'):
                    validate(dict(value, **{key: {}}))

    def test_original_level_conditions_require_growth_levels_not_route_ordinals(self):
        rows = [row for row in self.requirements if row['eAchvReqType'] == 399]
        self.assertEqual(len(rows), 63)
        self.assertEqual(Counter(row['iAchvReqParam1'] for row in rows),
                         Counter([30, 60, 100, *range(1, 61)]))
        for row in self.definitions:
            for rid, target in row['terms']:
                if rid in {row['dwAchvReqId'] for row in rows}:
                    self.assertEqual(target, 1)
        self.assertEqual(max(resources()['route_levels'].values()), 11)
        self.assertEqual(max(int(key) for key in resources()['forge_levels']), 6)

    def test_original_yufu_conditions_require_exact_season_and_template_pairs(self):
        rows = [row for row in self.requirements if row['eAchvReqType'] == 400]
        self.assertEqual(len(rows), 60)
        self.assertEqual({(row['iAchvReqParam1'], row['iAchvReqParam2']) for row in rows},
                         {(season, template) for season in range(2, 7)
                          for template in range(4031671, 4031683)})
        current_rewards = {template for row in resources()['common_rewards'].values()
                           for template in row['m_nItemIdArray']}
        self.assertTrue(current_rewards.isdisjoint(range(4031671, 4031683)))

    def test_all_route_nodes_and_forge_score_do_not_prove_growth_level(self):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.travel['yulingong'] = initial(1700000000)
        state.travel['yulingong']['cleared_nodes'] = sorted(
            int(key) for key in resources()['node_catalog'])
        state.travel['yulingong']['forge_total_score'] = 2**31 - 1
        self.assert_yulingong_achievements(state)

    def test_inventory_yufu_without_obtained_season_does_not_prove_season_honors(self):
        items = [EquipmentItem(template, index + 1, index, 0)
                 for index, template in enumerate(range(4031671, 4031683))]
        self.mall.store.commit_inventory(items, self.mall.store.state.powers,
                                         self.mall.store.state.ready_at)
        reopened = self.cold_store()
        self.assertEqual(len(reopened.state.items), 12)
        self.assert_yulingong_achievements(reopened.state)

    def test_season_yufu_collection_commits_with_the_actual_voucher_award(self):
        now = int(stone_window()[0])
        self.mall = TestMall(self.path, policies=self.policies,
                             items=[NormalItem(19695, 8, 1, 0, flags=1)])
        self.mall.store.wall_clock = lambda: now
        draft = copy.deepcopy(self.mall.store.state)
        draft.equipped.clear()
        self.mall.store._commit(draft)
        role = dict(actor_id=ACTOR, career=0, level=150)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=lambda: now)
        command = dict(action='yulingong_gear', operation='open', item_guid='8', bag_pos=0)
        requirements = [row for row in self.requirements
                        if row['eAchvReqType'] == 400 and row['iAchvReqParam2'] == 4031671]

        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('award write failure')):
            with self.assertRaisesRegex(OSError, 'award write failure'):
                host.gm_gear(command, 'season-yufu-open')
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_yulingong_achievements(self.cold_store().state)

        awarded, _ = host.gm_gear(command, 'season-yufu-open')
        self.assertEqual(awarded['outcome']['template_id'], 4031671)
        self.mall.store = self.cold_store()
        self.mall.store.wall_clock = lambda: now
        conditions = Conditions(self.mall.store.state, role)
        self.assertEqual({r['iAchvReqParam1']: conditions.value(r) for r in requirements},
                         {2: None, 3: None, 4: None, 5: None, 6: 1})
        saved = self.path.read_bytes()
        replay, _ = host.gm_gear(command, 'season-yufu-open')
        self.assertEqual(replay, awarded)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.claim_achievements(role, [29164]), [(29164, 0, now)])

    def test_highest_grade_fusion_is_claimable_from_commit_and_legacy_receipt(self):
        from native_equipment_catalog import catalog as equipment_catalog

        now = 1700000000
        vouchers = [NormalItem(19695, 8 + pos, 1, pos, flags=1) for pos in range(4)]
        gold = [EquipmentItem(4031541, 100 + pos, 4 + pos, 0, flags=1) for pos in range(4)]
        self.mall = TestMall(self.path, policies=self.policies, items=[*vouchers, *gold])
        self.mall.store.wall_clock = lambda: now
        draft = copy.deepcopy(self.mall.store.state)
        draft.equipped.clear()
        self.mall.store._commit(draft)
        role = dict(actor_id=ACTOR, career=0, level=150)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=lambda: now)
        achievement = catalog()['requirements']['823']
        gear_command = {'action': 'yulingong_gear'}

        command = dict(gear_command, operation='fuse', items=[
            dict(item_guid=str(item.guid), bag_pos=item.position) for item in gold
        ])
        lesser_grade, _ = host.gm_gear(command, 'highest-grade-lower-fusion')
        product, = lesser_grade['outcome']['outputs']
        self.assertEqual(equipment_catalog().quality(product['template_id']), 4)
        self.assertIsNone(Conditions(self.mall.store.state, role).value(achievement))

        materials = []
        for voucher in vouchers:
            opened, _ = host.gm_gear(dict(gear_command, operation='open', item_guid=str(voucher.guid),
                                           bag_pos=voucher.position), f'highest-grade-open-{voucher.guid}')
            item = opened['outcome']
            self.assertEqual(equipment_catalog().quality(item['template_id']), 5)
            materials.append(dict(item_guid=item['item_guid'], bag_pos=item['bag_pos']))
        self.assertIsNone(Conditions(self.mall.store.state, role).value(achievement))

        command = dict(gear_command, operation='fuse', items=materials)
        request_id = 'highest-grade-fusion'
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('fusion write failure')):
            with self.assertRaisesRegex(OSError, 'fusion write failure'):
                host.gm_gear(command, request_id)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIsNone(Conditions(self.cold_store().state, role).value(achievement))

        made, _ = host.gm_gear(command, request_id)
        product, = made['outcome']['outputs']
        self.assertEqual(equipment_catalog().quality(product['template_id']), 5)
        cold = self.cold_store()
        self.assertEqual(cold.state.achievements['counters']['823'], 1)
        legacy = copy.deepcopy(cold.state)
        del legacy.achievements['counters']['823']
        legacy.items = [item for item in legacy.items if str(item.guid) != product['item_guid']]
        self.path.write_bytes(cold._serialize(legacy))
        self.mall.store = self.cold_store()
        self.assertEqual(Conditions(self.mall.store.state, role).value(achievement), 1)
        values, ready = {}, set()
        initial_packets(self.mall.store.state, role, now=now, condition_values=values, ready_conditions=ready)
        self.assertEqual(values[823], 1)
        self.assertIn(823, ready)
        saved = self.path.read_bytes()
        self.assertEqual(host.gm_gear(command, request_id)[0], made)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.claim_achievements(role, [738]), [(738, 0, now)])

    def card_host(self, *, materials=()):
        now = 1700000000
        self.mall = TestMall(self.path, policies=self.policies, items=[
            EquipmentItem(4030111, 501, 0, 0, flags=1), *materials,
        ])
        self.mall.store.wall_clock = lambda: now
        role = dict(actor_id=ACTOR, career=0, level=150)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=lambda: now)
        return host, role

    def test_automatic_card_counts_when_it_becomes_effective_in_yulingong(self):
        _, role = self.card_host()
        requirement = catalog()['requirements']['19104']
        self.assertIsNone(Conditions(self.mall.store.state, role).value(requirement))

        self.mall.store._commit(self.victory_proposal(camp=2))
        cold = self.cold_store()
        self.assertEqual(plan_sources(cold.state, cold.state.travel['instance'])['card_guids'], ['501'])
        self.assertEqual(Conditions(cold.state, role).value(requirement), 1)
        self.assertEqual(cold.state.achievements['counters']['19104'], 1)

    def test_only_effective_card_plan_counts_and_legacy_progress_survives_switch(self):
        host, role = self.card_host()
        command = {'action': 'yulingong_plans'}
        host.gm_plans(dict(command, operation='save', plan_slot=1, slots={}, name='空方案'), 'card-empty-save')
        host.gm_plans(dict(command, operation='load', plan_slot=1), 'card-empty-load')
        host.gm_plans(dict(command, operation='save', plan_slot=2, slots={'card:1': '501'},
                           name='战牌备选'), 'card-backup-save')
        draft = self.victory_proposal(camp=2)
        draft.equipped.clear()
        self.mall.store._commit(draft)
        requirement = catalog()['requirements']['19104']
        self.assertIsNone(Conditions(self.cold_store().state, role).value(requirement))

        host.gm_plans(dict(command, operation='load', plan_slot=2), 'card-backup-load')
        cold = self.cold_store()
        self.assertEqual(cold.state.achievements['counters']['19104'], 1)
        legacy = copy.deepcopy(cold.state)
        legacy.achievements['counters'].pop('19104')
        self.path.write_bytes(cold._serialize(legacy))
        self.mall.store = self.cold_store()
        self.assertEqual(Conditions(self.mall.store.state, role).value(requirement), 1)
        host.gm_plans(dict(command, operation='load', plan_slot=1), 'card-back-to-empty')
        self.mall.store = self.cold_store()
        self.assertEqual(self.mall.store.state.achievements['counters']['19104'], 1)
        request = struct.pack('>IIIIQII', 32, COMPLETE_REQ, 0, 1, ACTOR, COMPLETE_REQ, 29004)
        responses = handle_completion(self.mall, role, lambda *_args, **_kwargs: None,
                                      COMPLETE_REQ, request)
        self.assertEqual(struct.unpack_from('>IiI', responses[0], 12), (29004, 0, 1700000000))

    def test_actual_card_strengthening_counts_once_and_survives_decompose(self):
        gear = gear_catalog()
        quality = gear['cards']['4030111']['quality']
        unit = gear['local_rules']['material_exp']
        required_exp = sum(gear['upgrade_exp'][f'{quality}:{level}'] for level in range(1, 6))
        materials = (required_exp + unit - 1) // unit
        host, role = self.card_host(materials=[NormalItem(19000, 510, materials, 1, flags=1)])
        command = dict(action='yulingong_gear', item_guid='501', bag_pos=0)
        requirement = catalog()['requirements']['19114']
        host.gm_gear(dict(command, operation='polish', material_count=materials - 1), 'card-near-maximum')
        self.assertIsNone(Conditions(self.cold_store().state, role).value(requirement))

        polished, _ = host.gm_gear(dict(command, operation='polish', material_count=1), 'card-reach-maximum')
        self.assertEqual(polished['outcome']['record']['level'], 6)
        cold = self.cold_store()
        self.assertEqual(Conditions(cold.state, role).value(requirement), 1)
        self.assertEqual(cold.state.achievements['counters']['19114'], 1)
        legacy = copy.deepcopy(cold.state)
        legacy.achievements['counters'].pop('19114')
        self.path.write_bytes(cold._serialize(legacy))
        self.mall.store = self.cold_store()
        self.assertEqual(Conditions(self.mall.store.state, role).value(requirement), 1)
        host.gm_gear(dict(command, operation='decompose'), 'card-decompose')
        cold = self.cold_store()
        self.assertFalse(any(item.guid == 501 for item in cold.state.items))
        self.assertEqual(cold.state.achievements['counters']['19114'], 1)

    def test_loading_current_yufu_plan_records_equip_achievement_and_restores_legacy_save(self):
        now = 1700000000
        self.mall = TestMall(self.path, policies=self.policies, items=[
            NormalItem(19695, 8, 1, 0, flags=1),
            EquipmentItem(4031112, 500, 1, 0, flags=1),
        ])
        self.mall.store.wall_clock = lambda: now
        draft = self.victory_proposal(camp=2)
        draft.equipped.clear()
        self.mall.store._commit(draft)
        role = dict(actor_id=ACTOR, career=0, level=150)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=lambda: now)
        requirement = catalog()['requirements']['19105']

        opened, _ = host.gm_gear(dict(action='yulingong_gear', operation='open',
                                      item_guid='8', bag_pos=0), 'equip-achievement-open')
        self.assertEqual(opened['outcome']['template_id'], 4031671)
        guid = opened['outcome']['item_guid']
        host.gm_plans(dict(action='yulingong_plans', operation='save', plan_slot=1,
                           name='羽符试装', slots={'active:1': '500', 'exclusive:1': guid}),
                      'equip-achievement-save')
        self.assertIsNone(Conditions(self.cold_store().state, role).value(requirement))
        host.gm_plans(dict(action='yulingong_plans', operation='load', plan_slot=1),
                      'equip-achievement-load')
        cold = self.cold_store()
        with patch('yulingong_smelter._catalog', side_effect=AssertionError('没有冶炼属性')) as smelter:
            active = plan_sources(cold.state, cold.state.travel['instance'])
        smelter.assert_not_called()
        self.assertCountEqual(active['yufu_guids'], ['500', guid])
        self.assertEqual(Conditions(cold.state, role).value(requirement), 1)
        self.assertEqual(cold.state.achievements['counters']['19105'], 1)

        legacy = copy.deepcopy(cold.state)
        legacy.achievements['counters'].pop('19105')
        self.path.write_bytes(cold._serialize(legacy))
        self.mall.store = self.cold_store()
        self.assertEqual(Conditions(self.mall.store.state, role).value(requirement), 1)
        host.gm_plans(dict(action='yulingong_plans', operation='delete', plan_slot=1),
                      'equip-achievement-delete')
        self.mall.store = self.cold_store()
        self.assertEqual(self.mall.store.state.achievements['counters']['19105'], 1)
        request = struct.pack('>IIIIQII', 32, COMPLETE_REQ, 0, 1, ACTOR, COMPLETE_REQ, 29005)
        responses = handle_completion(self.mall, role, lambda *_args, **_kwargs: None,
                                      COMPLETE_REQ, request)
        self.assertEqual(struct.unpack_from('>IiI', responses[0], 12), (29005, 0, now))

    def test_effective_yufu_quality_and_kind_persist_through_plan_changes(self):
        now = 1700000000
        templates = (4031101, 4031301, 4031381, 4031481, 4031581, 4031541, 4031441)
        self.mall = TestMall(self.path, policies=self.policies, items=[
            EquipmentItem(template, 500 + pos, pos, 0, flags=1)
            for pos, template in enumerate(templates)
        ])
        self.mall.store.wall_clock = lambda: now
        draft = self.victory_proposal(camp=2)
        draft.equipped.clear()
        self.mall.store._commit(draft)
        role = dict(actor_id=ACTOR, career=0, level=150)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=lambda: now)
        requirements = [catalog()['requirements'][key] for key in ('19115', '19126', '19138')]

        def plan(operation, slot, request_id, **fields):
            host.gm_plans(dict(action='yulingong_plans', operation=operation,
                               plan_slot=slot, **fields), request_id)

        def saved_values():
            conditions = Conditions(self.cold_store().state, role)
            return [conditions.value(row) for row in requirements]

        plan('save', 1, 'yufu-wrong-quality', name='错配',
             slots={'active:1': '500', 'common:1': '504', 'exclusive:1': '506'})
        plan('save', 2, 'yufu-qualified', name='成就试装',
             slots={'active:1': '501', 'common:1': '503', 'exclusive:1': '505'})
        plan('load', 1, 'yufu-load-wrong-quality')
        self.assertEqual(saved_values(), [None, None, None])

        plan('save', 3, 'yufu-blue-auxiliary', name='通用蓝符',
             slots={'active:1': '500', 'common:1': '502'})
        plan('load', 3, 'yufu-load-blue-auxiliary')
        self.assertEqual(saved_values(), [1, None, None])
        plan('load', 2, 'yufu-load-qualified')
        self.assertEqual(saved_values(), [1, 1, 1])

        cold = self.cold_store()
        legacy = copy.deepcopy(cold.state)
        for row in requirements:
            del legacy.achievements['counters'][str(row['dwAchvReqId'])]
        self.path.write_bytes(cold._serialize(legacy))
        self.mall.store = self.cold_store()
        self.assertEqual(saved_values(), [1, 1, 1])
        plan('load', 1, 'yufu-switch-legacy-to-wrong-quality')
        self.mall.store = self.cold_store()
        self.assertEqual(saved_values(), [1, 1, 1])
        ids = [29015, 29026, 29038]
        self.assertEqual(self.claim_achievements(role, ids), [(aid, 0, now) for aid in ids])

    def test_actual_clear_reward_delivery_and_cold_reload_keep_level_one(self):
        proposed = self.victory_proposal()
        expected_items = Counter()
        for item in random_reward_items(proposed.travel['instance']):
            expected_items[item['template']] += item['count']
        self.mall.store._commit(proposed)
        self.assertEqual(progress(self.mall.store.state.travel)['cleared_nodes'], [1])
        self.assertEqual(progress(self.mall.store.state.travel)['forge_total_score'], 10)
        self.assertEqual(self.mall.store.state.wallets['native_money_27'], 200)
        self.assert_yulingong_achievements(self.mall.store.state, reached_growth=(19156,))
        key = reward_key('yulingong:123:1')
        self.assertIn(key, self.mall.store.state.travel['dungeons']['pending'])
        self.assertEqual(len(claim(self.mall.store, only=key)), 1)
        self.assertEqual(claim(self.mall.store, only=key), [])
        reopened = self.cold_store()
        actual_items = Counter()
        for item in reopened.state.items:
            actual_items[item.template_id] += item.count
        self.assertEqual(actual_items, expected_items)
        self.assertEqual(progress(reopened.state.travel)['cleared_nodes'], [1])
        self.assert_yulingong_achievements(reopened.state, reached_growth=(19156,))

    def test_actual_victory_level_up_is_projected_and_claimable_after_cold_reload(self):
        role = dict(actor_id=ACTOR, career=0, level=150)
        row = catalog()['definitions']['29057']
        seed = copy.deepcopy(self.mall.store.state)
        # 首次同步会查真实装备模板；此角色无需 TestMall 的占位装备。
        seed.equipped.clear()
        add_exp(seed, 3990)
        self.mall.store._commit(seed)
        self.assertFalse(Conditions(self.cold_store().state, role).eligible(row, 1700000000))

        proposed = self.victory_proposal(camp=2)
        self.assertEqual(proposed.travel['instance']['yulingong']['cycle_result'], 'win')
        self.mall.store._commit(proposed)
        reopened = self.cold_store()
        self.assertEqual(reopened.state.travel['yulingong']['local']['growth'],
                         {'level': 2, 'exp': 0, 'talents': {}})
        self.assert_yulingong_achievements(reopened.state, reached_growth=(19156, 19157))

        values, ready = {}, set()
        initial_packets(reopened.state, role, now=1700000000,
                        condition_values=values, ready_conditions=ready)
        self.assertEqual(values[19157], 1)
        self.assertIn(19157, ready)
        self.assertNotIn(19158, ready)

        self.mall.store = reopened
        request = struct.pack('>IIIIQII', 32, COMPLETE_REQ, 0, 1, ACTOR, COMPLETE_REQ, 29057)
        responses = handle_completion(self.mall, role, lambda *_args, **_kwargs: None,
                                      COMPLETE_REQ, request)
        self.assertEqual(struct.unpack_from('>IiI', responses[0], 12), (29057, 0, 1700000000))
        self.assertEqual(self.cold_store().state.achievements['completed']['29057'], 1700000000)

    def talent_host(self):
        role = dict(actor_id=ACTOR, career=0, level=150)
        draft = copy.deepcopy(self.mall.store.state)
        add_exp(draft, 9_111_000)  # 60级的83点足以解锁原表四系。
        self.mall.store._commit(draft)
        host = Yulingong(SimpleNamespace(active=[None, None, self.mall], scene_ready=True, role=role),
                         lambda *_args, **_kwargs: None, wall_clock=self.mall.store.wall_clock)
        return host, role

    def claim_achievements(self, role, achievement_ids):
        count = len(achievement_ids)
        body = struct.pack(f'>I{count}I', count, *achievement_ids)
        mid = BATCH_COMPLETE_REQ
        request = struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, ACTOR, mid) + body
        responses = handle_completion(self.mall, role, lambda *_args, **_kwargs: None, mid, request)
        self.assertEqual(struct.unpack_from('>I', responses[0], 12), (count,))
        return list(struct.iter_unpack('>IiI', responses[0][16:16 + 12 * count]))

    def test_exact_talents_unlock_and_are_claimable_after_cold_reload(self):
        host, role = self.talent_host()
        now = self.mall.store.wall_clock()
        by_talent = {
            1: (29006,), 6: (29016,), 12: (29017,), 18: (29027,), 24: (29028,),
            30: (29039,), 36: (29040,), 42: (29049, 29051), 48: (29050,),
        }
        definitions = catalog()['definitions']
        draft = copy.deepcopy(self.mall.store.state)
        for talent_id in range(1, 49):
            achievement_ids = by_talent.get(talent_id)
            if achievement_ids is None:
                unlock_talent(draft, talent_id)
                continue
            self.mall.store._commit(draft)
            with self.subTest(talent_id=talent_id):
                before = Conditions(self.mall.store.state, role)
                self.assertTrue(all(not before.eligible(definitions[str(aid)], now)
                                    for aid in achievement_ids))
                command = dict(action='yulingong_growth', operation='unlock', talent_id=talent_id)
                result, _ = host.gm_growth(command, f'talent-unlock-{talent_id}')
                self.assertEqual(result['outcome']['talent_level'], 1)
                after = Conditions(self.mall.store.state, role)
                self.assertTrue(all(after.eligible(definitions[str(aid)], now)
                                    for aid in achievement_ids))
            draft = copy.deepcopy(self.mall.store.state)

        self.mall.store = self.cold_store()
        talents = self.mall.store.state.travel['yulingong']['local']['growth']['talents']
        self.assertEqual(talents['42'], 1)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '该羽林宫天赋已满级'):
            host.gm_growth(dict(action='yulingong_growth', operation='upgrade', talent_id=42),
                           'talent-upgrade-42')
        self.assertEqual(self.path.read_bytes(), saved)

        achievement_ids = sorted(aid for ids in by_talent.values() for aid in ids)
        self.assertEqual(self.claim_achievements(role, achievement_ids),
                         [(aid, 0, now) for aid in achievement_ids])
        self.assertEqual(self.cold_store().state.achievements['completed'],
                         {str(aid): now for aid in achievement_ids})

    def test_missing_talent_preserves_its_own_historical_progress(self):
        host, role = self.talent_host()
        now = self.mall.store.wall_clock()
        host.gm_growth(dict(action='yulingong_growth', operation='unlock', talent_id=13),
                       'talent-unlock-other-branch')
        self.mall.store = self.cold_store()
        self.assertEqual(self.mall.store.state.travel['yulingong']['local']['growth']['talents'],
                         {'13': 1})
        achievement_ids = (29006, 29049, 29051)
        self.assertEqual(self.claim_achievements(role, achievement_ids),
                         [(aid, -120008, 0) for aid in achievement_ids])

        legacy = copy.deepcopy(self.mall.store.state)
        ensure_achievements(legacy)['counters'].update({'19106': 1, '19151': 1})
        self.mall.store._commit(legacy)
        self.mall.store = self.cold_store()
        self.assertEqual(self.claim_achievements(role, achievement_ids),
                         [(29006, 0, now), (29049, -120008, 0), (29051, 0, now)])
        self.assertEqual(self.cold_store().state.achievements['completed'],
                         {'29006': now, '29051': now})

    def test_victory_write_failure_rolls_back_then_retry_saves_only_actual_progress(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        proposed = self.victory_proposal()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('yulingong achievement test disk failure')):
            with self.assertRaisesRegex(OSError, 'yulingong achievement test disk failure'):
                self.mall.store._commit(proposed)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_yulingong_achievements(self.cold_store().state)
        self.mall.store._commit(proposed)
        reopened = self.cold_store()
        self.assertEqual(progress(reopened.state.travel)['cleared_nodes'], [1])
        self.assertEqual(progress(reopened.state.travel)['forge_total_score'], 10)
        self.assert_yulingong_achievements(reopened.state, reached_growth=(19156,))

    def test_reward_npc_delivery_alone_does_not_create_clear_or_growth_progress(self):
        boss_actor = actor_id(123, 74)
        context = dict(id=123, map_id=41001, plane_id=41001, phase='complete',
            dead=[boss_actor], yulingong=dict(level=1, camp_pos=5, node_pos=1,
                node_id=17, training=False, double_drop=0, wave=1,
                wood=dict(phase='complete', score=70, rings=0, captured=[], baby_buffs=0,
                          reward_tier='high', reward_until=1700000600, boss_actor=boss_actor)))
        instances = SimpleNamespace(context=context, mall=self.mall,
            yulingong_reward_claimed=set(), emit=lambda *_args, **_kwargs: None)
        reward_actor = actor_id(context['id'], wood_reward_row(context)['boss_id'])
        request = struct.pack('>IIIIQIQ', 36, 0xCDC, 0, 1, ACTOR, 0xCDC, reward_actor)
        self.assertIsNotNone(handle_talk(instances, request))
        self.assertTrue(self.mall.store.state.items)
        self.assertEqual(progress(self.mall.store.state.travel)['cleared_nodes'], [])
        self.assert_yulingong_achievements(self.mall.store.state)
        saved = self.path.read_bytes()
        handle_talk(instances, request)
        self.assertEqual(self.path.read_bytes(), saved)
        reopened = self.cold_store()
        self.assertEqual(progress(reopened.state.travel)['cleared_nodes'], [])
        self.assert_yulingong_achievements(reopened.state)

    def test_training_victory_does_not_create_clear_rewards_or_growth_progress(self):
        self.mall.store._commit(self.victory_proposal(training=True))
        self.assertEqual(progress(self.mall.store.state.travel)['cleared_nodes'], [])
        self.assertEqual(progress(self.mall.store.state.travel)['forge_total_score'], 0)
        self.assertNotIn('dungeons', self.mall.store.state.travel)
        self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0), 0)
        self.assert_yulingong_achievements(self.cold_store().state)


if __name__ == '__main__':
    unittest.main()
