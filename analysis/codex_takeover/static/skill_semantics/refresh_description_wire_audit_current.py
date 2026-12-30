"""实际重验候选审核与11111024原字段64，保留其余未闭合条款。"""
from pathlib import Path
import ast,copy,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
BASE=Path(__file__).with_name('description_wire_closure_audit_azhu_candidate.json')
CURRENT=BASE.with_name('description_wire_closure_audit_current.json')
EXECUTION=BASE.with_name('description_wire_current_execution_azhu_20261126.json')
PENDING_OWNERS=('conglong.pulao_wuqu_current','restore_original_field:11111024:64')
PENDING='pending_actual_field64_revalidation'
VERIFIED='verified_actual_offline_contract_in_declared_supported_context'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def reference(path):return dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(path))

def main():
 execution_path=Path(sys.argv[sys.argv.index('--output')+1]).resolve()if '--output'in sys.argv else EXECUTION
 data=json.loads(BASE.read_bytes())
 pending={owner['owner']:owner for owner in data['owners']if owner['owner']in PENDING_OWNERS}
 if set(pending)!=set(PENDING_OWNERS)or any(owner['offline_closure']!=PENDING for owner in pending.values()):
  raise ValueError('11111024候选基线必须保留两个待实际重验owner')
 # 历史快照保留旧题名。当前审核按门派长说明绑定长生诀要的实际断言。
 rules={r['group_id']:r for r in json.loads((ROOT/'static/skill_semantics/description_override_evidence.json').read_bytes())['rules']}
 current_tests={
  11315300:'test_escape_wuqu_real_two_second_immunity_and_fifteen_fengyi',
  11311300:'test_blood_wuqu_real_second_only_four_second_disorder',
  11311200:'test_blood_qisha_real_npc_triple_gain_four_cd_nine_and_no_second',
  11312200:'test_burst_qisha_real_both_original_children_at_2point7',
  11313300:'test_right_wuqu_real_dingli_at_1point5_with_same_hp_damage',
  11314200:'test_high_qisha_real_whole_four_phase_channel_at_double_damage',
  11316300:'test_core_wuqu_actual_current_cost_and_cd_threshold60_61_100',
 }
 owners_by_group={owner.get('group'):owner for owner in data['owners']}
 zhuo_wuqu=owners_by_group[19112100]
 zhuo_wuqu['original_requirement']=rules[19112100]['current_policy']
 zhuo_wuqu['tested_conditions']=['实际玩家道生压制下零刀意解压制；1000/1001/2500cm费用边界、49刀意远距拒绝、写盘重试与重放；其他已知负面保留。']
 zhuo_wuqu['partial_boundary']='原字段72尚未解码，客户端原生状态显示待实机核对。'
 zhuo_wuqu['remaining']=[dict(kind='native_visual_gap',clause=zhuo_wuqu['partial_boundary'],blocks_full_current_contract=False)]
 zhuo_wuqu['offline_closure']=VERIFIED
 for ref,name in zip(zhuo_wuqu['actual_test_references'],(
  'test_actual_zhuo_wuqu_near_cast_waives_cost_and_requests_only_suppression_clear',
  'test_isolated_wuqu_suppression_action_preserves_other_negative_effects')):ref['test']=name
 preserved=zhuo_wuqu.pop('isolated_record_to_real_cast_references')
 preserved[0]['test']='test_isolated_records_real_sd_cast_preserves_non_suppression_native_instances'
 for ref in preserved:ref['basis']='隔离的非压制原Buff经实际武曲入口保持原记录；本轮实际重验。'
 zhuo_wuqu['actual_test_references'].extend(preserved)
 zhuo_wuqu['additional_real_consumers']=[reference(ROOT/path) for path in(
  'native_career_effects.py','native_player_combat_control.py','native_player_combat_shendao_zhuo.py')]
 zhuo_qisha=owners_by_group[19112200]
 zhuo_qisha['original_requirement']=rules[19112200]['current_policy']
 zhuo_qisha['tested_conditions']=['NPC实际四倍伤害、零刀意13秒调息、取消失明碎甲与旧目录队伍会伤；玩家原伤害、25米起手、源受方写盘重试和重放。']
 zhuo_qisha['partial_boundary']='30层惊羽消耗与追加伤害尚缺生产链和原系数，与笑红尘七杀的惊羽联动待恢复。'
 zhuo_qisha['remaining']=[dict(kind='missing_original_effect_source',clause=zhuo_qisha['partial_boundary'],blocks_full_current_contract=True)]
 zhuo_qisha['offline_closure']='actual_free_cd13_npc_x4_verified_jingyu_pending'
 xiao_qisha=owners_by_group[19107200]
 xiao_qisha['original_requirement']=rules[19107200]['current_policy']
 xiao_qisha['tested_conditions']=['实际副本对非玩家起手回满刀意、伤害1.5倍、取消下一击必会心；真实未命中仍回满；起手与伤害写盘失败重试、重放、饮血与精英终结奖励；玩家原输入保留原刀意及伤害，当前气血饮血、红尘与武曲/破军联动、受方写盘和源回执重试。']
 xiao_qisha['partial_boundary']='惊羽原生成链、持续时间、叠层计数及啄七杀30层消耗追加伤害系数待恢复。'
 xiao_qisha['remaining']=[dict(kind='missing_original_effect_source',clause=xiao_qisha['partial_boundary'],blocks_full_current_contract=True)]
 xiao_qisha['offline_closure']='actual_npc_fill_damage50_player_exclusion_verified_jingyu_pending'
 xiao_qisha['actual_test_references']=[dict(path='static/skill_semantics/test_description_wire_combat_closure.py',test=name)
  for name in('test_actual_xiao_qisha_nonplayer_cast_fills_and_damage_increases50percent',
              'test_actual_xiao_qisha_cast_failure_retry_and_replay_fill_once',
              'test_actual_xiao_qisha_phase_failure_retries_damage_without_refilling',
              'test_actual_xiao_qisha_nonplayer_miss_still_fills_on_cast',
              'test_actual_xiao_qisha_keeps_drinking_and_elite_execution')]
 for ref,name in zip(zhuo_qisha['actual_test_references'],(
  'test_real_one_member_team_zhuo_qisha_free_cd13_keeps_base_critdamage',
  'test_actual_zhuo_qisha_free_cast_store_failure_retries_cd13_once',
  'test_actual_zhuo_qisha_nonplayer_x4_without_blind')):ref['test']=name
 lixian=owners_by_group[13103030]
 lixian['original_requirement']=rules[13103030]['current_policy']
 lixian['tested_conditions']=['非受控时首段调息缩短15秒，二段不重复缩短；低气血无额外饮血。']
 lixian['partial_boundary']['consumer']='非受控时15秒，隔离的外来控制记录下30秒；两次输入的伤害均按本体。'
 lixian['actual_test_references'][0]['test']='test_actual_lixian_pojun_both_real_inputs_apply_cd_minus15_once'
 lixian['actual_test_references'][1]['test']='test_lixian_pojun_low_and_high_hp_both_inputs_keep_base_damage_and_crit'
 pishan=owners_by_group[13102120]
 pishan['original_requirement']=rules[13102120]['current_policy']
 pishan['tested_conditions']=['满技金刚碎对霸体3.6倍，未满技2倍，无霸体普通倍率；写盘失败重试一次。']
 pishan['actual_test_references'][0]['test']='test_actual_pishan_qisha_full_heavy_adds_eighty_percent_and_retries_once'
 yingji=owners_by_group[19108100]
 yingji['original_requirement']=rules[19108100]['current_policy']
 yingji['tested_conditions']=['副本单怪普通伤害，后续断中流原时序，角色存档失败重试；联赛实中单玩家1.25倍、多个玩家1倍，一次20刀意。']
 yingji['partial_boundary']='客户端画面尚未实机验收。'
 yingji['remaining']=[dict(kind='unsupported_context',clause=yingji['partial_boundary'],blocks_full_current_contract=False)]
 yingji['offline_closure']=VERIFIED
 refs=yingji['actual_test_references']
 refs[0]['test']='test_actual_yingji_wuqu_npc_base_damage_original_following_duan_hold'
 refs[2]['test']='test_true_duan_cast_store_failure_after_wuqu_retries_at_original_timing'
 pojun=owners_by_group[19108300]
 pojun['original_requirement']=rules[19108300]['current_policy']
 pojun['tested_conditions']=['副本命中、未中和写盘重试不减狂风调息；联赛实中两人1.1倍、三人1.2倍，只回20刀意，敌我与范围边界、空挥、真实切磋未命中、源受方写盘重试和重复请求。']
 pojun['partial_boundary']='客户端原地施放动作待实机验收。人数递增沿本地每多一人10%、最多50%。'
 pojun['remaining']=[dict(kind='unsupported_context',clause=pojun['partial_boundary'],blocks_full_current_contract=True)]
 pojun['offline_closure']='npc_and_multiplayer_verified_native_motion_pending'
 pojun['actual_test_references'][0]['test']='test_real_yingji_pojun_keeps_kuang_cd_on_hit_miss_store_retry'
 refs=[*refs,*pojun['actual_test_references'],*pishan['actual_test_references'],*lixian['actual_test_references'],
         *zhuo_wuqu['actual_test_references'][:2],*zhuo_qisha['actual_test_references'],*xiao_qisha['actual_test_references']]
 for ref in refs:ref['basis']='本轮实际副本技能输入测试'
 for row in data['physical_matrix']:
  if row['group']in(19108100,19108300,19112100,19112200,19107200):
   owner=owners_by_group[row['group']]
   row['offline_owner_states'][owner['owner']]=owner['offline_closure']
   row['manual_review_class']=('offline_supported_context_replacement_evidence_available_for_manual_review'
    if owner['offline_closure']==VERIFIED else 'holds_unfinished_current_clause')
  row['rule_reference']['sha256']=sha(ROOT/row['rule_reference']['path'])
 escape=owners_by_group[11315300]
 for ref in escape['actual_test_references']:
  if ref['test']=='test_actual_npc_positive_dp_to_zero_and_cs_wuqu_clears_state_not_resource':
   old=ref['test'];ref['test']='test_normal_wuqu_preserves_actual_break_and_gains_fifteen_fengyi'
   escape['tested_conditions']=[ref['test'] if value==old else value for value in escape['tested_conditions']]
 escape['partial_boundary']='离线可验证免控、凤仪与凤灵解除破定；客户端霸体状态显示仍待实测。'
 qisha=owners_by_group[11311200];wuqu=owners_by_group[11311300]
 for owner in (qisha,wuqu,escape):
  owner['remaining']=[dict(kind='unsupported_context',clause='本次物理替换审核覆盖离线副本，客户端表现仍待实测。',blocks_full_current_contract=False)]
 retry=next(ref for ref in qisha['actual_test_references'] if ref['test']=='test_blood_second_store_failure_keeps_real_lease_then_original_default_retry_once')
 qisha['actual_test_references'].remove(retry);wuqu['actual_test_references'].append(retry)
 if retry['test'] in qisha['tested_conditions']:
  qisha['tested_conditions'].remove(retry['test']);wuqu['tested_conditions'].append(retry['test'])
 required={ref['path'][:-3].replace('/','.')+'.DescriptionCombatClosureTests.'+ref['test'] for ref in refs}
 required|={ref['test_id']for owner in pending.values()for ref in owner['actual_test_references']}
 player_path='static/skill_semantics/test_shendao_yingji_players.py'
 for cls in ast.parse((ROOT/player_path).read_text('utf8')).body:
  if not isinstance(cls,ast.ClassDef):continue
  owner=yingji if cls.name=='YingjiWuquPlayerTests' else pojun
  for method in cls.body:
   if not isinstance(method,ast.FunctionDef) or not method.name.startswith('test_'):continue
   test_id=player_path[:-3].replace('/','.')+'.'+cls.name+'.'+method.name
   owner['actual_test_references'].append(dict(path=player_path,test=method.name,test_id=test_id,
    basis='本轮临时角色真实玩家技能输入与接触、落盘回执'))
   required.add(test_id)
 for owner in data['owners']:
  group=owner.get('group')
  if group not in current_tests:continue
  owner['original_requirement']=rules[group]['current_policy']
  ref=owner['actual_test_references'][0]
  old=ref['test'];name=current_tests[group]
  ref['test']=name
  ref['basis']='本轮对照物理长提示的实际施放回归'
  owner['tested_conditions']=[name if v==old else v for v in owner['tested_conditions']]
  required.add(ref['path'][:-3].replace('/','.')+'.ConditionalClosureTests.'+name)
 tests={r['path']for owner in data['owners']for r in owner['actual_test_references']}
 armor_path='static/skill_semantics/test_shendao_kuang_pojun.py'
 armor_tests=[method.name for cls in ast.parse((ROOT/armor_path).read_text('utf8')).body
              if isinstance(cls,ast.ClassDef) and cls.name=='KuangPojunArmorTests'
              for method in cls.body if isinstance(method,ast.FunctionDef) and method.name.startswith('test_')]
 tests.add(armor_path)
 required.update(armor_path[:-3].replace('/','.')+'.KuangPojunArmorTests.'+name for name in armor_tests)
 data['auxiliary_consumers'].append(dict(path=armor_path,sha256=sha(ROOT/armor_path),tests=armor_tests,
  basis='狂风破军实际施展霸体、末段保存重试与龙首山击水控制'))
 zhuo_path='static/skill_semantics/test_shendao_zhuo_players.py'
 zhuo_tests=[]
 for cls in ast.parse((ROOT/zhuo_path).read_text('utf8')).body:
  if not isinstance(cls,ast.ClassDef):continue
  for method in cls.body:
   if not isinstance(method,ast.FunctionDef) or not method.name.startswith('test_'):continue
   zhuo_tests.append(method.name)
   required.add(zhuo_path[:-3].replace('/','.')+'.'+cls.name+'.'+method.name)
 tests.add(zhuo_path)
 data['auxiliary_consumers'].append(dict(path=zhuo_path,sha256=sha(ROOT/zhuo_path),tests=zhuo_tests,
  basis='啄君眸玩家主击、失明与碎甲、破军玩家和NPC主目标的混合邻敌范围、源受方保存重试、原控制入口与目标代次'))
 for owner,path in((zhuo_wuqu,'static/skill_semantics/test_shendao_zhuo_wuqu.py'),
                    (zhuo_qisha,'static/skill_semantics/test_shendao_zhuo_qisha.py'),
                    (xiao_qisha,'static/skill_semantics/test_shendao_xiao_players.py'),
                    (xiao_qisha,'static/skill_semantics/test_career_motion_maintenance.py')):
  tests.add(path)
  for cls in ast.parse((ROOT/path).read_text('utf8')).body:
   if not isinstance(cls,ast.ClassDef):continue
   for method in cls.body:
    if not isinstance(method,ast.FunctionDef)or not method.name.startswith('test_'):continue
    test_id=path[:-3].replace('/','.')+'.'+cls.name+'.'+method.name
    owner['actual_test_references'].append(dict(path=path,test=method.name,test_id=test_id,
     basis='本轮实际玩家技能输入、接触、起手与受方写盘、源回执结算'))
    required.add(test_id)
 conditions='static/skill_semantics/test_career_target_conditions.py'
 tests.add(conditions)
 condition_ref=next(row for row in data['auxiliary_consumers'] if Path(row['path']).name==Path(conditions).name)
 condition_ref.update(path=conditions,sha256=sha(ROOT/conditions),basis='本轮实际运行的目标状态和江湖醉施放者增益配套测试')
 condition_ref['tests']=[method.name for cls in ast.parse((ROOT/conditions).read_text('utf8')).body
                         if isinstance(cls,ast.ClassDef) and cls.name=='TargetConditionTests'
                         for method in cls.body if isinstance(method,ast.FunctionDef) and method.name.startswith('test_')]
 required.update('static.skill_semantics.test_career_target_conditions.TargetConditionTests.'+name for name in condition_ref['tests'])
 test_functions={path:{node.name:node.lineno for node in ast.walk(ast.parse((ROOT/path).read_text('utf8')))
  if isinstance(node,ast.FunctionDef)}for path in tests}
 unresolved=[dict(owner=owner['owner'],path=ref['path'],test=ref['test'])for owner in data['owners']
  for ref in owner['actual_test_references']if ref['test']not in test_functions[ref['path']]]
 if unresolved:raise ValueError('候选审核仍引用已删除的实际测试: '+json.dumps(unresolved,ensure_ascii=False))
 modules=sorted(Path(p).with_suffix('').as_posix().replace('/','.')for p in tests)
 def snapshot():
  out=source_snapshot()
  for p in [BASE,Path(__file__),*(ROOT/p for p in tests)]:out[p.relative_to(ROOT).as_posix()]=sha(p)
  return out
 before=snapshot();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for module in modules:collect(unittest.defaultTestLoader.loadTestsFromName(module))
 successful=set()
 class ReviewResult(unittest.TextTestResult):
  def addSuccess(self,test):
   successful.add(test.id());super().addSuccess(test)
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=1,resultclass=ReviewResult).run(unittest.TestSuite(cases.values()))
 after=snapshot();changed=[p for p in set(before)|set(after)if before.get(p)!=after.get(p)]
 missing=sorted(required-successful)
 success=result.wasSuccessful()and not missing
 execution=dict(schema='description-wire-current-actual-revalidation-v1',modules=modules,
  tests=result.testsRun,test_ids=list(cases),success=success,seconds=round(time.monotonic()-started,3),
  required_test_ids=sorted(required),successful_test_ids=sorted(successful),missing_required_success=missing,
  skipped=[dict(test=test.id(),reason=reason)for test,reason in result.skipped],
  source_stable=not changed,source_before=before,source_after=after,changed_sources=changed,output=output.getvalue(),
  client_started=False,real_character_modified=False,physical_row_scope_retained=True)
 execution_path.write_text(json.dumps(execution,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:execution[k]for k in('tests','success','seconds','source_stable')},ensure_ascii=False),flush=True)
 if not success or changed:
  print(output.getvalue(),flush=True);raise ValueError('当前物理替换证据未更新：实际测试失败、指定用例未成功执行或执行期间源码变化')
 historical=copy.deepcopy(data)
 for owner in data['owners']:
  if 'current_module'in owner:
   owner['historical_module']=owner['current_module'];owner['current_module']=reference(ROOT/owner['current_module']['path'])
  if 'additional_real_consumers'in owner:owner['additional_real_consumers']=[reference(ROOT/r['path'])for r in owner['additional_real_consumers']]
  for ref in owner['actual_test_references']:
   ref.update(sha256=sha(ROOT/ref['path']),line=test_functions[ref['path']][ref['test']])
  if owner['owner']in pending:
   owner['offline_closure']=VERIFIED
   owner['tested_conditions']=owner.pop('validation_requirements')
   for ref in owner['actual_test_references']:
    ref['basis']='本次current_execution记录该完整test_id成功执行且全轮来源稳定'
 for row in data['physical_matrix']:
  if row['row_id']==11111024:
   row['offline_owner_states']={name:VERIFIED for name in PENDING_OWNERS}
   row['collateral_status']='actual_original_field64_cd_minus3000_once_sameStore_failure_retry_verified'
   row['manual_review_class']='offline_supported_context_replacement_and_collateral_evidence_available_for_manual_review'
 verified=sum(owner['offline_closure']==VERIFIED for owner in data['owners'])
 data['summary'].update(actual_offline_supported_context_owners=verified,
  partial_or_blocked_owners=len(data['owners'])-verified)
 data.update(schema='description-physical-wire-closure-current-revalidated-v1',historical_audit=reference(BASE),
       current_execution=reference(execution_path),current_source_revalidation='实际重验笑红尘七杀非玩家回满刀意和增伤50%，玩家切磋与自由战原输入、七杀排除、饮血、武曲、破军、红尘和事务重试；啄君眸三诀要维持回归。惊羽联动未闭合，客户端表现待实测。')
 expected=[(owner['owner'],VERIFIED if owner['owner']in pending else owner['offline_closure'])for owner in historical['owners']]
 if expected!=[(owner['owner'],owner['offline_closure'])for owner in data['owners']]:raise ValueError('重验超出11111024两个待验owner范围')
 CURRENT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':main()
