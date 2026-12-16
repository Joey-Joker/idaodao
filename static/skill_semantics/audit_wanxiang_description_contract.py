"""万象门派原文、物理诀要规范原文和已组合生产入口逐条审计。"""
from pathlib import Path
import copy,json,hashlib,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.test_wanxiang_description_contract import WanxiangDescriptionTests
from native_career_knack_text import contract
import native_wanxiang_mechanics as w

ROOTS={
w.BASIC:('native_career_sequence/native_wanxiang_mechanics','原三次连续输入/前方伤害，真实正命中每段文墨10，单段多目标只给一次。'),
w.GUARD:('native_wanxiang_guard_counter/native_career_counter_motion','真实已支付格挡窗口、四式飞墨25米/1秒强格挡、命中神韵1、刷新贯军和有限流云二式；自动/手动归真，真实原NPC来袭专测。'),
w.POJUN:('native_wanxiang_mechanics/native_wanxiang_original_attack_knacks','原前方群伤、定力与实际命中文墨25一次；七杀2.5倍/神韵1，武曲定力1.4倍。'),
w.ZONG:('native_wanxiang_missing_source/native_wanxiang_path_selection/native_wanxiang_description_source','原18米地面动作，普通单体选中优先/否则最近路径目标；实际命中50文墨换1.2倍/神韵1；当前治疗姿态精准移除原150011阻断，真实10秒CD且不耗文墨；原缺失系数明确为既有破军势五字段LOCAL代理。'),
w.QIAN:('native_career_sequence/native_wanxiang_original_core_knacks','实际多段前方伤害，施放50文墨换1.2倍/神韵1，乾坤100文墨换1.4倍/神韵2；七杀原三个数值子段；破军原目标地面聚拢。'),
w.YONG:('native_career_sequence/native_wanxiang_mechanics','已组合实际五次独立输入五个不同原子段；前四段贯军CD不变，第五段真实命中才刷新；活敌方目标门槛。'),
w.LIUYUN:('native_wanxiang_liuyun/native_wanxiang_original_attack_knacks','一式4次0.25秒实际伤害/各3文墨，有限手动二式20文墨；乾坤二式1.2倍及压制；破军24次/6秒旋转与禁用其他招式。'),
w.NIJUN:('native_wanxiang_mechanics/native_career_self_conditions','真实NPC耗尽定力后原施放清除破定；1秒霸体、周围击飞与5秒回定期，每次真伤恢复LOCAL5定力。'),
w.DUN:('native_wanxiang_description_source/native_career_motion_owner/native_career_self_conditions','真实破定清除，原后撤有符号段总约−524.35cm；免普通伤控只认本次已提交原动作0..3.66667秒；.9秒/3.9秒真实入伤边界通过。'),
w.GUAN:('native_career_drinking_owner/native_career_sequence/native_wanxiang_mechanics','原两次输入、绕真实目标身后/回身；原20%饮血必会心，精英终结气血/文墨/杀意与CD；七杀13米/15秒/不穿人一式由原诀要消费者。'),
w.XP:('native_career_sequence/native_entry_skills','原500杀意只收一次，已组合原多段范围实伤。'),
w.CORE:('native_wanxiang_mechanics/native_wanxiang_original_core_knacks','立即50文墨/1神韵，真实25次每秒2文墨；轮询末次宽限仅结算不延长增益；周围击飞、2秒霸体，武曲每次额外2文墨。'),
w.DIANTAI:('native_wanxiang_team_source/native_wanxiang_mechanics','真实同队自己/队友、15文墨、30分钟唯一沁染；成功源Store后Registry锁替换标记，接收者自己的Store结算治疗；强化低50%受疗30%接通万象/天香实际治疗，跨配置失效。'),
w.RANQING:('native_wanxiang_team_source/native_wanxiang_mechanics','真实自己/队友20次每秒治疗、10文墨；强化全队且低50%立即结算剩余治疗；LOCAL等级为基础1+当前已支付赴心神韵0..4点。低等级补施保留同一连接原倍率/强化和节奏，延1秒/1次治疗；同级或更高替换为20秒。源Store失败不消费，真实队友Store已验证；原生等级编码未恢复。'),
w.BILUO:('native_wanxiang_team_source/native_wanxiang_mechanics','实际双连接群疗；引导中点苔单疗/染青群疗保留引导且不另收费；全程霸体/NPC减伤50%，其他技能中断后两者立即停止。'),
w.WARD:('native_wanxiang_team_source/native_wanxiang_mechanics/native_career_incoming','实际同队起手5秒盾+4次30秒盾，强化立刻给全部四层；真实受击有限容量吸收，同源或接收Store失败保留原状态；离队前未接收效果失效。'),
w.MOYUN:('native_wanxiang_mechanics/native_career_speed_owner/native_career_motion_owner','治疗姿态解压制/击飞、原负向撤退动作；实际原Roles500/300经LOCAL1.5倍变750/450，10秒到期恢复500/300。'),
w.XUMO:('native_wanxiang_mechanics','真实5次每秒Mana内息25..100换文墨5..20；500内息实际换100文墨，原保存和周期末次已验证。'),
w.FUXIN:('native_wanxiang_mechanics','一次消费全部0..4神韵，4点强化；点数插值为LOCAL；真实强化万嶂立刻五盾、强化染青群体与低血结算通过。'),
w.STANCE:('native_wanxiang_mechanics','真实脱战战斗/治疗切换，治疗和战斗技能分别门槛；原150011姿态状态。'),
w.DASH:('native_wanxiang_missing_source/native_wanxiang_path_selection','原文15米路径群伤、武曲延2米；真实多目标沿路选择及一次原位移；原缺失数值仍是既有破军势五字段LOCAL代理。')}
GROUPS={
11411200:'单个浮空玩家首段压制及1.1倍是条件公式；真实敌对玩家来源缺失。',
11411100:'实际NPC2.5倍、四次原地面吸附、关联七杀千军CD每次LOCAL−1秒。',
11411300:'实际24次/6秒旋转、20秒CD、3秒霸体和施法锁；多玩家加伤/加速/持续霸体/至多6秒减CD仅条件公式。',
11412200:'实际定力伤害1.4倍且不重复原字段。',11412100:'实际NPC2.5倍并每次施放神韵1。',11412300:'多玩家增伤LOCAL每额外10%/上限50%；玩家来源缺失。',
11413200:'真实第二次输入落垂露，两点神韵只收一次，原子额外伤害/抓取；乾坤武曲期间降为1点；原14秒纵飞白及骥奔泉17米。',
11413100:'实际NPC额外200%及无条件基础20%增伤/神韵1，文墨不耗，原额外数值来源11160308与主伤同Store。',
11413300:'实际纵飞白不耗文墨/无增强，路径穿人请求；原骥奔泉CD30秒，多玩家条件公式。',
11414200:'真实飞墨正伤害附加LOCAL10秒同生成染墨；实际贯军对染墨目标距离+6米，失败Store不给标记。',
11414100:'实际直接范围归真、消耗所有神韵并按点数提高伤害，源Store失败不消费。',
11414300:'实际原地范围格反/自动归真不前冲、控制LOCAL1秒；第五段15秒伤害增益按命中人数插值上限27.5%，多人玩家增伤只保留条件公式。',
11415200:'单玩家1.5倍条件公式，真实玩家来源缺失。',
11415100:'原11160410/11/12三个数值源，NPC2.5倍、玩家0、整个实际序列免控；流云七杀减CD。',
11415300:'原规范文本短蓄力LOCAL300ms、全程免控、实际原目标地面聚拢；多玩家加伤仅条件公式，不采用另一变体无控制文本。',
11416200:'实际每秒总4文墨、贯军13米与3秒LOCAL压制定身/真气紊乱、落垂露神韵1；不混入其他物理变体零消费文本。',
11416100:'实际额外3神韵、刷新四象、NPC1.15倍/玩家0；贯军固定13米15秒、不穿人仅一式、NPC命中神韵1。',
11416300:'实际NPC不冒充玩家；按真实玩家数霸体最多6秒/每5秒玩家范围伤/玩家击败延3秒最多4次目前条件公式。'}
FILES=['native_wanxiang_mechanics.py','native_wanxiang_team_source.py','native_wanxiang_description_source.py','native_wanxiang_original_core_knacks.py',
 'native_wanxiang_original_attack_knacks.py','native_wanxiang_guard_counter.py','native_wanxiang_liuyun.py','native_wanxiang_path_selection.py','native_wanxiang_missing_source.py',
 'native_career_incoming.py','native_career_mechanic_facts.py','native_career_action_owner.py','native_career_effects.py','native_career_team_effects.py',
 'native_career_entity_runtime.py','native_career_guard_owner.py','native_career_self_conditions.py','native_career_umbrella_source.py','native_tianxiang_team_source.py','native_career_target_motion.py','native_career_sequence.py','native_career_tick_owner.py',
 'static/skill_semantics/test_wanxiang_description_contract.py']

