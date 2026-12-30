"""从龙14根18诀要原文、真实路线和明确离线规则的可再生成报告。"""
from pathlib import Path
import hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_description_forms as forms
from native_conglong_mechanics import POLICY_VALUES

PULAO_VALIDATION_PLAN='static/skill_semantics/conglong_pulao11_validation_plan_20261126.json'

ROOTS={
11112000:'五次真实输入保留原五式，每式实际施放+3龙芒共15；需要活目标。低空需原Air证据，未做客户端空中验收。',
11114000:'实际清本地控制和NPC正定力→零的破定来源，不回填定力；原后撤624.8132319450378cm/2.3333300799131393s，1.5秒无尘。虎翼行七杀的刺击联动由玄武天绝七杀持有。',
11115001:'原三输入/前方矩形400宽300高，命中阶段分别+3/+3/+4龙芒，多目标不重复；第三式刷新封狼。自然每秒+1另计，实际长刀叠层进入真实命中。',
11117001:'一次500杀意，原四动作11117101/11117201/11117301/11117501，其中03原零数值动作保留，另三次真实范围伤害。',
11118001:'普通四次输入。裂蒲牢七杀选中时改用原11118501单次短刀刺击，调息8秒，施距400cm，命中回10龙芒。普通末段11118411原零数值，LOCAL沿同捕获11118401数值[13,4,.45,1,0]且保留现用动作。每式龙芒2/2/3/3，末段真命中飞鸿CD-2秒，不需虚构珑铸资格。饮血原两倍/必会心，注册精英终结LOCAL回30%HP/50杀意、原50龙芒并刷新CD。',
11119001:'首段前方攻击取本次诀要的原范围再加珑铸100cm。普通、武曲、破军最终2000cm，七杀1000cm。缺少的宽高沿本地朱雀400/300cm。足30龙芒时扣30并去前摇，伤害1.5倍绑定实际阶段；不足保留蓄力。',
11121001:'原2500cm选定施距，取目标周600cm与前方半平面的交集，method3范围沿本地解释。普通瞬击消耗30龙芒，免去500ms前摇，伤害1.5倍。七杀重击消耗100龙芒，保留原前后摇，仅可伤害非玩家，伤害总4倍。裂蒲牢调息由68秒减为48秒。原控制回调待核。',
11123101:'原前冲1518.3041097521782cm/3.2666690945625305s；前方原1700cm范围，LOCAL沿朱雀400宽/300高。当前珑铸附加实际内外攻均值之和10%，只首段，二段长刀刺击沿独立结算。公共两目标和真实地形入口已验。',
11124001:'首段珑铸1100+100=1200cm，LOCAL400宽/300高；足30龙芒去1600ms前摇、增伤1.5倍。真命中打开3秒二按，第二斩沿原本根系数、零前摇、原1100cm，不再扣30/CD；已发第二斩慢轮询不开放第三次。多目标窗口固定原选定目标。',
11126001:'实际施放一次+10龙芒（原5+当前珑铸5）。LOCAL数值沿捕获11126007；原选定目标700cm、圆半径500cm，报价包络扩到1200覆盖圆外沿，选距701拒绝。',
11127001:'原后撤700cm/.8011490106582642s；解本地控制/真实NPC破定、原600cm周围击飞。描述未有HP伤害，精确支持型禁用旧HP数值；免伤持续覆盖实际后撤阶段，真实受击/到期已验。',
11128001:'当前菜单名伪装、诀要名飞鸿踏雪。LOCAL无尘8秒、速度1.2、每秒+10龙芒；实际NPC攻击零伤害。任何技能含真实通用翻滚成功后撤销无尘/加速，失败Store不撤；不补历史tick。',
11129001:'真实既有Entry.tick每秒+1龙芒，不补历史tick；普通瞬击只对霸下/未选61103的裂蒲牢/镇饕餮，61103另按总100龙芒重击，所有费用与一次施放Store统一。',
11131001:'LOCAL付费格挡3秒，真实NPC原报价必格挡，受击每次+10最多30；实际格挡后3秒内二按反制原10米目标，LOCAL沿虎翼数值×1并击倒2秒，不重扣CD。失败Store保留窗口/资源/敌HP。',
}
KNACKS={
11111009:'封狼真实定力伤害×1.2，保持原伤害数值。',
11111008:'七杀对非玩家的气血伤害采用本地2倍；同次施放首次实际命中敌对非玩家额外回复5龙芒。长提示未指定“大幅增加”的倍率。',
11111006:'按实际命中人数LOCAL每多一人寒蛟CD-1秒，上限5秒；公共两目标实测-1。',
11111012:'单独命中增伤30%。唯一命中的敌人为神威时，受方扣除霸气，按本地百分比资源规则取上限的10%向下取整，最低为零。人与怪合计命中两名时保留霸气。',
11111011:'原文要求原地释放，非玩家伤害×2。玩家沿本次付费阶段的基础伤害，前方1000cm以外的玩家排除。客户端原地动作待验。',
11111010:'同一击每多命中一个敌人按本地规则增加10%伤害，最多50%。至少两名玩家确认受击后，施法者一次回复50龙芒。命中一名玩家及一只怪物只计算人数增伤。',
11111033:'实际单目标伤害×1.2。',
11111032:'实际NPC伤害×1.5。',
11111034:'真实范围目标数LOCAL每多一人+10%，最多50%；每个首段/续段至少两名玩家实际伤害回执提交后回复25龙芒一次；首段多人额外2秒霸体，续段不刷新。当前行为结果见独立专项报告。',
11111041:'真实命中后3秒二按单体长刀刺击，LOCAL本根数值/500cm、无二次前冲；旧窗口到期不可输入。',
11111040:'虎翼二段长刀刺击和玄武七杀短刀刺击共享零定力伤害、非玩家高伤及自身龙威。长刀命中敌方可向已有龙威加层。高额×2、20层再乘5及20秒持续沿用本地数值。',
11111042:'虎翼每实际命中一人LOCAL自身CD-1秒，最多4；公共两目标实测-2。',
11111024:'原物理字段64减调息3000ms一次；移除旧短文案单体×1.3，瞬击独立1.5倍保持。',
11111023:'按长提示总消费100龙芒，实际付费阶段对非玩家伤害增加300%。诀要绑定11121001，裂蒲牢原68秒调息减20秒；玄武天绝的原短刀替换行11118501独立调息8秒。原控制回调待核。',
11111025:'选定目标周围600cm，施距2500cm，同时满足前方条件。实际多命中一个敌人按本地规则增伤10%，最多50%。同一击两名玩家成功结算后回50龙芒、减20秒调息。击倒选定玩家后仍按原中心结算其余目标。',
11111045:'施放飞鸿踏雪时回满定力。原技能行缩短调息3秒，实际调息67秒。',
11111044:'原长提示七杀将无尘替换为20秒自身/队友陌雾，对非玩家伤害×1.2；七杀下不获基础8秒无尘/快回。团队同层3000cm为LOCAL；NPC双socket与来源失败边界待主线程回归，真人PvP无此加成。',
11111043:'真实Registry队友8秒不可受他人攻击，接收者成功施法退出、失败Store保留；离队/超距/跨层/陈旧/到期即时撤销；来源或接收者Store失败、受击报价后来源离队均回滚。',
}
MODULES=[
 'static.skill_semantics.test_conglong_description_contract','static.skill_semantics.test_conglong_team_source',
 'static.skill_semantics.test_conglong_mechanics','static.skill_semantics.test_conglong_missing_source',
 'static.skill_semantics.test_conglong_pulao_qisha_longtip_20261126',
 'static.skill_semantics.test_player_combat_conglong_taotie',
 'static.skill_semantics.test_player_combat_conglong_baxia',
 'static.skill_semantics.test_conglong_wuchen_description',
 'static.skill_semantics.test_conglong_61102_description',
 'static.skill_semantics.test_career_sequence','static.skill_semantics.test_original_manual_groups',
 'static.skill_semantics.test_career_self_conditions','static.skill_semantics.test_career_incoming_runtime',
 'static.skill_semantics.test_career_guard_owner','static.skill_semantics.test_career_missing_selection',
 'static.skill_semantics.test_career_team_effects','static.skill_semantics.test_career_speed_owner',
]

