"""本安装姐妹版雪衣：完整原文、真实前置/施法观察与临时存档回归。"""
from pathlib import Path
import copy,hashlib,io,json,sys,time,traceback,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_description_forms as forms
from static.skill_semantics import test_xueyi_description_contract as fixture
from static.skill_semantics import test_career_sister_production as sister_fixture
from native_career_tick_owner import prepare,commit

ROOTS={
 11141006:'真实妹妹在场且出生35秒后召回；同Store离场、30秒休整；下一Tick给10秒攻击/15秒强化。',
 11141007:'只允许原生所属妹妹RID、100cm内；实际执手服务状态切换。成对动画参数未恢复。',
 11141026:'原五次独立输入；命中压制、妹妹在场姐姐伤害1.2倍、光5/影10；霸体改两次金刚碎、光20一次、不合击，慢轮询保持此分支。',
 11141017:'光满妹妹攻1.2倍10秒、影满姐姐双防1.2倍10秒/强化15秒；妹妹先离场攻1.2倍10秒；姐姐低于10%触发妹妹当前HP至多50%max转移+姐姐max5%、180秒限制，同Store牺牲。',
 11141018:'原三式手动输入；妹妹在场真实命中姐姐回2光，原妹妹RID合击回10影。',
 11141022:'前方三次真实抽击、定力伤害；宽度400×1.1=440cm，高差300cm，远端角点离线命中；强化未满伤害1.5倍/末段650→850cm；实际已付费1.5秒计划霸体。敌对玩家三段复用各自原命中随机结果，NPC先结算不再截断玩家后续段。',
 11141032:'真实3秒格挡、每0.5秒原数值伤害共6段；真实NPC格挡后再次施放1000cm反制/控制；按真实目标数增伤与回复光影，妹妹退场时仍可回复；新施法终止旧引导。',
 11141034:'原定力数值来源111410351；原选区长度1700cm用于地形前冲、实际1700×400×300矩形命中；失败无伤，破军真实路径多目标加成。',
 11141037:'妹妹在场，以妹妹RID真实攻击、击飞2秒，解除自身压制，回10影；原动画接近过程未验。',
 11141045:'妹妹在场，原1500cm距离；按目标已发布朝向，地形验证目标身后100cm，位置0xF在伤害前发送，成功发送回执/Store后安装妹妹位置；普通2秒压制。',
 11141047:'原伤害/击飞2秒、饮血必会心与额外100%；符合精英饮血终结恢复并刷新技能及妹妹状态/调息；基础光10需妹妹、珑铸额外光5不需妹妹。',
 11141068:'真实四点地形、原11113001实体、Store、socket sendall、回执后出生；实际600cm落地聚拢走NPC地形；召唤记录绑定本次生命周期，迟结算不丢；范围伤害对妹妹×.2。',
 11141070:'原11141071/72/73/74四段均结算范围伤害；公共双目标8次正伤、500杀意只扣一次，原包重放无重复伤害。',
 11141076:'解除压制/移动控制/浮空，定力100%、光10；原-700/-200合并900cm后撤，真实运动提交起1.7秒免伤/免控；迟地形不被旧2秒状态截断。',
}
KNACKS={
 11241008:'采用原物理tail：命中破定目标2秒真气紊乱/封轻功；真实状态与到期已验，NPC轻功动作入口缺失。',
 11241007:'采用原物理tail：NPC真实伤害×1.5，现有HP→定力公式自然提高，实际命中刷新未满；未额外重复乘定力系数。',
 11241006:'采用原物理tail：实际击杀刷新未满一次；PvP重伤入口缺失。',
 11241011:'强化未满命中单个玩家时压制2秒，单个NPC不触发。时长沿本地规则。',
 11241010:'三次未满对实际NPC均×1.5，强化叠乘至×2.25，实际报价已验。',
 11241009:'LOCAL按本段实际命中的敌对玩家数每多1人+10%、至多50%；隔离联赛三目标三段受方Store闭环，含同段部分未命中、受方写入失败重试与重放。客户端和原服系数未验。',
 11241031:'原2秒压制增至3秒；真实妹妹攻击控制入口。',
 11241030:'取消压制；以非玩家为中心，妹妹对主目标造成基础加额外伤害，附近各受额外伤害。LOCAL范围400cm、主目标×4、附近×3。',
 11241032:'取消压制；以非玩家为主目标只造成单体基础伤害。以玩家为中心的额外范围伤害仍待接入玩家施法入口。',
 11241039:'真实缚枯荣原定力报价×1.5。',
 11241038:'彼岸迟吟第三段命中非玩家令化梦调息减少4秒。化梦公共调息2秒，仅格挡非玩家，格挡普通可减免攻击免伤且不开放反制。',
 11241040:'真实地形1700cm穿透路径矩形含300cm高差边界，LOCAL每多1目标+10%至多50%；公共两目标各×1.1、失败零伤已验。',
 11241023:'实际妹妹援助命中额外回30影，与基础10影同Store。',
 11241022:'援助对实际NPC×3，即额外200%，使用妹妹RID。',
 11241024:'非受控援助调息35→25秒；化梦成功格挡后15秒内，双生施距由6米增至15米。',
 11241043:'本次妹妹真实出生/落地后600cm目标击飞2秒，聚拢和控制同Store；失败回滚已验。',
 11241042:'普通召唤妹妹在出生回执后的首击即对非玩家造成2.8倍伤害。正伤害回血、退场免休整、长鞭翼杀与同步化梦走本次实体；本地回血量为最大气血1%。玩家伤害、控制、回影限制已测规则层。',
 11241041:'普通召唤妹妹受范围伤害取50%，单体按原值；长鞭翼杀和同步化梦已测非玩家。落地命中至少2名不同敌对玩家回100影已测规则层。多人玩家命中、额外伤害、刷新调息和恢复气血待联测。',
}
LOCAL_RULES={
 'resource_mapping':'Custom0/9光、Custom1/10影；阈值100时消费100一次，原服消耗回调未恢复。',
 'stat_bonuses':'原文未给幅度的妹妹攻、姐姐防、妹妹退出后姐姐攻均20%。',
 'weiman':'沿捕获22/24/25系数，每0.5秒1击共3击；宽400、高300借原缚枯荣，宽珑铸×1.1；强化×1.5、末段+200cm。',
 'jingang':'两次原11141027数值/原11142012动作，不授予隐藏技能权限；一次20光，无合击。',
 'controls':'未给时长的五连/未满/援助/涣雪/召唤武曲控制统一2秒，逆骨普通2秒/武曲3秒沿原文。',
 'guard':'3秒、每0.5秒6段；每多1目标伤害+10%至多50%，每目标5光5影至多25。',
 'dash':'原选区长度1700cm用于原地形前冲；多目标加成每多1人10%至多50%。',
 'inverse':'目标身后100cm；七杀以非玩家为中心的圆半径400cm，主目标总计4份，附近各3份。',
 'summon':'出生NPC伤害七杀×2；落地600cm/四点地形；妹妹范围受伤×.2；原SisterCfg1000采用1000/1000继承。',
 'cleanse':'原两段后撤合并900cm，原时长1.2+.5=1.7秒从实际Store提交运动计时；非客户端物理到达证明。',
}
MODULES=sorted('static.skill_semantics.'+p.stem for pattern in('test_xueyi*.py','test_career_sister*.py')for p in Path(__file__).parent.glob(pattern))
MODULES+=['static.skill_semantics.test_career_described_motion','static.skill_semantics.test_career_motion_bridge','static.skill_semantics.test_original_manual_groups']
MODULES+=['static.skill_semantics.test_player_combat_xueyi_area','static.skill_semantics.test_player_combat_xueyi_session']


