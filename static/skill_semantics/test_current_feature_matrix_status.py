"""当前矩阵只提升有证据的范围，并保留玩家与客户端边界。"""
import ast
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


class CurrentFeatureMatrixStatusTests(unittest.TestCase):
    def read(self,name):
        return json.loads((HERE/name).read_text('utf8'))

    def test_yihua_caiyu_rows_link_the_real_entry_hit_evidence(self):
        matrix=self.read('yihua_feature_matrix.json')
        rows={root['root']: {feature['feature']:feature for feature in root['features']}
              for root in matrix['roots']}
        evidence='test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_caiyu_third_resets_shuyu_and_taxue_hit_empowers'
        for root,feature,status in ((20004001,'hit_caiyu_combo','offline_production_transaction_verified'),
                                    (20005001,'third_actual_stage_reset_shuyu','offline_production_transaction_verified')):
            row=rows[root][feature]
            self.assertIn(evidence,row['production_tests'])
            self.assertEqual(row['implementation'],status)
            self.assertFalse(row['live_validated'])
        reset=rows[20005001]['third_actual_stage_reset_shuyu']
        self.assertEqual(len(reset['production_tests']),3)
        self.assertTrue(any(test.endswith('test_actual_caiyu_third_store_failure_retries_and_replay_resets_once')
                            for test in reset['production_tests']))
        returning=rows[20004001]['return7s_within30m_same_layer']
        self.assertEqual(returning['implementation'],'offline_production_transaction_verified')
        self.assertTrue(any(test.endswith('test_actual_taxue_return_over_thirty_meters_is_rejected_without_consuming_anchor')
                            for test in returning['production_tests']))
        module,klass,method=evidence.split('::')
        path=HERE/module
        tree=ast.parse(path.read_text('utf8'))
        cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==klass)
        self.assertIn(method,[node.name for node in cls.body if isinstance(node,ast.FunctionDef)])
        source=matrix['sources']['static/skill_semantics/test_yihua_description_contract.py']
        raw=path.read_bytes()
        self.assertEqual(source,dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))
        shuyu_pojun=next(row for row in matrix['knack_options'] if row['knack_id']==57104)
        zero_damage_test='test_yihua_description_contract.py::YihuaPublicTests::test_actual_shuyu_pojun_counts_zero_damage_confirmed_hit'
        miss_cap_test='test_yihua_description_contract.py::YihuaDescriptionTests::test_shuyu_pojun_excludes_misses_and_caps_extra_damage'
        self.assertEqual(shuyu_pojun['production_tests'],[zero_damage_test,miss_cap_test])
        for test_id in shuyu_pojun['production_tests']:
            module,klass,method=test_id.split('::')
            tree=ast.parse((HERE/module).read_text('utf8'))
            cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==klass)
            self.assertIn(method,[node.name for node in cls.body if isinstance(node,ast.FunctionDef)])
        batch_raw=(ROOT/'native_career_primary_batch.py').read_bytes()
        self.assertEqual(matrix['sources']['native_career_primary_batch.py'],
                         dict(sha256=hashlib.sha256(batch_raw).hexdigest(),bytes=len(batch_raw)))

    def test_yihua_huajian_rows_link_one_hit_expiry_and_store_retry(self):
        matrix=self.read('yihua_feature_matrix.json')
        verified_statuses={'offline_production_transaction_verified',
                           'offline_local_damage_proxy_verified',
                           'offline_local_control_transaction_verified'}
        for skill in matrix['roots']:
            for feature in skill['features']:
                self.assertEqual(feature['owner_materialization_required'],
                                 feature['implementation'] not in verified_statuses,
                                 (skill['root'],feature['feature']))
        root=next(row for row in matrix['roots'] if row['root']==20012001)
        expected={
            'test_actual_guard_immunizes_one_player_hit_and_huanding_two_seconds',
            'test_guard_expired_before_player_hit_does_not_cancel_damage',
            'test_target_store_failure_preserves_guard_then_retries_once'}
        self.assertIn('蓄劲期间受到攻击，可以免受此次伤害',root['original_description'])
        self.assertIn('格反攻击时，目标将被幻定，持续2秒',root['original_description'])
        for feature in root['features']:
            self.assertEqual(feature['implementation'],'offline_production_transaction_verified')
            self.assertFalse(feature['live_validated'])
            self.assertEqual({test.rsplit('::',1)[1] for test in feature['production_tests']},expected)
            self.assertEqual(len(feature['production_tests']),3)
            self.assertTrue(all(test.startswith('test_player_combat_yihua_huajian.py::HuajianPlayerTests::')
                                for test in feature['production_tests']))
        path=ROOT/'static/skill_semantics/test_player_combat_yihua_huajian.py'
        tree=ast.parse(path.read_text('utf8'))
        cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='HuajianPlayerTests')
        methods={node.name for node in cls.body if isinstance(node,ast.FunctionDef)}
        self.assertTrue({test.rsplit('::',1)[1] for test in root['features'][0]['production_tests']}<=methods)
        source=matrix['sources']['static/skill_semantics/test_player_combat_yihua_huajian.py']
        raw=path.read_bytes()
        self.assertEqual(source,dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))
        for name in ('native_player_combat_yihua_huajian.py','native_player_combat_incoming.py',
                     'native_career_incoming.py'):
            raw=(ROOT/name).read_bytes()
            self.assertEqual(matrix['sources'][name],dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))

    def test_wudu_extra_recovery_links_current_delegation_and_owner_tests(self):
        matrix=self.read('wudu_full_feature_matrix.json')
        feature=next(row for row in matrix['features'] if row['feature_id']=='soul.restore_bonus')
        self.assertEqual(feature['test'],
            'static/skill_semantics/test_wudu_mechanics.py::WuduTests.test_boss_or_player_extra_recovery_is_passed_to_the_tracking_owner')
        tests=feature['production_tests']
        self.assertEqual(len(tests),2)
        for test_id in tests:
            module,klass,method=test_id.rsplit('.',2)
            path=ROOT/Path(*module.split('.')).with_suffix('.py')
            tree=ast.parse(path.read_text('utf8'))
            cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==klass)
            self.assertIn(method,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)],test_id)

    def test_wudu_shaqi_and_pojun_critical_rows_match_real_entry_evidence(self):
        matrix=self.read('wudu_full_feature_matrix.json')
        rows={row['feature_id']:row for row in matrix['features']}
        expected={
            'soul.shaqi':(
                'test_shaqi_real_role_speed_and_external_factor_are_single_and_condition_bound',
                'test_shaqi_actual_primary_damage_is_one_point_one_times_under_same_rng',
                'test_shaqi_actual_tracking_soul_damage_is_one_point_one_times_once'),
            'knack.50604':(
                'test_kuang_pojun_actual_drinking_hits_neighbours_and_attack_expires_at_twenty_seconds',
                'test_kuang_pojun_external_attack_changes_actual_damage_and_preserves_critical_rolls',
                'test_kuang_pojun_drinking_threshold_and_refresh_without_stacking',
                'test_kuang_pojun_uses_original_extended_drinking_and_target_exclusion',
                'test_kuang_pojun_area_store_failure_keeps_all_targets_and_retries_once',
                'test_drinking_at_impact_commits_attack_buff_once_after_receiver_retry',
                'test_pojun_drinking_in_league_with_one_enemy_keeps_ally_hp_and_boosts_source'),
            'knack.50802':('test_soul_wuqu_actual_activation_doubles_and_five_second_debuff_excludes_armor',),
            'knack.50804':('test_soul_pojun_actual_burst_damages_nearby_and_infects_unmarked_once',)}
        for feature_id,methods in expected.items():
            row=rows[feature_id]
            self.assertEqual(row['status'],'partial' if feature_id=='knack.50604' else 'offline_verified_production')
            self.assertEqual(row['production_test_count'],len(methods))
            self.assertEqual(len(row['production_tests']),len(methods))
            for test_id,method in zip(row['production_tests'],methods):
                self.assertTrue(test_id.endswith('.'+method))
                module,klass,name=test_id.rsplit('.',2)
                path=ROOT/Path(*module.split('.')).with_suffix('.py')
                tree=ast.parse(path.read_text('utf8'))
                cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==klass)
                self.assertIn(name,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)])
        for path in ('native_career_tick_owner.py','native_career_speed_owner.py',
                     'native_career_damage_modifiers.py','native_career_action_owner.py',
                     'native_wudu_description_source.py',
                     'static/skill_semantics/test_wudu_description_contract.py'):
            self.assertEqual(matrix['source_sha256'][path],hashlib.sha256((ROOT/path).read_bytes()).hexdigest())

    def test_gaibang_matrix_is_only_a_pointer_to_the_current_description_audit(self):
        matrix=self.read('gaibang_feature_matrix.json')
        ready=self.read('gaibang_mechanic_ready.json')
        audit_path=HERE/'gaibang_description_contract_20261202.json'
        audit=self.read(audit_path.name)
        reference=matrix['source_of_truth']
        self.assertEqual(matrix['schema'],'gaibang-feature-matrix-pointer-v1')
        self.assertEqual(matrix['status'],'superseded_by_current_description_contract')
        self.assertTrue(matrix['superseded'])
        self.assertEqual(reference['path'],'static/skill_semantics/gaibang_description_contract_20261202.json')
        self.assertEqual(reference['schema'],audit['schema'])
        self.assertEqual(reference['date'],audit['date'])
        self.assertEqual(reference['sha256'],hashlib.sha256(audit_path.read_bytes()).hexdigest())
        self.assertEqual((matrix['root_count'],matrix['form_count']),(len(audit['roots']),len(audit['knacks'])))
        self.assertEqual(matrix['current_validation'],dict(tests=audit['validation']['tests'],
            passed=audit['validation']['passed'],source_stable=audit['validation']['source_stable']))
        self.assertFalse(matrix['completion']['goal_complete'])
        self.assertEqual(matrix['legacy_snapshot']['status'],'stale_candidate_only')
        self.assertEqual(matrix['legacy_snapshot']['test_count'],61)
        self.assertEqual(ready['source_of_truth'],reference)
        self.assertEqual(ready['status'],matrix['status'])
        self.assertEqual(ready['matrix'],'gaibang_feature_matrix.json')

    def test_contract_references_and_recorded_test_ids_resolve(self):
        trees={}
        for filename in ('taibai_feature_matrix.json','tangmen_feature_matrix.json','wanxiang_full_feature_matrix.json'):
            matrix=self.read(filename);reference=matrix['current_description_contract']
            contract=json.loads((ROOT/reference['path']).read_text('utf8'))
            if 'sha256' in reference:
                self.assertEqual(reference['sha256'],hashlib.sha256((ROOT/reference['path']).read_bytes()).hexdigest())
            self.assertEqual(reference['schema'],contract['schema'])
            self.assertIn('generator_does_not_run_tests',reference['evidence_scope'])
            rows=matrix['roots']+matrix.get('forms',matrix.get('knack_options',[]))
            for row in rows:
                for test_id in row.get('production_tests',[]):
                    module,klass,method=test_id.rsplit('.',2)
                    path=ROOT/Path(*module.split('.')).with_suffix('.py')
                    if path not in trees:trees[path]=ast.parse(path.read_text('utf8'))
                    cls=next(n for n in trees[path].body if isinstance(n,ast.ClassDef) and n.name==klass)
                    self.assertIn(method,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)],test_id)
        xueyi=self.read('xueyi_feature_matrix.json')
        fusion=xueyi['fusion_effects'][0]
        self.assertEqual((fusion['target_spell_id'],fusion['serial_id']),(11144070,25))
        self.assertEqual(fusion['implementation'],'offline_production_npc_sequence_and_aim_verified')
        self.assertIn('0.2 multiplier',fusion['remaining_boundaries'][0])
        self.assertIn('0.5 incoming multiplier',fusion['verified_scope'])
        self.assertEqual(xueyi['feature_rows'],sum(len(r['features']) for r in xueyi['roots'])+
            len(xueyi['knack_options'])+len(xueyi['fusion_effects']))
        for path in ('static/skill_semantics/build_xueyi_feature_matrix.py','native_xueyi_fusion.py',
                     'native_career_sister_incoming.py','static/skill_semantics/test_xueyi_fusion_contract.py'):
            self.assertEqual(xueyi['sources'][path]['sha256'],hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
        test_id=fusion['test'];module,klass,method=test_id.rsplit('.',2)
        path=ROOT/Path(*module.split('.')).with_suffix('.py')
        if path not in trees:trees[path]=ast.parse(path.read_text('utf8'))
        cls=next(n for n in trees[path].body if isinstance(n,ast.ClassDef) and n.name==klass)
        self.assertIn(method,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)],test_id)
        autonomous=next(row for row in xueyi['fusion_effects'] if row['target_spell_id']==11144068)
        self.assertEqual(autonomous['serial_id'],12)
        self.assertEqual(autonomous['implementation'],'offline_production_tick_target_store_ack_verified')
        self.assertIn('actually delivered',autonomous['verified_scope'])
        self.assertTrue(all(path in xueyi['sources'] for path in (
            'native_xueyi_autonomous.py','native_xueyi_autonomous_image.py',
            'static/skill_semantics/test_xueyi_autonomous_image.py')))
        for path in ('native_xueyi_autonomous.py','native_xueyi_autonomous_image.py',
                     'static/skill_semantics/test_xueyi_autonomous_image.py'):
            self.assertEqual(xueyi['sources'][path]['sha256'],hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
        for evidence in autonomous['production_tests']:
            module,klass,method=evidence.rsplit('.',2)
            path=ROOT/Path(*module.split('.')).with_suffix('.py')
            if path not in trees:trees[path]=ast.parse(path.read_text('utf8'))
            cls=next(n for n in trees[path].body if isinstance(n,ast.ClassDef) and n.name==klass)
            self.assertIn(method,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)],evidence)

    def test_taibai_closed_neixi_does_not_close_player_or_client_effects(self):
        matrix=self.read('taibai_feature_matrix.json')
        self.assertEqual((len(matrix['roots']),len(matrix['forms'])),(13,18))
        self.assertEqual(sum(len(r['features']) for r in matrix['roots']+matrix['forms']),82)
        self.assertEqual(matrix['current_description_contract']['feature_count'],82)
        self.assertFalse(matrix['current_description_contract']['full_career_complete'])
        roots={r['root']:r for r in matrix['roots']};forms={r['group']:r for r in matrix['forms']}
        tianfeng=roots[16101001]
        verified=tianfeng['supplemental_verification']['tianfeng_original_chain_control']
        self.assertEqual(verified,matrix['tianfeng_original_chain_control_verification'])
        self.assertEqual(verified['continuation_ms'],[667,433,533,767])
        self.assertEqual(verified['defender_status_ms'],
                         [{'1005':ms,'1049':ms} for ms in (1000,900,1000,1200,1200)])
        self.assertEqual(verified['local_final_airborne_ms'],800)
        proof=verified['report']
        self.assertEqual(proof['sha256'],hashlib.sha256((ROOT/proof['path']).read_bytes()).hexdigest())
        effects={f['feature']:f for f in tianfeng['features']}
        public_groups=tianfeng['supplemental_verification']['tianfeng_public_groups']
        self.assertEqual(public_groups,matrix['tianfeng_public_groups_verification'])
        self.assertEqual(public_groups['group_0_ms_by_stage'],[667,433,533,767,1450])
        self.assertEqual(public_groups['final_group_9_ms'],800)
        self.assertEqual(effects['five_original_stages']['remaining_boundaries'],[public_groups['boundary']])
        proof=public_groups['report']
        self.assertEqual(proof['sha256'],hashlib.sha256((ROOT/proof['path']).read_bytes()).hexdigest())
        receipt=tianfeng['supplemental_verification']['tianfeng_shared_defender_receipt']
        self.assertEqual(receipt,matrix['tianfeng_shared_defender_receipt_verification'])
        self.assertIn('test_shared_tianfeng_refresh_uses_actual_receiver_acceptance',
                      [method.rsplit('.',1)[-1] for method in receipt['test_ids']])
        proof=receipt['report']
        self.assertEqual(proof['sha256'],hashlib.sha256((ROOT/proof['path']).read_bytes()).hexdigest())
        eagle=tianfeng['supplemental_verification']['tianfeng_fifth_eagle']
        self.assertEqual(eagle,matrix['tianfeng_fifth_eagle_verification'])
        self.assertEqual(eagle['local_airborne_ms'],800)
        self.assertIn('test_original_eagle_uses_fifth_float_and_clears_its_native_statuses',
                      [method.rsplit('.',1)[-1] for method in eagle['test_ids']])
        proof=eagle['report']
        self.assertEqual(proof['sha256'],hashlib.sha256((ROOT/proof['path']).read_bytes()).hexdigest())
        actor=tianfeng['supplemental_verification']['tianfeng_original_actor_states']
        self.assertEqual(actor,matrix['tianfeng_original_actor_states_verification'])
        self.assertEqual(actor['ordinary_bind_ms'],[900,833,800,1000,1600])
        self.assertEqual(actor['ordinary_combo_ms'],[903,833,800,1000,1600])
        self.assertTrue(any(method.endswith('.test_actual_tianfeng_actor_combo_is_interrupted_by_committed_rumeng')
                            for method in actor['test_ids']))
        proof=actor['report']
        self.assertEqual(proof['sha256'],hashlib.sha256((ROOT/proof['path']).read_bytes()).hexdigest())
        self.assertEqual(effects['suppression_then_final_airborne']['remaining_boundaries'],verified['boundaries'][:1])
        self.assertFalse(roots[16111001]['remaining_boundaries'])
        self.assertIn('独立内息池240',roots[16111001]['production_result'])
        defense=next(f for f in roots[16109001]['features'] if f['feature']=='player_external_defense_minus10percent15sec')
        self.assertEqual(defense['actual_runtime_status'],
                         'duel_and_public_guildwar_followup_defense_consumer_verified_client_open')
        self.assertIn(
            'static.skill_semantics.test_player_combat_taibai_poxue.TaibaiPoxuePlayerTests.test_other_player_followup_attack_uses_committed_external_defense',
            defense['production_tests'])
        self.assertEqual(defense['remaining_boundaries'],
                         ['双连接切磋受方Store及公共帮战第三方后续攻击外防消费已覆盖；其他PvP模式和客户端外防表现未验收。'])
        qinggong=next(f for f in roots[16109001]['features'] if f['feature']=='slow30_disable_qinggong_control3sec')
        self.assertEqual(qinggong['actual_runtime_status'],
                         'npc_and_duel_player_speed_lightness_control_output_verified_client_open')
        self.assertEqual(qinggong['remaining_boundaries'],
                         ['双连接切磋减速包、轻功拒绝与到期恢复、禁控制但保留伤害已覆盖；其他PvP模式及客户端实际移动、轻功和控制动作未验收。'])
        canglong=roots[16103001]
        self.assertIn('沿施法方向后移200厘米',canglong['production_result'])
        self.assertIn('施法者获得800毫秒定身',canglong['production_result'])
        bind=canglong['supplemental_verification']['canglong_attacker_bind']
        self.assertEqual((bind['buff'],bind['duration_ms']),(1002,800))
        self.assertIn('test_canglong_whiff_bind_starts_after_forward_store_once',
                      [t.rsplit('.',1)[-1] for t in bind['test_ids']])
        area=canglong['supplemental_verification']['canglong_original_area']
        self.assertIn('test_empty_selection_uses_shifted_rectangle_at_both_boundaries',
                      [t.rsplit('.',1)[-1] for t in area['test_ids']])
        defender=canglong['supplemental_verification']['canglong_defender']
        self.assertEqual(defender['buff_durations_ms'],{'1004':900,'1005':1000})
        self.assertEqual(defender,matrix['canglong_defender_verification'])
        self.assertIn('test_canglong_eagle_uses_original_clear_after_unblocked_hit',
                      [t.rsplit('.',1)[-1] for t in defender['test_ids']])
        self.assertIn('test_shared_canglong_control_starts_at_receiver_store',
                      [t.rsplit('.',1)[-1] for t in defender['test_ids']])
        forward=canglong['supplemental_verification']['canglong_shared_forward']
        self.assertEqual(forward,matrix['canglong_shared_forward_verification'])
        self.assertEqual((forward['simulated_store_delay_ms'],forward['distance_cm']),(1250,1700))
        self.assertEqual(forward['forward_count'],1)
        pojun_canglong=forms[16103300]
        prep=pojun_canglong['supplemental_verification']['canglong_pojun_return_preparation']
        self.assertEqual(prep,matrix['canglong_pojun_return_preparation_verification'])
        self.assertEqual((prep['return_packet_before_ms'],prep['return_packet_after_ms']),(1100,800))
        self.assertEqual(prep['original_second_animation_ms'],300)
        return_feature=next(f for f in pojun_canglong['features'] if f['feature']=='return_to_saved_origin')
        self.assertEqual(return_feature['actual_runtime_status'],
                         'npc_public_shared_and_duel_return_preparation_verified_client_open')
        self.assertIn('test_changed_native_pose_discards_prefetched_return_geometry',
                      [t.rsplit('.',1)[-1] for t in return_feature['production_tests']])
        features={f['feature']:f for f in forms[16103100]['features']}
        self.assertIn('dingli_damage_plus50percent',features)
        self.assertNotIn('rush_plus300cm',features)
        wuqu=forms[16103100]['supplemental_verification']['canglong_wuqu_original_motion']
        self.assertEqual(wuqu['distance_cm'],{'ordinary':1700,'wuqu':1700})
        followup=features['original_shorter_gcd']
        self.assertEqual(followup['actual_runtime_status'],'public_and_dungeon_followup_gcd_verified_client_open')
        self.assertEqual({t.rsplit('.',1)[-1] for t in followup['production_tests']},{
            'test_canglong_shared_group_packet_and_followup_boundaries',
            'test_canglong_failed_payment_and_replay_do_not_start_or_extend_groups',
            'test_public_canglong_wuqu_releases_fenglei_at_four_hundred_ms'})
        pojun=forms[16113300]['features']
        self.assertEqual([f['actual_runtime_status'] for f in pojun],
                         ['duel_and_public_player_hit_range_damage_and_armor_verified_client_open']*4)
        self.assertTrue(all('公共帮战真人范围' in f['remaining_boundaries'][0] for f in pojun))
        reach = next(f for f in pojun if f['feature']=='original_range_additions')
        self.assertIn('test_public_pojun_both_stages_use_original_offset_and_additive_reach',
                      [t.rsplit('.',1)[-1] for t in reach['production_tests']])
        rain=roots[16113001]
        self.assertIn('首式按原施放回调获得1剑意', rain['production_result'])
        self.assertIn('yuluo_original_selection', rain['supplemental_verification'])
        self.assertIn('test_actual_yuluo_pojun_original_range_additions_on_both_inputs',
                      [t.rsplit('.',1)[-1] for t in forms[16113300]['production_tests']])
        self.assertEqual(forms[16113300]['actual_runtime_status'],
                         'duel_and_public_player_hit_range_damage_and_armor_verified_client_open')
        self.assertEqual([f['feature'] for f in forms[16112200]['features']],['nearby_threat_reduce'])
        self.assertIn('general_scope_open',forms[16112200]['features'][0]['actual_runtime_status'])
        self.assertTrue(any(t.endswith('.test_yanhui_qisha_has_no_speed_change_and_preserves_threat_request')
                            for t in forms[16112200]['production_tests']))

    def test_tangmen_materialized_roots_and_rule_only_forms_stay_distinct(self):
        matrix=self.read('tangmen_feature_matrix.json');roots={r['root']:r for r in matrix['roots']}
        self.assertEqual((matrix['root_count'],matrix['knack_count']),(13,18))
        for sid in (14103001,14113001,14119001):
            feature=roots[sid]['features'][-1]
            self.assertEqual(feature['implementation'],'offline_production_scope_verified')
            self.assertFalse(feature['owner_materialization_required'])
        injury=roots[14101001]['features'][1]
        self.assertEqual(injury['implementation'],'offline_duel_hit_and_miss_receiver_paths_verified')
        self.assertFalse(injury['owner_materialization_required'])
        self.assertFalse(injury['live_validated'])
        xingyu_tests={
            'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_tangmen_xingyu_three_inputs_commit_and_only_first_applies_injury',
            'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_tangmen_xingyu_requires_both_same_cast_coattack_and_hit'}
        self.assertEqual(set(injury['production_tests']),xingyu_tests)
        self.assertTrue(xingyu_tests.issubset(set(roots[14101001]['production_tests'])))
        self.assertTrue(all('test_tangmen_xingyu_first_coattack_commits_receiver_injury_with_hp_once' not in test
            for test in roots[14101001]['production_tests']))
        self.assertEqual(roots[14101001]['features'][0]['implementation'],
            'three_original_stages_duel_verified_low_air_client_open')
        consumers=set(roots[14101001]['production_consumers'])
        self.assertTrue({'native_career_manual_groups.py','native_player_combat_service.py',
            'native_player_combat_damage.py','native_player_combat_skills.py'}.issubset(consumers))
        boundaries=' '.join(roots[14101001]['remaining_boundaries'])
        self.assertIn('其他PvP模式未接入',boundaries)
        self.assertIn('受击动画未现场验收',boundaries)
        self.assertTrue(any('其他PvP模式未接入' in item and '双连接切磋' in item
            for item in matrix['boundaries']))
        for form in matrix['knack_options']:
            if all('.test_tangmen_mechanics.' in t for t in form['production_tests']):
                self.assertIn('production_specific_evidence_open',form['implementation'])
                self.assertTrue(form['remaining_boundaries'])
        bind_qisha=next(row for row in matrix['knack_options']if row['knack_id']==42703)
        self.assertIn('只能对非玩家目标使用',bind_qisha['original_detailed'])
        self.assertIn('提高自身对其伤害30%',bind_qisha['original_detailed'])
        self.assertEqual(bind_qisha['implementation'],'offline_owner_only_npc_bonus_and_player_rejection_verified')
        self.assertTrue({
            'static.skill_semantics.test_tangmen_bind_shared.TangmenBindSharedTests.test_binding_tangmen_quote_and_actual_hp_apply_one_factor',
            'static.skill_semantics.test_tangmen_bind_player.TangmenBindPlayerTests.test_qisha_rejects_player_before_transfer_and_subsequent_damage_has_no_bonus',
        }.issubset(bind_qisha['production_tests']))
        self.assertTrue({'native_tangmen_bind_shared.py','native_player_combat_tangmen_bind.py'
            }.issubset(bind_qisha['production_consumers']))
        self.assertIn('真人受方拒绝七杀',bind_qisha['remaining_boundaries'][0])
        self.assertFalse(bind_qisha['live_validated'])

    def test_wanxiang_canonical_text_and_partial_player_evidence_remain_explicit(self):
        matrix=self.read('wanxiang_full_feature_matrix.json');contract=self.read('wanxiang_description_contract_20261108.json')
        canonical={r['knack_id']:r for r in contract['knacks']}
        self.assertEqual((matrix['root_count'],matrix['current_form_count'],matrix['feature_count']),(21,18,68))
        self.assertNotIn('PURE_CANDIDATE',matrix['status'])
        for form in matrix['forms']:
            self.assertEqual(form['description_original'],canonical[form['knack_id']]['description'])
            self.assertFalse(form['full_effect_implemented'])
            self.assertFalse(form['original_native_effect_complete'])
            if form['knack_id'] in (63102,63204,63502,63604):
                self.assertIn('production_player_source_open',form['status'])
        features={f['feature']:f for f in matrix['features']}
        self.assertIn('client_acceptance_open',features['zong.air']['status'])
        self.assertIn('native_rank_encoding_open',features['ranqing.rank']['status'])
        for feature in matrix['features']:
            self.assertEqual(feature['production_observation_scope'],'root_cast')
            self.assertEqual(feature['production_observation']['root'],feature['root'])
            self.assertNotIn('production_evidence_attached',feature['status'])
        for form in matrix['forms']:
            self.assertEqual(form['production_observation_scope'],'form_cast')

    def test_wanxiang_paid_player_guard_and_fifth_evidence_keep_remaining_boundaries(self):
        matrix=self.read('wanxiang_full_feature_matrix.json')
        evidence=matrix['independent_player_production_evidence']
        module='static.skill_semantics.test_wanxiang_player_counter_production'
        prefix=module+'.WanxiangPlayerCounterTests.'
        expected={prefix+name for name in(
            'test_paid_successful_block_counter_applies_once_and_counts_settled_player',
            'test_original_receiver_store_failure_has_no_counter_until_retry',
            'test_counter_target_store_failure_retries_same_request_once',
            'test_unpaid_guard_cannot_produce_free_counter',
            'test_actual_miss_does_not_counter_or_grant_shenyun',
            'test_pojun_real_contact_scales_only_the_confirmed_player',
            'test_pojun_real_battlefield_counter_scales_from_two_settled_player_contacts',
            'test_rear_attack_does_not_trigger_guard_counter',
            'test_expired_guard_does_not_trigger_counter')}
        self.assertEqual((evidence['test_count'],set(evidence['tests'])),(9,expected))
        boundary_test=prefix+'test_fourth_guard_success_routes_auto_guizhen_through_settled_player_contact'
        self.assertEqual(evidence['boundary_test_count'],1)
        self.assertEqual(evidence['boundary_tests'],[boundary_test])
        self.assertEqual(evidence['boundary_evidence_scope'],
                         'fourth_guard_automatic_guizhen_and_new_manual_paid_fifth_cast_are_source_bound_and_settled')
        self.assertNotIn(boundary_test,evidence['tests'])
        tree=ast.parse((ROOT/Path(*module.split('.')).with_suffix('.py')).read_text('utf8'))
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef)
                   and n.name=='WanxiangPlayerCounterTests')
        actual={prefix+n.name for n in klass.body if isinstance(n,ast.FunctionDef)
                and n.name.startswith('test_')}
        self.assertEqual(expected|{boundary_test},actual)
        self.assertIn('matrix generator does not run tests',evidence['test_execution'])
        self.assertIn('historical reports without current source-stability proof',evidence['test_execution'])
        self.assertIn('independent_original_attack_current_regression',evidence['test_execution'])
        self.assertEqual(evidence['reported_suite_test_count'],34)
        self.assertFalse(evidence['source_stable_current_regression_verified'])
        self.assertFalse(evidence['live_validated'])
        self.assertNotIn('source_before',evidence)
        self.assertNotIn('source_after',evidence)
        stable=evidence['source_stable_multiplayer_test']
        self.assertEqual(stable['test'],prefix+'test_pojun_real_battlefield_counter_scales_from_two_settled_player_contacts')
        self.assertEqual(stable['result'],'historical_report_passed')
        self.assertFalse(stable['source_stable'])
        self.assertEqual(stable['source_count'],len(matrix['sources']))
        self.assertIsNone(stable['source_manifest_before_sha256'])
        self.assertIsNone(stable['source_manifest_after_sha256'])
        manifest=matrix['sources']
        current_manifest={path:dict(bytes=(ROOT/path).stat().st_size,
            sha256=hashlib.sha256((ROOT/path).read_bytes()).hexdigest())for path in manifest}
        self.assertEqual(manifest,current_manifest)
        regression=matrix['independent_original_attack_current_regression']
        self.assertEqual(regression['path'],'static/skill_semantics/wanxiang_current_specialist_evidence.json')
        focused=json.loads((ROOT/regression['path']).read_text('utf8'))
        self.assertEqual(focused['schema'],'wanxiang-focused-source-bound-regression-v1')
        self.assertEqual(focused['suite'],'static.skill_semantics.test_wanxiang_original_attack_knacks')
        self.assertEqual(regression['result'],'passed')
        self.assertEqual((focused['result'],focused['source_stable']),('passed',True))
        self.assertEqual(set(focused['source_hashes']),set(current_manifest))
        is_current=focused['source_hashes']==current_manifest
        self.assertEqual(regression['current_source_stable'],is_current)
        if is_current:
            self.assertEqual(regression['evidence'],focused)
            self.assertIn('CURRENT_ORIGINAL_ATTACK_SUITE_SOURCE_STABLE',matrix['status'])
        else:
            self.assertIsNone(regression['evidence'])
            self.assertIn('ORIGINAL_ATTACK_SUITE_CURRENT_SOURCE_REVALIDATION_REQUIRED',matrix['status'])
            self.assertNotIn('CURRENT_ORIGINAL_ATTACK_SUITE_SOURCE_STABLE',matrix['status'])
        manifest_sha256=hashlib.sha256(json.dumps(focused['source_hashes'],sort_keys=True,
            separators=(',',':')).encode()).hexdigest()
        self.assertEqual(focused['source_manifest_before_sha256'],manifest_sha256)
        self.assertEqual(focused['source_manifest_after_sha256'],manifest_sha256)
        focused_tree=ast.parse((ROOT/Path(*focused['suite'].split('.')).with_suffix('.py')).read_text('utf8'))
        focused_tests={focused['suite']+'.'+owner.name+'.'+test.name
            for owner in focused_tree.body if isinstance(owner,ast.ClassDef)
            for test in owner.body if isinstance(test,ast.FunctionDef)and test.name.startswith('test_')}
        self.assertEqual((focused['test_count'],len(focused_tests)),(17,17))
        self.assertEqual(set(focused['test_ids']),focused_tests)
        self.assertTrue(focused_tests.isdisjoint(expected|{boundary_test}))
        manual_test=module+'.WanxiangPaidManualFifthTests.test_fourth_guard_then_paid_manual_fifth_uses_new_cast_and_settles_once'
        manual=matrix['independent_paid_manual_fifth_evidence']
        self.assertEqual(manual['test'],manual_test)
        self.assertEqual(manual['status'],
                         'historical_offline_paid_cast_report_source_stability_unverified_native_animation_open')
        self.assertFalse(manual['source_stable_current_regression_verified'])
        self.assertFalse(manual['live_validated'])
        self.assertEqual(manual['source_count'],len(manifest))
        self.assertIsNone(manual['source_manifest_before_sha256'])
        self.assertIsNone(manual['source_manifest_after_sha256'])
        self.assertIn('does not run the full matrix suite',manual['test_execution'])
        self.assertNotIn(manual_test,focused_tests)
        manual_klass=next(n for n in tree.body if isinstance(n,ast.ClassDef)
                         and n.name=='WanxiangPaidManualFifthTests')
        self.assertIn(manual_test.rsplit('.',1)[1],
                      {n.name for n in manual_klass.body if isinstance(n,ast.FunctionDef)})
        features={f['feature']:f for f in matrix['features']}
        for name in ('guard.start','guard.counter','guard.shenyun'):
            feature=features[name]
            self.assertEqual(set(feature['independent_player_production_tests']),expected)
            self.assertTrue(feature['player_runtime_subset_verified'])
            self.assertFalse(feature['runtime_verified'])
            self.assertEqual(feature['production_observation_scope'],'root_cast')
            self.assertIn('current_source_stability_unverified',
                          feature['independent_player_evidence_status'])
        for name in ('guard.strong','guard.mobility','guard.guizhen','guard.fourpoints'):
            self.assertNotIn('independent_player_production_tests',features[name])
            self.assertFalse(features[name]['runtime_verified'])
        self.assertEqual(features['guard.guizhen']['independent_player_boundary_tests'],[boundary_test])
        self.assertEqual(features['guard.guizhen']['independent_player_boundary_status'],
                         'historical_auto_guizhen_and_manual_paid_fifth_player_route_reports_source_stability_unverified_native_animation_open')
        self.assertEqual(features['guard.guizhen']['independent_paid_fifth_player_test'],manual_test)
        self.assertEqual(features['guard.guizhen']['independent_paid_fifth_status'],
                         'historical_paid_manual_fifth_player_route_report_source_stability_unverified_native_animation_open')
        forms={f['knack_id']:f for f in matrix['forms']}
        pojun=forms[63404]
        self.assertEqual(pojun['independent_player_production_tests'],
                         [prefix+'test_pojun_real_contact_scales_only_the_confirmed_player',
                          prefix+'test_pojun_real_battlefield_counter_scales_from_two_settled_player_contacts'])
        self.assertEqual(pojun['status'],
                         'reported_player_counter_two_settled_contacts_and_paid_manual_fifth_verified')
        self.assertEqual(pojun['independent_paid_fifth_player_test'],manual_test)
        self.assertFalse(pojun['full_effect_implemented'])
        boundaries=' '.join(pojun['independent_player_remaining_boundaries'])
        self.assertIn('倍率1.1',boundaries)
        self.assertIn('其他PvP模式、更高人数',boundaries)
        self.assertIn('手动付款第五式均已验证来源绑定真人接触/伤害结算',boundaries)
        self.assertIn('原生控制动画仍开放',boundaries)
        self.assertIn('七杀按原文仅命中非玩家',boundaries)
        for knack in (63402,63403):
            self.assertNotIn('independent_player_production_tests',forms[knack])
        self.assertFalse(any(gap.startswith('敌对玩家真实HP/浮空/人数等生产来源缺失')
                             for gap in matrix['remaining_gaps']))
        path='static/skill_semantics/test_wanxiang_player_counter_production.py'
        self.assertEqual(matrix['sources'][path]['sha256'],
                         hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
        qisha=matrix['independent_qisha_nonplayer_target_evidence']
        qisha_module='static.skill_semantics.test_wanxiang_guard_qisha_target_boundary'
        qisha_selection_test=(qisha_module+'.WanxiangQishaTargetSelectionTests.'
                              'test_canonical_nonplayer_only_form_selects_npc_from_mixed_roster')
        npc_module='static.skill_semantics.test_wanxiang_original_core_knacks.OriginalCoreKnackTests.'
        npc_tests=[npc_module+'test_guard_qisha_actual_npc_direct_area_spends_all_points_monotonically',
                   npc_module+'test_guard_qisha_failed_store_does_not_spend_or_damage']
        self.assertEqual(qisha['description'],
            '七杀：可以直接原地施放四象归真，伤害范围扩大，但仅会命中非玩家目标。施放时会清空神韵，消耗越多神韵造成的伤害越高。')
        self.assertEqual(qisha['tests'],[qisha_selection_test,*npc_tests])
        self.assertEqual(qisha['test_count'],3)
        self.assertEqual(qisha['result'],'historical_report_passed')
        self.assertFalse(qisha['source_stable'])
        self.assertIsNone(qisha['source_manifest_before_sha256'])
        self.assertIsNone(qisha['source_manifest_after_sha256'])
        self.assertTrue(focused_tests.isdisjoint(qisha['tests']))
        self.assertFalse(qisha['player_damage_route_claimed'])
        self.assertFalse(qisha['client_validated'])
        self.assertEqual(qisha['source_behavior'],
            'native_wanxiang_original_core_knacks._targets(d, 800, players=False) selects non-player targets only')
        core_qisha=matrix['independent_core_qisha_npc_damage_evidence']
        core_test=(npc_module+'test_core_qisha_actual_npc_damage_multiplier_through_entry')
        self.assertEqual(core_qisha['description'],
            '墨点乾坤·七杀：持续期间自身对非玩家目标伤害提高15%，对玩家目标伤害降低100%。')
        self.assertEqual(core_qisha['tests'],[core_test])
        self.assertEqual(core_qisha['test_count'],1)
        self.assertEqual(core_qisha['result'],'historical_report_passed')
        self.assertIn('damage ratio was 1.15',core_qisha['verified_scope'])
        self.assertFalse(core_qisha['player_damage_route_claimed'])
        self.assertFalse(core_qisha['client_validated'])
        self.assertFalse(core_qisha['source_stable'])
        self.assertEqual(core_qisha['source_count'],len(manifest))
        self.assertIsNone(core_qisha['source_manifest_before_sha256'])
        self.assertIsNone(core_qisha['source_manifest_after_sha256'])
        self.assertNotIn(core_test,focused_tests)
        self.assertEqual(forms[63603]['independent_npc_damage_test'],core_test)
        self.assertIn('mixed player/NPC offline roster proposed the NPC only',qisha['verified_scope'])
        self.assertIn('Store-failure rollback',qisha['verified_scope'])
        self.assertEqual(qisha['source_count'],len(matrix['sources']))
        for source in qisha['source_paths']:
            self.assertEqual(matrix['sources'][source]['sha256'],
                             hashlib.sha256((ROOT/source).read_bytes()).hexdigest())
        for test_id in qisha['tests']:
            test_module,test_class,test_method=test_id.rsplit('.',2)
            test_tree=ast.parse((ROOT/Path(*test_module.split('.')).with_suffix('.py')).read_text('utf8'))
            test_owner=next(node for node in test_tree.body
                            if isinstance(node,ast.ClassDef) and node.name==test_class)
            self.assertIn(test_method,[node.name for node in test_owner.body
                                       if isinstance(node,ast.FunctionDef)],test_id)

    def test_shaolin_qisha_matrix_matches_current_text_and_two_stage_rule(self):
        matrix=self.read('shaolin_full_feature_matrix.json')
        self.assertEqual(matrix['status'],'partial_offline_description_verified_with_open_boundaries')
        verified={f['feature']:f for f in matrix['features'] if f['runtime_verified']}
        self.assertEqual(set(verified),{
            'basic.chain','basic.zen','basic.cd','basic.area','stance.gates','stance.toggle','stance.battle','stance.drain',
            'bodhi.first',
            'bodhi.followup','bodhi.elite','bodhi.enhance','bodhi.execute','dash.damage','dash.area','dash.longzhu',
            'dash.air','luohan.air','mirror.air','ash.air','ferry.air',
            'luohan.first','luohan.stance','wusheng.stance','luohan.second','luohan.area','king.damage','king.area','king.cd','king.armor','array.protection','mirror.cleanse','mirror.retreat',
            'mirror.stance','hear.cleanse','hear.knockback','hear.zen','hear.stance',
            'array.periodic','ash.chain','ash.rush','ash.longzhu','ferry.chain','wusheng.stats',
            'wusheng.once','wusheng.zen','xp.damage','xp.stance','passive.scaling','passive.defense',
            'knack.59102','knack.59103','knack.59104','knack.59302','knack.59303',
            'knack.59304','knack.59502','knack.59503','knack.59504','knack.59702','knack.59703','knack.59704','knack.59902',
            'knack.59903','knack.59904','knack.60002','knack.60003','knack.60004','shenbing.delegate'})
        self.assertEqual(matrix['runtime_verified_feature_count'],len(verified))
        self.assertEqual(matrix['new_pure_feature_count'],0)
        self.assertEqual(matrix['new_pure_feature_count'],
            sum(f['owner']=='new' and not f['runtime_verified'] for f in matrix['features']))
        area=verified['basic.area']
        self.assertEqual(area['description'],'前方区域范围伤害')
        self.assertEqual(area['status'],'offline_entry_path_verified')
        self.assertEqual(area['integration_tests'],[
            'ShaolinAreaTests.test_basic_original_entry_hits_each_front_area_target_once_per_phase'])
        qisha=verified['knack.59703']
        self.assertEqual(qisha['description'],'七杀：对霸体目标双倍伤害')
        self.assertEqual(qisha['status'],'offline_entry_path_verified')
        self.assertTrue(qisha['runtime_verified'])
        self.assertEqual(len(qisha['integration_tests']),2)
        self.assertIn('first and second',qisha['verified_scope'].lower())
        stance=verified['stance.gates']
        self.assertEqual(stance['status'],'offline_entry_path_verified')
        self.assertEqual(len(stance['integration_tests']),2)
        self.assertIn('110100 Buff',stance['verified_scope'])
        hear=verified['hear.knockback']
        self.assertEqual(hear['status'],'offline_entry_path_verified')
        self.assertEqual(len(hear['integration_tests']),4)
        self.assertIn('target owner Store',hear['verified_scope'])
        self.assertFalse(any('four' in gap.lower() or 'radius' in gap.lower()
            for gap in matrix['explicit_remaining_gaps']))

    def test_shaolin_matrix_links_all_recorded_evidence_without_claiming_a_fresh_run(self):
        matrix=self.read('shaolin_full_feature_matrix.json')
        wusheng_old='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_wusheng_wuqu_actual_cd_reduces2seconds_once_and_failed_store_preserves_retry'
        wusheng_current='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_wusheng_wuqu_actual_cd_reduces5seconds_once_and_failed_store_preserves_retry'
        wusheng_report='static/skill_semantics/shaolin_wusheng_wuqu_supplemental_contract_20261125.json'
        reference=matrix['description_contract']
        contract_path=ROOT/reference['path']
        contract=json.loads(contract_path.read_text('utf8'))
        recorded=set(contract['validation']['unique_test_ids'])
        supplemental=matrix['supplemental_evidence']
        self.assertEqual({x['path']for x in supplemental},{
            'static/skill_semantics/shaolin_followup_settlement_supplemental_contract_20261123.json',
            'static/skill_semantics/shaolin_npc_control_supplemental_contract_20261123.json',
            'static/skill_semantics/shaolin_bodhi_supplemental_contract_20261123.json',
            wusheng_report,
            'static/skill_semantics/shaolin_stance_supplemental_contract_20261123.json',
            'static/skill_semantics/shaolin_air_supplemental_contract_20261123.json',
            'static/skill_semantics/shaolin_remaining_entry_supplemental_contract_20261123.json',
            'static/skill_semantics/shaolin_bodhi_window_supplemental_contract_20261123.json'})
        extra_recorded=set()
        reports={}
        for supplement_ref in supplemental:
            supplement_path=ROOT/supplement_ref['path']
            supplement=json.loads(supplement_path.read_text('utf8'))
            current=set(supplement['validation']['unique_test_ids'])
            self.assertEqual(supplement_ref['sha256'],hashlib.sha256(supplement_path.read_bytes()).hexdigest())
            self.assertEqual((supplement_ref['schema'],supplement_ref['date']),
                (supplement['schema'],supplement['date']))
            self.assertTrue(supplement['validation']['passed'])
            self.assertTrue(supplement['validation']['source_stable'])
            self.assertEqual((supplement_ref['tests'],supplement_ref['passed'],supplement_ref['source_stable_when_run']),
                (supplement['validation']['tests'],True,True))
            self.assertEqual(set(supplement_ref['unique_test_ids']),current)
            self.assertIn('not part of the historical263-test contract',supplement_ref['evidence_scope'])
            tracked=set(supplement['source_after'])&set(matrix['sources'])
            changed={path for path in tracked
                if matrix['sources'][path]['sha256']!=supplement['source_after'][path]}
            self.assertEqual(set(supplement_ref['source_changes_since_run'])&tracked,changed)
            self.assertTrue(set(supplement_ref['source_changes_since_run'])<=set(supplement['source_after']))
            if supplement['schema']=='shaolin-followup-settlement-supplemental-contract-v1':
                self.assertFalse(supplement['real_character_modified'])
                self.assertFalse(supplement['goal_complete'])
                self.assertEqual(supplement['followup_identity_policy'],dict(
                    accepted_phase_receipt_seconds=8,bodhi_input_window_seconds=5,
                    luohan_input_window_seconds=3,
                    local_rule='Eight seconds is an offline identity lease for a phase already accepted by Entry; it does not extend either input window.'))
            else:
                self.assertFalse(supplement['historical_contract_overwritten'])
            self.assertFalse(supplement['live_validated'])
            extra_recorded|=current
            reports[supplement_ref['path']]=supplement
        self.assertEqual(len(extra_recorded),41)
        features={f['feature']:f for f in matrix['features']}
        self.assertEqual((matrix['root_count'],matrix['current_form_count'],matrix['feature_count']),(14,18,69))
        self.assertEqual(len(features),69)
        self.assertEqual(matrix['new_feature_count'],62)
        self.assertEqual(reference['sha256'],hashlib.sha256(contract_path.read_bytes()).hexdigest())
        self.assertEqual((reference['schema'],reference['date']),(contract['schema'],contract['date']))
        self.assertIn('generator_does_not_run_tests',reference['evidence_scope'])
        evidence=matrix['recorded_evidence']
        self.assertEqual(evidence['test_execution'],'not run by matrix generator')
        self.assertEqual(evidence['run_date'],contract['date'])
        self.assertEqual((evidence['tests'],evidence['passed'],evidence['source_stable_when_run']),
            (contract['validation']['tests'],contract['validation']['passed'],contract['validation']['source_stable']))
        self.assertIsInstance(evidence['source_changes_since_run'],list)
        superseded=evidence['contract_superseded']
        self.assertEqual(set(superseded),{wusheng_old})
        self.assertEqual(superseded[wusheng_old],dict(feature='knack.60002',
            replacement_test=wusheng_current,previous_cd_reduction_ms=2000,current_cd_reduction_ms=5000,
            reason='60002/11013013 complete long tooltip takes priority over KnackCfg short text; both the long tooltip and original CD field require a 5000 ms reduction.',
            evidence_report=wusheng_report))
        self.assertIn(wusheng_old,recorded)
        self.assertNotIn(wusheng_current,recorded)
        current_wusheng=reports[wusheng_report]
        self.assertEqual(current_wusheng['schema'],'shaolin-wusheng-wuqu-supplemental-contract-v1')
        self.assertEqual(current_wusheng['validation']['tests'],1)
        self.assertEqual(current_wusheng['validation']['unique_test_ids'],[wusheng_current])
        self.assertEqual(current_wusheng['features']['knack.60002']['tests'],[wusheng_current])
        self.assertEqual(features['knack.60002']['production_tests'],[wusheng_current])
        self.assertEqual(features['knack.60002']['evidence_reports'],[wusheng_report])
        self.assertEqual(matrix['original_literal_values']['wusheng_wuqu_cd_ms'],5000)
        rule_tests=[test for f in features.values() for test in f['rule_tests']]
        self.assertEqual(len(rule_tests),62)
        self.assertEqual(set(rule_tests),{test for test in recorded if test.startswith(
            'static.skill_semantics.test_shaolin_mechanics.ShaolinTests.test_feature_')})
        linked={test for f in features.values() for field in ('rule_tests','production_tests','related_tests')
            for test in f[field]}
        self.assertFalse(linked&set(superseded))
        self.assertIn(wusheng_current,linked)
        self.assertTrue(linked.issubset(recorded|extra_recorded))
        companion_tests={'static.dungeons.test_document_control.ControlTests.'+name for name in(
            'test_cliff_or_denied_ground_keeps_damage_and_stagger_without_fake_path',
            'test_committed_knee_blocks_three_stage_jumps_but_allows_ground_skill',
            'test_failed_knee_store_does_not_install_status_or_consume_hit',
            'test_unknown_air_state_never_silently_grants_shock_immunity',
            'test_water_failed_store_keeps_ground_ticket_and_no_stagger_before_retry',
            'test_water_waits_for_ground_then_sends_player_target_path_in_same_hit')}
        self.assertEqual(extra_recorded-linked,companion_tests)
        entry_prefixes=(
            'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.',
            'static.skill_semantics.test_shaolin_description_contract.ShaolinAreaTests.',
            'static.skill_semantics.test_shaolin_description_contract.ShaolinSharedKnockbackTests.')
        historical_expected_entry={test for test in recorded if test.startswith(entry_prefixes)}
        expected_entry=historical_expected_entry-set(superseded)
        old_contract=self.read('shaolin_description_contract_20261122.json')
        historical_entry={test for test in old_contract['validation']['unique_test_ids']
            if test.startswith(entry_prefixes)}
        self.assertEqual((old_contract['date'],old_contract['validation']['tests']),('2026-11-22',263))
        self.assertEqual(len(historical_entry),28)
        self.assertTrue(historical_entry<=expected_entry)
        self.assertEqual(historical_expected_entry-historical_entry,{
            'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_basic_landed_npc_hit_reduces_bodhi_cooldown_when_hp_damage_is_clipped',
            'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_actual_entry_followup_window_closes_at_five_seconds',
            'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_second_actual20percent_execute_doubles_quote_and_forces_critical',
            'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_wuqu_first_actual_entry_launches_target',
            wusheng_old})
        self.assertNotIn(wusheng_current,expected_entry)
        self.assertTrue(expected_entry.issubset(linked))
        self.assertEqual((evidence['rule_effect_tests'],evidence['actual_entry_range_shared_tests']),
            (62,len(expected_entry)))
        trees={}
        for feature in features.values():
            self.assertFalse(feature['live_validated'])
            self.assertTrue(feature['remaining_boundaries'])
            self.assertIn('requires_current_source_revalidation',feature['evidence_status'])
            if feature['runtime_verified']:
                self.assertTrue(feature['production_tests'])
                self.assertEqual(feature['integration_tests'],[test.rsplit('.',2)[1]+'.'+test.rsplit('.',1)[1]
                    for test in feature['production_tests']])
            else:
                self.assertFalse(feature['production_tests'])
                self.assertFalse(feature['integration_tests'])
                self.assertEqual(feature['status'],'pure_candidate_owner_adapter_pending' if feature['owner']=='new'
                    else 'delegated_existing_owner_not_reverified')
            for test_id in feature['production_tests']+feature['related_tests']:
                module,klass,method=test_id.rsplit('.',2)
                path=ROOT/Path(*module.split('.')).with_suffix('.py')
                if path not in trees:trees[path]=ast.parse(path.read_text('utf8'))
                cls=next(n for n in trees[path].body if isinstance(n,ast.ClassDef) and n.name==klass)
                self.assertIn(method,[n.name for n in cls.body if isinstance(n,ast.FunctionDef)],test_id)
        supplemental_features={name:[(path,report['features'][name])for path,report in reports.items()
            if name in report['features']]for report in reports.values()for name in report['features']}
        self.assertEqual(set(supplemental_features),{
            'bodhi.execute','bodhi.enhance','bodhi.followup','luohan.second','wusheng.once',
            'knack.60002','stance.toggle','stance.battle','stance.drain','bodhi.first',
            'knack.59102','knack.59103',
            'dash.air','luohan.air','mirror.air','ash.air','ferry.air',
            'luohan.first','luohan.stance','wusheng.stance','shenbing.delegate',
            'dash.damage','king.damage','king.area','king.armor','array.protection','ash.rush',
            'passive.scaling','knack.59503','knack.59504','knack.59702'})
        for name,evidence_rows in supplemental_features.items():
            feature=features[name]
            report_paths=[path for path,_ in evidence_rows]
            expected_tests={test for _,row in evidence_rows for test in row['tests']}
            self.assertEqual(feature['evidence_report'],report_paths[-1])
            self.assertEqual(feature['evidence_reports'],report_paths)
            self.assertEqual(set(feature['production_tests'])&extra_recorded,expected_tests)
            for _,evidence_row in evidence_rows:
                self.assertIn(evidence_row['verified_scope'],feature['verified_scope'])
            if name=='shenbing.delegate':
                self.assertTrue(feature['runtime_verified'])
                self.assertEqual(set(feature['production_tests']),expected_tests)
                self.assertEqual(feature['delegation_evidence_scope'],evidence_rows[-1][1]['verified_scope'])
                continue
            self.assertTrue(feature['runtime_verified'])
            if name in('bodhi.execute','bodhi.enhance'):
                self.assertIn('historical_partial_evidence_scope',feature)
                self.assertNotIn('partial_evidence_scope',feature)
        for name in ('king.armor','array.protection'):
            self.assertTrue(features[name]['runtime_verified'])
            self.assertEqual(len(features[name]['production_tests']),6)
            self.assertEqual(features[name]['evidence_report'],
                'static/skill_semantics/shaolin_remaining_entry_supplemental_contract_20261123.json')
            self.assertIn('actual_owner_assertions',features[name]['evidence_status'])
        self.assertTrue(features['shenbing.delegate']['runtime_verified'])
        self.assertTrue(features['shenbing.delegate']['production_tests'])

    def test_conglong_hualong_player_path_keeps_qisha_and_client_open(self):
        matrix=self.read('conglong_full_feature_matrix.json')
        evidence=matrix['player_path_evidence']
        self.assertEqual(evidence['status'],'player_path_and_store_retry_verified')
        self.assertFalse(evidence['live_validated'])
        self.assertIn('LOCAL eight-blade policy',evidence['remaining_boundaries'][1])
        feature=next(row for row in matrix['features'] if row['feature']=='hualong.pojun')
        self.assertFalse(feature['runtime_verified'])
        self.assertIn(evidence['test'],feature['integration_tests'])
        self.assertIn('qisha_open',feature['status'])

    def test_changsheng_qisha_disorder_has_real_player_receiver_evidence(self):
        matrix=self.read('changsheng_feature_matrix.json')
        qisha=next(form for form in matrix['forms'] if form['group']==11311200)
        disorder=next(feature for feature in qisha['features']
                      if feature['feature']=='second_trueqi_disorder4sec')
        self.assertEqual(disorder['logic_owner'],'production')
        self.assertEqual(disorder['runtime_status'],'verified_real_player_receiver_path')
        self.assertIn('four-second receiver lightness denial',disorder['remaining_boundary'])

    def test_changsheng_blood_pojun_supplement_has_current_stable_player_evidence(self):
        matrix=self.read('changsheng_feature_matrix.json')
        evidence,=[row for row in matrix['independent_player_supplemental_evidence']
                   if (row['root'],row.get('knack_group'))==(11151401,11311100)]
        supplement=self.read('changsheng_blood_pojun_supplemental_regression_20261123.json')
        form=next(form for form in matrix['forms'] if form['group']==11311100)
        root=next(root for root in matrix['roots'] if root['root']==11151401)
        feature=next(feature for feature in form['features']
                     if feature['feature']=='po_player_actualkill_fengyi50')

        self.assertEqual((evidence['root'],evidence['knack_group']),(11151401,11311100))
        self.assertEqual(evidence['original_description'],'祭仙风魄重伤玩家目标时，将会增加50点凤仪。')
        self.assertEqual(evidence['report'],'static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json')
        self.assertEqual(evidence['test_runner'],'static/skill_semantics/run_changsheng_blood_pojun_supplemental.py')
        self.assertEqual(evidence['tests_run'],5)
        self.assertTrue(evidence['successful'])
        self.assertTrue(evidence['source_stable'])
        self.assertEqual(evidence['source_sha256_before'],evidence['source_sha256_after'])
        self.assertEqual(evidence['source_sha256_after'],supplement['source_sha256_after'])
        self.assertEqual(evidence['tests'],form['production_test_references'])
        self.assertEqual((supplement['tests_run'],supplement['successful'],supplement['source_stable']),
                         (evidence['tests_run'],evidence['successful'],evidence['source_stable']))
        self.assertEqual(len(evidence['source_sha256_after']),evidence['source_count'])
        self.assertEqual(evidence['scope'],supplement['scope'])
        self.assertFalse(evidence['client_validated'])
        contract=self.read('changsheng_current_description_contract.json')
        contract_evidence,=[row for row in contract['independent_player_supplemental_evidence']
                            if (row['root'],row.get('knack_group'))==(11151401,11311100)]
        contract_root=next(root for root in contract['roots'] if root['root']==11151401)
        contract_form=next(form for form in contract['knack_options'] if form['group']==11311100)
        self.assertEqual(contract_evidence['report'],evidence['report'])
        self.assertEqual(contract_evidence['tests'],evidence['tests'])
        self.assertEqual(contract_evidence['source_sha256_before'],contract_evidence['source_sha256_after'])
        self.assertTrue(contract['verification']['successful'])
        self.assertTrue(any('LOCAL' in boundary and '其他PvP模式' in boundary
                            for boundary in contract_root['boundaries']))
        self.assertNotIn('仅规则验证', ' '.join(contract_root['boundaries']))
        self.assertEqual(contract_form['status'],
                         'offline_public_family_war_player_kill_ack_and_store_retry_verified_local_branch_other_pvp_open')
        self.assertEqual(set(contract_form['executed_production_tests']),set(evidence['tests']))
        self.assertEqual(feature['logic_owner'],'production')
        self.assertIn('other PvP modes',feature['remaining_boundary'])
        self.assertNotIn('missing real PvP',feature['remaining_boundary'])
        self.assertIn('actual public family-war player kill ACK grants50 once',feature['remaining_boundary'])
        self.assertIn('other PvP modes and client acceptance remain open',feature['remaining_boundary'])

        report_path='static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json'
        runner_path='static/skill_semantics/run_changsheng_blood_pojun_supplemental.py'
        self.assertEqual(matrix['sources'][report_path],
                         hashlib.sha256((ROOT/report_path).read_bytes()).hexdigest())
        self.assertEqual(matrix['sources'][runner_path],
                         hashlib.sha256((ROOT/runner_path).read_bytes()).hexdigest())
        manifest=hashlib.sha256(json.dumps(evidence['source_sha256_after'],ensure_ascii=False,
            sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
        self.assertEqual(evidence['source_manifest_sha256'],manifest)
        for path,digest in evidence['source_sha256_after'].items():
            self.assertEqual(digest,hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),path)

    def test_changsheng_guard_counter_supplement_has_current_stable_player_evidence(self):
        matrix=self.read('changsheng_feature_matrix.json')
        evidence,=[row for row in matrix['independent_player_supplemental_evidence']
                   if row['root']==11151301]
        supplement=self.read('changsheng_guard_counter_supplemental_20261124.json')
        root=next(row for row in matrix['roots'] if row['root']==11151301)
        feature=next(row for row in root['features']
                     if row['feature']=='fengling_retreat_counter3sec_armor1point5')

        self.assertEqual(evidence['report'],
                         'static/skill_semantics/changsheng_guard_counter_supplemental_20261124.json')
        self.assertEqual(evidence['test_runner'],
                         'static/skill_semantics/run_changsheng_guard_counter_supplemental.py')
        self.assertEqual(evidence['tests'],supplement['tests'])
        self.assertEqual((evidence['tests_run'],evidence['successful'],evidence['source_stable']),
                         (2,True,True))
        self.assertEqual(evidence['source_sha256_before'],evidence['source_sha256_after'])
        self.assertEqual(evidence['source_sha256_after'],supplement['source_sha256_after'])
        self.assertEqual(root['production_test_references'],supplement['tests'])
        self.assertEqual(feature['logic_owner'],'production')
        self.assertIn('independently verified',feature['remaining_boundary'])
        self.assertFalse(evidence['client_validated'])
        self.assertFalse(supplement['boundaries']==[])

        contract=self.read('changsheng_current_description_contract.json')
        contract_evidence,=[row for row in contract['independent_player_supplemental_evidence']
                            if row['root']==11151301]
        contract_root=next(row for row in contract['roots'] if row['root']==11151301)
        self.assertEqual(contract_evidence['tests'],evidence['tests'])
        self.assertEqual(contract_evidence['source_sha256_before'],contract_evidence['source_sha256_after'])
        self.assertEqual(contract_root['supplemental_player_evidence_ref'],evidence['report'])
        self.assertTrue(set(evidence['tests']).issubset(contract_root['executed_production_tests']))
        self.assertTrue(contract['verification']['successful'])

        for path in (evidence['report'],evidence['test_runner']):
            self.assertEqual(matrix['sources'][path],
                             hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
        manifest=hashlib.sha256(json.dumps(evidence['source_sha256_after'],ensure_ascii=False,
            sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
        self.assertEqual(evidence['source_manifest_sha256'],manifest)
        for path,digest in evidence['source_sha256_after'].items():
            self.assertEqual(digest,hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),path)


if __name__=='__main__':unittest.main()
