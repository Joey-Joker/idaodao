"""丐帮两种融合及受影响公共事务去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_gaibang_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_gaibang_*.py')}|{
 'test_career_sequence','test_career_cast_bridge','test_career_entry_resources','test_career_area_owner',
 'test_career_effects','test_career_action_owner','test_career_lifecycle','test_career_mechanic_dispatch',
 'test_career_known_self_buffs','test_career_current_conditional_closure','test_career_self_conditions',
 'test_career_counter_owner','test_career_counter_production','test_career_counter_motion',
 'test_career_counter_motion_production','test_career_motion_owner','test_career_motion_bridge',
 'test_career_motion_rebase','test_career_described_motion','test_career_description_selection',
 'test_career_bound_selectors','test_career_selection_lifetime','test_career_missing_damage',
 'test_career_sequence_immunity','test_career_incoming','test_career_incoming_runtime',
 'test_shenwei_fusion_contract','test_shenwei_fusion_team','test_taibai_fusion_contract','test_zhenwu_fusion_contract'})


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
 report=dict(schema='gaibang-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(hit_force=100,qisha_full_force_multiplier=1.5,
   qisha_full_nonplayer_extra=1,qisha_nonplayer_extra=3,benlei_cd_first_second_ms=-500,benlei_cd_third_ms=-1000,
   pojun_not_controlled_cd_delta_ms=-15000,original_cooldowns_ms=[30000,37000],
   source='static/skills/description_lua_audit.json'),
  implemented=['正式融合选择后正常172/原根系数，命中回100力；满力单次消费100，醉饮免耗保留，空挥不回力',
   '七杀选定NPC且原14米施距，原文额外300%为4倍；满力1.5与非玩家额外100%为2倍，LOCAL独立命名条款相乘总12倍',
   '七杀击飞和满力真气紊乱有限租约；不授予被融合替换的离弦/虎尾技能入口',
   '破军地形确认的LOCAL500cm前进，原前方1000cm长度与LOCAL600宽/300高差；满力1.5、真实非受控CD37减15=22秒',
   '破军受控读取既有原同职业Category1/4来源消费者；孤立来源记录只验调息分支，不冒称原NPC入控已实现',
   '奔雷三个实际手动输入分别减融合CD0.5/0.5/1秒，多目标/自动子阶段不会重复；末段仍加50技，不再重置已移除虎尾',
   '醉饮二按在虎尾被融合后沿原正常13122001数值与原行为完成真实伤害，原格反仍只闪避/击飞不添加伤害',
   '公共实际前后/侧界/楼层/刷新排除、空挥、初始和阶段Store失败回滚、地形失败、重复回包及分离'],
  remaining=['真实敌对玩家命中生产者缺失，破军2玩家5秒霸体与醉饮破军多玩家纵酒强化仍待来源；没有用NPC数量代替玩家',
   '七杀禁玩家施放/禁伤是消费者契约，未完成PvP端到端；NPC没有轻功生产者供真气紊乱端到端验证',
   '原入站压制/其他控制生产者缺失；孤立原Buff消费者的受控CD分支测试不等于实战控制验收',
   '客户端原前跃下砸/击飞动作、碰撞及实际物理到达未验；地形500cm路径为明确LOCAL规则',
   '余下20个其他门派融合变体仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'gaibang_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