def snapshot():
 out=forms.source_snapshot()
 for p in [Path(__file__),*(ROOT/(n.replace('.','/')+'.py')for n in MODULES)]:out[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 return out


def observation(spec):
 test=fixture.XueyiDescriptionTests();row=dict(spec);root=spec['root'];group=spec['group']
 try:
  f,e,r=test.ready(()if group is None else(group,),summoned=root in(11141006,11141007,11141037,11141045))
  if root==11141006:f.clock.advance(35)
  if root==11141070:
   draft=copy.deepcopy(f.store.state);draft.powers[4]=(1000,1000);f.store._commit(draft);f.effect.powers[4]=(1000,1000)
  row['preparation']=dict(actual_sister_present=root in(11141006,11141007,11141037,11141045),recall_wait_seconds=35 if root==11141006 else 0)
  start=len(f.events);hp=f.r.boss['hp'][0];before=copy.deepcopy(f.store.state)
  if root==11141068:
   sister_fixture.ProductionTests.route(test,f,e,root,8700)
   job=e._career_sister_requests[(root,8700)]['job']
   f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
   packets=f.r.accepted(e.poll());spawn=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x58d)
   r.send_owned_response(r.connection,spawn);commit(prepare(e));f.clock.advance(1)
   bx,by,bz,layer=f.r.boss['wire'];f.r.boss['wire']=(bx,by,500,layer)
   pending=prepare(e)
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
   commit(prepare(e)if pending is None else pending)
   row['actual_sister_present_after_delivery']=r.service.augment(dict(scope=e.scope))['sister']['exists']
  elif root==11141007:sister_fixture.ProductionTests.route(test,f,e,root,8700,target=r.service.ledger()['entity']['actor'])
  else:forms.route(f,root,8700)
  row['accepted']=copy.deepcopy(e.last_result)
  if e.pending:row['stages']=[s['skill']for s in e.pending['plan']['stages']]
  forms.pump(f,10);events=f.events[start:]
  row.update(hp_loss=hp-f.r.boss['hp'][0],durable_change=f.store.state!=before,
   primary_hits=[v for k,v in events if k=='dungeon_player_hit'],
   phase_exceptions=[dict(event=k,**v)for k,v in events if k=='career_description_phase_exception'],
   rejections=[dict(event=k,**v)for k,v in events if 'reject'in k],
   unexecuted=[a for k,v in events if k.endswith('_committed')for a in v.get('unexecuted',())])
 except Exception as exc:row.update(error=type(exc).__name__+': '+str(exc),traceback=traceback.format_exc())
 finally:test.doCleanups()
 return row


