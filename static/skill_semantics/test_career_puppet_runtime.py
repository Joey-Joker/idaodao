"""Real original socket send boundary and temporary actual role/runtime saves."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,socket,struct,sys,threading,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static'),str(ROOT/'static/combat')]
from static.combat import audit_normal_skill_routes as audit
from static import test_career_session_integration as session_fixture
from native_career_puppet_runtime import PuppetRuntime
from native_career_puppet_owner import NAMESPACE
from native_career_puppet_bridge import PuppetBridge
from native_zhenwu_shadow import CareerPuppet
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from native_entry_runtime import _snapshot
from native_career_enhancements import enhance_profile
from native_role_store import save_roles

class RuntimeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self):
  p=enhance_profile(dict(copy.deepcopy(self.profiles[4]),_description_semantics_enabled=True))
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;c=f.c
  c.role=dict(actor_id=e.actor,career=4,model='00000000');c.session_nonce='actual-runtime-socket'
  c.shadow=CareerPuppet(c.role,lambda *a,**kw:self.fail('Legacy Tangmen ground called'))
  c.dungeon=f.r;c.world_mobs=None;c.npcs.map_id=f.r.context['map_id']
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
  events=[];runtime=PuppetRuntime(c,tx,lambda name,**kw:events.append((name,kw)))
  runtime.scene_loaded(c.npcs.map_id);return f,e,runtime,tx,rx,events
 def ready(self):
  f,e,r,tx,rx,events=self.start();packets=r.poll();self.assertEqual(len(packets),1);packet=packets[0]
  self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
  return f,e,r,tx,rx,events
 def context(self,f):return _snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True))
 def test_actual_bootstrap_original_store_then_socket_success_then_ack_store_ready(self):
  f,e,r,tx,rx,events=self.start();before=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writer:packets=r.poll();self.assertEqual(writer.call_count,1)
  self.assertNotEqual(f.store.path.read_bytes(),before);self.assertIsNone(r.augment(self.context(f)).get('puppet'))
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writer:r.send_owned_response(tx,packets[0]);self.assertEqual(writer.call_count,1)
  self.assertEqual(rx.recv(4096),wire(packets[0]));snap=r.augment(self.context(f))['puppet']
  self.assertTrue(snap['pose_fresh']);self.assertFalse(snap['client_physics_observed']);self.assertEqual(snap['position'][2],1000)
 def test_bootstrap_io_failure_no_created_state_no_outbox_no_send(self):
  f,e,r,tx,rx,events=self.start();before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('bootstrap failed')):self.assertEqual(r.poll(),[])
  self.assertEqual(e.state,before);self.assertFalse(f.c.shadow.created);self.assertEqual(f.store.path.read_bytes(),disk)
  with self.assertRaises(socket.timeout):rx.recv(4096)
  self.assertEqual(len(r.poll()),1)
 def test_send_failure_escapes_original_connection_handler_and_no_receipt_ready(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0];tx.shutdown(socket.SHUT_WR)
  with self.assertRaises(OSError):r.send_owned_response(tx,packet)
  self.assertFalse(r.receipts);self.assertIsNone(r.augment(self.context(f)).get('puppet'))
 def test_successful_send_ack_store_fail_keeps_connection_receipt_and_poll_retry_no_resend(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0]
  with patch.object(f.store,'_commit',side_effect=OSError('ack failed')):self.assertTrue(r.send_owned_response(tx,packet))
  self.assertEqual(rx.recv(4096),wire(packet));self.assertEqual(len(r.receipts),1)
  self.assertIsNone(r.augment(self.context(f)).get('puppet'))
  with patch.object(f.store,'_commit',side_effect=OSError('ack still failed')):self.assertEqual(r.poll(),[])
  with self.assertRaises(socket.timeout):rx.recv(4096)
  self.assertEqual(r.poll(),[]);self.assertFalse(r.receipts);self.assertTrue(r.augment(self.context(f))['puppet']['pose_fresh'])
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_ordinary_ground_and_idle_poll_no_store_and_no_second_socket_write(self):
  f,e,r,tx,rx,events=self.ready();disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=AssertionError('No ordinary ground write')):
   for _ in range(4):self.assertEqual(r.on_ground_sample(),[]);self.assertEqual(r.poll(),[])
  self.assertEqual(f.store.path.read_bytes(),disk)
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_actual_short_owner_walk_prepare_ground_none_does_not_write_store(self):
  f,e,r,tx,rx,events=self.ready();p=f.f.terrain.point;f.f.terrain.point=(p[0]+50,*p[1:])
  with patch.object(f.store,'_commit',side_effect=AssertionError('Walking is not a Store event')):
   self.assertEqual(r.on_ground_sample(),[])
 def test_original_socket_only_sealed_da3_type9_intercept_other_response_unclaimed(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0]
  with self.assertRaises(ValueError):r.send_owned_response(rx,packet)
  ordinary=struct.pack('>III',12,0x1234,0);self.assertFalse(r.send_owned_response(tx,ordinary))
  fake=bytearray(packet);fake[-1]^=1;self.assertFalse(r.send_owned_response(tx,bytes(fake)))
  self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
 def test_new_accepted_scene_fresh_wrapper_and_reset_old_scope_before_bootstrap(self):
  f,e,r,tx,rx,events=self.ready();old=r.bridge;shadow=f.c.shadow
  f.c.npcs.scene='b'*32;f.r.scene_loaded(f.c.npcs.map_id);r.scene_loaded(f.c.npcs.map_id)
  self.assertIsNot(f.c.shadow,shadow);self.assertFalse(f.c.shadow.created);self.assertIsNone(r.bridge)
  with self.assertRaises(ValueError):old.pending_outbox()
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writer:packets=r.poll();self.assertEqual(writer.call_count,2)
  self.assertEqual(e.scope[2],'b'*32);self.assertEqual(len(packets),1)
  r.send_owned_response(tx,packets[0]);rx.recv(4096);self.assertTrue(r.augment(self.context(f))['puppet']['pose_fresh'])
 def test_repeated_same_scene_ack_neither_new_wrapper_nor_bootstrap_write(self):
  f,e,r,tx,rx,events=self.ready();shadow=f.c.shadow;bridge=r.bridge
  r.scene_loaded(f.c.npcs.map_id);self.assertIs(f.c.shadow,shadow);self.assertIs(r.bridge,bridge)
  with patch.object(f.store,'_commit',side_effect=AssertionError('No repeated scene write')):self.assertEqual(r.poll(),[])
 def test_scene_reset_store_fail_retains_release_proof_and_can_retry(self):
  f,e,r,tx,rx,events=self.ready();f.c.npcs.scene='b'*32;f.r.scene_loaded(f.c.npcs.map_id);r.scene_loaded(f.c.npcs.map_id)
  with patch.object(f.store,'_commit',side_effect=OSError('reset failed')):self.assertEqual(r.poll(),[])
  self.assertTrue(r.scene_release);self.assertEqual(len(r.poll()),1)
 def test_entry_transient_reset_resyncs_existing_native_object_without_fake_release(self):
  f,e,r,tx,rx,events=self.ready();shadow=f.c.shadow;e.state=None;e.scope=None
  packet=r.poll()[0];self.assertIs(f.c.shadow,shadow);self.assertTrue(shadow.created)
  self.assertTrue(e.state[NAMESPACE]['4']['pending']['reason'].startswith('LOCAL explicit resync existing real binding'))
  r.send_owned_response(tx,packet);rx.recv(4096);self.assertTrue(r.augment(self.context(f))['puppet']['pose_fresh'])
 def test_role_change_and_close_invalidate_old_packets_bound_scope_and_receipts(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0];old=r.bridge
  r.invalidate('role_change');f.c.role=dict(f.c.role,actor_id=e.actor+1)
  with self.assertRaises(ValueError):old.send_packet(tx,packet)
  self.assertEqual(r.poll(),[]);r.close();r.close();self.assertEqual(r.poll(),[])
  with self.assertRaises(ValueError):r.send_owned_response(tx,packet)
 def test_no_active_world_uses_real_dungeon_public_snapshot_bootstrap(self):
  f,e,r,tx,rx,events=self.start();f.r.reset();draft=copy.deepcopy(f.store.state);draft.travel['instance']=None
  draft.travel['location']=dict(map_id=f.c.npcs.map_id,x=1,y=2,z=10,layer=0,direction=0.);f.store._commit(draft)
  self.assertFalse(f.r.active());packet=r.poll()[0];self.assertFalse(r.bridge.scope[3]);self.assertIs(r.bridge.owner,f.r)
  r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet));self.assertTrue(r.augment(self.context(f))['puppet']['pose_fresh'])
 def test_missing_fresh_ground_no_bootstrap_store_no_initial_coordinate_guess(self):
  f,e,r,tx,rx,events=self.start();f.f.terrain.have_sample=False
  with patch.object(f.store,'_commit',side_effect=AssertionError('No missing ground write')):self.assertEqual(r.poll(),[])
  self.assertFalse(f.c.shadow.created)
 def test_transport_and_save_must_run_on_original_socket_thread(self):
  f,e,r,tx,rx,events=self.start();errors=[]
  def other():
   try:r.poll()
   except ValueError as exc:errors.append(str(exc))
  thread=threading.Thread(target=other);thread.start();thread.join();self.assertTrue(errors);self.assertIsNone(r.bridge)
 def test_unsent_expired_outbox_uses_original_expiry_then_explicit_resync(self):
  f,e,r,tx,rx,events=self.start();old=r.poll()[0];f.clock.advance(5.01);new=r.poll()[0]
  self.assertFalse(r.bridge.owns_packet(old)and old!=new)
  # Native raw2 bytes can be equal at an unchanged pose;only new sealed pending
  # token,not bytes alone,establishes the current original delivery authority.
  self.assertTrue(r.bridge.owns_packet(new));r.send_owned_response(tx,new);self.assertEqual(rx.recv(4096),wire(new))
 def test_sent_ack_expiry_does_not_call_stale_receipt_ready_and_resyncs_explicitly(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0]
  with patch.object(f.store,'_commit',side_effect=OSError('ack failed')):r.send_owned_response(tx,packet)
  rx.recv(4096);f.clock.advance(5.01);packets=r.poll()
  self.assertEqual(len(packets),1);self.assertIsNone(r.augment(self.context(f)).get('puppet'));self.assertFalse(r.receipts)
  self.assertTrue(any(name=='career_puppet_request_expired'for name,kw in events))
 def test_optional_log_failure_after_committed_ack_cannot_strand_sent_receipt(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0]
  with patch.object(r,'emit',side_effect=OSError('optional log failed')):self.assertTrue(r.send_owned_response(tx,packet))
  rx.recv(4096);self.assertFalse(r.receipts);self.assertTrue(r.augment(self.context(f))['puppet']['pose_fresh'])
 def test_ack_store_and_log_both_fail_after_send_still_do_not_disconnect_or_resend(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0]
  with patch.object(f.store,'_commit',side_effect=OSError('Store disk full')),patch.object(r,'emit',side_effect=OSError('Log disk full')):
   self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(r.poll(),[])
  self.assertEqual(rx.recv(4096),wire(packet));self.assertEqual(len(r.receipts),1);r.poll()
  self.assertFalse(r.receipts)
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_pending_ground_motion_defers_bootstrap_and_maintenance_store(self):
  f,e,r,tx,rx,events=self.start();e._career_motion_bridge=SimpleNamespace(rows={'source-bound-motion':object()})
  with patch.object(f.store,'_commit',side_effect=AssertionError('Motion CAS must remain unchanged')):self.assertEqual(r.poll(),[])
  self.assertIsNone(r.bridge);e._career_motion_bridge.rows.clear();self.assertEqual(len(r.poll()),1)
 def test_actual_send_while_motion_pending_retains_receipt_and_no_ack_store_until_clear(self):
  f,e,r,tx,rx,events=self.start();packet=r.poll()[0];e._career_motion_bridge=SimpleNamespace(rows={'motion':object()})
  with patch.object(f.store,'_commit',side_effect=AssertionError('No competing ACK Store')):
   self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(r.poll(),[])
  self.assertEqual(rx.recv(4096),wire(packet));self.assertEqual(len(r.receipts),1)
  e._career_motion_bridge.rows.clear();self.assertEqual(r.poll(),[]);self.assertFalse(r.receipts)
  with self.assertRaises(socket.timeout):rx.recv(4096)

class OriginalServerHookTests(unittest.TestCase):
 def test_replay_binds_exact_original_socket_and_send_wrapper_does_not_double_send(self):
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05);calls=[]
  packet=struct.pack('>III',12,0x1234,0)
  class Handler:
   def bind_connection(self,c):calls.append(('bind',c))
   def send_owned_response(self,c,p):calls.append(('send',c,p));c.sendall(wire(p));return True
  session=ReplaySession(session_fixture.CANDIDATE,[Handler()],connection=tx)
  server=LocalServer.__new__(LocalServer);server._send_response(tx,packet,session,FrameReader())
  self.assertIs(calls[0][1],tx);self.assertEqual(rx.recv(4096),wire(packet))
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_unclaimed_responses_keep_exact_original_wire_and_reader_echo_note(self):
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
  packet=struct.pack('>III',12,0x1234,7);s=ReplaySession(session_fixture.CANDIDATE,[],connection=tx)
  LocalServer._send_response(LocalServer.__new__(LocalServer),tx,packet,s,FrameReader())
  self.assertEqual(rx.recv(4096),wire(packet));s.close()
  with self.assertRaises(ValueError):s.send_owned_response(tx,packet)

class ActualCoordinatorHookTests(unittest.TestCase):
 def start(self,career):
  f=session_fixture.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown)
  role=dict(f.session.roles.roles[0],career=career,level=130);save_roles(f.root/'offline_roles.json',[role])
  c=f.fresh();f.login(c);f.select(c,role);return f,c,role
 def stop_packet(self,role):return struct.pack('>IIQQIiiiB',41,0xc,1,role['actor_id'],0xc,10,20,30,0)
 def test_original_tangmen_ground_legacy_disabled_even_without_bound_socket(self):
  f,c,role=self.start(4);c.profile['_description_semantics_enabled']=True;c.scene_ready=True
  with patch.object(c.shadow,'on_ground_sample',side_effect=AssertionError('Legacy path must be disabled')):
   c.handle_request(0xc,self.stop_packet(role))
 def test_zhenwu_original_ground_initialization_remains_and_socket_binds_real_coordinator(self):
  f,c,role=self.start(0);c.profile['_description_semantics_enabled']=True;c.scene_ready=True
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close)
  s=ReplaySession(session_fixture.CANDIDATE,[c],connection=tx);self.assertIs(c.connection,tx)
  with patch.object(c.shadow,'on_ground_sample',return_value=[])as ground:c.handle_request(0xc,self.stop_packet(role));self.assertEqual(ground.call_count,1)
  s.close();self.assertTrue(c.puppet_runtime.closed)
 def test_real_coordinator_d47_ground_poll_public_bootstrap_and_original_send_wrapper(self):
  from career_session import create_career_handlers
  from native_dungeon_runtime import MAPS
  from native_dungeon_damage import POLICY
  from npc_terrain import TerrainBridge
  f=session_fixture.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown)
  (f.root/'offline_dungeon_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))),encoding='utf8')
  role=dict(f.session.roles.roles[0],career=4,level=130,map_id=10011,map_x=1000,map_y=1000)
  save_roles(f.root/'offline_roles.json',[role]);terrain=TerrainBridge();terrain.bind(lambda *a,**kw:None)
  events=[];c=create_career_handlers(session_fixture.CANDIDATE,lambda *a,**kw:events.append((a,kw)),terrain=terrain)[0]
  f.login(c);f.select(c,role);c.profile['_description_semantics_enabled']=True
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
  replay=ReplaySession(session_fixture.CANDIDATE,[c],connection=tx);self.addCleanup(replay.close)
  loaded=struct.pack('>IIQQIIII',40,0xd47,1,role['actor_id'],0xd47,10011,0,0)
  replay.respond(loaded);self.assertFalse(c.shadow.created);self.assertIsNone(c.puppet_runtime.bridge)
  self.assertTrue(terrain.receive(dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(role['actor_id']),map_id=10011,
   position=[1000,1000,500,0],physical_position=[1000,1000,1000],z_factor=2)))
  packets=replay.poll_replies();native=[p for p in packets if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9]
  self.assertEqual(len(native),1,(c.scene_ready,c.profile.get('_description_semantics_enabled'),c.puppet_runtime.scene,events[-5:]));self.assertIsNotNone(c.puppet_bridge);self.assertIsNone(c.world_mobs)
  LocalServer._send_response(LocalServer.__new__(LocalServer),tx,native[0],replay,FrameReader())
  self.assertEqual(rx.recv(4096),wire(native[0]));context=c.puppet_runtime._snapshot()[2]
  self.assertIsNone(c.active[2].store.state.travel['location'])
  self.assertTrue(c.puppet_runtime.augment(context)['puppet']['pose_fresh']);old=c.shadow;oldscene=c.npcs.scene
  replay.respond(loaded);self.assertIs(c.shadow,old);self.assertEqual(c.npcs.scene,oldscene)

if __name__=='__main__':unittest.main()
