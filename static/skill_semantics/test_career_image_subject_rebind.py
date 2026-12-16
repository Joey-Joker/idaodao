"""Actual graph copy/installed-source owner;production callers are unmocked."""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_yihua_dayin_owner as fixture
from native_career_image_owner import NS
import native_career_image_subject_rebind as rebind
import native_career_action_owner as actions
import native_career_tick_owner as tick

class SubjectRebindTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.DayinProductionTests.setUpClass()
 def start(self):
  h=fixture.DayinProductionTests();self.addCleanup(h.doCleanups)
  return h,h.active(public=True)
 def staged(self,*,installed=True):
  """Isolated adapter test uses real paid/Tick source,not invented action."""
  h,(f,r,e,b,tx,rx,c,targets)=self.start();p=h.pulse(f,r,e)
  if not installed:return h,f,r,e,b,p,None,targets
  r.store._commit(p.store)
  result=actions.install_after_store(p.action,cooldowns=r.cooldowns,committed_store=r.store.state,death_owner_prepared=p.death_receipts)
  return h,f,r,e,b,p,result,targets
 def test_isolated_only_exact_installed_action_old_live_nodes_to_new_nodes(self):
  h,f,r,e,b,p,result,targets=self.staged();subject=e.state[NS]['entities']['dayin']['subject'];old=r.state['mobs'][subject]
  proof=rebind.prepare_world_install(r,e,result['after_world_state'],source=p.action)
  self.assertIs(proof.bindings[0].old,old);self.assertIsNot(proof.bindings[0].old,proof.bindings[0].new)
  oldrow=copy.deepcopy(e.state[NS]['entities']['dayin']);before=copy.deepcopy(e.state);rebind.validate_before_world(proof)
  r._install_hit(result['after_world_state'],list(result['quotes']),(20003001,0),dict(entry_controller=id(e)),dict(skill_id=20003001))
  rebind.after_world_install(proof)
  newrow=e.state[NS]['entities']['dayin'];self.assertEqual(newrow['subject_identity'],id(r.state['mobs'][subject]))
  oldrow['subject_identity']=newrow['subject_identity'];self.assertEqual(newrow,oldrow);self.assertIsNot(r.state['mobs'][subject],old)
  self.assertTrue(b.augment(p.context)['image']['alive'])
  with self.assertRaises(ValueError):rebind.after_world_install(proof)
 def test_uninstalled_raw_forged_source_after_world_and_entry_drift_rejected(self):
  h,f,r,e,b,p,_,targets=self.staged(installed=False)
  with self.assertRaises(ValueError):rebind.prepare_world_install(r,e,p.action.after_world_state,source=p.action)
  with self.assertRaises(ValueError):rebind.prepare_world_install(r,e,p.action.after_world_state,source={'token':p.action.token})
  r.store._commit(p.store);result=actions.install_after_store(p.action,cooldowns=r.cooldowns,committed_store=r.store.state,death_owner_prepared=p.death_receipts)
  changed=copy.deepcopy(result['after_world_state']);changed['mobs'][targets[0]]['hp']=(1,changed['mobs'][targets[0]]['hp'][1])
  with self.assertRaises(ValueError):rebind.prepare_world_install(r,e,changed,source=p.action)
  proof=rebind.prepare_world_install(r,e,result['after_world_state'],source=p.action)
  with self.assertRaises(ValueError):rebind.validate_before_world(replace(proof,token=object()))
  proof.bindings[0].entry['generation']+=1
  with self.assertRaises(ValueError):rebind.validate_before_world(proof)
 def test_postworld_samevalue_copy_nonce_and_subject_replacement_are_not_authorized(self):
  h,f,r,e,b,p,result,targets=self.staged();proof=rebind.prepare_world_install(r,e,result['after_world_state'],source=p.action)
  r.state=copy.deepcopy(result['after_world_state'])
  with self.assertRaises(ValueError):rebind.after_world_install(proof)
  r.state=proof.after_world;r.state['receipts'].append('unrelated-forged-receipt')
  with self.assertRaises(ValueError):rebind.after_world_install(proof)
  r.state=proof.before_world;r.state['mobs'][targets[0]]=copy.deepcopy(r.state['mobs'][targets[0]])
  with self.assertRaises(ValueError):rebind.prepare_world_install(r,e,result['after_world_state'],source=p.action)
 def test_actual_both_image_purposes_bind_whole_world_copy_including_ground_pending_mirror(self):
  from static.dungeons.test_dungeon_runtime import request
  h,(f,r,e,b,tx,rx,c,targets)=self.start();other=targets[-1];raw=request(20013001,4200,other)
  with patch.object(tick,'poll',return_value=[]):
   pre=r.preflight(0x172,raw);r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(set(e.state[NS]['entities']),{'dayin','jieyu'})
  original_ground=b._jobs[e.state[NS]['entities']['jieyu']['job']]
  p=h.pulse(f,r,e);r.store._commit(p.store)
  result=actions.install_after_store(p.action,cooldowns=r.cooldowns,committed_store=r.store.state,death_owner_prepared=p.death_receipts)
  proof=rebind.prepare_world_install(r,e,result['after_world_state'],source=p.action)
  self.assertEqual({v.purpose for v in proof.bindings},{'dayin','jieyu'})
  r._install_hit(result['after_world_state'],list(result['quotes']),(20003001,0),dict(entry_controller=id(e)),dict(skill_id=20003001));rebind.after_world_install(proof)
  for row in e.state[NS]['entities'].values():self.assertEqual(row['subject_identity'],id(r.state['mobs'][row['subject']]))
  ground=b._jobs[original_ground.token]
  self.assertIsNot(ground,original_ground);self.assertIs(b._queries[ground.token],ground)
  self.assertIs(ground.target.node,r.state['mobs'][other])
  self.assertEqual((ground.ticket,ground.points,ground.deadline,ground.origin,ground.destination),
                   (original_ground.ticket,original_ground.points,original_ground.deadline,original_ground.origin,original_ground.destination))
  r.terrain.results[ground.ticket]=dict(scene=ground.scope[2],points=[dict(**q,ok=True,physical_z=ground.origin[2],wire_z=10)for q in ground.points])
  self.assertEqual(b.prepare_poll().after['entities']['jieyu']['phase'],'transport')
 def issue(self,h,f,r,e,root,target,flow):
  from static.dungeons.test_dungeon_runtime import request
  raw=request(root,flow,target);pre=r.preflight(0x172,raw)
  r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
  for _ in range(30):
   r.accepted(f.skills.poll_replies())
   if r.casts[(root,flow)].get('hit'):return
   f.clock.now+=.05
  self.fail('Actual original positive primary did not complete')
 def test_production_other_target_primary_rebinds_unhit_image_subject_and_preserves_lease(self):
  h,(f,r,e,b,tx,rx,c,targets)=self.start();subject=e.state[NS]['entities']['dayin']['subject'];other=next(a for a in targets if a!=subject)
  old=r.state['mobs'][subject];oldhp=old['hp'];oldrow=copy.deepcopy(e.state[NS]['entities']['dayin'])
  # Suppress unrelated background ticks only while driving the actual C2S
  # phase.This is not a replacement of any handler/quote/install consumer.
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20002001,other,4110)
  self.assertIsNot(r.state['mobs'][subject],old);self.assertEqual(r.state['mobs'][subject]['hp'],oldhp)
  self.assertEqual(e.state[NS]['entities']['dayin']['subject_identity'],id(r.state['mobs'][subject]))
  new=copy.deepcopy(e.state[NS]['entities']['dayin']);new['subject_identity']=oldrow['subject_identity'];self.assertEqual(new,oldrow)
  self.assertTrue(b.augment(c)['image']['alive']);self.assertLess(r.state['mobs'][other]['hp'][0],r.state['mobs'][other]['hp'][1])
 def test_production_exact_zero_damage_phase_receipt_append_preserves_both_image_subjects(self):
  h,(f,r,e,b,tx,rx,c,targets)=self.start();before={a:r.state['mobs'][a]['hp']for a in targets}
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20013001,targets[-1],4202)
  self.assertEqual({a:r.state['mobs'][a]['hp']for a in targets},before)
  self.assertEqual(set(e.state[NS]['entities']),{'dayin','jieyu'})
  for row in e.state[NS]['entities'].values():self.assertEqual(row['subject_identity'],id(r.state['mobs'][row['subject']]))
  prefix=r.casts[(20013001,4202)]['entry_prefix'];receipts=[v for v in r.state['receipts']if v.startswith('entry:'+prefix+':')]
  self.assertEqual(len(receipts),1);self.assertTrue(b.augment(c)['image']['alive'])
 def test_production_real_death_and_original_respawn_never_preserve_old_subject(self):
  h,(f,r,e,b,tx,rx,c,targets)=self.start();subject=e.state[NS]['entities']['dayin']['subject'];point=r.state['mobs'][subject]['point_id']
  r.state['mobs'][subject]['hp']=(1,r.state['mobs'][subject]['hp'][1]);r.entries[point]['hp']=r.state['mobs'][subject]['hp']
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20002001,subject,4111)
  self.assertEqual(r.state['mobs'][subject]['hp'][0],0);self.assertIsNone(b.augment(c).get('image'))
  oldgen=r.entries[point]['generation'];due=r.entries[point]['respawn_at'];self.assertIsNotNone(due)
  f.clock.now=due+.01;r.poll_replies()
  self.assertGreater(r.entries[point]['generation'],oldgen);self.assertNotEqual(r.entries[point]['actor'],subject)
  self.assertIsNone(b.augment(c).get('image'));self.assertNotEqual(e.state[NS]['entities']['dayin']['subject_generation'],r.entries[point]['generation'])

 def test_actual_shuyu_other_target_preserves_ground_across_its_world_install(self):
  h,(f,r,e,b,tx,rx,c,targets)=self.start();before=copy.deepcopy(e.state[NS]['entities']['dayin'])
  other=next(actor for actor in targets if actor!=before['subject'])
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20007001,other,4300)
  row=e.state[NS]['entities']['dayin'];self.assertEqual(row['phase'],'ground')
  self.assertEqual(row['subject'],before['subject']);self.assertEqual(row['follow_target'],other)
  self.assertEqual(row['until'],before['until']);ground=b._jobs[row['job']]
  self.assertIs(ground.target.node,r.state['mobs'][other])
  r.terrain.results[ground.ticket]=dict(scene=ground.scope[2],points=[dict(**q,ok=True,physical_z=ground.origin[2],wire_z=10)for q in ground.points])
  self.assertEqual(b.prepare_poll().after['entities']['dayin']['phase'],'transport')

 def test_expired_query_cache_is_not_recreated_by_actual_second_image_world_copy(self):
  h,(f,r,e,b,tx,rx,c,targets)=self.start();other=targets[-1]
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20013001,other,4301)
  old=b._jobs[e.state[NS]['entities']['jieyu']['job']];f.clock.now=old.deadline+.01
  with patch.object(tick,'poll',return_value=[]):self.issue(h,f,r,e,20007001,other,4302)
  self.assertNotIn(old.token,b._queries)
  self.assertEqual(b._jobs[old.token].deadline,old.deadline)
  self.assertEqual(b.prepare_poll().after['entities']['jieyu']['phase'],'missing')

if __name__=='__main__':unittest.main(verbosity=2)
