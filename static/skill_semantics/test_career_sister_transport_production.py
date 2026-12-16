"""Actual Coordinator/ReplaySession/LocalServer queue and original Tick."""
import copy,socket,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_production as fixture
from static import test_career_session_integration as sessions
from native_local_server import ReplaySession,LocalServer,wire
from native_career_tick_owner import prepare,commit
from native_dungeon_packets import build_npc_stop

class SisterTransportProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ProductionTests.setUpClass();cls.profiles=fixture.ProductionTests.profiles
 route=fixture.ProductionTests.route;summon=fixture.ProductionTests.summon
 def ready(self):
  f,e,r,tx,rx=fixture.ProductionTests.ready(self)
  cf=sessions.CareerSessionTests();cf.setUp();self.addCleanup(cf.tearDown)
  coordinator=cf.session;coordinator.__dict__.update(vars(f.c));f.r.c=coordinator;f.f.c=coordinator;f.c=coordinator
  r.c=coordinator;self.replay=ReplaySession(sessions.CANDIDATE,(coordinator,),connection=tx)
  coordinator.sister_runtime.scene_loaded(coordinator.npcs.map_id);r=coordinator.sister_runtime
  self.server=LocalServer.__new__(LocalServer);self.c=coordinator
  return f,e,r,tx,rx
 def send(self,tx,packet):self.server._send_response(tx,packet,session=self.replay)
 def stage(self):
  f,e,r,tx,rx=self.ready();self.route(f,e,11141068,711);g=e._career_sister_requests[(11141068,711)]['job']
  f.f.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in g.points])
  out=f.r.accepted(e.poll());spawn=next(p for p in out if int.from_bytes(p[4:8],'big')==0x58d)
  return f,e,r,tx,rx,spawn
 def test_original_queued_spawn_after_tick_ack_never_falls_through_to_duplicate_sendall(self):
  f,e,r,tx,rx,spawn=self.stage();self.send(tx,spawn);self.assertEqual(rx.recv(16384),wire(spawn));queued=list(r.poll());self.assertIn(spawn,queued)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:commit(prepare(e));self.assertEqual(saves.call_count,1)
  self.assertTrue(r.service.ledger()['entity'])
  for packet in queued:self.send(tx,packet)
  with self.assertRaises(socket.timeout):rx.recv(1)
  ordinary=build_npc_stop(0x2000000009999,(1000,1000,10,0),0.);self.send(tx,ordinary);self.assertEqual(rx.recv(4096),wire(ordinary))
 def test_actual_follow_tick_store_sender_ack_and_server_progress_bound_to_native_own_actor(self):
  f,e,r,tx,rx=self.summon();s=r.service
  from native_career_sister_follow import _busy
  for _ in range(8):
   if not _busy(e):break
   f.clock.advance(.3);f.r.accepted(f.skills.poll_replies())
  self.assertFalse(_busy(e));origin=s.ledger()['entity']['position'];f.f.terrain.point=(origin[0]+400,*origin[1:]);f.clock.advance(1)
  commit(prepare(e));d=s._follow_driver;self.assertIsNotNone(d.job);j=d.job
  f.f.terrain.results[j['ticket']]=dict(scene=s.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j['points']]);f.clock.advance(1)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=commit(prepare(e));self.assertEqual(saves.call_count,1)
  moves=[p for p in out if int.from_bytes(p[4:8],'big')==7];self.assertEqual(len(moves),1);move=moves[0]
  self.assertEqual(int.from_bytes(move[12:20],'big'),s.ledger()['entity']['actor']);self.assertEqual(s.ledger()['entity']['position'],origin)
  self.send(tx,move);self.assertEqual(rx.recv(4096),wire(move));queued=list(r.poll());self.assertIn(move,queued)
  f.clock.advance(.25);commit(prepare(e));self.assertIn('follow_motion',s.ledger()['entity'])
  for packet in queued:self.send(tx,packet)
  with self.assertRaises(socket.timeout):rx.recv(1)
  f.clock.advance(.25);commit(prepare(e));self.assertAlmostEqual(s.ledger()['entity']['position'][0],origin[0]+250)
  self.assertFalse(s.augment(dict(scope=s.scope))['sister']['client_physics_observed'])
 def test_profile_release_handoffs_unsent_remove_once_and_old_runtime_packets_are_consumed(self):
  f,e,r,tx,rx=self.summon();s=r.service;p=s.prepare_remove('actual-native-remove');f.store._commit(p.after_store_state);r.installed(p,committed_store=f.store.state)
  queued=list(r.poll());leave=next(v for v in queued if int.from_bytes(v[4:8],'big')==0x597)
  profile=copy.deepcopy(e.profile);profile['_knack_deco_groups']=[11241023];f.c.profile=profile;f.skills.update_profile(profile)
  lifecycle=[p for p in e._career_cleanup if int.from_bytes(p[4:8],'big')==0x597];self.assertIn(leave,lifecycle)
  for packet in[*queued,*lifecycle]:self.send(tx,packet)
  self.assertEqual(rx.recv(4096),wire(leave))
  with self.assertRaises(socket.timeout):rx.recv(1)
  r.close();self.send(tx,leave)
  with self.assertRaises(socket.timeout):rx.recv(1)
 def test_retired_unsent_old_spawn_is_not_sent_by_closed_runtime_or_ordinary_fallback(self):
  f,e,r,tx,rx,spawn=self.stage();queued=list(r.poll());self.assertIn(spawn,queued);r.close()
  for packet in queued:self.send(tx,packet)
  with self.assertRaises(socket.timeout):rx.recv(1)

if __name__=='__main__':unittest.main(verbosity=2)
