"""纯成长定向测试；不启动Coordinator，不打开Store/客户端，不写角色存档。"""
import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_growth as growth


ACTIVE = dict(id=71, phase='active', yulingong={})
CATALOG = CORE / 'static/yulingong/growth_catalog.json'


def state(balance=10000):
    return NS(travel={}, wallets={growth.CURRENCY: balance, 'other': 93},
              items=[], equipped=[])


def capped(balance=10000):
    proposed = state(balance)
    growth.add_exp(proposed, 2**31 - 1)
    return proposed


def activate_all(proposed):
    for tid in range(1, 49):
        growth.unlock_talent(proposed, tid)


class LocalGrowthCatalogTests(unittest.TestCase):
    def test_deployment_directory_is_only_current_growth_resources(self):
        data = json.loads(CATALOG.read_text(encoding='utf8'))
        self.assertEqual(data['schema'], 'yulingong-local-growth-catalog-v1')
        self.assertEqual(len(data['growth']), 100)
        self.assertEqual(len(data['talents']), 128)
        self.assertEqual(len(data['attributes']), 227)
        self.assertEqual([r['level'] for r in data['growth']], list(range(1, 101)))
        self.assertEqual(sum(r['talent_points'] for r in data['growth']), 83)
        self.assertEqual(data['growth'][0]['upgrade_exp'], 4000)
        self.assertEqual(data['growth'][1]['upgrade_exp'], 18000)
        self.assertEqual(data['growth'][-1]['upgrade_exp'], 0)
        self.assertEqual({r['category'] for r in data['talents']}, {1, 2, 3, 4})
        self.assertEqual({r['talent_id'] for r in data['talents']}, set(range(1, 49)))
        self.assertFalse({'gear', 'plans', 'yufu', 'forge_levels'} & data.keys())
        refs = {str(r['attr_id']) for r in data['growth'] + data['talents'] if r['attr_id']}
        self.assertEqual(refs, data['attributes'].keys())
        self.assertEqual(data['policy']['evade_wire'],
                         dict(index=38, precision='0.001', five_percentage_points=50))
        for source in data['attributes'].values():
            self.assertEqual(source['primary'], {})
        for row in data['talents']:
            if not row['attr_id']:
                self.assertIn(str(row['talent_id']), data['local_passives'])
                continue
            source = data['attributes'][str(row['attr_id'])]
            if source['buffeffect'] or source['unresolved_nonzero']:
                self.assertIn(str(row['talent_id']), data['local_passives'])

    def test_runtime_reads_only_deployed_catalog(self):
        growth._catalog.cache_clear()
        original = Path.read_text
        reads = []

        def read(path, *args, **kwargs):
            reads.append(path)
            self.assertEqual(path, CATALOG)
            return original(path, *args, **kwargs)

        try:
            with patch.object(Path, 'read_text', read):
                self.assertEqual(growth.panel_snapshot(state())['level'], 1)
                self.assertEqual(growth.sources(state(), ACTIVE)[0]['fight'][0], 180)
        finally:
            growth._catalog.cache_clear()
        self.assertEqual(reads, [CATALOG])

    def test_catalog_io_error_is_not_swallowed_and_draft_unchanged(self):
        proposed = state()
        before = copy.deepcopy(proposed)
        growth._catalog.cache_clear()
        try:
            with patch.object(Path, 'read_text', side_effect=OSError('growth catalog offline')):
                with self.assertRaisesRegex(OSError, 'growth catalog offline'):
                    growth.award_victory(proposed)
        finally:
            growth._catalog.cache_clear()
        self.assertEqual(proposed, before)