def snapshot():
 out=forms.source_snapshot()
 for path in [Path(__file__),ROOT/PULAO_VALIDATION_PLAN,*(ROOT/(name.replace('.','/')+'.py')for name in MODULES)]:
  out[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return out

def main():
 pulao_plan=json.loads((ROOT/PULAO_VALIDATION_PLAN).read_bytes())
 data=json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())
 career=next(c for c in data['careers']if c['career']==10)
 assert {r['skill_id']for r in career['roots']}==set(ROOTS)
 assert {r['group']for r in career['knacks']}==set(KNACKS)
 for row in career['roots']+career['knacks']:
  row['legacy_implementation_audit']={key:row.pop(key)for key in
   ('current_implementation','current_audit_record','current_audit_source')}
 tails=json.loads((ROOT/'static/skill_semantics/knack_tail_material.json').read_bytes())['rows']
 for row in career['knacks']:
  original=tails[str(row['group'])]
  row['legacy_short_description']=row['description']
  row['description']=original['tail']['tips']
  row['description_source']=dict(path='static/skill_semantics/knack_tail_material.json',
   physical_decorator_id=row['group'],field='tail.tips',sources=original['sources'])
 before=snapshot();forms.fixture.fixture.RuntimeTests.setUpClass()
 observations=[forms.one(forms.fixture.load_profiles(130),s)for s in forms.cases([10])]
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName(name))
 assert set(pulao_plan['test_ids'])<=set(cases)
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=1).run(unittest.TestSuite(cases.values()))
 seconds=time.monotonic()-started;after=snapshot()
 changed={p:dict(before=before.get(p),after=after.get(p))for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 report=dict(schema='conglong-current-description-contract-v1',date='2026-11-27',career=10,
  roots=[dict(r,audit_state='partial_pulao_control_open'if r['skill_id']==11121001 else'offline_audited_with_boundaries',actual=ROOTS[r['skill_id']])for r in career['roots']],
  knacks=[dict(r,audit_state='partial_pulao_control_open'if r['group']==11111023 else'offline_audited_with_boundaries',actual=KNACKS[r['group']])for r in career['knacks']],
  pulao_qisha_validation_plan=dict(path=PULAO_VALIDATION_PLAN,status=pulao_plan['status'],
   test_ids=pulao_plan['test_ids'],unresolved_contracts=POLICY_VALUES['pulao_qisha_unresolved_original']),
  local_rules=POLICY_VALUES,observations=observations,
  validation=dict(tests=result.testsRun,seconds=round(seconds,3),passed=result.wasSuccessful(),
   unique_test_ids=list(cases),output=output.getvalue(),source_stable=not changed,
   failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],
   errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
   skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],
   cold_entries=len(observations),phase_exceptions=sum(len(r.get('phase_exceptions',()))for r in observations)),
  source_before=before,source_after=after,source_changes=changed,
  remaining=['客户端按键/动画/原生低空与真实物理到达尚未验收。',
   'NPC原生控制副作用仍缺；镇饕餮敌对玩家多人命中与首段霸体入口已由真实双socket离线回归验证，七杀按原长提示仅对非玩家加伤，取消旧PvP收益；当前专项结果独立登记。',
   '玄武现用末段数值、既有其他短刺/格反及范围宽高/陌雾数值沿现有LOCAL投影，不表示恢复原回调；61103玄武短刀刺击使用实装11118501技能行。']+POLICY_VALUES['pulao_qisha_unresolved_original'],
  fixture_only=True,real_character_store_access='not_accessed',release_freeze_updated=False,goal_complete=False)
 Path(__file__).with_name('conglong_description_contract_20261108.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not(result.wasSuccessful()and not result.skipped and not changed):raise SystemExit(1)

if __name__=='__main__':main()
