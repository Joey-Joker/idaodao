"""Actual Cast/ActionOwner/tempStore/socketpair;no client or true role IO."""
from pathlib import Path
import copy,json,socket,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_local_server import wire
import native_career_cast_bridge as cast
import native_career_image_runtime as runtime
from native_career_image_owner import ImageOwner,POLICY,NS,Sent
import native_yihua_mechanics as yh

class ImageOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self,gender=0,*,coordinated=False):
  profile=copy.deepcopy(self.profiles[9]);profile['_description_semantics_enabled']=True
  f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  f.c.role=dict(actor_id=e.actor,career=9,model=struct.pack('>I',gender).hex());f.c.session_nonce='actual-image-fixture'
  f.r.boss.update(owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='actual isolated original spawn direction fixture')
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
  if coordinated:
   from static import test_career_session_integration as fixture
   fixture_session=fixture.CareerSessionTests();fixture_session.setUp();self.addCleanup(fixture_session.tearDown)
   coordinator=fixture_session.session;coordinator.__dict__.update(vars(f.c));f.r.c=coordinator;f.c=coordinator;f.f.c=coordinator
  f.c.connection=tx
  ctx=_snapshot(f.r,dict(spell=0,observe_only=True));b=runtime.attach(f.r,e,tx,ctx,local_mapping_policy=POLICY)
  return f,e,b,tx,rx,ctx
 def route(self,f,e,b,root,flow=601,*,fail=False):
  original_prepare=cast.prepare_commit;original_installed=runtime.installed;captured=[];installed=[]
  def prepare(*args,**kw):
   q=original_prepare(*args,**kw);p=q.image if q is not None else None;captured.append(p)
   return q
  def observe_install(*args,**kw):
   result=original_installed(*args,**kw)
   if args[2]is not None:installed.append(result)
   return result
  with patch.object(cast,'prepare_commit',side_effect=prepare),patch.object(runtime,'installed',side_effect=observe_install):
   if fail:
    with patch.object(f.store,'_commit',side_effect=OSError('isolated image Store failure')):out=f.route(root,flow)
   else:out=f.route(root,flow)
  return captured[-1]if captured else None,installed,out
 def settle(self,f,e,p):
  if p is None:return None
  runtime.validate_store_draft(p,p.after_store_state);f.store._commit(p.after_store_state);return runtime.installed(f.r,e,p)
 def answer(self,f,p):
  for g in p.jobs:f.r.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**q,ok=True,physical_z=g.origin[2],wire_z=10)for q in g.points])
 def active(self,root=20003001,gender=0):
  f,e,b,tx,rx,ctx=self.start(gender);p,installed,_=self.route(f,e,b,root);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(installed);self.assertIsNone(b.augment(ctx).get('image'));self.answer(f,p)
  spawn=runtime.next_prepare(f.r,e);out=self.settle(f,e,spawn);self.assertEqual(len(out['packets']),1);self.assertIsNone(b.augment(ctx).get('image'))
  receipt=runtime.send_packet(f.r,e,tx,out['packets'][0]);self.assertEqual(rx.recv(4096),wire(out['packets'][0]));ack=runtime.next_prepare(f.r,e);self.assertEqual(ack.event,'transport');self.settle(f,e,ack)
  return f,e,b,tx,rx,ctx,p,spawn,receipt
 def test_actual_cast_ground_native_sendall_receipt_before_exists(self):
  f,e,b,tx,rx,ctx,p,spawn,receipt=self.active();image=b.augment(ctx)['image']
  self.assertTrue(image['identity_verified']);self.assertTrue(image['pose_fresh']);self.assertEqual(image['subject'],f.r.boss['actor']);self.assertNotEqual(image['actor'],image['subject']);self.assertEqual(image['actor']>>48,0x1f);self.assertFalse(image['client_observed']);self.assertIn('not native physics',image['position_policy']);self.assertEqual(image['parent_cast'],f'20003001:{e.generation}:601')
  self.assertEqual(spawn.after['entities']['dayin']['config'],49);self.assertEqual(image['position'][0],f.r.boss['physical'][0]-100);self.assertFalse(image['enemy_avatar_copied'])
 def test_real_cast_store_failure_never_installs_entity_or_outbox(self):
  f,e,b,tx,rx,ctx=self.start();before=copy.deepcopy((e.state,e.serial,e.generation,f.store.state));disk=f.store.path.read_bytes();p,installed,out=self.route(f,e,b,20003001,fail=True)
  self.assertFalse(installed);self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,e.generation,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(b.pending_outbox(),());self.assertIsNone(b.augment(ctx).get('image'))
  with self.assertRaises(ValueError):b.install_after_store(p,committed_store=f.store.state)
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_ground_store_failure_reuses_only_verified_geometry_no_spawn_or_ready(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);q=runtime.next_prepare(f.r,e);before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('ground Store fail')):
   with self.assertRaises(OSError):self.settle(f,e,q)
  self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(b.pending_outbox());self.assertIsNone(b.augment(ctx).get('image'))
  q=runtime.next_prepare(f.r,e);self.assertEqual(q.event,'poll');self.assertEqual(len(self.settle(f,e,q)['packets']),1)
 def test_failed_sendall_and_forged_receipt_cannot_make_exists(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);out=self.settle(f,e,runtime.next_prepare(f.r,e));tx.shutdown(socket.SHUT_WR)
  with self.assertRaises(OSError):runtime.send_packet(f.r,e,tx,out['packets'][0])
  self.assertIsNone(b.augment(ctx).get('image'))
  with self.assertRaises(ValueError):b.prepare_transport(dict(success=True))
  self.assertFalse(b._sent)
 def test_actual_transport_ack_store_failure_retains_one_success_receipt_no_resend(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);out=self.settle(f,e,runtime.next_prepare(f.r,e));packet=out['packets'][0];r=b.send_packet(tx,packet);rx.recv(4096);q=runtime.next_prepare(f.r,e)
  with patch.object(f.store,'_commit',side_effect=OSError('ack failed')):
   with self.assertRaises(OSError):self.settle(f,e,q)
  self.assertIsNone(b.augment(ctx).get('image'));self.assertIs(b.send_packet(tx,packet),r)
  with self.assertRaises(socket.timeout):rx.recv(4096)
  self.settle(f,e,runtime.next_prepare(f.r,e));self.assertTrue(b.augment(ctx)['image']['alive'])
 def test_five_seconds_expiry_no_stale_fact_actual_raw_zero_then_missing(self):
  f,e,b,tx,rx,ctx,*_=self.active();f.clock.advance(5.01);self.assertIsNone(b.augment(ctx).get('image'));p=runtime.next_prepare(f.r,e);self.assertEqual(p.after['entities']['dayin']['phase'],'removing');out=self.settle(f,e,p)
  packet=out['packets'][0];self.assertEqual(packet[44],0);r=b.send_packet(tx,packet);self.assertEqual(rx.recv(4096),wire(packet));self.settle(f,e,runtime.next_prepare(f.r,e));self.assertEqual(e.state[NS]['entities']['dayin']['phase'],'missing');self.assertIsNone(runtime.next_prepare(f.r,e))
 def test_three_genders_both_purposes_use_only_original_config_models(self):
  for gender in(0,1,2):
   f,e,b,tx,rx,ctx,p,spawn,r=self.active(20013001,gender);row=spawn.after['entities']['jieyu'];self.assertEqual((row['config'],row['index'],row['npc']),(51+gender*4,2,2290));self.assertEqual(b.augment(ctx)['image']['image_kind'],'mirror');self.assertFalse(b.augment(ctx)['image']['combo_inherited'])
 def test_dynamic_image_allocation_avoids_reserved_static_cooperator(self):
  import hashlib
  from types import SimpleNamespace
  from native_zhenwu_shadow import CareerPuppet
  f,e,b,tx,rx,ctx=self.start()
  f.c.shadow=CareerPuppet(f.c.role,lambda *a,**kw:None)
  reserved={actor for index,actor,config in f.c.shadow.bindings}
  self.assertFalse(f.c.shadow.created)
  original=hashlib.sha256;attempts=[]
  def collision(data=b''):
   if data.startswith(b"('LOCAL-yihua-image-rid'"):
    attempts.append(data)
    if len(attempts)==1:
     return SimpleNamespace(digest=lambda:(next(iter(reserved))&0xffffffffffff).to_bytes(6,'big')+bytes(26))
   return original(data)
  with patch('native_career_image_owner.hashlib.sha256',side_effect=collision):
   actor=b._allocate(dict(entities={}),'dayin','reserved-slot-collision')
  self.assertEqual(len(attempts),2)
  self.assertNotIn(actor,reserved)
  self.assertEqual(actor>>48,0x1f)
 def test_subject_replaced_dead_scene_and_connection_invalidate_fact(self):
  f,e,b,tx,rx,ctx,*_=self.active();original=f.r.boss;f.r.boss=copy.deepcopy(original);self.assertIsNone(b.augment(ctx).get('image'));p=runtime.next_prepare(f.r,e);self.assertEqual(p.after['entities']['dayin']['phase'],'removing');f.r.boss=original;f.c.session_nonce='foreign'
  with self.assertRaises(ValueError):b.augment(ctx)
 def test_bad_or_missing_native_ground_never_fabricates_position(self):
  for mode in('timeout','scene','nan','step'):
   f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);g=p.jobs[0]
   if mode=='timeout':f.clock.advance(1.6)
   elif mode=='scene':f.r.terrain.results[g.ticket]['scene']='f'*32
   elif mode=='nan':f.r.terrain.results[g.ticket]['points'][2]['physical_z']=float('nan')
   else:f.r.terrain.results[g.ticket]['points'][2]['physical_z']+=81
   q=runtime.next_prepare(f.r,e);self.assertFalse(q.packets);self.assertTrue(q.unexecuted_deferred);self.settle(f,e,q);self.assertIsNone(b.augment(ctx).get('image'));self.assertFalse(b.pending_outbox())
 def test_unknown_behind_facing_keeps_original_cast_and_explicit_unexecuted(self):
  f,e,b,tx,rx,ctx=self.start();f.r.boss.pop('owned_facing_verified');p,installed,out=self.route(f,e,b,20003001);self.assertTrue(e.last_result['accepted']);self.assertFalse(p.handled_actions);self.assertTrue(p.unexecuted_deferred);self.assertIsNone(b.augment(ctx).get('image'));self.assertFalse(b._jobs)
 def test_disjoint_namespace_merge_and_draft_tamper_rejects(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);q=runtime.next_prepare(f.r,e);e.state['other_owner']={'lease':7};self.settle(f,e,q);self.assertEqual(e.state['other_owner'],{'lease':7})
  r=b.send_packet(tx,b.pending_outbox()[0]);rx.recv(4096);q=runtime.next_prepare(f.r,e);q.after['entities']['dayin']['until']+=10
  with self.assertRaises(ValueError):b.validate(q)
 def test_unknown_source_mapping_and_foreign_actor_cannot_request_image(self):
  f,e,b,tx,rx,ctx=self.start()
  with self.assertRaises(ValueError):b.prepare_source(dict(kind='delegate_mechanic',feature='jieyu.create_image'))
  with self.assertRaises(ValueError):ImageOwner(f.r,e,tx,ctx,local_mapping_policy='original recovered')
  f.c.role['career']=4
  with self.assertRaises(ValueError):b.prepare_poll()
 def test_real_fact_satisfies_yihua_own_image_tick_without_faking_subject(self):
  f,e,b,tx,rx,ctx,*_=self.active();facts=b.augment(dict(ctx,root=0,flow=0,generation=e.generation,ordinal=1,event_id='image-own-tick',now=f.clock(),accepted=True))
  plan=yh.evaluate('tick',e.profile,e.state,facts);after=plan.install(e.state);self.assertEqual(after['career_semantics']['9']['statuses']['dayin']['image'],facts['image']['actor'])
 def test_native_remove_all_and_original_socket_receipt_not_foreign_connection(self):
  f,e,b,tx,rx,ctx,*_=self.active();p=b.prepare_remove();self.settle(f,e,p);self.assertIsNone(b.augment(ctx).get('image'))
  with self.assertRaises(ValueError):b.send_packet(rx,b.pending_outbox()[0])
  r=b.send_packet(tx,b.pending_outbox()[0]);rx.recv(4096);self.settle(f,e,b.prepare_transport(r));self.assertFalse(b.pending_outbox());self.assertEqual(e.state[NS]['entities']['dayin']['phase'],'missing')
 def test_slow_original_store_never_emits_expired_spawn(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);q=runtime.next_prepare(f.r,e);runtime.validate_store_draft(q,q.after_store_state);f.store._commit(q.after_store_state);f.clock.advance(5.01)
  out=runtime.installed(f.r,e,q);self.assertFalse(out['packets']);self.assertTrue(out['expired_spawn_dropped']);self.assertFalse(b.pending_outbox());self.assertIsNone(b.augment(ctx).get('image'))
 def test_delayed_prewrite_and_removal_delivery_expiry_do_not_extend_or_lose_cleanup(self):
  f,e,b,tx,rx,ctx,*_=self.active();f.clock.advance(5.01);p=runtime.next_prepare(f.r,e);self.settle(f,e,p);first=b.pending_outbox()[0];f.clock.advance(5.01)
  q=runtime.next_prepare(f.r,e);self.assertEqual(q.after['entities']['dayin']['phase'],'removing');self.assertTrue(q.packets);self.settle(f,e,q);self.assertTrue(b.pending_outbox());self.assertIsNone(b.augment(ctx).get('image'))
 def test_original_connection_real_local_server_emit_and_no_fake_scene_reset(self):
  from native_local_server import LocalServer
  import threading
  f,e,b,tx,rx,ctx=self.start();server=LocalServer.__new__(LocalServer);server.lock=threading.Lock();server.log_path=Path(f.f.tmp.name)/'image_emit.jsonl';f.r.emit=server.emit
  self.route(f,e,b,20003001);record=next(json.loads(x)for x in server.log_path.read_text(encoding='utf8').splitlines()if 'career_image_lifecycle_committed'in x);self.assertIn('source_event',record)
  with self.assertRaises(ValueError):b.prepare_reset()
  q=b.prepare_reset(old_scene_released_owner_verified=True);self.settle(f,e,q);self.assertFalse(e.state[NS]['entities']);self.assertIsNone(b.augment(ctx).get('image'))
 def test_real_tick_store_and_coordinator_original_local_server_single_send_path(self):
  import native_career_tick_owner as tick
  from native_local_server import LocalServer,ReplaySession,FrameReader
  from static.test_career_session_integration import CANDIDATE
  f,e,b,tx,rx,ctx=self.start(coordinated=True);p,_,_=self.route(f,e,b,20003001);self.answer(f,p)
  first=tick.prepare(e);self.assertEqual(first.image.event,'poll')
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writer:packets=tick.commit(first);self.assertEqual(writer.call_count,1)
  packet=next(x for x in packets if b.owns_packet(x));session=ReplaySession(CANDIDATE,[f.c],connection=tx)
  server=LocalServer.__new__(LocalServer);server._send_response(tx,packet,session,FrameReader());self.assertEqual(rx.recv(4096),wire(packet));self.assertIsNone(b.augment(ctx).get('image'))
  server._send_response(tx,packet,session,FrameReader())
  with self.assertRaises(socket.timeout):rx.recv(4096)
  f.clock.advance(1.01);second=tick.prepare(e);self.assertEqual(second.image.event,'transport')
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writer:tick.commit(second);self.assertEqual(writer.call_count,1)
  image=b.augment(ctx)['image'];self.assertTrue(image['alive']);self.assertEqual(image['until'],105.)
 def test_real_tick_io_failure_does_not_make_native_outbox_or_promote_image(self):
  import native_career_tick_owner as tick
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);self.answer(f,p);first=tick.prepare(e);before=copy.deepcopy((f.store.state,e.state));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual tick Store unavailable')):
   with self.assertRaises(OSError):tick.commit(first)
  self.assertEqual((f.store.state,e.state),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(b.pending_outbox());self.assertIsNone(b.augment(ctx).get('image'))
  packets=tick.commit(tick.prepare(e));self.assertTrue(any(b.owns_packet(x)for x in packets))
 def test_actual_entity_scene_reset_drops_old_owner_without_old_scene_wire(self):
  from native_career_entity_runtime import reset,poll_packets
  f,e,b,tx,rx,ctx,*_=self.active();reset(f.c);self.assertIsNone(f.c.career_image_owner);self.assertEqual(poll_packets(f.c),[])
  f.c.npcs.scene='b'*32;e.state=None;e.scope=None
  with self.assertRaises(ValueError):b.pending_outbox()
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_mutating_inner_ground_point_cannot_be_acknowledged_as_original_geometry(self):
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001);g=p.jobs[0];g.points[1]['x']+=1;self.answer(f,p);q=runtime.next_prepare(f.r,e)
  self.assertFalse(q.packets);self.assertTrue(q.unexecuted_deferred);self.assertIn('points changed',q.unexecuted_deferred[0]['reason']);self.assertIsNone(b.augment(ctx).get('image'))

if __name__=='__main__':unittest.main()
