"""寄魂七杀/破军目标边界、原潜行与飞雀费用和共享事务的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_wudu_fusion as fusion
MODULES=sorted({'static.skill_semantics.'+p.stem for p in HERE.glob('test_wudu_*.py')}|
 {'static.skill_semantics.'+m for m in(
 'test_career_wudu_tracking','test_career_dedicated_bridge','test_original_manual_groups','test_original_manual_chains',
 'test_career_sequence','test_career_cast_bridge','test_career_entry_resources','test_career_area_owner',
 'test_career_effects','test_career_action_owner','test_career_lifecycle','test_career_mechanic_dispatch',
 'test_career_tick_owner','test_career_drinking_owner','test_career_counter_owner','test_career_counter_production',
 'test_career_motion_owner','test_career_motion_bridge','test_career_motion_rebase','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_missing_damage',
 'test_career_sequence_immunity','test_career_incoming','test_career_incoming_runtime',
 'test_shenwei_fusion_contract','test_shenwei_fusion_team','test_taibai_fusion_contract',
 'test_zhenwu_fusion_contract','test_gaibang_fusion_contract','test_tangmen_fusion_contract')}|
 {'static.combat.test_entry_world','static.combat.test_wudu_chuanfeng_hit_repair','static.combat.test_wudu_chuanfeng_fast_repair',
  'static.learning.test_common_skills','static.combat.test_common_transaction_hooks','static.combat.test_common_buff_conditions',
  'static.combat.test_common_buff_recovery','static.combat.test_roll_completion_repair'})


def snapshot():
 out=source_snapshot()
 for p in [*ROOT.glob('*.py'),*HERE.glob('*.py'),*(ROOT/'static/combat').glob('*.py')]:out[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 return out


if __name__=='__main__':
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName(name))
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
 report=dict(schema='wudu-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=MODULES,tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=[fusion.QISHA],reviewed_unimplemented_variants=[fusion.POJUN],
  variant_status='Qisha_NPC_implemented_with_open_boundaries_Pojun_player_producer_pending',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(enhancement_seconds=15,maximum_stacks=10,stealth_seconds=5,
   nonplayer_multiplier=1.25,qisha_original_cd_ms=55000,pojun_original_cd_ms=75000,
   source='static/skills/description_lua_audit.json'),
  implemented=['真实文心/172七杀起手15秒强化及LOCAL15秒灭敌，初始一次二段；按原声明子段分成实际输入，无旧子段额外生命伤害，原55秒CD',
   '十字/黑雾每次实际非玩家正伤害按目标增加一层上限10，狂蜂消耗10层取LOCAL原系数10倍；灭敌期间非玩家1.25',
   '灭敌1.25也进入魂蛊原爆裂及破军扩散的真实派生公式；已防御主击派生流血/饮血范围不重复乘；魂蛊报价跨灭敌到期拒绝提交',
   '二段真实原171110潜行marker5秒，下一技能/真实NPC击中解除，融合不获得旧潜行1.5秒免伤；原未融合潜行仍保留免伤',
   '飞雀原费用所有者在付款前读取真实融合状态，零蜃气可免耗，无扣后退款；七杀实际落地命中刷新一次二段及LOCAL影刺内部CD',
   '融合后索命与穿风翻滚不授予上挑窗口，索命原魂蛊仍生效；影刺统一合并原三段实际flat/factor/gongli为一次伤害，命中原凤凰CD/Tracking魂蛊保持原所有者',
   '修复公共影刺Tracking提交被普攻免写优化绕过；只有真实marker消费或魂蛊提交才需要额外Store，普通无持久化变化普攻保留原路径',
   '原已授权通用翻滚成功时同原Entry计划清除逻辑潜行，与原marker取消一致，失败Store两者都保留，避免标记消失后还能影刺',
   '初始/二段/狂蜂层数/入伤/黑雾多目标/公共影刺Store失败回滚，原期限/报价跨期限/分离/明确选敌/刷新目标检查',
   '破军按原文拒绝NPC并保持资源/状态/CD无变化，未把此边界测试算成破军修复'],
  remaining=['破军17150011要求真实玩家：15秒植蛊/附近玩家8m的5或15秒强化、命中加深、二段不因受击移除、影刺寄魂和飞雀寄魂追踪/刷新等整条真实生产通路尚未接入',
   '七杀对玩家禁伤与真实NPC控制/穿风原生上挑动画、低空、潜行呈现、影刺原独立调息来源仍待端到端验收',
   '灭敌时长15秒、狂蜂巨量10倍及影刺内部3秒是明确LOCAL缺参规则；影刺合并保留原LifeDamageParam，当前公共计算器仍不消费该原未知字段',
   '余下17个融合变体（包含五毒破军）仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'wudu_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
