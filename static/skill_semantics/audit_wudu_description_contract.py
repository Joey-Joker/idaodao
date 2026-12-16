"""五毒15根/18诀要逐条当前原文、实际入口观察及LOCAL选择。"""
from pathlib import Path
from datetime import date
import copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.test_wudu_description_contract import WuduDescriptionTests
from static.skill_semantics.audit_description_forms import pump
from native_wudu_mechanics import POLICY_VALUES

ROOTS={
17100001:('native_career_sequence/native_career_area_owner/native_wudu_mechanics',
 '原三输入扇区；末击真实刷新黑雾。普通潜行影刺合并三段，破军取原17109010单体系数与七米射程。命中刷新凤凰与植蛊；滚动/索命上挑共享10秒等待。'),
17101001:('native_career_wudu_baohun/native_wudu_baohun_incoming/native_career_motion_bridge',
 '首段沿朝向发送经地形确认的本地300厘米前冲。两段使用原460厘米范围。切磋和联赛均按施放者位置选敌，二段在翻滚离开的位置结算。普通二段被护盾全额吸收仍植蛊，受方保存失败重试只生效一次。实际NPC受击触发原17101201伤害/植蛊/0.5秒免疫和后撤，原地面查询及同Store；普通首段不植蛊。破军按原17101109与17101209结算。施放时免控、照常承伤，受击不后撤；主动翻滚二段仍造成范围伤害，取消植蛊。'),
17102001:('native_career_sequence/native_wudu_mechanics',
 '六次真实输入依次原17102101至17102601并压制；仅最后一式植蛊。低空依赖原native IsAir入场事实，未声称客户端低空验收。'),
17103001:('native_wudu_bianfu/native_bianfu_entry/native_bianfu_local_bridge/native_career_motion_bridge',
 '真实原开盾/15秒/资源抵伤/再次取消/周围控制；原500cm后撤、解控和免疫lease。实际入站伤害及所有三诀要已有独立事务测试。'),
17104001:('native_wudu_advanced/native_wudu_feique_ground/native_career_dedicated_bridge/native_career_wudu_tracking/native_wudu_dungeon/native_wudu_mechanics/native_player_combat_zhenwu_area',
 '普通飞雀消耗半蜃气，落地单目标额外50%、空击返半消耗。破军用原17104404在25米内选点，半径6米、高度3米、原施放810毫秒。NPC命中后按原受方832动作GeneralHurt的2秒时长施加硬直，霸体和免控仍承伤。免耗、调息30秒。玩家以落点为圆心选取，6米边界命中，6.01米落空。每名实际命中的敌方玩家给飞雀、百鬼各减3秒，封顶10秒。两名及以上刷新爆魂诀并获得5秒霸体。怪物不计入玩家数。当前珑铸38m追踪和每额外命中12%/6秒/60%封顶实际入口通过。入站阶段输出控制免疫，真实切磋的飞雀状态成功抵抗道生压制。'),
17105001:('native_wudu_description_source/native_career_periodic_owner/native_wudu_mechanics',
 '修复旧selected-only为真实前方范围；原全宽500cm，起点偏移-50cm，原有效长度1050/550cm；七杀缺少替换宽度数值，保留本地400cm。破定击倒；原地两变体；两种原地诀要均使用原260毫秒前摇；七杀原地对每个非玩家增伤20%，结算后不再跳伤。'),
17106001:('native_career_area_owner/native_career_target_runtime/native_career_target_motion',
 '原1400×400cm前方范围，所有实际命中目标地面拉扯到身前；三目标实际入口已通过。当前原文无旧+2m/85%植蛊，不启用该旧资格。'),
17121901:('native_career_drinking_owner/native_wudu_mechanics/native_wudu_blood_area',
 '原单体/近身击倒/10秒蛊；原20%饮血/2倍/必会心/精英终结恢复刷新。破军对附近NPC造成范围伤害，主击与邻敌同批保存。饮血后外功上下限提高10%，持续20秒，再次触发刷新。'),
17107001:('native_career_motion_bridge/native_wudu_description_source/native_wudu_mechanics',
 '真实目标突进/命中开启十字上挑；当前原文珑铸100%植蛊已从已学根资格接入。低空原入场事实。'),
17110001:('native_wudu_parasite_owner/native_wudu_description_source',
 '实际植入不再附加无描述HP伤害；每真打击叠层上限10，蜃意用原子17110201系数按层伤害、麻痹/满层击飞。破军真实1000→2000cm边界、霸体/植蛊/范围、>3真命中重报价并回满。'),
17111001:('native_career_dedicated_bridge/native_wudu_advanced/native_wudu_mechanics/native_career_target_conditions',
 '普通式5秒、初1.5秒鬼潜，出招或实际受击破隐；鬼潜窗口的普通来袭输出控制免疫；三次真实前方感知延长至9.5秒。修复第三感知为3秒禁轻功条件，不再禁止NPC普通攻击。破军调息90秒，原状态171113持续10秒，受伤保留潜行，盲蝠诀关闭，成功施放影刺后破隐。'),
17112001:('native_wudu_parasite_owner/native_career_wudu_tracking/native_career_action_owner',
 '实际仅激活本人的寄生与魂蛊；同Store消费/伤害/恢复，重复请求与到期poll不重复结算。'),
17120001:('native_wudu_xp_area/native_career_area_owner/native_career_sequence',
 '原一次杀意费用、原6个伤害子阶段范围；空选/多目标/中途死亡/出生代更换/多次扣费防止已有真实World测试。'),
17130801:('native_wudu_chuanfeng',
 '原合资格近身真命中后三秒、下一次微风免内息且快动作，真实原滚动路径/仅消费一次/到期/事务失败回滚测试。'),
17131101:('native_career_wudu_tracking/native_wudu_dungeon/native_wudu_description_source',
 '原文KNIFE4/.216伤害、10秒/重植/蜃意主动三条爆裂入口；唯一Tracking消费恢复。普通20%/头目LOCAL30%；真战斗满蜃气外功1.1与速度1.2，防重复乘算，条件失效即时不再投影。')}
