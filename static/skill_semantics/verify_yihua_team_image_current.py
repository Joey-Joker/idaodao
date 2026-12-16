"""移花真实队友镜像交付与共享队伍/实体路径的当前源码回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot
if '--sister-final'in sys.argv:sys.argv.append('--own-final')
if '--own-final'in sys.argv:sys.argv.append('--auto-final')

MODULES=['static.skill_semantics.'+name for name in(
 'test_career_image_team','test_career_image_owner','test_career_image_damage',
 'test_career_image_profile','test_career_image_subject_rebind','test_career_team_effects',
 'test_tianxiang_team_source','test_shenwei_fusion_team','test_shendao_team_source','test_shaolin_team_source',
 'test_conglong_team_source','test_yihua_fusion_contract','test_wanxiang_fusion_contract')]
MODULES+=['static.dungeons.test_raid_team','static.test_career_session_integration']
if '--damage'in sys.argv or '--final'in sys.argv:
 MODULES+=['static.skill_semantics.'+name for name in(
  'test_career_image_remote','test_career_target_registry','test_career_action_owner','test_career_cast_bridge',
  'test_career_sequence','test_career_tick_owner','test_career_mechanic_dispatch','test_career_owner_facts',
  'test_career_incoming','test_career_incoming_runtime','test_career_area_owner','test_career_description_selection',
  'test_career_current_conditional_closure','test_career_missing_damage','test_skill_event_modifiers',
  'test_entry_precast_semantics','test_normal_event_bridge','test_zhenwu_fusion_contract','test_taibai_fusion_contract',
  'test_shenwei_fusion_contract','test_gaibang_fusion_contract','test_tangmen_fusion_contract','test_wudu_fusion_contract',
  'test_shaolin_fusion_contract','test_tianxiang_fusion_contract','test_shendao_fusion_contract','test_conglong_fusion_contract',
  'test_xueyi_fusion_contract','test_changsheng_fusion_contract','test_changsheng_fusion_puppet')]
 MODULES+=['static.combat.test_entry_world','static.dungeons.test_dungeon_runtime','static.world_mobs.test_world_mob_runtime']
 MODULES+=['static.combat.test_roll_completion_repair','static.combat.test_entry_reset_flow_revision']
if '--area-final'in sys.argv or '--auto-final'in sys.argv:sys.argv.append('--final')
if '--final'in sys.argv:
 MODULES=['static.skill_semantics.'+name for name in(
  'test_career_image_remote','test_career_image_team','test_career_target_registry','test_career_area_owner',
  'test_career_bound_selectors','test_career_selection_lifetime','test_career_owner_facts','test_career_description_selection')]
 MODULES+=['static.skill_semantics.'+name for name in(
  'test_career_image_periodic','test_career_periodic_owner','test_career_team_effects',
  'test_career_action_owner','test_career_action_bianfu_precompose','test_career_tick_owner','test_career_cast_bridge',
  'test_career_drinking_owner','test_shenwei_description_contract','test_wudu_description_contract',
  'test_gaibang_description_contract','test_gaibang_drunk_source_boundary','test_yihua_dayin_owner')]
 MODULES+=['static.skill_semantics.test_career_image_area','static.skill_semantics.test_career_sequence',
  'static.skill_semantics.test_yihua_fusion_contract','static.skill_semantics.test_shenwei_fusion_contract',
  'static.skill_semantics.test_changsheng_fusion_puppet']
 MODULES+=['static.dungeons.test_raid_team']
if '--area-final'in sys.argv:
 MODULES=['static.skill_semantics.'+name for name in(
  'test_career_image_area','test_career_image_remote','test_career_image_periodic',
  'test_career_action_owner','test_career_action_bianfu_precompose','test_career_additional_owner',
  'test_career_periodic_owner','test_gaibang_description_contract','test_shenwei_description_contract',
  'test_wudu_description_contract','test_career_tick_owner')]
if '--auto-final'in sys.argv:
 MODULES+=['static.skill_semantics.'+name for name in(
  'test_career_image_auto_area','test_career_additional_owner','test_career_lifecycle',
  'test_taibai_fusion_contract','test_zhenwu_fusion_contract','test_gaibang_fusion_contract',
  'test_tianxiang_fusion_contract','test_tangmen_fusion_contract','test_xueyi_fusion_contract',
  'test_conglong_fusion_contract','test_wanxiang_fusion_contract')]
 MODULES+=['static.combat.test_entry_world','static.dungeons.test_dungeon_runtime',
  'static.world_mobs.test_world_mob_runtime','static.combat.test_roll_completion_repair',
  'static.combat.test_entry_reset_flow_revision','static.test_career_session_integration']
if '--own-final'in sys.argv:
 MODULES+=['static.skill_semantics.'+name for name in(
  'test_career_image_self_area','test_career_image_owner','test_career_image_damage',
  'test_career_image_subject_rebind','test_career_image_profile','test_yihua_description_contract')]
 MODULES+=['static.combat.test_native_dungeon_packets']
if '--sister-final'in sys.argv:
 MODULES+=['static.skill_semantics.'+p.stem for pattern in('test_career_sister*.py','test_xueyi*.py')for p in sorted(HERE.glob(pattern))]
 MODULES=list(dict.fromkeys(MODULES))


def snapshot():
 result=source_snapshot()
 for p in [*ROOT.glob('*.py'),*HERE.glob('*.py'),*(ROOT/(m.replace('.','/')+'.py')for m in MODULES)]:
  result[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 return result


def main():
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for case in suite:
   if isinstance(case,unittest.TestSuite):collect(case)
   else:cases[case.id()]=case
 for name in MODULES:collect(loader.loadTestsFromName(name))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 before=snapshot();saves={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 output=io.StringIO();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 class Result(unittest.TextTestResult):
  def stopTest(self,test):
   super().stopTest(test)
   if self.testsRun%50==0:print('完成',self.testsRun,'/',len(cases),'失败',len(self.failures),'错误',len(self.errors),flush=True)
  def addFailure(self,test,err):super().addFailure(test,err);print('FAIL',test.id(),flush=True)
  def addError(self,test,err):super().addError(test,err);print('ERROR',test.id(),flush=True)
 print('模块',len(MODULES),'不同测试',len(cases),flush=True)
 result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=Result).run(unittest.TestSuite(cases.values()))
 after=snapshot();same_saves=saves=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 report=dict(schema='yihua-team-image-delivery-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=MODULES,tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=s)for t,s in result.failures],errors=[dict(test=t.id(),traceback=s)for t,s in result.errors],
  skipped=[dict(test=t.id(),reason=s)for t,s in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,
  implemented=['真实原20013001及融合20013011已提交/已送达镜像通过原队伍快照发布，保留本体来源连接/场景/对象代次',
   '原RaidTeam.poll→Coordinator/ReplaySession发送链，把原DA3/type9和实际HP包交付同队接收方原socket；未送成功不标已交付',
   '同地图/实例/层、50米、1秒新鲜度为LOCAL；离队、死亡、过期、范围外、替换本体或分离时原raw0清除',
   '源方原真实攻击结算后刷新队友镜像HP，不改队友本地同编号NPC；重复/旧scene/旧会话包不再发送'],
  remaining=['队友真实攻击镜像尚未接入源方本体所属Store和伤害回执，这个报告仅证明实体交付，不增加已完成融合计数',
   '原579其他玩家主体尚未接普通World/Dungeon；原DA3实体的客户端创建/模型/选中表现仍待实际操作验证',
   '真正敌对玩家生产者、NPC原控制来源和完整客户端验收仍是总目标的开放项'],
  client_validated=False,goal_complete=False)
 path=HERE/'yihua_team_image_current_regression_20261108.json'
 if '--damage'in sys.argv or '--final'in sys.argv:
  path=HERE/'yihua_team_damage_current_regression_20261108.json'
  report.update(schema='yihua-team-image-primary-transfer-current-regression-v1',
   implemented=report['implemented']+[
    '真实队友原172选择已交付独立镜像，携带源连接/场景/代次及当前HP防御；不向队友本地NPC图塞替身',
    '原已付款/已签发DEFAULT及当前源NPC数值计算，攻击方Store后发布请求；源方原Tick/ActionOwner同Store扣本体HP及死亡奖励；回执后原攻击方命中收益消费一次',
    '双方Store失败/重试、源HP先变化后按原随机结果重新报价且不再收费用、真实击杀/死亡、离队、期限、原飞燕多段、原饮血及十四门派各一主伤害入口已验',
    '实际两个不同socket线程检查，各自仅调用本人的Store；公共本体HP图及原刷新拥有者保留，队友本地NPC不变',
    '最终命中反馈沿原accepted→Coordinator→ReplaySession真实发送一次，旧代/重复包不进入普通再次结算',
    '已成功源Store的回执定向原连接队列；之后离队/解散/源断开不丢命中，接收方Store成功才消费；未安装或失败源Store不能发布回执',
    '新技能/通用翻滚成功付款撤销未提交伤害，失败保留；源方已提交命中则先兑现收益再换代，两socket事务共用Registry锁避免取消与扣血竞态',
    '已选镜像仍通过原职业形状选择器；背后/范围外不命中，原控制只在镜像隔离，场景/配置变化撤销过期来源'],
   remaining=[
    '本轮闭合实际选中镜像的普通原主伤害段及其命中收益；大范围同时命中镜像与其他敌人、独立持续/召唤物攻击、位移和控制附效的远端语义仍需逐技能补齐，不能据十四门派各一入口冒称全技能完成',
    '当前普通主段等待回执后进入下一段；独立飞行弹体发射后中断的原命中时点仍待逐类接入；回执5秒边界和仅HP共受为LOCAL，不冒称原服实现',
    '原579其他玩家主体尚未接普通World/Dungeon；原DA3实体客户端创建/模型/选中/动画/物理到达未验',
    '真正敌对玩家生产者、NPC原控制来源仍是总目标的开放项；移花融合仍保持partial，21/7计数不增加'])
 if '--final'in sys.argv:
  prior=HERE/'yihua_team_damage_before_whiff_fix_20261108.json';previous=json.loads(prior.read_bytes())
  failed='static.skill_semantics.test_career_target_registry.CareerTargetRegistryTests.test_service_registry_change_and_unsealed_registry_rejected'
  if(previous['tests']!=868 or previous['failures']or len(previous['errors'])!=1 or previous['errors'][0]['test']!=failed
    or not previous['source_stable']or not previous['real_character_unchanged']or previous['skipped']):raise ValueError('前868项实际回归证据不匹配')
  report['prior_affected_regression']=dict(path=prior.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
   tests=868,successful=False,passed=867,failed_test=failed,seconds=previous['seconds'])
  report['implemented'].append('修复within先读remote_geometry再验证registry导致非法对象AttributeError；空挥按原空目标分支处理，禁止进入目标before_damage回调；本次只重验受影响路径，非再次868项全量')
  report['implemented'].extend([
   '神威15305300会心流血在真实远端命中ACK后安装周期来源，五毒19001200黑雾七杀只结算命中本身；不再错误从攻击方Store寻找本体HP',
   '原周期Tick/ActionOwner提交独立请求，源本体所属Tick/Store实际扣血并给定向回执；原来源amount/间隔/次数保留，不再防御/暴击/耗RNG或触发新命中；与普通主伤害请求不互相覆盖',
   '公共和私有伤害、真实周期致死原奖励/刷新、双方Store失败、已提交回执离队消费、源HP变化固定伤害重算、到期/换代撤销、稀疏Tick一次及无伪来源已验证',
   '公共当前cast上下文过滤器只放行原周期cap真实匹配的已防御请求；原目标本体和攻击方本地NPC严格分开',
   '同一源Tick的大音先致死时，未实际执行的远端流血返回拒绝回执，不能误报成功伤害或重复奖励'])
  report['remaining'][0]='普通主段及已实现原历史周期Source已接远端本体；范围同时命中镜像与其他敌人、召唤物/独立引导伤害、位移及控制附效仍待逐技能补齐。丐帮怒扫燃烧的真实敌方醉酒来源仍缺，不用己方醉酒或裸状态代替。'
  report['periodic_sources']=dict(shenwei_critical_bleed=True,wudu_black_bleed=False,gaibang_target_drunk_producer=False,
   baseline_fraction=.1,original_interval_seconds=1,second_defense_crit_rng=False,full_client_verified=False)
  report['implemented'].extend([
   '选中已送达队友镜像时，原Area选择器同时列出实际本地敌人；同一次攻击方Store提交本地HP/死亡/原命中收益与远端已防御伤害请求，不向本地NPC图塞远端对象',
   '统一原RNG实际命中人数收敛计算，漱玉双目标不套单体双倍/玉灵只一次，真实一闪避按单命中2倍，黑雾七杀单体与多体均不触发流血；神威两目标会心各保留本地/远端周期所有者',
   '公共多NPC与原刷新、私有双方各致死唯一奖励、初始Store/源Store/ACK失败重试、源HP后续变化固定伤害/不重放本地、本体先被大音杀死后的拒绝ACK、镜像在范围外但本地在范围内均已验证',
   '混合事件人数按原伤害时刻实际目标和随机结果固定为明确LOCAL；源方按原对象代次消费已计算伤害，扣血受当前HP上限约束，不重复暴击防御随机'])
  report['remaining'][0]='已选单个队友镜像与本地范围敌人的普通主段混合事件已接；未选中镜像时AOE自动扫到多个远端镜像、独立召唤物/引导/追加攻击及位移控制附效仍待接。丐帮怒扫缺真实敌方醉酒来源。命中人数按原伤害事件固定为LOCAL，不能据此冒称原服多连接事务时序已恢复。'
 if '--area-final'in sys.argv or '--auto-final'in sys.argv:
  prior=HERE/'yihua_mixed_area_before_dingli_fix_20261108.json';old=json.loads(prior.read_bytes())
  if not all(old[k]for k in('successful','source_stable','real_character_unchanged'))or old['skipped']:raise ValueError('前552项混合范围回归未通过')
  report['prior_mixed_area_regression']=dict(path=prior.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
   tests=old['tests'],seconds=old['seconds'])
  report['implemented'].append('满技劈山真实主段后附加打击原定力报价仍从旧10000开始且最终值丢失附加损失；现私有派生打击沿本次主段实际剩余定力继续，混合范围安装使用最终派生定力；前552项与本次补修回归分别记录')
 if '--auto-final'in sys.argv:
  report['implemented'].extend([
   '真实普通172的原目标/空目标不改写；preflight只记录当时已实际交付镜像的连接/实体代次，原Area在原本地集合外枚举有效镜像，原范围/前后/层级与单体规则保留',
   '一个原DEFAULT可生成多个真实远端所有者的有界独立请求，原命中人数/RNG共用；本地HP与请求同Store，镜像各自原Store扣血，回执倒序兑现且同段资源只一次',
   '任一成功回执可先处理；新技能先兑现全部已提交回执再撤销未提交请求，避免第二个已提交命中被第一个等待请求阻塞或取消；原发送链多个命中反馈各只发送一次',
   '无本地目标/未选择目标/已选镜像同时扫另一个镜像、各自源断期、已选源先死、未交付及施法后才出现镜像排除、源HP代次提交前变化拒绝均已测试'])
  report['remaining'][0]='普通原Entry范围段已能自动命中施法时已实际交付的多个队友镜像，与本地目标共用真实人数/RNG；自身拥有幻象的自动扫中、独立召唤物/引导/追加攻击及位移控制附效仍待逐类审计。丐帮怒扫仍缺真实敌方醉酒来源。原579其他玩家主体、真实敌对玩家和客户端表现未验。'
 if '--own-final'in sys.argv:
  report['implemented'].extend([
   '真实自身jieyu已交付/已锁生命周期为独立OwnedTarget，普通原Area自动包含本体＋自身幻象；原费用/随机数共用，原形状范围和原始C2S不改写，单体原别名路径保持',
   '明确LOCAL先NPC后自身镜像：镜像沿本体当前剩余HP/防御报价，定力及控制不反射；本体和镜像同Store共享HP，先致死不再攻击尸体，反射致死原死亡奖励一次',
   '普通/融合七杀头目10%倍率、漱玉两命中无单体双倍/玉灵一次、一真实闪避重算2倍且原随机流一次、自己的和队友镜像共同命中均通过',
   '原NPC反馈codec逐行验证后重组独立本体与镜像目标槽和索引，未放宽普通codec类型guard；原x64解码器实际完整解码双目标/HP事件；公共共享本体只安装一次原死亡/刷新',
   '公共/私有共享HP、原image namespace与subject rebind、存档失败回滚、期满/本体替换拒绝、施法后送达排除、原单体显式镜像8项兼容及原多队友/周期路径保持'])
  report['remaining'][0]='自身与多个队友已交付镜像的普通Entry范围伤害已接；独立召唤物/引导/追加攻击、位移和控制附效仍需逐类处理，丐帮怒扫缺真实敌方醉酒来源。原579其他玩家主体、真实敌对玩家HP/控制/资源以及客户端表现未验；自身共享HP先NPC后镜像是明确LOCAL规则。'
 if '--sister-final'in sys.argv:
  report['implemented'].extend([
   '雪衣已付款11141037/11141045对真实已交付队友镜像绑定独立Strike：实际SisterOwner实体/HP/位置/父DEFAULT与原镜像本体HP防御共同封印；计算器保持真实NPC妹妹caster与原NPC→NPC限制',
   '原双生10影、武曲额外20影、逆骨七杀4倍/破军主2倍及范围、双翼七杀2.8与实际妹妹1%回血沿原命中消费者，源本体原Store确认后才兑现，不打攻击方本地同编号NPC',
   '逆骨四点地形成功才发布伤害请求，原F位置包实际发送确认后更新妹妹坐标；同原阶段混合本地/多个远端只提交一次blink；反向回执不重复移动/影资源，F优先原攻击反馈',
   '源方已提交HP后妹妹被实际NPC杀死仍凭原ACK兑现10影，不复活或给死亡妹妹回血/瞬移；源HP提交前妹妹死亡停止发布攻击；来源dict/篡改cap/普通NPC同类型直接quote拒绝',
   '实际私有与公共HP、原Coordinator/ReplaySession发送NPC caster一次、双方Store失败、ACK重试、原唯一致死奖励、范围外空挥、地形失败/朝向缺失不造落点均通过'])
  report['remaining'][0]='妹妹双生之绊/逆骨尘的远端镜像主指令已接；普通共击/自主妹妹技能、唐门独立傀儡引导与其他追加攻击仍需审计。镜像不反射本体控制，镜像自身原生击飞/压制及原瞬移动画尚未验。逆骨镜像朝向沿真实本体已发布朝向为LOCAL，原37/45妹妹AI系数映射仍用已授权原普攻系数。真实敌对玩家/轻功/人数、丐帮敌方醉酒、原579主体与客户端表现未完成。'
 if '--output'in sys.argv:path=Path(sys.argv[sys.argv.index('--output')+1])
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(output.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(output.getvalue()[-18000:])
 if not(result.wasSuccessful()and before==after and same_saves and not result.skipped):raise SystemExit(1)


if __name__=='__main__':main()
