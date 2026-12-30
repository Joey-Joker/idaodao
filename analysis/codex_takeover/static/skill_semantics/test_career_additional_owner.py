"""Actual captured hit/Cast sources,original Phase/ActionOwner/tempStore."""
import copy,json,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
import native_career_phase_bridge as phase
import native_career_additional_owner as extra

class AdditionalTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
  from static.skill_semantics.test_career_area_owner import ActualOwnerTests
  ActualOwnerTests.setUpClass()
 def ready(self,career=3,group=None):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def run_source(self,f,root,flow=2401,*,fail=False):
  captured=[];original=phase.finish
  def finish(*a,**kw):
   c=original(*a,**kw)
   if c is not None:captured.append(c)
   return c
  with patch.object(phase,'finish',side_effect=finish):
   f.route(root,flow);e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
   for _ in range(160):
    raw=f.skills.poll_replies()
    if fail:
     with patch.object(f.store,'_commit',side_effect=OSError('isolated additional sameStore failure')):f.r.accepted(raw)
    else:f.r.accepted(raw)
    if captured and(captured[-1].action.quotes or captured[-1].phase.issued.get('last')is True):return captured,raw
    f.clock.advance(.02)
  self.fail('No actual original phase Commit: '+str(f.events[-5:]))
 def test_bailie_extra_original13115201_once_without_hidden_issue_or_second_cost(self):
  f,r,e=self.ready(group=13115200);before=copy.deepcopy(e.profile);commits,raw=self.run_source(f,13115001)
  # Existing actual Sequence already issues its exact original extra leaf.
  # The new owner must not add a third hit in the first phase as well.
  self.assertEqual([c.phase.issued['skill']for c in commits],[13115101,13115201]);self.assertTrue(all(not c.action.quotes for c in commits))
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(e.profile,before)
  saved=copy.deepcopy((r.store.state,r.boss,e.state,r.rng.getstate(),f.effect.powers));r.accepted(raw);self.assertEqual((r.store.state,r.boss,e.state,r.rng.getstate(),f.effect.powers),saved)
 def test_full_technique_pishan_adds_half_source13102501_and_preserves_original_primary(self):
  f,r,e=self.ready();commits,raw=self.run_source(f,13102101)
  self.assertEqual(len(commits[-1].action.quotes),1);q=commits[-1].action.quotes[0];self.assertTrue(q['damage_plan']['derived_event']);self.assertGreater(q['damage_plan']['damage'],0)
  caps=list(extra._rows(e).values());self.assertTrue(any(c.coefficient_leaf==13102501 and c.multiplier==.5 for c in caps));self.assertEqual(sum(i['skill']==13102501 and i['kind']=='default'for i in e.issued.values()),1)
  self.assertEqual(commits[-1].phase.drinking_hits[-1].damage_plan['target'],q['target']);self.assertFalse(q['damage_plan']['trigger_recursive'])
 def test_additional_failed_same_store_does_not_install_hp_rng_or_receipts(self):
  f,r,e=self.ready();f.route(13102101,2402);before=None;disk=None;commits=[];original=phase.finish
  def finish(*a,**kw):
   c=original(*a,**kw);commits.append(c);return c
  with patch.object(phase,'finish',side_effect=finish):
   for _ in range(160):
    raw=f.skills.poll_replies()
    if any((e.authorize(p)or{}).get('skill')==13102501 for p in raw):
     before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,f.effect.powers));disk=r.store.path.read_bytes()
     with patch.object(f.store,'_commit',side_effect=OSError('actual additional primary Store IO')):r.accepted(raw)
    else:r.accepted(raw)
    if commits and commits[-1].action.quotes:break
    f.clock.advance(.02)
  self.assertTrue(commits);self.assertTrue(commits[-1].action.quotes);self.assertIsNotNone(before);self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry);self.assertLess(r.boss['hp'][0],before[0]['hp'][0]);saved=copy.deepcopy((r.boss,e.state,r.rng.getstate(),f.effect.powers));r.accepted(retry);self.assertEqual((r.boss,e.state,r.rng.getstate(),f.effect.powers),saved)
 def world(self):
  from static.skill_semantics.test_career_area_owner import ActualOwnerTests
  h=ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(1)
  p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[16107300];p['deco_ids']=expand_groups([16107300]);f.c.profile=p;f.skills.update_profile(p)
  for i in(0,1):f.effect.powers[i]=(p['powers'][i],p['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for i,a in enumerate(actors):h.place(w,a,origin,100+100*i,0)
  first=f.f.target();w.state['mobs'][first]['hp']=(1,w.state['mobs'][first]['hp'][1])
  return f,w,e,first,next(a for a in actors if a!=first)
 def public_phase(self,f,w,e,*,fail=False):
  commits=[];original=phase.finish
  terrain=f.f.terrain;answered=set()
  def observe(*a,**kw):
   c=original(*a,**kw)
   if c is not None:commits.append(c)
   return c
  with patch.object(phase,'finish',side_effect=observe):
   for _ in range(100):
    for key,scene,points in terrain.calls:
     if key not in answered and all(p['key'].startswith('career-motion:16107001:') for p in points):
      terrain.results[key]=dict(scene=scene,points=[dict(p,ok=True,physical_z=1000,wire_z=500,z_factor=2) for p in points])
      answered.add(key)
    raw=f.skills.poll_replies()
    if fail:
     if any((e.authorize(p)or{}).get('kind')=='default'for p in raw):f._additional_test_before=copy.deepcopy((w.state,w.rng.getstate(),e.state,f.effect.powers)),w.store.path.read_bytes()
     with patch.object(w.store,'_commit',side_effect=OSError('actual public primary plus area IO')):w.accepted(raw)
    else:w.accepted(raw)
    if commits:return commits,raw
    f.f.clock.now+=.02
  self.fail('No actual public primary phase: '+str(f.events[-6:]))
 def test_true_public_fenglei_pojun_area_uses_locked_two_targets_death_once_and_one_rng_stream(self):
  from native_career_action_owner import quote_player
  f,w,e,first,second=self.world();before=copy.deepcopy(w.state);f.route(16107001,2403);self.assertTrue(e.last_result['accepted'],e.last_result)
  with patch('native_career_action_owner.quote_player',wraps=quote_player) as quote:
   commits,raw=self.public_phase(f,w,e)
  quotes=commits[-1].action.quotes;self.assertEqual(len(quotes),1);self.assertEqual(quotes[0]['target'],second);self.assertGreater(quotes[0]['damage_plan']['damage'],0)
  modifiers,=[call.kwargs['career_modifiers'] for call in quote.call_args_list if call.args[3].actor_id==second]
  self.assertEqual((modifiers.external_attack_factor,modifiers.internal_attack_factor,modifiers.crit_add,modifiers.damage_factor,modifiers.force_crit),
                   (1.1,1.,.05,1.,False))
  self.assertFalse(w.state['mobs'][first]['alive']);self.assertLess(w.state['mobs'][second]['hp'][0],before['mobs'][second]['hp'][0]);self.assertEqual(sum(v.get('actor')==first for k,v in f.events if k=='world_mob_hit'),1)
  saved=copy.deepcopy((w.state,w.rng.getstate(),e.state,f.effect.powers));w.accepted(raw);self.assertEqual((w.state,w.rng.getstate(),e.state,f.effect.powers),saved)
 def test_public_additional_same_store_failure_rolls_back_primary_and_area_then_retries(self):
  f,w,e,first,second=self.world();f.route(16107001,2404);before=copy.deepcopy((w.state,w.rng.getstate(),e.state,f.effect.powers));disk=w.store.path.read_bytes();commits,raw=self.public_phase(f,w,e,fail=True)
  actual_before,actual_disk=f._additional_test_before;self.assertTrue(commits[-1].action.quotes);self.assertEqual((w.state,w.rng.getstate(),e.state,f.effect.powers),actual_before);self.assertEqual(w.store.path.read_bytes(),actual_disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry);self.assertFalse(w.state['mobs'][first]['alive']);self.assertLess(w.state['mobs'][second]['hp'][0],before[0]['mobs'][second]['hp'][0])
 def test_public_respawn_not_in_accepted_generation_lock_cannot_receive_area(self):
  f,w,e,first,second=self.world();f.route(16107001,2405);w.state['mobs'][second]['generation']+=1;hp=w.state['mobs'][second]['hp'];commits,raw=self.public_phase(f,w,e)
  self.assertFalse(commits[-1].action.quotes);self.assertEqual(w.state['mobs'][second]['hp'],hp);self.assertFalse(w.state['mobs'][first]['alive'])
 def test_real_additional_capability_rejects_forged_action_context_or_source(self):
  f,r,e=self.ready();original=extra.coefficient;checked=[]
  def observe(controller,action,context,source):
   result=original(controller,action,context,source)
   if action.get(extra.KEY):
    checked.append(True);json.dumps(action);json.dumps(context[extra.CTX])
    for field,value in(('target',action['target']+1),('multiplier',2),('original_numeric_leaf',13115101),('trigger_recursive',True)):
     with self.assertRaises(ValueError):original(controller,dict(action,**{field:value}),context,source)
    for field,value in(('flow',context['flow']+1),('generation',context['generation']+1),(extra.CTX,[])):
     with self.assertRaises(ValueError):original(controller,action,dict(context,**{field:value}),source)
    with self.assertRaises(ValueError):original(controller,action,context,13115001)
    with self.assertRaises(ValueError):extra.validate_actions(controller,[action,copy.deepcopy(action)],context)
    cap=extra._rows(controller)[action[extra.KEY]];saved_row=copy.deepcopy(cap.row);cap.row['words'][25]+=1
    with self.assertRaises(ValueError):original(controller,action,context,source)
    cap.row.clear();cap.row.update(saved_row)
    old_profile=controller.profile;new_profile=copy.deepcopy(old_profile);new_profile['level']+=1;controller.profile=new_profile
    with self.assertRaises(ValueError):original(controller,action,context,source)
    controller.profile=old_profile;clock=f.clock.now;f.clock.now=cap.phase.issued['expires']+.01
    with self.assertRaises(ValueError):original(controller,action,context,source)
    f.clock.now=clock
   return result
  with patch.object(extra,'coefficient',side_effect=observe):self.run_source(f,13102101,2406)
  self.assertTrue(checked)

if __name__=='__main__':unittest.main()
