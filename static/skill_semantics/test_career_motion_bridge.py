"""Candidate bridge injected only at test seams of actual Entry runtime.
Real temporary PurchaseStore,original raw authorization and primary quote.
"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_dungeon_packets import _cast_layout
import native_career_motion_bridge as b
import native_career_motion_owner as m

class MotionBridgeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self,career=9,root=20004001,*,description=False):
  profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=description
  f=audit.RouteCase(profile);self.addCleanup(f.close)
  if career==5 and root==17105001:
   # 黑雾当前是前方矩形；夹具Boss在玩家负X方向，实际172应朝向目标。
   from static.skill_semantics.audit_description_forms import route
   route(f,root,333)
  else:f.route(root,333)
  e=f.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(12):
   ps=f.skills.poll_replies();found=[p for p in ps if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  raw=found[0];phase=e.authorize(raw);ctx=_snapshot(f.r,dict(spell=root,observe_only=True));ctx.update(root=root,flow=333,generation=e.generation,ordinal=phase['ordinal'])
  return f,e,raw,phase,ctx
 def answer(self,f,pending):
  j=pending.job;f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for q in j.points])
 def prepared(self,**kw):
  f,e,raw,phase,ctx=self.start(**kw);p=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)]);self.assertIsInstance(p,b.Pending)
  self.answer(f,p);self.assertEqual(b.poll(e),[raw]);p=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)])
  self.assertIsInstance(p,b.Prepared);return f,e,raw,phase,ctx,p
 def actual_accept(self,f,e,raw,p,*,fail=False):
  # The bridge is now installed in production. Its registered original raw
  # owns motion/one Store directly;an extra copied Store in the old test seam
  # would violate the real periodic/ActionOwner exact committed-object proof.
  if fail:
   with patch.object(f.r,'_commit',side_effect=OSError('isolated joint Store failure')):return f.r.accepted([raw])
  return f.r.accepted([raw])
 def test_pending_ground_preserves_fee_rng_namespace_and_phase_then_returns_raw_only(self):
  f,e,raw,phase,ctx=self.start();before=copy.deepcopy((f.store.state,e.state,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  p=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)])
  self.assertIsInstance(p,b.Pending);self.assertTrue(b.owns_phase(e,phase,raw));self.assertFalse(phase.get('done'));self.assertEqual(b.poll(e),[])
  self.assertEqual((f.store.state,e.state,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.answer(f,p);self.assertEqual(b.poll(e),[raw]);self.assertEqual(b.poll(e),[])
  q=b.begin_or_ready(f.r,e,raw,phase,ctx,[]);self.assertIs(e.authorize(raw),phase);self.assertIsNone(e.authorize(q.visual));self.assertIn(31,_cast_layout(q.visual)[3])
 def test_same_original_damage_store_merge_preserves_primary_receipt_hp_and_single31(self):
  f,e,raw,phase,ctx,p=self.prepared(career=5,root=17105001,description=True);hp=f.r.boss['hp'];before=copy.deepcopy(f.store.state.powers)
  out=self.actual_accept(f,e,raw,p);visual=next(x for x in out if int.from_bytes(x[4:8],'big')==0x15f)
  self.assertEqual(_cast_layout(visual)[3].count(31),1);self.assertIn(37,_cast_layout(visual)[3]);self.assertTrue(phase['done']);self.assertLess(f.r.boss['hp'][0],hp[0])
  ins=f.store.state.travel['instance'];self.assertIn(p.proposal.receipt,ins['casts']);self.assertGreaterEqual(len(ins['casts']),2)
  hp_after=f.r.boss['hp'];e.state.setdefault('career_semantics',{})['another_hit_owner']=dict(layers=3)
  with self.assertRaises(ValueError):b.install(p,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],hp_after);self.assertEqual(e.state['career_semantics']['another_hit_owner']['layers'],3)
  self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified']);self.assertEqual(f.store.state.powers,before)
 def test_real_joint_store_failure_leaves_receipts_motion_and_main_quote_retryable(self):
  f,e,raw,phase,ctx,p=self.prepared(career=5,root=17105001,description=True);before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  # The generic production phase guard now retains the original raw instead
  # of propagating a pre-Store OSError to the socket.
  self.assertEqual(self.actual_accept(f,e,raw,p,fail=True),[])
  self.assertIn(raw,getattr(e,'_career_phase_retries',{}))
  self.assertTrue(b.retry_notification(e,raw,queued=True))
  self.assertEqual((f.store.state,e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(phase.get('done'))
  f.clock.advance(.26)
  from native_career_phase_guard import poll
  self.assertEqual(poll(e),[raw]);self.assertEqual(b.poll(e),[])
  self.actual_accept(f,e,raw,p);self.assertTrue(phase['done'])
  with self.assertRaises(ValueError):b.install(p,committed_store=f.store.state)
 def test_coalescer_preserves_hp_death_rewards_and_other_append_producers(self):
  f,e,raw,phase,ctx,p=self.prepared();draft=copy.deepcopy(f.store.state);ins=draft.travel['instance'];ins['casts']+=['primary:owned','death:owned'];ins['hp'][str(f.r.boss['actor'])]=[1,f.r.boss['hp'][1]];ins['dead'].append(f.r.boss['actor']);draft.wallets['coin']=123
  expect=copy.deepcopy(draft);joined=b.merge_store_draft(p,draft);expect.travel['instance']['casts'].append(p.proposal.receipt)
  self.assertEqual(joined,expect);b.validate_store_draft(p,joined);self.assertEqual(draft.travel['instance']['casts'][-2:],['primary:owned','death:owned'])
 def test_coalescer_rejects_foreign_instance_missing_duplicate_or_reordered_receipts(self):
  f,e,raw,phase,ctx,p=self.prepared()
  for mode in('instance','map','session','duplicate','missing'):
   draft=copy.deepcopy(p.proposal.after_store_state);ins=draft.travel['instance']
   if mode=='instance':ins['id']+=1
   elif mode=='map':ins['map_id']+=1
   elif mode=='session':ins['session']='foreign'
   elif mode=='duplicate':ins['casts'].append(p.proposal.receipt)
   else:ins['casts'].remove(p.proposal.receipt)
   with self.assertRaises(ValueError,msg=mode):b.validate_store_draft(p,draft)
 def test_coalescer_rejects_motion_proposal_with_unrelated_wallet_change(self):
  f,e,raw,phase,ctx,p=self.prepared()
  proposal=p.proposal;draft=copy.deepcopy(proposal.after_store_state)
  proposal.after_store_state.wallets['coin']=123
  with self.assertRaisesRegex(m.MotionRejected,'non-receipt Store changes'):
   p.bridge.service.validate_store_draft(proposal,draft)
  self.assertNotIn('coin',f.store.state.wallets)
  self.assertNotIn(proposal.receipt,f.store.state.travel['instance']['casts'])
 def test_motion_state_contains_only_motion_diff_not_passed_career_namespace(self):
  f,e,raw,phase,ctx=self.start();ctx['store_draft']=copy.deepcopy(f.store.state);ctx['store_draft'].powers[1]=(1,100)
  p=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)]);self.answer(f,p);b.poll(e);q=b.begin_or_ready(f.r,e,raw,phase,ctx,[])
  self.assertEqual(q.proposal.after_store_state.powers,f.store.state.powers)
  state=copy.deepcopy(e.state);state.setdefault('career_semantics',{})['hit']=dict(counter=8)
  self.assertEqual(b.merge_state(q,state)['career_semantics']['hit']['counter'],8)
 def test_capability_facts_bound_ground_only_never_claims_motion_or_arrival(self):
  f,e,raw,phase,ctx=self.start();facts=b.capability_facts(f.r,e,ctx)
  self.assertTrue(facts['forward_motion_owner_verified']);self.assertTrue(facts['backstep_owner_verified']);self.assertTrue(facts['pose_verified']);self.assertFalse(facts['career_motion_arrival_verified'])
  self.assertNotIn('motion_active',facts);self.assertNotIn('forward_native_proof',facts)
  f.f.terrain.have_sample=False
  with self.assertRaises(ValueError):b.capability_facts(f.r,e,ctx)
 def test_timeout_or_scene_change_returns_no_modified_packet_or_state(self):
  for kind in('timeout','scene','new'):
   f,e,raw,phase,ctx=self.start();p=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)]);before=copy.deepcopy(e.state)
   if kind=='timeout':f.clock.advance(1.6)
   elif kind=='scene':f.c.npcs.scene='f'*32
   else:e.cancel('other accepted cast')
   self.assertEqual(b.poll(e),[]);self.assertTrue(b.errors(e));self.assertEqual(e.state,before)
 def test_none_for_no_caster_movement_does_not_grant_npc_pull_or_speed(self):
  f,e,raw,phase,ctx=self.start();self.assertIsNone(b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='pull_target',target=f.r.boss['actor']),dict(kind='movement_speed_request',speed_multiplier=2)]))
 def test_true_phase_and_source_identity_required_not_modified_visual(self):
  f,e,raw,phase,ctx,p=self.prepared()
  with self.assertRaises(ValueError):b.begin_or_ready(f.r,e,p.visual,phase,ctx,[])
  with self.assertRaises(ValueError):b.begin_or_ready(f.r,e,raw,dict(phase),ctx,[])

 def test_actual_sealed_cast_first_stage_bianfu_retreat_is_discovered_and_applied_once(self):
  f,e,raw,phase,ctx=self.start(career=5,root=17103001,description=True)
  actions=b.first_cast_actions(f.r,e,phase);self.assertTrue(any(a['kind']=='retreat'for a in actions))
  # Same action explicitly supplied by phase renderer is deduplicated.
  pending=b.begin_or_ready(f.r,e,raw,phase,ctx,actions);self.assertIsInstance(pending,b.Pending);self.answer(f,pending);self.assertEqual(b.poll(e),[raw])
  p=b.begin_or_ready(f.r,e,raw,phase,ctx,actions);self.assertLess(p.proposal.path[-1][0],p.proposal.path[0][0]);self.assertEqual(_cast_layout(p.visual)[3].count(31),1)
  self.assertEqual(p.proposal.job.state,e.fresh_state(ctx['scope']))
  ph=dict(phase,ordinal=2);self.assertEqual(b.first_cast_actions(f.r,e,ph),[])
 def test_moving_origin_requeries_without_recharging_or_aborting_phase(self):
  for career,root in ((0,18105001),(5,17103001)):
   with self.subTest(career=career):
    f,e,raw,phase,ctx=self.start(career=career,root=root,description=True)
    p=b.begin_or_ready(f.r,e,raw,phase,ctx,[])
    self.assertIsInstance(p,b.Pending)
    saved=f.store.path.read_bytes();before=copy.deepcopy(e.state)
    x,y,z,layer=f.f.terrain.point;f.f.terrain.point=(x,y+120,z,layer)
    self.answer(f,p)
    self.assertEqual(b.poll(e),[])
    self.assertFalse(b.errors(e))
    row=next(iter(e._career_motion_bridge.rows.values()))
    pending=row['pending']
    self.assertEqual(pending.job.requeries,1)
    self.assertEqual(f.store.path.read_bytes(),saved);self.assertEqual(e.state,before)
    self.answer(f,pending)
    self.assertEqual(b.poll(e),[raw])
    ctx=_snapshot(f.r,dict(spell=root,observe_only=True))
    prepared=b.begin_or_ready(f.r,e,raw,phase,ctx,[])
    self.assertIsInstance(prepared,b.Prepared)
    self.assertEqual(prepared.proposal.path[0][1],y+120)
    self.actual_accept(f,e,raw,prepared)
    self.assertTrue(phase['done'])
    self.assertEqual(f.r.accepted([raw]),[])
 def test_cast_gate_can_suppress_old_prediction_before_original_encoding(self):
  profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
  f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  ctx=_snapshot(f.r,dict(spell=17103001,observe_only=True));plan=e.plan(17103001,991,0,ctx)
  self.assertTrue(b.should_skip_legacy_cast(e,plan));self.assertFalse(b.should_skip_legacy_cast(e,{}))
  plan['_career_cast'].batch.after_namespace # sealed plan,never rewrite its authority
  e.cancel('source revoked');e.generation+=1
  with self.assertRaises(ValueError):b.should_skip_legacy_cast(e,plan)
 def test_receipt_truncation_keeps_original_suffix_and_other_producers_in_order(self):
  f,e,raw,phase,ctx=self.start();draft=copy.deepcopy(f.store.state);draft.travel['instance']['casts']=['old:'+str(i)for i in range(256)];f.store._commit(draft)
  pending=b.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)]);self.answer(f,pending);b.poll(e);p=b.begin_or_ready(f.r,e,raw,phase,ctx,[])
  main=copy.deepcopy(f.store.state);main.travel['instance']['casts']=(main.travel['instance']['casts']+['main:one','death:two'])[-256:]
  joined=b.merge_store_draft(p,main);self.assertEqual(joined.travel['instance']['casts'][-3:],['main:one','death:two',p.proposal.receipt]);self.assertEqual(len(joined.travel['instance']['casts']),256)
  bad=copy.deepcopy(main);bad.travel['instance']['casts'][2],bad.travel['instance']['casts'][3]=bad.travel['instance']['casts'][3],bad.travel['instance']['casts'][2]
  with self.assertRaises(ValueError):b.merge_store_draft(p,bad)
  self.assertEqual(b.merge_store_draft(p,joined),joined)
 def test_modified_state_or_fake_motion_hp_delta_cannot_borrow_sealed_receipt_authority(self):
  f,e,raw,phase,ctx,p=self.prepared();p.proposal.after_store_state.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,2]
  with self.assertRaises(ValueError):b.merge_store_draft(p,f.store.state)

 def test_public_actual_damage_and_motion_keep_raw_authority_and_shared_store(self):
  from static.combat import test_entry_world as public
  from native_entry_world import snapshot
  public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  e.profile['_description_semantics_enabled']=True;e._refresh_resources()
  sample=w._sample();pos=(*sample['physical_position'],sample['position'][3])
  for i,node in enumerate(w.state['mobs'].values()):
   q=(pos[0]+300,pos[1]+i*30,pos[2],pos[3]);node['physical_position']=q;node['wire_position']=(q[0],q[1],q[2]/2,q[3])
  f.route(17106001,772)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  found=[]
  for _ in range(20):
   ps=f.skills.poll_replies();found=[p for p in ps if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.f.clock.now+=.1
  raw=found[0];phase=e.authorize(raw);ctx=snapshot(w,dict(spell=17106001,observe_only=True))
  q=b.begin_or_ready(w,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)]);j=q.job
  f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**x,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for x in j.points]);self.assertEqual(b.poll(e),[raw]);p=b.begin_or_ready(w,e,raw,phase,ctx,[])
  out=w.accepted([raw])
  visual=next(x for x in out if int.from_bytes(x[4:8],'big')==0x15f);self.assertEqual(_cast_layout(visual)[3].count(31),1);self.assertIn(37,_cast_layout(visual)[3])
  before=copy.deepcopy(w.state)
  with self.assertRaises(ValueError):b.install(p,committed_store=w.store.state)
  self.assertEqual(w.state,before);self.assertTrue(phase['done'])

if __name__=='__main__':unittest.main()