def main():
 school=next(c for c in json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())['careers']if c['career']==13)
 forms={11411:w.LIUYUN,11412:w.POJUN,11413:w.ZONG,11414:w.GUARD,11415:w.QIAN,11416:w.CORE}
 test=WanxiangDescriptionTests();test.setUpClass();observations=[]
 for root,group in[(int(r['skill_id']),None)for r in school['roots']]+[(forms[k['group']//1000],k['group'])for k in school['knacks']]:
  (f,r,e),(g,v,d)=test.ready(group)
  try:
   f.effect.powers[10]=(0,4)
   if root in w.HEAL:test.healing();test.hp(test.source,(1000,10720));test.hp(test.target,(1000,10720))
   if root==w.FUXIN:f.effect.powers[10]=(4,4)
   if root==w.XP:
    f.effect.powers[4]=(1000,1000);s=copy.deepcopy(r.store.state);s.powers[4]=(1000,1000);r.store._commit(s)
   hp=r.boss['hp'][0];friendly=v.store.state.powers[0][0];start=len(f.events)
   test.cast(f,e,root,7201,target=d.actor if root in(w.DIANTAI,w.RANQING)else 0 if root==w.STANCE else None)
   accepted=copy.deepcopy(e.last_result);test.pump(8 if root==w.XP or group==11411300 else 6 if root in(w.WARD,w.XUMO)else 2)
   events=f.events[start:]
   observations.append(dict(root=root,group=group,accepted=accepted,composed=bool(e.profile.get('_career_enhancement')),
    actual_hp_loss=hp-r.boss['hp'][0],actual_ally_hp_gain=v.store.state.powers[0][0]-friendly,
    actual_primary=[v for k,v in events if k=='dungeon_player_hit'],phase_exceptions=[v for k,v in events if k=='career_description_phase_exception'],
    phase_rejections=[v for k,v in events if k=='career_entry_phase_committed'and v.get('reason')],
    deferred=[a for k,v in events if k.endswith('_committed')for a in v.get('unexecuted',())]))
  finally:test.doCleanups()
 knacks=[]
 for k in school['knacks']:
  source=contract(k['knack_id'],13)
  knacks.append(dict(k,placeholder_description=k['description'],description=source['text'],canonical_source=source,
   audit_state='audited_with_explicit_native_gaps',implementation=GROUPS[k['group']]))
 out=dict(schema='wanxiang-current-description-contract-v1',date='2026-11-24',career=13,scope=dict(roots=21,knacks=18),
  method='客户端门派原文+原物理诀要规范文本；实际typed请求→已组合Entry→原NPC/真实连接队友/临时Store。18条占位描述不作为语义；完整规范文本单独保留。',
  roots=[dict(r,audit_state='audited_with_explicit_native_gaps',consumer=ROOTS[r['skill_id']][0],implementation=ROOTS[r['skill_id']][1])for r in school['roots']],knacks=knacks,
  local=dict(existing_numeric_policy=w.POLICY_VALUES,periodic_final_dispatch='LOCAL末次最大250ms轮询宽限，保持原始1秒节奏，不补历史；技能增益结束仍原25/4/5秒',
   party='真实同Registry连接/同队/同地图实例层，LOCAL3000cm；每个接收者自己的Store一次结算',motion='原撤退有符号时间段，地面实际到达/低空碰撞未现场验收'),
  validation=dict(typed_observations=len(observations),admitted=sum(o['accepted']['accepted']is True for o in observations),
   phase_exceptions=sum(len(o['phase_exceptions'])for o in observations),phase_rejections=sum(len(o['phase_rejections'])for o in observations),
   recorded_regression=json.loads((ROOT/'static/skill_semantics/wanxiang_description_regression_20261108.json').read_bytes()),
   current_supplemental_regression=json.loads((ROOT/'static/skill_semantics/wanxiang_ranqing_current_regression_20261108.json').read_bytes())),
  remaining=['染青原生状态等级编码未恢复；用户授权的LOCAL赴心强度分级、低等级延1秒已在真实双连接/临时Store验证。',
   '纵飞白/骥奔泉原数值和部分诀要未知回调/原几何未完全恢复；保留明确LOCAL数值与形状边界。',
   '敌对玩家真实HP/浮空/人数等生产来源缺失；相关PvP诀要目前条件公式和NPC负例，未冒充PvP端到端。',
   '客户端低空使用、地面到达、穿人碰撞和完整招式表现未现场验收。'],observations=observations,
  sources=[dict(path=p,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in FILES],live_modified=False)
 (ROOT/'static/skill_semantics/wanxiang_description_contract_20261108.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({k:v for k,v in out['validation'].items()if k!='recorded_regression'},ensure_ascii=False))
if __name__=='__main__':main()
