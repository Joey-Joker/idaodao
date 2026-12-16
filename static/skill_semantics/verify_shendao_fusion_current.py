"""神刀融合/神鹰/旋转入伤/队伍会伤及共享事务的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_shendao_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_shendao_*.py')}|{
 'test_original_manual_groups','test_original_manual_chains','test_career_additional_owner',
 'test_description_wire_combat_closure','test_career_current_conditional_closure','test_career_sequence','test_career_cast_bridge','test_career_entry_resources',
 'test_career_area_owner','test_career_effects','test_career_action_owner','test_career_lifecycle',
 'test_career_mechanic_dispatch','test_career_tick_owner','test_career_drinking_owner',
 'test_career_counter_owner','test_career_counter_production','test_career_counter_motion',
 'test_career_counter_motion_production','test_career_motion_owner','test_career_motion_bridge','test_career_motion_rebase',
 'test_career_description_selection','test_career_bound_selectors','test_career_selection_lifetime',
 'test_career_missing_damage','test_career_team_effects','test_career_speed_owner','test_career_sequence_immunity',
 'test_career_incoming','test_career_incoming_runtime','test_shenwei_fusion_contract','test_shenwei_fusion_team',
 'test_taibai_fusion_contract','test_zhenwu_fusion_contract','test_gaibang_fusion_contract',
 'test_tangmen_fusion_contract','test_wudu_fusion_contract','test_shaolin_fusion_contract','test_tianxiang_fusion_contract'})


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
 report=dict(schema='shendao-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(qisha_daoyi=20,qisha_armor_seconds=3.5,team_crit_damage_add=.1,
   qisha_nonplayer_damage=1.2,eagle_maximum_once_seconds=2,original_cooldowns_ms=[60000,90000],
   source='static/skills/description_lua_audit.json'),
  implemented=['真实文心/正常172，原60/90秒CD，被替换原沧海与天将不授予；七杀起手20刀意/击飞/3.5秒免控、原19150002marker，无未描述起手HP伤害',
   '七杀LOCAL15秒沧海强化斩血海增距/浪子与鹰击原hold.7/狂风25%会心；被动外攻5%变10%、刀意回复3变6，非玩家1.2不叠旧沧海诀要',
   '真实队友10%会伤来源，无论基础或融合沧海同名不叠加；公共来源不依赖私有created字段；离队/过期/出范围/提交前变化检查',
   '神鹰每2秒一次实际正伤害NPC协同，沿已学鹰击原数值，原追加拥有者同Store消费、不递归；原天地风火追加断后独立续段也能触发',
   '修复原破绽消费者与新增神鹰凭据封存顺序冲突，狂风/其他原神刀命中不丢失；额外啄星辰范围同样应用融合非玩家1.2和实际被动外攻1.1',
   '破军LOCAL8次375ms原天地风火数值/500cm圆+末段原断中流数值3倍/前方1000x400，原融合行为保留；同目标多阶段去重与原CD90秒',
   '破军真实NPC入伤每事件提高末斩20%，原HP损伤不被格反取消，失败Store不加次数；末段批次统一强化一次，结束/其他技能取消增速和免控租约',
   '实际原Roles速度基线500→750→500、公共前后范围/层级/刷新边界、初始/命中/入伤/末段失败回滚、迟到4秒截止、重试不重复与分离'],
  remaining=['敌对玩家生产路径缺失，破军旋转人数增伤及神鹰禁玩家效果仍未完成端到端；没有以NPC人数冒充玩家',
   '神鹰实际实体/独立协同动画、破军旋转/末斩原独立段数/速度/系数未恢复，采用明确LOCAL原数值来源，不授予隐藏技能',
   '原NPC入控副作用、客户端霸体/移动速度/动作与碰撞未验；原速度包与免控租约不能证明客户端表现',
   '余下11个融合变体（包含五毒破军）仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'shendao_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
