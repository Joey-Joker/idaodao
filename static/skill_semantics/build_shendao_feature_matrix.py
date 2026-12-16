"""Join actual15 roots/18 current UI forms to ShenDao pure proposals."""
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_shendao_mechanics as s

BASE={
s.LANGZI:[('three_original_inputs','existing','issued combo_id/input_segment; original authored coefficients'),('each_true_segment_hit_daoyi10','new','one per input, not per AOE target; confirmed zero-damage hit accepted'),('canghai_faster','local','action-hold .7, native GCD remains guarded')],
s.YINGJI:[('original_frontal_area_damage','existing','original leaf and fresh target registry'),('hit_daoyi20','new','once real cast, not per target'),('canghai_faster','local','action-hold .7, not GCD bypass')],
s.XIAO:[('selected_target_rush_and_original_damage','existing','原玩家输入沿同源地形后单目标伤害，起手/受方写盘失败及源回执准备重试已验'),('hp20_drinking_damage2_forcecrit','new','受方当前气血20%阈值、2倍伤害及必会心；玩家破军刷新风火，重复输入不重复伤害或刷新'),('elite_execute_heal_daoyi_xp_reset','local','actual hit+killed+elite; HP10percent/DaoYi20/XP50, exact once per actual target')],
s.DUAN:[('consume60_daoyi','new','paid_costs receipt avoids duplicate original cost'),('original_frontal_break_dingli','existing','existing damage and Dingli quote'),('single_target_damage1point5','new','actual batch target_count1'),('actual_whole_miss_partialrefund','local','30 only sequence_complete/hitFalse/damage0/count0; contradictory summary refuses')],
s.ZHAN:[('four_original_inputs_selectedtarget_lowair','new','original four inputs; native Air and scoped terrain proof; actual100/250cm hit,251cm no-cost rejection; LOCAL existing250cm first-jump boundary'),('canghai_range_plus2000cm','new','finite actual stance; original target/terrain checks'),('fourth_zero_source_damage_fallback','local','original19101401 zero; explicit missing_damage owner reuses19101301, not fake recovered coefficient')],
s.TALANG:[('1500cm_forward_lowair_motion','new','original1500cm; native Air plus terrain; actual100/250cm path and hit,251cm no-cost rejection; LOCAL existing250cm first-jump boundary'),('hit_airborne','new','Boss/control immunity checks'),('hit_hongchen3sec_range500_suppression','local','range500 exact3sec; suppression local2sec'),('longzhu_nearcrit50points','local','earned root plus real distance; missing near threshold500cm')],
s.FENGHUO:[('eight_ticks375ms_for3sec','new','authorized repeated original19130201 between enter/end; replace old single-body scheduler'),('each_issued_tick_restore10','new','before_damage/phase receipt even miss; not per target, late>3sec rejected'),('additional_duan_hit_refunds60','new','accepted Duan during own spin and actual hit; ownCD guarded'),('castarmor','new','3sec lease; interruption/miss final/expiry cleanup'),('longzhu_incoming_damage_minus10percent','new','earned root and actual active channel')],
s.KUANG:[('attack_interval200ms','new','bounded channel schedule using exact original body19108201/final19108301'),('missing_channel_counts_charge','local','base1000ms then5body/1final; Qisha300ms then3body/1final'),('canghai_crit25points','new','explicit single owner; original PreCast already grants same .25'),('longzhu_incoming_damage_minus10percent','new','earned root and active actual sequence')],
s.XP:[('original_cost500_and_authored_stages','existing','single EntryXP owner, no second charge or hidden permission'),('zero_source_damage_fallback','local','3 original zero stages, explicit owner uses total6 Eagle coefficients; existing fallback can delegate')],
s.JIEKONG:[('original_surrounding_airborne_damage','existing','existing quote plus control renderer'),('suppressed_admission_clear_dinglibreak','new','clear_control owner and original control admission'),('huiding_actual_attack_restore','local','10sec,10Dingli per actual phase, not per area target'),('hongchen3sec','new','same range/suppression enhancement window'),('armor1point5sec','new','finite control immunity lease')],
s.TIANJIANG:[('blockstance_and_eagle_counter','local','2sec window/500cm; actual attack hit,counterable,distance,target; authenticated original branch'),('counter_hit_talang_reset_daoyi20','new','only actual counter hit; never on incoming alone'),('counter_missing_eagle_coefficient','local','same authorized Eagle base source; owner must diagnose unavailable branch, no hiddenC2S')],
s.EAGLE:[('show_and_retract_eagle','new','current ShenDao CareerPuppet slot0, same Store commit, state2 show/state0 hide packets; client pending'),('combat_autoretract','new','native combat state recalls the bound eagle once; Store failure retains visibility and retries')],
s.ZHUO:[('consume50_selectedtarget','new','基础消耗50；武曲十米内与七杀免刀意；费用在实际起手按目标距离锁定'),('eagle_original_damage_missing_source','local','explicit missing_damage owner; Eagle coefficient reused, zero-only override'),('blind3sec_within10m','new','actual distance<=1000cm; movement/skill control renderer'),('far_blind_declines_min1sec','local','-0.1sec per extra meter; never below1sec'),('player_external_defense_minus10percent','local','real player input and receiver Store, external defense x0.9; LOCAL missing duration15sec; miss and retry verified')],
s.CANGHAI:[('activate_restore20_and_nearairborne','new','accepted pending charge/early-use receipt, no repeated activation'),('stance_duration_and_charge','local','missing server stance15sec/charge1000ms explicit'),('four_named_skill_enhancements','new','range/speed/crit temporary per actual stance'),('activation_armor3point5sec','new','remaining lifetime on latepoll; no stale lease'),('team_crit_damage_plus10percent','local','current exact amount, same local15sec stance, fresh owned nearby party radius2000cm'),('passive_attack_regeneration_double','new','5->10percent external only; 3->6 per full combatsecond')],
s.PASSIVE:[('external_attack_plus5percent','new','temporary exact component, suppress duplicate captured19150002 property'),('combat_regen3_per_second','new','known combatstate, full elapsed seconds, fractional remainder retained'),('stance_double','new','actual stance expiry split; no unknown/outcombat catchup; no loops on hugeelapsed')],
}
FORMS={
19108100:[('single_player_damage_plus25percent','new','physical long tooltip: one player hit')],
19108200:[('damage_plus50percent','new','non-player targets only')],
19108300:[('stationary_multiple_player_damage','local','per additional player +10 percent capped at 50 percent; client stationary motion pending')],
19107100:[('range_plus200cm','existing','original range 600 to 800 cm; phase damage adds 55 percent determination damage')],
19107200:[('nonplayer_cast_fills_daoyi','new','副本和公共NPC起手回满，真实未命中也保留；起手写盘失败回滚、重试和重放已验'),('nonplayer_damage50','new','非玩家伤害1.5倍；饮血及精英终结保留，伤害写盘失败重试一次。原切磋/自由战玩家输入保留原刀意与伤害，切磋击败无精英奖励'),('jingyu_stacks_and_zhuo_link','pending','原惊羽生成链、持续时间、叠层计数和啄七杀追加伤害系数未恢复')],
19107300:[('damage_plus25percent','existing','actual root scalar1.25; missing phase provenance diagnosed'),('drinking_resets_fenghuo','new','actual drinking hit once, kill not required')],
19113100:[('consume_target_flaw_and_suppress','local','actual target_flaw_stacks, one consumed layer per casttarget, missing suppression1sec; never ownpool10')],
19113200:[('charge300ms_shorter_channel','new','current prose300; old bodyReading1000 suppressed'),('superarmor_target_damage3point5','new','physical long tooltip total3.5 on known superarmor targets')],
19113300:[('range_plus20percent','existing','exact child scalar1.2, no second range increase'),('last_hit_damage_plus100percent','existing','actual19108301 scalar2 only'),('cast_superarmor','new','current paid sequence until final commit; failure retry, cancellation, expiry and actual dungeon control verified')],
19103010:[('successful_counter_suppression','new','current suppression, source old blind1500ms duration reused but blind not stacked')],
19103020:[('skip_parry_direct_second_counter','new','current branch, actual hit still needed20gain/reset; old NPCblock-20percent not stacked')],
19103030:[('successful_counter_targetsurrounding_area','local','fresh target registry area500cm; exclude already-hit primary; original countercoefficient missing uses Eagle')],
19112100:[('clear_self_suppression','new','真实道生压制与同Store解除；其他负面保留'),('free_within_ten_meters','new','起手1000cm以内免费，1001cm以上50刀意；零刀意与失败重试已验')],
19112200:[('free_cost_cd13','new','零刀意、25米原范围与13秒调息边界已验'),('npc_damage4','new','原鹰数值乘四，仅非玩家；玩家保留原伤害'),('remove_blind_and_armor_break','new','玩家与NPC受方取消失明和碎甲，旧目录队伍会伤移除'),('jingyu30_additional_damage','pending','待恢复惊羽生产链、消耗及追加原伤害系数')],
19112300:[('selected_target_and_area','local','玩家与NPC主目标周围500cm内混合敌人，501cm外排除；原25米起手、目标代次与写盘重试。龙首山击水控制下范围仍生效。')],
19030001:[('cd_minus3sec','existing','exact original root60000->57000; no second reduction'),('second_duringcharge_earlyactivation_once','new','one allow_recast before activation, preserves initialCD; third no bypass')],
19030101:[('stance_npc_damage20percent','new','active Canghai and known NPC; all flaw counts')],
19030201:[('stance_spin_multiple_targets_pull','new','real target_count>1 each owned target pull and terrain/CC check'),('windfire_moretargets_more_stats','local','each extra5percent max25, movement/internal+external attack+defense, remaining stance; later larger batch upgrades not stacks'),('preserve_current_stance','new','old no沧海/90sec/current-free-spin semantics not stacked')],
}

