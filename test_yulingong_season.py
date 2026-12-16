"""本地赛季纯业务测试：内存草稿、真实NormalItem，不起Coordinator/存档。"""
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from native_items import NormalItem, item_wire
import yulingong_season as season


NOW = 1795824000


def draft(*, items=(), slots=8):
    return SimpleNamespace(
        travel={'pending': None, 'instance': None, 'yulingong': {
            'stamina': 123, 'stamina_at': NOW, 'cleared_nodes': [101, 201],
            'forge_total_score': 321, 'local': {
                'nodes': {}, 'camps': {}, 'forge': {'pending': {'guid': 999}, 'items': {}, 'roll': 1},
                'receipts': {}, 'season': season.initial(), 'cycles': {}}}},
        wallets={'bound_silver': 23, 'native_money_27': 45, 'points': 67},
        items=list(items), bag_slots=slots, next_guid=1000)


class SeasonTests(unittest.TestCase):
    def settled(self, level=10, zhanli=210000, **kwargs):
        state = draft(**kwargs)
        season.observe(state, level, zhanli)
        season.settle(state, now=NOW)
        return state

    def claim(self, state):
        return season.claim(state, now=NOW + 1, used_guids={item.guid for item in state.items})

    def inherit(self, state):
        return season.inherit(state, now=NOW + 1, used_guids={item.guid for item in state.items})

    def rejected(self, state, action):
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            action()
        self.assertEqual(state, before)

    def test_initial_is_detached_and_valid(self):
        first, second = season.initial(), season.initial()
        season.validate_season(first)
        self.assertEqual(first, {'id': 6, 'source_variant': 18, 'observed': None,
                                 'settled': None, 'claims': {}})
        first['claims']['x'] = 1
        self.assertEqual(second['claims'], {})

    def test_catalog_real_reward_and_item_literals(self):
        catalog = season.catalog()
        self.assertEqual((catalog['season_id'], catalog['source_variant']), (6, 18))
        self.assertEqual(set(catalog['rewards']),
                         {str(n) for n in (*range(9721, 9741), *range(9751, 9757))})
        self.assertEqual(set(catalog['items']), {'150261', '2491354', '1410003', '150242'})
        reward = catalog['rewards']['9730']
        self.assertEqual(reward['m_nItemIdArray'], [150261, 2491354])
        self.assertEqual(reward['m_nItemNumArray'], [80, 5])
        self.assertEqual(reward['m_nItemBindArray'], [1, 1])
        self.assertEqual(reward['m_nMoneyTypeArray'], [1])
        self.assertEqual(reward['m_nMoneyNumArray'], [200000000])
        self.assertEqual(catalog['items']['150261']['name'], '心法注解残篇·炼武')
        self.assertEqual(catalog['items']['2491354']['stack_limit'], 9999)

    def test_all_highest_levels_including_final_zero_slot(self):
        for level in range(12):
            with self.subTest(level=level):
                state = self.settled(level=level)
                frozen = state.travel['yulingong']['local']['season']['settled']
                self.assertEqual(frozen['reward_id'], 9720 + min(level, 10) if level else 0)
                season.validate_season(state.travel['yulingong']['local']['season'])

    def test_inheritance_threshold_boundaries_and_sentinel(self):
        cases = [(0, 0), (34999, 0), (35000, 9751), (69999, 9751),
                 (70000, 9752), (105000, 9753), (140000, 9754),
                 (175000, 9755), (209999, 9755), (210000, 9756),
                 (999999, 9756), (season.MAX_MONEY, 9756)]
        for score, expected in cases:
            with self.subTest(score=score):
                state = self.settled(zhanli=score)
                self.assertEqual(state.travel['yulingong']['local']['season']['settled'][
                    'inherit_reward_id'], expected)

    def test_settle_freezes_once_and_return_is_not_alias(self):
        state = draft()
        season.observe(state, 3, 35000)
        first = season.settle(state, now=NOW)
        season.observe(state, 11, 999999)
        second = season.settle(state, now=NOW + 86400)
        self.assertEqual(first, second)
        second['reward_id'] = 9730
        self.assertEqual(state.travel['yulingong']['local']['season']['settled']['reward_id'], 9723)
        self.assertEqual(self.claim(state)['reward_id'], 9723)
        self.assertEqual(self.inherit(state)['reward_id'], 9751)

    def test_settle_only_changes_season_snapshot(self):
        state = draft()
        season.observe(state, 3, 0)
        before = copy.deepcopy(state)
        season.settle(state, now=NOW)
        before.travel['yulingong']['local']['season'] = copy.deepcopy(
            state.travel['yulingong']['local']['season'])
        self.assertEqual(state, before)

    def test_invalid_observe_input_is_rejected_before_mutation(self):
        for name, bad in (('highest_level', -1), ('highest_level', 12),
                          ('highest_level', True), ('highest_zhanli', -1),
                          ('highest_level', 1.5), ('highest_zhanli', 1.5),
                          ('highest_zhanli', True), ('highest_zhanli', season.MAX_MONEY + 1)):
            with self.subTest(name=name, bad=bad):
                state = draft()
                kwargs = dict(highest_level=3, highest_zhanli=35000)
                kwargs[name] = bad
                self.rejected(state, lambda: season.observe(state, **kwargs))

    def test_observe_updates_each_maximum_independently_and_returns_detached(self):
        state = draft()
        with patch.object(season, 'catalog', side_effect=AssertionError('no catalog scan')):
            first = season.observe(state, 3, 70000)
            self.assertEqual(first, {'highest_level': 3, 'highest_zhanli': 70000})
            first['highest_level'] = 11
            second = season.observe(state, 5, 35000)
            self.assertEqual(second, {'highest_level': 5, 'highest_zhanli': 70000})
            third = season.observe(state, 1, 105000)
            self.assertEqual(third, {'highest_level': 5, 'highest_zhanli': 105000})
            self.assertEqual(season.observe(state, 0, 0), third)
        season.validate_season(state.travel['yulingong']['local']['season'])

    def test_observe_only_changes_observed_and_does_not_settle(self):
        state = draft()
        before = copy.deepcopy(state)
        observed = season.observe(state, 0, 0)
        before.travel['yulingong']['local']['season']['observed'] = observed
        self.assertEqual(state, before)

    def test_observe_accepts_integer_bounds(self):
        state = draft()
        season.observe(state, 11, season.MAX_MONEY)
        season.validate_season(state.travel['yulingong']['local']['season'])
        frozen = season.settle(state, now=NOW)
        self.assertEqual((frozen['highest_level'], frozen['highest_zhanli']),
                         (11, season.MAX_MONEY))

    def test_settle_requires_host_observation_and_ignores_unrelated_state(self):
        state = draft()
        state.travel['yulingong'].update(highest_level=11, highest_zhanli=999999)
        self.rejected(state, lambda: season.settle(state, now=NOW))

    def test_settle_does_not_accept_external_qualification_arguments(self):
        state = draft()
        season.observe(state, 1, 0)
        before = copy.deepcopy(state)
        with self.assertRaises(TypeError):
            season.settle(state, highest_level=11, highest_zhanli=999999, now=NOW)
        self.assertEqual(state, before)

    def test_invalid_settlement_time_is_atomic(self):
        for now in (-1, True, 1.5, season.MAX_TIME + 1):
            with self.subTest(now=now):
                state = draft()
                season.observe(state, 3, 35000)
                self.rejected(state, lambda: season.settle(state, now=now))

    def test_observation_schema_rejects_invalid_persistence(self):
        for bad in ({}, [], {'highest_level': 1},
                    {'highest_level': 1, 'highest_zhanli': 0, 'extra': 0},
                    {'highest_level': True, 'highest_zhanli': 0},
                    {'highest_level': 12, 'highest_zhanli': 0},
                    {'highest_level': 1, 'highest_zhanli': -1},
                    {'highest_level': 1, 'highest_zhanli': True}):
            with self.subTest(bad=bad):
                value = season.initial()
                value['observed'] = bad
                with self.assertRaises(ValueError):
                    season.validate_season(value)

    def test_missing_observed_requires_explicit_host_migration(self):
        value = season.initial()
        del value['observed']
        with self.assertRaises(ValueError):
            season.validate_season(value)
        value['observed'] = None
        season.validate_season(value)

    def test_migrated_frozen_claims_survive_unknown_observation(self):
        state = self.settled(level=3, zhanli=35000)
        self.claim(state)
        value = state.travel['yulingong']['local']['season']
        value['observed'] = None
        before = copy.deepcopy(value)
        season.validate_season(value)
        self.assertEqual(season.settle(state, now=NOW + 2), before['settled'])
        self.assertEqual(value, before)
        self.assertEqual(self.inherit(state)['reward_id'], 9751)

    def test_claim_requires_explicit_settlement(self):
        state = draft()
        self.rejected(state, lambda: self.claim(state))
        self.rejected(state, lambda: self.inherit(state))

    def test_currency_one_credits_existing_bound_silver_wallet(self):
        state = self.settled(level=1)
        result = self.claim(state)
        self.assertEqual(result['credits'], {'bound_silver': 20000000})
        self.assertEqual(state.wallets['bound_silver'], 20000023)
        self.assertNotIn('native_money_1', state.wallets)
        self.assertEqual(state.items, [])

    def test_real_bound_items_and_wire_encoding(self):
        state = self.settled(level=10)
        result = self.claim(state)
        self.assertEqual([(i.template_id, i.count, i.flags, i.position) for i in state.items],
                         [(150261, 80, 1, 0), (2491354, 5, 1, 1)])
        self.assertTrue(all(type(i) is NormalItem and item_wire(i) for i in state.items))
        self.assertEqual(result['items'], [dict(template_id=150261, count=80, bound=True),
                                          dict(template_id=2491354, count=5, bound=True)])
        self.assertEqual(state.next_guid, 1002)
        self.assertEqual(state.wallets['points'], 67)
        self.assertEqual(state.travel['yulingong']['cleared_nodes'], [101, 201])
        self.assertEqual(state.travel['yulingong']['local']['forge']['pending'], {'guid': 999})

    def test_actual_reward_grants_every_eligible_normal_tier(self):
        for level in range(1, 11):
            with self.subTest(level=level):
                state = self.settled(level=level)
                result = self.claim(state)
                row = season.catalog()['rewards'][str(9720 + level)]
                self.assertEqual([(i.template_id, i.count) for i in state.items],
                                 list(zip(row['m_nItemIdArray'], row['m_nItemNumArray'])))
                self.assertEqual(result['credits']['bound_silver'], row['m_nMoneyNumArray'][0])

    def test_inheritance_credits_both_real_wallets(self):
        state = self.settled()
        result = self.inherit(state)
        self.assertEqual(result['credits'], {'native_money_26': 60000, 'native_money_27': 7500})
        self.assertEqual(state.wallets['native_money_26'], 60000)
        self.assertEqual(state.wallets['native_money_27'], 7545)

    def test_claims_are_separate_permanent_and_once_in_either_order(self):
        for order in ((self.claim, self.inherit), (self.inherit, self.claim)):
            with self.subTest(order=order[0].__name__):
                state = self.settled()
                order[0](state)
                order[1](state)
                value = state.travel['yulingong']['local']['season']
                self.assertEqual(set(value['claims']), {'claim', 'inherit'})
                season.validate_season(value)
                state.travel['yulingong']['local']['receipts'].clear()
                self.rejected(state, lambda: self.claim(state))
                self.rejected(state, lambda: self.inherit(state))

    def test_ineligible_claim_does_not_create_false_success(self):
        state = self.settled(level=0, zhanli=34999)
        self.rejected(state, lambda: self.claim(state))
        self.rejected(state, lambda: self.inherit(state))

    def test_claim_time_cannot_precede_settlement(self):
        state = self.settled()
        self.rejected(state, lambda: season.claim(state, now=NOW - 1, used_guids=set()))

    def test_matching_stacks_fill_then_split_at_catalog_limit(self):
        state = self.settled(level=5, items=[NormalItem(150261, 1, 9980, 0, flags=1)])
        self.claim(state)
        self.assertEqual([(i.count, i.position) for i in state.items], [(9999, 0), (1, 1)])

    def test_unbound_or_extended_stacks_do_not_absorb_bound_reward(self):
        for item in (NormalItem(150261, 1, 1, 0),
                     NormalItem(150261, 1, 1, 0, flags=1, use_count=1),
                     NormalItem(150261, 1, 1, 0, flags=1, expire_time=NOW + 100)):
            with self.subTest(item=item):
                state = self.settled(level=3, items=[item])
                self.claim(state)
                self.assertEqual(state.items[0], item)
                self.assertEqual(state.items[1], NormalItem(150261, 1000, 10, 1, flags=1))

    def test_full_bag_can_receive_into_existing_compatible_stack(self):
        state = self.settled(level=3, slots=1, items=[NormalItem(150261, 1, 2, 0, flags=1)])
        self.claim(state)
        self.assertEqual(state.items, [NormalItem(150261, 1, 12, 0, flags=1)])
        self.assertEqual(state.next_guid, 1000)

    def test_full_bag_does_not_credit_money_or_mark_claimed(self):
        state = self.settled(level=3, slots=1, items=[NormalItem(150261, 1, 9999, 0, flags=1)])
        self.rejected(state, lambda: self.claim(state))

    def test_second_item_failure_rolls_back_first_item_plan(self):
        state = self.settled(level=10, slots=1)
        self.rejected(state, lambda: self.claim(state))
        state.bag_slots = 2
        self.claim(state)
        self.assertEqual(len(state.items), 2)

    def test_existing_stack_change_is_not_published_on_later_failure(self):
        state = self.settled(level=10, slots=1,
                             items=[NormalItem(150261, 1, 1, 0, flags=1)])
        self.rejected(state, lambda: self.claim(state))

    def test_external_guid_domain_is_reserved_without_mutating_input(self):
        state = self.settled(level=10)
        reserved = {1000, 1002, 5000}
        season.claim(state, now=NOW + 1, used_guids=reserved)
        self.assertEqual([i.guid for i in state.items], [1001, 1003])
        self.assertEqual(reserved, {1000, 1002, 5000})

    def test_guid_exhaustion_keeps_draft_unchanged(self):
        state = self.settled(level=10)
        state.next_guid = 2**64 - 2
        self.rejected(state, lambda: self.claim(state))

    def test_currency_overflow_keeps_items_and_claim_unchanged(self):
        state = self.settled()
        state.wallets['bound_silver'] = season.MAX_MONEY
        self.rejected(state, lambda: self.claim(state))

    def test_second_inheritance_currency_overflow_is_atomic(self):
        state = self.settled()
        state.wallets['native_money_27'] = season.MAX_MONEY
        self.rejected(state, lambda: self.inherit(state))

    def test_catalog_oserror_propagates_without_marking_success(self):
        state = self.settled()
        before = copy.deepcopy(state)
        with patch.object(season, 'catalog', side_effect=OSError('offline catalog unavailable')):
            with self.assertRaises(OSError):
                self.claim(state)
        self.assertEqual(state, before)

    def test_validate_rejects_forged_or_inconsistent_persistence(self):
        good = self.settled().travel['yulingong']['local']['season']
        mutations = [lambda v: v.update(id=True), lambda v: v.update(source_variant=19),
                     lambda v: v.update(extra=0), lambda v: v['settled'].update(reward_id=9721),
                     lambda v: v['settled'].update(highest_level=True),
                     lambda v: v['claims'].update(claim={'at': NOW, 'reward_id': 9721}),
                     lambda v: v['claims'].update(inherit={'at': NOW - 1, 'reward_id': 9756}),
                     lambda v: v['claims'].update(other={'at': NOW, 'reward_id': 9756})]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                value = copy.deepcopy(good)
                mutate(value)
                with self.assertRaises(ValueError):
                    season.validate_season(value)


