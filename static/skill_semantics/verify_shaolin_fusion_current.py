"""少林融合施法共鸣/聚拢/原阵法与共享事务的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_shaolin_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_shaolin_*.py')}|{
 'test_original_manual_groups','test_original_manual_chains','test_career_sequence','test_career_cast_bridge',
 'test_career_entry_resources','test_career_area_owner','test_career_effects','test_career_action_owner',
 'test_career_lifecycle','test_career_mechanic_dispatch','test_career_tick_owner','test_career_drinking_owner',
 'test_career_counter_owner','test_career_counter_production','test_career_motion_owner','test_career_motion_bridge',
 'test_career_motion_rebase','test_career_target_motion','test_career_target_motion_bridge','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_missing_damage','test_career_team_effects',
 'test_career_sequence_immunity','test_career_incoming','test_career_incoming_runtime',
 'test_shenwei_fusion_contract','test_shenwei_fusion_team','test_taibai_fusion_contract',
 'test_zhenwu_fusion_contract','test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract'})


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
 report=dict(schema='shaolin-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(resonance_maximum_per_second=1,ash_cooldown_reduction_ms=11000,
   original_cooldowns_ms=[12000,25000],source='static/skills/description_lua_audit.json'),
  implemented=['正式文心选择/正常172，原12/25秒CD，开启即减寂灭11秒；无我/天王根不重新授予',
   'LOCAL6秒500cm固定金钟阵，阵内本人实际成功施放门派主动技能时共鸣，排除融合自身/姿态/被动/通用；空目标仍消费触发，一秒最多一次',
   '共鸣取原被替换天王11006201数字3倍，不继承旧无我诀要增益/免伤/周期伤害；无施法时无自动伤害，离阵/到期不触发',
   '七杀第一实际阶段对初始登记代次内NPC聚拢到原阵心，四点地形回包与原Store先成功，再原NPC Move7；免控/范围外/跨层/刷新排除',
   '破军明王按明确LOCAL原怒僧110100解释，起手额外原天王落击数值1.5倍/0.6秒蓄力、其间免控租约，仍创建阵与减CD；原姿态身份及独立诸邪行为未恢复',
   '无生自身与真实队友增益进入共鸣派生公式且不重复；来源在付款前消失/到期整次报价拒绝',
   '初始/共鸣/聚拢Store失败回滚HP/RNG/CD/触发次数/移动，迟到地形及重复回包不重放；致死原奖励一次，分离撤销'],
  remaining=['原阵法时长/范围/共鸣独立系数未恢复，使用明确LOCAL6秒500cm与原天王数值3倍；绝大部分武学排除表按当前门派主动根解释',
   '本安装其他原文只说明雅/怒，明王仅见本融合条款，官网检索未取得对应说明；明王→怒僧与额外1.5倍天王为明确LOCAL解释，不是原服身份或回调验证',
   '敌对玩家伤害/控制源尚缺，七杀禁PvP只有消费者契约；原NPC入控副作用、阵法/诸邪动画、跳跃碰撞与实际到达未验',
   '余下15个融合变体（包含五毒破军）仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'shaolin_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
