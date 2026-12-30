"""当前神威13根/18诀要原文、真实入口观察及明确LOCAL规则快照。"""
from pathlib import Path
import copy,hashlib,json,sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
from static.skill_semantics.test_shenwei_fusion_contract import FusionPublicTests
from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
from static.skill_semantics.audit_description_forms import route,pump
from native_shenwei_mechanics import ROOTS,LOCAL
from native_shenwei_fusion import ROOTS as FUSION_ROOTS
ROOTS=tuple(root for root in ROOTS if root not in FUSION_ROOTS)

ROOT_CONSUMERS={
15301001:('native_career_sequence.select_stage/owned_recast;native_career_phase_bridge',
 '实际五输入依次发原五子技能；命中给予天龙瞬发；霸体末段2倍由真实目标事实消费；低空由原入场适配。'),
15303001:('native_shenwei_description_source.project_row/select_targets;native_career_sequence;native_shenwei_mechanics;native_player_combat_phase.rebase_target;native_player_combat_damage',
 '真实前招追加/刷新、疾风定力2倍、烈风伤害2倍、猛虎压制反击；直接范围+90cm；规则测试验证3倍与6倍，双连接测试验证6倍、双倍霸气和提交重试。LOCAL施放时签名武曲资格让倍率与耗费在状态到期后的受方重报价中保持一致。'),
15304001:('native_career_missing_damage;native_career_sequence.channel_schedule;native_shenwei_description_source.select_targets',
 '实际0.5秒6段；前向范围；命中每目标2%霸气，背水期间不恢复；正常追加等0.5秒，武曲可立即追加。'),
15305001:('native_shenwei_description_source.project_row/damage_values;native_career_phase_bridge;native_player_combat_phase;native_shenwei_player_armor',
 '真实单体伤害、断龙刷新、背水固定2500cm；珑铸当前有效总攻击10%；玩家5层破甲在真人ACK中安装并供贯甲箭消费。'),
15306001:('native_career_sequence.select_stage;native_career_area_owner;native_shenwei_mechanics',
 '实际两输入原15306101/15306201、原750×550区域；两段恢复2%/4%霸气并刷新断龙。'),
15307001:('native_shenwei_description_source.adapt/select_targets;native_career_sequence.owned_recast',
 '原CastLength800ms蓄力；命中产生5秒再次施放窗口，第二次瞬发击倒；战意/低血背水瞬发；实际矩形沿原长2300cm、全宽500cm、相对施法原点前向偏移-100cm，含末端矩形角点。'),
15308001:('native_shenwei_description_source.select_targets;native_shenwei_mechanics;native_career_effects.cooldown;native_player_combat_phase;native_player_combat_control;native_shenwei_player_armor',
 '实际前方2300cm矩形，普通全宽450cm，武曲全宽采用本地550cm。末端角点及横向边界已测；命中多目标一次只减猛虎3秒；破军五层对真人目标三倍伤害、2秒击飞并在ACK提交时清除破甲。'),
15309001:('native_shenwei_description_source.select_targets;native_career_enhancements;native_career_phase_bridge',
 '原800ms蓄力与免控，原矩形长950cm、全宽600cm、前向偏移-50cm。公共地图核对边界内外实扣；珑铸命中一次恢复9%霸气，背水期间锁定。七杀对非玩家增伤50%。'),
15310001:('native_career_effects.control/clear_control/control_immunity;native_shenwei_description_source.adapt;native_career_self_conditions',
 '实际范围控制/自身解控/4秒免控lease；真实NPC受击正定力归零来源由本技能清除且不回复定力，Store失败不提前清除、重放不重复；断龙每施放命中延长1秒，最多3秒，实际lease同步；当前控制技能不再扣旧HP伤害。'),
15311001:('native_shenwei_description_source.after_control/adapt;native_shenwei_mechanics;native_career_incoming;native_dungeon_control.accepted',
 '实际补霸气/17秒及低血延长/0.6CD/减耗/扣血/恢复锁；真实话本僵直中允许施放，付款成功才解除僵直，失败与重放不提前解控；不扩大到破定或膝撞独立禁跳状态。破军按成功控制人数延长和≥3刷新；武曲对NPC及真人攻击均由通用受方incoming owner吸收HP伤害并扣霸气，双连接Store失败/重试已验证；七杀NPC与真人入伤均乘0.9；不扣旧HP伤害。'),
15313001:('native_growth_profile.compose_profile -> native_shenwei_description_source.project_profile',
 '真实已学被动在最终属性合成后增加20%定力上限，fight62/powers3同步；重复投影幂等，去学恢复。'),
15314001:('native_career_drinking_owner;native_shenwei_mechanics;native_career_phase_bridge',
 '实际20%阈值饮血/必会心/伤害；精英终结恢复与刷新由既有入口；破军在非致死饮血也触发；真人双连接十字枪已验证背水武曲目标的6倍总伤害、双倍霸气及受方Store重试。'),
15400001:('native_career_sequence original xp_sequence;native_career_area_owner',
 '实际一次消耗500杀意、原4子阶段，均有完整原几何；原NPC/临时Store验证。')}
