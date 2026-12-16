"""真实影子terrain/Store/socket、puppet数值来源及有限融合阶段。"""
import copy,socket,unittest
from unittest.mock import patch
from dataclasses import replace
from static.skill_semantics import test_changsheng_fusion_contract as fixture
import native_changsheng_shadow_owner as shadow
import native_changsheng_fusion_puppet as puppet
from native_career_tick_owner import prepare,commit
from native_local_server import wire


class FusionPuppetTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ChangshengFusionTests.setUpClass()
 def ready(self,serial=13,gender=0):
  h=fixture.ChangshengFusionTests();self.addCleanup(h.doCleanups);f,e=h.ready(serial);f.c.role['model']=gender.to_bytes(4,'big').hex();return h,f,e
 def ground(self,f):
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
 def spawn(self,serial=13,gender=0):
  h,f,e=self.ready(serial,gender);root=fixture.QISHA if serial==13 else fixture.POJUN;h.cast(f,e,root,900);f.r.accepted(f.skills.poll_replies());self.ground(f)
  f.clock.advance(.26);p=prepare(e);self.assertIsNotNone(p);packets=commit(p);service=shadow.get(f.r,e)
  packet=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xda3 and p in service.history)
  return h,f,e,service,packet
 def active(self,serial=13,gender=0):
  h,f,e,s,packet=self.spawn(serial,gender)
  self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,packet));self.assertEqual(f.shadow_peer.recv(16384),wire(packet))
  f.clock.advance(.26);commit(prepare(e));self.assertTrue(s.base()['row']['transport_confirmed'])
  return h,f,e,s
 def first(self,f,e):
  f.clock.advance(.29);raw=next(p for p in f.skills.poll_replies()if(e.authorize(p)or{}).get('kind')=='default');return raw
 def normalize(self,f,packet):return packet[:16]+f.skills.entry_skills.actor.to_bytes(8,'big')+packet[24:]
 def test_both_fusions_three_original_gender_models_and_puppet_damage_source(self):
  import native_dungeon_damage as calculator
  from native_dungeon_packets import _cast_layout
  for serial in(13,26):
   for gender in(0,1,2):
    h,f,e,s=self.active(serial,gender);row=s.base()['row'];self.assertEqual(row['config'],(66,70,74)[gender]);self.assertEqual(row['npc'],2301+gender)
    self.assertEqual(row['root'],fixture.QISHA if serial==13 else fixture.POJUN);self.assertNotIn(shadow.ROOT,e.profile['skills']);seen=[];real=calculator.quote_attack
    def capture(skill,caster,target,**kw):
     result=real(skill,caster,target,**kw);seen.append((caster.kind,caster.actor_id,result));return result
    with patch.object(calculator,'quote_attack',capture):packets=f.r.accepted([self.first(f,e)])
    self.assertTrue(seen);self.assertTrue(all(kind=='puppet'and actor==row['actor']for kind,actor,q in seen))
    self.assertGreater(sum(q['damage']for kind,actor,q in seen),0)
    hits=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[16:24],'big')==row['actor']]
    self.assertEqual(len(hits),1);self.assertIn(37,_cast_layout(self.normalize(f,hits[0]))[3]);self.doCleanups()
 def test_ground_pending_unsent_then_true_send_receipt_releases_same_waiting_phase(self):
  h,f,e,s,packet=self.spawn();f.clock.now=100.81;raw=next(p for p in f.skills.poll_replies()if(e.authorize(p)or{}).get('kind')=='default')
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertFalse(e.authorize(raw).get('done'))
  shadow.send_owned_response(f.c,f.c.connection,packet);self.assertEqual(f.shadow_peer.recv(16384),wire(packet));f.clock.advance(.26)
  out=f.skills.poll_replies();self.assertIn(raw,out);f.r.accepted(out);self.assertLess(f.r.boss['hp'][0],700000);self.assertTrue(e.authorize(raw)['done'])
 def test_failed_actual_send_never_grants_damage_or_transport(self):
  h,f,e=self.ready()
  class Link:
   fail=True
   def sendall(link,b):
    if link.fail:raise OSError('actual shadow transport')
    connection.sendall(b)
  connection=f.c.connection;f.c.connection=Link();h.cast(f,e,fixture.QISHA,900);f.r.accepted(f.skills.poll_replies());self.ground(f);f.clock.advance(.26)
  packets=commit(prepare(e));s=shadow.get(f.r,e);packet=next(p for p in packets if p in s.history)
  with self.assertRaises(OSError):shadow.send_owned_response(f.c,f.c.connection,packet)
  self.assertFalse(s.sent);f.clock.now=100.81;f.r.accepted(f.skills.poll_replies());self.assertEqual(f.r.boss['hp'][0],700000)
  f.c.connection.fail=False;shadow.send_owned_response(f.c,f.c.connection,packet);self.assertEqual(f.shadow_peer.recv(16384),wire(packet));f.clock.advance(.26);f.r.accepted(f.skills.poll_replies());self.assertLess(f.r.boss['hp'][0],700000)
 def test_missing_role_or_connection_rejects_before_initial_payment(self):
  h,f,e=self.ready();f.c.connection=None;before=copy.deepcopy((e.state,f.store.state,f.r.cooldowns,f.effect.powers));f.route(fixture.QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.r.cooldowns,f.effect.powers),before)
 def test_moving_owner_keeps_grounded_shadow_center_and_cannot_attack_from_new_owner_position(self):
  h,f,e,s=self.active();origin=s.base()['row']['physical'];f.f.terrain.point=(origin[0]+2000,origin[1],origin[2],origin[3]);raw=self.first(f,e)
  packets=f.r.accepted([raw]);self.assertLess(f.r.boss['hp'][0],700000,f.events[-8:]);self.assertEqual(s.base()['row']['physical'],origin)
 def test_expired_puppet_and_late_open_never_fall_back_to_player_damage(self):
  h,f,e,s=self.active();f.r.accepted([self.first(f,e)]);hp=f.r.boss['hp'];f.clock.now=106
  packets=f.r.accepted(f.skills.poll_replies());self.assertEqual(f.r.boss['hp'],hp);self.assertFalse(e.pending)
  removal=next(p for p in packets if p in s.history and p[4:8]==b'\0\0\r\xa3')
  self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,removal));self.assertEqual(f.shadow_peer.recv(16384),wire(removal))
 def test_actual_final_phase_removes_puppet_with_real_raw_zero_once(self):
  h,f,e,s=self.active();f.r.accepted([self.first(f,e)]);f.clock.advance(.81);f.r.accepted(f.skills.poll_replies());f.clock.advance(.16);packets=f.r.accepted(f.skills.poll_replies())
  self.assertEqual(s.base()['row']['phase'],'missing');removal=next(p for p in packets if p in s.history and p[4:8]==b'\0\0\r\xa3')
  self.assertEqual(removal[44],0);shadow.send_owned_response(f.c,f.c.connection,removal);self.assertEqual(f.shadow_peer.recv(16384),wire(removal))
  shadow.send_owned_response(f.c,f.c.connection,removal)
  with self.assertRaises(socket.timeout):f.shadow_peer.recv(16384)
 def test_new_skill_cancels_old_puppet_and_original_sender_delivers_removal(self):
  h,f,e,s=self.active();packets=h.cast(f,e,fixture.cs.BASIC,901);self.assertEqual(s.base()['row']['phase'],'missing')
  remove=next(p for p in packets if p in s.history);shadow.send_owned_response(f.c,f.c.connection,remove);self.assertEqual(f.shadow_peer.recv(16384),wire(remove))
 def test_puppet_calculator_requires_sealed_current_source_not_same_rid_or_dict(self):
  from native_dungeon_damage import quote_attack,POLICY,DamageRejected
  h,f,e,s=self.active();f.r.accepted([self.first(f,e)]);cap,plan=next(iter(e._fusion_puppet_quotes.values()))
  with self.assertRaises(DamageRejected):quote_attack(cap.phase['skill'],cap.caster,cap.target,policy=POLICY,aggregate_combo=False)
  with self.assertRaises(ValueError):puppet.validate_cap(replace(cap,row=dict(cap.row,actor=cap.row['actor']+1)),cap.phase['skill'],cap.caster,cap.target)
  with self.assertRaises(ValueError):puppet.validate_cap(cap,cap.phase['skill'],cap.caster,cap.target)
 def test_original_server_response_sender_does_not_replay_stale_puppet_attack(self):
  from native_local_server import LocalServer,ReplaySession,FrameReader
  from static.test_career_session_integration import CareerSessionTests,CANDIDATE
  h,f,e=self.ready();coordinator=CareerSessionTests();coordinator.setUp();self.addCleanup(coordinator.tearDown)
  c=coordinator.session;c.__dict__.update(vars(f.c));f.c=c;f.f.c=c;f.r.c=c
  h.cast(f,e,fixture.QISHA,900);f.r.accepted(f.skills.poll_replies());self.ground(f);f.clock.advance(.26);packets=commit(prepare(e));s=shadow.get(f.r,e)
  session=ReplaySession(CANDIDATE,[c],connection=c.connection);server=LocalServer.__new__(LocalServer)
  spawn=next(p for p in packets if p in s.history);server._send_response(c.connection,spawn,session,FrameReader());self.assertEqual(f.shadow_peer.recv(16384),wire(spawn))
  f.clock.advance(.26);commit(prepare(e));out=f.r.accepted([self.first(f,e)])
  hit=next(p for p in out if p in s.history and p[4:8]==b'\0\0\x01_')
  server._send_response(c.connection,hit,session,FrameReader());self.assertEqual(f.shadow_peer.recv(16384),wire(hit))
  server._send_response(c.connection,hit,session,FrameReader())
  with self.assertRaises(socket.timeout):f.shadow_peer.recv(16384)
  f.clock.now=106;server._send_response(c.connection,spawn,session,FrameReader())
  with self.assertRaises(socket.timeout):f.shadow_peer.recv(16384)
 def test_separation_removes_real_puppet_and_old_spawn_cannot_resurrect(self):
  from native_fusion import quote
  h,f,e,s=self.active();old=next(p for p in s.history if p[4:8]==b'\0\0\r\xa3');hp=f.r.boss['hp']
  p=quote(dict(actor_id=e.actor,career=12,level=200),e.profile,dict(version=1,selected_serial=13,backup=[]),dict(action='separate',serial=13,op=1))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);out=e.poll();remove=next(p for p in out if p in s.history)
  self.assertEqual(remove[44],0);shadow.send_owned_response(f.c,f.c.connection,remove);self.assertEqual(f.shadow_peer.recv(16384),wire(remove))
  shadow.send_owned_response(f.c,f.c.connection,old)
  with self.assertRaises(socket.timeout):f.shadow_peer.recv(16384)
  self.assertEqual(f.r.boss['hp'],hp);self.assertNotIn(shadow.KEY,e.state)
 def test_ground_store_and_transport_ack_store_failures_never_allow_premature_attack(self):
  h,f,e=self.ready();h.cast(f,e,fixture.QISHA,900);self.ground(f);f.clock.advance(.26);p=prepare(e)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('fusion ground Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss),before);self.assertEqual(f.store.path.read_bytes(),disk)
  packets=commit(prepare(e));s=shadow.get(f.r,e);spawn=next(p for p in packets if p in s.history)
  shadow.send_owned_response(f.c,f.c.connection,spawn);self.assertEqual(f.shadow_peer.recv(16384),wire(spawn));f.clock.advance(.26);p=prepare(e);before=copy.deepcopy(e.state)
  with patch.object(f.store,'_commit',side_effect=OSError('fusion ACK Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual(e.state,before);self.assertFalse(s.base()['row']['transport_confirmed']);commit(prepare(e));self.assertTrue(s.base()['row']['transport_confirmed'])
 def test_actual_owner_lethal_incoming_removes_puppet_in_same_store_after_failure_retry(self):
  h,f,e,s=self.active();draft=copy.deepcopy(f.store.state);draft.powers[0]=(1,draft.powers[0][1]);f.store._commit(draft);f.effect.powers[0]=draft.powers[0];f.r.rng.seed(1)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()))
  with patch.object(f.store,'_commit',side_effect=OSError('fusion lethal Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before)
  out=f.r._attack(f.f.terrain.point);self.assertEqual(f.store.state.powers[0][0],0);self.assertEqual(s.base()['row']['phase'],'missing')
  remove=next(p for p in out if p in s.history);shadow.send_owned_response(f.c,f.c.connection,remove);self.assertEqual(f.shadow_peer.recv(16384),wire(remove))
 def test_failed_cancelling_skill_keeps_delivered_puppet_and_original_damage_budget(self):
  h,f,e,s=self.active();before=copy.deepcopy((e.state,f.store.state,f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('fusion cancel Store')):f.route(fixture.cs.BASIC,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers),before)
  f.r.accepted([self.first(f,e)]);self.assertLess(f.r.boss['hp'][0],700000);self.assertEqual(s.base()['row']['phase'],'active')
 def test_actual_common_roll_removes_puppet_in_payment_store_failure_keeps_old_entity(self):
  from native_offline_learning import decorate_profile
  h,f,e=self.ready();p=decorate_profile(e.profile);f.c.profile=p;f.skills.update_profile(p);h.cast(f,e,fixture.QISHA,900);h.pump(f,.6);s=shadow.get(f.r,e)
  self.assertEqual(s.base()['row']['phase'],'active');before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('fusion common Store')):f.route(1107005,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  packets=f.route(1107005,902);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(s.base()['row']['phase'],'missing')
  removal=next(p for p in packets if p in s.history);shadow.send_owned_response(f.c,f.c.connection,removal);self.assertEqual(f.shadow_peer.recv(16384),wire(removal))
  hp=f.r.boss['hp'];h.pump(f,3);self.assertEqual(f.r.boss['hp'],hp)


class FusionPuppetPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ChangshengFusionPublicTests.setUpClass()
 def active(self):
  h=fixture.ChangshengFusionPublicTests();self.addCleanup(h.doCleanups);f,w,e,actors,origin=h.ready()
  for n,a in enumerate(actors):h.place(w,a,origin,100+n*100)
  h.cast(f,w,e,fixture.QISHA);h.pump(f,w,.5);s=shadow.get(w,e);self.assertTrue(s.base()['row']['transport_confirmed'])
  return h,f,w,e,s,actors,origin
 def test_public_true_puppet_source_fixed_origin_and_actual_generation_lock(self):
  import native_dungeon_damage as calculator
  h,f,w,e,s,actors,origin=self.active();a,b=actors;h.place(w,b,origin,2200);f.f.terrain.pos=(origin[0]+2000,*origin[1:]);seen=[];real=calculator.quote_attack
  def capture(skill,caster,target,**kw):
   q=real(skill,caster,target,**kw);seen.append((caster.kind,caster.actor_id,target.actor_id,q['damage']));return q
  with patch.object(calculator,'quote_attack',capture):h.pump(f,w,2.5)
  self.assertTrue(seen);self.assertTrue(all(k=='puppet'and rid==s.base()['row']['actor']and target==a for k,rid,target,damage in seen));self.assertEqual(w.state['mobs'][b]['hp'][0],700000)
 def test_public_puppet_multi_kill_uses_original_once_death_and_respawn(self):
  h,f,w,e,s,actors,origin=self.active()
  for a in actors:w.state['mobs'][a]['hp']=(1,700000);w.entries[w.state['mobs'][a]['point_id']]['hp']=(1,700000)
  h.pump(f,w,2);self.assertTrue(all(w.state['mobs'][a]['hp'][0]==0 for a in actors));self.assertEqual(len(w.state['deaths']),2)
  self.assertTrue(all(w.entries[w.state['mobs'][a]['point_id']]['respawn_at']is not None for a in actors))
  self.assertEqual(len(h.hits(f,fixture.QISHA)),2);self.assertEqual(s.base()['row']['phase'],'missing')
 def test_public_puppet_failed_damage_store_keeps_hp_rng_and_resource_then_one_delivery(self):
  h,f,w,e,s,actors,origin=self.active();f.f.clock.now+=.36;packets=f.skills.poll_replies();before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('puppet public HP Store')):w.accepted(packets)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  f.f.clock.now+=.31;out=w.accepted(packets);self.assertEqual(len(h.hits(f,fixture.QISHA)),2)
  hit=next(p for p in out if p in s.history and p[4:8]==b'\0\0\x01_');shadow.send_owned_response(f.c,f.c.connection,hit);self.assertEqual(f.shadow_peer.recv(16384),wire(hit))
  after=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers));w.accepted(packets);self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers),after)


if __name__=='__main__':unittest.main()
