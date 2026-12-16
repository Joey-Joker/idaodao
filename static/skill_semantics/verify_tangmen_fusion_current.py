"""唐门融合、傀儡回执、独立持续攻击和共享事务的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_tangmen_fusion as fusion
MODULES=sorted({p.stem for pat in('test_tangmen_*.py','test_career_puppet_*.py')for p in HERE.glob(pat)}|{
 'test_career_tangmen_channels','test_career_tangmen_owned_channel','test_original_manual_groups','test_original_manual_chains',
 'test_career_sequence','test_career_cast_bridge','test_career_entry_resources','test_career_area_owner',
 'test_career_effects','test_career_action_owner','test_career_lifecycle','test_career_mechanic_dispatch',
 'test_career_tick_owner','test_career_drinking_owner','test_career_counter_owner','test_career_counter_production',
 'test_career_motion_owner','test_career_motion_bridge','test_career_motion_rebase','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_missing_damage',
 'test_career_sequence_immunity','test_career_incoming','test_career_incoming_runtime',
 'test_shenwei_fusion_contract','test_shenwei_fusion_team','test_taibai_fusion_contract',
 'test_zhenwu_fusion_contract','test_gaibang_fusion_contract'})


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
 report=dict(schema='tangmen-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(qisha_seconds=10,qisha_interval=.1,qisha_first_superarmor=1.44,
   qisha_first_single_nonplayer=2,qisha_xingyu_next_first=2,qisha_xingyu_window=10,qisha_periodic_nonplayer=3,
   pojun_superarmor=1.44,pojun_second_ruyan_seconds_per_hit=2,original_cooldowns_ms=[15000,10000],
   source='static/skills/description_lua_audit.json'),
  implemented=['正常文心选择与172；原15/10秒CD，原被替换暴雨/爆天星无施放授权；真实傀儡创建、安置、四点地形与socket回执',
   '七杀原14405006系数首爆，实际傀儡1000cm中心；首爆霸体1.44/实际仅一非玩家2/星雨10秒下次2，命名条款相乘',
   '首爆+100次0.1秒持续攻击，独立同线程原Store调度，LOCAL每次首爆原系数.1再乘非玩家3；10秒硬截止、迟到不补历史次数',
   '其他已付款技能改变generation不取消已付融合预算；星雨三次真实手动输入可并行，保留原输入Source/hold/Store约束',
   '破军原Category9条件仅在实际已确认安置傀儡时做源限定替换并保存原条件；两段LOCAL爆天星原数值/行为，短蓄力.3秒与二段间隔.3秒',
   '破军两段霸体1.44，只有第二段实际正伤害目标逐个减少乳燕准备2秒，空挥不减、同目标不重复',
   '傀儡重新安置等待实际回执后跟随新中心；同Store前重新验证傀儡/租约/星雨到期，分离或源消失撤销',
   '公共范围/层级/刷新，首爆独立调度同RNG实际命中数复算，致死一次奖励；初始/阶段失败无提前伤害/资源/阶段推进，重试不重复'],
  remaining=['敌对玩家结算生产者缺失，破军按玩家人数增伤仍未接；七杀禁PvP仅有消费者契约，非端到端',
   '持续独立伤害系数、破军两段原回调/动作关联未恢复，使用明确LOCAL系数/时长，不授予邻近隐藏技能',
   '原低空施放、客户端傀儡飞刀/旋转/爆发动画与碰撞未验；socket传输回执不代表实际客户端表现',
   '余下18个其他门派融合变体仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'tangmen_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
