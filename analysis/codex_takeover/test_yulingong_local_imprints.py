"""羽林宫本地印记定向测试；仅使用内存草稿，不访问角色存档。"""
import copy
import json
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from native_items import EquipmentItem, NormalItem
from native_purchase_store import State
import yulingong_imprints as imprints
import yulingong_protocol as wire
from yulingong_catalog import resources
from yulingong_protocol import IMPRINT_GET, IMPRINT_RESET, IMPRINT_SELECT


class LocalImprintsTests(unittest.TestCase):
    def state(self, coins=2000, items=()):
        return State(
            items=list(items), wallets={imprints.CURRENCY: coins, 'bound_silver': 321},
            travel={'location': None, 'pending': None, 'instance': None,
                    'entries': {}, 'history': {}},
            receipts={'unrelated': {'kept': True}}, powers={}, ready_at={})

    def get(self, state, route=1, camp=0):
        return imprints.apply(state, IMPRINT_GET, dict(level=route, camp_pos=camp))

    def select(self, state, index=0, route=1, camp=0):
        return imprints.apply(state, IMPRINT_SELECT,
                              dict(level=route, camp_pos=camp, index=index))

    def reset(self, state, route=1, camp=0):
        return imprints.apply(state, IMPRINT_RESET, dict(level=route, camp_pos=camp))

    def camp(self, state, route=1, camp=0):
        return state.travel['yulingong']['local']['camps'][f'{route}:{camp}']

    def choose(self, state, index=0, route=1, camp=0):
        self.get(state, route, camp)
        return self.select(state, index, route, camp)

    def assert_rejected(self, state, mid, req):
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            imprints.apply(state, mid, req)
        self.assertEqual(state, before)

    def snapshot_camps(self, packet):
        length, mid, check = struct.unpack_from('>3I', packet)
        self.assertEqual((length, mid, check), (len(packet), wire.QUERY_REPLY, wire.QUERY_REPLY))
        level = struct.unpack_from('>i', packet, 12)[0]
        # query 当前按 level 输出层进度；这里只解码其后的营地部分。
        offset = 20 + 4 * level
        route, count = struct.unpack_from('>2i', packet, offset)
        self.assertEqual(count, 6)
        offset += 8
        camps = []
        for _ in range(count):
            node_count = struct.unpack_from('>i', packet, offset)[0]
            offset += 4
            for _ in range(node_count):
                affix_count = struct.unpack_from('>i', packet, offset + 12)[0]
                offset += 24 + 4 * affix_count
            purchased, saved = struct.unpack_from('>2i', packet, offset)
            offset += 8
            pairs = [list(struct.unpack_from('>2i', packet, offset + 8 * index))
                     for index in range(saved)]
            offset += 8 * saved
            selected = struct.unpack_from('>i', packet, offset)[0]
            offset += 4
            candidates = [list(struct.unpack_from('>2i', packet, offset + 8 * index))
                          for index in range(3)]
            offset += 24
            camps.append(dict(purchased=purchased, imprints=pairs, selected=selected,
                              candidates=candidates))
        return route, camps

    def query(self, state, route=1):
        progress = state.travel['yulingong']
        return wire.query(route, 1, progress['cleared_nodes'], progress['stamina'],
                          resources()['level_nodes'][str(route)], [[]],
                          local=progress['local'])

    def assert_camp_matches_snapshot(self, state, packet, route=1, camp=0):
        decoded_route, camps = self.snapshot_camps(packet)
        self.assertEqual(decoded_route, route)
        expected = self.camp(state, route, camp)
        self.assertEqual(camps[camp]['imprints'], expected['imprints'])
        self.assertEqual(camps[camp]['selected'], expected['selected'])
        padded = expected['candidates'] or [[0, 0]] * 3
        self.assertEqual(camps[camp]['candidates'], padded)
        self.assertEqual(camps[camp]['purchased'],
                         len(expected['imprints']) + bool(expected['candidates']))
        imprints.yulingong_state.validate(state.travel['yulingong'])
        # 从已解码的已选 pair 独立计算，待选和 UI selected 下标不产生加成。
        saved = camps[camp]['imprints']
        hp = sum(quality for imprint_id, quality in saved if imprint_id == 1) / 100
        damage = sum(quality for imprint_id, quality in saved if imprint_id == 14) * 2 / 100
        defense = sum(quality for imprint_id, quality in saved if imprint_id == 6) * 1.5 / 100
        bonuses = imprints.combat_bonuses(state.travel, route, camp)
        self.assertAlmostEqual(bonuses['max_hp_multiplier'], 1 + hp)
        self.assertAlmostEqual(bonuses['outgoing_damage_multiplier'], 1 + damage)
        self.assertAlmostEqual(bonuses['incoming_damage_multiplier'], 1 / (1 + defense))

    def test_get_cost_and_optional_local_initialization(self):
        state = self.state()
        result = self.get(state)
        self.assertEqual(result['candidates'], [[1, 1], [14, 1], [6, 1]])
        self.assertIn('本地规则', result['message'])
        self.assertEqual(state.wallets[imprints.CURRENCY], 1900)
        self.assertEqual(self.camp(state), dict(imprints=[], candidates=result['candidates'],
                                              selected=0, spent=100, roll=1))
        local = state.travel['yulingong']['local']
        self.assertEqual(set(local), {'nodes', 'camps', 'forge', 'receipts'})
        self.assertEqual(local['forge'], dict(pending=None, items={}, roll=0))
        self.assertEqual(state.travel['instance'], None)
        self.assertEqual(state.wallets['bound_silver'], 321)
        self.assertEqual(state.receipts, {'unrelated': {'kept': True}})
        imprints.validate_camps(local['camps'])

    def test_shared_ensure_local_is_the_only_initialization_provider(self):
        state = self.state()
        self.assertIsInstance(state, State)
        local = imprints.yulingong_state.ensure_local(state.travel)
        camps = local['camps']
        self.get(state)
        self.assertIs(imprints.yulingong_state.ensure_local(state.travel), local)
        self.assertIs(local['camps'], camps)
        self.assertIs(self.camp(state), camps['1:0'])
        self.select(state, 1)
        self.assertIs(state.travel['yulingong']['local'], local)
        imprints.yulingong_state.validate(state.travel['yulingong'])

    def test_pending_get_is_free_and_does_not_advance_roll(self):
        state = self.state(coins=100)
        first = self.get(state)
        before = copy.deepcopy(state)
        second = self.get(state)
        self.assertEqual(first['candidates'], second['candidates'])
        self.assertEqual(state, before)
        self.assertIn('未扣费', second['message'])

    def test_return_values_do_not_alias_persisted_pairs(self):
        state = self.state()
        result = self.get(state)
        result['candidates'][0][0] = 999
        result = self.get(state)
        self.assertEqual(result['candidates'][0], [1, 1])
        result['candidates'][1][1] = 999
        selected = self.select(state, 1)
        self.assertEqual(selected['pair'], [14, 1])
        selected['pair'][0] = 999
        self.assertEqual(self.camp(state)['imprints'], [[14, 1]])

    def test_all_three_select_indices_save_pair_without_extra_cost(self):
        for index, imprint_id in enumerate((1, 14, 6)):
            with self.subTest(index=index):
                state = self.state()
                self.get(state)
                wallet = copy.deepcopy(state.wallets)
                self.assertEqual(self.select(state, index)['pair'], [imprint_id, 1])
                self.assertEqual(state.wallets, wallet)
                self.assertEqual(self.camp(state), dict(imprints=[[imprint_id, 1]],
                    candidates=[], selected=index, spent=100, roll=1))
                imprints.validate_camps(state.travel['yulingong']['local']['camps'])

    def test_quality_cycles_and_nine_saved_imprint_limit(self):
        state = self.state()
        for number in range(9):
            result = self.choose(state, number % 3)
            self.assertEqual(result['pair'][1], number % 3 + 1)
        self.assertEqual(len(self.camp(state)['imprints']), 9)
        self.assertEqual(self.camp(state)['spent'], 900)
        self.assertEqual(state.wallets[imprints.CURRENCY], 1100)
        self.assert_rejected(state, IMPRINT_GET, dict(level=1, camp_pos=0))
        imprints.validate_camps(state.travel['yulingong']['local']['camps'])

    def test_select_without_candidates_and_duplicate_select_are_unchanged(self):
        state = self.state()
        req = dict(level=1, camp_pos=0, index=1)
        self.assert_rejected(state, IMPRINT_SELECT, req)
        self.choose(state, 1)
        self.assert_rejected(state, IMPRINT_SELECT, req)

    def test_insufficient_and_missing_wallet_never_initialize_or_change_state(self):
        for coins in (0, 99):
            state = self.state(coins=coins)
            self.assert_rejected(state, IMPRINT_GET, dict(level=1, camp_pos=0))
        state = self.state()
        del state.wallets[imprints.CURRENCY]
        self.assert_rejected(state, IMPRINT_GET, dict(level=1, camp_pos=0))
        state = self.state(coins=100)
        self.choose(state)
        self.assert_rejected(state, IMPRINT_GET, dict(level=1, camp_pos=0))

    def test_invalid_request_boundaries_never_mutate_draft(self):
        invalid = [
            (0, dict(level=1, camp_pos=0)),
            (True, dict(level=1, camp_pos=0)),
            (IMPRINT_GET, None),
            (IMPRINT_GET, {}),
            (IMPRINT_GET, dict(level=1, camp_pos=0, index=0)),
            (IMPRINT_SELECT, dict(level=1, camp_pos=0)),
        ]
        for route in (0, -1, 12, 101, True, '1', None):
            invalid.append((IMPRINT_GET, dict(level=route, camp_pos=0)))
        for camp in (-1, 6, True, '0', None):
            invalid.append((IMPRINT_GET, dict(level=1, camp_pos=camp)))
        for index in (-1, 3, True, '0', None):
            invalid.append((IMPRINT_SELECT, dict(level=1, camp_pos=0, index=index)))
        for pending in (False, True):
            state = self.state()
            if pending:
                self.get(state)
            for mid, req in invalid:
                with self.subTest(pending=pending, mid=mid, req=req):
                    self.assert_rejected(state, mid, req)

    def test_route_and_zero_based_camp_are_isolated(self):
        state = self.state()
        self.choose(state, 1, route=102, camp=5)
        before = copy.deepcopy(self.camp(state, 102, 5))
        self.choose(state, 2, route=1, camp=0)
        self.assertEqual(self.camp(state, 102, 5), before)
        self.assertEqual(set(state.travel['yulingong']['local']['camps']), {'102:5', '1:0'})
        self.assertEqual(self.camp(state, 1, 0)['imprints'], [[6, 1]])

    def test_existing_progress_and_other_local_components_are_preserved(self):
        state = self.state()
        state.travel['yulingong'] = dict(stamina=42, stamina_at=19, cleared_nodes=[1],
            forge_total_score=9, local=dict(nodes={'other': {'kept': 1}}, camps={},
                forge=dict(pending={'kept': 2}, items={'kept': 3}, roll=7),
                receipts={'kept': {'x': 4}}))
        before = copy.deepcopy(state.travel['yulingong'])
        self.choose(state)
        after = state.travel['yulingong']
        for field in ('stamina', 'stamina_at', 'cleared_nodes', 'forge_total_score'):
            self.assertEqual(after[field], before[field])
        for field in ('nodes', 'forge', 'receipts'):
            self.assertEqual(after['local'][field], before['local'][field])

    def test_reset_refunds_chosen_and_pending_cost_and_consumes_one(self):
        material = NormalItem(19211, 501, 3, 7, flags=1, use_count=2)
        unrelated = NormalItem(12345, 502, 6, 8)
        state = self.state(items=[material, unrelated])
        self.choose(state, 1)
        self.get(state)
        result = self.reset(state)
        self.assertEqual(result['refunded'], 200)
        self.assertIn('本地规则', result['message'])
        self.assertEqual(state.wallets[imprints.CURRENCY], 2000)
        self.assertEqual(state.items, [NormalItem(19211, 501, 2, 7, flags=1, use_count=2),
                                       unrelated])
        self.assertEqual(self.camp(state), dict(imprints=[], candidates=[], selected=0,
                                              spent=0, roll=2))
        imprints.validate_camps(state.travel['yulingong']['local']['camps'])

    def test_reset_pending_only_refunds_fee(self):
        state = self.state(coins=100, items=[NormalItem(19211, 501, 1, 7)])
        self.get(state)
        self.assertEqual(self.reset(state)['refunded'], 100)
        self.assertEqual(state.wallets[imprints.CURRENCY], 100)
        self.assertEqual(state.items, [])

    def test_reset_material_bound_first_and_preserves_other_stacks(self):
        unbound = NormalItem(19211, 501, 4, 1)
        bound = NormalItem(19211, 502, 1, 8, flags=1)
        expired = NormalItem(19211, 503, 2, 0, flags=1, expire_time=1)
        timed = NormalItem(19211, 504, 2, 2, flags=1, expire_time=2**32 - 1)
        warehouse = NormalItem(19211, 505, 2, 0, container=8, flags=1)
        state = self.state(items=[expired, unbound, timed, bound, warehouse])
        self.choose(state)
        self.reset(state)
        self.assertEqual(state.items, [expired, unbound, timed, warehouse])

    def test_reset_rejects_missing_or_wrong_container_material_without_mutation(self):
        for items in ([], [NormalItem(12345, 1, 1, 1)],
                      [EquipmentItem(19211, 1, 1, 10)],
                      [NormalItem(19211, 1, 1, 1, container=1)],
                      [NormalItem(19211, 1, 1, 1, container=8)],
                      [NormalItem(19211, 1, 1, 1, container=9)],
                      [NormalItem(19211, 1, 1, 1, expire_time=1)],
                      [NormalItem(19211, 1, 1, 1, expire_time=2**32 - 1)],
                      [NormalItem(19211, 1, 1, 1, subtype=13)]):
            with self.subTest(items=items):
                state = self.state(items=items)
                self.choose(state)
                self.assert_rejected(state, IMPRINT_RESET, dict(level=1, camp_pos=0))

    def test_reset_empty_or_already_reset_never_consumes_another_item(self):
        state = self.state(items=[NormalItem(19211, 501, 2, 7)])
        req = dict(level=1, camp_pos=0)
        self.assert_rejected(state, IMPRINT_RESET, req)
        self.choose(state)
        self.reset(state)
        self.assert_rejected(state, IMPRINT_RESET, req)
        self.assertEqual(state.items[0].count, 1)

    def test_reset_refund_overflow_is_atomic(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        state.travel.setdefault('pending', None)
        self.choose(state)
        state.wallets[imprints.CURRENCY] = imprints.MAX_MONEY - 99
        self.assert_rejected(state, IMPRINT_RESET, dict(level=1, camp_pos=0))

    def test_reset_preserves_roll_and_next_quality(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        self.choose(state)
        self.reset(state)
        self.assertEqual(self.get(state)['candidates'], [[1, 2], [14, 2], [6, 2]])
        self.assertEqual(self.camp(state)['roll'], 2)

    def test_roll_limit_rejects_get_without_spending(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        self.choose(state)
        self.reset(state)
        self.camp(state)['roll'] = imprints.MAX_ROLL
        imprints.validate_camps(state.travel['yulingong']['local']['camps'])
        self.assert_rejected(state, IMPRINT_GET, dict(level=1, camp_pos=0))

    def test_validator_accepts_generated_states_and_json_roundtrip(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        imprints.validate_camps({})
        for number in range(9):
            self.get(state)
            imprints.validate_camps(state.travel['yulingong']['local']['camps'])
            self.select(state, number % 3)
            imprints.validate_camps(state.travel['yulingong']['local']['camps'])
        cold = json.loads(json.dumps(state.travel))
        imprints.validate_camps(cold['yulingong']['local']['camps'])
        self.assertEqual(imprints.combat_bonuses(cold, 1, 0),
                         imprints.combat_bonuses(state.travel, 1, 0))
        self.reset(state)
        imprints.validate_camps(state.travel['yulingong']['local']['camps'])

    def test_validator_rejects_bad_keys_without_mutation(self):
        state = self.state()
        self.get(state)
        camp = self.camp(state)
        for key in (None, 1, '', '1', '1:0:1', '01:0', '1:00', '１:0',
                    '1:-1', '1:6', '0:0', '12:0', '101:0'):
            with self.subTest(key=key):
                value = {key: copy.deepcopy(camp)}
                before = copy.deepcopy(value)
                with self.assertRaises(ValueError):
                    imprints.validate_camps(value)
                self.assertEqual(value, before)
        for value in (None, [], {'1:0': []}, {'1:0': {}}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                imprints.validate_camps(value)

    def test_validator_rejects_bad_pairs_counters_and_pending_states(self):
        state = self.state()
        self.get(state)
        template = self.camp(state)
        replacements = [
            ('imprints', ()), ('imprints', [[1, 1]] * 10),
            ('imprints', [[2, 1]]), ('imprints', [[1, 0]]),
            ('imprints', [[1, 4]]), ('imprints', [[True, 1]]),
            ('imprints', [[1, True]]), ('imprints', [[1]]),
            ('imprints', [(1, 1)]), ('imprints', [None]),
            ('candidates', ()), ('candidates', [[1, 1]]),
            ('candidates', [[1, 1]] * 4), ('candidates', [[1, 1]] * 3),
            ('candidates', [[1, 2], [14, 2], [6, 2]]),
            ('selected', -1), ('selected', 3), ('selected', True), ('selected', 1),
            ('spent', -1), ('spent', 0), ('spent', True), ('spent', 101),
            ('roll', -1), ('roll', 0), ('roll', True),
            ('roll', imprints.MAX_ROLL + 1),
        ]
        for field, replacement in replacements:
            value = copy.deepcopy(template)
            value[field] = replacement
            with self.subTest(field=field, replacement=replacement):
                with self.assertRaises(ValueError):
                    imprints.validate_camps({'1:0': value})
        full_with_pending = dict(imprints=[[1, 1]] * 9, candidates=[[1, 1], [14, 1], [6, 1]],
                                 selected=0, spent=1000, roll=10)
        with self.assertRaises(ValueError):
            imprints.validate_camps({'1:0': full_with_pending})
        extra = dict(template, unrecognized=1)
        with self.assertRaises(ValueError):
            imprints.validate_camps({'1:0': extra})

    def test_resource_oserror_propagates_without_mutation(self):
        state = self.state()
        before = copy.deepcopy(state)
        with patch.object(imprints, 'route_level', side_effect=OSError('resource unavailable')):
            with self.assertRaisesRegex(OSError, 'resource unavailable'):
                self.get(state)
        self.assertEqual(state, before)

    def test_empty_and_pending_have_neutral_combat_multipliers(self):
        state = self.state()
        neutral = dict(max_hp_multiplier=1.0, outgoing_damage_multiplier=1.0,
                       incoming_damage_multiplier=1.0)
        before = copy.deepcopy(state)
        self.assertEqual(imprints.combat_bonuses(state.travel, 1, 0), neutral)
        self.assertEqual(state, before)
        self.get(state)
        before = copy.deepcopy(state)
        self.assertEqual(imprints.combat_bonuses(state.travel, 1, 0), neutral)
        self.assertEqual(state, before)

    def test_selected_imprints_change_actual_combat_numbers(self):
        state = self.state()
        self.choose(state, 0)  # 生命品质 1：+1%。
        self.choose(state, 1)  # 攻击品质 2：+4%。
        self.choose(state, 2)  # 防御品质 3：+4.5%。
        before = copy.deepcopy(state)
        bonuses = imprints.combat_bonuses(state.travel, 1, 0)
        self.assertAlmostEqual(1000 * bonuses['max_hp_multiplier'], 1010)
        self.assertAlmostEqual(1000 * bonuses['outgoing_damage_multiplier'], 1040)
        self.assertAlmostEqual(1000 * bonuses['incoming_damage_multiplier'], 1000 / 1.045)
        self.assertLess(1000 * bonuses['incoming_damage_multiplier'], 1000)
        self.assertEqual(state, before)

    def test_same_type_combat_effects_add_before_multiplying(self):
        state = self.state()
        for _ in range(3):
            self.choose(state, 1)
        bonuses = imprints.combat_bonuses(state.travel, 1, 0)
        self.assertAlmostEqual(bonuses['outgoing_damage_multiplier'], 1.12)
        self.assertEqual(bonuses['max_hp_multiplier'], 1.0)
        self.assertEqual(bonuses['incoming_damage_multiplier'], 1.0)

    def test_combat_effects_do_not_cross_routes_or_camps(self):
        state = self.state()
        self.choose(state, 1, route=102, camp=5)
        self.assertGreater(imprints.combat_bonuses(state.travel, 102, 5)['outgoing_damage_multiplier'], 1)
        for route, camp in ((1, 5), (102, 4), (1, 0)):
            with self.subTest(route=route, camp=camp):
                self.assertEqual(imprints.combat_bonuses(state.travel, route, camp),
                    dict(max_hp_multiplier=1.0, outgoing_damage_multiplier=1.0,
                         incoming_damage_multiplier=1.0))

    def test_reset_clears_combat_effects(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        self.choose(state, 1)
        self.assertGreater(imprints.combat_bonuses(state.travel, 1, 0)['outgoing_damage_multiplier'], 1)
        self.reset(state)
        self.assertEqual(imprints.combat_bonuses(state.travel, 1, 0),
            dict(max_hp_multiplier=1.0, outgoing_damage_multiplier=1.0,
                 incoming_damage_multiplier=1.0))

    def test_combat_scope_rejects_invalid_zero_based_coordinates(self):
        for route, camp in ((0, 0), (1, -1), (1, 6), (True, 0), (1, True)):
            with self.subTest(route=route, camp=camp), self.assertRaises(ValueError):
                imprints.combat_bonuses({}, route, camp)

    def test_only_caller_draft_changes_and_receipts_are_untouched(self):
        original = self.state()
        baseline = copy.deepcopy(original)
        proposed = copy.deepcopy(original)
        self.choose(proposed, 1)
        self.assertEqual(original, baseline)
        self.assertNotEqual(proposed, original)
        self.assertEqual(proposed.receipts, original.receipts)
        self.assertEqual(proposed.travel['yulingong']['local']['receipts'], {})

    def test_wire_query_tracks_get_select_pending_and_reset_fields(self):
        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        stages = (
            (IMPRINT_GET, None, 1900, (1, 1, 1)),
            (IMPRINT_SELECT, 0, 1900, (1.01, 1, 1)),
            (IMPRINT_GET, None, 1800, (1.01, 1, 1)),
            (IMPRINT_SELECT, 1, 1800, (1.01, 1.04, 1)),
            (IMPRINT_GET, None, 1700, (1.01, 1.04, 1)),
            (IMPRINT_SELECT, 2, 1700, (1.01, 1.04, 1 / 1.045)),
            (IMPRINT_GET, None, 1600, (1.01, 1.04, 1 / 1.045)),
            (IMPRINT_RESET, None, 2000, (1, 1, 1)),
        )
        for step, (mid, index, coins, expected_bonuses) in enumerate(stages):
            with self.subTest(step=step, mid=mid):
                req = dict(level=1, camp_pos=0)
                if index is not None:
                    req['index'] = index
                result = imprints.apply(state, mid, req)
                self.assertEqual(struct.unpack_from('>I', wire.imprint_result(mid, req, result), 4)[0],
                                 mid + 1)
                self.assertEqual(state.wallets[imprints.CURRENCY], coins)
                before = copy.deepcopy(state)
                packet = self.query(state)
                self.assert_camp_matches_snapshot(state, packet)
                bonuses = imprints.combat_bonuses(state.travel, 1, 0)
                for field, expected in zip(('max_hp_multiplier', 'outgoing_damage_multiplier',
                                            'incoming_damage_multiplier'), expected_bonuses):
                    self.assertAlmostEqual(bonuses[field], expected)
                cold = copy.deepcopy(state)
                cold.travel = json.loads(json.dumps(state.travel))
                self.assertEqual(self.query(cold), packet)
                self.assert_camp_matches_snapshot(cold, packet)
                self.assertEqual(imprints.combat_bonuses(cold.travel, 1, 0), bonuses)
                self.assertEqual(state, before)
        self.assertEqual(state.items, [])
        self.assertEqual(self.camp(state)['roll'], 4)

    def test_wire_select_reply_and_query_keep_same_zero_based_selected_index(self):
        for index in range(3):
            with self.subTest(index=index):
                state = self.state()
                self.get(state, route=102, camp=5)
                req = dict(level=102, camp_pos=5, index=index)
                result = imprints.apply(state, IMPRINT_SELECT, req)
                reply = wire.imprint_result(IMPRINT_SELECT, req, result)
                self.assertEqual(struct.unpack('>6i', reply[12:]),
                                 (102, 5, index, 0, *result['pair']))
                packet = self.query(state, route=102)
                self.assert_camp_matches_snapshot(state, packet, route=102, camp=5)
                _, camps = self.snapshot_camps(packet)
                self.assertEqual(camps[5]['selected'], index)
                self.assertTrue(all(camp['purchased'] == 0 for camp in camps[:5]))

    def test_native_snapshot_passes_selected_camp_state_to_wire_query(self):
        from native_yulingong import Yulingong, prepare_cycle

        state = self.state(items=[NormalItem(19211, 501, 1, 7)])
        self.choose(state, 2, route=102, camp=5)
        state.travel['yulingong']['stamina_at'] = 100
        prepare_cycle(SimpleNamespace(travel=state.travel), 102, now=100, can_reset=True)
        commit = Mock(side_effect=AssertionError('纯内存 snapshot 不应触发提交'))
        store = SimpleNamespace(state=state, _commit=commit)
        coordinator = SimpleNamespace(active=(None, None, SimpleNamespace(store=store)))
        handler = Yulingong(coordinator, emit=lambda *args, **kwargs: None, wall_clock=lambda: 100)
        for operation in (lambda: None, lambda: self.get(state, route=102, camp=5),
                          lambda: self.reset(state, route=102, camp=5)):
            operation()
            before = copy.deepcopy(state)
            packet = handler._snapshot(102)
            self.assert_camp_matches_snapshot(state, packet, route=102, camp=5)
            self.assertEqual(state, before)
        commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
