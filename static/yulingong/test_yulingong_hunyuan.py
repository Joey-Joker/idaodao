"""魂渊纯业务：小型State草稿、实际dead证据，不构造Coordinator或读取真实存档。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from native_items import NormalItem, item_wire
import yulingong_hunyuan as hunyuan


START = 1782698400  # 2026-06-29 10:00 Asia/Shanghai，固定赛季6变体18。
DAY = 86400
NOW = START + 56 * DAY


def draft(highest=0, *, now=NOW, stamina=800):
    progress = hunyuan.initial()
    progress['highest_layer'] = highest
    progress['pending_rewards'] = {
        str(n): dict(drop_index=1, started_at=START, won_at=START)
        for n in range(1, min(highest, 100) + 1)}
    return SimpleNamespace(items=[], wallets=dict(silver=7, native_money_26=11,
        native_money_27=13, bound_silver=17), bag_slots=32, next_guid=100,
        travel=dict(pending=None, instance=None, yulingong=dict(stamina=stamina,
            stamina_at=now, cleared_nodes=[777], forge_total_score=555,
            local=dict(hunyuan=progress, nodes={'777': {'attempts': 3}},
                       forge={'pending': None, 'items': {}, 'roll': 8},
                       receipts={'keep': ['abcd']}))))


def state_hunyuan(state):
    return state.travel['yulingong']['local']['hunyuan']


def enemy_plan():
    # 前九波两名实际actor，末波一名首领actor；无空波或重复ID。
    return [[2000 + i * 2, 2001 + i * 2] for i in range(9)] + [[2099]]


def enter(state, layer=1, drop_index=1, *, now=NOW, instance_id=42):
    run = hunyuan.challenge(state, layer, drop_index, now=now,
                            instance_id=instance_id, waves=enemy_plan())
    state.travel['instance'] = dict(id=instance_id, map_id=20501, plane_id=20501,
                                   phase='active', dead=[], hp={})
    return run


def win(state, *, now=NOW + 1):
    run = state_hunyuan(state)['current_run']
    while run['wave'] < 9:
        state.travel['instance']['dead'].extend(run['waves'][run['wave']])
        hunyuan.advance_wave(state)
    state.travel['instance']['dead'].extend(run['waves'][9])
    return hunyuan.record_victory(state, now=now)


class CatalogTests(unittest.TestCase):
    def test_all_999_rows_match_original_attributes(self):
        original = json.loads((ROOT / 'tmp/yulingong_tables.json').read_text(encoding='utf-8'))
        rows = original[5]['rows']
        self.assertEqual(original[5]['table_class'], 'YulingongHunyuanTable')
        self.assertEqual(len(rows), 999)
        self.assertEqual(hunyuan.catalog()['layers'], {r['attr']['iLayer']: r['attr'] for r in rows})

    def test_all_113_rewards_match_original_rows(self):
        data = hunyuan.catalog()
        original = json.loads((ROOT / data['sources']['rewards']['path']).read_text(encoding='utf-8'))
        ids = {int(n) for r in data['layers'].values()
               for key in ('specialRewardId', 'iTiliRewardId', 'iWaveRewardId')
               for n in r.get(key, '').split(';') if n}
        self.assertEqual(len(ids), 113)
        self.assertEqual(data['rewards'], {str(r['m_nId']): r for r in original if r['m_nId'] in ids})

    def test_source_sha256_matches_five_actual_inputs(self):
        for name, source in hunyuan.catalog()['sources'].items():
            with self.subTest(source=name):
                self.assertEqual(hashlib.sha256((ROOT / source['path']).read_bytes()).hexdigest(),
                                 source['sha256'])
        self.assertEqual(hunyuan.catalog()['sources']['tables']['sha256'],
                         '4168d0aac9b6a8bb3c047b27215825a29b6de9f3effe85487b5c4dd8d5a1e49d')

    def test_reward_items_real_normal_and_not_special_bag(self):
        data = hunyuan.catalog()
        items = json.loads((ROOT / data['sources']['items']['path']).read_text(encoding='utf-8'))['items']
        lifetimes = json.loads((ROOT / data['sources']['lifetimes']['path']).read_text(encoding='utf-8'))['items']
        self.assertEqual(set(data['items']), {'19699', '18031341'})
        for key, row in data['items'].items():
            self.assertEqual(row, items[key])
            self.assertEqual(row['kind'], 'normal')
            self.assertNotIn(row['ext_param_type'], (23, 28))
            self.assertNotIn(key, lifetimes)
        self.assertEqual(data['items']['19699']['ext_param_type'], 33)
        self.assertEqual(data['items']['19699']['stack_limit'], 9999)
        self.assertEqual(data['items']['18031341']['stack_limit'], 999)

    def test_only_recovered_physical_and_money_effects(self):
        for row in hunyuan.catalog()['rewards'].values():
            for key in ('m_nFriendlyValue', 'm_eFriendlyValueOpType', 'm_iFriendlyValueOpId',
                        'm_nXiuwei', 'm_nTongXinExp', 'm_nMentorPointForAllMaster',
                        'm_nTitleIdArray', 'm_nAchvIdArray', 'm_nForceIdArray',
                        'm_nForcePointArray', 'm_nScoreTypeArray', 'm_nScoreNumArray'):
                self.assertFalse(row[key], (row['m_nId'], key))
            self.assertTrue(set(row['m_nMoneyTypeArray']) <= {0, 26, 27})

    def test_exact_season_anchor_and_local_rules(self):
        data = hunyuan.catalog()
        self.assertEqual(data['season']['starts_at'], START)
        self.assertEqual(data['season']['original']['StartTime'], '2026;06;29;10;00;00')
        self.assertEqual((data['season']['id'], data['season']['source_variant']), (6, 18))
        self.assertTrue(data['local_rules'])
        self.assertIn('测试奖励', data['rules']['rewards'])

    def test_first_clear_infinite_and_reward_boundaries(self):
        self.assertFalse(hunyuan.layer_info(12)['infinite'])
        self.assertTrue(hunyuan.layer_info(13)['infinite'])
        self.assertIsNone(hunyuan.layer_info(13)['recommended_zhanli'])
        self.assertTrue(hunyuan.layer_info(100)['configured_rewards'])
        self.assertFalse(hunyuan.layer_info(101)['configured_rewards'])
        self.assertFalse(hunyuan.layer_info(999)['configured_rewards'])
        self.assertEqual(hunyuan.layer_info(999)['max_level_addition'], 20)

    def test_all_100_multiplier_rows_have_shared_configuration(self):
        for layer in range(1, 101):
            row = hunyuan.catalog()['layers'][str(layer)]
            self.assertEqual(row['multiDropTime'], '0;0;28;56')
            self.assertEqual(row['multiDrop'], '0;100;300;500')
            self.assertEqual(row['multiDropReward'], '0;100;300;500')

    def test_layer_one_literal_reward_golden_all_three_modes(self):
        for index, factor in ((1, 1), (2, 3), (3, 5)):
            quote = hunyuan.reward_quote(1, index)
            self.assertEqual(quote, dict(layer=1, drop_index=index, local_rules=True,
                components=[dict(kind='layer', reward_id=1906001, count=factor),
                            dict(kind='waves', reward_id=1903383, count=10 * factor),
                            dict(kind='first_clear', reward_id=1906208, count=1)],
                items=[dict(template_id=19699, name='盛世谱', count=3 * factor + 10, flags=1),
                       dict(template_id=18031341, name='东陵经验500点', count=3 * factor, flags=1)],
                wallets=dict(silver=5000000 * factor, native_money_26=10500 * factor,
                             native_money_27=factor)))

    def test_training_and_101_plus_quotes_do_not_fabricate_rewards(self):
        for layer, index in ((1, 0), (100, 0), (101, 0), (101, 1), (999, 1)):
            quote = hunyuan.reward_quote(layer, index)
            self.assertEqual((quote['components'], quote['items'], quote['wallets']), ([], [], {}))

    def test_layer_thirteen_has_no_first_clear_component(self):
        self.assertEqual([c['kind'] for c in hunyuan.reward_quote(13, 1)['components']],
                         ['layer', 'waves'])

    def test_catalog_io_error_is_not_swallowed(self):
        hunyuan.catalog.cache_clear()
        try:
            with patch.object(Path, 'read_text', side_effect=OSError('read failure')):
                with self.assertRaisesRegex(OSError, 'read failure'):
                    hunyuan.catalog()
        finally:
            hunyuan.catalog.cache_clear()


class AdmissionTests(unittest.TestCase):
    def test_exact_28_day_boundary(self):
        for delta, enabled in ((28 * DAY - 1, False), (28 * DAY, True)):
            self.assertEqual(hunyuan.drop_options(1, now=START + delta)[2]['enabled'], enabled)

    def test_exact_56_day_boundary(self):
        for delta, enabled in ((56 * DAY - 1, False), (56 * DAY, True)):
            self.assertEqual(hunyuan.drop_options(1, now=START + delta)[3]['enabled'], enabled)

    def test_locked_multiplier_rejected_without_mutation(self):
        state = draft(now=START)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '天数'):
            enter(state, drop_index=2, now=START)
        self.assertEqual(state, before)

    def test_season_has_not_started(self):
        state = draft(now=START - 1)
        for index in (0, 1):
            with self.assertRaisesRegex(ValueError, '天数'):
                enter(state, drop_index=index, now=START - 1)

    def test_multiplier_stamina_costs_15_45_75(self):
        for index, cost in ((1, 15), (2, 45), (3, 75)):
            state = draft()
            enter(state, drop_index=index)
            self.assertEqual(state.travel['yulingong']['stamina'], 800 - cost)

    def test_stamina_recovery_applied_before_admission(self):
        state = draft(stamina=14, now=NOW - 864)
        enter(state)
        self.assertEqual(state.travel['yulingong']['stamina'], 0)
        self.assertEqual(state.travel['yulingong']['stamina_at'], NOW)

    def test_insufficient_stamina_keeps_draft(self):
        state = draft(stamina=74)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '体力不足'):
            enter(state, drop_index=3)
        self.assertEqual(state, before)

    def test_skip_layer_rejected(self):
        state = draft()
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '跳层'):
            enter(state, layer=2)
        self.assertEqual(state, before)

    def test_layer_12_unlocks_13_without_invented_requirement(self):
        state = draft(highest=12)
        enter(state, layer=13)
        self.assertTrue(win(state)['advanced'])
        self.assertEqual(state_hunyuan(state)['highest_layer'], 13)

    def test_101_plus_only_training_or_free_normal(self):
        for index in (0, 1):
            state = draft(highest=100, stamina=0)
            enter(state, layer=101, drop_index=index)
            result = win(state)
            self.assertEqual(state.travel['yulingong']['stamina'], 0)
            self.assertEqual(result['advanced'], index == 1)
            self.assertNotIn('101', state_hunyuan(state)['pending_rewards'])
        for index in (2, 3):
            with self.assertRaisesRegex(ValueError, '没有多倍'):
                enter(draft(highest=100), layer=101, drop_index=index)

    def test_999_is_last_normal_layer_and_1000_rejected(self):
        state = draft(highest=998)
        enter(state, layer=999)
        self.assertTrue(win(state)['advanced'])
        self.assertEqual(state_hunyuan(state)['highest_layer'], 999)
        with self.assertRaises(ValueError):
            enter(state, layer=1000)

    def test_all_999_layers_advance_sequentially_with_ten_wave_death_evidence(self):
        state = draft()
        for layer in range(1, 1000):
            now = NOW + layer * DAY
            enter(state, layer=layer, now=now, instance_id=10000 + layer)
            result = win(state, now=now + 1)
            self.assertTrue(result['advanced'], layer)
            self.assertEqual(state_hunyuan(state)['highest_layer'], layer)
        row = state_hunyuan(state)
        self.assertEqual(set(row['pending_rewards']), {str(n) for n in range(1, 101)})
        self.assertEqual(state.items, [])
        hunyuan.validate_hunyuan(row)

    def test_wire_integer_boundaries_reject_bools_and_nonintegers(self):
        for kwargs in (dict(layer=0), dict(layer=True), dict(layer='1'), dict(drop_index=-1),
                       dict(drop_index=4), dict(drop_index=True), dict(instance_id=0),
                       dict(instance_id=2**64), dict(now=1.5), dict(now=2**32)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                enter(draft(), **kwargs)

    def test_second_active_run_rejected(self):
        state = draft()
        enter(state)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '退出当前'):
            enter(state, instance_id=43)
        self.assertEqual(state, before)

    def test_ten_nonempty_unique_actor_waves_required(self):
        invalid = [[], enemy_plan()[:-1], enemy_plan() + [[3000]],
                   [[], *enemy_plan()[1:]], [[False], *enemy_plan()[1:]],
                   [[0], *enemy_plan()[1:]], [[2**64], *enemy_plan()[1:]],
                   [[2002], *enemy_plan()[1:]], tuple(enemy_plan())]
        for waves in invalid:
            state = draft()
            before = copy.deepcopy(state)
            with self.subTest(waves=waves), self.assertRaises(ValueError):
                hunyuan.challenge(state, 1, 1, now=NOW, instance_id=42, waves=waves)
            self.assertEqual(state, before)

    def test_plan_input_and_return_are_detached(self):
        state = draft()
        waves = enemy_plan()
        result = hunyuan.challenge(state, 1, 1, now=NOW, instance_id=42, waves=waves)
        waves[0].clear()
        result['waves'][0].clear()
        result['layer'] = 999
        self.assertEqual(state_hunyuan(state)['current_run']['waves'], enemy_plan())
        self.assertEqual(state_hunyuan(state)['current_run']['layer'], 1)


class CombatTests(unittest.TestCase):
    def test_no_deaths_cannot_advance_or_win(self):
        state = draft()
        enter(state)
        for call in (lambda: hunyuan.advance_wave(state),
                     lambda: hunyuan.record_victory(state, now=NOW + 1)):
            before = copy.deepcopy(state)
            with self.assertRaises(ValueError):
                call()
            self.assertEqual(state, before)

    def test_partial_wave_cannot_advance(self):
        state = draft()
        enter(state)
        state.travel['instance']['dead'] = [2000]
        with self.assertRaisesRegex(ValueError, '尚未全灭'):
            hunyuan.advance_wave(state)

    def test_foreign_deaths_and_claimed_won_flag_do_not_prove_victory(self):
        state = draft()
        enter(state)
        state.travel['instance']['dead'] = list(range(5000, 5019))
        state.travel['instance']['won'] = True
        with self.assertRaises(ValueError):
            hunyuan.advance_wave(state)
        with self.assertRaises(ValueError):
            hunyuan.record_victory(state, now=NOW + 1)

    def test_wrong_instance_map_plane_and_phase_rejected(self):
        for field, value in (('id', 43), ('map_id', 43001), ('plane_id', 43001),
                             ('phase', 'loading'), ('phase', 'complete')):
            state = draft()
            enter(state)
            state.travel['instance'][field] = value
            state.travel['instance']['dead'] = [2000, 2001]
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, '当前活动实例'):
                hunyuan.advance_wave(state)

    def test_missing_instance_rejected(self):
        state = draft()
        enter(state)
        state.travel['instance'] = None
        with self.assertRaisesRegex(ValueError, '当前活动实例'):
            hunyuan.advance_wave(state)

    def test_even_all_dead_requires_ten_wave_progress(self):
        state = draft()
        enter(state)
        state.travel['instance']['dead'] = [actor for wave in enemy_plan() for actor in wave]
        with self.assertRaisesRegex(ValueError, '十波'):
            hunyuan.record_victory(state, now=NOW + 1)

    def test_boss_wave_requires_complete_prior_death_evidence(self):
        state = draft()
        enter(state)
        run = state_hunyuan(state)['current_run']
        for wave in run['waves'][:9]:
            state.travel['instance']['dead'].extend(wave)
            hunyuan.advance_wave(state)
        with self.assertRaisesRegex(ValueError, '末波'):
            hunyuan.advance_wave(state)
        with self.assertRaisesRegex(ValueError, '十波'):
            hunyuan.record_victory(state, now=NOW + 1)
        state.travel['instance']['dead'].append(2099)
        state.travel['instance']['dead'].remove(2000)
        with self.assertRaisesRegex(ValueError, '十波'):
            hunyuan.record_victory(state, now=NOW + 1)

    def test_final_wave_must_use_victory_gate(self):
        state = draft()
        enter(state)
        win(state)
        self.assertIsNone(state_hunyuan(state)['current_run'])
        self.assertEqual(state_hunyuan(state)['highest_layer'], 1)
        self.assertEqual(state.items, [])  # 通关只冻结，奖励须通过领取事务入包。
        with self.assertRaises(ValueError):
            hunyuan.record_victory(state, now=NOW + 2)

    def test_training_real_battle_does_not_advance_or_freeze_reward(self):
        state = draft(stamina=0)
        enter(state, drop_index=0)
        result = win(state)
        self.assertTrue(result['won'])
        self.assertTrue(result['training'])
        self.assertFalse(result['advanced'])
        self.assertEqual(state_hunyuan(state), hunyuan.initial())

    def test_victory_before_admission_time_rejected(self):
        state = draft()
        enter(state)
        with self.assertRaisesRegex(ValueError, '时间'):
            win(state, now=NOW - 1)

    def test_failure_and_repeat_exit_keep_history_and_spent_stamina(self):
        state = draft(highest=2)
        enter(state, layer=3)
        saved = copy.deepcopy(state_hunyuan(state))
        result = hunyuan.finish_failure(state, instance_id=42)
        saved['current_run'] = None
        self.assertEqual(state_hunyuan(state), saved)
        self.assertEqual(result, dict(changed=True))
        self.assertEqual(hunyuan.finish_failure(state, instance_id=42), dict(changed=False))
        self.assertEqual(state.travel['yulingong']['stamina'], 785)

    def test_foreign_failure_cannot_cancel_run(self):
        state = draft()
        enter(state)
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            hunyuan.finish_failure(state, instance_id=43)
        self.assertEqual(state, before)

    def test_replay_cannot_overwrite_first_won_multiplier(self):
        state = draft()
        enter(state, now=START)
        win(state, now=START + 1)
        first = copy.deepcopy(state_hunyuan(state)['pending_rewards']['1'])
        enter(state, drop_index=3)
        self.assertFalse(win(state)['advanced'])
        self.assertEqual(state_hunyuan(state)['pending_rewards']['1'], first)

    def test_scaling_changes_copied_hp_and_all_attack_channels(self):
        row = dict(template_id=2691001, level=150, max_hp=3000,
                   original_definition=dict(attributes=dict(nMAX_HP='3000',
                       nWAIGONG_ATK_MIN='300', nWAIGONG_ATK_MAX='450',
                       nNEIGONG_ATK_MIN='20', nNEIGONG_ATK_MAX='40', enumNpcType='ET_BOSS')))
        before = copy.deepcopy(row)
        result = hunyuan.apply_npc_row(row, dict(layer=2))
        self.assertEqual(row, before)
        self.assertEqual(result['max_hp'], 3300)
        attrs = result['original_definition']['attributes']
        self.assertEqual([attrs[n] for n in ('nMAX_HP', *hunyuan._ATTACKS)],
                         ['3300', '330', '495', '22', '44'])
        self.assertEqual(attrs['enumNpcType'], 'ET_BOSS')

    def test_existing_base_template_hook_can_feed_scaling_without_catalog_scan(self):
        import yulingong_combat
        row = dict(template_id=2691001, level=150, max_hp=100,
                   original_definition=dict(attributes={}))
        with patch.object(yulingong_combat, '_battle_templates', return_value=frozenset({2691001})):
            base = yulingong_combat.apply_npc_row(row)
        result = hunyuan.apply_npc_row(base, dict(layer=999))
        self.assertEqual(result['max_hp'], 302400)
        self.assertEqual(result['original_definition']['attributes']['nWAIGONG_ATK_MAX'], '45360')
        self.assertEqual(row['max_hp'], 100)

    def test_scaling_caps_int32_and_rejects_inert_template(self):
        row = dict(max_hp=2**31 - 1, original_definition=dict(attributes={
            'nWAIGONG_ATK_MIN': str(2**31 - 1), 'nWAIGONG_ATK_MAX': str(2**31 - 1)}))
        result = hunyuan.apply_npc_row(row, dict(layer=999))
        self.assertEqual(result['max_hp'], 2**31 - 1)
        self.assertEqual(result['original_definition']['attributes']['nWAIGONG_ATK_MIN'], str(2**31 - 1))
        for hp, attrs in ((1, {'nWAIGONG_ATK_MIN': '100'}), (3000, {}),
                          (3000, {'nWAIGONG_ATK_MIN': '-1', 'nWAIGONG_ATK_MAX': '10'})):
            with self.assertRaises(ValueError):
                hunyuan.apply_npc_row(dict(max_hp=hp, original_definition=dict(attributes=attrs)), dict(layer=1))


class ClaimTests(unittest.TestCase):
    def won(self, drop_index=1):
        state = draft()
        enter(state, drop_index=drop_index)
        win(state)
        return state

    def claim(self, state, *, now=NOW + 2, used_guids=()):
        return hunyuan.claim_layer(state, 1, now=now, used_guids=used_guids)

    def test_real_items_wallets_and_marker_committed_to_draft_together(self):
        state = self.won()
        result = self.claim(state)
        self.assertTrue(result['claimed'])
        self.assertEqual(state.wallets, dict(silver=5000007, native_money_26=10511,
                                            native_money_27=14, bound_silver=17))
        self.assertEqual(state.items, [NormalItem(19699, 100, 13, 0, flags=1),
                                      NormalItem(18031341, 101, 3, 1, flags=1)])
        self.assertEqual(state_hunyuan(state)['claimed_layers'], [1])
        self.assertEqual(state_hunyuan(state)['pending_rewards'], {})
        hunyuan.validate_hunyuan(state_hunyuan(state))

    def test_resource_ext33_delivers_with_valid_normal_wire(self):
        state = self.won()
        self.claim(state)
        for item in state.items:
            encoded = item_wire(item)
            self.assertEqual(len(encoded), 63)
            self.assertEqual(encoded[:2], b'\x02\x01')
            self.assertEqual(struct.unpack_from('>I', encoded, 2)[0], item.template_id)
            self.assertEqual(struct.unpack_from('>Q', encoded, 6)[0], item.guid)
            self.assertEqual(item.subtype, 0)

    def test_five_times_reward_first_clear_not_multiplied(self):
        state = self.won(drop_index=3)
        self.claim(state)
        self.assertEqual([(i.template_id, i.count) for i in state.items], [(19699, 25), (18031341, 15)])

    def test_duplicate_claim_and_replay_cannot_duplicate_rewards(self):
        state = self.won()
        self.claim(state)
        enter(state)
        win(state)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '已经领取'):
            self.claim(state)
        self.assertEqual(state, before)

    def test_claim_before_win_and_endless_unconfigured_reward_rejected(self):
        for state, layer in ((draft(), 1), (draft(highest=101), 101), (draft(highest=999), 999)):
            before = copy.deepcopy(state)
            with self.assertRaises(ValueError):
                hunyuan.claim_layer(state, layer, now=NOW, used_guids=())
            self.assertEqual(state, before)

    def test_time_rewind_does_not_mark_claimed(self):
        state = self.won()
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            self.claim(state, now=NOW)
        self.assertEqual(state, before)

    def test_out_of_order_claims_sorted_and_other_pending_rewards_kept(self):
        state = draft(highest=100)
        hunyuan.claim_layer(state, 100, now=NOW, used_guids=())
        hunyuan.claim_layer(state, 1, now=NOW, used_guids=())
        self.assertEqual(state_hunyuan(state)['claimed_layers'], [1, 100])
        self.assertEqual(set(state_hunyuan(state)['pending_rewards']), {str(n) for n in range(2, 100)})
        hunyuan.validate_hunyuan(state_hunyuan(state))

    def test_full_bag_has_no_partial_items_money_or_receipt(self):
        state = self.won()
        state.bag_slots = 1
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '背包空间不足'):
            self.claim(state)
        self.assertEqual(state, before)

    def test_failed_second_item_does_not_change_first_merged_stack(self):
        state = self.won()
        state.bag_slots = 2
        state.items = [NormalItem(19699, 80, 1, 0, flags=1),
                       NormalItem(18031341, 81, 999, 1, flags=1)]
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '背包空间不足'):
            self.claim(state)
        self.assertEqual(state, before)

    def test_original_9999_and_999_limits_split_real_grants(self):
        state = self.won()
        state.items = [NormalItem(19699, 80, 9998, 0, flags=1),
                       NormalItem(18031341, 81, 998, 1, flags=1)]
        self.claim(state)
        self.assertEqual([(i.template_id, i.count) for i in state.items],
                         [(19699, 9999), (18031341, 999), (19699, 12), (18031341, 2)])

    def test_unbound_or_extended_stack_not_merged_with_bound_plain_reward(self):
        state = self.won()
        state.items = [NormalItem(19699, 80, 1, 0),
                       NormalItem(18031341, 81, 1, 1, flags=1, expire_time=NOW + 1000)]
        self.claim(state)
        self.assertEqual([i.count for i in state.items], [1, 1, 13, 3])

    def test_external_inventory_guids_are_reserved(self):
        state = self.won()
        self.claim(state, used_guids={100, 101, 102})
        self.assertEqual([i.guid for i in state.items], [103, 104])
        self.assertEqual(state.next_guid, 105)

    def test_guids_of_current_items_reserved_even_if_host_set_empty(self):
        state = self.won()
        state.items = [NormalItem(123, 100, 1, 5)]
        self.claim(state)
        self.assertEqual([i.guid for i in state.items], [100, 101, 102])
        self.assertEqual([i.position for i in state.items], [5, 0, 1])

    def test_guid_exhaustion_keeps_entire_draft(self):
        state = self.won()
        state.next_guid = 2**64 - 2
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, 'GUID'):
            self.claim(state)
        self.assertEqual(state, before)

    def test_wallet_overflow_keeps_entire_draft(self):
        for currency in ('silver', 'native_money_26', 'native_money_27'):
            state = self.won()
            state.wallets[currency] = 2**63 - 1
            before = copy.deepcopy(state)
            with self.subTest(currency=currency), self.assertRaisesRegex(ValueError, '钱包'):
                self.claim(state)
            self.assertEqual(state, before)

    def test_unrelated_progress_forge_receipts_never_changed(self):
        state = self.won()
        before = copy.deepcopy(state.travel['yulingong'])
        self.claim(state)
        after = state.travel['yulingong']
        for key in ('cleared_nodes', 'forge_total_score', 'stamina', 'stamina_at'):
            self.assertEqual(before[key], after[key])
        for key in ('nodes', 'forge', 'receipts'):
            self.assertEqual(before['local'][key], after['local'][key])


class PersistenceAndPanelTests(unittest.TestCase):
    def test_initial_is_detached_and_valid(self):
        first = hunyuan.initial()
        hunyuan.validate_hunyuan(first)
        first['claimed_layers'].append(1)
        self.assertEqual(hunyuan.initial(), dict(highest_layer=0, claimed_layers=[],
                                                pending_rewards={}, current_run=None))

    def test_every_valid_progress_fixture_up_to_999_validates(self):
        for highest in (0, 1, 12, 13, 100, 101, 998, 999):
            hunyuan.validate_hunyuan(state_hunyuan(draft(highest)))

    def test_active_and_won_then_claimed_roundtrip(self):
        state = draft()
        enter(state)
        for finish in (lambda: None, lambda: win(state),
                       lambda: hunyuan.claim_layer(state, 1, now=NOW + 2, used_guids=())):
            finish()
            row = state_hunyuan(state)
            decoded = json.loads(json.dumps(row))
            hunyuan.validate_hunyuan(decoded)
            self.assertEqual(decoded, row)

    def test_no_missing_or_duplicated_cleared_reward_receipts(self):
        corruptions = [lambda r: r['pending_rewards'].pop('1'),
                       lambda r: r['claimed_layers'].extend([1, 1]),
                       lambda r: r['claimed_layers'].append(1),
                       lambda r: r['claimed_layers'].append(True),
                       lambda r: r['pending_rewards'].update({'01': r['pending_rewards']['1']})]
        for corrupt in corruptions:
            row = state_hunyuan(draft(highest=2))
            corrupt(row)
            with self.assertRaises(ValueError):
                hunyuan.validate_hunyuan(row)

    def test_reward_snapshot_must_have_valid_eligibility_and_time(self):
        for field, value in (('drop_index', 0), ('drop_index', True), ('drop_index', 3),
                             ('started_at', START - 1), ('won_at', START - 1), ('won_at', 2**32)):
            row = state_hunyuan(draft(highest=1))
            row['pending_rewards']['1'][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                hunyuan.validate_hunyuan(row)

    def test_current_run_storage_validates_plan_wave_and_layer(self):
        state = draft()
        enter(state)
        for field, value in (('instance_id', 0), ('layer', 2), ('wave', 10), ('wave', True),
                             ('waves', []), ('drop_index', 4), ('started_at', START - 1)):
            row = copy.deepcopy(state_hunyuan(state))
            row['current_run'][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                hunyuan.validate_hunyuan(row)

    def test_unknown_root_fields_and_highest_types_rejected(self):
        for value in ([], None, dict(hunyuan.initial(), extra=1),
                      dict(hunyuan.initial(), highest_layer=True),
                      dict(hunyuan.initial(), highest_layer=1000)):
            with self.assertRaises(ValueError):
                hunyuan.validate_hunyuan(value)

    def test_panel_missing_optional_field_read_only_and_ready(self):
        state = draft()
        del state.travel['yulingong']['local']['hunyuan']
        before = copy.deepcopy(state)
        panel = hunyuan.panel_snapshot(state, now=NOW)
        self.assertTrue(panel['challenge_enabled'])
        self.assertEqual(panel['next_layer'], 1)
        self.assertEqual([r['enabled'] for r in panel['drop_options']], [True] * 4)
        self.assertEqual(state, before)

    def test_panel_projection_detached_and_infinite_unlock_exactly_12(self):
        state = draft(highest=12)
        enter(state, layer=13)
        before = copy.deepcopy(state)
        panel = hunyuan.panel_snapshot(state, now=NOW)
        self.assertTrue(panel['infinite_unlocked'])
        self.assertFalse(panel['challenge_enabled'])
        self.assertEqual(panel['pending_layers'], list(range(1, 13)))
        panel['current_run']['waves'].clear()
        panel['claimed_layers'].append(100)
        self.assertEqual(state, before)
        self.assertFalse(hunyuan.panel_snapshot(draft(highest=11), now=NOW)['infinite_unlocked'])

    def test_panel_max_layer_can_replay_but_has_no_next_layer(self):
        panel = hunyuan.panel_snapshot(draft(highest=999), now=NOW)
        self.assertIsNone(panel['next_layer'])
        self.assertTrue(panel['challenge_enabled'])
        self.assertEqual(panel['next_layer_info']['layer'], 999)
        self.assertEqual(len(panel['drop_options']), 2)


if __name__ == '__main__':
    unittest.main()