class LocalGrowthStateTests(unittest.TestCase):
    def test_initial_is_fresh_and_valid(self):
        first = growth.initial()
        self.assertEqual(first, dict(level=1, exp=0, talents={}))
        self.assertIsNone(growth.validate_growth(first))
        first['talents']['1'] = 3
        self.assertEqual(growth.initial()['talents'], {})

    def test_missing_local_readers_do_not_create_state(self):
        for travel in ({}, {'yulingong': {}}, {'yulingong': {'local': {'forge': {'sentinel': 1}}}}):
            proposed = state()
            proposed.travel = copy.deepcopy(travel)
            before = copy.deepcopy(proposed)
            snapshot = growth.panel_snapshot(proposed)
            self.assertEqual(snapshot['level'], 1)
            self.assertEqual(snapshot['points'], 0)
            self.assertEqual(snapshot['exp_to_next'], 4000)
            self.assertEqual(len(snapshot['categories']), 4)
            self.assertTrue(all(len(c['talents']) == 12 for c in snapshot['categories']))
            self.assertEqual(growth.sources(proposed, ACTIVE)[0]['fight'][0], 180)
            self.assertEqual(growth.combat_bonuses(proposed, ACTIVE),
                             dict(max_hp_multiplier=1, outgoing_damage_multiplier=1,
                                  incoming_damage_multiplier=1))
            self.assertEqual(proposed, before)

    def test_validator_rejects_extra_fields_wrong_types_and_exp_edges(self):
        bad = [None, [], {}, dict(level=1, exp=0, talents={}, points=0),
               dict(level=True, exp=0, talents={}), dict(level=0, exp=0, talents={}),
               dict(level=101, exp=0, talents={}), dict(level=1, exp=True, talents={}),
               dict(level=1, exp=-1, talents={}), dict(level=1, exp=4000, talents={}),
               dict(level=100, exp=1, talents={}), dict(level=2, exp=18000, talents={}),
               dict(level=1, exp=0, talents=[]), dict(level=1, exp=0, talents=None)]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                growth.validate_growth(value)

    def test_validator_canonical_talent_ids_and_ranks(self):
        for key in ('', '0', '01', '+1', '١', '1.0', '49', 1, True):
            with self.subTest(key=key), self.assertRaises(ValueError):
                growth.validate_growth(dict(level=100, exp=0, talents={key: 1}))
        for rank in (0, 4, True, 1.0, '1'):
            with self.subTest(rank=rank), self.assertRaises(ValueError):
                growth.validate_growth(dict(level=100, exp=0, talents={'1': rank}))

    def test_validator_rejects_chain_gap_or_point_overspend(self):
        with self.assertRaisesRegex(ValueError, '线性'):
            growth.validate_growth(dict(level=100, exp=0, talents={'2': 1}))
        with self.assertRaisesRegex(ValueError, '点不足'):
            growth.validate_growth(dict(level=1, exp=0, talents={'1': 1}))
        self.assertIsNone(growth.validate_growth(dict(level=2, exp=17999, talents={'13': 1})))


