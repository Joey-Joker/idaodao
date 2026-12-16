"""合并基础/融合审计引用和当前门派回归；记录当前源码前后指纹。"""
from pathlib import Path
import argparse,datetime,hashlib,io,json,re,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
HERE=Path(__file__).parent
REPORTS={
 0:['zhenwu_combined_verification_20261108.json'],
 1:['taibai_description_contract_20261108.json','taibai_longzhu_support_description_contract.json','taibai_huifeng_description_contract_20261108.json'],
 2:['shenwei_description_contract_20261108.json'],
 3:['gaibang_description_contract_20261108.json'],
 4:['tangmen_current_regression.json','tangmen_current_stable_regression.json','tangmen_current_final_facts_regression.json'],
 5:['wudu_description_contract_20261108.json'],
 6:['shaolin_description_contract_20261108.json'],
 7:['tianxiang_current_regression.json'],
 8:['shendao_description_regression_20261108.json'],
 9:['yihua_description_contract_20261108.json'],
 10:['conglong_description_contract_20261108.json'],
 11:['xueyi_description_contract_20261108.json'],
 12:['changsheng_current_regression.json'],
 13:['wanxiang_description_regression_20261108.json'],
}
SCHOOLS=('zhenwu','taibai','shenwei','gaibang','tangmen','wudu','shaolin',
 'tianxiang','shendao','yihua','conglong','xueyi','changsheng','wanxiang')
for career,name in enumerate(SCHOOLS):
 REPORTS[career].append(name+'_fusion_current_regression_20261108.json')
REPORTS[9].append('yihua_team_damage_current_regression_20261108.json')
REPORTS[2].append('shenwei_dingli_session_current_regression_20261108.json')
REPORTS[13].append('wanxiang_ranqing_current_regression_20261108.json')
for career in (2,3,6,8):
 REPORTS[career].append(SCHOOLS[career]+'_description_contract_20261122.json')
REPORTS[3].append('gaibang_player_counter_area_validation_20261123.json')
REPORTS[10].append('conglong_hualong_player_evidence.json')

