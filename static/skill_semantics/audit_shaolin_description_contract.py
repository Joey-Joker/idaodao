"""少林14根/18诀要原文、实际入口回归和明确离线规则；不改真实存档。"""
from pathlib import Path
import hashlib,io,json,sys,time,unittest
from datetime import date
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_description_forms as forms
from native_shaolin_mechanics import POLICY_VALUES

TOOLTIPS='tmp/school_original_tooltips_20261202.json'

ROOTS={
11001001:'三次真实输入、原三式前方伤害；公共入口验证每式对两个前方目标各结算一次、身后目标不扣血，且下一段输入只在上一段实际结算完成后接受。每阶段按真实攻击命中收据结算，包括目标气血下限将扣血截为0；第三式+10禅，NPC命中各-2/-2/-3秒菩提，多目标不重复。菩提强化五秒伤害×1.2/阶段时序÷1.2。公共范围与副本同一所有者，旧单目标奖励关闭。',
11003101:'雅僧；首按+10禅与强化；5秒内二按不重扣费用/CD。原第一式FIST5/.2，缺失二段回调LOCAL复用本根原系数；仅二段饮血/必会心。注册精英终结LOCAL回30%HP并刷新CD。破军旧字段4/5/6清零与当前仅一段范围冲突，保留原数值并记录被替代字段。',
11007001:'怒僧；学会后的当前珑铸1600+300=1900cm实际施距，1901拒绝。缺原HP系数，LOCAL借菩提原系数；保留原动作，选中目标圆半径400cm沿原天王半径，多目标实际注册与代次锁。',
11009001:'首按原11009101击退；3秒内二按实际11009201，LOCAL600ms蓄力、500cm前方半圆、定力倍率沿原天王11006201，生命/动作仍原二段。二段击倒、不重扣CD，失败Store保留窗口；雅施放转怒。',
11006001:'怒僧；原范围生命/定力数值，起手空阶段保持600ms与霸体寿命一致。正伤害NPC命中每次施放仅减一次寂灭11秒，多目标实测不重复。原生入站控制生产者缺失，霸体消费者不冒充原生控制验收。',
11005000:'真实施法清本地控制和实际NPC>0→0产生的破定来源，不回填定力；转雅。原11段后撤合计724.516881942749cm/1.6秒，经实际地形与同Store发包；免普通伤害/控制覆盖后撤，真实NPC伤害到期恢复。原生物理到达未验。',
11010000:'按键时+10禅、转怒，清本地控制和实际NPC破定来源；无伤害结算阶段以LOCAL 400cm范围选敌，地形通过的私有/共享NPC沿施法者向外移动300cm，经目标owner Store成功后广播一次；霸体抵抗，地形拒绝只保留控制锁。当前描述未含HP伤害，保留旧数值仅作来源证据。',
11001800:'已付费真实阵源驱动6秒/每秒一跳、不补历史tick，LOCAL半径500cm，缺失原系数时沿已授权三昧首段11001101的LOCAL数值模板×1；实际登记敌人范围与免伤，失效/跨场景/地形/Store回滚由array owner验证。',
11008005:'怒僧；原起手空marker与实际扑击保留，首输入移动，随后五次独立近身砸击；六次输入是明确LOCAL解释。当前珑铸根/起手+200cm，普通1200/武曲1400；后续近身200cm不扩大。',
11015001:'真实切换姿态，LOCAL入怒扣10禅、战斗每秒+1、脱战每秒-10、怒每秒-2、不补积压tick，零禅回雅；原Buff110100与台账统一，台账姿态缺失时按有效原Buff恢复。',
11012000:'怒僧；原五次输入11012204..11012604及各式伤害/动作；首次20秒CD，后续不重扣。共享manual_groups真实入口统一验证。',
11013002:'转怒；10秒外攻/速度×1.2、每秒+4禅；基础外攻只有stat_lease消费一次，二段罗汉一次×1.5。队伍形态由真实Registry来源在接收者自己的Store结算；来源失效撤销且不重复授予一次强化。',
11013500:'一次500杀意，原五个动作中11013501/02/05为三次范围伤害，03/04原零系数/空逻辑保留。转怒，免耗禅绑定实际已付费Entry待发阶段/末段保持；超过旧六秒仍有效，取消/结束即撤销。',
11013600:'LOCAL雅按1-禅意比率增加最多10%命中、怒按禅意比率增加最多10%会心；怒外防/韧劲×1.05进入实际NPC受击前报价。',
}
KNACKS={
11003012:'本体两次输入实际命中均击飞。',
11003013:'首段对非玩家2倍伤害，七杀不开放二段。首段保留10禅意和三昧强化。',
11003011:'首段以选定目标为圆心造成范围伤害，本地半径400cm，施距1500cm。二段单体。',
11001010:'原阵实际只命中一人时击退；多人不触发单人条款。',
11001009:'七杀打击半径由5米增至10米，非玩家伤害×1.5，按角色朝向拉至身前，本地停距1.5米。',
11001008:'破军法阵持续3秒，取消主动阵伤。副本来袭者触发反弹，30米、全阵每0.5秒一次。玩家来袭待验证。',
11008012:'根/起手原+200cm仅应用一次，与当前珑铸+200cm合计1400cm。',
11008011:'原每实际伤害阶段NPC×1.3。',
11008013:'实际寂灭击杀收据刷新金刚CD。',
11009022:'实际罗汉二段只命中一人×1.2，初段/多人不加。',
11009021:'七杀仅一段，非玩家霸体目标四倍伤害。范围沿本地目标圆5米，使用原一段系数。',
11009023:'二段真实命中人数LOCAL每多一人+10%、最多+50%，公共两目标已验1.1。',
11002012:'单个玩家伤害提高30%已验证规则；单个非玩家原倍率且无击飞已验证公共地图。',
11002011:'实际命中非玩家使寂灭尘劫减11秒，两只怪只减一次。',
11002013:'目标圆范围伤害并击飞。按命中玩家数本地每多一人+10%、最多+50%。已实测两只怪不增伤。',
11013013:'无生法忍武曲长描述减少5秒调息，只扣减一次。',
11013012:'全队真实无生状态共享基础20%外攻/速度；NPC伤害再×1.3，10秒、3000cm同层、离队/断线/过期撤销。',
11013011:'全队真实无生基础状态，外攻额外×1.1，合计1.32；同类型多来源不叠。少林接收者每秒+4禅及一次罗汉强化；其他职业不造禅意池。',
}
MODULES=[
 'static.skill_semantics.test_shaolin_description_contract',
 'static.skill_semantics.test_shaolin_team_source',
 'static.skill_semantics.test_shaolin_mechanics',
 'static.skill_semantics.test_shaolin_array_owner',
 'static.skill_semantics.test_original_manual_groups',
 'static.skill_semantics.test_career_self_conditions',
 'static.skill_semantics.test_career_sequence',
 'static.skill_semantics.test_career_drinking_owner',
 'static.skill_semantics.test_career_speed_owner',
 'static.skill_semantics.test_career_incoming_runtime',
 'static.skill_semantics.test_career_effects',
]