GROUP_ROOT={17110101:17110001,17110201:17110001,17110301:17110001,
19001100:17105001,19001200:17105001,19001300:17105001,
19002100:17104001,19002200:17104001,19002300:17104001,
19003100:17121901,19003200:17121901,19003300:17121901,
19004100:17131101,19004200:17131101,19004300:17131101,
19005100:17103001,19005200:17103001,19005300:17103001}
GROUP_STATUS={
17110101:'原有效标量减3000ms，只消费一次。',17110201:'实际非玩家10层引爆另一次原系数伤害，原Store同事务。',
17110301:'实际1000/2000/2001cm边界；原霸体lease与魂蛊；入站阶段输出真人控制消费者识别的免控标记；800cm范围无麻痹；四个真命中加伤/回满，三人不回满。',
19001100:'真命中重置上挑计时并给立即上挑窗口。',19001200:'原武功长说明19001200要求原地施放，单个与多个非玩家分别增伤20%，玩家和未知类型无此加成。',
19001300:'实际原地，原前摇260毫秒，仅破定击倒；命中多个玩家时的增幅尚待取得数值。',19002100:'原19002101将落地选区指定为600厘米；公共地图和副本600厘米命中、601厘米落空，武曲命中产生击飞。',
19002200:'原长说明19002200指定对非玩家增伤30%。原伤害结算读取目标种类，单人落地加成仍单独计算。',19002300:'选择原171245替换招后，以地形核实的选点为圆心，原17104404首段在25米内可施放。公共地图与副本破军均免耗蜃气，零蜃气可施放。初始调息30秒。切磋及帮战中，命中1、2、3、4名敌方玩家，飞雀和百鬼同时缩短3、6、9、10秒。每人3秒来自玩家补充，10秒上限见原诀要。命中至少两人才重置爆魂诀并获得5秒霸体。增伤沿用本地每多一人增加20%、最高两倍。百鬼潜行10秒、调息90秒、受击保留、关闭盲蝠诀。原影刺·破军锁定七米内单个敌人。双连接切磋的受方在命中时气血不超过20%则额外承受100%伤害。命中减外防10%持续15秒、刷新凤凰决杀并植蛊。护盾全额吸收时亦能触发。帮派对战拒绝友方，退出交战帮派后减防失效。爆魂诀·破军受击不后撤、不植蛊，施放期免控，保留主动翻滚二段。本地二段霸体按原17101209施放者动作持续1秒，期间仍承伤，接出其他武功后结束。联赛选中一名玩家时，两名圈内敌人均承受首段，圈外玩家免受二段伤害。',
19003100:'实际近身成功可控击倒灵蛇调息减2秒。',19003200:'真实目标霸体事实×2，原事件拥有时不再乘。',
19003300:'原长说明要求饮血时造成范围伤害、外功提升10%持续20秒。已核验附近NPC、双连接切磋与联赛主击。',
19004100:'实际主动魂爆×2；非霸体5秒出伤×0.7，霸体排除，期限退出。',
19004200:'已验证噬魂蛊持续期间承伤提高5%。在共享话本与帮派对战中，其他攻击者也能享受。双连接切磋中受方保存失败时保持原值，重试成功后生效一次。',
19004300:'真实爆裂500cm周围伤害并植入未标记目标；同批到期原已标记者不循环重植。',
19005100:'真实破盾周围击飞，主动取消只一次返35%，到期不退款。',
19005200:'原诀要开盾时以自身为中心施放17103201，降仇恨选区为2000厘米。仇恨倍率、旧目录的额外加速和调息仍需核实。',
19005300:'实际每秒消耗LOCAL2%蜃气；累计每10%回2%HP；零气/死者/取消/到期停止，失败Store不提前移动计数。'}
FILES=['static/skill_semantics/test_wudu_feique_player_area.py','native_player_combat_relation.py','native_player_combat_control.py','native_player_combat_transfer.py','native_entry_world.py','static/skill_semantics/test_career_motion_rebase.py','static/skill_semantics/test_player_combat_session.py','native_player_combat_zhenwu_area.py','native_skill_facts.py','native_career_motion_owner.py','native_player_combat_wudu_soul.py','static/skill_semantics/test_wudu_shadow_duel.py','native_player_combat_skills.py','native_player_combat_damage.py','static/skill_semantics/test_wudu_soul_shared.py','native_wudu_feique_ground.py','native_skill_event_modifiers.py','native_career_primary_batch.py','static/skill_semantics/wudu_feique_pojun_original_20261127.json','native_world_mob_runtime.py',
 'native_gameplay.py','native_dungeon_runtime.py','native_wudu_fusion.py','native_career_mechanic_state.py','native_basic_attack_motion.py','native_career_wudu_baohun.py',
 'static/skill_semantics/test_career_feique_landing.py','native_wudu_advanced.py','native_dungeon_damage.py','native_player_combat_service.py','native_career_drinking_owner.py','static/skill_semantics/test_wudu_player_vulnerability.py',
 'static/skill_semantics/test_wudu_structured_battlefield_lifetime_20261126.py','static/skill_semantics/test_wudu_black_duel.py','native_player_combat_wudu.py','native_player_combat_phase.py','static/skill_semantics/wudu_black_original_20261127.json','native_wudu_mechanics.py','native_wudu_description_source.py','native_wudu_baohun_incoming.py','native_wudu_blood_area.py',
 'native_wudu_dungeon.py','native_career_wudu_tracking.py','native_wudu_parasite_owner.py','wudu_pursuit_protocol.py',
 'native_career_sequence.py','native_career_mechanic_facts.py','native_career_description_selection.py','native_career_phase_sources.py',
 'native_career_phase_bridge.py','native_career_action_owner.py','native_career_incoming.py','native_career_counter_motion.py',
 'native_career_target_conditions.py','native_career_effects.py','native_career_speed_owner.py','native_career_periodic_owner.py',
 'native_career_dedicated_bridge.py','static/skill_semantics/test_wudu_description_contract.py',
 'static/skill_semantics/test_wudu_mechanics.py','static/skill_semantics/test_wudu_parasite_production.py',
 'static/skill_semantics/player_daosheng_20261117/test_main.py',
 'static/skill_semantics/test_career_wudu_tracking.py','static/skill_semantics/test_career_periodic_owner.py',
 'static/skills/description_lua_audit.json','static/knack/catalog.json']

