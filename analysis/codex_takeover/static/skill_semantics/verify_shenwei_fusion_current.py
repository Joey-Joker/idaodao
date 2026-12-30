"""神威融合、共享调息/队伍/地形/事务去重回归；保留来源和真实存档指纹。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_shenwei_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_shenwei_*.py')}|{
 'test_career_action_owner','test_career_area_owner','test_career_tick_owner','test_career_sequence',
 'test_career_entry_resources','test_career_cast_bridge','test_career_lifecycle','test_career_effects',
 'test_career_sequence_immunity','test_career_mechanic_dispatch','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_incoming','test_career_incoming_runtime',
 'test_career_motion_owner','test_career_motion_bridge','test_career_motion_rebase','test_career_described_motion',
 'test_career_team_effects','test_shendao_team_source','test_shaolin_team_source','test_yihua_description_contract',
 'test_conglong_team_source','test_tianxiang_team_source','test_wanxiang_description_contract',
 'test_taibai_fusion_contract','test_zhenwu_fusion_contract'})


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
 report=dict(schema='shenwei-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(qisha_seconds=40,qisha_damage=1.2,qisha_incoming=.9,
   second_immunity_seconds=4,team_seconds=10,team_cooldown=.8,backwater_cooldown=.6,
   dragon_rage_discount_percent=5,dragon_hp_percent=1.5,hp_threshold_percent=20,
   pojun_zero_player_seconds=5,pojun_kuanglong_damage=1.7,pojun_tiger_range_cm=2500,
   original_cooldowns_ms=[60000,90000],source='static/skills/description_lua_audit.json'),
  implemented=['真实文心选择/原172入口、补满霸气、原60/90秒CD；一次同根无我二按保留首段CD、不补霸气或重放落点伤害',
   '七杀40秒、非玩家伤害1.2/入伤.9；旧背水诀要不叠加；断龙少5%霸气并扣1.5%最大HP，低于20%不扣',
   '破军真实type2目标点或施放时已登记目标位置，沿原2500cm施距/1000cm落点球及原伤害系数；四点地形校验后同Store结算',
   '破军实际落点结算才给零玩家5秒血怒，空地也生效；短压制、天龙瞬发、猛虎25米、狂龙1.7、云龙五次手动输入每式LOCAL双击75%',
   '七杀阻止技能回霸气；破军仅自然恢复禁令，不错误阻止伏龙等实际技能回复；有限二按及Store失败/到期/分离',
   '七杀10秒真实跨门派同队CD.8与自身CD.6相乘；原50米范围，付款前重验来源，同名不叠加，纯辅助/杀意/融合/通用排除',
   '实际公共落点球边界/物理层/刷新排除，地形失败、初始/二按/伤害提交失败无提前效果，重试和重复回包不重复结算'],
  remaining=['敌对玩家真实命中来源未接，破军人数增伤/CD缩减/15或25秒血怒/5或10秒无我/鼓舞仍待此来源；不以NPC数量冒充玩家',
   '七杀仇恨提升缺量化仇恨优先级消费者；当前无独立自然霸气恢复生产者；入伤原控副作用生产者缺失',
   '七杀PvP禁伤有消费者但无敌对玩家端到端；绝大部分武学排除表、云龙变式系数使用明确LOCAL解释',
   '客户端原跳跃曲线、独立云龙变式、空中施放、免控表现和碰撞/实际到达未验',
   '余下22个其他门派融合变体仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'shenwei_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
