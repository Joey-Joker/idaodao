"""Actual paid Entry authorities/registry,original NPC decoder,temp Stores only."""
from pathlib import Path
from dataclasses import replace
import copy,math,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from static.combat import audit_normal_skill_routes as private
from static.combat import test_entry_world as public
from native_entry_runtime import _snapshot
from native_entry_world import snapshot
from native_career_motion_owner import authorize_phase
from emulate_empty_actor import CPU,OUTPUT
from native_facing_fact import POLICY as FACING_POLICY
import native_career_target_motion as m

class TargetMotionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):private.fixture.RuntimeTests.setUpClass();public.WorldEntryTests.setUpClass();cls.profiles=private.load_profiles(130)
 def private(self):
  f=private.RouteCase(self.profiles[9]);self.addCleanup(f.close);f.route(20004001,333);e=f.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(12):
   packets=f.skills.poll_replies();found=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  self.assertTrue(found);packet=found[0];phase=e.authorize(packet);ctx=_snapshot(f.r,dict(spell=20004001,observe_only=True))
  a=authorize_phase(f.r,e,packet,phase,ctx);return f,f.r,e,a,ctx
 def world(self):
  f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);f.route(17103001,444);w=f.w;e=f.skills.entry_skills
  packet=next(p for p in f.skills.poll_replies()if int.from_bytes(p[4:8],'big')==0x15f);phase=e.authorize(packet)
  ctx=snapshot(w,dict(spell=17103001,observe_only=True));a=authorize_phase(w,e,packet,phase,ctx)
  return f,w,e,a,ctx
 def start(self,*,world=False,action=None,draft_hp=None,native_facing=None):
  f,owner,e,a,ctx=self.world()if world else self.private()
  target=next(iter(owner.state['mobs']))if world else owner.boss['actor']
  if native_facing is not None:
   original=owner.terrain.player_sample
   def sample(scene,actor,mid):
    s=original(scene,actor,mid);angle=native_facing
    return dict(s,scene=scene,actor=str(actor),map_id=mid,native_facing=dict(known=True,policy=FACING_POLICY,
     getter=0x1a91640,component_getter=0x182d6f0,direction_mode=2,vector=[math.cos(angle),math.sin(angle)],
     unit=[math.cos(angle),math.sin(angle)],physical_vector=[1.,0.]))
   owner.terrain.player_sample=sample
  if draft_hp is not None:
   ctx['store_draft']=copy.deepcopy(owner.store.state)
   if world:
    ctx['world_draft']=copy.deepcopy(owner.state);ctx['world_draft']['mobs'][target]['hp']=(draft_hp,owner.state['mobs'][target]['hp'][1])
    if draft_hp==0:ctx['world_draft']['mobs'][target]['alive']=False
   else:ctx['store_draft'].travel['instance']['hp'][str(target)]=[draft_hp,owner.boss['hp'][1]]
  svc=m.TargetMotionOwner(owner,e);action=action or dict(kind='pull_target',target=target,source_root=a.root)
  job=svc.begin(a,[action],e.state,ctx);return f,owner,e,svc,job
 def answer(self,owner,job):
  for request in job.requests:
   if request.ticket:
    owner.terrain.results[request.ticket]=dict(scene=job.authority.scope[2],request_id=request.ticket,
     actor=str(job.authority.scope[0]),map_id=job.authority.scope[1],
     points=[dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)for q in request.points])
 def ready(self,**kw):
  f,o,e,s,j=self.start(**kw);self.answer(o,j);return f,o,e,s,s.poll_prepare(j)
 def commit(self,owner,e,svc,p,*,world=False):
  svc.validate_store_draft(p,p.after_store_state);owner.store._commit(p.after_store_state)
  for path in p.paths:
   if world:
    owner.state=copy.deepcopy(p.job.world_base)
   else:owner.boss['hp']=path.expected_hp
  return svc.install_after_store(p,committed_store=owner.store.state)
 def test_original_npc_four_waypoint_decoder_and_delayed_stop_no_caster31(self):
  f,o,e,s,p=self.ready();before=copy.deepcopy(o.boss);travel=copy.deepcopy(o.store.state.travel)
  self.assertEqual(o.boss,before);self.assertEqual([int.from_bytes(v[4:8],'big')for v in p.packets],[7,7])
  for packet in p.packets:
   cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x393ec40),(0,len(packet)-12));self.assertEqual(cpu.read(OUTPUT,8),o.boss['actor'])
  cpu=CPU(p.packets[-1][12:]);cpu.run(0x393ec40);self.assertEqual(cpu.read(OUTPUT+0x12,1),4)
  result=self.commit(o,e,s,p);self.assertFalse(result['cancelled']);self.assertFalse(result['arrival_verified']);actor=o.boss['actor']
  self.assertTrue(s.blocks_ai(actor));self.assertEqual(o.boss['physical'],p.paths[0].physical_path[0])
  self.assertNotEqual(o.boss['physical'],p.paths[0].physical_path[-1])
  f.clock.advance(p.paths[0].duration/2);self.assertEqual(s.poll(),());middle=o.boss['physical'];self.assertNotEqual(middle,p.paths[0].physical_path[-1])
  f.clock.advance(p.paths[0].duration/2+.01);end=s.poll();self.assertEqual(len(end),1);self.assertFalse(s.blocks_ai(actor))
  self.assertEqual(o.boss['physical'],p.paths[0].physical_path[-1]);self.assertEqual(o.boss['spawn_physical'],before['spawn_physical'])
  self.assertEqual(o.boss['spawn_wire'],before['spawn_wire']);self.assertEqual(o.store.state.travel['location'],travel['location'])
 def test_missing_query_waits_without_mutating_any_gameplay(self):
  f,o,e,s,j=self.start();before=copy.deepcopy((o.boss,e.state,o.store.state));self.assertIsNone(s.poll_prepare(j))
  self.assertEqual((o.boss,e.state,o.store.state),before);self.assertFalse(s.active)
  again=s.begin(j.authority,[j.requests[0].action],e.state,j.context);self.assertIs(again,j)
 def test_retired_job_identity_cannot_revoke_new_ground_query_at_reused_address(self):
  f,o,e,s,j=self.start();s.discard(j)
  with self.assertRaises(m.TargetMotionRejected):s.poll_prepare(j)
  fresh=s.begin(j.authority,[j.requests[0].action],e.state,j.context)
  self.assertIsNot(fresh.token,j.token);self.assertIn(j.token,s.revoked)
  # Force the observed Python address reuse while retaining real authorities,
  # Store, target and terrain; only a GroundJob's process address collides.
  real_id=id
  with patch.object(m,'id',side_effect=lambda obj:real_id(j)if type(obj)is m.GroundJob else real_id(obj),create=True):
   self.answer(o,fresh);p=s.poll_prepare(fresh);self.assertIsNotNone(p)
   self.assertFalse(self.commit(o,e,s,p)['cancelled'])
 def test_disk_failure_no_motion_hp_or_receipt_then_same_job_retry(self):
  f,o,e,s,p=self.ready(draft_hp=80);old=copy.deepcopy((o.boss,e.state,o.store.state));disk=o.store.path.read_bytes()
  with patch('native_purchase_store.os.replace',side_effect=OSError('target disk full')):
   with self.assertRaises(OSError):o.store._commit(p.after_store_state)
  self.assertEqual((o.boss,e.state,o.store.state),old);self.assertEqual(o.store.path.read_bytes(),disk)
  with self.assertRaises(m.TargetMotionRejected):s.install_after_store(p,committed_store=o.store.state)
  self.assertEqual(s.poll_prepare(p.job).packets,p.packets)
  self.commit(o,e,s,p);self.assertEqual(o.boss['hp'][0],80)
  with self.assertRaises(m.TargetMotionRejected):s.install_after_store(p,committed_store=o.store.state)
 def test_same_store_private_hp_and_other_control_preserved_without_saving_spawn(self):
  f,o,e,s,p=self.ready(draft_hp=79);spawn=copy.deepcopy((o.boss['spawn_wire'],o.boss['spawn_physical']))
  with self.assertRaises(m.TargetMotionRejected):s.validate_store_draft(p,o.store.state)
  o.store._commit(p.after_store_state);o.boss['hp']=(79,o.boss['hp'][1]);o.boss['next_attack']=999;o.boss['same_store_control']='retained'
  e.state=copy.deepcopy(e.state);e.state['status']['other_owner_buff']='retained'
  result=s.install_after_store(p,committed_store=o.store.state);self.assertFalse(result['cancelled'])
  self.assertEqual(o.boss['hp'][0],79);self.assertEqual(o.boss['next_attack'],999);self.assertEqual(o.boss['same_store_control'],'retained')
  self.assertEqual(e.state['status']['other_owner_buff'],'retained');self.assertEqual((o.boss['spawn_wire'],o.boss['spawn_physical']),spawn)
 def test_original_public_world_copy_same_lifetime_hp_install_and_no_private_save(self):
  f,o,e,s,p=self.ready(world=True,draft_hp=80);before=copy.deepcopy(o.store.state.travel);actor=p.paths[0].target.actor
  result=self.commit(o,e,s,p,world=True);self.assertFalse(result['cancelled']);self.assertEqual(o.state['mobs'][actor]['hp'][0],80)
  self.assertEqual(o.store.state.travel,before)
  f.f.clock.now+=p.paths[0].duration+.01;s.poll();self.assertEqual(o.state['mobs'][actor]['physical_position'],p.paths[0].physical_path[-1])
 def test_scene_respawn_target_death_source_death_pose_and_new_cast_revoke_before_write(self):
  for kind in('scene','respawn','target_dead','source_dead','drift','layer','new','explicit_cancel'):
   with self.subTest(kind=kind):
    f,o,e,s,j=self.start();self.answer(o,j);before=copy.deepcopy(o.boss)
    if kind=='scene':o.c.npcs.scene='f'*32
    elif kind=='respawn':o.boss=copy.deepcopy(o.boss)
    elif kind=='target_dead':o.boss['hp']=(0,o.boss['hp'][1])
    elif kind=='source_dead':o.store.state.powers[0]=(0,o.store.state.powers[0][1])
    elif kind=='drift':o.terrain.point=(o.terrain.point[0]+61,*o.terrain.point[1:])
    elif kind=='layer':o.terrain.point=(*o.terrain.point[:3],1)
    elif kind=='new':e.cancel('new accepted cast')
    else:s.cancel_pending()
    with self.assertRaises(ValueError):s.poll_prepare(j)
    self.assertFalse(s.active)
 def test_ground_ticket_identity_count_xy_factor_step_and_compact_bounds_reject(self):
  for kind in('ticket','actor','map','scene','count','duplicate','xy','layer','factor','wire','nan','step','negative'):
   with self.subTest(kind=kind):
    f,o,e,s,j=self.start();self.answer(o,j);r=o.terrain.results[j.requests[0].ticket]
    if kind in('ticket','actor','map','scene'):r[{'ticket':'request_id','actor':'actor','map':'map_id','scene':'scene'}[kind]]='wrong'
    elif kind=='count':r['points'].pop()
    elif kind=='duplicate':r['points'][1]['key']=r['points'][0]['key']
    elif kind=='xy':r['points'][1]['x']+=1
    elif kind=='layer':r['points'][1]['layer']+=1
    elif kind=='factor':r['points'][1]['z_factor']=0
    elif kind=='wire':r['points'][1]['wire_z']+=1
    elif kind=='nan':r['points'][1]['physical_z']=float('nan')
    elif kind=='step':r['points'][1].update(physical_z=1082,wire_z=541)
    else:r['points'][1].update(physical_z=-2,wire_z=-1)
    with self.assertRaises(ValueError):s.poll_prepare(j)
    self.assertFalse(s.active)
 def test_actual_terrain_reply_optional_layer_is_bound_to_exact_request(self):
  f,o,e,s,j=self.start();self.answer(o,j)
  for r in o.terrain.results[j.requests[0].ticket]['points']:r.pop('layer')
  self.assertIsNotNone(s.poll_prepare(j))
 def test_pending_timeout_and_absolute_commit_deadline(self):
  for answer,delay in((False,1.6),(True,5.1)):
   f,o,e,s,j=self.start()
   if answer:self.answer(o,j)
   f.clock.advance(delay)
   with self.assertRaises(m.TargetMotionRejected):s.poll_prepare(j)
 def test_unknown_target_service_unclassified_source_and_actor_enum_direction_rejected(self):
  f,o,e,s,j=self.start();s.discard(j);a=j.authority;ctx=j.context
  for action in(dict(kind='push',target=e.actor),dict(kind='push',target=1),dict(kind='push',target=o.boss['actor'],source_root=1),
   dict(kind='push',target=o.boss['actor'],direction=2)):
   with self.assertRaises(ValueError):s.begin(a,[action],e.state,ctx)
  o.c.npcs.by_actor={o.boss['actor']:{}}
  with self.assertRaises(ValueError):s.begin(a,[dict(kind='push',target=o.boss['actor'])],e.state,ctx)
 def test_same_settlement_kill_and_explicit_immunity_skip_without_motion(self):
  f,o,e,s,p=self.ready(draft_hp=0);result=self.commit(o,e,s,p)
  self.assertEqual(result['packets'],());self.assertFalse(s.active);self.assertEqual(o.boss['hp'][0],0)
  f,o,e,s,j=self.start();s.discard(j);o.boss['control_immune']=True
  j=s.begin(j.authority,[j.requests[0].action],e.state,j.context);p=s.poll_prepare(j);self.assertEqual(p.packets,())
  self.assertEqual(self.commit(o,e,s,p)['packets'],())
 def test_new_cast_during_issued_path_stops_current_point_not_destination(self):
  f,o,e,s,p=self.ready();self.commit(o,e,s,p);f.clock.advance(p.paths[0].duration/3);s.poll()
  current=o.boss['physical'];e.cancel('new accepted cast');stop=s.poll()
  self.assertEqual(len(stop),1);self.assertEqual(o.boss['physical'],current);self.assertNotEqual(current,p.paths[0].physical_path[-1]);self.assertFalse(s.active)
 def test_fresh_native_facing_beats_old_cast_float_for_front_pull(self):
  f,o,e,s,p=self.ready(native_facing=math.pi/2);origin=p.job.begin['physical_position'];end=p.paths[0].physical_path[-1]
  self.assertAlmostEqual(end[0],origin[0],delta=1);self.assertAlmostEqual(end[1]-origin[1],150,delta=1)
  self.assertIn('original guarded',p.job.requests[0].policy)
 def test_current_facing_change_during_query_requires_new_ground_validation(self):
  f,o,e,s,j=self.start(native_facing=0);self.answer(o,j);original=o.terrain.player_sample
  def changed(*args):
   v=original(*args);v['native_facing'].update(vector=[0.,1.],unit=[0.,1.]);return v
  o.terrain.player_sample=changed
  with self.assertRaisesRegex(m.TargetMotionRejected,'facing changed'):s.poll_prepare(j)
 def test_sealed_job_and_proposal_mutation_rejected(self):
  f,o,e,s,j=self.start();j.state['bad']='mutated'
  with self.assertRaises(m.TargetMotionRejected):s.poll_prepare(j)
  f,o,e,s,p=self.ready();p.paths[0].action['distance_cm']=900
  with self.assertRaises(m.TargetMotionRejected):s.validate(p)
 def test_geometry_poll_checks_staged_hp_before_consuming_reply(self):
  f,o,e,s,j=self.start(draft_hp=80);request,=j.requests
  self.answer(o,j)
  j.store_base.travel['instance']['hp'][str(request.target.actor)][0]=79
  with self.assertRaises(m.TargetMotionRejected):s.geometry_poll(j)
  self.assertIn(request.ticket,o.terrain.results);self.assertFalse(s.active)
 def test_geometry_ready_rechecks_full_settlement_before_resuming(self):
  f,o,e,s,j=self.start();j.state['bad']='mutated'
  self.assertFalse(s.geometry_poll(j))
  self.answer(o,j)
  with self.assertRaises(m.TargetMotionRejected):s.geometry_poll(j)
  self.assertFalse(s.active)
 def test_push_and_knockback_use_outward_geometry_and_approved300_default(self):
  for kind in('push','knockback'):
   for offset in((300,0),(0,-300),(-300,0),(0,300),(0,0)):
    with self.subTest(kind=kind,offset=offset):
     f,o,e,a,ctx=self.private();origin=ctx['position'];o.boss['physical']=(origin[0]+offset[0],origin[1]+offset[1],origin[2],origin[3])
     o.boss['wire']=(round(origin[0]+offset[0]),round(origin[1]+offset[1]),500,origin[3])
     s=m.TargetMotionOwner(o,e);j=s.begin(a,[dict(kind=kind,target=o.boss['actor'],source_root=a.root)],e.state,ctx)
     self.answer(o,j);p=s.poll_prepare(j);path=p.paths[0]
     self.assertAlmostEqual(math.dist(path.physical_path[0][:2],path.physical_path[-1][:2]),300,delta=1)
     d0=math.dist(path.physical_path[0][:2],origin[:2]);d1=math.dist(path.physical_path[-1][:2],origin[:2])
     self.assertGreater(d1,d0);self.assertIn('LOCAL existing knockback300',j.requests[0].policy)
 def test_control_area_real_hostile_set_each_has_four_bound_terrain_points(self):
  f,o,e,a,ctx=self.world();s=m.TargetMotionOwner(o,e);points_before=copy.deepcopy(o.points)
  j=s.begin(a,[dict(kind='control_area',control='knockback',radius_cm=400,distance_cm=300,source_root=a.root)],e.state,ctx)
  self.assertEqual(len(j.requests),2);self.assertTrue(all(len(r.points)==4 for r in j.requests));self.answer(o,j);p=s.poll_prepare(j)
  self.assertEqual(len(p.packets),4);result=self.commit(o,e,s,p,world=True)
  self.assertEqual(len(result['packets']),4);self.assertEqual(len(s.active),2);self.assertEqual(o.points,points_before)
 def test_public_new_spawn_generation_revokes_prepared_target(self):
  f,o,e,s,p=self.ready(world=True);target=p.paths[0].target;node=o.state['mobs'][target.actor]
  node['generation']+=1
  with self.assertRaises(ValueError):s.validate(p)
 def test_discard_revokes_old_ground_job_and_prepared_install(self):
  f,o,e,s,p=self.ready();s.discard(p.job)
  with self.assertRaises(m.TargetMotionRejected):s.poll_prepare(p.job)
  o.store._commit(p.after_store_state);before=copy.deepcopy(o.boss)
  result=s.install_after_store(p,committed_store=o.store.state)
  self.assertTrue(result['cancelled']);self.assertEqual(result['packets'],());self.assertEqual(o.boss,before)
 def test_issued_target_death_respawn_scene_and_role_death_do_not_finish_destination(self):
  for kind in('target_dead','respawn','scene','source_dead'):
   with self.subTest(kind=kind):
    f,o,e,s,p=self.ready();self.commit(o,e,s,p);start=o.boss['physical']
    if kind=='target_dead':o.boss['hp']=(0,o.boss['hp'][1])
    elif kind=='respawn':o.boss=copy.deepcopy(o.boss)
    elif kind=='scene':o.c.npcs.scene='f'*32
    else:o.store.state.powers[0]=(0,o.store.state.powers[0][1])
    f.clock.advance(p.paths[0].duration+1);stop=s.poll()
    self.assertEqual(len(stop),1 if kind=='source_dead'else 0);self.assertEqual(o.boss['physical'],start);self.assertFalse(s.active)
 def test_pending_native_query_failure_never_changes_position_or_state(self):
  f,o,e,a,ctx=self.private();s=m.TargetMotionOwner(o,e);before=copy.deepcopy((o.boss,e.state,o.store.state))
  with patch.object(o.terrain,'request',return_value=None):
   with self.assertRaisesRegex(m.TargetMotionRejected,'query unavailable'):s.begin(a,[dict(kind='push',target=o.boss['actor'])],e.state,ctx)
  self.assertEqual((o.boss,e.state,o.store.state),before);self.assertFalse(s.active)
 def test_readonly_after_store_validation_and_disjoint_state_merge(self):
  f,o,e,s,p=self.ready(draft_hp=81)
  draft=copy.deepcopy(p.after_store_state);mp,maximum=draft.powers[1];draft.powers[1]=(mp-1,maximum)
  s.validate_store_draft(p,draft);o.store._commit(draft);o.boss['hp']=p.paths[0].expected_hp
  e.state['status']['same_store_external']='retained';before=copy.deepcopy((e.state,o.boss))
  self.assertTrue(s.validate_after_store(p,committed_store=o.store.state))
  self.assertEqual((e.state,o.boss),before);self.assertFalse(s.active)
  result=s.install_after_store(p,committed_store=o.store.state)
  self.assertFalse(result['cancelled']);self.assertEqual(e.state['status']['same_store_external'],'retained')
  self.assertEqual(o.store.state.powers[1],(mp-1,maximum))
 def test_after_store_hp_install_mismatch_refuses_motion_without_rollback(self):
  f,o,e,s,p=self.ready(draft_hp=83);before=copy.deepcopy(o.boss);o.store._commit(p.after_store_state)
  with self.assertRaisesRegex(m.TargetMotionRejected,'HP was not installed'):s.validate_after_store(p,committed_store=o.store.state)
  result=s.install_after_store(p,committed_store=o.store.state)
  self.assertTrue(result['cancelled']);self.assertEqual(result['packets'],());self.assertEqual(o.boss,before)
  self.assertEqual(o.store.state.travel['instance']['hp'][str(o.boss['actor'])][0],83)
 def test_origin_cast_direction_fallback_is_explicit_and_forged_enum_not_admitted(self):
  f,o,e,s,j=self.start();self.assertIn('LOCAL existing cast-facing',j.requests[0].policy)
  s.discard(j);forged=replace(j.authority,direction=2.)
  with self.assertRaisesRegex(m.TargetMotionRejected,'cast-facing float changed'):
   s.begin(forged,[j.requests[0].action],e.state,j.context)
 def test_new_cast_hook_stops_current_path_and_releases_only_own_ai_delay(self):
  f,o,e,s,p=self.ready();baseline=o.boss['next_attack'];self.commit(o,e,s,p)
  self.assertGreaterEqual(o.boss['next_attack'],f.clock()+p.paths[0].duration)
  stop=s.on_new_cast();self.assertEqual(len(stop),1);self.assertEqual(o.boss['physical'],p.paths[0].physical_path[0])
  self.assertEqual(o.boss['next_attack'],max(f.clock(),baseline));self.assertFalse(s.active)
 def test_other_owner_later_ai_delay_is_not_rolled_back_on_new_cast(self):
  f,o,e,s,p=self.ready();self.commit(o,e,s,p);o.boss['next_attack']=f.clock()+999
  s.on_new_cast();self.assertEqual(o.boss['next_attack'],f.clock()+999)
 def test_pose_drift_during_store_cancels_without_moving_original_target(self):
  f,o,e,s,p=self.ready();o.store._commit(p.after_store_state);before=copy.deepcopy(o.boss)
  o.terrain.point=(o.terrain.point[0]+61,*o.terrain.point[1:])
  result=s.install_after_store(p,committed_store=o.store.state)
  self.assertTrue(result['cancelled']);self.assertEqual(result['packets'],());self.assertEqual(o.boss,before)
 def effect(self,*,kind='control_request',native_facing=False):
  import native_career_action_owner as actions
  f,o,e,old,ctx=self.private();e.issued.clear() # no surviving cast/DEFAULT permission
  if native_facing:
   original=o.terrain.player_sample
   def sample(scene,actor,mid):
    x=original(scene,actor,mid)
    return dict(x,scene=scene,actor=str(actor),map_id=mid,native_facing=dict(known=True,policy=FACING_POLICY,
     getter=0x1a91640,component_getter=0x182d6f0,direction_mode=1,vector=[0.,1.],unit=[0.,1.],physical_vector=[1.,0.]))
   o.terrain.player_sample=sample
  ctx.update(root=0,flow=991,generation=e.generation,ordinal=0,event_id='actual-owned-incoming:991',
   target=o.boss['actor'],target_generation=id(o.boss))
  action=dict(kind=kind,target=o.boss['actor'],source_root=20004001)
  if kind=='control_request':action.update(control='knockback',seconds=2)
  source=actions.prepare_actions(o,e,[action],e.state,ctx,registry=None,cooldowns=o.cooldowns)
  auth=m.authorize_effect(o,e,source,[action],ctx);ctx['store_draft']=source.after_store_state
  svc=m.TargetMotionOwner(o,e);job=svc.begin(auth,[action],source.state,ctx)
  self.answer(o,job);p=svc.poll_prepare(job)
  return f,o,e,svc,p,source,actions,ctx,action
 def test_real_action_owner_incoming_knockback_uses_no_fake_default_phase(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect()
  self.assertFalse(e.issued);self.assertEqual(p.job.authority.kind,'effect');self.assertEqual(p.job.authority.packet,b'')
  s.validate_store_draft(p,p.after_store_state);o.store._commit(p.after_store_state)
  actions.install_after_store(source,cooldowns=o.cooldowns,committed_store=o.store.state)
  result=s.install_after_store(p,committed_store=o.store.state)
  self.assertFalse(result['cancelled']);self.assertEqual(len(result['packets']),2)
  self.assertEqual(result['applied'][0]['source_root'],20004001)
 def test_effect_source_must_install_first_then_motion_can_move(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect();o.store._commit(p.after_store_state)
  with self.assertRaisesRegex(m.TargetMotionRejected,'ActionOwner must install'):s.validate_after_store(p,committed_store=o.store.state)
  actions.install_after_store(source,cooldowns=o.cooldowns,committed_store=o.store.state)
  self.assertTrue(s.validate_after_store(p,committed_store=o.store.state))
  self.assertFalse(s.install_after_store(p,committed_store=o.store.state)['cancelled'])
 def test_exact_deferred_pull_source_uses_current_native_facing(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect(kind='pull_target',native_facing=True)
  origin=p.job.begin['physical_position'];end=p.paths[0].physical_path[-1]
  self.assertAlmostEqual(end[0],origin[0],delta=1);self.assertAlmostEqual(end[1]-origin[1],150,delta=1)
  o.store._commit(p.after_store_state);actions.install_after_store(source,cooldowns=o.cooldowns,committed_store=o.store.state)
  self.assertFalse(s.install_after_store(p,committed_store=o.store.state)['cancelled'])
 def test_effect_cannot_invent_a_deferred_action_target_or_distance(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect()
  for changed in(dict(action,distance_cm=900),dict(action,control='push'),dict(kind='pull_target',target=o.boss['actor'],source_root=20004001)):
   with self.assertRaises(ValueError):m.authorize_effect(o,e,source,[changed],ctx)
  with self.assertRaises(ValueError):m.authorize_effect(o,e,{},[action],ctx)
 def test_effect_control_window_expires_and_pending_new_cast_revokes(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect();f.clock.advance(2.01)
  with self.assertRaisesRegex(m.TargetMotionRejected,'window expired'):s.validate(p)
  f,o,e,s,p,source,actions,ctx,action=self.effect();e.cancel('new accepted cast')
  # cancel() alone need not advance the role generation for an effect;the
  # existing accepted-cast hook explicitly revokes this service's epoch.
  s.on_new_cast()
  with self.assertRaises(ValueError):s.validate(p)
 def test_effect_direct_pull_without_fresh_native_facing_has_no_old_cast_fallback(self):
  import native_career_action_owner as actions
  f,o,e,old,ctx=self.private();e.issued.clear();ctx.update(root=0,flow=992,generation=e.generation,ordinal=0,
   event_id='actual-owned-incoming:992',target=o.boss['actor'],target_generation=id(o.boss))
  action=dict(kind='pull_target',target=o.boss['actor'],source_root=20004001)
  source=actions.prepare_actions(o,e,[action],e.state,ctx,cooldowns=o.cooldowns)
  auth=m.authorize_effect(o,e,source,[action],ctx);svc=m.TargetMotionOwner(o,e)
  with self.assertRaisesRegex(m.TargetMotionRejected,'Current original native facing required'):
   svc.begin(auth,[action],source.state,ctx)
 def test_same_public_effect_token_cannot_issue_second_motion_via_action_alias(self):
  import native_career_action_owner as actions
  f,o,e,old,ctx=self.world();e.issued.clear();target=next(iter(o.state['mobs']))
  ctx.update(root=0,flow=993,generation=e.generation,ordinal=0,event_id='actual-public-effect:993',
   target=target,target_generation=o.state['mobs'][target]['generation'])
  first=dict(kind='control_request',control='knockback',target=target,seconds=2,source_root=17103001)
  alias=dict(kind='control_area',control='knockback',target=target,radius_cm=500,distance_cm=300,seconds=2,source_root=17103001)
  source=actions.prepare_actions(o,e,[first],e.state,ctx,cooldowns=o.cooldowns)
  auth1=m.authorize_effect(o,e,source,[first],ctx);auth2=m.authorize_effect(o,e,source,[alias],ctx)
  ctx['store_draft']=source.after_store_state;s=m.TargetMotionOwner(o,e)
  jobs=[s.begin(a,[x],source.state,ctx)for a,x in((auth1,first),(auth2,alias))]
  for j in jobs:self.answer(o,j)
  p1,p2=[s.poll_prepare(j)for j in jobs]
  with patch.object(o.store,'_commit',wraps=o.store._commit)as save:o.store._commit(p1.after_store_state)
  out=actions.install_after_store(source,cooldowns=o.cooldowns,committed_store=o.store.state);o.state=out['after_world_state']
  self.assertFalse(s.install_after_store(p1,committed_store=o.store.state)['cancelled'])
  second=s.install_after_store(p2,committed_store=o.store.state)
  self.assertTrue(second['cancelled']);self.assertEqual(second['packets'],());self.assertEqual(save.call_count,1);self.assertEqual(len(s.active),1)
 def test_effect_store_failure_leaves_actual_primitive_and_motion_uninstalled(self):
  f,o,e,s,p,source,actions,ctx,action=self.effect();before=copy.deepcopy((e.state,o.boss,o.store.state));raw=o.store.path.read_bytes()
  s.validate_store_draft(p,p.after_store_state)
  with patch('native_purchase_store.os.replace',side_effect=OSError('effect disk full')):
   with self.assertRaises(OSError):o.store._commit(p.after_store_state)
  self.assertEqual((e.state,o.boss,o.store.state),before);self.assertEqual(o.store.path.read_bytes(),raw)
  self.assertFalse(getattr(e,'_career_action_installed',{}));self.assertFalse(s.active)
  o.store._commit(p.after_store_state);actions.install_after_store(source,cooldowns=o.cooldowns,committed_store=o.store.state)
  self.assertFalse(s.install_after_store(p,committed_store=o.store.state)['cancelled'])
 def test_native_direction_mode_enum_is_not_converted_into_facing(self):
  f,o,e,s,p=self.ready(native_facing=0.)
  # The sample mode remains2;the original logical vector is(1,0).
  origin=p.job.begin['physical_position'];end=p.paths[0].physical_path[-1]
  self.assertAlmostEqual(end[0]-origin[0],150,delta=1);self.assertAlmostEqual(end[1],origin[1],delta=1)
 def test_after_store_scene_or_target_lifetime_cancels_instead_of_teleporting(self):
  for kind in('scene','respawn'):
   f,o,e,s,p=self.ready();o.store._commit(p.after_store_state);before=copy.deepcopy(o.boss)
   if kind=='scene':o.c.npcs.scene='f'*32
   else:o.boss=copy.deepcopy(o.boss)
   result=s.install_after_store(p,committed_store=o.store.state)
   self.assertTrue(result['cancelled']);self.assertEqual(result['packets'],());self.assertEqual(o.boss,before)

if __name__=='__main__':unittest.main(verbosity=2)
