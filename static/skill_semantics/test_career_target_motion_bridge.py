"""Actual phase/ActionOwner/Incoming/temp Store integration. No game input.
Incoming knockback fixture is an explicit local effect source,not a claim an
unrecovered original animation/control predicate has been found.
"""
from pathlib import Path
from dataclasses import replace
import copy,json,math,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_facing_fact import POLICY as FACING_POLICY
import native_career_target_motion_bridge as b
import native_career_target_motion as motion
import native_career_phase_bridge as phase_bridge
import native_career_action_owner as actions

class TargetBridgeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def facing(self,owner):
  original=owner.terrain.player_sample
  def sample(scene,actor,mid):
   x=original(scene,actor,mid)
   return dict(x,scene=scene,actor=str(actor),map_id=mid,native_facing=dict(known=True,policy=FACING_POLICY,getter=0x1a91640,component_getter=0x182d6f0,direction_mode=2,vector=[1.,0.],unit=[1.,0.],physical_vector=[1.,0.]))
  owner.terrain.player_sample=sample
 def phase(self,*,native_facing=True):
  profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close)
  if native_facing:self.facing(f.r)
  x,y,z,layer=f.f.terrain.point;f.r.boss['physical']=(x+300,y,z,layer);f.r.boss['wire']=(x+300,y,math.trunc(z/2),layer)
  f.route(17106001,333);e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  found=[]
  for _ in range(20):
   ps=f.skills.poll_replies();found=[p for p in ps if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  return f,e,found[0],e.authorize(found[0])
 def answer(self,owner,p):
  for req in p.job.requests:
   if req.ticket:owner.terrain.results[req.ticket]=dict(scene=p.job.authority.scope[2],points=[dict(**q,ok=True,physical_z=req.target.physical[2],wire_z=math.trunc(req.target.physical[2]/2),z_factor=2)for q in req.points])
 def run_phase(self,f,e,raw,phase,*,fail=False):
  # Observe actual production hooks. No phase.finish replacement,synthetic
  # exception or manual post-Store target install is used on this path.
  import native_career_target_runtime as runtime
  original_prepare=runtime.phase_prepare;original_install=b.install;captured=[];self.last_installs=[]
  def prepare(*args,**kw):
   p=original_prepare(*args,**kw);captured.append(p);return p
  def install(*args,**kw):
   result=original_install(*args,**kw);self.last_installs.append(result);return result
  with patch.object(runtime,'phase_prepare',side_effect=prepare),patch.object(b,'install',side_effect=install):
   if fail:
    with patch.object(f.store,'_commit',side_effect=OSError('isolated save failure')):out=f.r.accepted([raw])
   else:out=f.r.accepted([raw])
  return captured[-1]if captured else None,out
 def test_actual_phase_pending_never_stores_damage_or_control_then_fresh_quote_installs(self):
  f,e,raw,phase=self.phase();before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  p,out=self.run_phase(f,e,raw,phase);self.assertIsInstance(p,b.Pending);self.assertEqual(out,[]);self.assertEqual((f.store.state,e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(self.last_installs)
  self.answer(f.r,p);self.assertEqual(e.poll(),[raw]);self.assertEqual(e.poll(),[]);count=len(f.r.terrain.calls)
  q,out=self.run_phase(f,e,raw,phase);self.assertIsInstance(q,b.Prepared);self.assertTrue(out);self.assertEqual(len(f.r.terrain.calls),count)
  self.assertIsNot(q.action,p.source.action);self.assertNotEqual(q.action.token,p.source.action.token)
  hp=f.r.boss['hp'];self.assertEqual(len(self.last_installs),1);result=self.last_installs[0];self.assertFalse(result['cancelled']);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(len(result['packets']),2)
  self.assertNotIn(q.proposal.receipt,f.store.state.travel['instance']['casts']);from native_career_target_runtime import blocks_ai;self.assertTrue(blocks_ai(f.r,e,f.r.boss['actor']))
  self.assertTrue(f.r.boss['owned_facing_verified']);self.assertEqual(f.r.boss['owned_facing_radians'],struct.unpack('>f',result['packets'][-1][-5:-1])[0])
  frozen=copy.deepcopy((f.store.state,f.r.boss));again,duplicate=self.run_phase(f,e,raw,phase);self.assertIsNone(again);self.assertFalse(self.last_installs);self.assertEqual((f.store.state,f.r.boss),frozen)
 def test_actual_local_server_emit_accepts_committed_and_unexecuted_payloads(self):
  # Exercise the production logger with a fixture socket.
  from native_local_server import LocalServer
  for native in(True,False):
   f,e,raw,phase=self.phase(native_facing=native)
   with patch('native_local_server.socket.socket') as socket_factory:
    socket_factory.return_value.getsockname.return_value=('127.0.0.1',0)
    server=LocalServer(ROOT/'player_speed_candidate.dat',Path(f.f.tmp.name)/'actual_emit.jsonl')
   self.addCleanup(server.close);f.r.emit=server.emit
   p,out=self.run_phase(f,e,raw,phase)
   if native:
    self.assertIsInstance(p,b.Pending);self.answer(f.r,p);self.assertEqual(e.poll(),[raw]);p,out=self.run_phase(f,e,raw,phase)
   self.assertTrue(out);rows=[json.loads(x)for x in server.log_path.read_text(encoding='utf8').splitlines()]
   expected='career_target_motion_committed'if native else'career_target_motion_unexecuted'
   record=next(r for r in rows if r['kind']==expected);self.assertEqual(record['source_event'],p.event_id)
   self.assertEqual(len(self.last_installs),int(native))
 def test_phase_requote_after_other_hp_namespace_store_uses_new_hp_never_old_proposal(self):
  f,e,raw,phase=self.phase();p,_=self.run_phase(f,e,raw,phase);self.answer(f.r,p)
  old_hp=f.r.boss['hp'][0];state=copy.deepcopy(f.store.state);state.travel['instance']['hp'][str(f.r.boss['actor'])][0]-=17;f.store._commit(state);f.r.boss['hp']=(old_hp-17,f.r.boss['hp'][1]);e.state.setdefault('external_ns',{})['control']=7
  self.assertEqual(e.poll(),[raw]);q,out=self.run_phase(f,e,raw,phase);self.assertIsInstance(q,b.Prepared);self.assertEqual(q.proposal.job.before_store.travel['instance']['hp'][str(f.r.boss['actor'])][0],old_hp-17)
  hp=f.r.boss['hp'];self.assertEqual(len(self.last_installs),1);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(e.state['external_ns']['control'],7)
 def test_real_joint_phase_store_failure_no_installed_target_or_old_rng_then_retry(self):
  f,e,raw,phase=self.phase();p,_=self.run_phase(f,e,raw,phase);self.answer(f.r,p);self.assertEqual(e.poll(),[raw]);before=copy.deepcopy((e.state,f.r.boss,f.store.state,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  failed,out=self.run_phase(f,e,raw,phase,fail=True);self.assertEqual(out,[]);self.assertIsInstance(failed,b.Prepared)
  self.assertEqual((e.state,f.r.boss,f.store.state,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(self.last_installs)
  f.clock.advance(.26);q,out=self.run_phase(f,e,raw,phase);self.assertTrue(out);self.assertEqual(len(self.last_installs),1);self.assertFalse(self.last_installs[0]['cancelled'])
 def effect(self):
  profile=copy.deepcopy(self.profiles[9]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills;self.facing(f.r)
  ctx=_snapshot(f.r,dict(spell=0,observe_only=True));ctx.update(root=0,flow=99,generation=e.generation,ordinal=0,event_id='actual-effect:99',target=f.r.boss['actor'],target_generation=id(f.r.boss))
  e.state=e.fresh_state(ctx['scope']);e.scope=ctx['scope'];a=dict(kind='control_request',control='knockback',seconds=2,source_root=20004001,target=f.r.boss['actor']);ctx['target_motion_actions']=[a]
  def quote():return actions.prepare_actions(f.r,e,[a],e.state,ctx,cooldowns=f.r.cooldowns)
  return f,e,ctx,a,quote
 def test_actual_source_must_install_first_no_extra_private_receipt_and_delayed_stop(self):
  f,e,ctx,a,quote=self.effect();source=quote();p=b.begin_or_ready(f.r,e,source,ctx);self.assertIsInstance(p,b.Pending);self.answer(f.r,p);ready=b.poll_effects(e);self.assertEqual(ready,[p]);self.assertEqual(b.poll_effects(e),[]);self.assertEqual(b.poll(e),[])
  final=quote();q=b.begin_or_ready(f.r,e,final,ctx);self.assertIsInstance(q,b.Prepared);self.assertEqual(q.after_store_state.travel['instance']['casts'],final.after_store_state.travel['instance']['casts'])
  f.store._commit(q.after_store_state)
  with self.assertRaises(ValueError):q.bridge.service.validate_after_store(q.proposal,committed_store=f.store.state)
  actions.install_after_store(final,cooldowns=f.r.cooldowns,committed_store=f.store.state);result=b.install(q,committed_store=f.store.state);self.assertFalse(result['cancelled']);self.assertEqual(len(result['packets']),2)
  f.clock.advance(q.proposal.paths[0].duration+.01);self.assertEqual(len(b.tick(e,owner=f.r)),1);self.assertFalse(b.blocks_ai(e,f.r,f.r.boss['actor']))
 def test_geometry_rebind_rejects_new_point_target_lifetime_or_facing(self):
  for mode in('pose','lifetime','facing'):
   f,e,ctx,a,quote=self.effect();a.update(kind='pull_target');a.pop('control',None);a.pop('seconds',None);ctx['target_motion_actions']=[a]
   p=b.begin_or_ready(f.r,e,quote(),ctx);self.answer(f.r,p)
   if mode=='pose':f.r.boss['physical']=(f.r.boss['physical'][0]+1,*f.r.boss['physical'][1:])
   elif mode=='lifetime':f.r.boss=copy.deepcopy(f.r.boss);ctx['target_generation']=id(f.r.boss)
   else:
    old=f.r.terrain.player_sample
    def face(*args):
     s=old(*args);s['native_facing']['vector']=[0.,1.];s['native_facing']['unit']=[0.,1.];return s
    f.r.terrain.player_sample=face
   result=b.begin_or_ready(f.r,e,quote(),ctx);self.assertIsInstance(result,b.Unexecuted,mode);self.assertTrue(result.unexecuted_deferred)
 def test_cancel_pending_does_not_emit_motion_or_reuse_old_source_epoch(self):
  f,e,ctx,a,quote=self.effect();p=b.begin_or_ready(f.r,e,quote(),ctx);self.assertEqual(b.cancel(e,owner=f.r),());self.answer(f.r,p)
  self.assertEqual(b.poll_effects(e),[])
  with self.assertRaises(ValueError):p.bridge.service.geometry_poll(p.job)
 def test_new_source_without_displacement_cancels_obsolete_geometry(self):
  f,e,ctx,a,quote=self.effect();p=b.begin_or_ready(f.r,e,quote(),ctx);ctx['target_motion_actions']=[]
  final=actions.prepare_actions(f.r,e,[],e.state,ctx,cooldowns=f.r.cooldowns);self.assertIsNone(b.begin_or_ready(f.r,e,final,ctx));self.assertFalse(p.bridge.rows)
 def test_no_synthetic_phase_or_unsealed_source_can_request_movement(self):
  f,e,ctx,a,quote=self.effect()
  with self.assertRaises(ValueError):b.begin_or_ready(f.r,e,{},ctx)
  with self.assertRaises(ValueError):b.begin_or_ready(f.r,e,quote(),ctx,packet=b'fake',phase={})

 def run_incoming(self,f,e,*,fail=False):
  import native_career_target_runtime as runtime
  from native_career_mechanic_dispatch import Builder
  original_add=Builder.add;original_prepare=runtime.incoming_prepare;original_install=b.install;captured=[];self.last_installs=[]
  def add(builder,event,**overrides):
   result=original_add(builder,event,**overrides)
   # Explicit local knockback fixture source,through the actual Builder and
   # Incoming transition;not an asserted original Yihua gameplay effect.
   if event=='incoming'and builder.context.get('attacker'):
    builder.actions.append(dict(kind='control_request',control='knockback',seconds=2,source_root=20004001,target=builder.context['attacker']))
   return result
  def prepare(*args,**kw):
   try:p=original_prepare(*args,**kw)
   except runtime.AwaitIncomingGround as wait:
    captured.append(wait.marker);raise
   captured.append(p);return p
  def install(*args,**kw):
   result=original_install(*args,**kw);self.last_installs.append(result);return result
  with patch.object(Builder,'add',add),patch.object(runtime,'incoming_prepare',side_effect=prepare),patch.object(b,'install',side_effect=install):
   if fail:
    with patch.object(f.store,'_commit',side_effect=OSError('incoming joint save failure')):out=f.r._attack(f.f.terrain.point)
   else:out=f.r._attack(f.f.terrain.point)
  return captured[-1]if captured else None,out
 def incoming_case(self):
  profile=copy.deepcopy(self.profiles[9]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  f.f.mall._restore=lambda:f.effect.powers.update(f.store.state.powers);f.r.rng.seed(1);return f,e
 def test_actual_incoming_pipeline_waits_before_hp_and_effect_store_requotes_without_fake_phase(self):
  f,e=self.incoming_case();before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.rng.getstate(),f.r.flow));disk=f.store.path.read_bytes();p,out=self.run_incoming(f,e)
  self.assertIsInstance(p,b.Pending);self.assertIsNone(p.raw);self.assertIsNone(p.phase);self.assertEqual(out,[]);self.assertEqual((f.store.state,e.state,f.r.boss,f.r.rng.getstate(),f.r.flow),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse(e.issued);self.answer(f.r,p);from native_career_target_runtime import incoming_ready;self.assertTrue(incoming_ready(f.r,e));calls=len(f.r.terrain.calls)
  q,out=self.run_incoming(f,e);self.assertIsInstance(q,b.Prepared);self.assertTrue(out);self.assertEqual(len(f.r.terrain.calls),calls);self.assertIsNot(q.source,p.source)
  self.assertTrue(getattr(e,'_career_incoming_receipts',{}));self.assertEqual(len(self.last_installs),1);self.assertFalse(self.last_installs[0]['cancelled']);self.assertFalse(e.issued)
 def test_actual_incoming_save_failure_rolls_back_original_flow_rng_and_all_hp_no_move(self):
  f,e=self.incoming_case();p,_=self.run_incoming(f,e);self.answer(f.r,p);from native_career_target_runtime import incoming_ready;self.assertTrue(incoming_ready(f.r,e));before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.rng.getstate(),f.r.flow));disk=f.store.path.read_bytes()
  with self.assertRaises(OSError):self.run_incoming(f,e,fail=True)
  self.assertEqual((f.store.state,e.state,f.r.boss,f.r.rng.getstate(),f.r.flow),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(getattr(e,'_career_incoming_receipts',{}))
  q,out=self.run_incoming(f,e);self.assertTrue(out);self.assertEqual(len(self.last_installs),1);self.assertFalse(self.last_installs[0]['cancelled'])

 def test_public_final_action_counter_hp_and_control_world_installs_before_motion(self):
  from static.combat import test_entry_world as public
  from native_entry_world import snapshot
  public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  ctx=snapshot(w,dict(spell=17105001,observe_only=True));actor=next(iter(w.state['mobs']));ctx.update(root=0,flow=813,generation=e.generation,ordinal=0,event_id='public-effect:813',target=actor,target_generation=w.state['mobs'][actor]['generation'])
  e.state=e.fresh_state(ctx['scope']);e.scope=ctx['scope'];control=dict(kind='control_request',control='knockback',seconds=2,target=actor,source_root=17105001);damage=dict(kind='followup_damage',target=actor,multiplier=.0001,source_root=17105001);ctx['target_motion_actions']=[control]
  def source():return actions.prepare_actions(w,e,[damage,control],e.state,ctx,cooldowns=w.cooldowns)
  first=source();self.assertTrue(first.quotes);p=b.begin_or_ready(w,e,first,ctx);self.answer(w,p);self.assertEqual(b.poll_effects(e),[p]);final=source();q=b.begin_or_ready(w,e,final,ctx)
  b.validate_store_draft(q,final.after_store_state);w.store._commit(final.after_store_state);out=actions.install_after_store(final,cooldowns=w.cooldowns,committed_store=w.store.state)
  w._install_hit(out['after_world_state'],out['quotes'],(17105001,813),dict(entry_controller=id(e)),dict(skill_id=17105001));hp=tuple(w.state['mobs'][actor]['hp']);self.assertLess(hp[0],first.targets[0].before['hp'][0])
  result=b.install(q,committed_store=w.store.state);self.assertFalse(result['cancelled']);self.assertEqual(tuple(w.state['mobs'][actor]['hp']),hp);self.assertEqual(len(result['packets']),2)
  self.assertTrue(w.state['mobs'][actor]['owned_facing_verified']);self.assertIn('not native observation',w.state['mobs'][actor]['owned_facing_origin'])
 def test_target_death_during_wait_requote_never_moves_or_restores_dead_target(self):
  f,e,raw,phase=self.phase();p,_=self.run_phase(f,e,raw,phase);self.answer(f.r,p);f.r.boss['hp']=(0,f.r.boss['hp'][1]);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(f.r.boss['hp']);f.store._commit(draft)
  # Geometry readiness itself grants nothing;final original quote must reject
  # or remove the no-longer-live effect target.
  self.assertEqual(e.poll(),[raw])
  q,out=self.run_phase(f,e,raw,phase);self.assertIsNone(q);self.assertEqual(f.r.boss['hp'][0],0);self.assertFalse(p.bridge.service.active)

 def test_private_derived_damage_receipt_does_not_conflict_with_target_sameStore(self):
  profile=copy.deepcopy(self.profiles[2]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  ctx=_snapshot(f.r,dict(spell=0,observe_only=True));actor=f.r.boss['actor'];ctx.update(root=0,flow=914,generation=e.generation,ordinal=0,event_id='private-counter:914',target=actor,target_generation=id(f.r.boss))
  e.state=e.fresh_state(ctx['scope']);e.scope=ctx['scope'];control=dict(kind='control_request',control='knockback',seconds=2,target=actor,source_root=15305001);damage=dict(kind='counter_attack',target=actor,multiplier=.0001,source_root=15305001);ctx['target_motion_actions']=[control]
  def source():return actions.prepare_actions(f.r,e,[damage,control],e.state,ctx,cooldowns=f.r.cooldowns)
  first=source();self.assertTrue(first.quotes);p=b.begin_or_ready(f.r,e,first,ctx);self.answer(f.r,p);b.poll_effects(e);final=source();q=b.begin_or_ready(f.r,e,final,ctx)
  self.assertEqual(q.after_store_state.travel['instance']['casts'],final.after_store_state.travel['instance']['casts']);self.assertTrue(final.after_store_state.travel['instance']['casts'])
  actions.validate_store_draft(final,q.after_store_state);b.validate_store_draft(q,q.after_store_state);f.store._commit(q.after_store_state)
  actions.install_after_store(final,cooldowns=f.r.cooldowns,committed_store=f.store.state);hp=tuple(f.r.boss['hp']);result=b.install(q,committed_store=f.store.state)
  self.assertFalse(result['cancelled']);self.assertEqual(tuple(f.r.boss['hp']),hp);self.assertEqual(hp,tuple(f.store.state.travel['instance']['hp'][str(actor)]));self.assertNotIn(q.proposal.receipt,f.store.state.travel['instance']['casts'])

 def test_actual_public_multi_target_phase_deferred_pull_uses_sealed_generation_map(self):
  from static.combat import test_entry_world as public
  public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);f.r=f.w;f.store=f.f.store;f.clock=f.f.clock;e=f.skills.entry_skills
  e.profile['_description_semantics_enabled']=True
  # Explicit weak-player fixture keeps several real public guards alive.
  from native_dungeon_damage import TYPE_WIRES
  for index in(2,3,7,8):e.profile['fight'][index]=1
  for attack,defense in TYPE_WIRES.values():e.profile['fight'][attack]=0
  e._refresh_resources();f.r.scene='a'*32;f.c.npcs.scene='a'*32;f.r.state['scene']='a'*32
  for node in f.r.state['mobs'].values():node['scene']='a'*32
  self.facing(f.r);s=f.r._sample();pos=(*s['physical_position'],s['position'][3])
  for i,node in enumerate(f.r.state['mobs'].values()):
   q=(pos[0]+300,pos[1]+i*30,pos[2],pos[3]);node['physical_position']=q;node['wire_position']=(q[0],q[1],math.trunc(q[2]/2),q[3])
  f.route(17106001,517);self.assertTrue(e.last_result['accepted']);found=[]
  for _ in range(20):
   ps=f.skills.poll_replies();found=[p for p in ps if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.now+=.1
  raw=found[0];phase=e.authorize(raw);p,out=self.run_phase(f,e,raw,phase);self.assertTrue(isinstance(p,b.Pending),type(p).__name__);self.assertGreaterEqual(len(p.job.requests),2)
  self.answer(f.r,p);self.assertEqual(e.poll(),[raw]);q,out=self.run_phase(f,e,raw,phase);self.assertTrue(out);self.assertEqual(len(self.last_installs),1);result=self.last_installs[0];self.assertFalse(result['cancelled']);self.assertEqual(len(result['applied']),len(p.job.requests))

 def test_lingse_missing_native_facing_defers_pull_but_real_damage_completes(self):
  f,e,raw,phase=self.phase(native_facing=False);hp=f.r.boss['hp'][0];p,out=self.run_phase(f,e,raw,phase)
  self.assertIsInstance(p,b.Unexecuted);self.assertIn('native facing',p.reason);self.assertTrue(out);self.assertLess(f.r.boss['hp'][0],hp);self.assertTrue(phase['done']);self.assertTrue(p.unexecuted_deferred[0]['target_motion_unexecuted'])
 def test_expired_or_bad_terrain_motion_retries_raw_then_original_damage_completes(self):
  for mode in('timeout','bad'):
   f,e,raw,phase=self.phase();hp=f.r.boss['hp'][0];p,_=self.run_phase(f,e,raw,phase)
   if mode=='timeout':f.clock.advance(1.6)
   else:
    self.answer(f.r,p);ticket=p.job.requests[0].ticket;f.r.terrain.results[ticket]['points'][1]['physical_z']=float('nan')
   self.assertEqual(e.poll(),[raw]);q,out=self.run_phase(f,e,raw,phase);self.assertIsInstance(q,b.Unexecuted);self.assertTrue(out);self.assertLess(f.r.boss['hp'][0],hp);self.assertFalse(p.bridge.service.active)
 def test_effect_missing_facing_is_explicit_unexecuted_no_fabricated_old_cast_angle(self):
  f,e,ctx,a,quote=self.effect();a.update(kind='pull_target');a.pop('control',None);a.pop('seconds',None);ctx['target_motion_actions']=[a]
  original=f.r.terrain.player_sample
  def sample(*args):
   s=original(*args);s.pop('native_facing',None);return s
  f.r.terrain.player_sample=sample;p=b.begin_or_ready(f.r,e,quote(),ctx);self.assertIsInstance(p,b.Unexecuted);self.assertFalse(p.packets);self.assertFalse(p.bridge.service.jobs)

 def test_missing_terrain_request_capability_is_unexecuted_not_a_damage_rejection(self):
  f,e,ctx,a,quote=self.effect();source=quote();before=copy.deepcopy((f.store.state,e.state))
  with patch.object(f.r.terrain,'request',None):p=b.begin_or_ready(f.r,e,source,ctx)
  self.assertIsInstance(p,b.Unexecuted);self.assertIn('terrain',p.reason);self.assertEqual((f.store.state,e.state),before)

if __name__=='__main__':unittest.main()
