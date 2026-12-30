"""移花融合当前部分完成项与共享伤害/幻象/队伍事务的实际去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_yihua_fusion as fusion
MODULES=sorted({p.stem for pattern in('test_yihua_*.py','test_career_image*.py')for p in HERE.glob(pattern)}|{
 'test_career_action_owner','test_career_additional_owner','test_career_area_owner','test_career_cast_bridge',
 'test_career_effects','test_career_entry_resources','test_career_sequence','test_career_lifecycle',
 'test_career_mechanic_dispatch','test_career_tick_owner','test_career_description_selection',
 'test_career_team_effects','test_career_owner_facts','test_career_target_motion_bridge',
 'test_original_manual_groups','test_original_manual_chains','test_description_wire_combat_closure',
 'test_career_current_conditional_closure','test_career_missing_damage','test_career_bound_selectors',
 'test_zhenwu_fusion_contract','test_taibai_fusion_contract','test_shenwei_fusion_contract','test_shenwei_fusion_team',
 'test_zhenwu_target_presentation',
 'test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
 'test_shaolin_fusion_contract','test_tianxiang_fusion_contract','test_shendao_fusion_contract'})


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
 report=dict(schema='yihua-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=[],partial_variants=[fusion.QISHA],variant_status='Qisha_self_mirror_and_party_crit_partial_teammate_mirror_and_Pojun_pending',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(layers=7,hold_seconds=16,decay_seconds=2.5,conflicting_total_seconds=26,
   image_seconds=5,boss_multiplier=1.1,original_cooldowns_ms=[60000,90000],source='static/skills/description_lua_audit.json'),
  implemented=['正式文心200级七杀选择→正常172，原60秒CD，原解玉语/天地醉心不重新授予；起手立即7层，每层10%会伤，LOCAL16秒后2.5秒减层、33.5秒结束',
   '自身真实NPC命中/大音独立周期伤害继承醉心；头目1.1与普通敌人区别；真实队友命中会伤立即生效、同名取最强；离队/跨层/距离/过期/陈旧来源及提交跨衰减拒付',
   '七杀5秒幻象沿实际已选新根、原模型和独立RID、四点地形/同Store/真实socket发送确认；本人选中原镜像RID172执行原主击，只结算一次本体HP，失败不扣HP不推进RNG',
   '公共/私有NPC路径、原发送队列等待中的独立地形请求、真实目标刷新失效、分离清理、原飞行终点绑定幻象；不借同本体附加控制/伤害',
   '漱玉珑铸不再调整融合已移除解玉语CD，也不擅自转移为减少融合CD；解压制消费者只移除压制，保留浮空/束缚；破军明确拒绝NPC'],
  remaining=['七杀队友攻击幻象仍未完成：现有World/Dungeon的NPC图与HP由各连接独立持有；需要实际跨连接伤害交付、来源验证、原本体HP/奖励所有者、接收方独立事务和客户端实体交付，不能拿队友本地NPC冒充同一本体',
   '破军真实敌方玩家植入/5米最多其他4名玩家链接/50%共受和25米3秒护阵仍待实现，拒绝NPC不能算完成',
   '七杀禁玩家伤害仅规则消费者，原NPC压制生产者与客户端实际解控/幻象呈现/动画/碰撞未验证；26秒总时长冲突已明确采用LOCAL33.5秒逐层解释',
   '总目标仍未完成；保留原17种已接离线结算，11种待修，移花七杀仅作为其中部分进展，不提升已完成计数'],client_validated=False,goal_complete=False)
 path=HERE/'yihua_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
