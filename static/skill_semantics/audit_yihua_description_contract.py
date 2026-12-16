"""移花当前门派原文、真实已组合入口和逐技能消费者记录。"""
from pathlib import Path
from datetime import date
import copy,json,hashlib,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.test_yihua_description_contract import YihuaDescriptionTests

ROOTS={
20001001:('native_career_sequence/native_yihua_wuyun_charge','原五次连续输入；实际第三段蓄劲经过时间驱动第四段11档LOCAL伤害包络，原20003032十一层与明玉十层严格分离；专属实际生产测试。'),
20002001:('native_yihua_mechanics/native_career_drinking_owner/native_career_hit_rng','当前入口确认旧路径无玉灵写入；实际施放同事务增加10并有生产回归。明玉10强化4倍/消费/压制；精英击杀刷新已独立于低血饮血。满血精英的30%回血仍被共享饮血奖励器的drinking_triggered门槛阻断，列为跨职业剩余项。'),
20003001:('native_career_image_owner/native_yihua_dayin_owner','真实连接确认并完成地面定位的原幻象才可持续伤害/拉扯；专属socketpair原运输回执、周期HP、诀要测试；单独输入且无幻象运输的0HP不标为失败或已执行。'),
20004001:('native_yihua_description_source/native_yihua_return_owner/native_career_motion_owner','补自己原20004101数值，实际单体伤害/定力；原1300cm地面前进和30米内7秒手动返回；破军7秒自动返回跨其他施法保存且只一次，同Store失败可重试。'),
20005001:('native_career_sequence/native_yihua_mechanics','原三段范围，实际第三段命中刷新漱玉；踏雪命中后的真实1.5倍裁玉，倍率为LOCAL原文未给定数值。'),
20006001:('native_career_motion_bridge/native_yihua_description_source/native_career_guard_owner','原后撤路径及周围幻定2秒；免伤仅在真实已提交原运动时段.6667..2.4秒生效；实际NPC在.3/.9/2.6秒入伤验证。'),
20007001:('native_yihua_missing_source/native_yihua_description_source/native_career_hit_rng/native_career_image_follow','原漱玉20007101数值；实际前方矩形，单体2倍/多体不加倍，命中玉灵30仅一次；珑铸宽+9%、独立20%随机减接玉2.5秒，失败不消费；真实幻象跟随共享Store。'),
20009001:('native_yihua_mechanics/native_yihua_team_source/native_yihua_description_source','真实队友20秒线性会伤0→70%为LOCAL；二段原20009201实伤，原二段2秒霸体，破军于二段施放时25米内有队友才改为3秒；第一段受压制只解控；第二段仍解控攻击；武曲.8秒实际施放时间表霸体，七杀在效果持续期间对头目增伤10%，会心仍依原规则判定。'),
20011001:('native_yihua_mechanics/native_yihua_description_source','非头目束缚LOCAL3秒/武曲4秒；七杀实际头目一次2倍花杀原系数/无束缚；破军真实路径控制及25米真实队友存在时明玉10。'),
20012001:('native_career_guard_owner/native_yihua_mechanics','真实支付后LOCAL.8秒格反窗口，原NPC来袭仅一次免伤，并幻定2秒；不借用未知native格挡回执。'),
20013001:('native_career_image_owner/native_career_image_damage/native_yihua_mechanics','压制1秒，真实运输确认的原敌方幻象5秒，自己/真实队友攻击共享本体100%HP；玩家外防.9与继承连招规则保留，真实敌对玩家生产来源缺失不标PvP完成。'),
20014001:('native_yihua_description_source/native_career_sequence','修复原声明四子段实际编排：首段支持、后三段范围实伤；通用杀意500一次LOCAL；全部3实际HP命中。'),
20015003:('native_yihua_mechanics/native_career_speed_owner','实际开关接入角色原场景DA3/type11速度，LOCAL行走=原速度一半，关闭恢复同一原基准；保留原吹笛施放动画，未声称native循环行走动画完成。'),
20010001:('native_player_combat_yihua_wuyun/native_player_combat_receiver/native_player_combat_phase/native_player_combat_service/native_yihua_mechanics','支持的真人五韵正伤命中采用明确LOCAL第1重规则：20%概率转移目标Custom0/power9一点到来源同槽，并在同一受方提交与ACK后奖励来源资源和明玉一层；缺少资源槽时技能照常命中。概率、数量和资源映射均非原服参数；各重原吸取类型/NPC资源owner/其他入口未恢复。')}
FORMS={20007001:(20007010,20007020,20007030),20003001:(20008010,20008020,20008030),20002001:(20009010,20009020,20009030),
 20004001:(20009110,20009120,20009130),20009001:(20009210,20009220,20009230),20011001:(20009310,20009320,20009330)}
