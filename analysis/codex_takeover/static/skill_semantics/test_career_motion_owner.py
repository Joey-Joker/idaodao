"""Actual Entry/temporary Store motion owner; no running game or true role writes."""
from pathlib import Path
import copy,sys,unittest,math
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from static.combat import audit_normal_skill_routes as audit
from static.combat import test_entry_world as public
from native_entry_runtime import _snapshot
from native_dungeon_packets import _cast_layout
from emulate_empty_actor import CPU
import native_career_motion_owner as m

class MotionOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  audit.fixture.RuntimeTests.setUpClass();public.WorldEntryTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self,career=9,root=20004001,action=None):
  f=audit.RouteCase(self.profiles[career]);self.addCleanup(f.close);f.route(root,333)
  e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(12):
   packets=f.skills.poll_replies()
   found=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  self.assertTrue(found,'No actual DEFAULT phase')
  packet=found[0];phase=e.authorize(packet);ctx=_snapshot(f.r,dict(spell=root,observe_only=True))
  a=m.authorize_phase(f.r,e,packet,phase,ctx);svc=m.CareerMotionOwner(f.r,e)
  job=svc.begin(a,[action or dict(kind='movement',mode='rush_forward')],e.state,ctx)
  return f,e,svc,job
 def answer(self,f,j,**change):
  answer=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for q in j.points]);answer.update(change)
  f.f.terrain.results[j.ticket]=answer;return answer
 def prepare(self,**kw):
  f,e,svc,j=self.start(**kw);self.answer(f,j);return f,e,svc,svc.poll_prepare(j)
 def test_all_four_existing_ground_roots_original_decoder_and_no_predicted_arrival(self):
  for career,root in((3,13117001),(9,20004001),(11,11141034),(13,11160301)):
   f,e,svc,p=self.prepare(career=career,root=root);travel=copy.deepcopy(f.store.state.travel);pos=f.movement.position;native=f.f.terrain.point
   self.assertIn(31,_cast_layout(p.packet)[3]);self.assertEqual(CPU(p.packet[12:]).run(0x3BEFEF0),(0,len(p.packet)-12))
   svc.validate_store_draft(p,p.after_store_state);f.store._commit(p.after_store_state);out=svc.install_after_store(p,committed_store=f.store.state)
   self.assertTrue(out['issued_motion']);self.assertFalse(out['arrival_verified']);self.assertEqual(f.movement.position,pos);self.assertEqual(f.f.terrain.point,native)
   self.assertEqual(f.store.state.travel['location'],travel['location']);self.assertTrue(m.owns_phase(e,p.job.authority.phase,e.scope))
 def test_preparation_only_reads_ground_and_same_query_is_reused(self):
  f,e,svc,j=self.start();before=copy.deepcopy((e.state,f.store.state));self.assertIsNone(svc.poll_prepare(j))
  again=svc.begin(j.authority,[j.action],e.state,j.authority.original_context);self.assertIs(j,again);self.assertEqual(len(svc.jobs),1)
  self.assertEqual((e.state,f.store.state),before)
 def test_store_failure_no_state_rng_position_receipt_and_retry_exact_bytes(self):
  f,e,svc,p=self.prepare();before=copy.deepcopy((e.state,f.store.state,f.r.rng.getstate(),f.movement.position));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('isolated failure')):
   with self.assertRaises(OSError):f.store._commit(p.after_store_state)
  self.assertEqual((e.state,f.store.state,f.r.rng.getstate(),f.movement.position),before);self.assertEqual(f.store.path.read_bytes(),disk)
  with self.assertRaises(m.MotionRejected):svc.install_after_store(p,committed_store=f.store.state)
  again=svc.poll_prepare(p.job);self.assertEqual(again.packet,p.packet)
  f.store._commit(again.after_store_state);svc.install_after_store(again,committed_store=f.store.state)
  with self.assertRaises(m.MotionRejected):svc.install_after_store(again,committed_store=f.store.state)
 def test_missing_store_receipt_rejected_before_write(self):
  f,e,svc,p=self.prepare()
  with self.assertRaises(m.MotionRejected):svc.validate_store_draft(p,f.store.state)
 def test_timeout_and_absolute_commit_deadline(self):
  for answer,delay in((False,1.6),(True,5.1)):
   f,e,svc,j=self.start()
   if answer:self.answer(f,j)
   f.clock.advance(delay)
   with self.assertRaises(m.MotionRejected):svc.poll_prepare(j)
 def test_malformed_scene_count_key_layer_and_nonfinite_ground_rejected(self):
  for kind in('list','points','row','scene','count','duplicate','xy','layer','nan','step'):
   f,e,svc,j=self.start();a=self.answer(f,j)
   if kind=='list':f.f.terrain.results[j.ticket]=[]
   elif kind=='points':a['points']=None
   elif kind=='row':a['points'][0]=None
   elif kind=='scene':a['scene']='f'*32
   elif kind=='count':a['points'].pop()
   elif kind=='duplicate':a['points'][1]['key']=a['points'][0]['key']
   elif kind=='xy':a['points'][1]['x']+=1
   elif kind=='layer':a['points'][1]['layer']+=1
   elif kind=='nan':a['points'][1]['physical_z']=float('nan')
   elif kind=='step':a['points'][1]['physical_z']+=81
   with self.assertRaises(m.MotionRejected,msg=kind):svc.poll_prepare(j)
 def test_ground_real_reply_without_layer_uses_bound_query_layer(self):
  f,e,svc,j=self.start();a=self.answer(f,j)
  for q in a['points']:q.pop('layer')
  self.assertIsNotNone(svc.poll_prepare(j))
 def test_scene_death_new_cast_and_pose_drift_revoke(self):
  for kind in('scene','death','new','drift','layer'):
   f,e,svc,j=self.start();self.answer(f,j)
   if kind=='scene':f.c.npcs.scene='f'*32
   elif kind=='death':f.store.state.powers[0]=(0,f.store.state.powers[0][1])
   elif kind=='new':e.cancel('new normal cast')
   elif kind=='drift':f.f.terrain.point=(f.f.terrain.point[0]+61,*f.f.terrain.point[1:])
   else:f.f.terrain.point=(*f.f.terrain.point[:3],1)
   with self.assertRaises(ValueError,msg=kind):svc.poll_prepare(j)
 def test_mutation_of_sealed_job_or_proposal_rejected(self):
  f,e,svc,j=self.start();j.state['bad']=True
  with self.assertRaises(m.MotionRejected):svc.poll_prepare(j)
  f,e,svc,p=self.prepare();p.state['bad']=True
  with self.assertRaises(m.MotionRejected):svc.validate(p)
 def test_unknown_mode_double_movement_extension_without_base_and_unknown_config_reject(self):
  f,e,svc,j=self.start()
  for actions in([dict(kind='movement',mode='flying')],[j.action,j.action],[dict(kind='motion_distance_add_request',centimeters=100)]):
   with self.assertRaises(m.MotionRejected):svc.begin(j.authority,actions,e.state,j.authority.original_context)
 def test_npc_pull_and_speed_are_explicitly_unexecuted(self):
  f,e,svc,j=self.start();actions=[j.action,dict(kind='pull_target',target=f.r.boss['actor']),dict(kind='movement_speed_request',speed_multiplier=2)]
  svc.discard(j);j=svc.begin(j.authority,actions,e.state,j.authority.original_context);self.answer(f,j);p=svc.poll_prepare(j)
  self.assertEqual(len(p.unexecuted_deferred),2);self.assertTrue(all(a['executed']is False for a in p.unexecuted_deferred))
 def test_unproved_arbitrary_teleport_permission_never_granted(self):
  f,e,svc,j=self.start();pos=(*f.f.terrain.point[:3],0)
  with self.assertRaises(m.MotionRejected):svc.begin(j.authority,[dict(kind='movement',mode='return_anchor',destination=pos,owned_anchor_verified=True)],e.state,j.authority.original_context)
 def test_state_disjoint_diff_preserved_and_conflict_rejected(self):
  f,e,svc,p=self.prepare();cur=copy.deepcopy(e.state);cur['external']=42
  merged=svc.merge_state(p,cur);self.assertEqual(merged['external'],42)
  cur.setdefault('status',{})['career_motion_receipts']=['foreign']
  with self.assertRaises(ValueError):svc.merge_state(p,cur)
 def test_signed_original_backstep_survives_misleading_forward_action(self):
  f,e,svc,p=self.prepare(career=5,root=17103001);self.assertLess(p.path[-1][0],p.path[0][0]);self.assertAlmostEqual(p.path[0][0]-p.path[-1][0],500,delta=1)
 def test_public_actual_owner_no_private_instance_receipt_or_saved_position(self):
  f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);f.route(17103001,444);w=f.w;e=f.skills.entry_skills
  packet=next(p for p in f.skills.poll_replies()if int.from_bytes(p[4:8],'big')==0x15f);phase=e.authorize(packet)
  from native_entry_world import snapshot
  ctx=snapshot(w,dict(spell=17103001,observe_only=True));a=m.authorize_phase(w,e,packet,phase,ctx);svc=m.CareerMotionOwner(w,e)
  j=svc.begin(a,[dict(kind='movement',mode='retreat')],e.state,ctx)
  f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for q in j.points])
  p=svc.poll_prepare(j);before=copy.deepcopy(w.store.state.travel);w.store._commit(p.after_store_state);out=svc.install_after_store(p,committed_store=w.store.state)
  self.assertFalse(out['arrival_verified']);self.assertEqual(w.store.state.travel,before)

 def test_detached_sealed_cast_bytes_adapt_without_schedule_or_early_send(self):
  from skill_protocol import build_cast_visual_probe
  profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
  f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  ctx=_snapshot(f.r,dict(spell=17103001,observe_only=True));plan=e.plan(17103001,445,0,ctx)
  for stage in plan['stages']:
   stage['default']=build_cast_visual_probe(stage['skill'],e.actor,445,routine=0x101,caster_direction=0)
   stage['open']=stage['default']
  a=m.authorize_cast(f.r,e,plan,ctx);svc=m.CareerMotionOwner(f.r,e)
  j=svc.begin(a,[dict(kind='movement',mode='retreat')],plan['state'],ctx);self.answer(f,j);p=svc.poll_prepare(j)
  out=m.adapted_plan(p,plan);self.assertEqual(out['stages'][0]['default'],p.packet);self.assertNotEqual(plan['stages'][0]['default'],p.packet)
  from native_career_cast_bridge import validate_plan
  self.assertIsNotNone(validate_plan(e,out,ctx));svc.validate_store_draft(p,p.after_store_state)
  f.store._commit(p.after_store_state);result=svc.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(result['packets'],());self.assertTrue(result['encoded_into_original_cast']);self.assertFalse(result['arrival_verified'])
 def test_target_geometry_registry_cas_and_unknown_facing_reject(self):
  f,e,svc,j=self.start();svc.discard(j);ctx=j.authority.original_context
  node=f.r.boss;node['physical']=(f.f.terrain.point[0]+700,f.f.terrain.point[1],1000,0)
  action=dict(kind='rush_target',target=node['actor'],stop_distance_cm=150)
  j=svc.begin(j.authority,[action],e.state,ctx);self.answer(f,j);p=svc.poll_prepare(j)
  self.assertEqual(p.path[-1][0]-p.path[0][0],550)
  node['hp']=(node['hp'][0]-1,node['hp'][1])
  with self.assertRaises(ValueError):svc.validate(p)
  node['hp']=(node['hp'][0]+1,node['hp'][1]);svc.discard(j)
  # Actual runtime now records authored spawn heading. This explicit unknown
  # fixture removes it;an absent heading must still reject a rear teleport.
  for field in('owned_facing_radians','owned_facing_verified','owned_facing_origin'):node.pop(field,None)
  with self.assertRaises(m.MotionRejected):svc.begin(j.authority,[dict(kind='movement',mode='behind_trusted_target',target=node['actor'])],e.state,ctx)
 def test_target_hp_same_transaction_does_not_restore_npc_graph(self):
  f,e,svc,j=self.start();svc.discard(j);node=f.r.boss
  node['physical']=(f.f.terrain.point[0]+700,f.f.terrain.point[1],1000,0)
  j=svc.begin(j.authority,[dict(kind='rush_target',target=node['actor'])],e.state,j.authority.original_context);self.answer(f,j);p=svc.poll_prepare(j)
  svc.validate(p);draft=copy.deepcopy(p.after_store_state);draft.travel['instance']['hp'][str(node['actor'])]=[node['hp'][0]-1,node['hp'][1]]
  f.store._commit(draft);node['hp']=(node['hp'][0]-1,node['hp'][1]);node['next_attack']=999;before=copy.deepcopy(node)
  svc.install_after_store(p,committed_store=f.store.state);self.assertEqual(node,before)
 def test_owned_anchor_requires_actual_namespace_lease_same_scope(self):
  f,e,svc,j=self.start();svc.discard(j);anchor=(f.f.terrain.point[0]-200,f.f.terrain.point[1],1000,0)
  e.state.setdefault('career_semantics',{})['9']=dict(scope=e.scope,statuses=dict(taxue=dict(origin=anchor,until=f.clock()+7)))
  ctx=j.authority.original_context;action=dict(kind='movement',mode='return_anchor',destination=anchor)
  j=svc.begin(j.authority,[action],e.state,ctx);self.answer(f,j);p=svc.poll_prepare(j);self.assertEqual(p.path[-1][0],anchor[0])
  f.clock.advance(7.01)
  with self.assertRaises(ValueError):svc.validate(p)
 def test_private_auxiliary_after_store_keeps_exact_actor_and_geometry(self):
  for change in('same','replaced','moved'):
   with self.subTest(change=change):
    f,e,svc,j=self.start();svc.discard(j)
    node=copy.deepcopy(f.r.boss);node['actor']+=1
    node['physical']=(f.f.terrain.point[0]+700,f.f.terrain.point[1],1000,0)
    f.r.dungeon_units={node['actor']:node}
    j=svc.begin(j.authority,[dict(kind='rush_target',target=node['actor'])],e.state,j.authority.original_context)
    self.answer(f,j);p=svc.poll_prepare(j);svc.validate(p)
    draft=copy.deepcopy(p.after_store_state);draft.travel['instance']['hp'][str(node['actor'])]=[node['hp'][0]-1,node['hp'][1]]
    f.store._commit(draft);node['hp']=(node['hp'][0]-1,node['hp'][1])
    if change=='replaced':f.r.dungeon_units[node['actor']]=copy.deepcopy(node)
    elif change=='moved':node['physical']=(node['physical'][0]+1,*node['physical'][1:])
    before=copy.deepcopy((f.r.boss,f.r.dungeon_units))
    if change=='same':svc.install_after_store(p,committed_store=f.store.state)
    else:
     with self.assertRaises(m.MotionRejected):svc.install_after_store(p,committed_store=f.store.state)
    self.assertEqual((f.r.boss,f.r.dungeon_units),before)
 def test_distance_extension_is_added_once_and_never_creates_permission(self):
  f,e,svc,j=self.start();svc.discard(j);ctx=j.authority.original_context
  j=svc.begin(j.authority,[j.action,dict(kind='motion_distance_add_request',centimeters=120)],e.state,ctx)
  self.answer(f,j);p=svc.poll_prepare(j);self.assertEqual(p.path[-1][0]-p.path[0][0],420)
  with self.assertRaises(m.MotionRejected):svc.begin(j.authority,[j.action,dict(kind='motion_distance_add_request',centimeters=1001)],e.state,ctx)

if __name__=='__main__':unittest.main()
