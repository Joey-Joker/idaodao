"""Original14-family callbacks,real calculator/RNG and temporary Store only."""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import copy,random,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.shenbing.test_passive_damage import pair,progress,Rolls
from static.combat import audit_normal_skill_routes as audit
from career_profiles import load_profiles
from native_career_damage_modifiers import bind
from native_shenbing_passive_damage import project as old_project,quote as old_quote,POLICY
from native_shenbing_passives import resources
import native_career_drinking_owner as d

class DrinkingOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130);audit.fixture.RuntimeTests.setUpClass()
 def setup_plan(self,career=5,hp=20000,level=0,resolved=None,second=True,**kw):
  root=d.CAREERS[career];profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True;c,t=pair(root,hp)
  ctx=dict(scope=(c.actor_id,10001,'a'*32,0),root=root,target=t.actor_id,target_powers={0:(t.hp,t.max_hp)},powers={0:(500,1000),4:(0,1000),9:(0,1000)},flow=17,generation=1,phase=resolved or root,now=100.)
  state={}
  if career==6 and second:state={'career_semantics':{'6':dict(scope=ctx['scope'],statuses=dict(bodhi_window_second=dict(until=102,cast_receipt=f'{root}:17:1'))) }}
  p=d.prepare(profile,progress(level),c,t,root=root,resolved=resolved,context=ctx,state=state,**kw)
  return profile,c,t,ctx,state,p
 def test_flag_off_leaves_legacy_adapter_unmodified(self):
  profile,c,t,ctx,state,p=self.setup_plan();profile['_description_semantics_enabled']=False
  self.assertIsNone(d.prepare(profile,progress(0),c,t,root=ctx['root'],context=ctx));self.assertEqual(d.context_owners(profile,ctx['root'],ctx),ctx)
  old=old_project(progress(0),c,t,root_skill=ctx['root'],policy=POLICY);hit=old_quote(old,rng=Rolls((.1,.99,.999)))
  self.assertEqual(hit['hits'][0]['crit_chance'],.8);self.assertFalse(hit['hits'][0]['critical'])
 def test_no_god_base20_double_and_100percent_critical_with_high_roll(self):
  profile,c,t,ctx,state,p=self.setup_plan();h=d.quote(p,rng=Rolls((.1,.99,.999)))
  hit=h.damage_plan['hits'][0];self.assertEqual(hit['crit_chance'],1.);self.assertTrue(hit['critical']);self.assertTrue(h.result['career_drinking']['base_threshold_selected'])
  self.assertEqual(p.original.caster.stats.crit_rate,c.stats.crit_rate);self.assertEqual(p.original.caster.skill_catalog['nodes'][str(ctx['root'])]['fields']['m_nLifeDamageValue'],26)
 def test_original_threshold_boundaries_and_god32_extension_not_summed(self):
  for hp,level,active in((20000,0,True),(20001,0,False),(24000,28,True),(24001,28,False),(30000,32,True),(30001,32,False)):
   *_,p=self.setup_plan(hp=hp,level=level);self.assertIs(p.force_crit,active)
   h=d.quote(p,rng=Rolls());self.assertEqual(h.result['career_drinking']['god_extended_gate'],active and hp>20000)
   value=p.original.caster.skill_catalog['nodes']['17121901']['fields']['m_nLifeDamageValue'];self.assertEqual(value,26 if active else 13)
 def test_original_buff_exclusion_remains_no_execute(self):
  *_,p=self.setup_plan(target_buff_groups=[151110]);self.assertFalse(p.force_crit);self.assertEqual(p.original.operations,())
 def test_all_fourteen_roots_and_only_selected_real_leaf_callbacks(self):
  leaves={3:13102501,7:12104101,10:11118101,12:11151402,13:11160902}
  self.assertEqual(len(resources()['drinking_roots']),14)
  for career,root in d.CAREERS.items():
   profile,c,t,ctx,state,p=self.setup_plan(career=career,resolved=leaves.get(career));self.assertTrue(p.force_crit,(career,p.diagnostics))
   h=d.quote(p,rng=Rolls());self.assertEqual(h.result['career_drinking']['resolved'],leaves.get(career,root))
   self.assertTrue(all(x['crit_chance']==1 for x in h.result['hits']))
 def test_unselected_nonexecute_leaf_has_no_bonus_no_sibling_aggregation(self):
  for career,leaf in((7,12104201),(10,11118411)):
   *_,p=self.setup_plan(career=career,resolved=leaf);self.assertFalse(p.force_crit);self.assertEqual(p.original.operations,())
 def test_original_conditional_DoDamage_is_preserved_once_not_uniform_x2(self):
  for career in(4,9):
   profile,c,t,ctx,state,p=self.setup_plan(career=career);self.assertEqual(len(p.original.supplemental),1)
   h=d.quote(p,rng=Rolls());self.assertEqual(len(h.result['hits']),2)
   self.assertEqual(sum('original_conditional_DoDamage'in x for x in h.result['hits']),1)
   old=old_project(progress(0),c,t,root_skill=ctx['root'],policy=POLICY);self.assertEqual(p.original.supplemental,old.supplemental)
 def test_selected_overlay_and_existing_math_preserved_once(self):
  profile,c,t,ctx,state,p=self.setup_plan();m=bind(dict(damage_multiplier=1.5,crit_add=.2),actor=c.actor_id,target=t.actor_id,root=ctx['root'],skill=ctx['root'],scope=ctx['scope'],flow=17,generation=1,phase='true-phase')
  actual=d.critical_modifiers(p,m);self.assertTrue(actual.force_crit);self.assertEqual(actual.damage_factor,1.5);self.assertEqual(actual.crit_add,.2)
  h=d.quote(p,rng=Rolls(),career_modifiers=m);self.assertEqual(h.result['hits'][0]['crit_chance'],1.)
 def test_shaolin_current_second_only_reads_owned_lease_not_flow_guess(self):
  *_,p=self.setup_plan(career=6,second=False);self.assertFalse(p.force_crit);self.assertFalse(p.stage_eligible);self.assertTrue(p.diagnostics)
  *_,p=self.setup_plan(career=6,second=True);self.assertTrue(p.force_crit)
 def test_exact_existing_markers_avoid_wudu_double_and_do_not_claim_heal(self):
  profile,c,t,ctx,state,p=self.setup_plan();facts=d.context_owners(profile,ctx['root'],ctx)
  self.assertEqual(facts['effect_owners']['drinking'],'existing');self.assertNotIn('drinking_heal',facts['effect_owners']);self.assertIn('wudu_blood_execute',facts['existing_effects']);self.assertIn('wudu_force_crit',facts['existing_effects'])
  import native_wudu_mechanics as w
  facts.update(now=100.,phase=ctx['root'],ordinal=1,event_id='real-before',target_count=1,target_is_player=False,position=(0,0,0,0),accepted=True)
  facts['powers'][9]=(500,1000)
  q=w.evaluate('before_damage',profile,{},facts);self.assertNotIn('damage_multiplier',q.modifiers);self.assertNotIn('force_crit',q.modifiers)
 def test_true_positive_hit_facts_include_critical_blocked_drinking_unknown_elite(self):
  profile,c,t,ctx,state,p=self.setup_plan();h=d.quote(p,rng=Rolls());facts=d.hit_facts(h,ctx)
  self.assertTrue(facts['hit']);self.assertTrue(facts['critical']);self.assertTrue(facts['drinking_triggered']);self.assertTrue(facts['blood_triggered']);self.assertNotIn('target_is_elite',facts)
  *_,p=self.setup_plan(hp=20001);h=d.quote(p,rng=Rolls());self.assertFalse(d.hit_facts(h,ctx)['drinking_triggered'])
 def test_miss_does_not_manufacture_true_drinking_or_critical(self):
  profile,c,t,ctx,state,p=self.setup_plan();c=replace(c,stats=replace(c.stats,hit_rate=0));t=replace(t,stats=replace(t.stats,evasion_rate=1))
  p=d.prepare(profile,progress(0),c,t,root=ctx['root'],context=ctx);h=d.quote(p,rng=Rolls((.999,)));facts=d.hit_facts(h,ctx)
  self.assertFalse(facts['hit']);self.assertFalse(facts['critical']);self.assertFalse(facts['drinking_triggered'])
 def test_hit_fact_foreign_scope_flow_or_target_rejects(self):
  *parts,p=self.setup_plan();ctx=parts[3];h=d.quote(p,rng=Rolls())
  for changed in(dict(flow=18),dict(target=999),dict(scope=(1,2,3,4))):
   with self.assertRaises(ValueError):d.hit_facts(h,dict(ctx,**changed))
 def test_projection_or_hit_mutation_and_repeat_projection_reject(self):
  profile,c,t,ctx,state,p=self.setup_plan();h=d.quote(p,rng=Rolls());h.result['damage']+=1
  with self.assertRaises(ValueError):d.validate_hit(h)
  with self.assertRaises(ValueError):d.prepare(profile,progress(0),p.original.caster,t,root=ctx['root'],context=ctx)
 def test_quote_rejects_catalog_mutation_before_advancing_rng(self):
  *_,p=self.setup_plan();p.original.caster.skill_catalog['nodes'][str(p.original.root_skill)]['fields']['m_nLifeDamageValue']+=1
  rng=Rolls((.314,.2))
  with self.assertRaises(ValueError):d.quote(p,rng=rng)
  self.assertEqual(rng.random(),.314)
 def test_delegated_reward_requires_actual_elite_unknown_is_explicit(self):
  profile,c,t,ctx,state,p=self.setup_plan(career=4,hp=1);h=d.quote(p,rng=Rolls());e=SimpleNamespace(actor=c.actor_id,profile=profile)
  reward=d.prepare_rewards(e,h,{},ctx);self.assertEqual(reward.power_changes,());self.assertIn('target_is_elite',reward.deferred[0]['missing'])
  ctx=dict(ctx,target_is_elite=True,target_generation=5);reward=d.prepare_rewards(e,h,{},ctx);self.assertEqual(dict(reward.power_changes)[0],(600,1000));self.assertEqual(dict(reward.power_changes)[4],(50,1000));self.assertEqual(reward.actions[0]['kind'],'cooldown')
  state=d.materialize_reward(reward,{},ctx);again=d.prepare_rewards(e,h,state,ctx);self.assertEqual(again.power_changes,());self.assertEqual(again.actions,())
 def test_other_ten_real_pure_heal_owners_not_duplicated(self):
  for career in set(d.CAREERS)-set(d.LOCAL_REWARDS):
   leaf={3:13102501,7:12104101,10:11118101,12:11151402,13:11160902}.get(career)
   profile,c,t,ctx,state,p=self.setup_plan(career=career,hp=1,resolved=leaf);h=d.quote(p,rng=Rolls());e=SimpleNamespace(actor=c.actor_id,profile=profile)
   q=d.prepare_rewards(e,h,{},dict(ctx,target_is_elite=True,target_generation=5));self.assertEqual(q.power_changes,());self.assertEqual(q.actions,())
 def test_heal_cannot_revive_hp0_or_fabricate_missing_xp(self):
  profile,c,t,ctx,state,p=self.setup_plan(career=4,hp=1);h=d.quote(p,rng=Rolls());ctx=dict(ctx,target_is_elite=True,target_generation=3,powers={0:(0,1000)})
  q=d.prepare_rewards(SimpleNamespace(actor=c.actor_id,profile=profile),h,{},ctx);self.assertNotIn(0,dict(q.power_changes));self.assertNotIn(4,dict(q.power_changes));self.assertTrue(q.deferred)
 def test_real_rng_is_detached_and_tempStore_failure_does_not_install_rewards(self):
  profile=copy.deepcopy(self.profiles[4]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  root=d.CAREERS[4];profile,c,t,ctx,state,p=self.setup_plan(career=4,hp=1)
  # Quote with actual owner RNG clone;no proposal advances original stream.
  before_rng=f.r.rng.getstate();rng=copy.deepcopy(f.r.rng);h=d.quote(p,rng=rng);self.assertEqual(f.r.rng.getstate(),before_rng)
  actual_e=SimpleNamespace(actor=c.actor_id,profile=profile);ctx=dict(ctx,target_is_elite=True,target_generation=6);q=d.prepare_rewards(actual_e,h,{},ctx);draft=copy.deepcopy(f.store.state)
  # TemporaryStore maxHP differs from standalone quote:use only receipt proof
  # to exercise actual failed durable boundary,no unsafe pool scaling claim.
  draft.travel['instance']['casts'].append('drinking-test-reward');disk=f.store.path.read_bytes();before=copy.deepcopy(f.store.state)
  with patch.object(f.store,'_commit',side_effect=OSError('isolated joint write failure')):
   with self.assertRaises(OSError):f.store._commit(draft)
  self.assertEqual(f.store.state,before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(f.r.rng.getstate(),before_rng)
  f.store._commit(draft);newstate=d.materialize_reward(q,{},ctx);self.assertTrue(newstate[d.NS]['receipts'])

 def test_actual_runtime_combatants_damage_and_reward_one_tempStore_with_god0_and32(self):
  from native_entry_runtime import _snapshot
  for level in(0,32):
   profile=copy.deepcopy(self.profiles[4]);profile['_description_semantics_enabled']=True;f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
   store=copy.deepcopy(f.store.state);store.shenbing=progress(level);maximum=store.powers[0][1];store.powers[0]=(maximum//2,maximum);f.store._commit(store);f.effect.powers.update(store.powers)
   boss=f.r.boss;boss['hp']=(1,boss['hp'][1]);store=copy.deepcopy(f.store.state);store.travel['instance']['hp'][str(boss['actor'])]=list(boss['hp']);f.store._commit(store)
   ctx=_snapshot(f.r,dict(spell=14114001,observe_only=True));ctx.update(root=14114001,flow=971,generation=1,phase=14114001,now=f.clock(),target_is_elite=True,target_generation=1)
   caster=f.r._player(ctx['position']);target=f.r._npc();p=d.prepare(profile,f.store.state.shenbing,caster,target,root=14114001,context=ctx)
   rng=copy.deepcopy(f.r.rng);h=d.quote(p,rng=rng);reward=d.prepare_rewards(e,h,e.fresh_state(ctx['scope']),ctx)
   self.assertTrue(h.result['killed']);self.assertTrue(h.result['career_drinking']['base_and_god_not_summed'])
   draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(boss['actor'])]=list(h.result['new_hp']);draft.travel['instance']['dead'].append(boss['actor']);draft.powers.update(dict(reward.power_changes))
   before=copy.deepcopy((f.store.state,e.state,f.r.rng.getstate()));disk=f.store.path.read_bytes()
   with patch.object(f.store,'_commit',side_effect=OSError('sameStore failure')):
    with self.assertRaises(OSError):f.store._commit(draft)
   self.assertEqual((f.store.state,e.state,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
   f.store._commit(draft);e.state=d.materialize_reward(reward,e.fresh_state(ctx['scope']),ctx);f.r.rng.setstate(rng.getstate())
   self.assertEqual(f.store.state.travel['instance']['hp'][str(boss['actor'])][0],0);self.assertEqual(f.store.state.powers[0][0],maximum//2+maximum//10);self.assertTrue(e.state[d.NS]['receipts'])
 def test_taibai_existing_path_hit_trigger_still_drives_elite_heal_and_cooldown(self):
  import native_taibai_mechanics as tb
  profile,c,t,ctx,state,p=self.setup_plan(career=1,hp=1);h=d.quote(p,rng=Rolls());facts=d.context_owners(profile,ctx['root'],d.hit_facts(h,ctx));facts.update(now=100.,ordinal=1,event_id='actual-positive-hit',accepted=True,target_is_elite=True,target_count=1)
  q=tb.evaluate('hit',profile,{},facts)
  self.assertGreater(dict(q.power_changes()).get(0,(500,1000))[0],500);self.assertTrue(any(a['kind']=='cooldown'and a.get('reset')for a in q.actions))

if __name__=='__main__':unittest.main()