class LocalGrowthExperienceTests(unittest.TestCase):
    def test_real_victory_local_amounts(self):
        proposed = state()
        first = growth.award_victory(proposed)
        self.assertEqual(first['exp_added'], 10)
        boss = growth.award_victory(proposed, boss=True)
        self.assertEqual(boss['exp_added'], 100)
        self.assertEqual(boss['exp'], 110)
        self.assertEqual(boss['levels_gained'], [])
        before = copy.deepcopy(proposed)
        self.assertEqual(growth.award_victory(proposed, training=True)['exp_added'], 0)
        self.assertEqual(growth.award_victory(proposed, boss=True, training=True)['exp_added'], 0)
        self.assertEqual(proposed, before)

    def test_training_zero_and_capped_awards_do_not_create_defaults(self):
        proposed = state()
        self.assertEqual(growth.award_victory(proposed, training=True)['exp_added'], 0)
        self.assertEqual(growth.add_exp(proposed, 0)['points_added'], 0)
        self.assertEqual(proposed.travel, {})
        proposed = capped()
        before = copy.deepcopy(proposed)
        result = growth.award_victory(proposed, boss=True)
        self.assertEqual(result['exp_added'], 0)
        self.assertEqual(proposed, before)

    def test_exact_threshold_and_point_grant(self):
        proposed = state()
        growth.add_exp(proposed, 3990)
        result = growth.award_victory(proposed)
        self.assertEqual((result['level'], result['exp'], result['exp_to_next']), (2, 0, 18000))
        self.assertEqual((result['points'], result['points_added']), (1, 1))
        self.assertEqual(result['levels_gained'], [2])
        self.assertIsNone(growth.validate_growth(proposed.travel['yulingong']['local']['growth']))

    def test_multiple_levels_use_each_current_level_cost_once(self):
        proposed = state()
        result = growth.add_exp(proposed, 4000 + 18000 + 7)
        self.assertEqual((result['level'], result['exp'], result['points']), (3, 7, 2))
        self.assertEqual(result['levels_gained'], [2, 3])
        self.assertEqual(result['points_added'], 2)
        self.assertEqual(result['exp_added'], 22007)

    def test_cap_credits_only_experience_to_100_and_grants_83_points(self):
        data = json.loads(CATALOG.read_text(encoding='utf8'))
        needed = sum(row['upgrade_exp'] for row in data['growth'])
        proposed = state()
        growth.add_exp(proposed, needed - 1)
        self.assertEqual(growth.panel_snapshot(proposed)['level'], 99)
        result = growth.add_exp(proposed, 100)
        self.assertEqual((result['level'], result['exp'], result['exp_added']), (100, 0, 1))
        self.assertEqual(result['points'], 83)
        self.assertEqual(result['exp_to_next'], 0)
        self.assertIsNone(growth.validate_growth(proposed.travel['yulingong']['local']['growth']))

    def test_invalid_inputs_leave_fresh_draft_unchanged(self):
        for amount in (-1, True, 0.5, '10', 2**63):
            proposed = state()
            before = copy.deepcopy(proposed)
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                growth.add_exp(proposed, amount)
            self.assertEqual(proposed, before)
        for kwargs in (dict(boss=1), dict(training=0)):
            proposed = state()
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                growth.award_victory(proposed, **kwargs)
            self.assertEqual(proposed.travel, {})

    def test_write_preserves_existing_forge_items_receipts_and_wallets(self):
        proposed = state()
        forge = dict(pending=None, items={'9007199254740993': {'21011': 4}}, roll=5)
        proposed.travel = {'other': {'unchanged': True}, 'yulingong': {
            'stamina': 77, 'stamina_at': 100, 'cleared_nodes': [1], 'forge_total_score': 10,
            'local': dict(nodes={'scope': 2}, camps={'scope': 3}, forge=copy.deepcopy(forge),
                          receipts={'token': ['original']})}}
        before = copy.deepcopy(proposed)
        growth.award_victory(proposed)
        saved = proposed.travel['yulingong']['local'].pop('growth')
        self.assertEqual(saved, dict(level=1, exp=10, talents={}))
        self.assertEqual(proposed, before)


