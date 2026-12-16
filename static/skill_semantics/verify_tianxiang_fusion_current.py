"""流风逐雨真实队伍/地形/付款/接收者Store与共享结算去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_tianxiang_fusion as fusion
MODULES=sorted({'static.skill_semantics.'+p.stem for p in HERE.glob('test_tianxiang_*.py')}|
 {'static.skill_semantics.'+m for m in(
 'test_career_tianxiang_explosions','test_career_tianxiang_mark_channel','test_original_manual_groups',
 'test_career_sequence','test_career_cast_bridge','test_career_entry_resources','test_career_area_owner',
 'test_career_effects','test_career_action_owner','test_career_lifecycle','test_career_mechanic_dispatch',
 'test_career_tick_owner','test_career_drinking_owner','test_career_counter_owner','test_career_counter_production',
 'test_career_motion_owner','test_career_motion_bridge','test_career_motion_rebase','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_missing_damage','test_career_team_effects',
 'test_career_sequence_immunity','test_career_incoming','test_career_incoming_runtime','test_taibai_return_owner',
 'test_yihua_description_contract','test_shenwei_fusion_contract','test_shenwei_fusion_team','test_taibai_fusion_contract',
 'test_zhenwu_fusion_contract','test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
 'test_shaolin_fusion_contract','test_shaolin_team_source','test_shendao_team_source','test_conglong_team_source')}|
 {'static.combat.test_entry_world','static.combat.test_common_transaction_hooks','static.learning.test_common_skills'})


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
 report=dict(schema='tianxiang-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=MODULES,tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='real_party_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(xiang_per_second=2,original_cast_range_cm=1800,original_cooldowns_ms=[0,0],
   pojun_followed_player_damage_add=.05,source='static/skills/description_lua_audit.json'),
  implemented=['正式文心选择/正常172、原18米友方选择，仅治疗姿态真实小队活体目标；两个被替换原根不授予，原CD0保留',
   '每秒真实费用2香意与治疗姿态自然回复1分开，迟到不补历史；七杀LOCAL600cm队友最大HP2%，破军目标与本人5%且自选不重复',
   '本人支付/治疗请求由源方Store提交，队友真实各自Store消费一次；原清心租约仅刷新本人已付费同代次目标，七杀目标、破军目标及自身',
   '跟随由已付费根/原行为/真实新鲜队友位置驱动四点地形，LOCAL30m边界停150cm，每秒一次；等待地形不提前付费/治疗/发移动，目标移动则重新查询',
   '原Coordinator拒绝跟随中的有效自主4路径，允许C位置报告；未改角色存档坐标，不以路径事件31冒充客户端实际到达',
   '二按/其他武学/通用翻滚/受控/香意不足/目标离队断线过期或跨层终止；二按即使旧目标离队也能停止；分离清理跟随与免控租约',
   '破军免控租约与原Incoming防控请求；真实跟随来源发布七杀双人禁PvP、破军被跟随者对玩家1.05，当前只能验消费者边界',
   '公共与私有真实两/三socket队伍，范围、失败源方/接收者/移动Store回滚、重复消费、目标在提交前变更和观察到达后不重复移动'],
  remaining=['无敌对玩家HP/伤害生产路径，七杀禁PvP与破军对玩家5%只有真实付款来源下消费者检查，未称PvP端到端',
   '原NPC入站控制副作用缺失，停止/免控只验账本消费者与已产生租约，未称真实控制效果验收',
   '原客户端禁止自主移动、自动跟随/治疗动作/碰撞及物理到达未验；服务端4输入拦截和发送原路径不能证明原生表现',
   '缺失治疗系数/春风范围/跟随追距/停距按明确LOCAL2%/5%、600/3000/150cm；原完整跟随调度和动作参数未恢复',
   '余下13个融合变体（包含五毒破军）仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'tianxiang_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
