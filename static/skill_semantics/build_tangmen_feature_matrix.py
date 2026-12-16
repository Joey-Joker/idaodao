"""Exact 13-root/18-current-knack evidence with production scope and open boundaries."""
from pathlib import Path
import ast,datetime,json,hashlib
CORE=Path(__file__).resolve().parents[2]
PLAN='static/skill_semantics/tangmen_description_revalidation_plan_20261125.json'

def bound_knack_description(option,decos,tails):
    group=str(option['iSkillDecoID']);meta=decos['server_meta'][group]
    assert meta['knack_option_id']==option['iKnackID'] and meta['career']==4,('Wrong physical knack binding',group)
    physical=decos['groups'][group]
    assert physical and int(group) in physical and len(physical)==len(set(physical))
    rows=[dict(row_id=sid,tips=tails[str(sid)]['tail']['tips'],sources=tails[str(sid)]['sources'])for sid in physical]
    assert all(row['tips'] and row['sources']for row in rows),('Missing bound physical long description',group)
    return dict(original_detailed=tails[group]['tail']['tips'],physical_description_rows=rows,
        description_authority='bound_physical_decorator_tail',catalog_description=option['szKnackTips'],
        target_skill_groups=meta['target_skill_groups'])

def validate_current_contract(current,plan,core=CORE):
    """Only the recorded run can prove execution; current hashes alone cannot."""
    verification=current['verification'];raw=(core/verification['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==current['regression_evidence']['sha256'],'Regression record changed'
    run=json.loads(raw);unified=run['schema']=='all-school-current-description-unique-regression-v1'
    if unified:
        assert all(run[k]for k in('successful','source_stable','selection_reports_stable','real_character_unchanged'))
        assert not run['changed_sources']
        tests=run['test_ids'];count=run['tests'];before=run['source_before'];after=run['source_after']
    else:
        assert run['schema']=='tangmen-current-description-regression-v1',('Unsupported regression schema',run['schema'])
        assert run['successful'] and not run['changed_during_run']
        tests=run['tests'];count=run['testsRun'];before=run['source_sha256_before'];after=run['source_sha256_after']
        assert count==run['unique_tests']
    assert not any(run[k]for k in('failures','errors','skipped'))
    assert not run.get('unexpected_successes',[])
    assert count==len(tests)==len(set(tests)),'Regression test IDs must be complete and unique'
    started=run.get('started_at') or run.get('generated_at')
    assert started and datetime.datetime.fromisoformat(started.replace('Z','+00:00'))>=datetime.datetime.fromisoformat(plan['regression']['rerun_after_utc'].replace('Z','+00:00')),('Historical regression is not current evidence',started)
    selection=plan['regression'];required=selection['test_ids']
    assert required and len(required)==len(set(required))
    assert set(required)<=set(tests),('Missing current revalidation tests',sorted(set(required)-set(tests)))
    assert len(run['modules'])==len(set(run['modules'])),'Regression module selectors must be unique'
    assert set(selection['selectors'])<=set(run['modules']),'Missing current revalidation selectors'
    assert before==after==current['source_sha256'],'Contract and recorded regression sources differ'
    assert set(selection['source_paths'])<=set(after),'Missing current revalidation source hashes'
    for path,digest in after.items():
        assert hashlib.sha256((core/path).read_bytes()).hexdigest()==digest,('Source changed since regression',path)
    assert verification['successful'] and not any(verification[k]for k in('failures','errors','skipped','changed_during_run'))
    expected_count=len(required)if unified else count
    assert verification['testsRun']==verification['unique_tests']==expected_count,'Contract regression count differs'
    recorded=set(tests)
    for row in current['roots']+current['knack_options']:
        assert row['executed_tests'] and set(row['executed_tests'])<=recorded,('Unrecorded row evidence',row)
    return dict(path=verification['path'],test_ids=tests,successful=True)

ROOTS={
14101001:[('three_original_stages/low_air','legacy','star_rain_first'),('shape_first_phase_player_injury1','proposal','star_rain_first')],
14103001:[('four_seconds_cadence600ms','proposal+legacy','baoyu_four'),('recast_backstep_damage1.5','proposal+legacy','baoyu_four'),('selected_longzhu_hit_restore5','deferred','baoyu_four')],
14122001:[('placed10s_cadence500ms_paid_receipts','proposal+legacy','qianji_initial'),('slow_local20percent2s','proposal','qianji_initial'),('second_exchange_original_position_CD25s','proposal+legacy','qianji_counter')],
14108001:[('noncombat_display/combat_recall','proposal+legacy','display_is'),('gender_original_models','legacy','xp_parallel')],
14109001:[('20s_or3uses/restore40/reset_baoyu','proposal','shape_twenty'),('four_dark_skill_coattacks/actual_replacement','proposal+legacy','shape_uses')],
14110001:[('2200cm_verified_place/path_damage/arrival','proposal+legacy','placement_waits')],
14111001:[('clear_controls/2s_nonpiercing_guard/stealth','proposal+legacy','substitute_two'),('no_puppet_disappearance_refresh','proposal','substitute_two')],
14112001:[('placed5s_bind/local600cm/30m_tether','proposal','bind_five'),('cancel_on_puppet_or_coattack','proposal','binding_cancels')],
14113001:[('placed_area/phases/controlled_use/paid_cost','proposal+legacy','explosion_wuqu'),('recall_invalidates_old_placed_snapshot','proposal','default_explosion'),('selected_longzhu_miss_restore5/superarmor44percent','deferred','xp_parallel')],
14114001:[('original_target_combo/base_damage','legacy','fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill'),('drinking20percent_double_crit','legacy','fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill'),('actual_elite_kill_reset/unknown_HP_XP_reward','conditional_proposal','fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill')],
14119001:[('7s_single_enhanced_ready/crit50percent','proposal','ruyan_seven'),('single2x/enhanced_launch','proposal','ruyan_seven'),('selected_longzhu_width9/single10/multi20','deferred','xp_parallel')],
14124001:[('parallel_puppet_dark_skill_admission','proposal+legacy','xp_parallel')],
14400001:[('500XP/original_multi_phase_area','legacy','xp_parallel')],
}
KNACK={42102:('ruyan_ready_minus1/root_enhanced_launch_preserved','ruyan_wuqu_six_seconds_preserves_root_enhanced_launch'),42103:('nonplayer_actual_hit_ready_minus3_once_per_cast','ruyan_qisha_hit_reduces_timer_once_not_once_per_aoe_target'),42104:('enhanced_multiple_actual_targets_restore6_each_cap30','ruyan_pojun_six_per_unique_target_caps_thirty'),
42302:('crit25_once/third_hit_ready/no_extra_damage_multiplier','fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill'),42303:('nonplayer_actual_hit_reset_CD/retain_cast_CD/stationary_cancel','fenghua_qisha_npc_hit_resets_cd_and_forbids_unknown_or_actual_movement'),42304:('damage50/drinking_fill/reset2','fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill'),
42502:('single_target_phase1_suppress0.3/phase2_launch/single_player_injury1_then3','explosion_wuqu'),42503:('phase2_single_damage_double/xingyu10s_next_phase2_nonplayer_double','explosion_qisha'),42504:('phase2_hit_ready_minus2','explosion_pojun'),
42702:('CD_minus3_original_overlay/end_knockdown','bind_wuqu'),42703:('nonplayer_only/no_bind/ignore_superarmor/self_damage30','bind_qisha'),42704:('multiple_nearby_players/shattered_armor/no_natural_dingli_restore','bind_pojun'),
42902:('CD32/clear_broken','substitute_wuqu'),42903:('immediate_backstep/independent_from_Baoyu_qisha','substitute_qisha'),42904:('multiple_hostile_players_within10m/speed_increase2s','substitute_pojun'),
43002:('CD17/attacked_counter_backstep/suppress2/injury2','baoyu_wuqu'),43003:('puppet_only_six_phases/nonplayer3x/player1x','baoyu_qisha'),43004:('puppet_only_channel/player_count_damage_scaling','baoyu_qisha')}
def main():
    sources={}
    def read(name):
        raw=(CORE/name).read_bytes();sources[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)};return json.loads(raw)
    career=read('static/careers/career_skill_profiles.json')['careers'][4]
    current=read('static/skill_semantics/tangmen_current_description_contract.json')
    plan=read(PLAN);recorded=validate_current_contract(current,plan)
    knack_regression=dict(knack_tests=plan['regression']['knack_tests'],tests=recorded['test_ids'],successful=True)
    audit={row['knack_id']:row for row in plan['knack_audit']}
    current_roots={r['root']:r for r in current['roots']}
    current_knacks={r['knack_id']:r for r in current['knack_options']}
    desc={r['id']:r for r in read('static/skills/description_lua_audit.json')['rows']}
    options=[r for r in read('static/knack/catalog.json')['tables']['KnackCfgTable']if r['eCareer']==4 and not r['bIsKnackPoint']]
    decos=read('static/knack/deco_groups.json')
    tails=read('static/skill_semantics/knack_tail_material.json')['rows']
    source=(CORE/'native_tangmen_mechanics.py').read_text('utf8');tree=ast.parse(source)
    tests={n.name for n in ast.walk(ast.parse((CORE/'static/skill_semantics/test_tangmen_mechanics.py').read_text('utf8')))if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')}
    def test(prefix):
        matches=[t for t in tests if t.startswith('test_'+prefix)];assert len(matches)==1,(prefix,matches)
        return 'test_tangmen_mechanics.py::TangmenMechanicsTests::'+matches[0]
    player_xingyu_tests=['static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.'+name for name in (
        'test_tangmen_xingyu_three_inputs_commit_and_only_first_applies_injury',
        'test_tangmen_xingyu_requires_both_same_cast_coattack_and_hit')]
    player_xingyu_consumers=['native_player_combat_phase.py','native_career_incoming.py',
        'native_career_internal_injury.py','native_career_manual_groups.py',
        'native_player_combat_service.py','native_player_combat_damage.py',
        'native_player_combat_skills.py']
    player_xingyu_open='真人切磋回归覆盖同一目标的三次独立输入与三段伤害；星雨真人入口仅支持双方已开始的切磋，自由模式拒绝，帮战、联赛、领地战等其他PvP模式未接入。客户端连招及受击动画未现场验收。'
    player_bind_test='static.skill_semantics.test_tangmen_bind_player.TangmenBindPlayerTests.test_qisha_rejects_player_before_transfer_and_subsequent_damage_has_no_bonus'
    roots=[]
    for s in career['principal_skills']:
        sid=s['skill_id'];evidence=current_roots[sid]
        assert evidence['consumers'] and evidence['executed_tests']
        production_tests=list(evidence['executed_tests'])
        production_consumers=list(evidence['consumers'])
        remaining_boundaries=list(evidence['boundaries'])
        production_result=evidence['result']
        if sid==14101001:
            production_tests=[name for name in production_tests
                if '.test_player_combat_session.PlayerCombatSessionTests.test_tangmen_xingyu_' not in name]
            production_tests=sorted(set(production_tests+player_xingyu_tests))
            production_consumers=sorted(set(production_consumers+player_xingyu_consumers))
            remaining_boundaries=[boundary for boundary in remaining_boundaries
                if not boundary.startswith('合击首段仅对玩家施加1层内伤：')]
            remaining_boundaries.append(player_xingyu_open)
            production_result+=' 双连接切磋已验证三次根技能输入分别结算14101101/14101201/14101301并各自扣血；仅首段合击命中增加1层内伤。受方写盘失败时不提前生效，重试仅提交一次；直接请求后两式子技能不造成额外伤害。'
        features=[]
        for f,status,t in ROOTS[sid]:
            features.append(dict(feature=f,prior_matrix_implementation=status,
                implementation='offline_production_scope_verified',test=test(t),
                production_tests=production_tests,production_consumers=production_consumers,
                owner_materialization_required=False,live_validated=False,
                remaining_boundaries=remaining_boundaries))
            if f=='shape_first_phase_player_injury1':
                features[-1].update(implementation='offline_duel_hit_and_miss_receiver_paths_verified',
                    owner_materialization_required=False,production_tests=player_xingyu_tests,
                    production_consumers=player_xingyu_consumers,remaining_boundaries=[player_xingyu_open])
            elif f=='gender_original_models':
                features[-1].update(implementation='legacy_model_delegation_service_acceptance_open',owner_materialization_required=True)
            elif f=='three_original_stages/low_air':
                features[-1]['implementation']='three_original_stages_duel_verified_low_air_client_open'
        roots.append(dict(root=sid,name=s['name'],original_description=desc[sid]['tips'],original_detailed=desc[sid]['detailed'],original_definition=s['definition'],
            production_result=production_result,production_tests=production_tests,production_consumers=production_consumers,
            remaining_boundaries=remaining_boundaries,features=features,description_alignment_complete=False))
    knacks=[]
    for k in options:
        feature,t=KNACK[k['iKnackID']];g=str(k['iSkillDecoID']);evidence=current_knacks[k['iKnackID']]
        assert evidence['executed_tests']
        knacks.append(dict(knack_id=k['iKnackID'],name=k['szKnackName'],original_description=k['szKnackTips'],group=int(g),
            physical_ids=decos['groups'][g],server_meta=decos['server_meta'][g],feature=feature,test=test(t),
            prior_matrix_implementation='pure_proposal+explicit_original_owner_delegation',
            implementation='offline_production_scope_verified',production_tests=evidence['executed_tests'],
            remaining_boundaries=[],live_validated=False,contract_status=evidence.get('status','')))
        if 'pvp_open' in evidence.get('status',''):
            knacks[-1]['remaining_boundaries']=['NPC生产消费者已验证；当前缺真实敌对玩家目标/人数来源。']
        elif 'self_control_source_open' in evidence.get('status',''):
            knacks[-1]['remaining_boundaries']=['受控条件规则已验证；真实玩家压制/击飞来源尚未完整验收。']
        elif 'client_open' in evidence.get('status','') or 'client_case_open' in evidence.get('status',''):
            knacks[-1]['remaining_boundaries']=['离线生产路径已验证；客户端原动画/动作case仍未现场验收。']
        elif 'general_consumers_open' in evidence.get('status',''):
            knacks[-1]['remaining_boundaries']=['谢晋共享首领消费者已验证；通用副本、地图与PvP仇恨消费者仍未闭合。']
        extra_tests=knack_regression['knack_tests'].get(str(k['iKnackID']),[])
        if extra_tests:
            assert set(extra_tests)<=set(knack_regression['tests'])
            knacks[-1].update(implementation='offline_npc_production_scope_verified_player_open',
                production_tests=sorted(set(evidence['executed_tests']+extra_tests)),
                production_evidence=recorded['path'],
                remaining_boundaries=['真实请求、原代次NPC范围结算及临时Store已验证；真人玩家入口和客户端表现未验收。'])
            if k['iKnackID']==42703:
                assert player_bind_test in extra_tests
                knacks[-1].update(implementation='offline_owner_only_npc_bonus_and_player_rejection_verified',
                    production_tests=sorted(set(knacks[-1]['production_tests']+[player_bind_test])),
                    production_consumers=['native_tangmen_mechanics.py','native_tangmen_bind_shared.py','native_tangmen_followups.py','native_player_combat_tangmen_bind.py'],
                    remaining_boundaries=['七杀不得困缚或扩成队友/玩家易伤；真人受方拒绝七杀且忽略旧租约，基础困百骸控制保留；客户端表现未验收。'])
            elif k['iKnackID']==42903:
                knacks[-1].update(implementation='offline_backstep_ground_owner_verified_original_motion_parameters_open',
                    production_consumers=['native_tangmen_mechanics.py','native_career_motion_bridge.py','native_career_motion_owner.py'],
                    remaining_boundaries=['物理PreCast选中141323；原曲线/距离未捕获，采用明确LOCAL300cm地面后撤。原Store成功后发运动31，未断言客户端物理到达。'])
        elif all('.test_tangmen_mechanics.' in name for name in evidence['executed_tests']):
            knacks[-1].update(implementation='rule_verified_production_specific_evidence_open',
                remaining_boundaries=['当前描述契约只列出此诀要的纯规则测试，未据此提升为独立生产回归已验证。'])
        review=audit[k['iKnackID']];knacks[-1].update(bound_knack_description(k,decos,tails))
        assert evidence['original_detailed']==knacks[-1]['original_detailed'],'Contract physical description changed'
        knacks[-1].update(description_status=review['status'],description_alignment_complete=False,
            implementation_scope='recorded_implementation_behavior;physical_description_alignment_open',
            recorded_behavior_result=evidence['result'],description_review=review['findings'])
        knacks[-1]['remaining_boundaries']+=review['findings']
    actions=sorted({n.args[0].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and n.func.attr=='action'and n.args and isinstance(n.args[0],ast.Constant)})
    modifiers=sorted({n.args[2].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='_mod'and len(n.args)>2 and isinstance(n.args[2],ast.Constant)})
    for name in ('native_tangmen_mechanics.py','native_career_mechanic_state.py',
                 'native_player_combat_skills.py','native_player_combat_phase.py',
                 'native_career_incoming.py','native_career_internal_injury.py',
                 'native_career_manual_groups.py','native_player_combat_service.py',
                 'native_player_combat_damage.py','static/skill_semantics/test_tangmen_mechanics.py',
                 'static/skill_semantics/test_player_combat_session.py',
                 'native_player_combat_tangmen_bind.py','native_player_combat_receiver.py',
                 'native_career_effects.py','static/skill_semantics/test_tangmen_bind_player.py',
                 'static/skill_semantics/build_tangmen_feature_matrix.py'):
        raw=(CORE/name).read_bytes();sources[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
    result=dict(schema='tangmen13-root18-knack-full-feature-matrix-v1',career=4,root_count=len(roots),knack_count=len(knacks),roots=roots,knack_options=knacks,sources=sources,
      status='PHYSICAL_DESCRIPTION_REVALIDATION_OPEN;RECORDED_BEHAVIOR_REGRESSION_VERIFIED;CLIENT_PVP_ACCEPTANCE_OPEN',
      description_alignment_complete=False,description_revalidation_plan=PLAN,
      current_description_contract=dict(path='static/skill_semantics/tangmen_current_description_contract.json',
        schema=current['schema'],
        evidence_scope='recorded_complete_selection_and_unchanged_sources;generator_does_not_run_tests',
        conclusion=current['conclusion'],unique_tests=current['verification']['unique_tests'],
        tests_successful=current['verification']['successful'],client_validated=current['client_validated']),
      knack_production_regression=dict(path=recorded['path'],
        tests=len({name for names in knack_regression['knack_tests'].values()for name in names}),successful=True),
      actions=actions,modifier_fields=modifiers,
      owner_contracts=dict(puppet='Original owned actor/owner/exact scope, fresh pose and semantic mode/state-transition revision. Not raw enum inference or sampled-frame revision. Placement requires verified ground, actual arrival and changed semantic revision. No synthetic RID/model/position.',
        paid_channel='Qianji positive local per-tick cost OR original owner confirmed cost, per-event paid receipt bound original root/flow/generation/puppet. Same atomic proposal as all other resource changes. No catchup damage.',
        costs='Explosion unknown base cost requires explicit positive owner local value or original owner confirmed cost;current Wuqu20 reduction applied once. No inferred raw AddBuff args.',
        motion='Original verified backstep motion token and actual exchange destination;renderer must retain original animation/ground/path rules.',
        controls='Actual source actor, target, immunity bool, same scope and owner revalidation. Binding is source-owned;removal must not clear other actors control.',
        injury='Actual owner supplied cap/lifetime required;no generic unconstrained stacking.',
        coattack='Original owner-admitted actual phase, original learned root. No hidden child grant. New shared owner must support parallel execution.'),
      local_policies=dict(short_lease_seconds=5,unspecified_control_seconds=2,bind_neighbor_radius_cm=600,slow_percent=20,slow_seconds=2,placement_tolerance_cm=20,
          natural_restore='Original amount25;LOCAL2s cadence only when explicitly selected. Default remains existing owner,not a proved native interval.',scene_lease_seconds=86400),
      boundaries=['真人玩家伤害目前仅有星雨双方已开始的双连接切磋路径回归证据；其他PvP模式未接入。原生IsAir、客户端动画/UI及物理到达ACK尚未验收。',
        'Longzhu grade effects delegate actual selected source;no unconditional maximum rank.',
        'Existing Entry/private-public phase/base damage/XP owner remains sole authority.',
        'CAS validate plan against unchanged source state,powers,scope,profile before committing state and all resources;discard on any IO failure.',
        'Reset namespace on scene/profile/death;do not modify progression. Puppet disappearance alone never resets substitute cooldown or refreshes immunity.'])
    assert len(roots)==13 and len(knacks)==18
    target=CORE/'static/skill_semantics/tangmen_feature_matrix.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['# 唐门技能矩阵当前状态','',
        '13根、18诀要已绑定物理长描述；目录摘要与长提示仍有未闭合差异。回归记录只证明列明的实现行为，不代表全部长描述实现通过。','',
        '| 技能 | 当前生产结果 | 剩余边界 |','| --- | --- | --- |']
    for row in roots:
        lines.append('| '+row['name']+' | '+row['production_result']+' | '+'；'.join(row['remaining_boundaries'])+' |')
    lines+=['','诀要剩余验收范围：','']
    lines+=['- '+row['name']+'：'+'；'.join(row['remaining_boundaries']) for row in knacks if row['remaining_boundaries']]
    lines+=['','- 星雨三段及形神内伤：双连接切磋已验证三次根输入分别结算原三式；仅首段合击命中加1层内伤，失败重试不重复提交，直接子技能请求不造成额外伤害。',
        '- 星雨真人入口仅支持已开始的切磋；自由模式拒绝，帮战、联赛、领地战等其他PvP模式未接入。低空云体(IsAir)、连招与受击动画未现场验收。',
        '- 原展示/性别切换服务和客户端物理到达未现场验收。',
        '','证据：`tangmen_current_description_contract.json`；生成前核对完整选择集、原回归记录摘要和执行前后源码，生成器不重跑生产测试。','']
    target.with_suffix('.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps(dict(roots=13,knacks=18,features=sum(len(r['features'])for r in roots)+18,actions=actions,modifier_fields=modifiers),ensure_ascii=False))
    return result
if __name__=='__main__':main()