class LocalGrowthTalentTests(unittest.TestCase):
    def assert_rejected_unchanged(self, proposed, function, *args):
        before = copy.deepcopy(proposed)
        with self.assertRaises(ValueError):
            function(proposed, *args)
        self.assertEqual(proposed, before)

    def test_four_categories_unlock_independently_and_previous_need_not_be_max(self):
        proposed = capped()
        for tid in (1, 13, 25, 37):
            result = growth.unlock_talent(proposed, tid)
            self.assertEqual(result['talent_level'], 1)
            self.assertEqual(result['money_cost'], 0)
        self.assertEqual(result['points'], 79)
        growth.unlock_talent(proposed, 2)
        saved = proposed.travel['yulingong']['local']['growth']
        self.assertEqual(saved['talents']['1'], 1)
        self.assertEqual(saved['talents']['2'], 1)
        self.assertIsNone(growth.validate_growth(saved))

    def test_locked_skip_insufficient_points_duplicate_invalid_id_are_atomic(self):
        proposed = state()
        self.assert_rejected_unchanged(proposed, growth.unlock_talent, 1)
        proposed = capped()
        self.assert_rejected_unchanged(proposed, growth.unlock_talent, 2)
        growth.unlock_talent(proposed, 1)
        self.assert_rejected_unchanged(proposed, growth.unlock_talent, 1)
        for tid in (0, 49, True, '1'):
            self.assert_rejected_unchanged(proposed, growth.unlock_talent, tid)
            self.assert_rejected_unchanged(proposed, growth.upgrade_talent, tid)

    def test_upgrade_is_fixed_100_per_level_and_no_extra_points(self):
        proposed = capped(balance=200)
        growth.unlock_talent(proposed, 1)
        earned = growth.panel_snapshot(proposed)['points']
        for rank in (2, 3):
            result = growth.upgrade_talent(proposed, 1)
            self.assertEqual(result['talent_level'], rank)
            self.assertEqual(result['money_cost'], 100)
            self.assertEqual(result['points_cost'], 0)
            self.assertEqual(result['points'], earned)
        self.assertEqual(proposed.wallets, {growth.CURRENCY: 0, 'other': 93})
        self.assert_rejected_unchanged(proposed, growth.upgrade_talent, 1)

    def test_upgrade_rejects_locked_insufficient_wallet_and_single_level_talent(self):
        proposed = capped(balance=99)
        self.assert_rejected_unchanged(proposed, growth.upgrade_talent, 1)
        growth.unlock_talent(proposed, 1)
        self.assert_rejected_unchanged(proposed, growth.upgrade_talent, 1)
        proposed = capped()
        for tid in range(1, 7):
            growth.unlock_talent(proposed, tid)
        self.assert_rejected_unchanged(proposed, growth.upgrade_talent, 6)

    def test_all_48_activations_consume_exactly_83_points_and_all_80_upgrades_cost_8000(self):
        proposed = capped(balance=8000)
        activate_all(proposed)
        result = growth.panel_snapshot(proposed)
        self.assertEqual((result['total_points'], result['spent_points'], result['points']), (83, 83, 0))
        upgrades = 0
        for category in result['categories']:
            for row in category['talents']:
                for _ in range(row['max_level'] - 1):
                    growth.upgrade_talent(proposed, row['talent_id'])
                    upgrades += 1
        self.assertEqual(upgrades, 80)
        self.assertEqual(proposed.wallets[growth.CURRENCY], 0)
        self.assertEqual(growth.panel_snapshot(proposed)['points'], 0)
        self.assertIsNone(growth.validate_growth(proposed.travel['yulingong']['local']['growth']))

    def test_replies_and_snapshots_do_not_alias_saved_talents(self):
        proposed = capped()
        result = growth.unlock_talent(proposed, 1)
        result['talents']['1'] = 3
        snapshot = growth.panel_snapshot(proposed)
        snapshot['talents']['1'] = 2
        snapshot['categories'][0]['talents'][0]['level'] = 3
        self.assertEqual(proposed.travel['yulingong']['local']['growth']['talents'], {'1': 1})


