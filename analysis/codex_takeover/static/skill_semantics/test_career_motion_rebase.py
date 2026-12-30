"""Real NPC attacks during original motion ground wait;TempStore only."""
from pathlib import Path
from dataclasses import replace
import copy,sys,unittest,weakref
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import test_career_motion_bridge as fixtures
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_knack_effects import expand_groups
from native_wudu_bianfu import POJUN
import native_career_motion_bridge as bridge
import native_career_motion_owner as motion
import native_dungeon_runtime as runtime
import native_combat_effect_pipeline as pipeline

class MotionRebaseTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixtures.MotionBridgeTests.setUpClass();cls.profiles=fixtures.MotionBridgeTests.profiles
 def start(self,career=9,root=20004001,*,description=False,pojun=False,action=None,pose_y=0,receipt_count=0):
  if not pojun:
   f,e,raw,phase,ctx=fixtures.MotionBridgeTests.start(self,career,root,description=description)
  else:
   p=copy.deepcopy(self.profiles[5]);p['_knack_deco_groups']=[POJUN];p['deco_ids']=expand_groups([POJUN])
   f=audit.RouteCase(p);self.addCleanup(f.close);f.effect.powers[9]=(10,1000);f.route(17103001,333);e=f.skills.entry_skills
   for _ in range(12):
    ps=f.skills.poll_replies();found=[p for p in ps if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default']
    if found:break
    f.clock.advance(.1)
   raw=found[0];phase=e.authorize(raw);ctx=_snapshot(f.r,dict(spell=17103001,observe_only=True))
  if pose_y:
   x,y,z,layer=f.f.terrain.point;f.f.terrain.point=(x,y+pose_y,z,layer)
   ctx=_snapshot(f.r,dict(spell=root,observe_only=True))
  if receipt_count:
   draft=copy.deepcopy(f.store.state);draft.travel['instance']['casts']=[f'audit:receipt:{i}'for i in range(receipt_count)];f.r._commit(draft)
  requested=[action]if action is not None else[]if description else[dict(kind='retreat',distance_cm=300)]
  pending=bridge.begin_or_ready(f.r,e,raw,phase,ctx,requested)
  self.assertIsInstance(pending,bridge.Pending)
  return f,e,raw,phase,ctx,pending
 def answer(self,f,pending):fixtures.MotionBridgeTests.answer(self,f,pending)
 def receipt(self,f,name):
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[name])[-256:];f.r._commit(draft)
 def attack(self,f,e,*,fail=False,record=True,check_bad=False,seed=1):
  captures=[];changes=[];plans=[];raw=[];quote=runtime.quote_npc_attack;ordered=pipeline.quote
  capture_real=bridge.capture_incoming;committed_real=bridge.committed_incoming;f.r.rng.seed(seed)
  def capture(*args,**kw):
   p=capture_real(*args,**kw);captures.append(p);return p
  def npc(*args,**kw):
   p=quote(*args,**kw)
   if not p['non_damaging']:raw.append(copy.deepcopy(p))
   return p
  def incoming(*args,**kw):
   p=ordered(*args,**kw);plans.append(p);return p
  def committed(c,p,q,**kw):
   if not record:return None
   if check_bad:
    bad=dict(q,target=q['target']+1)
    with self.assertRaises(motion.MotionRejected):committed_real(c,p,bad,strict=True)
   result=committed_real(c,p,q,strict=True);changes.append(result);return result
  with patch('native_dungeon_runtime.quote_npc_attack',side_effect=npc),patch('native_combat_effect_pipeline.quote',side_effect=incoming),patch.object(bridge,'capture_incoming',side_effect=capture),patch.object(bridge,'committed_incoming',side_effect=committed):
   if fail:
    with patch('native_purchase_store.os.replace',side_effect=OSError('incoming save failed')):
     with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
   else:self.assertTrue(f.r._attack(f.f.terrain.point))
  self.assertEqual(len(captures),1);self.assertIsNotNone(captures[0]);self.assertTrue(plans);self.assertTrue(raw)
  self.assertFalse(captures[0].service.incoming_starts)
  self.assertEqual(len(changes),int(record and not fail))
  return captures[0],plans[-1],raw[-1],changes[-1]if changes else None
 def ready(self,f,e,raw,phase,ctx,pending):
  self.answer(f,pending);self.assertEqual(bridge.poll(e),[raw]);current=_snapshot(f.r,dict(spell=phase['root'],observe_only=True))
  p=bridge.begin_or_ready(f.r,e,raw,phase,current,[]);self.assertIsInstance(p,bridge.Prepared);return p
 def test_baohun_ground_readiness_cannot_cover_a_later_unrelated_entry_change(self):
  f,e,raw,phase,ctx,pending=self.start(5,17101001,description=True)
  before=e.state;after=copy.deepcopy(before)
  e.common.mark_readiness(e,after,[]);after['version']+=1;e.state=after
  pending.bridge.service.ground_readiness_granted(before,after)
  self.assertEqual(pending.bridge.service.baohun_readiness[0],pending.job.signature)
  e.state['air_until']=f.clock()+10
  self.answer(f,pending)
  self.assertEqual(bridge.poll(e),[])
  self.assertTrue(bridge.errors(e))
  self.assertFalse(phase.get('done'))
  self.assertNotIn('career_motion_issued',e.state['status'])

 def test_real_legacy_npc_hit_rebases_waiting_paid_dodge_and_keeps_latest_hp(self):
  f,e,raw,phase,ctx,pending=self.start();hp=f.store.state.powers[0];old=pending.job
  self.attack(f,e);hurt=f.store.state.powers[0];self.assertLess(hurt[0],hp[0])
  p=self.ready(f,e,raw,phase,ctx,pending);self.assertIsNot(p.proposal.job,old)
  self.assertEqual(p.proposal.after_store_state.powers[0],hurt);self.assertIs(e.authorize(raw),phase)
  joined=bridge.merge_store_draft(p,f.store.state);bridge.validate_store_draft(p,joined);f.store._commit(joined)
  result=bridge.install(p,committed_store=f.store.state)
  self.assertFalse(result['arrival_verified']);self.assertEqual(f.store.state.powers[0],hurt)
 def test_real_career_incoming_namespace_receipt_rebases_without_erasing_it(self):
  f,e,raw,phase,ctx,pending=self.start(description=True);self.attack(f,e)
  ns=copy.deepcopy(e.state.get('career_semantics'));self.assertTrue(getattr(e,'_career_incoming_receipts',{}))
  p=self.ready(f,e,raw,phase,ctx,pending);merged=bridge.merge_state(p,e.state)
  self.assertEqual(merged.get('career_semantics'),ns)
  self.assertEqual(p.proposal.after_store_state.powers[0],f.store.state.powers[0])
 def test_real_pojun_shield_break_removed_buff_is_not_resurrected_by_rebase(self):
  f,e,raw,phase,ctx,pending=self.start(pojun=True);buffs=e.state['buffs'].get(str(e.actor),{})
  self.assertIn('171091',buffs);self.attack(f,e)
  self.assertNotIn('171091',e.state['buffs'].get(str(e.actor),{}));self.assertEqual(f.effect.powers[9][0],0)
  p=self.ready(f,e,raw,phase,ctx,pending);state=bridge.merge_state(p,e.state)
  self.assertNotIn('171091',state['buffs'].get(str(e.actor),{}));self.assertEqual(p.proposal.job.before_powers[9][0],0)
 def test_without_real_incoming_proof_mutated_hp_or_namespace_still_rejects(self):
  for kind in('hp','state','wallet'):
   f,e,raw,phase,ctx,pending=self.start()
   if kind=='state':e.state['status']['foreign']='not incoming'
   else:
    draft=copy.deepcopy(f.store.state)
    if kind=='hp':draft.powers[0]=(draft.powers[0][0]-1,draft.powers[0][1])
    else:draft.wallets['coin']=draft.wallets.get('coin',0)+1
    f.store._commit(draft)
   self.answer(f,pending);self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e));self.assertFalse(phase.get('done'))
 def test_extra_unobserved_change_after_real_hit_cannot_borrow_proof(self):
  f,e,raw,phase,ctx,pending=self.start();self.attack(f,e);draft=copy.deepcopy(f.store.state);draft.wallets['coin']=draft.wallets.get('coin',0)+7;f.store._commit(draft)
  self.answer(f,pending);self.assertEqual(bridge.poll(e),[]);self.assertEqual(f.store.state.wallets['coin'],draft.wallets['coin'])
 def test_failed_incoming_store_is_not_a_commit_proof_or_a_dodge_cancellation(self):
  f,e,raw,phase,ctx,pending=self.start();old=pending.job
  capture,plan,q,_=self.attack(f,e,fail=True,record=False)
  with self.assertRaises(motion.MotionRejected):bridge.committed_incoming(capture,plan,q,strict=True)
  self.assertIs(pending.bridge.service.refresh(old),old)
  p=self.ready(f,e,raw,phase,ctx,pending);self.assertEqual(p.proposal.after_store_state.powers[0],f.store.state.powers[0])
 def test_same_profile_scope_pose_and_target_lifecycle_remain_required(self):
  for kind in('new','scene','profile','pose'):
   f,e,raw,phase,ctx,pending=self.start();self.attack(f,e)
   if kind=='new':e.cancel('other accepted cast')
   elif kind=='scene':f.c.npcs.scene='f'*32
   elif kind=='profile':e.profile['level']+=1
   else:f.f.terrain.point=(f.f.terrain.point[0]+61,*f.f.terrain.point[1:])
   self.answer(f,pending);self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e))
 def test_prepared_notified_motion_refreshes_after_real_incoming_before_raw_retry(self):
  f,e,raw,phase,ctx,pending=self.start();old=self.ready(f,e,raw,phase,ctx,pending)
  self.attack(f,e);self.assertTrue(bridge.retry_notification(e,raw,queued=True));self.assertEqual(bridge.poll(e),[])
  current=_snapshot(f.r,dict(spell=phase['root'],observe_only=True));new=bridge.begin_or_ready(f.r,e,raw,phase,current,[])
  self.assertIsNot(new,old);self.assertEqual(new.proposal.after_store_state.powers[0],f.store.state.powers[0])
 def test_retry_notification_uses_same_ticket_and_keeps_generic_queue_as_only_replayer(self):
  f,e,raw,phase,ctx,pending=self.start();p=self.ready(f,e,raw,phase,ctx,pending);calls=len(f.f.terrain.calls)
  with patch('native_purchase_store.os.replace',side_effect=OSError('phase disk full')):
   with self.assertRaises(OSError):f.store._commit(bridge.merge_store_draft(p,f.store.state))
  self.assertTrue(bridge.retry_notification(e,raw,queued=True));self.assertEqual(bridge.poll(e),[])
  q=bridge.begin_or_ready(f.r,e,raw,phase,ctx,[]);self.assertEqual(q.visual,p.visual);self.assertEqual(len(f.f.terrain.calls),calls)
  f.store._commit(bridge.merge_store_draft(q,f.store.state));bridge.install(q,committed_store=f.store.state)
  self.assertFalse(getattr(e,bridge.ATTR).rows);self.assertTrue(motion.owns_phase(e,phase,e.scope))
 def test_abandon_clears_notified_job_without_movement_or_store_change(self):
  f,e,raw,phase,ctx,pending=self.start();p=self.ready(f,e,raw,phase,ctx,pending);before=copy.deepcopy((e.state,f.store.state))
  bridge.abandon(e,raw,'generic retry limit');self.assertEqual(bridge.poll(e),[]);self.assertEqual((e.state,f.store.state),before)
  self.assertFalse(getattr(e,bridge.ATTR).rows)
 def test_only_real_private_owner_and_committed_quote_can_supply_rebase_proof(self):
  f,e,raw,phase,ctx,pending=self.start();capture,plan,q,change=self.attack(f,e,check_bad=True)
  with self.assertRaises(motion.MotionRejected):bridge.committed_incoming(capture,plan,q,strict=True)
  self.assertEqual(change.event_id,plan.event_id)
 def test_actual_heading_change_requeries_ground_and_notified_retry_yields_then_resumes(self):
  f,e,raw,phase,ctx,pending=self.start(action=dict(kind='movement',mode='to_target_front'),pose_y=50)
  old=self.ready(f,e,raw,phase,ctx,pending);old_ticket=pending.job.ticket
  self.attack(f,e);self.assertTrue(bridge.retry_notification(e,raw,queued=True))
  current=_snapshot(f.r,dict(spell=phase['root'],observe_only=True))
  waiting=bridge.begin_or_ready(f.r,e,raw,phase,current,[])
  self.assertIsInstance(waiting,bridge.Pending);self.assertNotEqual(waiting.job.ticket,old_ticket)
  self.assertNotEqual(waiting.job.points,pending.job.points)
  row=waiting.bridge.rows[waiting.key];self.assertFalse(row['notified'])
  self.assertEqual(bridge.poll(e),[]);self.answer(f,waiting)
  self.assertEqual(bridge.poll(e),[raw]);self.assertEqual(bridge.poll(e),[])
  final=bridge.begin_or_ready(f.r,e,raw,phase,current,[])
  self.assertIsInstance(final,bridge.Prepared);self.assertNotEqual(final.visual,old.visual)
  self.assertEqual(final.proposal.after_store_state.powers[0],f.store.state.powers[0])
 def test_actual_early_return_discards_capture_and_cannot_be_used_by_later_hit(self):
  f,e,raw,phase,ctx,pending=self.start();service=pending.bridge.service;captured=[]
  real=bridge.capture_incoming
  def capture(*a,**kw):
   value=real(*a,**kw);captured.append(value);return value
  with patch.object(bridge,'capture_incoming',side_effect=capture),patch.object(e,'controlled',return_value=True):
   self.assertEqual(f.r._attack(f.f.terrain.point),[])
  self.assertEqual(len(captured),1);self.assertIsNotNone(captured[0]);self.assertFalse(service.incoming_starts)
  self.assertFalse(service.incoming_changes);self.assertFalse(bridge.discard_incoming(captured[0]))
  cap,plan,quote,change=self.attack(f,e)
  self.assertIsNot(cap,captured[0]);self.assertEqual(len(service.incoming_changes),1)
  with self.assertRaises(motion.MotionRejected):bridge.committed_incoming(captured[0],plan,quote,strict=True)
 def test_two_production_hits_chain_preserves_latest_resources_without_old_hp_copy(self):
  f,e,raw,phase,ctx,pending=self.start();self.answer(f,pending)
  self.attack(f,e);f.clock.advance(2.51);self.attack(f,e)
  self.assertEqual(len(pending.bridge.service.incoming_changes),2)
  p=bridge.begin_or_ready(f.r,e,raw,phase,_snapshot(f.r,dict(spell=phase['root'],observe_only=True)),[])
  self.assertIsInstance(p,bridge.Prepared);self.assertEqual(p.proposal.after_store_state.powers[0],f.store.state.powers[0])
 def test_mechanism_receipt_append_rebases_and_keeps_order_without_resource_changes(self):
  f,e,raw,phase,ctx,pending=self.start();before=copy.deepcopy((f.store.state.powers,f.store.state.wallets))
  receipt='yeer:audit:event:1:magnetic-open';self.receipt(f,receipt);current=list(f.store.state.travel['instance']['casts'])
  p=self.ready(f,e,raw,phase,ctx,pending);self.assertIsNot(p.proposal.job,pending.job)
  self.assertEqual(p.proposal.after_store_state.travel['instance']['casts'],current+[p.proposal.receipt])
  f.store._commit(bridge.merge_store_draft(p,f.store.state));bridge.install(p,committed_store=f.store.state)
  self.assertEqual((f.store.state.powers,f.store.state.wallets),before);self.assertEqual(f.store.state.travel['instance']['casts'],current+[p.proposal.receipt])
 def test_full_256_receipt_ring_rebases_only_append_and_oldest_truncation(self):
  f,e,raw,phase,ctx,pending=self.start(receipt_count=256);old=list(f.store.state.travel['instance']['casts'])
  self.receipt(f,'yeer:audit:event:1:magnetic-open');self.receipt(f,'yeer:audit:event:2:pole-change')
  current=list(f.store.state.travel['instance']['casts']);self.assertEqual(current[:254],old[2:])
  p=self.ready(f,e,raw,phase,ctx,pending);joined=bridge.merge_store_draft(p,f.store.state)
  self.assertEqual(joined.travel['instance']['casts'],(current+[p.proposal.receipt])[-256:])
  f.store._commit(joined);bridge.install(p,committed_store=f.store.state);self.assertEqual(len(f.store.state.travel['instance']['casts']),256)
 def test_deleted_reordered_or_empty_receipts_cannot_rebase(self):
  for kind in('delete','reverse','swap','empty'):
   with self.subTest(kind=kind):
    f,e,raw,phase,ctx,pending=self.start(receipt_count=4);draft=copy.deepcopy(f.store.state);rows=draft.travel['instance']['casts']
    if kind=='delete':rows.pop(0)
    elif kind=='reverse':rows.reverse()
    elif kind=='swap':rows[0],rows[1]=rows[1],rows[0]
    else:rows.append('')
    f.r._commit(draft);self.answer(f,pending)
    self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e));self.assertFalse(phase.get('done'));self.assertFalse(pending.bridge.rows)
 def test_receipt_append_does_not_authorize_hp_wallet_or_entry_state_changes(self):
  for kind in('hp','wallet','state'):
   with self.subTest(kind=kind):
    f,e,raw,phase,ctx,pending=self.start();self.receipt(f,'yeer:audit:event:1:magnetic-open')
    if kind=='state':e.state['status']['foreign']='not incoming'
    else:
     draft=copy.deepcopy(f.store.state)
     if kind=='hp':draft.powers[0]=(draft.powers[0][0]-1,draft.powers[0][1])
     else:draft.wallets['coin']=draft.wallets.get('coin',0)+1
     f.r._commit(draft)
    self.answer(f,pending);self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e));self.assertFalse(phase.get('done'))
 def test_receipts_before_between_after_real_incoming_preserve_latest_hp(self):
  f,e,raw,phase,ctx,pending=self.start();before=f.store.state.powers[0]
  self.receipt(f,'yeer:audit:event:1:magnetic-open');self.attack(f,e)
  self.receipt(f,'yeer:audit:event:2:pole-change');f.clock.advance(2.51);self.attack(f,e)
  self.receipt(f,'yeer:audit:event:3:magnetic-safe');hurt=f.store.state.powers[0];receipts=list(f.store.state.travel['instance']['casts'])
  self.assertLess(hurt[0],before[0]);self.assertEqual(len(pending.bridge.service.incoming_changes),2)
  p=self.ready(f,e,raw,phase,ctx,pending);self.assertEqual(p.proposal.after_store_state.powers[0],hurt)
  f.store._commit(bridge.merge_store_draft(p,f.store.state));bridge.install(p,committed_store=f.store.state)
  self.assertEqual(f.store.state.powers[0],hurt);self.assertEqual(f.store.state.travel['instance']['casts'],receipts+[p.proposal.receipt])
 def test_moving_origin_and_receipt_append_requery_actual_ground(self):
  f,e,raw,phase,ctx,pending=self.start(description=True);old=pending.job
  self.receipt(f,'yeer:audit:event:1:magnetic-open');a=f.f.terrain.point;f.f.terrain.point=(a[0]+100,*a[1:])
  self.answer(f,pending);self.assertEqual(bridge.poll(e),[])
  waiting=pending.bridge.rows[pending.key]['pending'];self.assertNotEqual(waiting.job.ticket,old.ticket)
  self.assertEqual(waiting.job.requeries,1);self.assertNotEqual(waiting.job.points,old.points)
  self.answer(f,waiting);self.assertEqual(bridge.poll(e),[raw]);p=bridge.begin_or_ready(f.r,e,raw,phase,_snapshot(f.r,dict(spell=phase['root'],observe_only=True)),[])
  self.assertIsInstance(p,bridge.Prepared);self.assertIn('yeer:audit:event:1:magnetic-open',p.proposal.after_store_state.travel['instance']['casts'])
 def test_real_zero_damage_incoming_target_change_requires_actual_chain_proof(self):
  for record in(True,False):
   with self.subTest(record=record):
    f,e,raw,phase,ctx,pending=self.start(action=dict(kind='movement',mode='to_target_front'),pose_y=50)
    before=copy.deepcopy((e.state,f.store.state.powers));self.receipt(f,'yeer:audit:event:1:magnetic-open')
    capture,plan,quote,change=self.attack(f,e,seed=15,record=record)
    self.assertEqual(quote['damage'],0);self.assertFalse(quote['hits'][0]['hit'])
    self.assertEqual((e.state,f.store.state.powers),before);self.assertNotEqual(pending.job.target.node,pending.job.target.before)
    self.receipt(f,'yeer:audit:event:2:magnetic-safe');self.answer(f,pending);self.assertEqual(bridge.poll(e),[])
    if not record:
     self.assertTrue(bridge.errors(e));self.assertFalse(pending.bridge.rows);self.assertFalse(phase.get('done'));continue
    self.assertFalse(bridge.errors(e));waiting=pending.bridge.rows[pending.key]['pending']
    self.assertNotEqual(waiting.job.ticket,pending.job.ticket);self.assertNotEqual(waiting.job.points,pending.job.points)
    self.answer(f,waiting);self.assertEqual(bridge.poll(e),[raw]);p=bridge.begin_or_ready(f.r,e,raw,phase,_snapshot(f.r,dict(spell=phase['root'],observe_only=True)),[])
    self.assertIsInstance(p,bridge.Prepared);self.assertEqual(p.proposal.after_store_state.powers,f.store.state.powers)

 def test_moving_origin_and_real_incoming_requery_ground_preserve_committed_hit(self):
  f,e,raw,phase,ctx,pending=self.start(description=True);old=pending.job;hp=f.store.state.powers[0]
  self.receipt(f,'yeer:audit:event:1:magnetic-open');self.attack(f,e)
  hurt=copy.deepcopy(f.store.state.powers);self.assertLess(hurt[0][0],hp[0])
  self.receipt(f,'yeer:audit:event:2:magnetic-safe');receipts=list(f.store.state.travel['instance']['casts'])
  a=f.f.terrain.point;f.f.terrain.point=(a[0]+100,*a[1:]);self.answer(f,pending)
  self.assertEqual(bridge.poll(e),[]);self.assertEqual(bridge.errors(e),[])
  waiting=pending.bridge.rows[pending.key]['pending'];self.assertNotEqual(waiting.job.ticket,old.ticket)
  self.assertEqual(waiting.job.requeries,1);self.assertEqual(waiting.job.commit_deadline,old.commit_deadline)
  self.assertEqual(waiting.job.begin['physical_position'],f.f.terrain.point[:3]);self.assertNotEqual(waiting.job.points,old.points)
  self.answer(f,waiting);self.assertEqual(bridge.poll(e),[raw])
  current=_snapshot(f.r,dict(spell=phase['root'],observe_only=True));p=bridge.begin_or_ready(f.r,e,raw,phase,current,[])
  self.assertIsInstance(p,bridge.Prepared);self.assertEqual(p.proposal.after_store_state.powers,hurt)
  self.assertEqual(p.proposal.after_store_state.travel['instance']['casts'],receipts+[p.proposal.receipt])
  f.store._commit(bridge.merge_store_draft(p,f.store.state));bridge.install(p,committed_store=f.store.state)
  self.assertEqual(f.store.state.powers,hurt);self.assertEqual(f.store.state.travel['instance']['casts'],receipts+[p.proposal.receipt])

 def test_moving_incoming_without_proof_or_outside_real_pose_bounds_rejects(self):
  for kind in('no_proof','distance','layer','height','deadline'):
   with self.subTest(kind=kind):
    f,e,raw,phase,ctx,pending=self.start(description=True);self.attack(f,e,record=kind!='no_proof')
    a=f.f.terrain.point;f.f.terrain.point=(a[0]+(601 if kind=='distance'else 100),a[1],a[2]+(81 if kind=='height'else 0),a[3]+(1 if kind=='layer'else 0))
    if kind=='deadline':f.clock.advance(pending.job.commit_deadline-f.clock())
    before=copy.deepcopy((f.store.state,e.state,f.effect.powers));disk=f.store.path.read_bytes();self.answer(f,pending)
    self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e));self.assertFalse(pending.bridge.rows)
    self.assertEqual((f.store.state,e.state,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(phase.get('done'))

 def test_moving_incoming_requery_keeps_two_query_limit_and_original_deadline(self):
  for kind in('query_limit','deadline'):
   with self.subTest(kind=kind):
    f,e,raw,phase,ctx,pending=self.start(description=True);original_deadline=pending.job.commit_deadline
    self.attack(f,e);a=f.f.terrain.point;f.f.terrain.point=(a[0]+100,*a[1:])
    if kind=='deadline':f.clock.advance(original_deadline-f.clock()-.1)
    self.answer(f,pending);self.assertEqual(bridge.poll(e),[]);self.assertEqual(bridge.errors(e),[])
    waiting=pending.bridge.rows[pending.key]['pending'];self.assertEqual(waiting.job.requeries,1)
    self.assertEqual(waiting.job.commit_deadline,original_deadline)
    if kind=='query_limit':
     a=f.f.terrain.point;f.f.terrain.point=(a[0]+100,*a[1:]);self.answer(f,waiting)
     self.assertEqual(bridge.poll(e),[]);self.assertEqual(bridge.errors(e),[])
     waiting=pending.bridge.rows[pending.key]['pending'];self.assertEqual(waiting.job.requeries,2)
     self.assertEqual(waiting.job.commit_deadline,original_deadline)
     a=f.f.terrain.point;f.f.terrain.point=(a[0]+100,*a[1:])
    else:
     self.assertEqual(waiting.job.deadline,original_deadline);f.clock.advance(original_deadline-f.clock())
    before=copy.deepcopy((f.store.state,e.state,f.effect.powers));self.answer(f,waiting)
    self.assertEqual(bridge.poll(e),[]);self.assertTrue(bridge.errors(e));self.assertFalse(pending.bridge.rows)
    self.assertEqual((f.store.state,e.state,f.effect.powers),before);self.assertFalse(phase.get('done'))

 def test_discarded_job_identity_never_revokes_fresh_ground_jobs(self):
  f,e,raw,phase,ctx,pending=self.start(description=True);service=pending.bridge.service
  authority=pending.job.authority;action=copy.deepcopy(pending.job.action);first=weakref.ref(pending.job)
  before=copy.deepcopy((f.store.state,e.state,f.effect.powers));bridge.abandon(e,raw,'actual identity lifetime regression');del pending
  for index in range(270):
   job=service.begin(authority,[action],copy.deepcopy(e.state),ctx)
   self.assertIsNone(service.poll_prepare(job),index);self.assertIs(service.refresh(job),job)
   service.discard(job);del job
   self.assertLessEqual(len(service.revoked),256)
  self.assertIsNone(first());self.assertIs(e.authorize(raw),phase);self.assertFalse(phase.get('done'))
  self.assertEqual((f.store.state,e.state,f.effect.powers),before)

 def test_rebased_old_identity_redirects_correctly_and_cache_releases_old_jobs(self):
  f,e,raw,phase,ctx,pending=self.start(description=True);service=pending.bridge.service;first=weakref.ref(pending.job)
  for index in range(270):
   old=pending.job;self.receipt(f,f'yeer:audit:identity-rebase:{index}')
   pending=bridge.begin_or_ready(f.r,e,raw,phase,_snapshot(f.r,dict(spell=phase['root'],observe_only=True)),[])
   self.assertIsInstance(pending,bridge.Pending);self.assertIsNot(pending.job,old)
   self.assertIs(service.refresh(old),pending.job);del old
   self.assertLessEqual(len(service.rebased),256);self.assertLessEqual(len(service.revoked),256)
  self.assertIsNone(first());self.assertIs(e.authorize(raw),phase);self.assertFalse(phase.get('done'))
  self.answer(f,pending);self.assertEqual(bridge.poll(e),[raw]);self.assertFalse(bridge.errors(e))

if __name__=='__main__':unittest.main(verbosity=2)
