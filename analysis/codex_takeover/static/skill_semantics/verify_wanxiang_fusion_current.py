"""墨藏千峰双姿态、真实队伍治疗/盾和共享战斗去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_wanxiang_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_wanxiang_*.py')}|{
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
 'test_yihua_fusion_contract','test_conglong_fusion_contract','test_xueyi_fusion_contract','test_xueyi_autonomous','test_xueyi_wing','test_changsheng_fusion_contract'})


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
 report=dict(schema='wanxiang-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=[],partial_variants=list(fusion.ROOTS),variant_status='NPC_resources_Guan_party_shield_healing_repaired_hostile_players_pending',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(duration_seconds=25,initial_wenmo=50,initial_shenyun=1,extra_shenyun=3,
   combat_ink_per_second=2,healing_ink_per_second=1,combat_cooldowns_ms=[60000,60000],healing_cooldown_ms=40000,
   qisha_combat_multiplier=1.15,guan_qisha_cooldown_ms=15000,guan_nonplayer_range_cm=1300,guan_nonplayer_shenyun=1,
   healing_qisha_armor_seconds=2,healing_pojun_armor_seconds=6,fuxin_maximum_bonus=.2,enhanced_low_hp_bonus=.5,
   source='static/skills/description_lua_audit.json'),
  implemented=['正式文心27/28新根→正常172，旧CORE/BILUO不重新授予；战斗原60秒CD，治疗40秒；25秒乾坤/起手50文墨与1神韵，七杀战斗和两种治疗额外3神韵',
   '战斗每秒2文墨、治疗每秒1文墨，无迟到补发；原600cm范围击飞，免控七杀2秒/破军治疗6秒；NPC不充当破军玩家人数，不生成未描述NPC周期攻击或自疗',
   '战斗七杀真实同队护盾沿LOCAL最大HP20%/25秒/30米，自身与队友分别原Store吸收实际入伤一次，真实队友身份/层/范围/离队/死亡/付款来源重验',
   '两种治疗融合同时生成LOCAL4秒每秒最大HP2%碧落，无额外费用、不站桩和其他技能不打断；原点苔/染青特殊治疗仍可用，原非玩家减伤50%按4秒，融合明确免控2/6秒不被旧通道延长',
   '赴心实际点数/4插值至20%，强化受疗者低于50%乘1.5，原碧落50%上限不套入；真实两连接治疗由接收者Store消费一次，任一源/接收Store失败可重试不重复',
   '两种治疗融合在真实武曲玩家压制中均可施放，保留原压制；战斗姿态施放仍被拒绝',
   '战斗七杀主伤害及原归真追加伤害乘1.15；千军真实100文墨/双倍消耗增益、流云二段伤害和控制强化保留，已移除旧CORE三诀要不叠资源/CD/增伤',
   '七杀贯军恒定15秒、只原11160902第一段、无穿目标运动/无二段窗口，非玩家13米付款前校验且命中神韵1；只有真实所选四象归真七杀才重置其CD',
   '初始/持续治疗源方/接收方Store失败、队伍离开、跨期报价拒绝、真实盾吸收、范围/层边界、13米/13.01米、分离与原技能恢复均已验证'],
  remaining=['真正敌对玩家通路仍缺：破军战斗按实际玩家数延长霸体、每5秒玩家范围伤害/人数增伤/多人自疗、每击败玩家延长3秒最多4次未接生产，NPC未代替玩家',
   '七杀对玩家伤害降低100%仍只接到副本公式消费者，真人玩家攻击尚未应用；原NPC压制副作用生产者和客户端霸体、非站桩治疗、贯军实际表现未验',
   '融合护盾20%/25秒/队伍30米和自动碧落4秒/2%是明确LOCAL，原服务端数值与客户端图标/护盾呈现仍未恢复',
   '19种已接离线结算/9待修保持；移花七杀、雪衣两种、长生两种、万象两种为部分进展；所有14门派融合均已调查但整体目标未完成'],
  client_validated=False,goal_complete=False)
 path=HERE/'wanxiang_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
