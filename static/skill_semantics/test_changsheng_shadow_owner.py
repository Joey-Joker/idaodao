"""Actual learned111520 route/ground/originalStore/socketpair lifecycle."""
import copy,socket,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
import native_changsheng_shadow_owner as shadow

class ShadowTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,gender=0):
  f=fixture.RouteCase(dict(copy.deepcopy(self.profiles[12]),_description_semantics_enabled=True));self.addCleanup(f.close);e=f.skills.entry_skills
  connection,peer=socket.socketpair();peer.settimeout(.05);self.addCleanup(connection.close);self.addCleanup(peer.close)
  class Link:
   fail=False
   def sendall(self,data):
    if self.fail:raise OSError('actual failed sendall')
    connection.sendall(data)
  f.c.connection=Link();f.c.role=dict(actor_id=e.actor,career=12,model=gender.to_bytes(4,'big').hex());f.c.session_nonce='cs-actual-test';f.peer=peer;f._answered=set();return f,e
 def row(self,e):return(e.state or{}).get(shadow.KEY,{}).get('row')
 def ground(self,f,ok=True):
  for call in f.f.terrain.calls:
   if call['id']in f._answered:continue
   f._answered.add(call['id']);f.f.terrain.results[call['id']]=dict(scene=call['scene'],points=[dict(**q,ok=ok,physical_z=1000,wire_z=500,z_factor=2)for q in call['points']])
 def step(self,f,dt=.25001,answer=True):
  if answer:self.ground(f)
  f.clock.advance(dt);return f.r.accepted(f.skills.poll_replies())
 def send(self,f,packets):
  out=[]
  for packet in packets:
   if shadow.send_owned_response(f.c,f.c.connection,packet):out.append(packet)
  return out
 def activate(self,f,e,flow=2100):
  f.route(shadow.ROOT,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(self.row(e)['phase'],'ground')
  self.assertIsNone(shadow.lease(e,e.scope,f.clock()));out=self.step(f);self.assertEqual(self.row(e)['phase'],'transport');packets=self.send(f,out);self.assertTrue(packets);self.assertTrue(f.peer.recv(4096));self.step(f);self.assertEqual(self.row(e)['phase'],'active');return packets
 def test_actual_native_cs_gender_config_ground_store_and_transport_only_then_exists(self):
  for gender,config in enumerate((66,70,74)):
   with self.subTest(gender=gender):
    f,e=self.ready(gender);profile=copy.deepcopy(e.profile);packets=self.activate(f,e);row=self.row(e)
    self.assertEqual((row['config'],row['npc'],row['avatar']),(config,2301+gender,170040042+gender));self.assertEqual(row['hp'],(1000,1000));self.assertEqual(row['physical'],tuple(f.f.terrain.point));self.assertEqual(row['wire'][2],500)
    self.assertFalse(row['native_observed']);self.assertFalse(row['arrival_verified']);self.assertTrue(shadow.get(f.r,e).augment(dict(scope=e.scope)).get('shadow_owner_verified'));self.assertEqual(e.profile,profile);self.assertNotIn(row['actor'],getattr(f.c.npcs,'by_actor',{}))
    self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,packets[0]))
    with self.assertRaises(socket.timeout):f.peer.recv(4096)
 def test_source_and_ground_store_io_no_actor_outbox_or_fake_receipt(self):
  f,e=self.ready();disk=f.store.path.read_bytes();before=copy.deepcopy((e.state,e.serial,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('actual CS shadow firstStore')):f.route(shadow.ROOT,2110)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertIsNone(self.row(e))
  f.route(shadow.ROOT,2111);self.assertTrue(e.last_result['accepted']);row=copy.deepcopy(self.row(e));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual CS groundStore')):out=self.step(f)
  self.assertFalse([p for p in out if int.from_bytes(p[4:8],'big')==0xda3]);self.assertEqual(self.row(e),row);self.assertEqual(f.store.path.read_bytes(),disk)
  out=[]
  for _ in range(8):
   out.extend(self.step(f,.05))
   if self.row(e)['phase']=='transport':break
  self.assertTrue(self.send(f,out));f.peer.recv(4096);self.step(f);self.assertTrue(shadow.get(f.r,e).augment(dict(scope=e.scope)).get('shadow_owner_verified'))
 def test_transport_error_never_exists_and_exact_packet_retry_only_once(self):
  f,e=self.ready();f.route(shadow.ROOT,2120);out=self.step(f);packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3)
  service=getattr(f.c,shadow.ATTR);connection=service.connection;connection.fail=True
  with self.assertRaises(OSError):shadow.send_owned_response(f.c,connection,packet)
  self.step(f);self.assertIsNone(shadow.lease(e,e.scope,f.clock()));self.assertFalse(service.sent)
  connection.fail=False;self.assertTrue(shadow.send_owned_response(f.c,connection,packet));f.peer.recv(4096);self.step(f);self.assertTrue(shadow.get(f.r,e).augment(dict(scope=e.scope)).get('shadow_owner_verified'))
 def test_original_five_seconds_no_extension_and_expired_known_packet_consumed(self):
  f,e=self.ready();packets=self.activate(f,e);until=self.row(e)['until'];self.assertEqual(until,105)
  f.clock.advance(until-f.clock()+.00001);out=f.r.accepted(f.skills.poll_replies());self.assertIsNone(shadow.lease(e,e.scope,f.clock()));self.assertEqual(self.row(e)['phase'],'missing')
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0xda3 for p in out));self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,packets[0]))
  with self.assertRaises(socket.timeout):f.peer.recv(4096)
 def test_native_wrong_ground_never_spawns_and_early_return_not_permitted(self):
  f,e=self.ready();f.route(shadow.ROOT,2140);self.assertTrue(e.last_result['accepted']);f.route(shadow.ROOT,2141);self.assertIsNot(f.r.casts.get((shadow.ROOT,2141),{}).get('charged'),True)
  self.ground(f,False);out=self.step(f,answer=False);self.assertEqual(self.row(e)['phase'],'missing');self.assertFalse([p for p in out if int.from_bytes(p[4:8],'big')==0xda3]);self.assertIsNone(shadow.lease(e,e.scope,f.clock()))
 def test_other_cast_keeps_original_idle_shadow_but_nonce_revoke_transport(self):
  f,e=self.ready();packets=self.activate(f,e);row=copy.deepcopy(self.row(e));f.route(11150301,2150);self.assertTrue(e.last_result['accepted']);self.assertEqual(self.row(e),row);self.assertIsNotNone(shadow.get(f.r,e).augment(dict(scope=e.scope)).get('shadow_owner_verified'))
  f.c.session_nonce='new-scope';self.assertIsNone(shadow.lease(e,e.scope,f.clock()));self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,packets[0]))
  with self.assertRaises(socket.timeout):f.peer.recv(4096)

 def test_actual_ordinary_return_original_root_cd_single_motion_four_ground_and_remove_same_store(self):
  from native_career_motion_owner import _events
  f,e=self.ready();first=self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];profile=copy.deepcopy(e.profile);hp=f.r.boss['hp'];powers=copy.deepcopy(f.effect.powers);cd=copy.deepcopy(f.r.cooldowns)
  f.f.terrain.point=(original[0]+600,*original[1:]);f.f.terrain.wire_z=500;out=f.route(shadow.ROOT,2160);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertNotEqual(self.row(e)['phase'],'missing');self.assertEqual(f.r.cooldowns,cd)
  packets=[]
  for _ in range(5):packets.extend(self.step(f,.05))
  moves=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and any(ev[0]==31 for ev in _events(p))]
  self.assertEqual(len(moves),1);events=_events(moves[0]);self.assertEqual([int.from_bytes(ev[1:5],'big')for ev in events if ev[0]==59],[11150301])
  event=next(ev for ev in events if ev[0]==31);self.assertEqual(event[4],4);end=event[5+3*10:5+4*10];self.assertEqual((int.from_bytes(end[:3],'big'),int.from_bytes(end[3:6],'big'),int.from_bytes(end[6:9],'big'),end[9]),(original[0],original[1],500,original[3]))
  self.assertEqual(self.row(e)['phase'],'missing');self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers,powers);self.assertEqual(f.r.cooldowns,cd);self.assertEqual(e.profile,profile);self.assertFalse((e.state['status']['career_motion_issued'])['arrival_verified']);self.assertTrue(self.send(f,packets));self.assertTrue(f.peer.recv(4096))
 def test_return_motion_phase_store_io_does_not_remove_or_issue_then_original_retry(self):
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];f.f.terrain.point=(original[0]+600,*original[1:]);f.f.terrain.wire_z=500;f.route(shadow.ROOT,2170);self.assertTrue(e.last_result['accepted']);self.step(f,.01);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual CS return ground/default Store')):out=self.step(f,.05)
  self.assertFalse([p for p in out if int.from_bytes(p[4:8],'big')in(0xda3,0x15f)]);self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  out=[]
  for _ in range(12):out.extend(self.step(f,.05))
  self.assertEqual(self.row(e)['phase'],'missing');self.assertEqual(len({p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and len(p)>22 and p[22]==9}),1)
 def test_return_outside_original_thirty_metres_rejected_without_fake_actor_or_cd(self):
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];f.f.terrain.point=(original[0]+3001,*original[1:]);before=copy.deepcopy((e.state,f.r.cooldowns));disk=f.store.path.read_bytes();f.route(shadow.ROOT,2180)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)

 def test_paid_first_pose_stays_original_while_body_moves_before_native_ground_reply(self):
  f,e=self.ready();original=tuple(f.f.terrain.point);f.route(shadow.ROOT,2190);self.assertTrue(e.last_result['accepted']);f.f.terrain.point=(original[0]+500,*original[1:]);out=self.step(f);self.assertEqual(self.row(e)['physical'],original);self.assertTrue(self.send(f,out));f.peer.recv(4096);self.step(f);self.assertEqual(self.row(e)['phase'],'active');self.assertEqual(self.row(e)['physical'],original)
 def test_valid_return_store_crosses_actor_expiry_without_post_store_exception_or_reanimation(self):
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];f.f.terrain.point=(original[0]+600,*original[1:]);f.f.terrain.wire_z=500;f.route(shadow.ROOT,2191);self.assertTrue(e.last_result['accepted']);self.step(f,.01);commit=f.store._commit
  def slow(draft):commit(draft);f.clock.advance(4)
  with patch.object(f.store,'_commit',side_effect=slow):out=self.step(f,.05)
  self.assertEqual(self.row(e)['phase'],'missing');self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'and v.get('flow')==2191]);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in out));self.assertIsNone(shadow.lease(e,e.scope,f.clock()))

 def test_original_return_path_accepts_real_elevated_pose_within_existing_ground_step_bound(self):
  from native_career_motion_owner import _events
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];f.f.terrain.point=(original[0]+300,original[1],1060,original[3]);f.f.terrain.wire_z=530;f.route(shadow.ROOT,2192);self.assertTrue(e.last_result['accepted'],e.last_result)
  out=[]
  for _ in range(5):out.extend(self.step(f,.05))
  moves=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and any(ev[0]==31 for ev in _events(p))];self.assertEqual(len(moves),1);self.assertEqual(self.row(e)['phase'],'missing');self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
 def test_config_return_ids_do_not_grant_undeclared_player_child_permission(self):
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);profile=copy.deepcopy(e.profile)
  for i,sid in enumerate((11152002,11152005,11152006,11152007,11152008)):
   disk=f.store.path.read_bytes();row=copy.deepcopy(self.row(e));f.route(sid,2193+i);self.assertEqual(f.store.path.read_bytes(),disk);self.assertIsNot(f.r.casts.get((sid,2193+i),{}).get('charged'),True);self.assertEqual(self.row(e),row)
  self.assertEqual(e.profile,profile)

if __name__=='__main__':unittest.main()
