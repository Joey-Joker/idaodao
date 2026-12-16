"""神刀当前15根/18诀要描述、真实已组合入口和逐条消费者记录。"""
from pathlib import Path
import argparse,copy,json,hashlib,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
from static.skill_semantics.test_shendao_description_contract import ShendaoDescriptionTests
from native_shendao_mechanics import POINTS,LOCAL_RULES

ROOTS={
19107001:('native_career_sequence/native_career_area_owner/native_shendao_mechanics','原三次输入、前方范围、每段命中刀意10；沧海阶段hold0.7倍由原序列单一消费。'),
19170201:('native_shendao_description_source/native_career_combat_closure','修复selected-only为前方范围，原900cm长度/LOCAL邻接400cm宽度；多人命中刀意20只一次；沧海提速。'),
19104001:('native_career_drinking_owner/native_shendao_mechanics/native_career_motion_owner/native_player_combat_shendao_xiao','现有Entry地形运动所有者实现向实际目标接近；原动作事件的distance=100用于LOCAL停步距离。玩家原输入已接入同源地形、单目标受方伤害和红尘压制；饮血按受方当前20%气血阈值结算2倍及必会心，破军饮血刷新天地风火。玩家七杀保留原刀意和伤害，切磋击败无精英奖励。起手和受方写盘失败、源回执准备失败与重放已验。原饮血20%/2倍/必会心；真实精英击杀回复气血10%、刀意20、杀意50、刷新笑红尘；后3数未给出精确原文，LOCAL。'),
19120001:('native_career_sequence/native_shendao_mechanics','60刀意；单目标1.5倍；未命中LOCAL返30；天地风火追加真实命中返60。'),
19101001:('native_shendao_description_source/native_career_sequence/native_skill_facts','真实四次输入；第四原系数为0已按LOCAL第三击系数补齐；沧海+2000cm进入实际阶段选择/报价。云体接入身份匹配原Air与地形高度，100/250cm实际命中，251cm拒绝且资源/冷却/Store不变；首样本等待同源地形后只恢复一次。250cm复用现有LOCAL首跳高度。'),
19106001:('native_career_motion_bridge/native_shendao_description_source/native_skill_facts/native_career_motion_owner','原1500cm运动请求；实际命中击飞/红尘3秒；LOCAL近500cm会心+.5；云体100/250cm实际命中且沿同源地形路径编码到地面；251cm拒绝不扣费，首次Air缺高度等待取证后恢复一次。250cm复用现有LOCAL首跳高度；运动发包不冒充物理到达。'),
19130001:('native_shendao_fenghuo_owner/native_career_sequence/native_shendao_mechanics','实际8次375ms原19130201伤害及每次10刀意；无目标也恢复80；追加断中流保持原全部剩余段；免控3秒/入伤.9。'),
19108001:('native_shendao_description_source/native_career_sequence/native_shendao_mechanics','原200ms打击；LOCAL普通5体段+末段/七杀3体段+末段；沧海会心+.25只一次；入伤.9；实际阶段范围不再被根800cm截断。'),
19140001:('native_shendao_description_source/native_career_sequence','原三次XP范围阶段原系数全0，LOCAL各2倍原鹰击系数，原500杀意一次；三阶段实伤通过。'),
19190001:('native_career_self_conditions/native_career_action_owner/native_shendao_mechanics','实际NPC扣定力到0产生破定来源，解控同Store清除；命中回定LOCAL10/次、LOCAL10秒；周围击飞、1.5秒霸体、红尘3秒。'),
19191001:('native_career_counter_owner/native_career_guard_owner','真实支付格反/原NPC入站/原鹰击反伤系数、刀意20、命中重置踏浪；武曲压制/破军500cm二次目标选择已用真实雪夜活动多NPC注册目标验证；同Store/失败回滚。'),
19200001:('native_shendao_description_source/native_career_effects/native_career_puppet_owner','寂寞如雪已绑定当前已初始化神刀CareerPuppet槽位0，显隐请求由eagle_visibility消费，state2显示、state0收回，同Store提交后发送。原生战斗自动收回、失败重试与重复轮询已有离线用例；客户端画面待验。'),
19290001:('native_player_combat_shendao_zhuo/native_player_combat_control/native_career_incoming/native_shendao_team_source','已接入玩家原输入与原鹰19180003数值投影，50刀意/28秒；10米失明3秒、15米2.5秒、25米1.5秒，禁移动及施法、到期解除；命中玩家外防降低10%，碎甲与伤害同受方存档。远距线性和碎甲15秒沿LOCAL，失明最短1秒为规则下限。未命中、霸体、源受方保存失败、重放与风火中断衔接已验。'),
19030001:('native_shendao_mechanics/native_shendao_team_source/native_shendao_description_source','蓄劲到期真实原19150002、刀意20、周围击飞、3.5秒霸体；删除无描述HP攻击；自身/真实连接队友会伤+.1；LOCAL15秒/20米。'),
19210001:('native_shendao_mechanics/native_career_phase_bridge/native_career_counter_owner','首击即时外攻分量1.05，沧海1.1；原NPC格反同样即时投影且不生成假时长Buff；战斗每秒刀意3/沧海6。')}
GROUP_STATUS={
19108100:'武曲联赛实中单玩家1.25倍、多玩家1倍，一次20刀意。副本同怪及后续断中流保留原时序。专项见tmp/shendao_yingji_player_release_20261202.json。',19108200:'实际非玩家目标伤害提高50%。',19108300:'破军联赛实中两人1.1倍、三人1.2倍，一次20刀意；源受方写盘重试与重放已验。沿本地每多一人10%、上限50%，客户端原地动作待验。专项见tmp/shendao_yingji_player_release_20261202.json。',
19113100:'已获批准LOCAL真实斩血海/断中流破绽来源；狂风实际命中消费一层/压制，非每段重复消费。',
19113200:'原物理长说明300ms蓄劲、LOCAL3体段+末段；实际霸体目标每段×3.5。',19113300:'原已组合长度×1.2与末击系数×2；阶段有效范围960/1200cm，900cm真实6击。破军施展霸体跟随本次已付款阶段，末段写盘失败仍保留，提交、取消和过期后终止；龙首山击水控制已验。',
19107100:'武曲原组合+200cm，定力伤害提高55%，可再叠加红尘+500cm。',19107200:'按已选组长提示，对非玩家释放即回满刀意、伤害提高50%，移除目录下一击必会心。实际副本/公共NPC、未命中、饮血、精英终结、起手和伤害保存失败重试及重放已验。惊羽生产、持续时间、叠层计数及啄七杀追加系数待恢复；笑红尘玩家原输入、七杀排除条件、饮血与武曲/破军/红尘联动已经离线入口验证。',19107300:'原组合1.25只一次，实际饮血刷新天地风火，精英终结正常恢复刷新。',
19103010:'实际格反命中1.5秒压制。',19103020:'真实直接第二段，原鹰数值/范围、刀意20和踏浪刷新，不先进入格挡。',19103030:'真实雪夜活动公共NPC入站，原攻击者与其周围500cm登记敌对NPC同Store反伤；跨层、501cm外、友军排除；一次刀意20，失败重试和原flow重放均不重复。',
19112100:'门派已选组长提示解除自身压制；真实道生压制下零刀意可起手，1000cm以内免费，1001cm以上50刀意，仍28秒调息。源方保存失败保留压制，重试提交后解除；非压制原Buff保留。',
19112200:'免刀意、13秒调息，对非玩家四倍伤害，取消失明和碎甲，旧目录队伍会伤已移除。玩家原伤害、25米零刀意起手和源受方写盘重试已验。30层惊羽消耗与追加伤害仍缺原生产链和系数。',
19112300:'实际NPC主击与两个邻敌同原Store；玩家主目标沿原鹰数值，LOCAL5米邻敌沿已学鹰击数值。联赛三敌、敌我、500/501cm边界、25米主目标加外侧5米玩家或NPC、未选中拒绝、源受方保存失败和重放已验。仅主目标失明及玩家碎甲。NPC主目标旁玩家已接入同一范围事务，主击与邻敌数值分别报价；500/501cm、25米付款前拒绝、跨层拒绝、目标代次变化、源受方保存失败与重放已验。龙首山真实击水控制下仍按500cm范围命中，已移除目录额外限定的非受控起手条件。',
19030001:'真实原CD60→57秒；第二次输入提前激活只得20，保留第一次CD。',
19030101:'按原物理长说明，实际沧海状态对明确非玩家目标×1.2，任意破绽层数一致。',
19030201:'真实沧海风火命中多人地面拉扯、LOCAL每额外目标5%全攻防移速/上限25%；追加断中流后仍可完成原3目标拉扯与全部8段。'}
FILES=['native_player_combat_shendao_xiao.py','native_player_combat_phase.py','native_player_combat_service.py','native_player_combat_relation.py','native_player_combat_damage.py','native_player_combat_skills.py','native_player_combat_heguang.py','static/skill_semantics/test_shendao_xiao_players.py','native_player_combat_shendao_zhuo.py','native_player_combat_control.py','native_player_combat_zhenwu_area.py','native_career_incoming.py',
 'static/skill_semantics/test_shendao_zhuo_players.py','static/skill_semantics/test_shendao_zhuo_wuqu.py','static/skill_semantics/test_shendao_zhuo_qisha.py','tmp/shendao_zhuo_tip_source_20261203.json','native_shendao_mechanics.py','native_shendao_description_source.py','native_shendao_team_source.py','native_shendao_fenghuo_owner.py',
 'native_career_effects.py','native_career_puppet_owner.py','native_puppet_protocol.py','native_zhenwu_shadow.py','career_session.py',
 'static/careers/QSPuppetConfig_1.xml',
 'native_career_sequence.py','native_career_primary_batch.py','native_career_phase_bridge.py','native_career_cast_bridge.py','native_career_counter_owner.py','native_career_self_conditions.py',
 'native_career_mechanic_facts.py','native_career_team_effects.py','native_career_description_selection.py','native_career_phase_sources.py',
  'native_career_motion_owner.py','native_career_motion_maintenance.py','native_player_combat_weiming.py','native_player_combat_wuji.py','native_social.py','static/skill_semantics/test_career_motion_maintenance.py','native_skill_facts.py','native_air_fact.py','native_first_jump.py',
 'native_zhenwu_mechanics.py','native_entry_world.py','native_entry_motion.py','static/careers/all_motion_candidate_plan.json',
 'native_entry_skills.py','native_dungeon_runtime.py','native_world_mob_runtime.py','native_career_tick_owner.py','static/skill_semantics/test_shendao_description_contract.py',
 'static/skill_semantics/test_shendao_team_source.py','static/skill_semantics/test_shendao_fusion_contract.py',
 'static/skill_semantics/test_shendao_public_counter.py','static/skill_semantics/test_shendao_cloud_body.py',
'static/skill_semantics/shendao_flaw_user_rule.json','native_career_action_owner.py','native_career_cast_bridge.py',
'static/skill_semantics/career_puppet_owner_contract.json','static/skill_semantics/CAREER_PUPPET_OWNER_HANDOFF.txt',
'static/skill_semantics/SHENDAO_MECHANIC_HANDOFF.txt']

