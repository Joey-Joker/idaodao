"""Actual cold Entry/primary/Store regression for missing Fenglang source."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_career_area_owner as public_fixture
from native_knack_effects import expand_groups
import native_conglong_missing_source as source

class FenglangTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();public_fixture.ActualOwnerTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,group=None):
  p=copy.deepcopy(self.profiles[10]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  from native_career_enhancements import enhance_profile
  f=fixture.RouteCase(enhance_profile(p));self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def test_actual_original_root_and_all_three_forms_deal_positive_damage(self):
  for group in(None,11111009,11111008,11111006):
   with self.subTest(group=group):
    f,r,e=self.ready(group);before=copy.deepcopy(e.profile);f.route(source.ROOT,2021)
    self.assertTrue(e.last_result['accepted'],e.last_result);stage=e.pending['plan']['stages'][0]
    self.assertEqual(stage['skill'],source.ROOT);self.assertEqual(stage['row']['behaviorID'],e.row(source.ROOT)['behaviorID'])
    self.assertEqual(stage['row']['words'][24:29],list(source.WORDS))
    f.drain();hits=[v for k,v in f.events if k=='dungeon_player_hit']
    self.assertTrue(hits);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(e.profile,before)
 def test_selected_donor_decorators_never_change_numeric_fallback(self):
  f,r,e=self.ready(11111024);row=source.project(e,source.ROOT,e.row(source.ROOT))
  self.assertEqual(row['words'][24:29],list(source.WORDS))
  self.assertFalse(row[source.MARKER]['donor_decorators_copied'])
 def test_failed_original_phase_store_retries_same_packet_without_double_resource(self):
  f,r,e=self.ready();f.effect.powers[9]=(0,f.effect.powers[9][1]);f.route(source.ROOT,2022)
  raw=f.skills.poll_replies();before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('temporary original phase IO')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
  installed=copy.deepcopy((r.boss,f.effect.powers));r.accepted(retry);self.assertEqual((r.boss,f.effect.powers),installed)
 def test_real_public_circle_uses_selected_center_and_original_generation(self):
  h=public_fixture.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(10);f.skills.update_profile(e.profile)
  draft=copy.deepcopy(w.store.state)
  for index in(0,1):
   draft.powers[index]=(e.profile['powers'][index],e.profile['powers'][index]);f.effect.powers[index]=draft.powers[index]
  w.store._commit(draft)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos);a,b=actors
  h.place(w,a,origin,100,0);h.place(w,b,origin,550,0)
  f.route(source.ROOT,2023);self.assertTrue(e.last_result['accepted']);f.drain(3)
  hits=[v for k,v in f.events if k=='world_mob_hit'];self.assertEqual({v['actor']for v in hits},set(actors))
  self.assertEqual(len(hits),2)
 def test_unlearned_principal_cannot_create_damage_permission(self):
  f,r,e=self.ready();e.profile['skills']=tuple(s for s in e.profile['skills']if s!=source.ROOT)
  with self.assertRaises(ValueError):source.project(e,source.ROOT,e.row(source.ROOT))

if __name__=='__main__':unittest.main()
