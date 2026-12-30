"""太白两种文心融合与共享事务回归；不同测试去重并保留来源快照。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
import native_taibai_fusion as fusion
MODULES=sorted({p.stem for p in HERE.glob('test_taibai_*.py')}|{
 'test_career_neixi_restore','test_career_neixi_production','test_career_counter_owner',
 'test_career_counter_production','test_career_counter_motion','test_career_counter_motion_production',
 'test_career_action_owner','test_career_area_owner','test_career_tick_owner','test_career_sequence',
 'test_career_entry_resources','test_career_cast_bridge','test_career_lifecycle',
 'test_career_effects','test_career_sequence_immunity','test_career_mechanic_dispatch',
 'test_career_description_selection','test_career_bound_selectors','test_career_selection_lifetime',
 'test_career_incoming','test_career_incoming_runtime','test_shendao_direct_counter',
 'test_wanxiang_guard_counter_production','test_zhenwu_fusion_contract','test_zhenwu_array_counter'})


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
 report=dict(schema='taibai-fusion-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  audited_variants=sorted(fusion.ROOTS),variant_status='NPC_offline_effects_implemented_with_open_boundaries',
  local_rules=dict(policy=fusion.POLICY,**fusion.LOCAL_RULES),
  original_description_literals=dict(qisha_seconds=30,qisha_interval=3,qisha_nonplayer_damage=1.1,
   pojun_guard_seconds=5,pojun_seconds=15,pojun_interval=2,neixi=240,full_sword=5,
   original_cooldowns_ms=[70000,90000],source='static/skills/description_lua_audit.json'),
  implemented=['实际已选融合→正常172，原根冷却不变，其他门派技能调息清零、剑意补满、内息240真实Power1消费者',
   '七杀持续强化风雷/天峰/飞燕/破穴，非玩家增伤10%；天峰头目额外4倍按基础5倍；破穴LOCAL10倍',
   '破军化解5秒从已付款实际来源阻止NPC伤害，其他技能/控制器代数改变不会提前失效；强化一次只消费三个指定技能',
   '独立30秒每3秒/15秒每2秒剑意；迟到不补历史次数，Store失败不增长，过期报价不能提交',
   '九霄真实前方800cm半球，每点剑意增加LOCAL20%，沿原飞燕段数/连打25%/每剑意减1秒CD/160ms节奏',
   '天峰五个真实手动输入保留同次强化；两种融合不会错误套用已移除无痕的七杀4倍/破军双倍次数',
   '公共实际多目标前后方向、层级、距离、刷新排除和Store重试；分离清理状态；风雷破军不再重置已移除无痕'],
  remaining=['敌对玩家完整伤害/控制生产通路缺失；七杀禁伤仅有来自真实付款状态的公式约束测试，未冒充PvP端到端',
   'NPC入伤仍无原控制副作用生产者；仅有解压制消费者类别边界测试',
   '客户端九霄独立动作/低空/碰撞未验；目前沿真实飞燕原阶段动作与节奏',
   '余下24个其他门派融合变体仍待逐效果修复'],client_validated=False,goal_complete=False)
 path=HERE/'taibai_fusion_current_regression_20261108.json'
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-16000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)
