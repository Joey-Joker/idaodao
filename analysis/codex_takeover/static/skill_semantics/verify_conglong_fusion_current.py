"""从龙融合、原范围/多目标、序列免控与共享付款的去重回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_conglong_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_conglong_*.py')}|{
 'test_career_action_owner','test_career_additional_owner','test_career_area_owner','test_career_cast_bridge',
 'test_career_effects','test_career_entry_resources','test_career_sequence','test_career_sequence_immunity','test_career_lifecycle',
 'test_career_mechanic_dispatch','test_career_tick_owner','test_career_description_selection',
 'test_career_team_effects','test_career_owner_facts','test_career_target_motion_bridge',
 'test_career_incoming','test_career_incoming_runtime','test_career_current_conditional_closure',
 'test_original_manual_groups','test_original_manual_chains','test_description_wire_combat_closure',
 'test_career_missing_damage','test_career_bound_selectors','test_career_selection_lifetime',
 'test_career_speed_owner','test_career_counter_owner','test_career_counter_production',
 'test_zhenwu_fusion_contract','test_taibai_fusion_contract','test_shenwei_fusion_contract','test_shenwei_fusion_team',
 'test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
 'test_shaolin_fusion_contract','test_tianxiang_fusion_contract','test_shendao_fusion_contract','test_yihua_fusion_contract'})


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
 report=dict(schema='conglong-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=list(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_player_and_client_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(longmang_per_blade=1,qisha_existing_longwei_per_blade=1,
   original_cooldowns_ms=[20000,20000],qisha_body=11132003,pojun_body=11132007,
   geometry=dict(qisha_range=500,pojun_range=750,width=700,height=300,distance_offset=-50),
   source='static/skills/description_lua_audit.json; current original FullSkill raw geometry'),
  implemented=['正式200级文心选择11/24→原172，原20秒冷却，被替换麒麟/格挡及数值叶不可直接施放；无新隐藏技能权限',
   '原11132002/06起手无HP伤害，LOCAL随后8次250ms；七杀原11132003行为与原麒麟11112100数值，破军原11132007数值/行为；不叠加未证明的11132004/08末击',
   '原500/750范围、700宽、300高差、-50偏移矩形与三维距离交集，沿实际请求朝向；公共/私有NPC、跨层/侧后/纵向边界、被刷新目标与死亡排除',
   '每刀实际正伤害后回1龙芒，整刀多目标只一次；原RNG一命中一闪避仍1点；空挥不回；自然1点每秒独立保留',
   '真实虎翼短刺产生龙威后七杀8刀从1叠到9，不凭空创建龙威；破军NPC人数不用于玩家增伤',
   '破军免控沿本次已付款实际序列，迟到阶段最多3秒；实际结束/切技能/成功通用翻滚/分离撤销，失败付款不清；不继承已移除格挡的免伤',
   '初始/单目标阶段/公共整批Store失败保留HP、资源和RNG；重试一次、旧阶段重放拒绝；跨3秒到期报价拒付'],
  remaining=['真实敌对玩家生产路径仍缺；破军玩家人数增伤与七杀禁玩家仅规则和NPC零玩家边界，不能当PvP完成',
   '原NPC控制副作用生产者仍缺；实际租约/取消验证不证明客户端霸体或受到真实敌控后继续施放',
   '原多斩次数/间隔与七杀伤害回调未恢复，已明确LOCAL；原重复动作呈现、碰撞、客户端按键和实际连贯演出未验',
   '共19种融合接离线结算；其余9种（含移花七杀部分完成、移花破军、五毒破军以及雪衣/长生/万象各2种）仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'conglong_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
