"""真武融合真实入口及受影响共享结算回归，保留历史全门派基线。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_zhenwu_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_zhenwu_*.py')}|{
 'test_career_action_owner','test_career_area_owner','test_career_tick_owner','test_career_sequence',
 'test_career_entry_resources','test_career_cast_bridge','test_career_lifecycle',
 'test_career_target_motion','test_career_target_motion_bridge','test_career_motion_owner',
 'test_career_motion_bridge','test_wanxiang_path_selection','test_career_team_effects',
 'test_career_effects','test_career_sequence_immunity','test_career_image_profile'})


def snapshot():
 out=source_snapshot()
 for p in [*ROOT.glob('*.py'),*HERE.glob('*.py')]:out[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 return out


if __name__=='__main__':
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName('static.skill_semantics.'+name))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 before=snapshot();saves={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 output=io.StringIO();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 class Result(unittest.TextTestResult):
  def stopTest(self,test):
   super().stopTest(test)
   if self.testsRun%50==0:print('完成',self.testsRun,'/',len(cases),'失败',len(self.failures),'错误',len(self.errors),flush=True)
  def addFailure(self,test,err):
   super().addFailure(test,err);print('FAIL',test.id(),flush=True)
  def addError(self,test,err):
   super().addError(test,err);print('ERROR',test.id(),flush=True)
 print('模块',len(MODULES),'不同测试',len(cases),flush=True)
 result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Result).run(unittest.TestSuite(cases.values()))
 after=snapshot();same_saves=saves=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 report=dict(schema='zhenwu-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,duration_seconds=4,second_window_seconds=5,radius_cm=600,near_radius_cm=400,
   cadence_seconds=1,first_pulse='首次已付款后轮询；地形等待不提前提交，无历史补tick',
   pulse_multiplier=.5,second_multiplier=3,pojun_extra_enemy_multiplier=.2,
   coefficient_leaf=18101101,determination_multiplier=0,qisha_max_range_cm=2000,qisha_stop_cm=150,
   pojun_path_cm=1000,pojun_path_width_cm=400,end_rule='4秒到期、角色离原地超过10cm或施放另一已接描述技能；后二段窗口只用一次',
   source='用户明确授权离线数值；本安装资源有原技能/动作/冷却但无完整原阵法时长和伤害回调'),
  implemented=['已选融合根授权、原28/40秒CD、被替换基础技能保持不可施放',
   '真实172资源填满/字段状态/定时伤害/同Store地形聚拢；七杀每实际脉冲恢复阴阳',
   '破军近身压制、结束击飞、实际范围人数增伤；七杀单目标二段与破军实际地形路径二段',
   '失败不提前改HP/资源/RNG/定时状态；死亡原奖励一次；分离/刷新撤销待执行目标地形',
   '动愈不再修改融合后已移除上善的冷却，也不擅自缩短融合冷却'],
  remaining=['真实敌对玩家伤害/控制/人数生产通路未实现；破军当前NPC部分不等于PvP完成',
   '现有NPC入伤缺控制副作用生产来源；霸体租约及prevent_control动作尚不能证明真实敌方控制已被阻止',
   '召影、阵法与二段客户端表现、空中施放和实际物理到达未验；二段仍用当前融合根原动作',
   '另26个融合变体尚待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'zhenwu_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