class SeasonPanelTests(unittest.TestCase):
    def test_unknown_observation_is_nullable_disabled_and_read_only(self):
        states = [draft(), SimpleNamespace(travel={}),
                  SimpleNamespace(travel={'yulingong': {}}),
                  SimpleNamespace(travel={'yulingong': {'local': {}}})]
        for state in states:
            with self.subTest(state=state):
                before = copy.deepcopy(state)
                with patch.object(season, 'catalog', side_effect=AssertionError('no catalog scan')):
                    panel = season.panel_snapshot(state)
                self.assertIsNone(panel['observed'])
                self.assertIsNone(panel['highest_level'])
                self.assertIsNone(panel['highest_zhanli'])
                self.assertEqual(panel['qualification_source'], 'unavailable')
                for action in ('settle', 'claim', 'inherit'):
                    self.assertFalse(panel[action + '_enabled'])
                self.assertIsNone(panel['claim']['reward_id'])
                self.assertIsNone(panel['inherit']['reward_id'])
                self.assertFalse(panel['settled'])
                self.assertTrue(panel['settle_reason'])
                self.assertEqual(state, before)

    def test_first_real_zero_observation_enables_settlement(self):
        state = draft()
        season.observe(state, 0, 0)
        panel = season.panel_snapshot(state)
        self.assertEqual((panel['highest_level'], panel['highest_zhanli']), (0, 0))
        self.assertEqual(panel['observed'], {'highest_level': 0, 'highest_zhanli': 0})
        self.assertEqual(panel['qualification_source'], 'observed')
        self.assertTrue(panel['settle_enabled'])
        for kind in ('claim', 'inherit'):
            self.assertFalse(panel[kind + '_enabled'])
            self.assertFalse(panel[kind]['eligible'])
            self.assertEqual(panel[kind]['reward_id'], 0)
            self.assertEqual(panel[kind]['items'], [])
            self.assertEqual(panel[kind]['currencies'], [])

    def test_observed_preview_has_literal_rewards_and_requires_settle(self):
        state = draft()
        season.observe(state, 10, 210000)
        before = copy.deepcopy(state)
        panel = season.panel_snapshot(state)
        self.assertEqual((panel['season_id'], panel['source_variant']), (6, 18))
        self.assertTrue(panel['local_rules'])
        self.assertEqual(panel['observation_scope'], 'local_yulingong_since_tracking')
        self.assertEqual(panel['enabled_scope'], 'eligibility')
        self.assertTrue(panel['settle_enabled'])
        self.assertFalse(panel['claim_enabled'])
        self.assertFalse(panel['inherit_enabled'])
        self.assertEqual(panel['claim'], {
            'eligible': True, 'claimed': False, 'claimed_at': None, 'reward_id': 9730,
            'items': [
                {'template_id': 150261, 'name': '心法注解残篇·炼武', 'count': 80, 'bound': True},
                {'template_id': 2491354, 'name': '金色琅纹补给礼', 'count': 5, 'bound': True}],
            'currencies': [{'money_type': 1, 'wallet': 'bound_silver', 'amount': 200000000}],
            'reason': '请先主动结算，冻结奖励资格'})
        self.assertEqual(panel['inherit']['reward_id'], 9756)
        self.assertEqual(panel['inherit']['items'], [])
        self.assertEqual(panel['inherit']['currencies'], [
            {'money_type': 26, 'wallet': 'native_money_26', 'amount': 60000},
            {'money_type': 27, 'wallet': 'native_money_27', 'amount': 7500}])
        self.assertEqual(state, before)
        self.assertEqual(json.loads(json.dumps(panel, ensure_ascii=False)), panel)

    def test_settled_qualification_stays_frozen_after_higher_observation(self):
        state = draft()
        season.observe(state, 3, 35000)
        season.settle(state, now=NOW)
        season.observe(state, 11, 999999)
        panel = season.panel_snapshot(state)
        self.assertTrue(panel['settled'])
        self.assertEqual(panel['settled_at'], NOW)
        self.assertEqual(panel['qualification_source'], 'settled')
        self.assertEqual((panel['highest_level'], panel['highest_zhanli']), (3, 35000))
        self.assertEqual(panel['observed'], {'highest_level': 11, 'highest_zhanli': 999999})
        self.assertFalse(panel['settle_enabled'])
        self.assertTrue(panel['claim_enabled'])
        self.assertTrue(panel['inherit_enabled'])
        self.assertEqual((panel['claim']['reward_id'], panel['inherit']['reward_id']),
                         (9723, 9751))
        self.assertEqual(panel['claim']['reason'], '')

    def test_claim_and_inherit_disable_independently_after_real_grants(self):
        state = draft()
        season.observe(state, 10, 210000)
        season.settle(state, now=NOW)
        season.claim(state, now=NOW + 1, used_guids=set())
        panel = season.panel_snapshot(state)
        self.assertFalse(panel['claim_enabled'])
        self.assertTrue(panel['claim']['claimed'])
        self.assertEqual(panel['claim']['claimed_at'], NOW + 1)
        self.assertEqual(panel['claim']['reward_id'], 9730)
        self.assertTrue(panel['inherit_enabled'])
        season.inherit(state, now=NOW + 2, used_guids={i.guid for i in state.items})
        panel = season.panel_snapshot(state)
        self.assertFalse(panel['inherit_enabled'])
        self.assertTrue(panel['inherit']['claimed'])
        self.assertEqual(panel['inherit']['claimed_at'], NOW + 2)

    def test_frozen_ineligible_rewards_stay_disabled(self):
        state = draft()
        season.observe(state, 0, 34999)
        season.settle(state, now=NOW)
        season.observe(state, 11, 999999)
        panel = season.panel_snapshot(state)
        self.assertFalse(panel['settle_enabled'])
        for kind in ('claim', 'inherit'):
            self.assertFalse(panel[kind + '_enabled'])
            self.assertFalse(panel[kind]['eligible'])
            self.assertEqual(panel[kind]['reward_id'], 0)

    def test_result_mutation_does_not_change_state_or_cached_catalog(self):
        state = draft()
        season.observe(state, 10, 210000)
        before = copy.deepcopy(state)
        catalog_before = copy.deepcopy(season.catalog())
        panel = season.panel_snapshot(state)
        panel['observed']['highest_level'] = 0
        panel['claim']['items'][0]['count'] = 0
        panel['claim']['items'][0]['name'] = 'changed'
        panel['inherit']['currencies'][0]['amount'] = 0
        self.assertEqual(state, before)
        self.assertEqual(season.catalog(), catalog_before)

    def test_panel_does_not_promise_delivery_capacity(self):
        state = draft(slots=0)
        season.observe(state, 10, 210000)
        season.settle(state, now=NOW)
        panel = season.panel_snapshot(state)
        self.assertEqual(panel['enabled_scope'], 'eligibility')
        self.assertTrue(panel['claim_enabled'])
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '背包空间不足'):
            season.claim(state, now=NOW + 1, used_guids=set())
        self.assertEqual(state, before)
        self.assertFalse(season.panel_snapshot(state)['claim']['claimed'])


if __name__ == '__main__':
    unittest.main()