def modules_from(value,out):
 if isinstance(value,dict):
  for item in value.values():modules_from(item,out)
 elif isinstance(value,list):
  for item in value:modules_from(item,out)
 elif isinstance(value,str):
  out.update(re.findall(r'\bstatic\.(?:(?!test_)[A-Za-z_]\w*\.)*test_[A-Za-z_]\w*',value))
  if value.startswith('test_')and(HERE/(value.split('.')[0]+'.py')).is_file():out.add('static.skill_semantics.'+value.split('.')[0])
  if value.startswith('static/')and value.endswith('.py')and Path(value).name.startswith('test_')and(ROOT/value).is_file():out.add(value[:-3].replace('/','.'))

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--output',type=Path)
 parser.add_argument('--source-workspace',type=Path,help='隔离副本的原工作区；仅记录来源，不把副本存档检查当成真实存档检查')
 args=parser.parse_args();isolated=args.source_workspace is not None
 source_workspace=args.source_workspace.resolve()if isolated else ROOT
 if isolated and(source_workspace==ROOT or not source_workspace.is_dir()):parser.error('--source-workspace必须是与当前验证副本不同的现有原工作区')
 report_path=args.output if args.output is not None else HERE/('school_description_isolated_regression_20261116.json'if isolated else'school_description_current_regression_20261116.json')
 report_path=report_path.resolve()
 if isolated and not report_path.is_relative_to(ROOT):parser.error('隔离验证必须写入副本内的报告和日志')
 if report_path.exists()or report_path.with_suffix('.log').exists():parser.error('保留已有验证证据；请用--output指定尚不存在的报告和日志')
 external_paths=(ROOT.parents[1]/'analysis/protect/out/client_text_nr2.bin',
  ROOT.parents[1]/'analysis/protect/out/client_text_nr2.map.json',ROOT.parents[1]/'XVersion/WuXia_Client_dx12.exe')
 def external_snapshot():
  values={}
  for file in external_paths:
   with file.open('rb')as stream:values[str(file)]=hashlib.file_digest(stream,'sha256').hexdigest()
  return values
 external_before=external_snapshot()
 saves={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 from static.skill_semantics.audit_description_forms import source_snapshot
 by_career={};inputs={}
 for career,names in REPORTS.items():
  modules=set()
  for name in names:
   path=HERE/name;inputs[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
   modules_from(json.loads(path.read_bytes()),modules)
  modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_'+SCHOOLS[career]+'_*.py'))
  if career==0:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_*.py'))
  if career==10:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_conglong_*.py'))
  if career==12:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_changsheng_*.py'))
  if career==11:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_career_sister*.py'))
  if career==9:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_career_image*.py'))
  if not modules:raise ValueError('缺少门派实际回归引用: '+str(career))
  by_career[career]=sorted(modules)
 modules=sorted({m for items in by_career.values()for m in items})
 modules+=['static.skill_semantics.test_career_wire_publication','static.skill_semantics.test_career_target_motion_bridge']
 modules+=['static.combat.test_common_buff_conditions','static.combat.test_common_buff_recovery','static.combat.test_dungeon_damage']
 modules+=['static.skill_semantics.test_damage_catalog_copy_contract','static.skill_semantics.test_weiming_closure_contract','static.skill_semantics.test_skill_deadline_latency','static.skill_semantics.test_drinking_catalog_copy_contract','static.skill_semantics.test_same_root_row_stamp','static.skill_semantics.test_motion_bridge_validation_cost']
 modules+=['static.skill_semantics.test_youyu_snapshot_profile_copy','static.skill_semantics.test_youyu_ordinary_execution_gate','static.skill_semantics.test_youyu_coordinator_concurrency','static.skill_semantics.test_youyu_ordinary_delivery_race']
 modules+=['static.skill_semantics.test_phase_resolution_profile_bytes','static.skill_semantics.test_sequence_unused_row','static.skill_semantics.test_manual_image_receipt','static.skill_semantics.test_knack_owned_overlay']
 modules+=['static.skill_semantics.test_owner_fact_roster','static.skill_semantics.test_resource_tick_receipt','static.skill_semantics.test_player_stamp_sort']
 modules+=['static.shenbing.test_shenbing_routed_hits']
 modules+=['static.skill_semantics.test_native_air_fact','static.skill_semantics.test_public_zhenwu_array_session']
 modules+=['static.skill_semantics.player_chongying_weiming_20261117.test_chongying_weiming','static.skill_semantics.player_chongying_weiming_20261117.test_cast_contract']
 modules+=['static.skill_semantics.player_chongying_20261117.test_player_chongying','static.skill_semantics.player_chongying_20261117.self_projection.test_self_projection']
 modules+=['static.skill_semantics.player_source_projection_20261117.test_projection']
 modules+=['static.skill_semantics.player_chongying_heguang_20261117.'+name for name in('test_entry','test_three_stage','test_control_contract','test_control_lifecycle_candidate','test_committed_view_contract','test_heguang_paid_source_contract','test_tianxiang_control_consumer','test_tianxiang_public_route_contract')]
 modules+=['static.skill_semantics.player_daosheng_20261117.'+name for name in('test_main','test_boundaries','test_wuqu','test_wuqu_contract','test_control_overlap','test_control_session','test_defense','test_drinking_projection')]
 modules+=['static.skill_semantics.player_chongying_daosheng_20261117.'+name for name in('test_main','test_contract','test_store_visibility')]
 modules+=['static.skill_semantics.player_daosheng_driver_20261117.'+name for name in('test_main','test_qisha','test_boundaries','test_contract')]
 modules+=['static.skill_semantics.player_wuji_20261117.'+name for name in(
  'test_main','test_boundaries','test_lifecycle','test_area','test_area_outcomes',
  'test_area_npc_anchor','test_source_close','test_npc_hit_contract')]
 modules+=['static.skill_semantics.test_player_combat_transfer',
  'static.skill_semantics.test_yihua_wuyun_shared',
  'static.skill_semantics.test_gaibang_player_counter',
  'static.skill_semantics.test_gaibang_player_counter_boundaries',
  'static.skill_semantics.test_shendao_public_counter',
  'static.skill_semantics.test_current_contract_regression_input',
  'static.skill_semantics.test_school_description_matrix_input',
  'static.skill_semantics.test_school_description_release_state',
  'static.skill_semantics.test_current_feature_matrix_status']
 modules+=['static.skill_semantics.'+p.stem for p in HERE.glob('test_longshou_party*.py')]
 modules=sorted(set(modules));loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for module in modules:collect(loader.loadTestsFromName(module))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 test_ids=list(cases);suite=unittest.TestSuite(cases.values());cases.clear()
 def snapshot():
  out=source_snapshot();paths=set(ROOT.glob('*.py'))
  paths.update((ROOT/'static/careers/staged_cast_candidates.json',HERE/'career_contract_inventory.json',
   HERE/'description_local_policy_current.json',HERE/'school_description_audit_20261107.json'))
  directories={HERE,ROOT/'static/combat',ROOT/'static/world_mobs'}|{(ROOT/(m.replace('.','/')+'.py')).parent for m in modules}
  for directory in directories:paths.update(directory.glob('*.py'))
  for path in paths:out[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
  return out
 before=snapshot()
 started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 class Result(unittest.TextTestResult):
  def startTest(self,test):
   super().startTest(test)
   if self.testsRun%25==1:print('执行',self.testsRun,'/',len(test_ids),test.id(),flush=True)
  def stopTest(self,test):
   super().stopTest(test)
   if self.testsRun%100==0:print('完成',self.testsRun,'/',len(test_ids),'失败',len(self.failures),'错误',len(self.errors),flush=True)
  def addFailure(self,test,err):
   super().addFailure(test,err);print('FAIL',test.id(),flush=True)
  def addError(self,test,err):
   super().addError(test,err);print('ERROR',test.id(),flush=True)
 print('门派',len(by_career),'模块',len(modules),'不同测试',len(test_ids),flush=True)
 with report_path.with_suffix('.log').open('w',encoding='utf8',buffering=1)as output:
  result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Result).run(suite)
 after=snapshot();changed=[p for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)]
 inputs_stable=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==stamp for p,stamp in inputs.items())
 saves_after={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 saves_unchanged=saves==saves_after;external_after=external_snapshot();external_stable=external_before==external_after
 report=dict(schema='all-school-current-description-unique-regression-v1',command=[sys.executable,*sys.argv],started_at=started,seconds=round(time.monotonic()-timer,3),
  validation_environment='isolated_snapshot'if isolated else'workspace',validation_root=str(ROOT),source_workspace=str(source_workspace),
  validation_scope='仅验证当前副本字节及列明的外部只读输入；不证明原工作区源码或真实角色存档稳定，也不授予当前发布冻结'if isolated else'当前工作区实际执行的回归及本地角色文件前后检查',
  career_modules=by_career,modules=modules,tests=result.testsRun,test_ids=test_ids,successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],
  skipped=[dict(test=t.id(),reason=why)for t,why in result.skipped],source_stable=not changed,source_before=before,source_after=after,changed_sources=changed,
  selection_reports=inputs,selection_reports_stable=inputs_stable,
  external_inputs_before=external_before,external_inputs_after=external_after,external_inputs_stable=external_stable,
  character_file_pattern='role_inventory_*.mall.json',local_character_before=saves,local_character_after=saves_after,
  copied_character_before=saves if isolated else None,copied_character_after=saves_after if isolated else None,
  copied_character_unchanged=saves_unchanged if isolated else None,
  real_character_before=None if isolated else saves,real_character_after=None if isolated else saves_after,
  real_character_unchanged=None if isolated else saves_unchanged,client_validated=False,goal_complete=False)
 report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','validation_environment','source_stable','selection_reports_stable','external_inputs_stable','copied_character_unchanged','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(report_path.with_suffix('.log').read_text(encoding='utf8')[-18000:],flush=True)
 if not(result.wasSuccessful()and not changed and inputs_stable and saves_unchanged and external_stable):raise SystemExit(1)

if __name__=='__main__':main()
