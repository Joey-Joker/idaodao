"""真实 GUID 方案与本地战力纯模块测试；不启动宿主、不打开存档或客户端。"""
import copy
from dataclasses import replace
from decimal import Decimal, ROUND_FLOOR
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions
from native_items import EquipmentItem, NormalItem
from native_purchase_store import State
from travel_state import default_progress
import yulingong_gear as gear
import yulingong_plans as plans
import yulingong_smelter as smelter
import yulingong_state as state


ACTIVE = dict(id=71, phase='active', yulingong={})


class YulingongPlansTests(unittest.TestCase):
    def draft(self):
        proposed = State(items=[], wallets={smelter.CURRENCY: 10000, 'bound_silver': 321},
                         travel=default_progress(), receipts={'unrelated': {'kept': True}},
                         powers={}, ready_at={})
        state.ensure_local(proposed.travel)
        return proposed

    def card(self, proposed, slot, guid, position=None):
        tid = next(int(k) for k, v in gear.catalog()['cards'].items() if v['slot'] == slot)
        item = EquipmentItem(tid, guid, len(proposed.items) if position is None else position, 0)
        proposed.items.append(item)
        return item

    def yufu(self, proposed, kind, guid):
        tid = next(int(k) for k, v in gear.catalog()['yufu'].items() if v['kind'] == kind)
        item = EquipmentItem(tid, guid, len(proposed.items), 0)
        proposed.items.append(item)
        return item

    def kept_forge(self, proposed, item, tier):
        template = smelter._catalog()[0][item.template_id]
        attr = str(template['attrs'][0])
        forge = state.local_progress(proposed.travel)['forge']
        forge['items'][str(item.guid)] = {attr: tier}
        smelter.validate_forge(forge)

    def assert_rejected(self, proposed, operation, *args):
        before = copy.deepcopy(proposed)
        with self.assertRaises(ValueError):
            operation(proposed, *args)
        self.assertEqual(proposed, before)

    def test_optional_defaults_are_fresh_and_reads_do_not_initialize(self):
        for travel in ({}, default_progress()):
            before = copy.deepcopy(travel)
            first = plans.info(travel)
            first['entries']['1'] = {}
            self.assertEqual(plans.info(travel), dict(selected=None, entries={}, shared_snapshot=None))
            self.assertEqual(plans.referenced_guids(travel), ())
            self.assertEqual(travel, before)
        plans.validate_plans(plans.initial())

    def test_three_real_guid_plans_switch_rename_overwrite_and_delete(self):
        proposed = self.draft()
        for i in range(1, 4):
            self.card(proposed, 1, 500 + i)
            plans.save(proposed, i, {'card:1': str(500 + i)}, f'配装{i}')
        self.assertIsNone(plans.info(proposed.travel)['selected'])
        for i in (3, 1, 2):
            plans.load(proposed, i)
            self.assertEqual(plans.info(proposed.travel)['selected'], i)
            self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], [str(500 + i)])
        plans.rename(proposed, 2, '稳定配装')
        plans.save(proposed, 2, {'card:1': '503'})
        self.assertEqual(plans.info(proposed.travel)['entries']['2']['name'], '稳定配装')
        self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['503'])
        plans.delete(proposed, 1)
        self.assertEqual(plans.info(proposed.travel)['selected'], 2)
        plans.delete(proposed, 2)
        self.assertIsNone(plans.info(proposed.travel)['selected'])
        self.assertEqual(plans.info(proposed.travel)['entries'].keys(), {'3'})
        plans.validate_plans(plans.info(proposed.travel))

    def test_auto_selection_matches_kept_forge_rank_and_guid_tie_break(self):
        proposed = self.draft()
        first = self.card(proposed, 1, 503)
        second = self.card(proposed, 1, 501)
        third = self.card(proposed, 2, 502)
        for item in (first, second, third):
            self.kept_forge(proposed, item, 3)
        self.assertEqual(plans.automatic_slots(proposed), {'card:1': '501', 'card:2': '502'})
        self.assertEqual(smelter.bonus(proposed, ACTIVE)['active_guids'], [501, 502])
        plans.save(proposed, 1)
        self.assertEqual({s: r['guid'] for s, r in plans.info(proposed.travel)['entries']['1']['slots'].items()},
                         {'card:1': '501', 'card:2': '502'})
        self.kept_forge(proposed, first, 4)
        self.assertEqual(plans.automatic_slots(proposed)['card:1'], '503')
        plans.load(proposed, 1)
        self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['501', '502'])

    def test_cards_without_forge_are_real_base_gear_and_empty_plan_is_explicit(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['501'])
        self.assertTrue(plans.sources(proposed, ACTIVE)['sources'])
        plans.save(proposed, 1, {})
        plans.load(proposed, 1)
        self.assertEqual(plans.sources(proposed, ACTIVE)['sources'], [])
        plans.delete(proposed, 1)
        self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['501'])

    def test_card_set_achievements_require_effective_pieces_from_the_same_set(self):
        proposed = self.draft()
        proposed.travel['instance'] = ACTIVE
        templates = (4030111, 4030112, 4030113, 4030114, 4030123, 4030124)
        proposed.items = [EquipmentItem(tid, 501 + i, i, 0) for i, tid in enumerate(templates)]
        plans.save(proposed, 1, {})
        plans.load(proposed, 1)
        plans.save(proposed, 2, {'card:1': '501', 'card:2': '502', 'card:3': '505', 'card:4': '506'})
        plans.save(proposed, 3, {'card:1': '501', 'card:2': '502', 'card:3': '503', 'card:4': '504'})
        rows = achievement_catalog()['requirements']

        def counts():
            conditions = Conditions(proposed, dict(career=0, level=150))
            return conditions.value(rows['19125']), conditions.value(rows['19137'])

        self.assertEqual(counts(), (None, None))
        plans.load(proposed, 2)
        self.assertEqual(sorted((row['set_id'], row['threshold'])
                                for row in plans.sources(proposed, ACTIVE)['details'] if row['kind'] == 'set'),
                         [(501, 2), (502, 2)])
        self.assertEqual(counts(), (1, None))
        plans.load(proposed, 3)
        self.assertEqual(counts(), (1, 1))

    def test_all_six_card_slots_and_yufu_slot_limits_use_actual_catalog(self):
        proposed = self.draft()
        selected = {}
        for slot in range(1, 7):
            self.card(proposed, slot, 500 + slot)
            selected[f'card:{slot}'] = str(500 + slot)
        for kind, count, start in (('active', 1, 600), ('exclusive', 3, 610), ('common', 3, 620)):
            for index in range(1, count + 1):
                self.yufu(proposed, kind, start + index)
                selected[f'{kind}:{index}'] = str(start + index)
        before = copy.deepcopy(proposed.items)
        plans.save(proposed, 1, selected)
        plans.load(proposed, 1)
        result = plans.sources(proposed, ACTIVE)
        self.assertEqual(len(result['card_guids']), 6)
        self.assertEqual(len(result['yufu_guids']), 7)
        self.assertEqual(len(set(result['active_guids'])), 13)
        self.assertEqual(proposed.items, before)
        plans.validate_plans(plans.info(proposed.travel))
        self.assert_rejected(proposed, plans.save, 2, {'common:4': '621'})
        self.assert_rejected(proposed, plans.save, 2, {'active:2': '601'})

    def test_duplicate_guid_wrong_slot_normal_item_and_noncanonical_guid_rejected(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        proposed.items.append(NormalItem(19000, 502, 1, 1))
        for slots in ({'card:1': '501', 'card:2': '501'}, {'card:2': '501'},
                      {'active:1': '501'}, {'card:1': '502'}, {'card:1': '999'},
                      {'card:1': 501}, {'card:1': True}, {'card:1': '0501'},
                      {'card:1': str(2**64)}, {'card:0': '501'}, {1: '501'}):
            with self.subTest(slots=slots):
                self.assert_rejected(proposed, plans.save, 1, slots)
        proposed.items.append(replace(proposed.items[0], position=2))
        self.assert_rejected(proposed, plans.save, 1, {'card:1': '501'})

    def test_same_real_guid_can_be_reused_between_presets_without_copying_items(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        before = copy.deepcopy(proposed.items)
        for i in range(1, 4):
            plans.save(proposed, i, {'card:1': '501'})
        self.assertEqual(plans.referenced_guids(proposed.travel), (501,))
        self.assertEqual(proposed.items, before)
        self.assertEqual(len(proposed.items), 1)

    def test_missing_moved_template_changed_or_storage_changed_rejects_whole_load(self):
        for change in ('missing', 'position', 'container', 'template', 'storage'):
            with self.subTest(change=change):
                proposed = self.draft()
                a = self.card(proposed, 1, 501)
                b = self.card(proposed, 2, 502)
                plans.save(proposed, 1, {'card:1': '501', 'card:2': '502'})
                plans.save(proposed, 2, {})
                plans.load(proposed, 2)
                if change == 'missing':
                    proposed.items.remove(b)
                elif change == 'position':
                    proposed.items[1] = replace(b, position=9)
                elif change == 'container':
                    proposed.items[1] = replace(b, container=3)
                elif change == 'template':
                    proposed.items[1] = replace(b, template_id=a.template_id)
                else:
                    proposed.items.remove(b)
                    proposed.equipped.append(replace(b, container=1, position=2))
                self.assert_rejected(proposed, plans.load, 1)
                self.assertEqual(plans.info(proposed.travel)['selected'], 2)

    def test_selected_stale_plan_never_silently_falls_back_to_automatic(self):
        proposed = self.draft()
        alternate = self.card(proposed, 1, 501)
        chosen = self.card(proposed, 1, 502)
        self.kept_forge(proposed, alternate, 7)
        self.kept_forge(proposed, chosen, 1)
        plans.save(proposed, 1, {'card:1': '502'})
        plans.load(proposed, 1)
        proposed.items.pop()
        before = copy.deepcopy(proposed)
        result = plans.sources(proposed, ACTIVE)
        self.assertEqual(result['selection'], 1)
        self.assertEqual(result['sources'], [])
        self.assertEqual(result['active_guids'], [])
        self.assertEqual(result['invalid'][0]['guid'], '502')
        self.assertEqual(result['invalid'][0]['reason'], 'missing')
        self.assertEqual(result['details'], result['invalid'])
        self.assertEqual(plans.automatic_slots(proposed), {'card:1': '501'})
        self.assertEqual(proposed, before)
        plans.validate_plans(plans.info(proposed.travel))

    def test_native_bag_move_follows_guid_but_load_keeps_saved_position_anchor(self):
        from native_inventory_transfer import move_stack
        proposed = self.draft()
        item = self.card(proposed, 1, 501)
        self.kept_forge(proposed, item, 3)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        previous = plans.sources(proposed, ACTIVE)
        moved, operation = move_stack({(2, 0): item}, (2, 0), (2, 9), 1, {}, None)
        self.assertEqual(operation, 'move')
        proposed.items = list(moved.values())
        before = copy.deepcopy(proposed)
        self.assertEqual(plans.sources(proposed, ACTIVE), previous)
        panel = plans.panel_snapshot(proposed)
        self.assertEqual(panel['entries']['1']['moved_slots'], ['card:1'])
        self.assertFalse(panel['entries']['1']['load_enabled'])
        self.assertEqual(panel['entries']['1']['current_slots']['card:1']['position'], 9)
        self.assertEqual(proposed, before)
        self.assert_rejected(proposed, plans.load, 1)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        self.assertTrue(plans.panel_snapshot(proposed)['entries']['1']['load_enabled'])

    def test_selected_guid_follows_both_actual_equipment_pages_without_changing_anchors(self):
        for container in (1, 8):
            proposed = self.draft()
            item = self.card(proposed, 1, 501)
            plans.save(proposed, 1, {'card:1': '501'})
            plans.load(proposed, 1)
            previous = plans.sources(proposed, ACTIVE)
            proposed.items.remove(item)
            proposed.equipped.append(replace(item, container=container, position=0))
            before = copy.deepcopy(proposed)
            self.assertEqual(plans.sources(proposed, ACTIVE), previous)
            self.assertEqual(plans.info(proposed.travel)['entries']['1']['slots']['card:1']['storage'], 'items')
            self.assertEqual(proposed, before)
            self.assert_rejected(proposed, plans.load, 1)

    def test_invalid_reference_never_adds_base_forge_or_set_bonuses_and_keeps_valid_piece(self):
        for change, reason in (('missing', 'missing'), ('storage', 'disallowed_storage'),
                               ('template', 'template_changed'), ('normal', 'template_changed'),
                               ('expiry', 'not_permanent'), ('duplicate', 'ambiguous_guid')):
            with self.subTest(change=change):
                proposed = self.draft()
                first = self.card(proposed, 1, 501)
                second = self.card(proposed, 2, 502)
                self.kept_forge(proposed, second, 7)
                plans.save(proposed, 1, {'card:1': '501', 'card:2': '502'})
                plans.load(proposed, 1)
                if change == 'missing':
                    proposed.items.remove(second)
                elif change == 'storage':
                    proposed.items[1] = replace(second, container=3)
                elif change == 'template':
                    proposed.items[1] = replace(second, template_id=first.template_id)
                elif change == 'normal':
                    proposed.items[1] = NormalItem(second.template_id, 502, 1, 1)
                elif change == 'expiry':
                    proposed.items[1] = replace(second, expire_time=123)
                else:
                    proposed.equipped.append(replace(second, container=1, position=0))
                before = copy.deepcopy(proposed)
                result = plans.sources(proposed, ACTIVE)
                expected = gear.sources(proposed, ['501'], [])
                self.assertEqual(result['sources'], expected['sources'])
                self.assertEqual(result['multipliers'], expected['multipliers'])
                self.assertEqual(result['active_guids'], ['501'])
                self.assertEqual([(r['guid'], r['reason']) for r in result['invalid']], [('502', reason)])
                self.assertEqual(result['details'][-1], result['invalid'][0])
                self.assertEqual(proposed, before)

    def test_discarded_active_yufu_marks_auxiliaries_invalid_without_replacing_active(self):
        from native_inventory_discard import discard_rules
        proposed = self.draft()
        active = self.yufu(proposed, 'active', 601)
        exclusive = self.yufu(proposed, 'exclusive', 602)
        common = self.yufu(proposed, 'common', 603)
        self.yufu(proposed, 'active', 604)
        plans.save(proposed, 1, {'active:1': '601', 'exclusive:1': '602', 'common:1': '603'})
        plans.load(proposed, 1)
        self.assertTrue(all(discard_rules()[i.template_id] for i in (active, exclusive, common)))
        proposed.items.remove(active)
        proposed.travel = json.loads(json.dumps(proposed.travel))
        before = copy.deepcopy(proposed)
        plans.validate_plans(plans.info(proposed.travel))
        result = plans.sources(proposed, ACTIVE)
        self.assertEqual(result['sources'], [])
        self.assertEqual(result['yufu_guids'], [])
        self.assertEqual([(r['guid'], r['reason']) for r in result['invalid']],
                         [('601', 'missing'), ('602', 'active_yufu_required'), ('603', 'active_yufu_required')])
        self.assertEqual(proposed, before)

    def test_nonpermanent_or_extended_items_are_not_equippable_plans(self):
        for change in (dict(expire_time=123), dict(expire_duration=123),
                       dict(lingshi={}), dict(wenxin={}), dict(use_count=1)):
            proposed = self.draft()
            item = self.card(proposed, 1, 501)
            proposed.items[0] = replace(item, **change)
            self.assert_rejected(proposed, plans.save, 1, {'card:1': '501'})

    def test_compatible_yufu_contract_is_enforced_before_publishing(self):
        proposed = self.draft()
        self.yufu(proposed, 'exclusive', 601)
        self.assert_rejected(proposed, plans.save, 1, {'exclusive:1': '601'})
        self.yufu(proposed, 'active', 602)
        plans.save(proposed, 1, {'active:1': '602', 'exclusive:1': '601'})
        self.assertEqual(plans.info(proposed.travel)['entries'].keys(), {'1'})

    def test_source_replaces_auto_forge_and_never_stacks_unselected_guid(self):
        proposed = self.draft()
        a = self.card(proposed, 1, 501)
        b = self.card(proposed, 1, 502)
        self.kept_forge(proposed, a, 7)
        self.kept_forge(proposed, b, 1)
        plans.save(proposed, 1, {'card:1': '502'})
        plans.load(proposed, 1)
        before = copy.deepcopy(proposed)
        result = plans.sources(proposed, ACTIVE)
        self.assertEqual(smelter.bonus(proposed, ACTIVE)['active_guids'], [501])
        extras = [r for r in result['sources'] if r.get('source_kind') == 'local_yulingong_smelter']
        self.assertEqual(len(extras), 1)
        self.assertEqual(extras[0]['active_guids'], [502])
        base = gear.sources(proposed, ['502'], [])
        self.assertEqual(result['sources'][:-1], base['sources'])
        self.assertEqual(result['multipliers'], base['multipliers'])
        self.assertEqual(proposed, before)
        result['sources'][0]['fight'][0] = -999
        self.assertNotEqual(plans.sources(proposed, ACTIVE)['sources'][0]['fight'][0], -999)

    def test_real_pending_forge_cannot_be_loaded_or_implicitly_accepted(self):
        proposed = self.draft()
        item = self.card(proposed, 1, 501)
        self.kept_forge(proposed, item, 1)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        before_sources = plans.sources(proposed, ACTIVE)
        smelter.smelt(proposed, dict(bag_type=2, bag_pos=0, forge_type=1, target_attr=0))
        pending = copy.deepcopy(state.local_progress(proposed.travel)['forge']['pending'])
        self.assert_rejected(proposed, plans.load, 1)
        self.assert_rejected(proposed, plans.save, 2, {'card:1': '501'})
        self.assertEqual(plans.sources(proposed, ACTIVE), before_sources)
        self.assertEqual(state.local_progress(proposed.travel)['forge']['pending'], pending)

    def test_equipment_pages_are_referenced_without_moving_ordinary_role_equipment(self):
        for container in (1, 8):
            proposed = self.draft()
            item = self.card(proposed, 1, 501)
            proposed.items.remove(item)
            proposed.equipped.append(replace(item, container=container, position=0))
            before = copy.deepcopy(proposed.equipped)
            plans.save(proposed, 1, {'card:1': '501'})
            plans.load(proposed, 1)
            self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['501'])
            self.assertEqual(proposed.equipped, before)
            self.assertEqual(proposed.items, [])

    def test_world_and_loading_context_produce_no_local_sources(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        for context in (None, {}, dict(phase='active'), dict(ACTIVE, phase='loading')):
            result = plans.sources(proposed, context)
            self.assertEqual(result['sources'], [])
            self.assertEqual(result['active_guids'], [])
        self.assertEqual(plans.sources(proposed, dict(ACTIVE, phase='complete'))['card_guids'], ['501'])

    def test_preview_plan_does_not_switch_or_mutate_state(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        self.card(proposed, 1, 502)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.save(proposed, 2, {'card:1': '502'})
        plans.load(proposed, 1)
        before = copy.deepcopy(proposed)
        self.assertEqual(plans.sources(proposed, ACTIVE, plan_slot=2)['card_guids'], ['502'])
        self.assertEqual(proposed, before)
        self.assertEqual(plans.sources(proposed, ACTIVE)['card_guids'], ['501'])

    def test_share_is_a_detached_read_only_snapshot_surviving_rename_and_delete(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        returned = plans.save(proposed, 1, {'card:1': '501'}, '原方案')
        returned['plan']['slots'].clear()
        shared = plans.share(proposed, 1)
        expected = copy.deepcopy(shared)
        shared['plan']['slots'].clear()
        plans.rename(proposed, 1, '已改名')
        plans.delete(proposed, 1)
        self.assertEqual(plans.info(proposed.travel)['shared_snapshot'], expected)
        self.assertTrue(expected['read_only'])
        self.assert_rejected(proposed, plans.load, expected)
        plans.validate_plans(plans.info(proposed.travel))

    def test_apply_dispatches_existing_signatures_and_rejects_extra_or_missing_arguments(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        result = plans.apply(proposed, 'save', {'plan_slot': 1, 'slots': None, 'name': None})
        self.assertEqual(result['operation'], 'save')
        self.assertEqual(result['plan']['slots']['card:1']['guid'], '501')
        plans.apply(proposed, 'load', {'plan_slot': 1})
        plans.apply(proposed, 'rename', {'plan_slot': 1, 'name': '统一入口'})
        self.assertEqual(plans.apply(proposed, 'share', {'plan_slot': 1})['plan']['name'], '统一入口')
        plans.apply(proposed, 'delete', {'plan_slot': 1})
        self.assertEqual(plans.info(proposed.travel)['entries'], {})
        for operation, req in (('unknown', {'plan_slot': 1}), ('load', {}),
                               ('rename', {'plan_slot': 1}), ('share', {'plan_slot': 1, 'slots': {}}),
                               ('delete', {'plan_slot': 1, 'name': '多余'}), ('save', [])):
            self.assert_rejected(proposed, plans.apply, operation, req)

    def test_panel_lists_three_plans_real_candidate_slots_invalid_and_independent_share(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        removed = self.card(proposed, 2, 502)
        self.yufu(proposed, 'active', 601)
        equipped = self.yufu(proposed, 'common', 602)
        proposed.items.remove(equipped)
        proposed.equipped.append(replace(equipped, container=8, position=0))
        excluded = self.card(proposed, 3, 503)
        proposed.items[-1] = replace(excluded, container=3)
        plans.save(proposed, 1, {'card:1': '501', 'card:2': '502'})
        plans.load(proposed, 1)
        plans.share(proposed, 1)
        proposed.items.remove(removed)
        before = copy.deepcopy(proposed)
        panel = plans.panel_snapshot(proposed)
        self.assertEqual(set(panel['entries']), {'1', '2', '3'})
        self.assertEqual(panel['selected'], 1)
        self.assertTrue(panel['entries']['1']['selected'])
        self.assertEqual(panel['equipment_slots'], list(plans.SLOTS))
        self.assertFalse(panel['entries']['1']['load_enabled'])
        self.assertEqual(panel['entries']['1']['invalid'][0]['reason'], 'missing')
        self.assertFalse(panel['entries']['2']['saved'])
        self.assertFalse(panel['entries']['2']['load_enabled'])
        available = {r['item_guid']: r for r in panel['available_items']}
        self.assertEqual(set(available), {'501', '601', '602'})
        self.assertEqual(available['501']['slots'], ['card:1'])
        self.assertEqual(available['602']['slots'], ['common:1', 'common:2', 'common:3'])
        self.assertEqual(available['602']['storage'], 'equipped')
        self.assertTrue(all(r['selectable'] for r in available.values()))
        self.assertNotIn('rating', panel)
        json.dumps(panel, ensure_ascii=False)
        self.assertEqual(proposed, before)
        panel['shared_snapshot']['plan']['slots'].clear()
        panel['entries']['1']['slots'].clear()
        self.assertEqual(proposed, before)

    def test_panel_does_not_initialize_local_and_marks_pending_guid_unsavable(self):
        proposed = self.draft()
        proposed.travel = {}
        before = copy.deepcopy(proposed)
        self.assertEqual(plans.panel_snapshot(proposed)['available_items'], [])
        self.assertEqual(proposed, before)
        state.ensure_local(proposed.travel)
        self.card(proposed, 1, 501)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        smelter.smelt(proposed, dict(bag_type=2, bag_pos=0, forge_type=1, target_attr=0))
        before = copy.deepcopy(proposed)
        panel = plans.panel_snapshot(proposed)
        self.assertFalse(panel['available_items'][0]['selectable'])
        self.assertEqual(panel['entries']['1']['pending_guids'], ['501'])
        self.assertFalse(panel['entries']['1']['load_enabled'])
        self.assertEqual(proposed, before)

    def test_mutations_preserve_wallet_items_equipped_imprints_final_rewards_and_history(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        local = state.local_progress(proposed.travel)
        local['final'] = {'sentinel': 'untouched'}
        local['camps'] = {'sentinel': 'untouched'}
        local['season'] = {'observed': {'highest_zhanli': 321}}
        before = copy.deepcopy(proposed)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        plans.load(proposed, 1)
        plans.rename(proposed, 1, '新名')
        plans.share(proposed, 1)
        plans.delete(proposed, 1)
        after = copy.deepcopy(proposed)
        del after.travel['yulingong']['local']['plans']
        self.assertEqual(after, before)

    def test_invalid_requests_and_persisted_shapes_are_rejected(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        for slot in (0, 4, -1, True, '1', 1.0, None):
            for operation, args in ((plans.save, (slot, {})), (plans.load, (slot,)),
                                    (plans.rename, (slot, '名称')), (plans.delete, (slot,)),
                                    (plans.share, (slot,))):
                self.assert_rejected(proposed, operation, *args)
        for operation in (plans.load, plans.delete, plans.share):
            self.assert_rejected(proposed, operation, 1)
        plans.save(proposed, 1, {'card:1': '501'})
        for name in ('', ' ', ' 前空白', '后空白 ', '换\n行', 'x' * 33, None, 1):
            self.assert_rejected(proposed, plans.rename, 1, name)
        good = json.loads(json.dumps(plans.info(proposed.travel)))
        plans.validate_plans(good)
        invalid = [None, [], {}, dict(good, extra=1), dict(good, selected=True),
                   dict(good, selected=2), dict(good, entries=[]),
                   dict(good, entries={'4': good['entries']['1']})]
        for changes in (dict(position=-1), dict(container=8), dict(storage='mail'),
                        dict(guid='0501'), dict(guid=True), dict(template_id=True),
                        dict(template_id=0), dict(extra=1)):
            value = copy.deepcopy(good)
            value['entries']['1']['slots']['card:1'].update(changes)
            invalid.append(value)
        duplicated = copy.deepcopy(good)
        duplicated['entries']['1']['slots']['card:2'] = copy.deepcopy(duplicated['entries']['1']['slots']['card:1'])
        invalid.append(duplicated)
        shared = plans.share(proposed, 1)
        invalid.append(dict(good, shared_snapshot=dict(shared, read_only=False)))
        for value in invalid:
            before = copy.deepcopy(value)
            with self.assertRaises(ValueError):
                plans.validate_plans(value)
            self.assertEqual(value, before)

    def test_resource_errors_propagate_without_changing_any_draft_field(self):
        proposed = self.draft()
        self.card(proposed, 1, 501)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        before = copy.deepcopy(proposed)
        with patch.object(gear, 'sources', side_effect=OSError('gear read')):
            with self.assertRaisesRegex(OSError, 'gear read'):
                plans.load(proposed, 1)
            with self.assertRaisesRegex(OSError, 'gear read'):
                plans.sources(proposed, ACTIVE)
        self.assertEqual(proposed, before)
        with patch.object(gear, 'catalog', side_effect=OSError('catalog read')):
            with self.assertRaisesRegex(OSError, 'catalog read'):
                plans.save(proposed, 2, {'card:1': '501'})
        self.assertEqual(proposed, before)


class YulingongRatingTests(unittest.TestCase):
    def profile(self):
        return dict(id=0, primary=[0] * 6, fight=[0] * 169, powers=[0] * 4,
                    _yulingong_local={'instance': 71},
                    _ratings={'zhanli': 987654321}, _rating_basis={'intentionally': 'unused'})

    def compose_plans(self, proposed, base):
        from native_growth_profile import apply_sources
        selected = plans.sources(proposed, ACTIVE)
        composed = apply_sources(base, selected['sources'])
        return gear.apply_multipliers(composed, selected['multipliers']), selected

    def test_real_automatic_profile_recomputes_after_native_swap_and_discard_outcomes(self):
        from native_inventory_discard import discard_rules
        from native_inventory_transfer import move_stack
        fixture = YulingongPlansTests()
        proposed = fixture.draft()
        best = fixture.card(proposed, 1, 501)
        alternate = fixture.card(proposed, 1, 502)
        fixture.kept_forge(proposed, best, 7)
        fixture.kept_forge(proposed, alternate, 1)
        base = self.profile()
        base['fight'][0] = base['powers'][0] = 1000
        base_before = copy.deepcopy(base)
        before = copy.deepcopy(proposed)
        original, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['selection'], 'automatic')
        self.assertEqual(selected['active_guids'], ['501'])
        self.assertGreater(plans.rating(original)['zhanli'], plans.rating(base)['zhanli'])
        self.assertEqual(proposed, before)

        inventory = {(i.container, i.position): i for i in proposed.items}
        swapped, operation = move_stack(inventory, (2, 0), (2, 1), 1, {}, None)
        self.assertEqual(operation, 'swap')
        proposed.items = list(swapped.values())
        before = copy.deepcopy(proposed)
        moved, selected = self.compose_plans(proposed, base)
        self.assertEqual(moved, original)
        self.assertEqual(selected['active_guids'], ['501'])
        self.assertEqual(proposed, before)

        self.assertTrue(discard_rules()[best.template_id])
        proposed.items = [i for i in proposed.items if i.guid != best.guid]
        before = copy.deepcopy(proposed)
        after_discard, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['selection'], 'automatic')
        self.assertEqual(selected['active_guids'], ['502'])
        self.assertEqual(selected['invalid'], [])
        self.assertLess(plans.rating(after_discard)['zhanli'], plans.rating(original)['zhanli'])
        self.assertGreater(plans.rating(after_discard)['zhanli'], plans.rating(base)['zhanli'])
        self.assertEqual(proposed, before)

        self.assertTrue(discard_rules()[alternate.template_id])
        proposed.items.clear()
        before = copy.deepcopy(proposed)
        empty, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['sources'], [])
        self.assertEqual(selected['active_guids'], [])
        self.assertEqual(empty['primary'], base['primary'])
        self.assertEqual(empty['fight'], base['fight'])
        self.assertEqual(plans.rating(empty), plans.rating(base))
        self.assertEqual(proposed, before)
        self.assertEqual(base, base_before)

    def test_selected_profile_recomposes_after_move_and_loss_with_world_panel_and_saved_share(self):
        from native_inventory_transfer import move_stack
        fixture = YulingongPlansTests()
        proposed = fixture.draft()
        alternate = fixture.card(proposed, 1, 501)
        chosen = fixture.card(proposed, 1, 502)
        fixture.card(proposed, 2, 503)
        fixture.kept_forge(proposed, alternate, 7)
        fixture.kept_forge(proposed, chosen, 1)
        plans.save(proposed, 1, {'card:1': '502', 'card:2': '503'})
        plans.load(proposed, 1)
        shared = plans.share(proposed, 1)
        base = self.profile()
        base['fight'][0] = base['powers'][0] = 1000
        original, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['active_guids'], ['502', '503'])
        inventory = {(i.container, i.position): i for i in proposed.items}
        moved, operation = move_stack(inventory, (2, 1), (2, 9), 1, {}, None)
        self.assertEqual(operation, 'move')
        proposed.items = list(moved.values())
        before = copy.deepcopy(proposed)
        composed, _ = self.compose_plans(proposed, base)
        self.assertEqual(composed, original)
        self.assertEqual(plans.panel_snapshot(proposed, composed)['entries']['1']['moved_slots'], ['card:1'])
        fixture.assert_rejected(proposed, plans.load, 1)
        self.assertEqual(proposed, before)

        proposed.items = [i for i in proposed.items if i.guid != chosen.guid]
        proposed.travel = json.loads(json.dumps(proposed.travel))
        plans.validate_plans(plans.info(proposed.travel))
        before = copy.deepcopy(proposed)
        remaining, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['selection'], 1)
        self.assertEqual(selected['active_guids'], ['503'])
        self.assertEqual([(r['guid'], r['reason']) for r in selected['invalid']], [('502', 'missing')])
        self.assertLess(plans.rating(remaining)['zhanli'], plans.rating(original)['zhanli'])
        world = copy.deepcopy(base)
        del world['_yulingong_local']
        world_before = copy.deepcopy(world)
        panel = plans.panel_snapshot(proposed, world)
        self.assertEqual(panel['rating'], plans.rating(world))
        self.assertEqual((panel['rating']['scope'], panel['rating']['instance']), ('world', None))
        self.assertEqual(panel['selected'], 1)
        self.assertFalse(panel['entries']['1']['load_enabled'])
        self.assertEqual(panel['entries']['1']['invalid'], selected['invalid'])
        self.assertEqual(panel['shared_snapshot'], shared)
        self.assertEqual(plans.panel_snapshot(proposed, remaining)['rating']['scope'], 'yulingong')
        self.assertGreater(plans.rating(remaining)['zhanli'], panel['rating']['zhanli'])
        json.dumps(panel, ensure_ascii=False)
        self.assertEqual(world, world_before)
        self.assertEqual(proposed, before)

        proposed.items = [i for i in proposed.items if i.guid != 503]
        before = copy.deepcopy(proposed)
        empty, selected = self.compose_plans(proposed, base)
        self.assertEqual(selected['selection'], 1)
        self.assertEqual(selected['active_guids'], [])
        self.assertEqual(len(selected['invalid']), 2)
        self.assertEqual(plans.rating(empty), plans.rating(base))
        self.assertEqual(plans.automatic_slots(proposed), {'card:1': '501'})
        self.assertEqual(proposed, before)

    def test_invalid_plan_world_panel_propagates_bad_profile_and_resource_errors_without_mutation(self):
        fixture = YulingongPlansTests()
        proposed = fixture.draft()
        fixture.card(proposed, 1, 501)
        plans.save(proposed, 1, {'card:1': '501'})
        plans.load(proposed, 1)
        proposed.items.clear()
        world = self.profile()
        del world['_yulingong_local']
        before = copy.deepcopy(proposed), copy.deepcopy(world)
        self.assertEqual(plans.panel_snapshot(proposed, world)['entries']['1']['invalid'][0]['reason'], 'missing')
        bad = copy.deepcopy(world)
        bad['_yulingong_local'] = {'instance': 0}
        with self.assertRaisesRegex(ValueError, 'marker'):
            plans.panel_snapshot(proposed, bad)
        bad = copy.deepcopy(world)
        bad['fight'][37] = 2**31 - 1
        with self.assertRaisesRegex(ValueError, 'int32'):
            plans.panel_snapshot(proposed, bad)
        bad = copy.deepcopy(world)
        del bad['primary']
        with self.assertRaises(KeyError):
            plans.panel_snapshot(proposed, bad)
        with patch.object(gear, 'catalog', side_effect=OSError('gear catalog read')):
            with self.assertRaisesRegex(OSError, 'gear catalog read'):
                plans.panel_snapshot(proposed, world)
        plans._rating_fields.cache_clear()
        try:
            with patch.object(Path, 'read_text', side_effect=OSError('zhanli catalog read')):
                with self.assertRaisesRegex(OSError, 'zhanli catalog read'):
                    plans.panel_snapshot(proposed, world)
        finally:
            plans._rating_fields.cache_clear()
        self.assertEqual((proposed, world), before)

    def test_original_table_fields_units_and_floor_once(self):
        profile = self.profile()
        profile['primary'][0] = 999  # 原表 LiDao 系数为0。
        profile['fight'][0] = 1000
        profile['fight'][7] = 100
        profile['fight'][8] = 200
        profile['fight'][2] = 100
        profile['fight'][3] = 200
        profile['fight'][37] = 50
        profile['fight'][39] = 50
        before = copy.deepcopy(profile)
        result = plans.rating(profile)
        self.assertEqual(result['zhanli'], 100 + 20 + 40 + 25 + 50 + 200 + 300)
        self.assertEqual(result['policy'], plans.RATING_POLICY)
        self.assertEqual(result['basis'], 'composed-primary-fight')
        self.assertEqual((result['scope'], result['instance']), ('yulingong', 71))
        self.assertTrue(result['local_rules'])
        self.assertEqual(profile, before)
        profile = self.profile()
        profile['fight'][0], profile['fight'][7] = 6, 3
        self.assertEqual(plans.rating(profile)['zhanli'], 1)  # 0.6+0.6最后统一取整。

    def test_every_retained_coefficient_matches_actual_definition_and_native_units(self):
        from additional_attributes import definitions
        from native_attribute_units import wire_precision
        data = json.loads((Path(__file__).resolve().parent / 'zhanli_catalog.json')
                          .read_text(encoding='utf-8'))
        rows = data['rows']
        self.assertEqual(len(rows), 24)
        for row in rows:
            profile = self.profile()
            if row['tag'] == 'mPrimeAttrTransCfg':
                profile['primary'][0] = 1000
                unit = Decimal(1)
            else:
                name = plans._RATING_ATTRS[row['attr']['szAttrName']]
                definition = definitions()['E_RES_ATTR_' + name]
                index = int(definition['Id']) - 1
                profile['fight'][index] = 1000
                unit = wire_precision(index, definition['m_fPrecision'])
            expected = int((Decimal(1000) * unit * Decimal(row['attr']['fRatio']))
                           .to_integral_value(rounding=ROUND_FLOOR))
            with self.subTest(name=row['attr']['szAttrName']):
                self.assertEqual(plans.rating(profile)['zhanli'], expected)

    def test_deployment_catalog_exactly_retains_24_original_rows_and_source_sha(self):
        root = Path(__file__).resolve().parents[2]
        data = json.loads((root / 'static/yulingong/zhanli_catalog.json').read_text(encoding='utf-8'))
        original = root / data['source']['path']
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), data['source']['sha256'])
        rows = next(t['rows'] for t in json.loads(original.read_text(encoding='utf-8'))
                    if t['table_class'] == data['source']['table_class'])
        self.assertEqual(len(rows), 24)
        self.assertEqual(data['rows'], rows)
        self.assertEqual(data['policy']['id'], plans.RATING_POLICY)

    def test_world_and_yulingong_use_same_real_attribute_formula_and_panel_score(self):
        proposed = YulingongPlansTests().draft()
        profile = self.profile()
        profile['fight'][0], profile['fight'][7] = 1000, 200
        ylg = plans.rating(profile)
        self.assertEqual(plans.panel_snapshot(proposed, profile)['rating'], ylg)
        del profile['_yulingong_local']
        before = copy.deepcopy(profile), copy.deepcopy(proposed)
        world = plans.rating(profile)
        self.assertEqual(world['zhanli'], ylg['zhanli'])
        self.assertEqual(world['policy'], ylg['policy'])
        self.assertEqual((world['scope'], world['instance']), ('world', None))
        self.assertEqual(plans.panel_snapshot(proposed, profile)['rating'], world)
        self.assertEqual((profile, proposed), before)
        self.assertGreater(world['zhanli'], 0)

    def test_runtime_rating_reads_only_deployed_catalog_not_tmp(self):
        original = Path.read_text
        paths = []
        def deployed_only(path, *args, **kwargs):
            paths.append(path.as_posix())
            if 'tmp' in path.parts:
                raise AssertionError('runtime attempted tmp read')
            return original(path, *args, **kwargs)
        plans._rating_fields.cache_clear()
        try:
            with patch.object(Path, 'read_text', new=deployed_only):
                self.assertEqual(plans.rating(self.profile())['zhanli'], 0)
            self.assertTrue(any(p.endswith('/static/yulingong/zhanli_catalog.json') for p in paths))
            self.assertFalse(any(p.endswith('/tmp/yulingong_tables.json') for p in paths))
        finally:
            plans._rating_fields.cache_clear()

    def test_global_rating_caches_and_published_fight_rating_slots_are_not_inputs(self):
        profile = self.profile()
        profile['fight'][0] = 1000
        expected = plans.rating(profile)
        profile['_ratings'] = {'zhanli': -123}
        profile['_rating_basis'] = None
        profile['fight'][99] = 1234567
        profile['fight'][100] = 7654321
        self.assertEqual(plans.rating(profile), expected)
        self.assertEqual(expected['zhanli'], 100)

    def test_real_apply_sources_changes_local_rating_even_when_global_rating_stays_stale(self):
        from native_growth_profile import apply_sources
        proposed = YulingongPlansTests().draft()
        YulingongPlansTests().yufu(proposed, 'active', 601)
        YulingongPlansTests().yufu(proposed, 'common', 602)
        plans.save(proposed, 1, {'active:1': '601', 'common:1': '602'})
        plans.load(proposed, 1)
        selected = plans.sources(proposed, ACTIVE)
        base = self.profile()
        base['fight'][0] = base['powers'][0] = 1000
        def zero_derived(profile, primary):
            self.assertFalse(any(primary))
            return [0] * 169
        with patch('native_growth_profile.derived', side_effect=zero_derived):
            composed = apply_sources(base, selected['sources'])
        composed = gear.apply_multipliers(composed, selected['multipliers'])
        self.assertEqual(composed['_ratings'], base['_ratings'])
        self.assertGreater(plans.rating(composed)['zhanli'], plans.rating(base)['zhanli'])
        self.assertEqual(composed['_ratings']['zhanli'], 987654321)
        self.assertNotIn('zhanli', state.local_progress(proposed.travel))
        self.assertNotIn('season', state.local_progress(proposed.travel))

    def test_context_integer_dimensions_overflow_and_negative_total_boundaries(self):
        for marker in (None, {}, {'instance': 0}, {'instance': True}, {'instance': '71'}):
            profile = self.profile()
            profile['_yulingong_local'] = marker
            with self.assertRaises(ValueError):
                plans.rating(profile)
        for key, values in (('primary', []), ('fight', []), ('fight', [0] * 168 + [True]),
                            ('primary', [0] * 5 + [1.0])):
            profile = self.profile()
            profile[key] = values
            with self.assertRaises(ValueError):
                plans.rating(profile)
        profile = self.profile()
        profile['fight'][37] = 2**31 - 1
        with self.assertRaisesRegex(ValueError, 'int32'):
            plans.rating(profile)
        profile = self.profile()
        profile['fight'][0] = -10
        self.assertEqual(plans.rating(profile)['zhanli'], 0)
        plans._rating_fields.cache_clear()
        try:
            with patch.object(Path, 'read_text', side_effect=OSError('rating table read')):
                with self.assertRaisesRegex(OSError, 'rating table read'):
                    plans.rating(self.profile())
        finally:
            plans._rating_fields.cache_clear()


if __name__ == '__main__':
    unittest.main()