class LocalGrowthCombatTests(unittest.TestCase):
    def test_level_source_replaces_not_sums_lower_levels(self):
        proposed = state()
        self.assertEqual(growth.sources(proposed, ACTIVE)[0]['fight'][0], 180)
        growth.add_exp(proposed, 4000)
        sources = growth.sources(proposed, ACTIVE)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]['fight'][0], 360)
        self.assertEqual(sources[0]['fight'][2], 24)

    def test_talent_upgrade_replaces_previous_row_actual_attack_values(self):
        proposed = state()
        growth.add_exp(proposed, 4000)
        growth.unlock_talent(proposed, 1)
        first = growth.sources(proposed, ACTIVE)
        self.assertEqual(sum(s['fight'][2] for s in first), 24 + 150)
        growth.upgrade_talent(proposed, 1)
        second = growth.sources(proposed, ACTIVE)
        self.assertEqual(len(second), 2)
        for index in (2, 3, 7, 8):
            self.assertEqual(second[1]['fight'][index], 300)
        self.assertEqual(sum(s['fight'][2] for s in second), 24 + 300)

    def test_sources_are_fresh_and_consumable_by_real_apply_sources(self):
        from native_growth_profile import apply_sources
        proposed = state()
        growth.add_exp(proposed, 4000)
        growth.unlock_talent(proposed, 1)
        rows = growth.sources(proposed, ACTIVE)
        base = dict(primary=[0] * 6, fight=[0] * 169, powers=[0] * 4)
        base['fight'][0] = 1000
        original = copy.deepcopy(base)
        # 导出227行的primary均为0（目录测试固定该事实）；其派生恒为0。
        # 只隔离无关职业大资源装载，实际执行生产apply_sources的合成代码。
        def zero_derived(profile, primary):
            self.assertFalse(any(primary))
            return [0] * 169
        with patch('native_growth_profile.derived', side_effect=zero_derived):
            profile = apply_sources(base, rows)
        self.assertEqual(profile['fight'][0], 1360)
        self.assertEqual(profile['fight'][2], 174)
        self.assertEqual(profile['powers'][0], 1360)
        self.assertEqual(base, original)
        rows[0]['fight'][0] = -999
        self.assertEqual(growth.sources(proposed, ACTIVE)[0]['fight'][0], 360)

    def test_special_effects_are_executable_passives_not_unconnected_skills(self):
        proposed = capped()
        activate_all(proposed)
        before = copy.deepcopy(proposed)
        rows = growth.sources(proposed, ACTIVE)
        evade = next(r for r in rows if r['source_key'].endswith(':passive:12'))
        self.assertEqual(evade['fight'][38], 50)
        self.assertEqual(sum(bool(n) for n in evade['fight']), 1)
        self.assertTrue(all(not r['unresolved_nonzero'] for r in rows))
        bonuses = growth.combat_bonuses(proposed, ACTIVE)
        self.assertEqual(bonuses, dict(max_hp_multiplier=1.25,
                                      outgoing_damage_multiplier=1.25,
                                      incoming_damage_multiplier=0.8))
        self.assertEqual(int(1000 * bonuses['max_hp_multiplier']), 1250)
        self.assertEqual(int(100 * bonuses['outgoing_damage_multiplier']), 125)
        self.assertEqual(int(100 * bonuses['incoming_damage_multiplier']), 80)
        self.assertEqual(proposed, before)
        descriptions = {r['talent_id']: r['description'] for c in growth.panel_snapshot(proposed)['categories'] for r in c['talents']}
        self.assertIn('不产生额外羽符', descriptions[6])
        self.assertIn('不改变移动速度', descriptions[12])
        self.assertIn('不改变治疗事件', descriptions[24])
        self.assertIn('不启用羽符熔炼', descriptions[30])

    def test_outside_yulingong_or_inactive_has_no_sources_or_bonuses(self):
        proposed = capped()
        activate_all(proposed)
        for context in (None, {}, dict(phase='active'),
                        dict(phase='pending', yulingong={}), dict(phase='failed', yulingong={})):
            with self.subTest(context=context):
                self.assertEqual(growth.sources(proposed, context), [])
                self.assertEqual(growth.combat_bonuses(proposed, context),
                                 dict(max_hp_multiplier=1, outgoing_damage_multiplier=1,
                                      incoming_damage_multiplier=1))
        self.assertTrue(growth.sources(proposed, dict(phase='complete', yulingong={})))

    def test_snapshot_availability_tracks_points_chain_balance_and_levels(self):
        proposed = state(balance=99)
        growth.add_exp(proposed, 4000)
        snapshot = growth.panel_snapshot(proposed)
        first, second = snapshot['categories'][0]['talents'][:2]
        self.assertTrue(first['can_unlock'])
        self.assertFalse(second['can_unlock'])
        self.assertFalse(first['can_upgrade'])
        growth.unlock_talent(proposed, 1)
        first = growth.panel_snapshot(proposed)['categories'][0]['talents'][0]
        self.assertFalse(first['can_unlock'])
        self.assertFalse(first['can_upgrade'])
        proposed.wallets[growth.CURRENCY] = 100
        self.assertTrue(growth.panel_snapshot(proposed)['categories'][0]['talents'][0]['can_upgrade'])


if __name__ == '__main__':
    unittest.main()
