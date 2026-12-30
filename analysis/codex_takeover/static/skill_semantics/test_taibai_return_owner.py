"""Actual Pojun forward/default/tempStore -> freshpose/fourground return Tick."""
import copy,socket,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
import native_taibai_return_owner as owner

class ReturnOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,group=owner.GROUP,connection=None,*,save_delay=0):
  p=dict(copy.deepcopy(self.profiles[1]),_description_semantics_enabled=True,_knack_deco_groups=[]if group is None else[group],deco_ids=[]if group is None else expand_groups([group]))
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.r.c.connection=connection;b=f.f.terrain.point
  f.r.boss['physical']=(b[0]+500,*b[1:]);f.r.boss['wire']=(b[0]+500,b[1],f.f.terrain.wire_z,b[3]);f._answered_ground=set()
  commit=f.store._commit
  def save(draft):
   commit(draft)
   f.clock.advance(save_delay)
  with patch.object(f.store,'_commit',side_effect=save):f.route(owner.ROOT,1710)
  self.assertTrue(e.last_result['accepted'],e.last_result);return f,e
 def ground(self,f,case=None):
  for q in f.f.terrain.calls:
   if q['id']in f._answered_ground:continue
   f._answered_ground.add(q['id']);f.f.terrain.results[q['id']]=dict(scene='b'*32 if case=='scene'else q['scene'],points=[dict(**p,ok=case!='obstacle',physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
 def step(self,f,seconds=.01,answer=True):
  if answer:self.ground(f)
  f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def forward(self,connection=None):
  f,e=self.ready(connection=connection);origin=f.f.terrain.point;f.r.accepted(f.skills.poll_replies());self.assertTrue(f.f.terrain.calls)
  self.step(f);s=getattr(e,owner.ATTR);self.assertIsNotNone(s.forward);self.assertTrue(s.forward.motion.bridge.service.installed.get(s.forward.motion.proposal.token));self.assertTrue(s.forward.motion.proposal.receipt in e.state['status']['career_motion_receipts'])
  return f,e,s,origin
 def observed(self,connection=None):
  f,e,s,origin=self.forward(connection);end=s.forward.motion.proposal.path[-1]
  # Explicit fixture input returned by the actual native sample API. The
  # owner does NOT set movement/arrival on issuance or change persistedpose.
  f.f.terrain.point=(end[0],end[1],origin[2],end[3]);f.clock.now=s.forward.due+.00001
  return f,e,s,origin
 def ready_return(self,connection=None):
  f,e,s,origin=self.observed(connection);hp=f.r.boss['hp'];disk=f.store.path.read_bytes();f.r.accepted(f.skills.poll_replies());self.assertIsNotNone(s.job);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),disk);self.ground(f);f.clock.advance(.01);return f,e,s,origin
 def test_actual_forward_then_freshnativepose_return_original4point_oneTickStore_noDPSfee(self):
  f,e,s,origin=self.ready_return();before=copy.deepcopy((f.r.boss['hp'],f.r.rng.getstate(),f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',wraps=f.store._commit)as save:raw=f.skills.poll_replies();self.assertEqual(save.call_count,1)
  self.assertTrue(s.done);self.assertTrue(raw);self.assertEqual((f.r.boss['hp'],f.r.rng.getstate(),f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(s.prepared.path[-1][:2],origin[:2]);self.assertEqual(len(s.prepared.path),4);self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
  result=f.r.accepted(raw);self.assertIn(s.prepared.packet,result);self.assertEqual(f.r.boss['hp'],before[0]);self.assertEqual(e.authorize(s.prepared.packet),None)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==owner.ROOT]),1)
  self.assertEqual(len([v for k,v in f.events if k=='career_taibai_return_committed']),1)
 def test_clock_and_forward_visual_alone_never_imply_native_displacement_or_return(self):
  f,e,s,origin=self.forward();disk=f.store.path.read_bytes();f.clock.now=s.forward.due+.00001;raw=f.skills.poll_replies()
  self.assertFalse(s.done);self.assertIsNone(s.job);self.assertEqual(f.f.terrain.point,origin);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse([p for p in raw if owner.accepted(f.r,p)])
 def test_slow_paid_cast_keeps_forward_damage_and_return(self):
  f,e=self.ready(save_delay=6);origin=f.f.terrain.point;hp=f.r.boss['hp'][0]
  f.r.accepted(f.skills.poll_replies());self.step(f)
  s=getattr(e,owner.ATTR);self.assertIsNotNone(s.forward,f.events[-10:]);self.assertLess(f.r.boss['hp'][0],hp)
  self.finish_after_forward(f,s,origin)

 def test_late_forward_ground_preserves_return_delay(self):
  f,e=self.ready();origin=f.f.terrain.point;hp=f.r.boss['hp'][0]
  f.r.accepted(f.skills.poll_replies());self.assertTrue(f.f.terrain.calls);self.step(f,.9)
  s=getattr(e,owner.ATTR);self.assertIsNotNone(s.forward,f.events[-10:]);self.assertLess(f.r.boss['hp'][0],hp)
  self.finish_after_forward(f,s,origin)

 def test_forward_progress_requeries_only_remaining_ground_and_returns_to_original_cast(self):
  f,e=self.ready();origin=f.f.terrain.point;hp=f.r.boss['hp'][0]
  f.r.accepted(f.skills.poll_replies())
  first,=f.f.terrain.calls
  original,=e._career_motion_bridge.service.jobs.values()
  f.f.terrain.point=(origin[0]+1000,*origin[1:])
  self.step(f)
  _,remaining=f.f.terrain.calls
  self.assertNotEqual(first['id'],remaining['id'])
  self.assertEqual([q['x']-origin[0] for q in remaining['points']],[1000,1233,1467,1700])
  self.assertEqual(first['points'][-1],remaining['points'][-1])
  s=getattr(e,owner.ATTR)
  self.assertIsNone(s.forward);self.assertEqual(f.r.boss['hp'][0],hp)
  self.step(f)
  forward=s.forward.motion.proposal
  self.assertEqual(forward.job.requeries,1)
  self.assertEqual(forward.job.commit_deadline,original.commit_deadline)
  self.assertEqual(forward.path[0][:2],f.f.terrain.point[:2])
  self.assertEqual(forward.path[-1][:2],(origin[0]+1700,origin[1]))
  self.assertLess(f.r.boss['hp'][0],hp)
  paid_hp=f.r.boss['hp']
  f.f.terrain.point=(*forward.path[-1][:2],*origin[2:])
  self.step(f,.05,False)
  self.assertIsNotNone(s.job);self.assertFalse(s.done)
  f.clock.now=s.forward.due
  self.step(f)
  self.assertTrue(s.done);self.assertEqual(s.prepared.path[-1][:2],origin[:2])
  self.assertEqual(f.r.boss['hp'],paid_hp)
  self.assertEqual(sum(k=='career_taibai_return_committed' for k,v in f.events),1)

 def test_forward_progress_rejects_lateral_drift_reverse_and_overrun(self):
  from native_career_motion_bridge import errors
  for dx,dy in ((1000,61),(-1000,0),(1701,0)):
   with self.subTest(dx=dx,dy=dy):
    f,e=self.ready();terrain=f.f.terrain;origin=terrain.point;hp=f.r.boss['hp']
    f.r.accepted(f.skills.poll_replies())
    terrain.point=(origin[0]+dx,origin[1]+dy,*origin[2:])
    self.step(f)
    self.assertIn('Motion rebase actual pose changed',[v['error']for v in errors(e)])
    self.assertIsNone(getattr(e,owner.ATTR).forward)
    self.assertEqual(len(terrain.calls),1);self.assertEqual(f.r.boss['hp'],hp)
    self.assertNotIn('career_motion_issued',e.state['status'])
    self.doCleanups()

 def test_forward_progress_fresh_ground_must_pass_before_hit(self):
  f,e=self.ready();terrain=f.f.terrain;origin=terrain.point;hp=f.r.boss['hp']
  f.r.accepted(f.skills.poll_replies())
  terrain.point=(origin[0]+1000,*origin[1:])
  self.step(f)
  self.assertEqual(len(terrain.calls),2)
  self.ground(f,'obstacle');self.step(f)
  self.assertIsNone(getattr(e,owner.ATTR).forward)
  self.assertEqual(f.r.boss['hp'],hp)
  self.assertNotIn('career_motion_issued',e.state['status'])

 def finish_after_forward(self,f,s,origin):
  committed_at=f.clock();hp=f.r.boss['hp'];end=s.forward.motion.proposal.path[-1]
  f.f.terrain.point=((origin[0]+end[0])//2,origin[1],origin[2],end[3])
  self.step(f,.1);self.assertEqual(len(f.f.terrain.calls),1)
  f.f.terrain.point=(*end[:2],origin[2],end[3])
  disk=f.store.path.read_bytes()
  self.step(f,.05,False);self.assertEqual(len(f.f.terrain.calls),2)
  self.assertIsNotNone(s.job);self.assertFalse(s.done)
  job=s.job
  self.assertAlmostEqual(s.forward.due,committed_at+.8)
  self.assertIn(job.ticket,[q['id']for q in f.f.terrain.calls]);self.assertEqual(len(job.points),4)
  self.step(f,.64);self.assertFalse(s.done);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.now=s.forward.due
  result=f.r.accepted(f.skills.poll_replies())
  self.assertTrue(s.done);self.assertEqual(s.job.ticket,job.ticket);self.assertEqual(len(f.f.terrain.calls),2)
  self.assertIn(s.prepared.packet,result);self.assertEqual(s.prepared.path[-1][:2],origin[:2]);self.assertEqual(f.r.boss['hp'],hp)
  self.assertEqual(len([v for k,v in f.events if k=='career_taibai_return_committed']),1)

 def test_changed_native_pose_discards_prefetched_return_geometry(self):
  f,e,s,origin=self.forward();end=s.forward.motion.proposal.path[-1]
  f.f.terrain.point=(*end[:2],origin[2],end[3])
  self.step(f,.15,False);early=s.job
  self.ground(f)
  corrected=(end[0],end[1]+30,origin[2],end[3])
  f.f.terrain.point=corrected
  f.clock.now=s.forward.due
  f.r.accepted(f.skills.poll_replies())
  self.assertFalse(s.done);self.assertNotEqual(s.job.ticket,early.ticket)
  self.assertEqual(s.job.begin['physical_position'],corrected[:3])
  self.assertIn(s.job.ticket,[q['id']for q in f.f.terrain.calls])
  self.step(f)
  self.assertTrue(s.done)
  self.assertEqual(s.prepared.physical_path[0],corrected)
  self.assertEqual(s.prepared.path[-1][:2],origin[:2])

 def test_return_paid_before_cutoff_finishes_when_save_crosses_cutoff(self):
  f,e,s,origin=self.observed();f.clock.now=s.forward.until-.2
  f.r.accepted(f.skills.poll_replies());self.assertIsNotNone(s.job);self.ground(f);f.clock.advance(.01)
  commit=f.store._commit;hp=f.r.boss['hp'];powers=copy.deepcopy(f.effect.powers)
  def save(draft):
   commit(draft)
   f.clock.advance(.25)
  with patch.object(f.store,'_commit',side_effect=save)as writes:raw=f.skills.poll_replies()
  self.assertEqual(writes.call_count,1);self.assertTrue(s.done);self.assertIn(s.prepared.packet,f.r.accepted(raw))
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers,powers)
  self.assertEqual(len([v for k,v in f.events if k=='career_taibai_return_committed']),1)
 def test_return_store_io_preserves_exact_ground_job_and_source_then_retry_once(self):
  f,e,s,origin=self.ready_return();before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes();motion=s.prepared
  with patch.object(f.store,'_commit',side_effect=OSError('actual original return Tick')):self.assertEqual(f.skills.poll_replies(),[])
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(s.done)
  f.clock.advance(.01);raw=f.skills.poll_replies();self.assertTrue(s.done);self.assertIn(s.prepared.packet,raw);self.assertEqual(len([v for k,v in f.events if k=='career_taibai_return_committed']),1)
 def test_wrong_scene_or_obstacle_original_ground_never_commits_return(self):
  for kind in('scene','obstacle'):
   with self.subTest(kind=kind):
    f,e,s,origin=self.observed();f.r.accepted(f.skills.poll_replies());self.ground(f,kind);disk=f.store.path.read_bytes();self.step(f,.01,False);self.assertFalse(s.done);self.assertEqual(f.store.path.read_bytes(),disk)
 def test_nonce_profile_newcast_scope_expiry_revoke_pending_return(self):
  for kind in('nonce','scope','expiry','newcast','profile'):
   with self.subTest(kind=kind):
    f,e,s,origin=self.observed();f.r.accepted(f.skills.poll_replies());self.ground(f);before=f.r.boss['hp']
    if kind=='nonce':f.r.c.session_nonce='next-nonce'
    elif kind=='scope':f.r.c.npcs.scene='b'*32
    elif kind=='expiry':f.clock.now=s.forward.until+.001
    elif kind=='newcast':f.route(16102001,1711);self.assertTrue(e.last_result['accepted'],e.last_result)
    elif kind=='profile':e.profile['_test_source_mutation']=True;e.profile['fight'][2]+=1
    self.step(f);self.assertFalse(s.done);self.assertEqual(f.r.boss['hp'],before)
 def test_pending_geometry_requotes_real_incoming_hp_rng_and_namespace_without_old_restore(self):
  f,e,s,origin=self.observed();f.r.accepted(f.skills.poll_replies());old=s.job;self.ground(f);f.clock.advance(1.05)
  # Registered ordinaryNPC source,not a fake player. The actual original
  # _attack owner performs HP/Entry/effects/Store/RNG changes during wait.
  pos=f.f.terrain.point;f.r.boss['physical']=(pos[0]-100,*pos[1:]);f.r.boss['wire']=(pos[0]-100,pos[1],f.f.terrain.wire_z,pos[3]);before=f.store.state.powers[0]
  f.r._attack(pos);self.assertLess(f.store.state.powers[0][0],before[0]);expected=copy.deepcopy((f.store.state.powers,f.r.rng.getstate(),f.effect.powers))
  raw=f.skills.poll_replies();self.assertTrue(s.done);self.assertIn(s.prepared.packet,raw);self.assertIsNot(s.job,old);self.assertEqual(s.job.ticket,old.ticket)
  self.assertEqual((f.store.state.powers,f.r.rng.getstate(),f.effect.powers),expected)
 def test_pending_geometry_requotes_original_store_mp_recovery_without_old_resource_cover(self):
  f,e,s,origin=self.observed();f.r.accepted(f.skills.poll_replies());old=s.job;self.ground(f)
  draft=copy.deepcopy(f.store.state);cur,mx=draft.powers[1];draft.powers[1]=(max(0,cur-10),mx);f.r._commit(draft)
  # Actual owner Store recovery between quote and native ground completion.
  draft=copy.deepcopy(f.store.state);draft.powers[1]=(min(mx,draft.powers[1][0]+3),mx);f.r._commit(draft);f.effect.powers.update(f.store.state.powers);expected=copy.deepcopy(f.store.state.powers)
  self.step(f,.1,False);self.assertTrue(s.done);self.assertIsNot(s.job,old);self.assertEqual(s.job.ticket,old.ticket);self.assertEqual(f.store.state.powers,expected);self.assertEqual(f.effect.powers[1],expected[1])
 def test_public_original_forward_and_return_same_tick_store_no_second_world_hit(self):
  from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests
  BoundSelectorTests.setUpClass();t=BoundSelectorTests();self.addCleanup(t.doCleanups);f,w,e=t.public(1,group=owner.GROUP);origin=f.f.terrain.pos
  import struct
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i not in(0,1,4)and v>0})
  position=f.f.terrain.player_sample()['position'];stop=struct.pack('>IIQQI',41,0xc,0,e.actor,0xc)+struct.pack('>iiiB',*position)
  f.skills.movement.observe(0xc,stop);f.c.movement=f.skills.movement;f.route(owner.ROOT,1712);w.accepted(f.skills.poll_replies())
  for _ in range(5):t.public_step(f,w,.01)
  s=getattr(e,owner.ATTR);self.assertIsNotNone(s.forward);end=s.forward.motion.proposal.path[-1];f.f.terrain.pos=(end[0],end[1],origin[2],end[3]);f.f.clock.now=s.forward.due+.00001
  w.accepted(f.skills.poll_replies());before=copy.deepcopy((w.state,w.rng.getstate(),f.effect.powers,w.cooldowns));t.public_step(f,w,.01)
  self.assertTrue(s.done);self.assertEqual((w.state,w.rng.getstate(),f.effect.powers,w.cooldowns),before);self.assertEqual(s.prepared.path[-1][:2],origin[:2]);self.assertEqual(len([v for k,v in f.events if k=='career_taibai_return_committed']),1)
 def test_other_forms_do_not_grant_return_source_or_new_hidden_phase(self):
  for group in(None,16103100,16103200):
   with self.subTest(group=group):
    f,e=self.ready(group);self.assertIsNone(getattr(e,owner.ATTR,None));self.assertNotIn(16103301,e.profile['skills'])
 def test_real_socket_frame_send_once_and_closed_nonce_queued_packet_is_consumed(self):
  from native_local_server import wire
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
  f,e,s,origin=self.ready_return(tx);raw=f.skills.poll_replies();packet=s.prepared.packet;self.assertIn(packet,raw);self.assertTrue(owner.send_owned_response(f.r.c,tx,packet));self.assertEqual(rx.recv(4096),wire(packet));self.assertTrue(owner.send_owned_response(f.r.c,tx,packet))
  with self.assertRaises(TimeoutError):rx.recv(4096)
  # A new actual owned source is queued,but close happens before send.
  f,e,s,origin=self.ready_return(tx);f.skills.poll_replies();packet=s.prepared.packet;f.r.c.connection=None;f.r.c.session_nonce='closed'
  self.assertTrue(owner.send_owned_response(f.r.c,tx,packet));self.assertEqual(owner.accepted(f.r,packet),[])
  with self.assertRaises(TimeoutError):rx.recv(4096)
 def test_arbitrary_coordinates_and_fake_return_authority_cannot_teleport(self):
  from types import SimpleNamespace
  fake=SimpleNamespace(root=owner.ROOT,kind='historical_return')
  self.assertFalse(owner.owned_anchor(fake,dict(kind='movement',position=[1,2,3,0]),(1,2,3,0)))
  with self.assertRaises(ValueError):owner.validate_authority(fake)

if __name__=='__main__':unittest.main()