GROUPS={
20007010:'真实命中数为1时压制1秒。',20007020:'真实头目伤害×1.25且不重复原组合。',20007030:'真实多目标每额外目标LOCAL+10%、上限50%；2目标各1.1倍且玉灵30一次。',
20008010:'实际原幻象周期定力伤害×1.1。',20008020:'实际原幻象命中头目降低大音CD，LOCAL每次1秒；同周期多目标仅一次。',20008030:'实际原幻象命中多体，目标韧劲×.8/10秒。',
20009010:'实际命中破定目标LOCAL额外1秒压制。',20009020:'实际正命中头目独立20%随机刷新CD，随机与HP/CD同Store。',20009030:'饮血终结实际恢复内息100%，与精英气血恢复分开。',
20009110:'原文基础相同，真实7秒手动返回、30米限制。',20009120:'原组合CD−2000ms单一消费。',20009130:'真实支付/原前进已提交后7秒自动回返，跨其他施法不丢；真实Store失败无移动发布/无重复攻击。',
20009210:'实际已支付第一段.8秒原时间表霸体，有限到期。',20009220:'原长说明20009220指定效果持续期内对头目增伤10%，到期或普通目标沿用原伤害。',20009230:'二段施放时25米内有队友，自己和范围内队友获得3秒霸体；独自施放保持2秒，二段独立计时。',
20009310:'LOCAL基础3秒+原文1秒，真实控制4秒。',20009320:'可命中头目，LOCAL花杀原伤害×2一次，无束缚。',20009330:'真实角色→选中目标路径400cm宽LOCAL控制；25米真实连接队友获得明玉10，下一花杀真实4倍并消费。'}
FILES=['native_yihua_mechanics.py','native_yihua_description_source.py','native_yihua_team_source.py','native_yihua_return_owner.py',
 'native_career_sequence.py','native_career_phase_bridge.py','native_career_tick_owner.py','native_career_team_effects.py',
 'native_career_umbrella_source.py','native_career_hit_rng.py','native_career_description_selection.py','native_career_described_motion.py',
 'native_career_motion_owner.py','native_career_guard_owner.py','native_career_combat_closure.py','native_career_phase_sources.py',
 'native_dungeon_runtime.py','native_world_mob_runtime.py','native_career_owner_facts.py','native_player_combat_targets.py',
 'native_player_combat_phase.py','native_player_combat_service.py','native_career_mechanic_state.py','native_career_resource_claims.py',
 'native_career_drinking_owner.py','career_session.py',
 'native_player_combat_yihua_wuyun.py','native_player_combat_receiver.py','native_player_combat_phase.py',
 'native_player_combat_service.py','static/skill_semantics/test_player_combat_yihua_wuyun.py',
 'static/skill_semantics/test_player_combat_session.py','static/skill_semantics/test_yihua_description_contract.py']

MATRIX = 'static/skill_semantics/yihua_feature_matrix.json'
# 目录摘要和武功长说明存在效果差异的选项，需要以长说明重新验收。
LONGTIP_REVIEW = {57102, 57302, 57303, 57304, 57503, 57702, 57703, 57704, 58303}

