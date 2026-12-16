"""Actual original paid-phase target sets and primary/tempStore regressions."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.test_career_area_owner import ActualOwnerTests
from static.skill_semantics.audit_description_forms import route,pump
from native_knack_effects import expand_groups
import native_career_area_owner as area
import native_career_missing_selection as selection

class MissingSelectionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();ActualOwnerTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career,group=None):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def world(self,career):
  h=ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(career);f.skills.update_profile(e.profile)
  # Actual current scene identities are32hex. Re-run the original scene/
  # terrain/spawn owner instead of relabelling existing actor records.
  f.c.npcs.scene='a'*32;f.f.spawn()
  for i in(0,1):f.effect.powers[i]=(e.profile['powers'][i],e.profile['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  return h,f,w,e
 def test_pulao_all_three_current_forms_and_base_deal_real_positive_primary(self):
  for group in(None,11111024,11111023,11111025):
   with self.subTest(group=group):
    f,r,e=self.ready(10,group);before=copy.deepcopy(e.profile);route(f,11121001,2701);self.assertTrue(e.last_result['accepted'],e.last_result);pump(f);hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertTrue(hits);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(e.profile,before)
 def test_high_original_four_real_instants_damage_registered_enemy_and_gain_fengyi(self):
  f,r,e=self.ready(12);f.effect.powers[9]=(0,100);route(f,11151601,2702);self.assertTrue(e.last_result['accepted'],e.last_result);pump(f)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),4);self.assertTrue(all(v['damage']>0 for v in hits));self.assertGreaterEqual(f.effect.powers[9][0],8)
 def test_pulao_original_radius_reach_forward_and_public_generation_lock(self):
  h,f,w,e=self.world(10);actors=sorted(w.state['mobs']);a,b=actors;origin=tuple(f.f.terrain.pos)
  h.place(w,a,origin,100,0);h.place(w,b,origin,400,0);raw,ctx=h.issue(f,w,e,11121001,flow=2703,target=a,direction=0);p=area.select_targets(w,e,raw,ctx)
  self.assertEqual(p.actors,(a,b));self.assertEqual(p.source_geometry['radius'],600);self.assertEqual(p.source_geometry['scalar_max'],2500);self.assertFalse(p.source_geometry['damage_authority_granted']);self.assertTrue(area.validate(p))
  h.place(w,b,origin,-100,0);p=area.select_targets(w,e,raw,ctx);self.assertEqual(p.actors,(a,))
  h.place(w,b,origin,400,0);w.state['mobs'][b]['generation']+=1;p=area.select_targets(w,e,raw,ctx);self.assertEqual(p.actors,(a,));self.assertTrue(any(reason=='not_in_accepted_generation_lock'for actor,reason in p.excluded))
  with self.assertRaises(ValueError):selection.select_targets(w,e,raw,ctx,(p.phase,dict(area._phase(w,e,raw,ctx)[1],id=11126001),p.targets[0].registry,p.cast,p.origin))
 def test_high_forward_local500_volume_and_no_global_identity4_permission(self):
  h,f,w,e=self.world(12);a,b=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos);h.place(w,a,origin,100,0);h.place(w,b,origin,-100,0)
  raw,ctx=h.issue(f,w,e,11151601,flow=2704,target=a,direction=0);p=area.select_targets(w,e,raw,ctx);self.assertEqual(p.actors,(a,));self.assertEqual(p.source_geometry['radius'],500);self.assertFalse(p.source_geometry['native_identity_reinterpreted'])
  with self.assertRaises(area.DeferredGeometry):area.geometry(area._phase(w,e,raw,ctx)[1])
 def test_assist_no_fake_actor_or_normal_stance_bonus_and_owned_fengling_original_rectangle(self):
  h,f,w,e=self.world(12);a,b=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos);h.place(w,a,origin,100,0);h.place(w,b,origin,200,0)
  raw,ctx=h.issue(f,w,e,11151801,11151803,flow=2705,target=a,direction=0);p=area.select_targets(w,e,raw,ctx);self.assertEqual(p.actors,(a,b));self.assertFalse(p.source_geometry['owned_fengling']);self.assertEqual((p.source_geometry['range'],p.source_geometry['width'],p.source_geometry['distanceOffset']),(550,900,-100))
  # A new actual temporary owner performs the real CORE charge/tick,not a
  # hand-created fengling status or imaginary residual-image actor.
  h,f,w,e=self.world(12);a,b=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos);h.place(w,a,origin,100,0);h.place(w,b,origin,200,0)
  f.route(11151101,2706);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(4)
  self.assertTrue(selection._fengling(e,e.scope));raw,ctx=h.issue(f,w,e,11151801,11151803,flow=2707,target=a,direction=0);p=area.select_targets(w,e,raw,ctx);self.assertEqual(p.actors,(a,b));self.assertTrue(p.source_geometry['owned_fengling']);self.assertIn('no fabricated',p.source_geometry['logical_origin_policy']);self.assertTrue(area.validate(p))
 def test_pulao_real_primary_store_failure_keeps_hp_rng_then_original_raw_retry_once(self):
  f,r,e=self.ready(10);route(f,11121001,2708);raw=None
  for _ in range(30):
   packets=f.skills.poll_replies()
   for p in packets:
    q=e.authorize(p)
    if q and q['kind']=='default':raw=p;break
    r.accepted([p])
   if raw:break
   f.clock.advance(.02)
  self.assertIsNotNone(raw);before=copy.deepcopy((r.boss,e.state,r.rng.getstate(),f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('actual Pulao targetset primary IO')):self.assertEqual(r.accepted([raw]),[])
  self.assertEqual((r.boss,e.state,r.rng.getstate(),f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.26);retry=f.skills.poll_replies();self.assertIn(raw,retry);r.accepted([raw]);self.assertLess(r.boss['hp'][0],before[0]['hp'][0]);saved=copy.deepcopy((r.boss,e.state,r.rng.getstate(),f.effect.powers));r.accepted([raw]);self.assertEqual((r.boss,e.state,r.rng.getstate(),f.effect.powers),saved)
 def test_actual_private_assist_damage_requires_real_core_tick_and_existing_source_phase(self):
  for strengthened in(False,True):
   with self.subTest(fengling=strengthened):
    f,r,e=self.ready(12)
    if strengthened:
     route(f,11151101,2709);self.assertTrue(e.last_result['accepted']);pump(f,4);self.assertTrue(selection._fengling(e,e.scope))
    start=len(f.events);route(f,11151801,2710);self.assertTrue(e.last_result['accepted'],e.last_result);pump(f)
    hits=[v for k,v in f.events[start:]if k=='dungeon_player_hit'and v.get('resolved')==11151803]
    self.assertEqual(len(hits),1)
    if hits:self.assertGreater(hits[0]['damage'],0)

def load_tests(loader,tests,pattern):return unittest.TestSuite(MissingSelectionTests(name)for name in MissingSelectionTests.__dict__ if name.startswith('test_'))
if __name__=='__main__':unittest.main()