def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('--regression',default='tmp/motion_family_maintenance_regression_20261203.json')
 regression_path=parser.parse_args().regression
 before=source_snapshot()
 school=next(s for s in json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())['careers']if s['career']==8)
 historical_path='static/skill_semantics/shendao_description_contract_20261108.json'
 historical_raw=(ROOT/historical_path).read_bytes()
 historical=json.loads(historical_raw)
 historical_ref=dict(path=historical_path,sha256=hashlib.sha256(historical_raw).hexdigest())
 prior_roots={r['skill_id']:r for r in historical['roots']}
 prior_knacks={k['group']:k for k in historical['knacks']}
 original_path='tmp/school_original_tooltips_20261202.json'
 original=next(s for s in json.loads((ROOT/original_path).read_bytes())['schools']if s['career']==8)
 original_roots={r['skill']:r for r in original['skills']}
 original_knacks={r['group']:r for r in original['knacks']}
 longtip_groups=(19108100,19108200,19108300,19107100,19113200,19113300,19030101,19112100,19112200,19112300,19107200)
 original_ref=dict(path=original_path,sha256=hashlib.sha256((ROOT/original_path).read_bytes()).hexdigest())
 def reviewed(row,prior,implementation):
  row=copy.deepcopy(row)
  if 'group'in row:
   original=original_knacks[row['group']]
   field='primary_tooltip'if row['group']in longtip_groups else'catalog_text'
   row['description']=original[field]
  else:
   original=original_roots[row['skill_id']]
   field='detailed'
   row['description']=original[field]or original['short_when_detailed_empty']
  row['description_source']=dict(original_ref,field=field)
  record=copy.deepcopy(row.get('current_audit_record',prior))
  record['description']=row['description']
  record['description_source']=row['description_source']
  if row.get('consumer')is not None:record['consumer']=row['consumer']
  record['implementation']=implementation
  return dict(row,audit_state='audited_with_open_boundaries',current_implementation=implementation,
   current_audit_record=record,current_audit_source=original_ref,historical_audit_source=historical_ref,implementation=implementation)
 test=ShendaoDescriptionTests();test.setUpClass();observations=[]
 cases=[(r,None)for r in ROOTS if r!=19210001]+[(r,g)for r,groups in POINTS.items()for g in groups]
 for root,group in cases:
  f,e,_=test._eagle_ready()if root==19200001 else (*test.ready((group,)if group else()),None)
  try:
   if root==19140001:
    pair=(f.effect.powers[4][1],)*2;f.effect.powers[4]=pair;s=copy.deepcopy(f.store.state);s.powers[4]=pair;f.store._commit(s)
   hp=f.r.boss['hp'][0];test.cast(f,e,root,5600);result=copy.deepcopy(e.last_result);test.full_pump(f,7 if root==19140001 else 3.5)
   observations.append(dict(root=root,group=group,accepted=result,composed=bool(e.profile.get('_career_enhancement')),
    actual_hp_loss=hp-f.r.boss['hp'][0],actual_primary=[v for k,v in f.events if k=='dungeon_player_hit'],
    phase_exceptions=[v for k,v in f.events if k=='career_description_phase_exception'],
    phase_rejections=[v for k,v in f.events if k=='career_entry_phase_committed'and v.get('reason')],
    deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]))
  finally:test.doCleanups()
 after=source_snapshot();changed=[p for p in set(before)|set(after)if before.get(p)!=after.get(p)]
 regression=json.loads((ROOT/regression_path).read_bytes())
 if not regression['success']or not regression['source_stable']:raise ValueError('本轮神刀回归尚未成功')
 out=dict(schema='shendao-current-description-contract-v1',date='2026-12-03',career=8,scope=dict(roots=15,knacks=18),
  method='保留客户端门派原文；实际typed请求→已组合Entry→私有NPC/World/临时Store；32hex连接nonce、明确前向；独立条件/多人/入站/同Store回滚专项。',
  roots=[reviewed(dict(r,consumer=ROOTS[r['skill_id']][0]),prior_roots[r['skill_id']],ROOTS[r['skill_id']][1])for r in school['roots']],
  knacks=[reviewed(k,prior_knacks[k['group']],GROUP_STATUS[k['group']])for k in school['knacks']],local=dict(existing=LOCAL_RULES,
   yingji_geometry='original900cm length;LOCAL adjacent original Langzi400cm width/300cm height',
   fenghuo_scheduler='native poll chaining observed eighth tick3.2s;LOCAL250ms terminal dispatch grace only,immunity remains3s',
   team='LOCAL20m continuously near eligibility,actual connected same-party/map/instance/layer/current snapshot;not claimed native one-time aura',
   cloud_body='LOCAL250cm复用现有首跳高度；身份匹配原Air和同场景地形取证；未给神刀另设猜测高度'),
  validation=dict(typed_observations=len(observations),admitted=sum(r['accepted'].get('accepted')is True for r in observations),
   phase_exceptions=sum(len(r['phase_exceptions'])for r in observations),phase_rejections=sum(len(r['phase_rejections'])for r in observations),
   source_stable=not changed,changed_sources=changed,
   recorded_regression=regression,
   preceding_full_regression=json.loads((ROOT/'tmp/shendao_xiao_player_regression_20261203.json').read_bytes())),
  remaining=['寂寞如雪显隐与战斗自动收回的生产消费者、槽位绑定和离线回包已接入，客户端实际画面仍待验。',
   '啄君眸玩家及NPC主目标混合邻敌范围、龙首山受控起手范围已通过离线入口，客户端表现待实机验收。',
    '笑红尘七杀非玩家回满刀意与增伤50%已修复；惊羽生产、持续时间、叠层计数与30层消耗追加伤害系数仍待恢复。笑红尘玩家原输入、七杀排除条件、饮血与武曲/破军/红尘联动已经离线入口验证。描述来源已由原生悬停入口和Lua显示调用裁定为已选组主行长提示。',
   '啄君眸武曲已按长提示解除压制并保留其他负面，客户端原生Buff表现仍待核对。',
   '斩血海/踏浪斩云体已用真实typed入口与临时Store验收100/250cm及251cm无扣费拒绝；客户端动作、神鹰显示、物理到达及碰撞仍待现场验证。'],
  observations=observations,sources=[dict(path=p,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in [*FILES,'native_career_sequence_immunity.py','native_dungeon_control.py','static/skill_semantics/test_shendao_kuang_pojun.py',regression_path,original_path]],live_modified=False)
 path=ROOT/'static/skill_semantics/shendao_description_contract_20261203.json'
 path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in out['validation'].items()if k not in('recorded_regression','preceding_full_regression')},ensure_ascii=False))
 if changed or out['validation']['phase_exceptions']or out['validation']['phase_rejections']:raise ValueError('本轮冷启动审核未通过')

if __name__=='__main__':main()
