"""正常原范围技能同时命中本地NPC与真实已交付队友镜像。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as remote
import native_career_image_transfer as transfer
import native_career_tick_owner as ticks


class MixedAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.RemoteImageTests.setUpClass();cls.profiles=remote.RemoteImageTests.profiles
 peer=remote.RemoteImageTests.peer
 ready=remote.RemoteImageTests.ready
 activate=remote.RemoteImageTests.activate
 packets=remote.RemoteImageTests.packets
 deliver=remote.RemoteImageTests.deliver
 raw=remote.RemoteImageTests.raw
 start_cast=remote.RemoteImageTests.start_cast
 pending_hit=remote.RemoteImageTests.pending_hit
 receive_hit=remote.RemoteImageTests.receive_hit
 def test_huifeng_original_area_deals_local_and_remote_damage_once(self):
  self.ready();self.deliver();f,w,e=self.target;sw=self.source[1]
  local=w.boss['hp'][0];distant=sw.boss['hp'][0];pending=self.pending_hit(16108001,900)
  self.assertLess(w.boss['hp'][0],local);self.assertEqual(sw.boss['hp'][0],distant)
  event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertEqual(event['local_targets'],[w.boss['actor']]);self.assertEqual(event['hit_count'],2)
  after=w.boss['hp'];self.receive_hit();w.accepted(f.skills.poll_replies())
  self.assertEqual(sw.boss['hp'][0],distant-pending.result['damage']);self.assertEqual(w.boss['hp'],after)
  w.accepted([pending.raw]);self.assertEqual(w.boss['hp'],after)
 def test_initial_area_store_failure_changes_neither_local_hp_nor_remote_request(self):
  self.ready();self.deliver();f,w,e=self.target;raw=self.raw(16108001,901)
  w.preflight(0x172,raw);out=f.skills.handle_request(0x172,raw);w.accepted(out or[])
  due=[]
  for _ in range(20):
   f.clock.advance(.05);self.source[0].clock.advance(.05);self.now+=.05
   due=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('kind')=='default'for p in due):break
   w.accepted(due)
  self.assertTrue(due);before=copy.deepcopy((e.state,w.store.state,w.boss,w.rng.getstate()))
  with patch.object(w.store,'_commit',side_effect=OSError('mixed local area Store')):w.accepted(due)
  self.assertEqual((e.state,w.store.state,w.boss,w.rng.getstate()),before)
  self.assertFalse(transfer.blocked(e));self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
  f.clock.advance(.31);self.source[0].clock.advance(.31);self.now+=.31
  self.source[1].c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(due)
  self.assertTrue(transfer.blocked(e));self.assertLess(w.boss['hp'][0],700000)
 def test_shuyu_mixed_count_uses_no_single_target_double_and_resource_once(self):
  import native_career_phase_bridge as bridge
  self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target;f.effect.powers[9]=(0,100);seen=[];original=bridge.bind_math
  def capture(*args,**kwargs):
   value=original(*args,**kwargs);seen.append(value.damage_factor);return value
  with patch.object(bridge,'bind_math',capture):pending=self.pending_hit(20007001,902)
  event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertEqual(event['hit_count'],2);self.assertEqual(f.effect.powers[9][0],30)
  self.assertEqual(set(seen),{1.})
  self.assertNotEqual(w.boss['hp'][0],700000);self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[9][0],30)
 def test_shuyu_mixed_count_includes_confirmed_local_hit_with_zero_hp_damage(self):
  from dataclasses import replace
  import native_career_phase_bridge as bridge
  self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target;f.effect.powers[9]=(0,100)
  original=bridge.quote_player;local=[]
  def zero_local_damage(p,owner,skill,caster,target,**kwargs):
   if target.actor_id==w.boss['actor']:
    target=replace(target,hp_damage_multiplier=0.)
   result=original(p,owner,skill,caster,target,**kwargs)
   if target.actor_id==w.boss['actor']:local.append(result)
   return result
  with patch.object(bridge,'quote_player',side_effect=zero_local_damage):pending=self.pending_hit(20007001,926)
  event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertTrue(local);self.assertTrue(any(hit['hit']for hit in local[-1]['hits']));self.assertEqual(local[-1]['damage'],0)
  self.assertEqual(event['hit_count'],2);self.assertEqual(pending.offer['area_facts']['target_count'],2)
  self.assertEqual(f.effect.powers[9][0],30);self.assertEqual(w.boss['hp'],local[-1]['expected_hp'])
  self.receive_hit();f.skills.poll_replies();self.assertEqual(f.effect.powers[9][0],30)
 def test_receiver_and_final_ack_store_failures_never_repeat_local_damage(self):
  self.ready();self.deliver();p=self.pending_hit(16108001,903);f,w,e=self.target;sf,sw,se=self.source
  hp=w.boss['hp'];rng=w.rng.getstate();ticks.bind(sw,se);w.c.team.refresh_effects();receiver=ticks.prepare(se)
  with patch.object(sw.store,'_commit',side_effect=OSError('mixed remote HP Store')):
   with self.assertRaises(OSError):ticks.commit(receiver)
  self.assertEqual(w.boss['hp'],hp);self.assertEqual(sw.boss['hp'][0],700000);self.assertEqual(w.rng.getstate(),rng)
  ticks.commit(receiver);sw.c.team.refresh_effects();source_hp=sw.boss['hp']
  with patch.object(w.store,'_commit',side_effect=OSError('mixed final ACK Store')):f.skills.poll_replies()
  self.assertTrue(transfer.blocked(e));self.assertEqual(w.boss['hp'],hp);self.assertEqual(sw.boss['hp'],source_hp)
  f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(w.rng.getstate(),rng);self.assertEqual(w.boss['hp'],hp)
 def test_source_hp_changes_after_impact_keep_original_damage_without_replaying_locals(self):
  from static.skill_semantics.test_career_image_damage import ImageDamageTests
  from static.dungeons.test_dungeon_runtime import request
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  self.ready();self.deliver();p=self.pending_hit(16108001,904);f,w,e=self.target;sf,sw,se=self.source
  hp=w.boss['hp'];rng=w.rng.getstate();TeamEffectTests.advance(self,1.01)
  # 该次源方攻击会先伤本体；随后原source Tick按本次固定伤害消费已提交范围请求。
  ImageDamageTests.run_hit(self,sf,se,self.owner,request(20002001,906,p.offer['image']))
  sw.c.team.refresh_effects();ack=transfer._ack(p)
  if ack is None:self.receive_hit();ack=transfer._ack(p)
  self.assertTrue(ack['accepted']);self.assertEqual(ack['plan']['damage'],p.result['damage'])
  f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)
 def test_local_lethal_and_remote_lethal_each_have_their_own_single_reward(self):
  self.ready(active=False);sf,sw,se=self.source;f,w,e=self.target
  for owner in(sw,w):
   draft=copy.deepcopy(owner.store.state);draft.travel['instance']['hp'][str(owner.boss['actor'])]=[1,owner.boss['hp'][1]]
   owner._commit(draft);owner.boss['hp']=(1,owner.boss['hp'][1])
  self.activate();self.deliver();calls=[[],[]]
  w.reward_provider=lambda *a:calls[0].append(a[:2])or[];sw.reward_provider=lambda *a:calls[1].append(a[:2])or[]
  p=self.pending_hit(16108001,905);self.assertEqual(w.boss['hp'][0],0);self.assertEqual(len(calls[0]),1)
  self.receive_hit();f.skills.poll_replies();self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls[1]),1)
  self.assertFalse(transfer.blocked(e));w.accepted([p.raw]);self.assertEqual([len(c)for c in calls],[1,1])
 def test_one_actual_miss_reconciles_single_hit_multiplier_and_resources(self):
  import native_career_phase_bridge as bridge
  for misses in('local','remote'):
   with self.subTest(misses=misses):
    self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target
    owner=w if misses=='local'else self.source[1]
    owner.boss['row']=copy.deepcopy(owner.boss['row']);owner.boss['row']['original_definition']['attributes']['nLevel']=1000
    self.source[1].c.team.refresh_effects();f.effect.powers[9]=(0,100);w.rng.seed(0)
    seen=[];original=bridge.bind_math
    def capture(*args,**kwargs):
     value=original(*args,**kwargs);seen.append(value.damage_factor);return value
    with patch.object(bridge,'bind_math',capture):p=self.pending_hit(20007001,914)
    event=next(v for k,v in f.events if k=='remote_image_area_committed');self.assertEqual(event['hit_count'],1)
    self.assertEqual(seen[-2:],[2.,2.]);self.assertEqual(event['local_damage'][0]==0,misses=='local')
    self.assertEqual(p.result['damage']==0,misses=='remote');self.assertEqual(f.effect.powers[9][0],0 if misses=='local'else 30)
    self.receive_hit();f.skills.poll_replies();self.assertEqual(f.effect.powers[9][0],30);self.doCleanups()
 def test_mirror_outside_but_local_inside_still_receives_original_area_damage(self):
  self.ready();self.deliver();f,w,e=self.target;x,y,z,l=self.owner.augment(self.context)['image']['position']
  f.f.terrain.point=(x+300,y,z,l);w.boss['physical']=(x+400,y,z,l);w.c.team.refresh_effects()
  raw=self.raw(16108001,915);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(20):f.clock.advance(.05);w.accepted(f.skills.poll_replies())
  self.assertLess(w.boss['hp'][0],700000);self.assertEqual(self.source[1].boss['hp'][0],700000)
  self.assertFalse(transfer.blocked(e));event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertEqual(event['hit_count'],1);self.assertFalse(event['remote_requested'])
 def test_source_dayin_kill_rejects_remote_part_without_replaying_local_area(self):
  from static.skill_semantics.test_career_image_owner import ImageOwnerTests
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  import native_career_image_runtime as images
  self.ready();self.deliver();sf,sw,se=self.source;f,w,e=self.target;TeamEffectTests.advance(self,1.01)
  p,_,_=ImageOwnerTests.route(self,sf,se,self.owner,20003001,916);ImageOwnerTests.answer(self,sf,p)
  out=ImageOwnerTests.settle(self,sf,se,images.next_prepare(sw,se));packet=out['packets'][0]
  self.owner.send_packet(sw.c.connection,packet);self.sockets[se.actor][1].recv(8192)
  ImageOwnerTests.settle(self,sf,se,images.next_prepare(sw,se));TeamEffectTests.advance(self,1.01)
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  pending=self.pending_hit(16108001,917);local_hp=w.boss['hp'];w.c.team.refresh_effects()
  tick=DayinProductionTests.pulse(self,sf,sw,se);ticks.commit(tick);sw.c.team.refresh_effects()
  self.assertFalse(transfer._ack(pending)['accepted']);self.assertEqual(f.skills.poll_replies(),[])
  self.assertTrue(pending.phase['done']);self.assertFalse(transfer.blocked(e));w.accepted([pending.raw])
  self.assertEqual(w.boss['hp'],local_hp)
 def test_mixed_wudu_black_does_not_grant_single_target_periodic_sources(self):
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  import native_career_image_periodic as periodic
  self.attacker_career=5;self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
  p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[19001200],deco_ids=expand_groups([19001200]));p=enhance_profile(p)
  w.c.profile=p;f.skills.update_profile(p);w.rng.seed(3)
  pending=self.pending_hit(17105001,918);self.receive_hit();f.skills.poll_replies()
  records=e.state['status'].get('career_periodic_sources')
  # 黑雾七杀的本地与远端目标均只结算本次命中。
  self.assertFalse(records);self.assertFalse(e.state['career_semantics']['5']['counters'].get('bleeds'))
  self.assertEqual(pending.offer['area_facts']['target_count'],2)
 def test_mixed_shenwei_critical_hits_keep_local_and_remote_bleed_owners(self):
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  import native_career_image_periodic as periodic
  self.attacker_career=2;self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
  profile=copy.deepcopy(e.profile);profile.update(_knack_deco_groups=[15304300],deco_ids=expand_groups([15304300]))
  profile['fight'][39]=1000;profile=enhance_profile(profile);w.c.profile=profile;f.skills.update_profile(profile);w.rng.seed(3)
  pending=self.pending_hit(15304001,919);self.receive_hit();f.skills.poll_replies()
  sources=e.state['status']['career_periodic_sources'];self.assertEqual(len(sources),2)
  local_source=next(r for r in sources.values()if r['target']==w.boss['actor'])
  remote_source=next(r for r in sources.values()if r['target']==pending.offer['image'])
  localhp=w.boss['hp'][0];sourcehp=sw.boss['hp'][0];TeamEffectTests.advance(self,1.01)
  ticks.bind(w,e);ticks.commit(ticks.prepare(e));w.c.team.refresh_effects()
  self.assertEqual(w.boss['hp'][0],localhp-local_source['amount']);self.assertEqual(sw.boss['hp'][0],sourcehp)
  self.assertEqual(len(e.state['status'][periodic.KEY]),1);ticks.bind(sw,se);ticks.commit(ticks.prepare(se))
  self.assertEqual(sw.boss['hp'][0],sourcehp-remote_source['amount'])
 def test_mixed_receiver_honors_current_hp_floor_and_ack_without_replaying_local_damage(self):
  from dataclasses import replace
  self.ready();self.deliver();p=self.pending_hit(16108001,920);f,w,e=self.target;sf,sw,se=self.source
  local=w.boss['hp'];draft=copy.deepcopy(sw.store.state)
  draft.travel['instance']['hp'][str(sw.boss['actor'])]=[2,sw.boss['hp'][1]];sw._commit(draft)
  sw.boss['hp']=(2,sw.boss['hp'][1]);original=sw._npc;rewards=[];sw.reward_provider=lambda *a:rewards.append(a)or[]
  with patch.object(sw,'_npc',side_effect=lambda node=None:replace(original(node),hp_floor=1)):
   self.receive_hit();ack=transfer._ack(p);self.assertTrue(ack['accepted']);self.assertEqual(ack['plan']['damage'],1)
   f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],1)
  self.assertEqual(w.boss['hp'],local);self.assertFalse(rewards)
 def test_full_technique_pishan_additional_local_hit_continues_primary_dingli(self):
  import native_career_phase_bridge as bridge
  self.attacker_career=3;self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
  f.effect.powers[9]=(100,100);f.effect.powers[10]=(100,100);primary=[];additional=[]
  original_quote=bridge.quote_player;original_install=bridge.installed
  def quote(*args,**kwargs):
   p=original_quote(*args,**kwargs)
   if not args[0].facts.get('target_is_remote_image'):primary.append(p)
   return p
  def installed(p):
   result=original_install(p)
   if p:additional.extend(q['damage_plan']for q in result['quotes'])
   return result
  with patch.object(bridge,'quote_player',quote),patch.object(bridge,'installed',installed):
   w.accepted(self.start_cast(13102101,925)or[])
   for _ in range(60):
    if transfer.blocked(e):break
    f.clock.advance(.05);sf.clock.advance(.05);self.now+=.05
    sw.c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e));self.assertEqual(len(additional),1);self.assertEqual(len(primary),1)
  self.assertEqual(additional[0]['expected_dingli'],primary[0]['new_dingli'])
  self.assertEqual(w.boss['dingli'],additional[0]['new_dingli'])
  self.assertEqual(w.boss['hp'][0],700000-primary[0]['damage']-additional[0]['damage'])


class PublicMixedAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.PublicRemoteImageTests.setUpClass();cls.profiles=remote.PublicRemoteImageTests.profiles
 peer=remote.PublicRemoteImageTests.peer
 ready=remote.PublicRemoteImageTests.ready
 raw=remote.PublicRemoteImageTests.raw
 start_cast=remote.PublicRemoteImageTests.start_cast
 pending_hit=remote.PublicRemoteImageTests.pending_hit
 packets=remote.PublicRemoteImageTests.packets
 deliver=remote.PublicRemoteImageTests.deliver
 receive_hit=remote.RemoteImageTests.receive_hit
 def test_original_world_area_updates_all_local_mobs_plus_one_remote_subject(self):
  self.ready();f,w,e=self.target;sf,sw,se=self.source;before={a:v['hp'][0]for a,v in w.state['mobs'].items()}
  p=self.pending_hit(16108001,910);event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertEqual(event['hit_count'],3);self.assertEqual(set(event['local_targets']),set(before))
  for actor,amount in zip(event['local_targets'],event['local_damage']):self.assertEqual(w.state['mobs'][actor]['hp'][0],before[actor]-amount)
  locals_after=copy.deepcopy(w.state);self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(w.state,locals_after);self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],700000-p.result['damage'])
 def test_local_world_refresh_between_quote_and_store_is_rejected_without_remote_offer(self):
  import native_career_image_area as area
  self.ready();f,w,e=self.target;original=area.bridge.finish
  def refresh(*args,**kwargs):
   result=original(*args,**kwargs);node=next(iter(w.state['mobs'].values()));node['generation']+=1;return result
  raw=self.raw(16108001,911);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(20):
   f.clock.advance(.05);self.source[0].clock.advance(.05);self.now+=.05
   packets=f.skills.poll_replies()
   with patch.object(area.bridge,'finish',refresh):w.accepted(packets)
   if any(k=='career_description_phase_exception'for k,_ in f.events):break
  self.assertFalse(transfer.blocked(e));self.assertTrue(all(n['hp'][0]==700000 for n in w.state['mobs'].values()))
  self.assertEqual(self.source[1].state['mobs'][self.subject]['hp'][0],700000)


if __name__=='__main__':unittest.main()
