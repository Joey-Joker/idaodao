"""Real paid guards,original NPC quote/ActionOwner/temporary Store."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_career_incoming import bind,MATH_ACTIONS
from native_career_mechanic_dispatch import Builder
from native_dungeon_damage import quote_npc_attack,POLICY
import native_career_action_owner as actions
import native_career_counter_owner as counter

class CounterOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def guard(self,career,*,distance=100,registered=None,armor=False):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(0,f.effect.powers[9][1]);f.r.rng.seed(1)
  root=counter.SPECS[career][0]
  f.route(root,650);self.assertTrue(e.last_result['accepted'],e.last_result)
  xyz=f.r.boss['physical'];f.f.terrain.point=(xyz[0]+distance,*xyz[1:]);f.r.boss['super_armor']=armor
  if registered is not None:f.r.boss['attack_facts']={'62105':registered}
  c=_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True));c['powers']={**f.effect.powers,**f.store.state.powers}
  d=bind(f.r,e,c,attacker=f.r.boss['actor'],skill=62105,flow=(f.r.flow+1)&65535,action_owner=actions)
  player=d.pre_quote_stats(f.r._player(c['position']))
  q=quote_npc_attack(62105,f.r._npc(),player,policy=POLICY,rng=f.r.rng,catalog_data=f.r._npc_data(),incoming=True);d.attach_npc_quote(q)
  return f,e,d,q,c
 def proposal(self,career,**kw):
  f,e,d,q,c=self.guard(career,**kw);facts=d._facts(c['powers'],q['incoming_damage'],'actual-counter-npc')
  facts=counter.incoming_facts(f.r,e,facts,skill=62105,quote=q,state=d._base_state)
  b=Builder(e.profile,d._base_state,facts);b.add('incoming');batch=b.finish();state=batch.apply_to_state(d._base_state)
  routed=[a for a in batch.actions if a['kind']not in MATH_ACTIONS]
  p=counter.prepare(d,batch,state,facts,routed)
  return f,e,d,q,facts,batch,p
 def common(self,career,**kw):
  f,e,d,q,c,batch,p=self.proposal(career,**kw);self.assertIsNotNone(p)
  powers={i:(cur,mx)for i,cur,mx in batch.after_powers};powers.update(p.powers)
  ctx=dict(c,powers=powers,store_draft=p.store,_career_original_rng_after=p.rng_after)
  fx=actions.prepare_actions(f.r,e,p.actions,p.state,ctx,registry=d.registry,cooldowns=f.r.cooldowns)
  fx=counter.compose_action(p,fx)
  return f,e,d,q,c,batch,p,fx
 def test_paid_guards_local_distance_classification_and_explicit_registered_override(self):
  for career in(0,1,8):
   f,e,d,q,c=self.guard(career);facts=counter.incoming_facts(f.r,e,d._facts(c['powers'],q['incoming_damage'],'facts'),skill=62105,quote=q,state=d._base_state)
   self.assertTrue(facts['counterable']);self.assertFalse(facts['attack_is_ranged']);self.assertFalse(facts['counter_classification_native_observed'])
  f,e,d,q,c=self.guard(1,registered={'counterable':False,'attack_is_ranged':True})
  facts=counter.incoming_facts(f.r,e,d._facts(c['powers'],q['incoming_damage'],'explicit'),skill=62105,quote=q,state=d._base_state)
  self.assertFalse(facts['counterable']);self.assertTrue(facts['attack_is_ranged'])
 def test_unknown_or_stale_generation_never_borrows_paid_guard(self):
  f,e,d,q,c=self.guard(1);self.assertIsNotNone(counter.guard(f.r,e,c,state=d._base_state));e.generation+=1
  self.assertIsNone(counter.guard(f.r,e,c,state=d._base_state))
  f,e,d,q,c=self.guard(0);f.clock.advance(.81);self.assertIsNone(counter.guard(f.r,e,c,state=d._base_state))
 def test_wuhen_grants_one_original_sword_without_inventing_npc_damage(self):
  f,e,d,q,c,batch,p,fx=self.common(1);self.assertFalse(p.quotes);self.assertEqual(batch.power_changes()[9][0],1)
  old=f.r.boss['hp'];counter.validate(p);f.store._commit(fx.after_store_state);out=actions.install_after_store(fx,cooldowns=f.r.cooldowns,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],old);self.assertTrue(out['packets']);self.assertTrue(any(a['kind']=='owned_wuhen_counter'for a in fx.applied))
 def test_shendao_actual_eagle_hit_counter_quotes_hp_and_twenty_daoyi_same_store(self):
  f,e,d,q,c,batch,p,fx=self.common(8);self.assertTrue(p.quotes);plan=p.quotes[0]['damage_plan'];self.assertGreater(plan['damage'],0)
  self.assertEqual(p.powers[9][0],20);old=f.r.boss['hp'];actions.validate_store_draft(fx,fx.after_store_state)
  f.store._commit(fx.after_store_state);out=actions.install_after_store(fx,cooldowns=f.r.cooldowns,committed_store=f.store.state)
  self.assertLess(f.r.boss['hp'][0],old[0]);self.assertEqual(out['power_changes'][9][0],20);self.assertEqual(f.r.rng.getstate(),fx.rng_after)
  self.assertNotIn(19170301,e.profile['skills'])
 def test_zhenwu_original_counter_coefficients_double_only_actual_registered_superarmor(self):
  f,e,d,q,c,batch,p,fx=self.common(0);normal=p.quotes[0]['damage_plan']['damage']
  f,e,d,q,c,batch,p,fx=self.common(0,armor=True);boosted=p.quotes[0]['damage_plan']['damage']
  self.assertGreater(normal,0);self.assertIn(boosted,(normal*2,normal*2+1)) # Original pre-HP integer truncation.
 def test_counter_io_failure_keeps_npc_hp_and_namespace_then_same_plan_retries(self):
  f,e,d,q,c,batch,p,fx=self.common(8);before=copy.deepcopy((e.state,f.store.state,f.r.boss));rng=f.r.rng.getstate()
  with patch('native_purchase_store.os.replace',side_effect=OSError('counter Store IO')):
   with self.assertRaises(OSError):f.store._commit(fx.after_store_state)
  self.assertEqual((e.state,f.store.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng);counter.validate(p)
  f.store._commit(fx.after_store_state);actions.install_after_store(fx,cooldowns=f.r.cooldowns,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],tuple(p.quotes[0]['damage_plan']['new_hp']))

if __name__=='__main__':unittest.main(verbosity=2)