def snapshot():
 out=forms.source_snapshot()
 for path in [Path(__file__),ROOT/TOOLTIPS,ROOT/'native_shaolin_mechanics.py',ROOT/'native_career_phase_bridge.py',ROOT/'native_shaolin_description_source.py',
  ROOT/'static/skill_semantics/career_contract_inventory.json',ROOT/'static/knack/catalog.json',
  *(ROOT/(name.replace('.','/')+'.py')for name in MODULES)]:
  out[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return out

def main():
 source=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_bytes())
 career=next(c for c in source['careers']if c['career_id']==6)
 assert {r['root_skill_id']for r in career['skills']}==set(ROOTS)
 assert {r['decorator_group_id']for r in career['all_knack_options']}==set(KNACKS)
 school=next(c for c in json.loads((ROOT/TOOLTIPS).read_bytes())['schools']if c['career']==6)
 tooltips={k['group']:k for k in school['knacks']}
 before=snapshot();forms.fixture.fixture.RuntimeTests.setUpClass()
 observations=[forms.one(forms.fixture.load_profiles(130),s)for s in forms.cases([6])]
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName(name))
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=1).run(unittest.TestSuite(cases.values()))
 seconds=time.monotonic()-started;after=snapshot()
 changed={p:dict(before=before.get(p),after=after.get(p))for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 run_date=date.today().isoformat()
 report=dict(schema='shaolin-current-description-contract-v1',date=run_date,career=6,
  description_sources=[TOOLTIPS,'static/skill_semantics/career_contract_inventory.json','static/knack/catalog.json'],
  roots=[dict(r,audit_state='offline_audited_with_boundaries',actual=ROOTS[r['root_skill_id']])for r in career['skills']],
  knacks=[dict(r,primary_tooltip=tooltips[r['decorator_group_id']]['primary_tooltip'],physical_source=tooltips[r['decorator_group_id']]['source'],audit_state='offline_audited_with_boundaries',actual=KNACKS[r['decorator_group_id']])for r in career['all_knack_options']],
  local_rules=POLICY_VALUES,observations=observations,
  validation=dict(tests=result.testsRun,seconds=round(seconds,3),passed=result.wasSuccessful(),
   unique_test_ids=list(cases),output=output.getvalue(),source_stable=not changed,
   cold_entries=len(observations),phase_exceptions=sum(len(r.get('phase_exceptions',()))for r in observations)),
  source_before=before,source_after=after,source_changes=changed,
  remaining=['未做客户端按键/画面、原服物理到达及低空验收；报告中的NPC位置推进是离线状态。',
   '如是我闻私有与共享话本NPC均已验证四点地形路径；共享位移仅在目标owner Store提交成功后广播，目标写入失败可重试且不会提前移动。',
   'NPC原生控制副作用与敌对玩家入站生产者尚缺；普通免控消费者不能代替此端到端验收。',
   '罗汉伏魔七杀的范围半径与「大量」未给出原版数值。金刚武曲单玩家和破军多玩家仍待联赛验证。',
   '二段菩提、金刚、罗汉蓄力/定力与阵/团队未述数值均按用户授权LOCAL规则，未宣称原服务器公式。'],
  real_character_modified=False,release_freeze_updated=False,goal_complete=False)
 path=Path(__file__).with_name('shaolin_description_contract_'+run_date.replace('-','')+'.json')
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