MATRIX = 'static/skill_semantics/wudu_full_feature_matrix.json'
# 目录摘要和武功长说明存在效果差异的选项，需要以长说明重新验收。
LONGTIP_REVIEW = {50003, 50802, 50803, 50804, 51002, 51004}

def main(path=ROOT/'static/skill_semantics/wudu_description_contract_20261108.json'):
 forms=json.loads((ROOT/MATRIX).read_bytes())['knack_forms']
 physical={form['knack_id']:form for form in forms}
 source=json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())
 school=next(r for r in source['careers']if r['career']==5);test=WuduDescriptionTests();test.setUpClass();observations=[]
 for root,group in([(r,None)for r in ROOTS if r not in(17130801,17131101)]+[(17121901 if r==17131101 else r,g)for g,r in GROUP_ROOT.items()]):
  f,e=test.ready(group)
  try:
   if root==17120001:
    pair=(f.effect.powers[4][1],)*2;f.effect.powers[4]=pair;draft=copy.deepcopy(f.store.state);draft.powers[4]=pair;f.store._commit(draft)
   hp=f.r.boss['hp'][0];test.cast(f,e,root,4890)
   result=copy.deepcopy(f.skills.wudu_advanced.last_result if root in(17104001,17111001) and not e.handles(root) else e.last_result);pump(f,7)
   observations.append(dict(root=root,group=group,accepted=result,actual_hp_loss=hp-f.r.boss['hp'][0],
    actual_primary=[v for k,v in f.events if k=='dungeon_player_hit'],
    phase_exceptions=[v for k,v in f.events if k=='career_description_phase_exception'],
    phase_rejections=[v for k,v in f.events if k=='career_entry_phase_committed'and v.get('reason')],
    deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]))
  finally:test.doCleanups()
 data=dict(schema='wudu-current-description-contract-v1',date=date.today().isoformat(),career=5,scope=dict(roots=15,knacks=18),
  method='Current retained in-game Chinese descriptions, actual typed Entry, World, private NPCs and temporary stores. The linked player tests use distinct local connections in duels, family leagues and public wars. Ground checks use synthetic level terrain.',
  roots=[dict(skill_id=r['skill_id'],name=r['name'],description=r['description'],previous_audit_source=r['current_audit_source'],audit_state='local_contract_audited_shared_runtime_limits_listed',consumer=ROOTS[r['skill_id']][0],implementation=ROOTS[r['skill_id']][1])for r in school['roots']],
  knacks=[dict(knack_id=k['knack_id'],group=k['group'],name=k['name'],catalog_description=k['description'],
   previous_audit_source=k['current_audit_source'],description=physical[k['knack_id']]['original_detailed'],
   original_detailed=physical[k['knack_id']]['original_detailed'],
   physical_description_rows=physical[k['knack_id']]['physical_description_rows'],
   audit_state=('npc_damage_stationary_action_and_duel_verified' if k['knack_id']==50203 else
                'stationary_single_player_verified_multiple_player_scaling_open' if k['knack_id']==50204 else
                'feique_player_cooldowns_armor_and_stun_stealth_shadow_baohun_pojun_verified' if k['knack_id']==50404 else
                'timed_external_attack_and_npc_area_verified_player_secondary_open' if k['knack_id']==50604 else
                'threat_radius_verified_speed_and_cooldown_open' if k['knack_id']==51003 else
                'verified_against_physical_longtip' if k['knack_id'] in (50402,50403) else
                'physical_longtip_review_pending' if k['knack_id'] in LONGTIP_REVIEW else 'local_contract_audited_shared_runtime_limits_listed'),
   root=GROUP_ROOT[k['group']],implementation=GROUP_STATUS[k['group']])for k in school['knacks']],
  local=dict(existing=POLICY_VALUES,head_recovery_percent=30,normal_recovery_percent=20,
   black_geometry='own effective length1050/550cm, width500cm, offset -50cm; only Qisha replacement width remains LOCAL400cm',
   black_windup='original cast length 260ms in both stationary forms; no extra local windup',
   baohun_incoming='original17101201 circle460cm;LOCAL backward300cm grounded path,0.8s incoming activation window;await original terrain without new cost,expiry never invents immunity',
   blood_area='LOCAL500cm;copy actual already-defended primary HP loss once per neighbor,no secondary RNG/critical/defense/recursive effects',
   soul_spread='LOCAL500cm;original KNIFE4/.216 on all other targets;event-start owned marks excluded from reimplant'),
  remaining=['飞雀破军的本地硬直取原受方动作的2秒。原服逻辑硬直时长、逐人增伤的原始系数和客户端落点表现仍待核实。爆魂诀前冲的原版距离、客户端到达表现以及普通形态遭玩家攻击触发的自动遁离尚待验收。',
     '狂蜂追命破军对额外敌方玩家的范围结算尚未接入。原范围半径及次目标系数待确认。',
    '黑雾刀法已在本地双连接单挑结算玩家气血与破定击倒；战场多人命中及破军逐人数增幅尚未验收。',
   'Native client animation/collision/arrival and keyboard were not run;grounded packet issuance is not verified arrival.',
   'One real local duel verified Feique immunity against Daosheng suppression while HP damage still settled;other player attack/control combinations and native client callbacks remain unverified.',
   'Qinggong lock is an exact 3-second hostile condition;current registered NPC has no lightfoot input producer;ordinary NPC attacks are deliberately allowed.',
   'Bianfu Qisha uses existing local threat bridge;no claim of full multiplayer target/threat parity.',
   'Conditional Shaqi server speed/attack projection is exercised with real Roles baseline;original native171087 visual remains unimplemented.',
   'Unknown numeric values are explicitly LOCAL above;no original callback reconstruction is implied.'],
  validation=dict(typed_entry_observations=len(observations),entry_admitted=sum(r['accepted'].get('accepted')is True for r in observations),
   phase_exceptions=sum(len(r['phase_exceptions'])for r in observations),phase_rejections=sum(len(r['phase_rejections'])for r in observations),
   recorded_regression=json.loads((ROOT/'static/skill_semantics/wudu_description_regression_20261108.json').read_bytes())),
  observations=observations,sources=[dict(path=p,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in [*FILES,MATRIX,'static/skill_semantics/audit_wudu_description_contract.py']],
  backups='deployment_backups/wudu_description_20261108',live_modified=False)
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(data['validation'],ensure_ascii=False))

if __name__=='__main__':main()
