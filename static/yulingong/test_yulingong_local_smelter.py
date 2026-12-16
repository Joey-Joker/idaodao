"""本地冶炼纯草稿测试；不建Store、不提交、不读取角色存档。"""
import copy
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from native_items import EquipmentItem, NormalItem
from native_purchase_store import State
import yulingong_smelter as forge


ACTIVE = dict(phase='active', yulingong={})


class LocalSmelterTests(unittest.TestCase):
    def setUp(self):
        self.item = EquipmentItem(4030111, 101, 3, 0, use_count=2, expire_time=100)
        self.state = State(items=[self.item], powers={}, ready_at={},
                           wallets={forge.CURRENCY: 10000}, receipts={})
        self.state.travel['yulingong'] = dict(
            forge_total_score=0, local=dict(nodes={}, camps={}, forge=forge.initial(), receipts={}))
        self.data = self.state.travel['yulingong']['local']['forge']
        self.req = dict(bag_type=2, bag_pos=3, forge_type=0, target_attr=0)

    def reject(self, operation, req, message):
        before = copy.deepcopy(self.state)
        with self.assertRaisesRegex(ValueError, message):
            operation(self.state, req)
        self.assertEqual(self.state, before)

    def retain(self, attrs):
        self.data['items'][str(self.item.guid)] = dict(attrs)

    def test_initial_is_independent(self):
        other = forge.initial()
        self.assertEqual(other, dict(pending=None, items={}, roll=0))
        other['items']['1'] = {'21011': 1}
        self.assertEqual(self.data['items'], {})

    def test_real_templates_and_all_common_attribute_references(self):
        templates, attrs = forge._catalog()
        self.assertEqual(len(templates), 258)
        self.assertNotIn(19500, templates)
        common = {a for row in templates.values() for a in row['attrs']}
        self.assertEqual(len(common), 102)
        for attr in common:
            self.assertEqual(len(attrs[attr]), 7)
            source = forge._source(attr, 1)
            self.assertFalse(source['unresolved_nonzero'])
            self.assertTrue(any(source['primary']) or any(source['fight']))

    def test_forge_level_uses_explicit_local_cumulative_thresholds(self):
        thresholds = (0, 270, 900, 1890, 3240, 4950)
        for level, score in enumerate(thresholds, 1):
            with self.subTest(score=score):
                self.assertEqual(forge.forge_level(score), level)
                if score:
                    self.assertEqual(forge.forge_level(score - 1), level - 1)
        self.assertEqual(forge.forge_level(2**31 - 1), 6)

    def test_smelt_reuses_public_forge_level_and_keeps_score(self):
        self.state.travel['yulingong']['forge_total_score'] = 1890
        with patch.object(forge, 'forge_level', wraps=forge.forge_level) as level:
            result = forge.smelt(self.state, self.req)
        level.assert_called_once_with(1890)
        self.assertEqual(result['forge_level'], 4)
        self.assertEqual(self.state.travel['yulingong']['forge_total_score'], 1890)
        self.assertLessEqual(result['fields']['result_value'], 5)

    def test_ordinary_ui_modes_are_paid_and_echo_request(self):
        original = copy.deepcopy(self.state)
        for mode in (0, 1, 5):
            with self.subTest(mode=mode):
                draft = copy.deepcopy(original)
                result = forge.smelt(draft, dict(self.req, bag_type=0x30, forge_type=mode))
                self.assertEqual(result['fields']['forge_type'], mode)
                self.assertEqual(result['fields']['bag_type'], 0x30)
                self.assertEqual(result['fields']['item_guid'], self.item.guid)
                self.assertEqual(result['fields']['is_success'], 1)
                self.assertEqual(result['costs'], {forge.CURRENCY: 100})
                self.assertEqual(draft.wallets[forge.CURRENCY], 9900)
                data = draft.travel['yulingong']['local']['forge']
                self.assertEqual(data['pending']['bag_type'], 0x30)
                forge.validate_forge(data)

    def test_deterministic_result_and_paid_roll_sequence(self):
        other = copy.deepcopy(self.state)
        first = forge.smelt(self.state, self.req)
        self.assertEqual(first, forge.smelt(other, self.req))
        self.assertEqual(self.state, other)
        forge.smelt(self.state, self.req)
        self.assertEqual(self.data['roll'], 2)
        self.assertEqual(self.state.wallets[forge.CURRENCY], 9800)

    def test_options_supply_real_attr_ids_and_do_not_mutate(self):
        before = copy.deepcopy(self.state)
        options = forge.options(self.state, self.req)
        rows = options['CommonAttrArray']
        self.assertEqual(options['SmeltType'], 3)
        self.assertEqual([r['AttrID'] for r in rows], list(forge._catalog()[0][4030111]['attrs']))
        self.assertIn(21011, [r['AttrID'] for r in rows])
        self.assertTrue(all(r['AttrID'] > 10000 for r in rows))
        self.assertIn('非序号', options['message'])
        self.assertEqual(self.state, before)

    def test_targeted_ui_mode_uses_id_not_index(self):
        result = forge.smelt(self.state, dict(self.req, forge_type=4, target_attr=21011))
        self.assertEqual(result['fields']['target_attr'], 21011)
        self.assertEqual(result['costs'], {forge.CURRENCY: 200})
        self.reject(forge.smelt, dict(self.req, forge_type=4, target_attr=1), '不属于')

    def test_targeted_missing_id_lists_selectable_ids(self):
        self.reject(forge.smelt, dict(self.req, forge_type=4), '非序号.*21011')

    def test_unsupported_modes_explicitly_reject_without_charge(self):
        for mode in (6, 255):
            self.reject(forge.smelt, dict(self.req, forge_type=mode), '未支持')

    def test_balance_mode_requires_two_retained_attrs_and_zero_target(self):
        req = dict(self.req, forge_type=3)
        self.reject(forge.smelt, req, '至少2条')
        self.retain({'21011': 2})
        self.reject(forge.smelt, req, '至少2条')
        self.retain({'21011': 2, '21211': 4})
        self.reject(forge.smelt, dict(req, target_attr=21011), '请传0')

    def test_balance_mode_is_deterministic_paid_and_preserves_total(self):
        for attrs in ({'21011': 1, '21211': 1}, {'21011': 7, '21211': 7},
                      {'21011': 2, '21211': 5, '21051': 3},
                      {'21011': 1, '21211': 7, '21051': 2, '21091': 5}):
            with self.subTest(attrs=attrs):
                self.retain(attrs)
                other = copy.deepcopy(self.state)
                req = dict(self.req, forge_type=3, bag_type=0x30)
                balance = self.state.wallets[forge.CURRENCY]
                result = forge.smelt(self.state, req)
                self.assertEqual(result, forge.smelt(other, req))
                self.assertEqual(self.state, other)
                candidate = self.data['pending']
                self.assertEqual(candidate['attributes'].keys(), attrs.keys())
                self.assertEqual(sum(candidate['attributes'].values()), sum(attrs.values()))
                self.assertTrue(all(1 <= v <= 7 for v in candidate['attributes'].values()))
                self.assertEqual((candidate['target_attr'], candidate['value']), (0, 0))
                self.assertEqual(candidate['bag_type'], 0x30)
                self.assertEqual(result['fields']['forge_type'], 3)
                self.assertEqual(result['fields']['is_success'], 1)
                self.assertEqual(result['costs'], {forge.CURRENCY: 200})
                self.assertEqual(self.state.wallets[forge.CURRENCY], balance - 200)
                self.assertIn('总档位', result['message'])
                self.assertEqual(self.data['items']['101'], attrs)
                forge.validate_forge(self.data)

    def test_balance_save_keeps_full_candidate_and_actual_bonus(self):
        self.retain({'21011': 2, '21211': 5, '21051': 3})
        self.data['items']['202'] = {'21011': 4}
        before_items = list(self.state.items)
        previous_bonus = forge.bonus(self.state, ACTIVE)
        forge.smelt(self.state, dict(self.req, forge_type=3, bag_type=0x30))
        self.assertEqual(forge.bonus(self.state, ACTIVE), previous_bonus)
        candidate = dict(self.data['pending']['attributes'])
        forge.save(self.state, dict(self.req, is_save=True))
        self.assertEqual(self.data['items']['101'], candidate)
        self.assertEqual(self.data['items']['202'], {'21011': 4})
        self.assertEqual(self.state.items, before_items)
        self.assertIsNone(self.data['pending'])
        actual = forge.bonus(self.state, ACTIVE)
        expected_fight = [0] * 169
        for attr, tier in candidate.items():
            source = forge._source(int(attr), tier)
            expected_fight = [a + b for a, b in zip(expected_fight, source['fight'])]
        self.assertEqual(actual['fight'], expected_fight)

    def test_balance_continue_and_discard_preserve_saved_distribution(self):
        attrs = {'21011': 2, '21211': 5}
        self.retain(attrs)
        req = dict(self.req, forge_type=3)
        forge.smelt(self.state, req)
        forge.smelt(self.state, dict(req, bag_type=0x30))
        self.assertEqual(self.data['roll'], 2)
        self.assertEqual(self.state.wallets[forge.CURRENCY], 9600)
        self.assertEqual(sum(self.data['pending']['attributes'].values()), 7)
        forge.save(self.state, dict(self.req, is_save=False))
        self.assertEqual(self.data['items']['101'], attrs)
        self.assertIsNone(self.data['pending'])

    def test_balance_schema_roundtrip_rejects_changed_ids_total_or_bounds(self):
        self.retain({'21011': 2, '21211': 5})
        forge.smelt(self.state, dict(self.req, forge_type=3))
        data = json.loads(json.dumps(self.data))
        forge.validate_forge(data)
        for attrs in ({'21011': 2}, {'21011': 1, '21051': 6},
                      {'21011': 1, '21211': 1}, {'21011': 0, '21211': 7},
                      {'21011': 8, '21211': -1}, {'21011': True, '21211': 6}):
            invalid = copy.deepcopy(data)
            invalid['pending']['attributes'] = attrs
            with self.subTest(attrs=attrs), self.assertRaises(ValueError):
                forge.validate_forge(invalid)
        invalid = copy.deepcopy(data)
        invalid['pending']['target_attr'] = 21011
        with self.assertRaises(ValueError):
            forge.validate_forge(invalid)
        invalid = copy.deepcopy(data)
        invalid['pending']['forge_type'] = 1
        with self.assertRaises(ValueError):
            forge.validate_forge(invalid)

    def test_balance_insufficient_wallet_and_source_failure_are_atomic(self):
        self.retain({'21011': 2, '21211': 5})
        req = dict(self.req, forge_type=3)
        self.state.wallets[forge.CURRENCY] = 199
        self.reject(forge.smelt, req, '200飞羽币')
        self.state.wallets[forge.CURRENCY] = 10000
        before = copy.deepcopy(self.state)
        with patch.object(forge, '_source', side_effect=[{}, OSError('second source')]):
            with self.assertRaisesRegex(OSError, 'second source'):
                forge.smelt(self.state, req)
        self.assertEqual(self.state, before)
        forge.smelt(self.state, req)
        before = copy.deepcopy(self.state)
        with patch.object(forge, '_source', side_effect=[{}, OSError('second source')]):
            with self.assertRaisesRegex(OSError, 'second source'):
                forge.save(self.state, dict(self.req, is_save=True))
        self.assertEqual(self.state, before)

    def test_continuing_same_item_accepts_mode5_and_echoes_alias(self):
        forge.smelt(self.state, self.req)
        target = self.data['pending']['target_attr']
        forge.smelt(self.state, dict(self.req, bag_type=0x30, forge_type=5, target_attr=target))
        self.assertEqual(self.data['pending']['forge_type'], 5)
        self.assertEqual(self.data['pending']['bag_type'], 0x30)
        self.assertEqual(self.data['roll'], 2)
        self.assertEqual(self.state.wallets[forge.CURRENCY], 9800)

    def test_ordinary_cannot_buy_targeted_roll_for_lower_cost(self):
        self.reject(forge.smelt, dict(self.req, forge_type=5, target_attr=21011), '定向请用模式4')

    def test_another_pending_guid_blocks_new_item(self):
        forge.smelt(self.state, self.req)
        self.state.items.append(replace(self.item, guid=102, position=4))
        self.reject(forge.smelt, dict(self.req, bag_pos=4, forge_type=5), '另一块')

    def test_bag_slot_and_request_integer_boundaries(self):
        for req in (dict(self.req, bag_type=0x31), dict(self.req, bag_type=True),
                    dict(self.req, bag_pos=-1), dict(self.req, bag_pos=65536),
                    dict(self.req, bag_pos=4), dict(self.req, forge_type=True),
                    dict(self.req, target_attr=-1), dict(self.req, target_attr=2**31)):
            self.reject(forge.smelt, req, '本地冶炼')
        self.state.items.append(self.item)
        self.reject(forge.smelt, self.req, '唯一物品')

    def test_only_actual_warplate_equipment_is_eligible(self):
        for item in (NormalItem(19500, 101, 1, 3), NormalItem(4030111, 101, 1, 3),
                     replace(self.item, template_id=1)):
            self.state.items[:] = [item]
            self.reject(forge.smelt, self.req, '真实战牌')
        self.state.items[:] = [replace(self.item, container=1)]
        self.reject(forge.smelt, self.req, '唯一物品')

    def test_insufficient_or_missing_coins_never_generate(self):
        for wallets in ({forge.CURRENCY: 99}, {}):
            self.state.wallets = wallets
            self.reject(forge.smelt, self.req, '100飞羽币')

    def test_four_attribute_cap_and_selection(self):
        attrs = {str(a): 1 for a in forge._catalog()[0][4030111]['attrs'][:4]}
        self.retain(attrs)
        self.assertEqual({r['AttrID'] for r in forge.options(self.state, self.req)['CommonAttrArray']},
                         {int(a) for a in attrs})
        self.reject(forge.smelt, dict(self.req, forge_type=4, target_attr=21101), '最多保留4')
        result = forge.smelt(self.state, self.req)
        self.assertIn(str(result['fields']['target_attr']), attrs)
        forge.save(self.state, dict(self.req, is_save=True))
        self.assertEqual(len(self.data['items']['101']), 4)

    def test_keep_preserves_other_attrs_item_extensions_and_other_state(self):
        self.retain({'21211': 3})
        before = copy.deepcopy(self.state)
        forge.smelt(self.state, dict(self.req, bag_type=0x30, forge_type=4, target_attr=21011))
        candidate = dict(self.data['pending'])
        result = forge.save(self.state, dict(self.req, is_save=1))
        self.assertEqual(result['fields']['bag_type'], 2)
        self.assertEqual(self.data['items']['101'], {'21211': 3, '21011': candidate['value']})
        self.assertIsNone(self.data['pending'])
        self.assertEqual(self.state.items, before.items)
        for key in ('nodes', 'camps', 'receipts'):
            self.assertEqual(self.state.travel['yulingong']['local'][key],
                             before.travel['yulingong']['local'][key])
        self.assertEqual(self.state.receipts, before.receipts)
        self.assertEqual(self.state.powers, before.powers)
        self.assertEqual(self.state.next_guid, before.next_guid)

    def test_discard_orphan_candidate_keeps_saved_attrs_and_fee(self):
        self.retain({'21011': 2})
        forge.smelt(self.state, self.req)
        self.state.items.clear()
        forge.save(self.state, dict(self.req, bag_type=0x30, is_save=0))
        self.assertIsNone(self.data['pending'])
        self.assertEqual(self.data['items']['101'], {'21011': 2})
        self.assertEqual(self.state.wallets[forge.CURRENCY], 9900)

    def test_save_rejects_missing_moved_replaced_or_wrong_position(self):
        self.reject(forge.save, dict(self.req, is_save=1), '没有')
        forge.smelt(self.state, self.req)
        self.reject(forge.save, dict(self.req, bag_pos=4, is_save=1), '没有')
        self.reject(forge.save, dict(self.req, is_save=2), '保留标记')
        self.state.items[:] = [replace(self.item, guid=102)]
        self.reject(forge.save, dict(self.req, is_save=True), 'GUID')
        self.state.items[:] = [replace(self.item, position=4)]
        self.reject(forge.save, dict(self.req, is_save=True), '唯一物品')

    def test_save_echoes_native_bag_for_local_alias_candidate(self):
        forge.smelt(self.state, self.req)
        result = forge.save(self.state, dict(self.req, bag_type=0x30, is_save=1))
        self.assertEqual(result['fields']['bag_type'], 0x30)

    def test_quench_consumes_configured_rate_and_add_level_on_success(self):
        self.retain({'21011': 6, '21211': 7})
        config = copy.deepcopy(forge.resources())
        config['forge_levels']['1']['iForgeCuiLianRate'] = '100'
        config['forge_levels']['1']['iForgeCuiLianAddLevel'] = '3'
        with patch.object(forge, 'resources', return_value=config):
            result = forge.smelt(self.state, dict(self.req, forge_type=2))
        self.assertEqual(result['fields']['target_attr'], 21011)
        self.assertEqual(result['fields']['result_value'], 7)
        self.assertEqual(result['fields']['is_success'], 1)
        self.assertEqual(result['costs'], {forge.CURRENCY: 300})
        self.assertEqual(self.data['items']['101']['21011'], 6)

    def test_failed_quench_is_paid_but_preserves_existing_candidate(self):
        self.retain({'21011': 1})
        forge.smelt(self.state, self.req)
        pending = dict(self.data['pending'])
        config = copy.deepcopy(forge.resources())
        config['forge_levels']['1']['iForgeCuiLianRate'] = '0'
        with patch.object(forge, 'resources', return_value=config):
            result = forge.smelt(self.state, dict(self.req, forge_type=2, target_attr=21011))
        self.assertEqual(result['fields']['is_success'], 0)
        self.assertEqual(self.data['pending'], pending)
        self.assertEqual(self.data['items']['101']['21011'], 1)
        self.assertEqual(self.state.wallets[forge.CURRENCY], 9600)
        self.assertEqual(self.data['roll'], 2)

    def test_quench_requires_retained_unmaxed_attr(self):
        self.reject(forge.smelt, dict(self.req, forge_type=2), '未满7档')
        self.retain({'21011': 7})
        self.reject(forge.smelt, dict(self.req, forge_type=2, target_attr=21011), '未满7档')

    def test_schema_json_roundtrip_native_alias_and_continue_mode(self):
        forge.smelt(self.state, dict(self.req, bag_type=0x30, forge_type=5))
        data = json.loads(json.dumps(self.data))
        before = copy.deepcopy(data)
        forge.validate_forge(data)
        self.assertEqual(data, before)
        self.assertEqual(set(data['pending']),
                         {'guid', 'bag_type', 'bag_pos', 'forge_type', 'target_attr', 'value'})
        self.assertTrue(all(type(v) is int for v in data['pending'].values()))

    def test_schema_rejects_bad_bounds_keys_and_types(self):
        cases = [dict(pending=None, items={}, roll=True),
                 dict(pending=None, items={}, roll=-1),
                 dict(pending=None, items={}, roll=forge.MAX_ROLL + 1),
                 dict(pending=None, items={'01': {'21011': 1}}, roll=0),
                 dict(pending=None, items={'1': {'021011': 1}}, roll=0),
                 dict(pending=None, items={'1': {'21011': True}}, roll=0),
                 dict(pending=None, items={'1': {'21011': 8}}, roll=0),
                 dict(pending=None, items={'1': {'1': 1}}, roll=0)]
        forge.smelt(self.state, self.req)
        for field, value in (('guid', 0), ('bag_type', 0x31), ('bag_pos', -1),
                             ('forge_type', 3), ('target_attr', 1), ('value', 0)):
            invalid = copy.deepcopy(self.data)
            invalid['pending'][field] = value
            cases.append(invalid)
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ValueError):
                forge.validate_forge(data)

    def test_roll_exhaustion_never_spends(self):
        self.data['roll'] = forge.MAX_ROLL
        self.reject(forge.smelt, self.req, '轮次')

    def test_resource_oserror_propagates_before_draft_mutation(self):
        before = copy.deepcopy(self.state)
        with patch.object(forge, '_catalog', side_effect=OSError('resource unreadable')):
            with self.assertRaisesRegex(OSError, 'resource unreadable'):
                forge.smelt(self.state, self.req)
        self.assertEqual(self.state, before)

    def test_bonus_is_real_hp_source_applied_to_profile(self):
        from native_growth_profile import apply_sources, resources
        self.retain({'21011': 1})
        source = forge.bonus(self.state, ACTIVE)
        self.assertEqual(source['fight'][0], 720)
        self.assertEqual(source['active_guids'], [101])
        base = dict(id=next(iter(resources()[-1])), primary=[0] * 6,
                    fight=[1000] + [0] * 168, powers={0: 1000, 1: 0})
        result = apply_sources(base, [source])
        self.assertEqual(result['fight'][0], 1720)
        self.assertEqual(result['powers'][0], 1720)
        self.assertEqual(base['fight'][0], 1000)

    def test_bonus_only_in_active_or_complete_yulingong(self):
        self.retain({'21011': 1})
        for context in (None, {}, {'phase': 'active'}, dict(phase='failed', yulingong={})):
            self.assertFalse(any(forge.bonus(self.state, context)['fight']))
        self.assertEqual(forge.bonus(self.state, dict(phase='complete', yulingong={}))['fight'][0], 720)

    def test_pending_unowned_and_nonwar_items_do_not_grant_bonus(self):
        forge.smelt(self.state, self.req)
        self.assertEqual(forge.bonus(self.state, ACTIVE)['active_guids'], [])
        self.retain({'21011': 1})
        for items in ([], [NormalItem(4030111, 101, 1, 3)],
                      [replace(self.item, template_id=1)], [replace(self.item, container=9)]):
            self.state.items[:] = items
            self.assertEqual(forge.bonus(self.state, ACTIVE)['active_guids'], [])

    def test_bonus_selects_one_strongest_per_slot_then_lowest_guid(self):
        self.state.items[:] = [self.item, replace(self.item, guid=102, position=4),
                               replace(self.item, guid=103, position=5)]
        self.data['items'] = {'101': {'21011': 1}, '102': {'21011': 2}, '103': {'21011': 2}}
        source = forge.bonus(self.state, ACTIVE)
        self.assertEqual(source['active_guids'], [102])
        self.assertEqual(source['fight'][0], forge._source(21011, 2)['fight'][0])

    def test_bonus_caps_at_six_slots_including_equipped_cards(self):
        self.state.items[:] = []
        for slot in range(1, 7):
            item = replace(self.item, template_id=4030110 + slot, guid=100 + slot, position=slot)
            self.state.items.append(item)
            self.data['items'][str(item.guid)] = {'21011': 1}
        for n in range(10):
            item = replace(self.item, guid=200 + n, position=10 + n)
            self.state.items.append(item)
            self.data['items'][str(item.guid)] = {'21011': 1}
        self.state.equipped.append(replace(self.state.items.pop(0), container=8))
        before = copy.deepcopy(self.state)
        source = forge.bonus(self.state, ACTIVE)
        self.assertEqual(source['active_guids'], [101, 102, 103, 104, 105, 106])
        self.assertEqual(source['fight'][0], 6 * 720)
        self.assertEqual(self.state, before)


if __name__ == '__main__':
    unittest.main()
