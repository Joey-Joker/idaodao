"""双翼残痕部分闭合项、真实妹妹与共享结算的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_xueyi_fusion as fusion
import native_xueyi_autonomous as autonomous
MODULES=sorted({p.stem for pattern in('test_xueyi_*.py','test_career_sister*.py')for p in HERE.glob(pattern)}|{
 'test_career_action_owner','test_career_additional_owner','test_career_area_owner','test_career_cast_bridge',
 'test_career_effects','test_career_entry_resources','test_career_sequence','test_career_sequence_immunity','test_career_lifecycle',
 'test_career_mechanic_dispatch','test_career_tick_owner','test_career_description_selection','test_career_target_motion_bridge',
 'test_career_team_effects','test_career_owner_facts','test_career_incoming','test_career_incoming_runtime',
 'test_career_current_conditional_closure','test_original_manual_groups','test_original_manual_chains',
 'test_description_wire_combat_closure','test_career_missing_damage','test_career_bound_selectors',
 'test_career_selection_lifetime','test_career_speed_owner','test_career_counter_owner',
 'test_zhenwu_fusion_contract','test_taibai_fusion_contract','test_shenwei_fusion_contract','test_shenwei_fusion_team',
 'test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
 'test_shaolin_fusion_contract','test_tianxiang_fusion_contract','test_shendao_fusion_contract',
 'test_yihua_fusion_contract','test_conglong_fusion_contract'})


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
 report=dict(schema='xueyi-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=[],partial_variants=list(fusion.ROOTS),variant_status='summon_rest_NPC_sister_damage_heal_and_guard_sync_partial_autonomous_attacks_pending',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  autonomous_local_rules=dict(policy=autonomous.POLICY,**autonomous.LOCAL_RULES),
  wing_local_rules=dict(**autonomous.WING_RULES),
  original_description_literals=dict(qisha_nonplayer_multiplier=2.8,qisha_rest_seconds=0,pojun_rest_seconds=30,
   pojun_area_damage_multiplier=.5,qisha_original_undefined_great_reduction_LOCAL=.2,
   original_summon_range_cm=2500,original_landing_gather_cm=600,huameng_actual_root=11141032,
   shuangsheng_not_wing=11141037,sha_yi_not_huameng=11141070,
   source='static/skills/description_lua_audit.json'),
  implemented=['正式200级文心12/25选择→实际新根172→原四点地形/原Store/58D真实socket发送确认；原妹妹模板/实体，旧召唤和姐姐未满不重授予，无未描述姐姐起手生命伤害',
   '实际新根贯穿地形凭据、召唤parent、实体来源和600cm落地聚拢；地形等待/Store失败/未送达不生成可战斗妹妹',
   '七杀真实妹妹非玩家命中乘2.8、LOCAL每次实际命中最大HP1%回血，与敌HP/影/原RNG同一次Store；旧召唤七杀出生2倍不叠加',
   '真实召回后七杀休整0、破军30秒，真实原退出时钟为唯一来源；破军真实NPC范围入伤乘0.5，七杀保留LOCAL大幅减伤0.2，姐姐HP不受该入伤扣减',
   '姐姐真正化梦11141032的6个0.5秒脉冲使妹妹同步以自身500cm圆命中，LOCAL同次原化梦数值3倍，七杀再乘2.8；妹妹可击中姐姐圆外目标',
   '化梦公共多目标妹妹来源不假冒玩家，复用原NPC算式、目标代次和存档；共同事务、原死亡奖励一次；每脉冲资源/回血不因目标数重复',
   '11141037双生之绊保持原35秒CD/击飞解控，11141070杀意没有被错认化梦；逆骨和原姐妹协同路径保留；分离释放妹妹并恢复姐姐原未满',
   '妹妹自主未满实际原Tick：已付款融合召唤/真实送达/落地处理后299cm最近敌人起手、固定650x440cm/高差300、三段0.5秒/8秒CD/起手2秒期限；用原11144073/74数值，七杀5x2.8=14倍；纯妹妹caster无姐姐技能权限',
   '自主命中整段只给影10及七杀回血，原100影被动真实消费；公共整批/私有Store失败保留HP/RNG/资源/段数，原奖励与复活计时不重复；空挥/闪避/刷新/到期/移动取消/分离/新姐姐技能/真实poll已验',
   '离线翼杀长鞭独立600cm圆/无控制，LOCAL20秒基准减半10秒；借原妹妹AI11141084数值，七杀4倍再乘2.8；不更改11141037双生之绊。未满三段期间不穿插翼杀，各自独立CD/同段资源回血凭据',
   '破军妹妹受原NPC多段武学攻击时，当前序列段必须绑定已解锁原始根和实际开式段；矩形预告范围外不转移目标，范围内按原技能非单体伤害减半，仅记妹妹HP同Store结算',
   '修复原涣雪精英饮血只发restore_owned_sister未消费：真实命中同Store恢复妹妹当前HP和清技能CD，失败不恢复；实际公共击杀后能在原10秒CD前对另一NPC施放翼杀'],
  remaining=['自主未满的三段/8秒CD/几何与起手规则为明确LOCAL，原AI条件枚举、精准调度、原技能11144072的完整动作与终段关系仍未恢复；不将已验证离线结算冒称原生AI复原',
   '离线翼杀数值/600cm圆/20秒基准减半/七杀4倍均为明确LOCAL；原技能名与11141061/84原AI形态的精确映射和客户端长鞭动作仍未恢复。11141037不是翼杀，其原CD/解控/击飞保留。破军3玩家刷新化梦缺真实玩家生产者',
   '真实敌对玩家路径仍缺：破军多玩家影100/人数增伤/姐姐化梦多玩家按攻击给妹回血，以及七杀禁玩家控制/资源端到端未完成',
   '已实现化梦同步3倍和命中回血1%为明确LOCAL；原AI/原独立技能动作、客户端呈现、碰撞、玩家控制与实际物理到达未验',
   '总计保持19种融合接离线结算、9种待修；移花七杀和雪衣两种属于部分进展，不能计入完整离线效果已接变体'],
  ai_links=dict(path='static/skill_semantics/xueyi_fusion_ai_links_20261108.json',sha256=hashlib.sha256((HERE/'xueyi_fusion_ai_links_20261108.json').read_bytes()).hexdigest()),
  client_validated=False,goal_complete=False)
 path=HERE/'xueyi_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