GROUP_ROOT={15308100:15308001,15308200:15308001,15308300:15308001,
15304100:15304001,15304200:15304001,15304300:15304001,
15314100:15314001,15314200:15314001,15314300:15314001,
15305100:15305001,15305200:15305001,15305300:15305001,
15309100:15309001,15309200:15309001,15309300:15309001,
15311001:15311001,15311101:15311001,15311201:15311001}
GROUP_STATUS={
15308100:'命中后下次天龙扑月免蓄力，保留天龙原调息。根技能命中仍减猛虎3秒。普通式原宽450cm，武曲本地550cm。双连接切磋及公共地图已验证宽度差异；原动作153093按普通0、武曲1分别发出，客户端原表对应一箭、三箭同时飞行。',
15308200:'实际再次施放窗口、第二次伤害2倍；共享谢晋双人实际追加段以已提交HP损失计5倍仇恨，原NPC选择目标与真实承伤验证。',
15308300:'真人目标命中时签名校验五层、三倍伤害、1004击飞和原Store成功后清除均通过双连接重试测试。',
15304100:'更早追加真实入口已测，LOCAL普通0.5秒/武曲0秒；追加伤害2倍走算术消费者。',
15304200:'话本实际10段，每段间隔0.5秒，递增伤害只适用于非玩家目标。5秒连打结束仍可追加。',
15304300:'原实际暴击产生历史伤害DOT/层数，每层断龙+10%会心；DOT消费者既有测试通过。',
15314100:'实际烈风追加断龙增加5000msCD并击飞；普通/直接断龙不加，Store失败不扣。',
15314200:'实际追加伤害×1.3，并三目标范围命中；普通烈风追加保持单体。',
15314300:'实际非致死饮血亦范围击飞+60秒10%会心；非饮血精英击杀不授予；Store失败可同raw重试。',
15305100:'原已选标量减2秒CD/增加200cm射程，由Knack overlay与原入场消费。',
15305200:'已付款施放授予25秒战意，天龙免蓄力。按原属性标签解释御伤为内功御伤等级，临时角色话本实测200升至290，到期恢复200。非玩家命中沿用本地五倍仇恨。',
15305300:'猛虎破与其实际断龙追击命中均获+50%会心；仅对应来源的真实暴击生成LOCAL历史伤害撕裂DOT。',
15309100:'原已选CastLength标量减少300ms；相同投影用于霸体lease时长。',
15309200:'狂龙震击飞目标。七杀对非玩家伤害提高50%，话本单目标和公共地图三目标分别验证。',
15309300:'原已选伤害1.15标量仅一次，纯规则避免重复乘。',
15311001:'施放时回复满定力、减少猛虎5秒当前调息并获得1秒免控。免控与无敌无我的4秒分别计时，断龙枪命中每次延长1秒、至多3秒。NPC与真人攻击的实际HP抵伤、霸气扣减和Store失败回滚/重试均通过；真人双连接用例证实通用受方incoming owner调用神威职业机制并在一次Store事务中提交；LOCAL满霸气抵整条最大HP。',
15311101:'固定25秒。低血量施放后天龙仍需蓄力。对NPC和切磋玩家出伤1.2，受伤0.9。共享谢晋按实际HP损失×1.2计入仇恨。',
15311201:'实际1000cm压制、忽略低血延长/瞬发；仅成功控制计数，LOCAL每个+3秒上限40；≥3刷新无敌，同事务/重放/抵抗测试通过。'}
GROUP_GAPS={
 15304100:['普通式及武曲的最早追加时间仍沿用本地标定。'],
 15304200:['非玩家逐段增长的步长沿用本地数值。玩家目标过滤已做规则验证，尚缺玩家受方十段实战。'],
 15304300:['撕裂的数值、间隔、时长和叠层上限仍沿用本地标定。'],
 15305100:['侧重原始选区与调息投影，实际冲刺落点待客户端验证。'],
 15305200:['御伤按原属性标签对应的等级提高45%；客户端面板显示及原服属性换算未实测。'],
 15308100:['武曲原替换行15308101未查到具体宽度，550cm沿用本地设定。三箭已核对动作包和资源，待实机画面确认。'],
 15308200:['原长说明只写追加连射、两倍伤害。经脉选项38103和点位38101明写五倍仇恨，见原文对照；物理长说明省略仇恨数值。'],
 15308300:['原长说明列明五层破甲、三倍伤害和清层。经脉选项38104明写击飞，物理长说明省略击飞；原击飞时长未给出。'],
 15309100:['原长说明写蓄力受击震晕附近一个目标并减猛虎5秒。已有缩短蓄力与霸体测试未覆盖这两项。'],
 15309300:['原长说明要求按命中人数提高伤害，现行固定1.15倍率仍有差异。'],
 15311001:['满霸气可抵消多少伤害沿用本地换算。'],
 15311201:['长说明涉及远程落点、90秒调息、按命中玩家数结算和枪术变式。普通背水破军仍走旧诀要入口，独立融合技的验证不能代替普通入口。'],
 15314100:['原长说明要求烈风枪命中破定目标触发2秒真气紊乱，现有追加断龙的调息与击飞测试不能证明这项效果。'],
 15314200:['原长说明要求对非玩家概率斩杀、四倍伤害且必会心，当前测试仅覆盖追加断龙的伤害和范围。'],
 15314300:['原长说明要求烈风或追加断龙重伤玩家后刷新云龙。现行非玩家饮血触发的范围击飞和会心与该描述不符。']}
