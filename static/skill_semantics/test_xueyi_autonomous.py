"""已付融合召唤与已送达妹妹的原Tick自主未满生产验证。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_xueyi_fusion_contract as fixture
from native_career_tick_owner import prepare,commit
import native_xueyi_autonomous as auto


class AutonomousTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.XueyiFusionTests.setUpClass()
 def ready(self,serial=12):
  h=fixture.XueyiFusionTests();self.addCleanup(h.doCleanups);f,e,r,tx,rx=h.summon(serial)
  x,y,z,l=f.r.boss['wire'];f.r.boss['wire']=(x,y,500,l)
  f.clock.advance(1.01);prepare(e)
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
  f.clock.advance(.05);p=prepare(e);self.assertIsNotNone(p);commit(p)
  from native_career_target_motion_bridge import tick
  f.clock.advance(1);tick(e)
  self.assertNotIn('summon_pending',e.state['career_semantics']['11']['counters']);f.effect.powers[10]=(0,100)
  self.assertFalse([v for k,v in f.events if k=='career_target_motion_unexecuted'])
  return f,e,r,tx,rx
 def test_real_tick_three_sister_attacks_no_owner_permission_and_eight_second_cd(self):
  import native_dungeon_damage as math
  for serial,factor in((12,14),(25,1)):
   f,e,r,tx,rx=self.ready(serial);source=r.service.ledger()['entity']['actor'];seen=[];real=math.quote_attack
   def capture(*args,**kw):
    if 'career_modifiers'in kw:seen.append(kw['career_modifiers'].damage_factor)
    return real(*args,**kw)
   start=f.clock();quotes=[]
   with patch.object(math,'quote_attack',capture):
    for n in range(3):
     if n:f.clock.advance(.50001)
     p=prepare(e);self.assertIsNotNone(p);quotes.extend(p.action.quotes);commit(p)
   self.assertEqual(len(quotes),3);self.assertEqual([q['damage_plan']['skill_id']for q in quotes],[11144073,11144073,11144074])
   self.assertTrue(all(q['damage_plan']['caster']==source and q['damage_plan']['damage']>0 for q in quotes))
   self.assertEqual(seen,[factor]*3);self.assertEqual(f.effect.powers[10],(30,100))
   self.assertEqual(r.service.ledger()['entity']['cooldowns'][auto.ROOT],start+8)
   self.assertNotIn(11141022,e.profile['skills']);self.assertFalse(e.handles(auto.ROOT));self.assertNotIn(11144073,e.profile['skills'])
   f.clock.advance(1);p=prepare(e);self.assertEqual({q['damage_plan']['skill_id']for q in p.action.quotes},{auto.WING});commit(p)
   self.assertEqual(r.service.ledger()['entity']['cooldowns'][auto.ROOT],start+8)
 def test_failed_tick_preserves_sister_hp_target_hp_shadow_rng_and_schedule_then_retry(self):
  f,e,r,tx,rx=self.ready();x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+100,y,z,l)
  f.r.rng.seed(1);f.r._attack(f.f.terrain.point);self.assertLess(r.service.ledger()['entity']['hp'][0],r.service.ledger()['entity']['hp'][1])
  p=prepare(e);self.assertTrue(p.action.quotes);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('autonomous Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  q=prepare(e);self.assertEqual(q.action.quotes,p.action.quotes);commit(q)
  self.assertEqual(f.effect.powers[10],(10,100));self.assertGreater(r.service.ledger()['entity']['hp'][0],before[0]['career_sister_owner']['entity']['hp'][0])
  with self.assertRaises(ValueError):commit(q)
 def test_three_hundred_cm_never_starts_and_actor_movement_cancels_old_swing(self):
  f,e,r,tx,rx=self.ready();origin=r.service.ledger()['entity']['position'];f.r.boss.update(physical=(origin[0]+300,*origin[1:]),wire=(origin[0]+300,origin[1],10,origin[3]))
  p=prepare(e);self.assertEqual({q['damage_plan']['skill_id']for q in p.action.quotes},{auto.WING});commit(p);self.assertNotIn(auto.KEY,e.state['status'])
  f.r.boss.update(physical=(origin[0]+299,*origin[1:]),wire=(origin[0]+299,origin[1],10,origin[3]));f.clock.advance(.50001)
  p=prepare(e);self.assertTrue(p.action.quotes);commit(p)
  # 原逆骨指令由真实terrain/Store/发送确认改变妹妹位置，不注入瞬移。
  h=fixture.XueyiFusionTests();h.route(f,e,11141045,811,target=f.r.boss['actor']);self.assertTrue(e.last_result['accepted'],e.last_result)
  raw=next(p for p in f.skills.poll_replies()if(e.authorize(p)or{}).get('kind')=='default');f.r.accepted([raw])
  job=e._xueyi_sister_command_jobs[raw]
  f.f.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in job['points']])
  packets=f.r.accepted([raw]);move=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xf)
  self.assertTrue(r.send_owned_response(tx,move));rx.recv(16384);f.clock.advance(.50001);commit(prepare(e))
  f.clock.advance(.50001);p=prepare(e);self.assertFalse([q for q in p.action.quotes if 'xueyi_autonomous_source'in q['damage_plan']]);commit(p)
  self.assertEqual(e.state['status'][auto.KEY]['phase'],0)
 def test_source_timeout_or_removed_paid_summon_rejects_prepared_quote(self):
  for mode in('timeout','paid'):
   f,e,r,tx,rx=self.ready();p=prepare(e);self.assertTrue(p.action.quotes);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers))
   if mode=='timeout':f.clock.advance(1.01)
   else:f.r.casts.pop((fixture.QISHA,711))
   with self.assertRaises(ValueError):commit(p)
   self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.doCleanups()
 def test_late_poll_discards_remaining_cuts_and_does_not_replay_cooldown_history(self):
  f,e,r,tx,rx=self.ready();commit(prepare(e));hp=f.r.boss['hp'];f.clock.advance(3.01)
  p=prepare(e);self.assertFalse(p.action.quotes);commit(p);self.assertEqual(f.r.boss['hp'],hp)
  f.clock.advance(20);p=prepare(e);self.assertEqual(len(p.action.quotes),1);commit(p)
  self.assertEqual(e.state['status'][auto.KEY]['serial'],2);self.assertEqual(f.effect.powers[10],(20,100))
 def test_actual_death_once_and_no_corpse_cut_or_duplicate_reward(self):
  f,e,r,tx,rx=self.ready();f.r.boss['hp']=(1,700000);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000];f.store._commit(draft)
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as rewards:
   p=prepare(e);self.assertEqual(rewards.call_count,1);commit(p);self.assertEqual(f.r.boss['hp'][0],0)
   f.clock.advance(.50001);p=prepare(e);self.assertFalse(p.action.quotes);commit(p);self.assertEqual(rewards.call_count,1)
  self.assertEqual(f.effect.powers[10],(10,100));self.assertEqual(f.store.state.travel['instance']['dead'].count(f.r.boss['actor']),1)
 def test_separation_revokes_prepared_autonomy_and_cannot_grant_hidden_attack(self):
  from native_fusion import quote
  f,e,r,tx,rx=self.ready();p=prepare(e);hp=f.r.boss['hp']
  profile=quote(dict(actor_id=e.actor,career=11,level=200),e.profile,dict(version=1,selected_serial=12,backup=[]),dict(action='separate',serial=12,op=1))['prepared_profile']
  f.c.profile=profile;f.skills.update_profile(profile)
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual(f.r.boss['hp'],hp);self.assertIsNone(r.ensure().ledger()['entity'])
  self.assertFalse(e.handles(auto.ROOT));self.assertFalse(e.handles(11144073))
 def test_shadow_threshold_uses_existing_passive_without_duplicate_owner_resource(self):
  f,e,r,tx,rx=self.ready();f.effect.powers[10]=(90,100);p=prepare(e);commit(p)
  self.assertEqual(f.effect.powers[10],(0,100));self.assertIn('owner_defense10',e.state['career_semantics']['11']['statuses'])
  self.assertTrue(any(row['modifiers'].get('external_defense_multiplier')==1.2 for row in e.state['status']['career_effect_leases'].values()))
 def test_unconfirmed_sister_has_no_autonomous_quote(self):
  h=fixture.XueyiFusionTests();self.addCleanup(h.doCleanups);f,e,r,tx,rx=h.ready();h.route(f,e,fixture.QISHA,711)
  job=e._career_sister_requests[(fixture.QISHA,711)]['job'];f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in job.points]);f.r.accepted(e.poll())
  f.clock.advance(1.01);p=prepare(e);self.assertFalse(p.action.quotes);commit(p)
  self.assertEqual(f.r.boss['hp'][0],700000);self.assertIsNone(r.service.ledger()['entity']);self.assertNotIn(auto.KEY,e.state['status'])
 def test_existing_gameplay_poll_drives_autonomy_and_owner_cast_does_not_reset_cd(self):
  f,e,r,tx,rx=self.ready();source=r.service.ledger()['entity']['actor'];hp=f.r.boss['hp'];packets=f.r.accepted(f.skills.poll_replies())
  self.assertLess(f.r.boss['hp'][0],hp[0]);ready=e.state['status'][auto.KEY]['ready'];generation=e.generation
  h=fixture.XueyiFusionTests();h.route(f,e,11141018,810,target=f.r.boss['actor'],direction=3.141592653589793)
  self.assertGreater(e.generation,generation)
  for _ in range(12):f.clock.advance(.1);packets.extend(f.r.accepted(f.skills.poll_replies()))
  self.assertEqual(e.state['status'][auto.KEY]['ready'],ready)
  autonomous=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')in(11144073,11144074)]
  self.assertEqual(len(autonomous),3);self.assertTrue(all(int.from_bytes(p[16:24],'big')==source for p in autonomous))
 def test_autonomous_friendly_quote_cannot_reuse_modified_or_foreign_source(self):
  from dataclasses import replace
  from native_career_friendly_damage import bind_autonomous,validate_quote
  f,e,r,tx,rx=self.ready();p=prepare(e);key=p.action.quotes[0]['damage_plan']['xueyi_autonomous_source'];source=auto._tables(e)[key]
  caster=r.service.defender();target=f.r._npc();cap=bind_autonomous(source,source.skill,caster,target)
  self.assertEqual(validate_quote(cap,source.skill,caster,target),'outgoing')
  with self.assertRaises(ValueError):bind_autonomous(replace(source,skill=11144074),11144074,caster,target)
  with self.assertRaises(ValueError):bind_autonomous(source,source.skill,f.r._player(f.f.terrain.point),target)
  f.c.session_nonce='replacement-session'
  with self.assertRaises(ValueError):validate_quote(cap,source.skill,caster,target)


class AutonomousPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.XueyiFusionPublicTests.setUpClass()
 def ready(self):
  h=fixture.XueyiFusionPublicTests();self.addCleanup(h.doCleanups);f,w,e,r,tx,rx=h.ready()
  # 先完成实际落地/聚拢，再在已登记对象上安排本轮几何场景。
  f.f.clock.now+=1.01;prepare(e)
  for key,scene,points in f.f.terrain.calls:
   if key not in f.f.terrain.results:f.f.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in points])
  f.f.clock.now+=.05;p=prepare(e);self.assertIsNotNone(p);commit(p)
  from native_career_target_motion_bridge import tick
  f.f.clock.now+=1;tick(e);self.assertNotIn('summon_pending',e.state['career_semantics']['11']['counters'])
  actors=sorted(w.state['mobs']);origin=r.service.ledger()['entity']['position'];return f,w,e,r,actors,origin
 def place(self,w,actor,origin,x,y=0,z=0,layer=None):
  p=(origin[0]+x,origin[1]+y,origin[2]+z,origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=p,wire_position=(round(p[0]),round(p[1]),round(p[2]/2),p[3]))
 def test_two_public_targets_same_pulse_resource_once_and_store_failure_atomic(self):
  f,w,e,r,actors,origin=self.ready()
  for n,a in enumerate(actors):self.place(w,a,origin,100+n*100)
  p=prepare(e);self.assertEqual(len(p.action.quotes),2)
  before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('public autonomous Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  p=prepare(e);commit(p);self.assertEqual(f.effect.powers[10],(10,100));self.assertTrue(all(w.state['mobs'][a]['hp'][0]<700000 for a in actors))
  self.assertEqual({q['damage_plan']['caster']for q in p.action.quotes},{r.service.ledger()['entity']['actor']})
 def test_rectangular_edges_height_layer_and_front_of_actual_sister(self):
  for xyz,layer in(((651,0,0),0),((400,221,0),0),((-400,0,0),0),((100,0,301),0),((100,0,0),1),((400,220,0),0)):
   f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,*xyz,layer)
   p=prepare(e);expected={a,b}if xyz==(400,220,0)else{a};self.assertEqual({q['target']for q in p.action.quotes},expected);commit(p);self.doCleanups()
 def test_spawn_refresh_does_not_join_remaining_two_cuts(self):
  f,w,e,r,actors,origin=self.ready();a,b=actors
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  commit(prepare(e));w.state['mobs'][b]['generation']+=1;hp=w.state['mobs'][b]['hp'];f.f.clock.now+=.50001
  p=prepare(e);self.assertEqual([q['target']for q in p.action.quotes],[a]);commit(p);self.assertEqual(w.state['mobs'][b]['hp'],hp)
 def test_miss_batch_advances_stage_without_shadow_or_fake_damage(self):
  f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,900)
  w.state['mobs'][a]['original_definition']['attributes']['nLevel']=200;w.rng.seed(2)
  p=prepare(e);self.assertEqual(len(p.action.quotes),1);self.assertEqual(p.action.quotes[0]['damage_plan']['damage'],0);commit(p)
  self.assertEqual(f.effect.powers[10],(0,100));self.assertEqual(w.state['mobs'][a]['hp'][0],700000);self.assertEqual(e.state['status'][auto.KEY]['phase'],2)
 def test_target_moves_after_quote_rejected_before_store(self):
  f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,900);p=prepare(e)
  self.place(w,a,origin,110);hp=w.state['mobs'][a]['hp'];state=copy.deepcopy(e.state)
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual(w.state['mobs'][a]['hp'],hp);self.assertEqual(e.state,state)
 def test_public_double_death_uses_two_distinct_original_respawn_receipts(self):
  f,w,e,r,actors,origin=self.ready()
  for n,a in enumerate(actors):
   self.place(w,a,origin,100+n*100);w.state['mobs'][a]['hp']=(1,700000);w.entries[w.state['mobs'][a]['point_id']]['hp']=(1,700000)
  p=prepare(e);self.assertEqual(len(p.action.death_requests),2);commit(p)
  self.assertEqual(len(w.state['deaths']),2);self.assertTrue(all(w.state['mobs'][a]['hp'][0]==0 for a in actors))
  self.assertEqual(f.effect.powers[10],(10,100));self.assertTrue(all(w.entries[w.state['mobs'][a]['point_id']]['respawn_at']is not None for a in actors))


if __name__=='__main__':unittest.main()