def entries(rows):return [dict(feature=x,logic_owner=o,proposal_status='pending_original_source'if o=='pending'else'delegated_existing_owner'if o=='existing'else'implemented_pure_proposal',runtime_status='pending_implementation'if o=='pending'else'offline_parent_entry_audited_with_open_boundaries',remaining_boundary=b)for x,o,b in rows]

def audit_reference(record,consumer):
    return dict(state=record['audit_state'],consumer=consumer,
                implementation=record['current_implementation'],
                source=record['current_audit_source'])

def main():
    inv=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_bytes());career=next(c for c in inv['careers']if c['career_id']==8)
    audit_path=ROOT/'static/skill_semantics/shendao_description_contract_20261203.json'
    audit=json.loads(audit_path.read_bytes())
    audit_roots={r['skill_id']:r for r in audit['roots']}
    audit_forms={r['group']:r for r in audit['knacks']}
    roots=[];forms={}
    for r in career['skills']:
        root=r['root_skill_id']
        roots.append(dict(root=root,name=r['name'],description_original=audit_roots[root]['description'],
                          description_audit=audit_reference(audit_roots[root],audit_roots[root]['consumer']),features=entries(BASE[root])))
        for k,v in r.items():
            if 'knack'in k and isinstance(v,list):
                for f in v:forms[f['decorator_group_id']]=f
    for f in inv['unbound_knack_options']:
        if f['career']==8:forms[f['decorator_group_id']]=f
    assert len(roots)==15 and len(forms)==18 and set(forms)==set(FORMS)
    opts=[dict(group=k,name=v['name'],description_original=audit_forms[k]['description'],
               description_audit=audit_reference(audit_forms[k],None),features=entries(FORMS[k]))for k,v in sorted(forms.items())]
    eagle=next(r for r in roots if r['root']==s.EAGLE)
    for feature in eagle['features']:
        feature['runtime_status']='offline_bound_slot_packets_verified_client_pending'
    module=ROOT/'native_shendao_mechanics.py';tree=ast.parse(module.read_text(encoding='utf8'))
    actions=sorted({c.args[0].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Attribute)and c.func.attr=='action'and c.args and isinstance(c.args[0],ast.Constant)}|{'cooldown'})
    mods=sorted({c.args[0].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Attribute)and c.func.attr=='modify'and c.args and isinstance(c.args[0],ast.Constant)})
    conditional=sorted({c.args[1].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Name)and c.func.id in('_fact','_count','_distance')and len(c.args)>1 and isinstance(c.args[1],ast.Constant)})
    conditional+=['attack_distance','hit','damage','killed','sequence_complete','damage_attempt','last_phase','input_segment','combo_id','paid_costs.9','target_powers.0','longzhu_roots','phase_scalar_groups','effect_owners.drinking','effect_owners.kuang_canghai_crit','effect_owners.missing_damage']
    sources=['native_player_combat_shendao_xiao.py','native_player_combat_phase.py','native_player_combat_service.py','native_player_combat_relation.py','native_player_combat_damage.py','native_player_combat_control.py','native_player_combat_skills.py','native_player_combat_heguang.py','static/skill_semantics/test_shendao_xiao_players.py','native_shendao_mechanics.py','native_skill_facts.py','native_air_fact.py','native_first_jump.py',
        'native_zhenwu_mechanics.py','native_career_motion_owner.py','native_career_motion_maintenance.py','native_player_combat_weiming.py','native_player_combat_wuji.py','native_social.py','static/skill_semantics/test_career_motion_maintenance.py','native_entry_world.py','native_entry_motion.py',
        'static/skill_semantics/test_shendao_cloud_body.py','native_career_mechanic_state.py',
        'static/skill_semantics/test_shendao_mechanics.py','static/skill_semantics/career_contract_inventory.json',
        'static/careers/QSPuppetConfig_1.xml','native_puppet_protocol.py','native_career_puppet_owner.py',
        'native_career_effects.py','static/skill_semantics/career_puppet_owner_contract.json',
        'static/skill_semantics/CAREER_PUPPET_OWNER_HANDOFF.txt','static/skill_semantics/SHENDAO_MECHANIC_HANDOFF.txt',
        'static/combat/shared_buff_resources.json','static/skill_semantics/shendao_description_contract_20261203.json']
    audited_sources={s['path']:s['sha256'] for s in audit['sources']}
    current_audited_sources={path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest()for path in audited_sources}
    source_deltas={path:dict(audited=expected,current=current_audited_sources[path])
                   for path,expected in audited_sources.items()if expected!=current_audited_sources[path]}
    data=dict(schema='shendao-full-description-feature-matrix-v1',created=datetime.now().astimezone().isoformat(),career=8,
        root_count=15,form_count=18,feature_count=sum(len(r['features'])for r in roots+opts),status='offline_description_entry_audited_with_open_boundaries',
        roots=roots,forms=opts,tests=dict(count=audit['validation']['recorded_regression']['tests'],
            seconds=audit['validation']['recorded_regression']['seconds'],passed=audit['validation']['recorded_regression']['success'],
            source_stable=audit['validation']['recorded_regression']['source_stable'],native_client_verified=False),
        eagle_visibility_boundary=dict(skill_id=s.EAGLE,
            original_description='展示和收回神鹰；只能在非战斗状态下使用，进入战斗后神鹰将被自动收回。',
            finding='当前eagle_visibility消费pet_visibility，核对已初始化神刀槽位0与本次快照，Store成功后返回显隐包。',
            source_config=dict(path='static/careers/QSPuppetConfig_1.xml',
                rows=[dict(gender=gender,config_id=config,npc_template_id=98,config_index=0,avatar_type='PAT_NORMAL')
                    for gender,config in ((0,40),(1,43),(2,46))],
                config_id_is_not_npc_template_id=True),
            native_renderer=dict(codec='0xDA3/type9; state field accepts 0,1,2',
                state_evidence=dict(raw0='current bound ShenDao slot0 hide packet; client pending',
                    raw2='current bound ShenDao slot0 show packet plus original buff; client pending'),
                lifecycle_owner_careers=[4,9,11],shenDao_actor_owner='native_zhenwu_shadow.CareerPuppet',shenDao_actor_binding_proven=True,
                show_hide_state_mapping_proven=False,production_action_executed=True),
            required_evidence='客户端实机确认已绑定神鹰的显示、收回与战斗自动收回画面。',
            classification='offline_bound_slot_packets_verified_client_pending'),
        description_contract=dict(path='static/skill_semantics/shendao_description_contract_20261203.json',
            date=audit['date'],typed_observations=audit['validation']['typed_observations'],
            admitted=audit['validation']['admitted'],phase_exceptions=audit['validation']['phase_exceptions'],
            phase_rejections=audit['validation']['phase_rejections'],
            recorded_regression=dict(tests=audit['validation']['recorded_regression']['tests'],
                passed=audit['validation']['recorded_regression']['success'],
                native_client_verified=audit['validation']['recorded_regression']['native_client_verified']),
            current_focused_test=dict(module='static.skill_semantics.test_shendao_description_contract',
                tests=sum(test.startswith('static.skill_semantics.test_shendao_description_contract.')for test in audit['validation']['recorded_regression']['successful_test_ids']),
                passed=audit['validation']['recorded_regression']['success'],run_date=audit['date']),
            historical_cloud_body_test=dict(module='static.skill_semantics.test_shendao_cloud_body',
                tests=4,passed=True,run_date='2026-11-23',native_client_verified=False),
            source_deltas=source_deltas,remaining=audit['remaining']),
        local_rules=s.LOCAL_RULES,action_kinds=actions,modifier_fields=mods,conditional_facts=sorted(set(conditional)),
        sources={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()for f in sources},live_process_access=False,real_store_writes=False,shared_source_edits=False,
        specific_integration_boundaries=['啄君眸七杀由实际起手冷却所有者一次设置13秒；原字段64子行描述不作为组主行悬停文字。',
        'Exact root/child scalar provenance avoids2x finalKuang/1.25xXiao repeated multiplication. Selection range is already projected.',
        'PreCast/compiled old Buff19150002 external5percent and Kuang crit25 require explicit single effect owner.',
        'New damage_source_override is only a local fallback for saved authored zero-source stages; it never creates hidden cast permission.',
        '寂寞如雪已接入原绑定神鹰的显隐回包、战斗收回和同Store失败重试；客户端画面待验。',
        'Target flaw stack generation is not invented from own Custom1=3; owner supplies actual target status, otherwise conditional effect is refused.',
        'No actual user save/HP write, restart or manual all-career acceptance performed.'])
    folder=Path(__file__).parent
    (folder/'shendao_feature_matrix.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    ready={k:v for k,v in data.items()if k not in('roots','forms')};ready['matrix']='static/skill_semantics/shendao_feature_matrix.json'
    (folder/'shendao_mechanic_ready.json').write_text(json.dumps(ready,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('root_count','form_count','feature_count','action_kinds','modifier_fields','conditional_facts')},ensure_ascii=False))
if __name__=='__main__':main()