FILES=['native_shenwei_mechanics.py','native_shenwei_description_source.py','native_career_sequence.py',
 'native_shenwei_fusion.py','native_player_combat_shenwei_pojun.py','native_player_combat_skills.py','native_player_combat_service.py',
 'native_player_combat_driver.py',
 'native_career_effects.py','native_career_description_selection.py','native_career_phase_bridge.py',
 'native_player_combat_phase.py','native_player_combat_control.py','native_player_combat_heguang.py','native_career_incoming.py',
 'native_player_combat_service.py','native_player_combat_relation.py','native_player_combat_damage.py',
 'native_player_combat_skills.py','native_player_combat_receiver.py','native_shenwei_player_armor.py',
 'native_career_phase_sources.py','native_growth_profile.py','static/skill_semantics/test_shenwei_description_contract.py',
 'static/skill_semantics/test_shenwei_mechanics.py','static/skill_semantics/test_career_missing_damage.py',
 'static/skill_semantics/test_player_combat_session.py','native_entry_skills.py',
 'native_dungeon_control.py','native_career_self_conditions.py','native_longshou_party.py',
 'native_longshou_party_combat.py','native_longshou_party_incoming.py',
 'static/skill_semantics/test_shenwei_control_sources.py','static/skill_semantics/test_longshou_party_combat.py',
 'static/skill_semantics/test_shenwei_fusion_contract.py',
 'static/skill_semantics/audit_shenwei_description_contract.py',
 'static/skill_semantics/shenwei_arrow_original_20261127.json','static/skills/description_lua_audit.json','static/knack/catalog.json','static/skill_semantics/knack_tail_material.json']


