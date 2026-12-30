"""供父席统一运行：49种原记录、时效投影与真实消费链拒绝边界。"""
from base64 import b64decode
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import gift_offline_title_effect_rules as target

BEIJING = timezone(timedelta(hours=8))


def stamp(year, month, day, hour=0, minute=0, second=0):
    return int(datetime(year, month, day, hour, minute, second, tzinfo=BEIJING).timestamp())


class TitleScope49(unittest.TestCase):
    def test_frozen_scope_original_rows_title_fields_and_fragments(self):
        data = target.resources()
        design = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase280_offline_policy_design_20261206/offline_rules_646_policy.json'
        original_scope = json.loads(design.read_text('utf8').removesuffix(chr(92) + 'n'))['items']
        scope = {k for k, v in original_scope.items()
                 if v['primary_mode'] in ('title_lifetime_and_gameplay', 'multi_effect_title')}
        self.assertEqual(set(data['items']), scope)
        self.assertEqual(len(scope), 49)
        self.assertEqual(Counter(e['scope']['primary_mode'] for e in data['items'].values()),
                         {'title_lifetime_and_gameplay': 47, 'multi_effect_title': 2})
        self.assertEqual(data['runtime_ready_source_ids'], [])
        for key, entry in data['items'].items():
            with self.subTest(source=key):
                self.assertEqual(entry['source_id'], int(key))
                self.assertEqual(len(entry['original_item233']), 233)
                self.assertEqual(len(entry['title']), 21)
                self.assertEqual(sha256(b64decode(entry['item_fragment_b64'])).hexdigest(), entry['item_evidence']['sha256'])
                self.assertEqual(sha256(b64decode(entry['title_fragment_b64'])).hexdigest(), entry['title_evidence']['row_sha256'])
                self.assertEqual(entry['original_item233']['OtherEffect'], entry['script'])
                self.assertEqual(entry['original_item233']['UseCondition'], entry['condition'])

    def test_all49_compile_to_lossless_plans_and_still_reject_incomplete_runtime(self):
        blocker_counts = Counter()
        for key, entry in target.resources()['items'].items():
            row, policy = entry['item_projection'], entry['policy']
            before = deepcopy((row, policy))
            with self.subTest(source=key):
                plan = target.source_plan(row, policy)
                self.assertFalse(plan['runtime_ready'])
                self.assertEqual(plan['original_row'], row)
                self.assertEqual(plan['source_policy'], policy)
                self.assertEqual(plan['definition'], entry['title'])
                self.assertEqual(plan['original_shared_GCD'], entry['original_shared_GCD'])
                self.assertEqual(plan['ordered_calls'], [dict(name='LuaActorGetTitle', arguments=[entry['title']['nTitle_id']])])
                skill = entry['title']['nSpell_id']
                self.assertEqual(plan['skill'], target.resources()['skills'][str(skill)]['compact'] if skill else None)
                blocker_counts.update(plan['blockers'])
                with self.assertRaisesRegex(ValueError, 'unrecovered_title_consumers:' + key + ':'):
                    target.compile_source(row, policy)
                self.assertEqual((row, policy), before)
        self.assertEqual(blocker_counts, {target.SHIP_CONSUMER: 43, target.LOGIN_CONSUMER: 6,
                                          target.TITLE_PREDICATE: 4})

    def test_original_predicate_zero_and_failure_notices_are_not_dropped(self):
        data = target.resources()
        expected = {'2491541': 993, '2491542': 994, '2491754': 1049, '2491755': 1050}
        actual = {}
        for key, entry in data['items'].items():
            plan = target.source_plan(entry['item_projection'], entry['policy'])
            if plan['predicates']:
                predicate, = plan['predicates']
                self.assertEqual(predicate, dict(name='LuaCanActorGetTitle', arguments=[expected[key], 0],
                                                failure_notice='该称号未过期，无法使用该道具'))
                actual[key] = predicate['arguments'][0]
        self.assertEqual(actual, expected)
        for field in ('condition', 'other_effect', 'careers', 'cooldown'):
            entry = data['items']['2491541']
            changed = deepcopy(entry['item_projection'])
            changed[field] = '' if field != 'careers' else [-1, 1]
            with self.assertRaisesRegex(ValueError, '原物品记录或用途条件变化'):
                target.source_plan(changed, entry['policy'])

    def test_calendar43_exact_beijing_monday_cross_year_and_no_timestamp_refresh(self):
        definitions = target.title_definitions()
        calendar_ids = [int(k) for k, v in definitions.items() if v['nExpireDateArray']]
        self.assertEqual(len(calendar_ids), 43)
        for acquired, cutoff in ((stamp(2026, 12, 6, 23, 59, 59), stamp(2026, 12, 7)),
                                 (stamp(2026, 12, 7), stamp(2026, 12, 14)),
                                 (stamp(2026, 12, 31), stamp(2027, 1, 4))):
            earned = {str(tid): acquired for tid in calendar_ids}
            saved = deepcopy(earned)
            for tid in calendar_ids:
                self.assertEqual(target.deadline(tid, acquired), cutoff)
            before = target.snapshot(earned, [], cutoff - 0.001)
            after = target.snapshot(earned, [], cutoff)
            self.assertEqual(set(before['active']), set(earned))
            self.assertEqual(before['next_deadline'], cutoff)
            self.assertFalse(after['active'])
            self.assertEqual(set(after['expired']), set(earned))
            self.assertFalse(after['owned_spell_references'])
            self.assertEqual(target.snapshot(earned, [], cutoff), after)
            self.assertEqual(earned, saved)

    def test_hours_7days_1day_and_two_structured_permanent_titles(self):
        acquired = stamp(2026, 12, 6)
        expected = {993: 7 * 86400, 994: 7 * 86400, 1049: 86400, 1050: 86400,
                    1031: None, 1032: None}
        for tid, duration in expected.items():
            earned = {str(tid): acquired}
            cutoff = None if duration is None else acquired + duration
            self.assertEqual(target.deadline(tid, acquired), cutoff)
            if cutoff is None:
                self.assertIn(str(tid), target.snapshot(earned, [], acquired + 1000 * 86400)['active'])
            else:
                self.assertIn(str(tid), target.snapshot(earned, [], cutoff - 0.001)['active'])
                self.assertIn(str(tid), target.snapshot(earned, [], cutoff)['expired'])

    def test_skill_refs_keep_all_original_operations_fractions_group_and_passive_type(self):
        acquired = stamp(2026, 12, 6)
        earned = {k: acquired for k in target.title_definitions()}
        view = target.snapshot(earned, [], acquired)
        refs = view['owned_spell_references']
        self.assertEqual({k: len(v['title_ids']) for k, v in refs.items()},
                         {'920029': 14, '920030': 14, '920031': 14, '920316': 1})
        expected = {'920029': (920031, 5, 2, '0.05'), '920030': (920031, 4, 2, '0.03'),
                    '920031': (920031, 3, 2, '0.02'), '920316': (920316, 1, 0, '0.10')}
        for key, (group, rank, passive_type, fraction) in expected.items():
            skill = refs[key]['original_skill']
            self.assertEqual(skill, target.resources()['skills'][key]['compact'])
            identity = skill['identity']
            self.assertEqual((identity['m_nLevelGroup'], identity['m_nLevel'], identity['m_ePassiveSpellType']),
                             (group, rank, passive_type))
            frame, = skill['functions']['OnLearnFunc']
            self.assertEqual(frame['conditions'], [])
            operations = frame['operations']
            self.assertIn(['ModifyProperty', ['CannonDmgToShipAdd', 'Add', fraction]], operations)
            if key != '920316':
                self.assertIn(['ModifyProperty', ['ShipDmgDec', 'Add', fraction]], operations)
            self.assertFalse(any('LearnSpell' in op[0] for op in operations))

    def test_reference_loss_and_last_expiry_deltas_do_not_choose_unproven_rank_behavior(self):
        acquired = stamp(2026, 12, 6)
        tid_a, tid_b = [int(k) for k, d in target.title_definitions().items() if d['nSpell_id'] == 920029][:2]
        before = target.snapshot({str(tid_a): acquired, str(tid_b): acquired}, [], acquired)
        after = target.snapshot({str(tid_b): acquired}, [], acquired)
        delta = target.transition(before, after)
        self.assertEqual(delta['removed_titles'], [tid_a])
        self.assertEqual(delta['added_spell_references']['920029']['title_ids'], [tid_b])
        expired = target.snapshot({str(tid_b): acquired}, [], stamp(2026, 12, 7))
        final = target.transition(after, expired)
        self.assertIn('920029', final['removed_spell_references'])
        self.assertFalse(final['added_spell_references'])

    def test_complete_attribute_plan_reuses_local_arithmetic_and_keeps_ship_fractions_unscaled(self):
        profile = dict(primary=[1349, 1001, 20, 0, 111, 17], _growth_composed=True)
        saved = deepcopy(profile)
        result = target.attribute_plan(profile, [920029, 920316])
        self.assertEqual(result['primary_add'], [87, 70, 21, 20, 25, 0])
        self.assertEqual({i: value for i, value in enumerate(result['fight_add']) if value != '0'},
                         {37: '20', 38: '20', 39: '15', 40: '15'})
        self.assertEqual(result['ship_operations'], [
            dict(skill_id=920029, command='ModifyProperty', arguments=['CannonDmgToShipAdd', 'Add', '0.05']),
            dict(skill_id=920029, command='ModifyProperty', arguments=['ShipDmgDec', 'Add', '0.05']),
            dict(skill_id=920316, command='ModifyProperty', arguments=['CannonDmgToShipAdd', 'Add', '0.10'])])
        self.assertFalse(result['runtime_ready'])
        self.assertFalse(result['affects_rating'])
        self.assertEqual(profile, saved)
        for skills in ([920029, 920030], [920031, 920031]):
            with self.assertRaisesRegex(ValueError, '同原技能组'):
                target.attribute_plan(profile, skills)
        for invalid in (dict(primary=profile['primary']), dict(profile, _title_primary={})):
            with self.assertRaisesRegex(ValueError, '新鲜完整养成底档'):
                target.attribute_plan(invalid, [920031])

    def test_all_four_skill_attribute_plans_keep_6th_dimension_and_not_affect_zhanli_rates(self):
        profile = dict(primary=[1000] * 6, _growth_composed=True)
        expected = {920029: ([50] * 5 + [0], {37: '20', 38: '20', 39: '15', 40: '15'}),
                    920030: ([40] * 5 + [0], {37: '20', 38: '20', 39: '10', 40: '10'}),
                    920031: ([30] * 5 + [0], {}), 920316: ([20] * 5 + [0], {})}
        for skill, (primary, rates) in expected.items():
            with self.subTest(skill=skill):
                result = target.attribute_plan(profile, [skill])
                self.assertEqual(result['primary_add'], primary)
                self.assertEqual({i: value for i, value in enumerate(result['fight_add']) if value != '0'}, rates)
                self.assertTrue(result['ship_operations'])

    def test_43_original_skill_sources_install_title_grants_with_career_and_pending_ship_effects(self):
        from gift_catalog import load_catalog
        catalog=load_catalog()
        scope=target.resources()['items']
        skill_sources={key:entry for key,entry in scope.items()if entry['title']['nSpell_id']}
        self.assertEqual(len(skill_sources),43)
        for key,entry in skill_sources.items():
            with self.subTest(source=key):
                rule=catalog['items'][key]
                self.assertEqual(rule['script'],entry['script'])
                self.assertEqual(rule['charm_unlock'],dict(title=entry['title']['nTitle_id']))
                self.assertEqual(rule['title_primary_skill'],entry['title']['nSpell_id'])
                self.assertEqual(rule['title_effects_pending'],[target.SHIP_CONSUMER])
                if entry['item_projection']['careers']!=[-1]:
                    self.assertEqual(rule['charm_careers'],entry['item_projection']['careers'])
                self.assertNotIn(key,catalog['unsupported'])

    def test_scope49_owned_skill_projection_chooses_highest_group_rank_and_keeps_ship_ops_pending(self):
        from career_profiles import load_profiles
        from native_growth_profile import compose_profile
        from types import SimpleNamespace
        from native_title_attributes import _primary_projection,project_primary
        definitions=target.title_definitions()
        high=next(tid for tid,row in definitions.items()if row['nSpell_id']==920029)
        low=next(tid for tid,row in definitions.items()if row['nSpell_id']==920031)
        state=SimpleNamespace(cultivation={},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},
                              equipped=[],achievements={},identity={},children=None,
                              travel={'instance':None,'location':None,'pending':None},story_opening={})
        profile=compose_profile(load_profiles(130)[0],state)
        refs={'920029':[int(high)],'920031':[int(low)]}
        result,groups,rate,delta,ship= _primary_projection(profile,refs)
        self.assertEqual(len(groups),1)
        self.assertEqual(groups['920031']['rank'],5)
        self.assertEqual(rate,'0.05')
        self.assertEqual(delta,[int(Decimal(profile['primary'][i])*Decimal('0.05'))for i in range(5)]+[0])
        self.assertEqual([row['skill_id']for row in ship],[920029,920029])
        projected=project_primary(profile,refs)
        self.assertEqual(projected['_title_ship_operations'],ship)
        self.assertEqual(result['primary_cache'][6:],profile['primary_cache'][6:])

    def test_login_candidates_preserve_assets_behavior_slots_and_expiry_without_publication(self):
        acquired = stamp(2026, 12, 6)
        ids = [993, 994, 1031, 1032, 1049, 1050]
        earned = {str(tid): acquired for tid in ids}
        before = target.snapshot(earned, [993, 0, 1049, 0, 0, 0, 0, 0], acquired)
        self.assertEqual(set(before['login_candidates']), set(earned))
        self.assertEqual(before['login_candidates']['993'],
                         dict(asset='AthleticServer_zls', behavior_id=20254023, selected_slots=[0]))
        self.assertEqual(before['login_candidates']['1049'],
                         dict(asset='logineffect_vfx_in_qlh', behavior_id=0, selected_slots=[2]))
        self.assertEqual(before['login_candidates']['994']['selected_slots'], [])
        after = target.snapshot(earned, [0] * 8, acquired)
        self.assertEqual(set(target.transition(before, after)['removed_login_candidates']), {'993', '1049'})
        week_later = target.snapshot(earned, ids + [0, 0], acquired + 7 * 86400)
        self.assertEqual(set(week_later['login_candidates']), {'1031', '1032'})

    def test_parent_lifecycle_hook_only_adds_four_exact_durations_and_preserves_prior_AND(self):
        import title_item_catalog
        import wardrobe_title
        original = deepcopy(title_item_catalog.resources())
        self.assertEqual({k: original['title_lifetimes'][k] for k in ('993', '994', '1049', '1050')},
                         {'993': 604800, '994': 604800, '1049': 86400, '1050': 86400})
        current = deepcopy(original)
        self.assertEqual(target.extend_lifecycles(current), original)
        for key in ('993', '994', '1049', '1050'):
            del original['title_lifetimes'][key]
        before = deepcopy(original)
        result = target.extend_lifecycles(original)
        self.assertIs(result, original)
        self.assertEqual(set(result['title_lifetimes']) - set(before['title_lifetimes']), {'993', '994', '1049', '1050'})
        self.assertEqual({k: result['title_lifetimes'][k] for k in ('993', '994', '1049', '1050')},
                         {'993': 604800, '994': 604800, '1049': 86400, '1050': 86400})
        self.assertNotIn('1031', result['title_lifetimes'])
        self.assertNotIn('1032', result['title_lifetimes'])
        for field in before.keys() - {'title_lifetimes'}:
            self.assertEqual(result[field], before[field], field)
        self.assertEqual(result['inactive_title_policy'], before['inactive_title_policy'])
        acquired = stamp(2026, 12, 6)
        state = SimpleNamespace(achievements=dict(titles={'993': acquired, '1031': acquired}))
        with patch.object(title_item_catalog, 'resources', return_value=result):
            self.assertEqual(wardrobe_title.expired(state, acquired + 604800), {(993, acquired)})
        conflict = deepcopy(before)
        conflict['actor_titles']['1050']['definition']['nExpireTime'] = 1
        saved = deepcopy(conflict)
        with self.assertRaisesRegex(ValueError, '21个原字段'):
            target.extend_lifecycles(conflict)
        self.assertEqual(conflict, saved)


if __name__ == '__main__':
    unittest.main()
