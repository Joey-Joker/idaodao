"""Real socketpair sendall + actual native Entry/temporary PurchaseStore.
No running game,process observation or true character saves.
"""
from pathlib import Path
import copy,socket,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_zhenwu_shadow import CareerPuppet
from native_entry_runtime import _snapshot
from native_career_puppet_bridge import PuppetBridge
from native_local_server import wire
import native_tangmen_mechanics as tm

class PuppetBridgeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self):
  f=audit.RouteCase(self.profiles[4]);self.addCleanup(f.close);e=f.skills.entry_skills
  f.c.role=dict(actor_id=e.actor,career=4,model='00000000');f.c.session_nonce='actual-fixture-session'
  f.c.shadow=CareerPuppet(f.c.role,lambda *a,**kw:self.fail('Early legacy puppet emit'))
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.1)
  ctx=_snapshot(f.r,dict(spell=14110001,observe_only=True));ctx.update(root=14110001,flow=77,event_id='cast:77',now=f.clock(),generation=e.generation+1,ordinal=0,phase=14110001)
  b=PuppetBridge(f.r,e,tx,ctx,legacy_ground_disabled=True);return f,e,b,tx,rx,ctx
 def commit(self,f,b,p,name='commit'):
  b.validate_store_draft(p,p.after_store_state);f.store._commit(p.after_store_state)
  return b.install_after_store(p,committed_store=f.store.state,store_commit_id=name+':'+p.token)
 def ready(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('ground1');out=self.commit(f,b,p);packet=out['packets'][0]
  self.assertIsNone(b.augment(ctx).get('puppet'));r=b.send_packet(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
  q=b.prepare_transport(r);self.commit(f,b,q);return f,e,b,tx,rx,ctx
 def placement(self,f,b,ctx):
  pos=tuple(ctx['position']);dest=(pos[0]+500,pos[1],pos[2],pos[3]);j=b.begin_placement(dest,ctx)
  self.assertIsNone(b.poll_placement(j));f.f.terrain.results[j.ticket]=dict(scene=b.scope[2],points=[dict(**p,ok=True,physical_z=pos[2],wire_z=f.f.terrain.wire_z)for p in j.points])
  proof=b.poll_placement(j);return proof,b.augment(ctx,placement=proof)
 def test_original_initialization_actual_sendall_before_ready_and_no_native_ack_claim(self):
  f,e,b,tx,rx,ctx=self.ready();snap=b.augment(ctx)['puppet'];self.assertTrue(snap['pose_fresh']);self.assertEqual(snap['mode'],'following')
  self.assertEqual(tuple(snap['position']),tuple(ctx['position']));self.assertFalse(snap['client_physics_observed']);self.assertIn('not native physics ACK',snap['position_policy'])
 def test_initialize_store_failure_changes_no_created_state_disk_or_packets(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('ground1');before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('isolated failure')):
   with self.assertRaises(OSError):self.commit(f,b,p)
  self.assertEqual(e.state,before);self.assertFalse(f.c.shadow.created);self.assertEqual(f.store.path.read_bytes(),disk)
  with self.assertRaises(ValueError):b.install_after_store(p,committed_store=f.store.state,store_commit_id='fake')
  with self.assertRaises(ValueError):b.send_packet(tx,p.plan.packets[0])
 def test_failed_sendall_cannot_mark_ready_or_forge_transport_success(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');out=self.commit(f,b,p);tx.shutdown(socket.SHUT_WR)
  with self.assertRaises(OSError):b.send_packet(tx,out['packets'][0])
  self.assertIsNone(b.augment(ctx).get('puppet'))
  with self.assertRaises((ValueError,AttributeError)):b.prepare_transport(dict(success=True))
 def test_real_placement_and_cast_cost_proposal_share_one_store_then_transport_ready(self):
  f,e,b,tx,rx,ctx=self.ready();proof,facts=self.placement(f,b,ctx)
  facts['accepted']=True;plan=tm.evaluate('cast',e.profile,e.state,facts);state=plan.install(e.state)
  p=b.prepare_actions(plan.actions,facts,state,placement=proof);self.assertEqual(facts['puppet']['position'][2],1000)
  before=copy.deepcopy(f.store.state.powers);draft=copy.deepcopy(p.after_store_state);draft.powers[1]=(before[1][0]-1,before[1][1])
  b.validate_store_draft(p,draft);f.store._commit(draft);out=b.install_after_store(p,committed_store=f.store.state,store_commit_id='placement')
  pending=b.augment(ctx)['puppet'];self.assertFalse(pending['pose_fresh']);self.assertFalse(pending['arrived'])
  packet=out['packets'][0];r=b.send_packet(tx,packet);self.assertEqual(rx.recv(4096),wire(packet));q=b.prepare_transport(r);self.commit(f,b,q)
  snap=b.augment(ctx)['puppet'];self.assertEqual(snap['mode'],'placed');self.assertTrue(snap['arrived']);self.assertEqual(tuple(snap['position']),proof.physical)
  self.assertEqual(f.store.state.powers[1][0],before[1][0]-1)
 def test_successful_send_but_ack_store_failure_retains_retryable_sealed_receipt(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');out=self.commit(f,b,p);r=b.send_packet(tx,out['packets'][0]);rx.recv(4096);q=b.prepare_transport(r)
  with patch.object(f.store,'_commit',side_effect=OSError('ack save failure')):
   with self.assertRaises(OSError):self.commit(f,b,q)
  self.assertIsNone(b.augment(ctx).get('puppet'));q=b.prepare_transport(r);self.commit(f,b,q);self.assertTrue(b.augment(ctx)['puppet']['pose_fresh'])
  with self.assertRaises(ValueError):b.prepare_transport(r)
 def test_foreign_connection_scene_puppet_or_stale_receipt_rejected(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');out=self.commit(f,b,p)
  with self.assertRaises(ValueError):b.send_packet(rx,out['packets'][0])
  r=b.send_packet(tx,out['packets'][0]);rx.recv(4096);f.clock.advance(5.01)
  with self.assertRaises(ValueError):b.prepare_transport(r)
  f.c.npcs.scene='f'*32
  with self.assertRaises(ValueError):b.augment(ctx)
 def test_ground_proof_no_unknown_fake_forward_destination_and_invalid_steps(self):
  f,e,b,tx,rx,ctx=self.ready();pos=ctx['position']
  with self.assertRaises(ValueError):b.begin_placement((pos[0]+2201,*pos[1:]),ctx)
  proof,facts=self.placement(f,b,ctx);bad=dict(facts,flow=78)
  with self.assertRaises(ValueError):b.augment(bad,placement=proof)
  f.f.terrain.point=(f.f.terrain.point[0]+61,*f.f.terrain.point[1:])
  with self.assertRaises(ValueError):b.augment(ctx,placement=proof)
 def test_transient_merge_preserves_other_owners_and_sameStore_receipt_required(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');cur=copy.deepcopy(e.state)if e.state is not None else{};cur['other_owner']=7
  self.assertEqual(b.merge_state(p,cur)['other_owner'],7)
  with self.assertRaises(ValueError):b.validate_store_draft(p,f.store.state)
 def test_legacy_ground_path_requires_explicit_main_owner_switch(self):
  f,e,b,tx,rx,ctx=self.start()
  with self.assertRaisesRegex(ValueError,'disable old'):PuppetBridge(f.r,e,tx,ctx)

 def test_ground_bootstrap_preserves_entry_namespace_and_regular_walk_does_not_write(self):
  f,e,b,tx,rx,ctx=self.ready();disk=f.store.path.read_bytes();state=copy.deepcopy(e.state)
  self.assertEqual(e.scope,b.scope);self.assertEqual(e.fresh_state(b.scope),e.state)
  self.assertIsNone(b.prepare_ground('unrelated-walk'));self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(e.state,state)
 def test_remove_native_raw0_only_ready_after_original_transport_and_no_immunity_created(self):
  f,e,b,tx,rx,ctx=self.ready();p=b.prepare_remove('remove');out=self.commit(f,b,p)
  self.assertFalse(out['ready']);self.assertFalse(f.c.shadow.created)
  r=b.send_packet(tx,out['packets'][0]);rx.recv(4096);q=b.prepare_transport(r);out=self.commit(f,b,q)
  self.assertFalse(out['ready']);self.assertEqual(b.augment(ctx)['puppet']['mode'],'missing')
  self.assertNotIn('self_substitute',str(e.state))
 def test_pending_expiry_requires_resync_not_stale_ready_and_old_packet_unusable(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');out=self.commit(f,b,p);packet=out['packets'][0]
  self.assertIsNone(b.prepare_ground('walk-before-send'))
  f.clock.advance(5.01);p=b.prepare_tick('expired');out=self.commit(f,b,p)
  self.assertFalse(out['ready'])
  with self.assertRaises(ValueError):b.send_packet(tx,packet)
  p=b.prepare_ground('resync');self.assertEqual(p.event,'resync_existing');self.assertTrue(p.plan.packets)
 def test_placement_delivery_feeds_actual_pure_arrival_tick_and_clears_pending(self):
  f,e,b,tx,rx,ctx=self.ready();proof,facts=self.placement(f,b,ctx);facts['accepted']=True
  plan=tm.evaluate('cast',e.profile,e.state,facts);p=b.prepare_actions(plan.actions,facts,plan.install(e.state),placement=proof)
  out=self.commit(f,b,p);r=b.send_packet(tx,out['packets'][0]);rx.recv(4096);self.commit(f,b,b.prepare_transport(r))
  facts=b.augment(dict(ctx,event_id='tick:arrival',ordinal=1));tick=tm.evaluate('tick',e.profile,e.state,facts)
  after=tick.install(e.state);self.assertNotIn('placement_pending',after['career_semantics']['4']['statuses']);self.assertIn('puppet_placed',after['career_semantics']['4']['statuses'])
 def test_new_scene_fresh_original_shadow_and_explicit_release_rebase(self):
  f,e,b,tx,rx,ctx=self.ready();old=b;f.c.npcs.scene='b'*32;ctx=dict(ctx,scope=(b.scope[0],b.scope[1],'b'*32,b.scope[3]))
  f.c.shadow=CareerPuppet(f.c.role,lambda *a,**kw:None);new=PuppetBridge(f.r,e,tx,ctx,legacy_ground_disabled=True)
  with self.assertRaises(ValueError):new.prepare_ground('old-scope-without-reset')
  with self.assertRaises(ValueError):new.prepare_reset_scene('release-not-proved')
  p=new.prepare_reset_scene('newscene',old_scene_released_owner_verified=True);self.commit(f,new,p)
  self.assertEqual(e.scope,new.scope);self.assertFalse(new.augment(ctx).get('puppet'));self.assertEqual(new.pending_outbox(),())
  self.assertEqual(new.prepare_ground('newscene-init').event,'initialize')
  with self.assertRaises(ValueError):old.pending_outbox()
 def test_placement_reply_wrong_scene_nan_and_step_rejected(self):
  for mode in('scene','nan','step'):
   f,e,b,tx,rx,ctx=self.ready();pos=ctx['position'];dest=(pos[0]+500,*pos[1:]);j=b.begin_placement(dest,ctx)
   a=dict(scene=b.scope[2],points=[dict(**p,ok=True,physical_z=pos[2],wire_z=10)for p in j.points])
   if mode=='scene':a['scene']='x'*32
   elif mode=='nan':a['points'][1]['physical_z']=float('nan')
   else:a['points'][1]['physical_z']+=81
   f.f.terrain.results[j.ticket]=a
   with self.assertRaises(ValueError):b.poll_placement(j)

 def test_transport_retry_does_not_resend_successful_packet_or_mint_new_receipt(self):
  f,e,b,tx,rx,ctx=self.start();out=self.commit(f,b,b.prepare_ground('g'));packet=out['packets'][0]
  self.assertTrue(b.owns_packet(packet));r=b.send_packet(tx,packet);rx.recv(4096)
  self.assertIs(b.send_packet(tx,packet),r)
  with self.assertRaises(socket.timeout):rx.recv(4096)
  self.commit(f,b,b.prepare_transport(r));self.assertFalse(b.owns_packet(packet))
 def test_sealed_proposal_mutation_and_foreign_original_shadow_rejected(self):
  f,e,b,tx,rx,ctx=self.start();p=b.prepare_ground('g');p.state['foreign']=True
  with self.assertRaises(ValueError):b.validate(p)
  f.c.shadow=CareerPuppet(f.c.role,lambda *a,**kw:None)
  with self.assertRaises(ValueError):b.prepare_ground('g2')
 def test_public_scope_initialize_uses_actual_store_replacement_and_no_fake_private_journal(self):
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.1)
  # Actual public runtime has its own sample guard; use it,not a private fake active flag.
  from static.combat import test_entry_world as pub
  from native_entry_world import snapshot
  pub.WorldEntryTests.setUpClass();wfix=pub.WorldEntryTests();wfix.setUp();self.addCleanup(wfix.doCleanups)
  w=wfix.w;wfix.c.profile=copy.deepcopy(self.profiles[4]);wfix.skills.profile=wfix.c.profile;wfix.skills.entry_skills.profile=wfix.c.profile
  wfix.c.role=dict(actor_id=wfix.skills.entry_skills.actor,career=4,model='00000000');wfix.c.session_nonce='public-real-session';wfix.c.shadow=CareerPuppet(wfix.c.role,lambda *a,**kw:None)
  e=wfix.skills.entry_skills;ctx=snapshot(w,dict(spell=14110001,observe_only=True));b=PuppetBridge(w,e,tx,ctx,legacy_ground_disabled=True)
  p=b.prepare_ground('public');before=copy.deepcopy(w.store.state.travel);b.validate_store_draft(p,p.after_store_state)
  with self.assertRaises(ValueError):b.install_after_store(p,committed_store=w.store.state,store_commit_id='no-replacement')
  w.store._commit(p.after_store_state);out=b.install_after_store(p,committed_store=w.store.state,store_commit_id='public-commit')
  self.assertEqual(w.store.state.travel,before);r=b.send_packet(tx,out['packets'][0]);rx.recv(4096);q=b.prepare_transport(r)
  w.store._commit(q.after_store_state);b.install_after_store(q,committed_store=w.store.state,store_commit_id='public-ack')
  self.assertTrue(b.augment(ctx)['puppet']['pose_fresh'])

if __name__=='__main__':unittest.main()