def main():
 pre=json.loads((ROOT/'static/skill_semantics/shenwei_description_pre_audit_20261108.json').read_bytes())
 source=json.loads((ROOT/'static/skills/description_lua_audit.json').read_bytes())
 descriptions={r['id']:r for r in source['rows']}
 tails=json.loads((ROOT/'static/skill_semantics/knack_tail_material.json').read_bytes())['rows']
 knacks=[dict(k,root=GROUP_ROOT[k['group']],status=GROUP_STATUS[k['group']])for k in pre['scope']['knacks']]
 for knack in knacks:
  row=tails[str(knack['group'])]
  knack.update(legacy_short_description=knack['description'],description=row['tail']['tips'],
               description_source=dict(field='tail.tips',physical_rows=row['sources']),
               remaining=GROUP_GAPS.get(knack['group'],[]))
 test=ShenweiDescriptionTests();test.setUpClass();observations=[]
 for root,group in([(r,None)for r in ROOTS if r!=15313001]+[(r,g)for g,r in GROUP_ROOT.items()]):
  f,w,e=test.ready([group]if group else[])
  try:
   if root==15400001:
    maximum=f.effect.powers[4][1];f.effect.powers[4]=(maximum,maximum)
    draft=copy.deepcopy(w.store.state);draft.powers[4]=(maximum,maximum);w.store._commit(draft)
   hp=w.boss['hp'][0];route(f,root,4450);result=copy.deepcopy(e.last_result);pump(f,7)
   observations.append(dict(root=root,group=group,accepted=result,
    actual_hp_loss=hp-w.boss['hp'][0],actual_primary=[v for k,v in f.events if k=='dungeon_player_hit'],
    phase_exceptions=[v for k,v in f.events if k=='career_description_phase_exception'],
    deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]))
  finally:test.doCleanups()
 cross_test=PlayerCombatSessionTests('test_shenwei_liefeng_cross_gun_uses_signed_backwater_wuqu_and_retries_once')
 cross_result=unittest.TestResult();cross_test.run(cross_result)
 if not cross_result.wasSuccessful():
  raise AssertionError('真人十字枪合同测试失败: '+repr(cross_result.errors+cross_result.failures))
 incoming_test=PlayerCombatSessionTests('test_shenwei_backwater_wuqu_absorbs_real_player_damage_and_retries_once')
 incoming_result=unittest.TestResult();incoming_test.run(incoming_result)
 if not incoming_result.wasSuccessful():
  raise AssertionError('真人背水武曲入伤合同测试失败: '+repr(incoming_result.errors+incoming_result.failures))
 qisha_incoming_test=PlayerCombatSessionTests(
  'test_shenwei_backwater_qisha_reduces_real_player_incoming_damage')
 qisha_incoming_result=unittest.TestResult();qisha_incoming_test.run(qisha_incoming_result)
 if not qisha_incoming_result.wasSuccessful():
  raise AssertionError('真人背水七杀减伤合同测试失败: '+repr(qisha_incoming_result.errors+qisha_incoming_result.failures))
 supplemental_names=['static.skill_semantics.test_shenwei_control_sources',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_backwater_wuqu_restores_dingli_reduces_existing_tiger_and_extends_own_immunity',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_jifeng_qisha_full_channel_keeps_followup_window',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_tiger_qisha_paid_rating_and_instant_without_hit_until_twenty_five_seconds',
  'static.skill_semantics.test_longshou_party_combat.ShenweiThreatTests',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_arrow_wuqu_saves_next_charge_until_sky_is_ready_without_shortening_its_cd',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_backwater_qisha_fixed_duration_at_full_and_low_hp_with_original_sky_reading',
  'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_shenwei_backwater_qisha_outgoing_tiger_commits_twenty_percent_bonus',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_frontal_shape_actual_lateral_boundary_and_generation_lock',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_tianlong_and_kuanglong_own_rectangle_width_offset_and_far_corners',
  'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_shenwei_arrow_ordinary_and_wuqu_duel_edges',
  'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_shenwei_arrow_qisha_duel_recast',
  'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests.test_shenwei_pojun_arrow_triples_hit_consumes_armor_and_retries_store',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_kuanglong_qisha_single_npc_takes_half_more_damage_and_is_knocked_up',
  'static.skill_semantics.test_shenwei_description_contract.ShenweiDescriptionTests.test_four_frontal_skills_real_three_targets_and_qisha_count']
 supplemental_suite=unittest.defaultTestLoader.loadTestsFromNames(supplemental_names)
 supplemental_result=unittest.TestResult();supplemental_suite.run(supplemental_result)
 if not supplemental_result.wasSuccessful():
  raise AssertionError('神威实际控制来源与共享仇恨合同测试失败: '+repr(supplemental_result.errors+supplemental_result.failures))
 player_source_test=FusionPublicTests('test_learned_pojun_player_request_starts_paid_landing_without_early_transfer')
 player_source_result=unittest.TestResult();player_source_test.run(player_source_result)
 if not player_source_result.wasSuccessful():
  raise AssertionError('神威破军当前真人落点与Store重试测试失败: '+repr(player_source_result.errors+player_source_result.failures))
 data=dict(schema='shenwei-current-description-contract-v2',date='2026-11-27',career=2,
  scope=dict(roots=13,knacks=18),method='Actual typed requests,original current Entry/primary/NPC incoming and temporary Stores;signed dual-connection player settlement for cross spear and generic career incoming owner;flat synthetic geometry;no client/live-save/restart.',
  roots=[dict(id=r,name=descriptions[r]['name'],original_description=descriptions[r]['detailed'],
    consumer=ROOT_CONSUMERS[r][0],status=ROOT_CONSUMERS[r][1])for r in ROOTS],
  knacks=knacks,
  local=dict(legacy_mechanics=LOCAL,range_policy='Arrow original 2300x450cm rectangle, height300cm; Wuqu local width550cm. Tianlong 2300x500cm at -100cm and Kuanglong 950x600cm at -50cm use their own rows. Jifeng retains the current menu rectangle and local 550cm width because its original logical row declares an 80-degree sector.',
   cross_spear_policy='LOCAL cast-time target qualification: signed Backwater-Wuqu state fixes both follow-up multiplier and rage cost across receiver re-quotes; latest target snapshot is still revalidated.',
   dragon_policy='current direct round590;Jifeng followup front half500;Liefeng Qisha round500;ordinary Liefeng/Tiger followup remains selected-only',
   timing_policy='Tianlong original CastLength800ms;Jifeng normal followup earliest0.5s/Wuqu0s,channel duration+3s grace',
   longzhu_total_attack='mean(actual effective external attack pair)+mean(actual effective internal attack pair),10% added before shared mitigation',
   passive='current learned20% after final equipment/growth maximum;integer truncation once',
   control='existing LOCAL control lock2s/base radius500,not verified native control animation'),
  remaining=[
   'Arrow Qisha×5,tiger Qisha LOCAL×5 and backwater Qisha×1.2 now use real committed threat and AI selection in shared Xiejin map10906/plane504306/boss1;other multi-player NPCs and final transaction boundaries are not covered by these three tests.',
   '破军人数伤害增幅、按命中人数减少的调息量及落点范围缺少原文数值，按授权明确标注LOCAL：native_player_combat_shenwei_pojun.LOCAL_RULES/POLICY。真实双连接测试覆盖一名敌对玩家的地形落点、接触/应用ACK、受方Store失败回滚与重试；2名以上结算与鼓舞尚未获得同等级多人集成验证。',
   'Actual NPC HitControl and signed player control layers consume immunity leases. Backwater clears committed document stagger only after payment;Wudi clears source-qualified actual NPC positive-DP-to-zero state without restoring DP. Other original native control categories and client callbacks remain unverified;document knee jump lock is a distinct condition and is not broadened into Backwater cleanse.',
   'Native path/collision/animation/client keyboard and live multiplayer were not run. Source and temporary-owner tests do not prove those.',
   'Preaudit third finding recorded a detached damage quote before a mismatched fixture HP journal;new actual tests use coherent live HP and Store HP journal and verify committed output.'],
  validation=dict(typed_entry_observations=len(observations),entry_admitted=sum(x['accepted'].get('accepted')is True for x in observations),
   phase_exceptions=sum(len(x['phase_exceptions'])for x in observations),
   real_player_cross_spear=dict(test='test_shenwei_liefeng_cross_gun_uses_signed_backwater_wuqu_and_retries_once',
    passed=cross_result.wasSuccessful(),coverage='signed target state; 6x damage; double rage cost; target status expires before receiver quote; receiver Store retry'),
   real_player_backwater_absorption=dict(test='test_shenwei_backwater_wuqu_absorbs_real_player_damage_and_retries_once',
    passed=incoming_result.wasSuccessful(),coverage='real Zhenwu player hit; active Backwater-Wuqu target; pre/post-defense HP damage and proportional rage deduction; receiver Store rollback, one retry, and request replay idempotence',
    production_path='native_career_incoming.Controller.quote_damage dispatches the defender career incoming mechanic and commits its HP/rage changes in the existing receiver Store transaction'),
  real_player_backwater_qisha_reduction=dict(test='test_shenwei_backwater_qisha_reduces_real_player_incoming_damage',
    passed=qisha_incoming_result.wasSuccessful(),coverage='actual duel hit against active Backwater-Qisha; 10% incoming damage reduction reaches committed target HP; request replay does not apply damage twice',
    production_path='native_career_incoming.Controller.quote_damage dispatches the Shenwei incoming mechanic and applies its multiplier before the receiver Store commit'),
   real_shared_threat_and_control=dict(modules=supplemental_names,tests=supplemental_result.testsRun,
    passed=supplemental_result.wasSuccessful(),coverage='Arrow side and corner NPC/duel boundaries, ordinary/Wuqu behavior packets, Qisha recast and Pojun receiver retry; three shared Xiejin threat multipliers drive actual next AI target and HP;paid Backwater clears real document stagger with failed-Store rollback and replay;actual knee jump lock stays distinct;Wudi clears actual NPC DP-break source without restoring DP,with failed-Store rollback and replay;Backwater does not claim DP-break cleanse'),
   fusion_pojun_player_landing=dict(test='test_learned_pojun_player_request_starts_paid_landing_without_early_transfer',
    passed=player_source_result.wasSuccessful(),coverage='level200 Shenwei actual 0x1b3b serial20 merge and duel;paid type2 0x172 landing waits for actual four-point terrain receipt before transfer;one hostile player gets contact then apply ACK;receiver Store failure leaves receiver combat state and source rewards unchanged;one retry commits damage and the five-second landing reward;request replay does not apply damage twice',
    local_rules='landing_radius_cm=1000;damage_each_extra_player=10%,damage_cap=50%;cooldown_each_extra_player_ms=1000,cooldown_cap_ms=5000;source description omits these quantities'),
   regression='See handoff/latest actual unittest result;not inferred from the typed-entry census.'),
  observations=observations,sources=[dict(path=p,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in FILES],
  backups='deployment_backups/shenwei_description_20261108',live_modified=False)
 path=ROOT/'static/skill_semantics/shenwei_description_contract_20261127.json'
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(data['validation'],ensure_ascii=False))


if __name__=='__main__':main()
