"""幻灵斩尘、原PreCast/选敌与共享结算的实际去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_changsheng_fusion as fusion
import native_changsheng_fusion_puppet as puppet
MODULES=sorted({p.stem for pattern in('test_changsheng_*.py','test_career_sister*.py')for p in HERE.glob(pattern)}|{
 'test_career_action_owner','test_career_additional_owner','test_career_area_owner','test_career_cast_bridge',
 'test_career_effects','test_career_entry_resources','test_career_sequence','test_career_sequence_immunity','test_career_lifecycle',
 'test_career_mechanic_dispatch','test_career_tick_owner','test_career_description_selection',
 'test_career_team_effects','test_career_owner_facts','test_career_target_motion_bridge',
 'test_career_incoming','test_career_incoming_runtime','test_career_current_conditional_closure',
 'test_original_manual_groups','test_original_manual_chains','test_description_wire_combat_closure',
 'test_career_missing_damage','test_career_bound_selectors','test_career_selection_lifetime',
 'test_career_speed_owner','test_career_counter_owner','test_career_counter_production',
 'test_skill_event_modifiers','test_entry_precast_semantics','test_normal_event_bridge',
 'test_zhenwu_fusion_contract','test_taibai_fusion_contract','test_shenwei_fusion_contract','test_shenwei_fusion_team',
 'test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
 'test_shaolin_fusion_contract','test_tianxiang_fusion_contract','test_shendao_fusion_contract',
 'test_yihua_fusion_contract','test_conglong_fusion_contract','test_xueyi_fusion_contract','test_xueyi_autonomous','test_xueyi_wing','test_wanxiang_fusion_contract'})
EXTRA_MODULES=['static.combat.test_dungeon_damage','static.combat.test_native_dungeon_packets']


def snapshot():
 out=source_snapshot()
 for p in [*ROOT.glob('*.py'),*HERE.glob('*.py'),*(ROOT/(m.replace('.','/')+'.py')for m in EXTRA_MODULES)]:out[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 return out


if __name__=='__main__':
 prior=None
 if '--common-final'in sys.argv:
  path=HERE/'changsheng_fusion_puppet_before_common_regression_20261108.json';base=json.loads(path.read_bytes())
  if not all(base[k]for k in('successful','source_stable','real_character_unchanged'))or base['skipped']:raise ValueError('前995项真实影子共享回归未通过')
  prior=dict(path=path.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),tests=base['tests'],seconds=base['seconds'])
  MODULES=['test_changsheng_fusion_contract','test_changsheng_fusion_puppet','test_changsheng_shadow_owner','test_changsheng_shadow_chain',
   'test_changsheng_current_description','test_career_cast_bridge','test_career_sequence','test_career_lifecycle','test_career_tick_owner',
   'test_shendao_fusion_contract','test_conglong_fusion_contract','test_wudu_fusion_contract','test_tianxiang_fusion_contract']
  EXTRA_MODULES=['static.combat.test_roll_completion_repair','static.combat.test_entry_reset_flow_revision','static.test_career_session_integration']
 if '--session-proof'in sys.argv:
  MODULES=[]
  EXTRA_MODULES=['static.test_career_session_integration','static.test_progression','static.test_items_persistence_integration']
  # 旧成长测试以顶层名导入同一个登录夹具；绑定同一模块以免重复执行。
  import importlib
  sys.modules['test_career_session_integration']=importlib.import_module('static.test_career_session_integration')
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName('static.skill_semantics.'+name))
 for name in EXTRA_MODULES:collect(loader.loadTestsFromName(name))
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
 print('模块',len(MODULES)+len(EXTRA_MODULES),'不同测试',len(cases),flush=True)
 result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Result).run(unittest.TestSuite(cases.values()))
 after=snapshot();same_saves=saves=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 report=dict(schema='changsheng-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES]+EXTRA_MODULES,tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=list(fusion.ROOTS),partial_variants=[],variant_status='actual_transport_confirmed_puppet_NPC_damage_repaired_open_player_client_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  puppet_policy=puppet.POLICY,
  prior_full_regression=prior,
  original_description_literals=dict(qisha_nonplayer_multiplier=2.7,nonstance_fengyi_per_positive_phase=1,
   original_cooldowns_ms=[18000,18000],proxy_stages=[11150402,11150403,11150404],
   normal_geometry=[dict(length=700,width=700,height=300,offset=0),dict(length=1100,width=800,height=300,offset=-100)],
   fengling_original_precast_additions=[dict(length=500,width=200),dict(length=600,width=400)],
   source='static/skills/description_lua_audit.json and actual captured child PreCast/FullSkill'),
  implemented=['正式200级文心13/26→原172，原18秒CD与原代理02起手/03-04两伤害阶段及时序保留；不授予被替换11150401/11152001或隐藏子段',
   '修复描述原技能归属校验拒绝真实融合代理子段：只对实际所选融合/原目录/当前Entry一致的02-04放行，不放开同门任意子段',
   '七杀实际非玩家2.7倍，原拂花武曲/七杀/破军效果不叠入；仍保留另一个已选核心七杀非凤灵30%全门派增伤',
   '原PreCast仍按当前260002标记切11150502/03行为；凤灵03长度1200宽900，04长度1700宽1200，原偏移/高差与三维范围交集保持',
   '每段实际非凤灵正伤害回1凤仪、多目标只一次；凤灵途中到期后恢复普通范围并允许回凤仪，提交跨姿态边界拒付；空挥/闪避/死亡/新生目标不凭空给资源',
   '公共双目标、范围/层级/朝向/刷新、初始和阶段失败Store/重试/去重、唯一致死奖励、分离和通用翻滚/新技能中断通过；进入凤灵不修改已移除旧拂花或融合CD',
   '原长生slot0 config66/70/74、NPC2301/02/03及原avatar经真实地形/Store/DA3发送确认生成融合影子，真实选中融合新根拥有来源，无旧11152001授予',
   '伤害源是kind=puppet与实际0x1f RID，仅封印本次已付款/已送达/未消费原阶段可进入原计算器；统计沿当前主人，选敌和距离沿固定影子位置，玩家移动不移动影子攻击区',
   '地形等待或未发送/ACK失败无伤害，确认后重发原未消费阶段；两个正伤害阶段与原PreCast行为保留，前摇/伤害反馈使用影子RID，普通玩家/NPC协议codec未放宽',
   '原LocalServer响应发送链已验证：提交后注册伤害帧，重放/过期/分离/新代次旧帧不发送；末段、取消、到期、真实NPC致死同Store清理影子，原raw0发送一次；公共/私有HP/凤仪/RNG/奖励失败回滚已验',
   '通用翻滚成功付款同Store取消并发送影子移除，不等5秒过期；失败付款保留原实体和剩余预算，最后补修重验范围与995项先前完整回归分别记录',
   '登录集成发现神威铁血20%定力仅投影面板、实际池仍50，已改为新会话按最终60初始化；在线属性变更只更新上限并截断超额，不恢复当前定力或破定状态'],
  remaining=['融合影子使用原模型与真实发送确认，固定施放点/5秒上限/主人统计继承为明确LOCAL；原PuppetReplace完整原服语义、独立影子动画和客户端实际渲染尚未现场验证',
   '真正敌方玩家HP/控制/资源生产路径仍缺；破军人数增伤/额外凤仪及七杀禁玩家仅规则边界，NPC人数未冒充玩家',
   '当前原范围/回调操作已接离线数值及行为包，客户端动画、实体呈现、碰撞和实际操作尚未验证；原完整融合调度未恢复',
   '共21种融合已接离线结算、7种待修；移花七杀、雪衣两种、万象两种仍列部分进展，整体目标未完成'],
  original_probe=dict(path='static/skill_semantics/changsheng_fusion_before_probe_20261108.json',sha256=hashlib.sha256((HERE/'changsheng_fusion_before_probe_20261108.json').read_bytes()).hexdigest()),
  client_validated=False,goal_complete=False)
 path=HERE/'changsheng_fusion_current_regression_20261108.json'
 if '--session-proof'in sys.argv:
  previous=path
  path=HERE/'shenwei_dingli_session_current_regression_20261108.json'
  report={k:report[k]for k in('started_at','seconds','modules','tests','test_ids','successful','failures','errors','skipped',
   'source_before','source_after','source_stable','real_character_before','real_character_unchanged','client_validated','goal_complete')}
  report.update(schema='shenwei-dingli-session-final-source-regression-v1',
   prior_skill_regression=dict(path=previous.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(previous.read_bytes()).hexdigest()),
   verified='最终属性定力初始化/在线上限截断/破定保持；原成长存档与物品持久化回归。独立记录，不冒称再次执行303项技能检查。')
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