def main():
 before=snapshot();fixture.XueyiDescriptionTests.setUpClass()
 observations=[observation(s)for s in forms.cases([11])]
 print('真实前置入口',len(observations),'异常',sum('error'in r for r in observations),flush=True)
 cases={}
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(unittest.defaultTestLoader.loadTestsFromName(name))
 output=io.StringIO();start=time.monotonic();result=unittest.TextTestRunner(stream=output,verbosity=1).run(unittest.TestSuite(cases.values()))
 elapsed=time.monotonic()-start;after=snapshot();changed={p:dict(before=before.get(p),after=after.get(p))for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 career=next(c for c in json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())['careers']if c['career']==11)
 assert set(ROOTS)=={r['skill_id']for r in career['roots']};assert set(KNACKS)=={r['group']for r in career['knacks']}
 from native_career_knack_text import rows
 corrected={r['group']:r for r in rows()if r['career']==11}
 knacks=[]
 for old in career['knacks']:
  row=dict(old,actual=KNACKS[old['group']],audit_state='offline_audited_with_boundaries')
  if row['group']in corrected:
   source=corrected[row['group']];row.update(previous_malformed_description=old['description'],description=source['text'],original_tail_sha256=source['canonical_tail_sha256'],text_source='original_knack_text_contracts.json')
  knacks.append(row)
 entry_ok=all(not r.get('error')and r['accepted']['accepted']and not r['phase_exceptions']and not r['rejections']for r in observations)
 report=dict(schema='xueyi-sisters-current-description-contract-v1',date='2026-11-23',career=11,
  roots=[dict(r,actual=ROOTS[r['skill_id']],audit_state='offline_audited_with_boundaries')for r in career['roots']],knacks=knacks,
  local_rules=LOCAL_RULES,observations=observations,
  validation=dict(tests=result.testsRun,seconds=round(elapsed,3),passed=result.wasSuccessful(),entries_passed=entry_ok,
   entries=len(observations),unique_test_ids=list(cases),output=output.getvalue(),source_stable=not changed),
  source_before=before,source_after=after,source_changes=changed,
  remaining=['客户端按键、低空/成对动画、显示和实际物理到达尚未验收；发送回执不是客户端物理ACK。',
   '敌方NPC控制副作用生产通路、NPC轻功与敌对玩家施法/轻功尚缺；免控、封轻功、召唤破军以及重伤刷新仍有生产入口缺口。未满破军已通过隔离联赛真人结算，不代表客户端验收。',
   '馥郁重生文字的僵滞/萃毒未找到实际生产状态映射；牺牲移除整名妹妹已验，特定状态移除不能单独声明完成。'],
  real_character_modified=False,client_started=False,release_freeze_updated=False,goal_complete=False)
 Path(__file__).with_name('xueyi_description_contract_20261108.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not(result.wasSuccessful()and entry_ok):raise SystemExit(1)

if __name__=='__main__':main()