def main(path=ROOT/'static/skill_semantics/yihua_description_contract_20261108.json'):
 forms=json.loads((ROOT/MATRIX).read_bytes())['knack_options']
 physical={form['knack_id']:form for form in forms}
 school=next(s for s in json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())['careers']if s['career']==9)
 test=YihuaDescriptionTests();test.setUpClass();observations=[]
 for root,group in[(r,None)for r in ROOTS if r!=20010001]+[(r,g)for r,groups in FORMS.items()for g in groups]:
  f,e=test.ready((group,)if group else(),normal=root==20011001 and group!=20009320)
  try:
   if root==20014001:
    f.effect.powers[4]=(1000,1000);s=copy.deepcopy(f.store.state);s.powers[4]=(1000,1000);f.store._commit(s)
   if root==20002001:
    maximum=f.effect.powers[9][1];f.effect.powers[9]=(20,maximum)
   hp=f.r.boss['hp'][0];powers_before=copy.deepcopy(f.effect.powers);test.cast(f,e,root);accepted=copy.deepcopy(e.last_result);test.full_pump(f,8 if root==20014001 else 2)
   observations.append(dict(root=root,group=group,accepted=accepted,composed=bool(e.profile.get('_career_enhancement')),
   actual_hp_loss=hp-f.r.boss['hp'][0],powers_before=powers_before,actual_powers=copy.deepcopy(f.effect.powers),actual_primary=[v for k,v in f.events if k=='dungeon_player_hit'],
    phase_exceptions=[v for k,v in f.events if k=='career_description_phase_exception'],
    phase_rejections=[v for k,v in f.events if k=='career_entry_phase_committed'and v.get('reason')],
    deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]))
  finally:test.doCleanups()
 out=dict(schema='yihua-current-description-contract-v1',date=date.today().isoformat(),career=9,scope=dict(roots=14,knacks=18),
  method='客户端门派原文逐条保留；真实typed请求→已组合Entry→实际私有NPC/World/临时Store；特殊幻象另由真实socketpair原运输确认专门测试。',
  roots=[dict(skill_id=r['skill_id'],name=r['name'],description=r['description'],previous_audit_source=r['current_audit_source'],audit_state='audited_with_explicit_native_gaps',consumer=ROOTS[r['skill_id']][0],implementation=ROOTS[r['skill_id']][1])for r in school['roots']],
  knacks=[dict(knack_id=k['knack_id'],group=k['group'],name=k['name'],catalog_description=k['description'],
   previous_audit_source=k['current_audit_source'],description=physical[k['knack_id']]['original_detailed'],
   original_detailed=physical[k['knack_id']]['original_detailed'],
   physical_description_rows=physical[k['knack_id']]['physical_description_rows'],
   audit_state=('verified_against_physical_longtip' if k['knack_id'] in (57903,57904) else
                'physical_longtip_review_pending' if k['knack_id'] in LONGTIP_REVIEW else 'audited'),
   implementation=GROUPS[k['group']])for k in school['knacks']],
  local=dict(shuyu='原长1800cm；LOCAL邻接踏雪宽400×1.09、垂直300cm，未恢复自己原宽',rumeng='基础束缚3秒/七杀花杀系数×2/路径宽400cm',
   tiandi='真实队伍25米实时资格；线性0..70%/20s；二段各中心500cm；原会伤阶梯未恢复',taxue='原behavior0经过既有MotionOwner11061 fallback；地面1300cm/返回原点；原到达动画未证实',
   flute='原角色场景速度×.5，再次施放×1；未宣称原行走速度或持续动作已恢复',
   passive='LOCAL第1重真人五韵正伤命中采用20%随机、将目标Custom0/power9的一点转为自身power9；仅受方拥有该资源槽时报价，成功扣减和来源奖励绑定同一受方提交/ACK。概率、数量与资源槽映射均为离线规则；缺槽时技能照常命中且不转移。各重原资源种类、NPC目标资源owner和客户端Buff显示未恢复。'),
  validation=dict(typed_observations=len(observations),admitted=sum(r['accepted'].get('accepted')is True for r in observations),
   phase_exceptions=sum(len(r['phase_exceptions'])for r in observations),phase_rejections=sum(len(r['phase_rejections'])for r in observations),
   recorded_regression=json.loads((ROOT/'static/skill_semantics/yihua_description_regression_20261108.json').read_bytes())),
  remaining=['天水明玉仅在支持的真人五韵路径实现明确LOCAL第1重规则：20%成功时同一受方Store/ACK结算目标Custom0/power9扣1和来源power9加1及明玉层数。此资源映射、概率、数量不是原服参数；未恢复随重数增加的原资源种类/数值、NPC目标资源owner、其他移花攻击入口及客户端Buff显示。',
   '真实敌对玩家HP/外防/原控制生产来源仍缺；接玉玩家减防与继承玩家连招未宣称PvP端到端完成。',
   '客户端低空使用、持续吹笛行走动画、地面实际到达/碰撞和动作表现尚未现场验收；原未知数值均标LOCAL。'],
  observations=observations,sources=[dict(path=p,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in [*FILES,MATRIX,'static/skill_semantics/audit_yihua_description_contract.py']],live_modified=False)
 path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({k:v for k,v in out['validation'].items()if k!='recorded_regression'},ensure_ascii=False))
if __name__=='__main__':main()
