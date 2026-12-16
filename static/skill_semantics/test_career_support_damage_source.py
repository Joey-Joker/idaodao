"""Two genuine missing-root repairs through actual tempStore/ground owner."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.test_career_area_owner import ActualOwnerTests
from native_knack_effects import expand_groups
import native_career_support_damage_source as source
import native_career_phase_bridge as phase

class SupportDamageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();ActualOwnerTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def answer(self,f,e):
  b=getattr(e,'_career_motion_bridge',None)
  if b is None:return
  for row in b.rows.values():
   if row['prepared']is not None:continue
   j=row['pending'].job;f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for q in j.points])
 def advance(self,f,r,e,*,public=False,fail=False):
  found=[];original=phase.finish
  def observe(*a,**kw):
   c=original(*a,**kw)
   if c is not None:found.append(c)
   return c
  clock=f.f.clock if public else f.clock
  with patch.object(phase,'finish',side_effect=observe):
   for _ in range(180):
    if not public:self.answer(f,e)
    raw=f.skills.poll_replies()
    if fail:
     if raw:f._support_before=copy.deepcopy((r.state if public else r.boss,r.rng.getstate(),e.state,f.effect.powers)),r.store.path.read_bytes()
     with patch.object(r.store,'_commit',side_effect=OSError('support-source actual Store IO')):r.accepted(raw)
    else:r.accepted(raw)
    if found:return found,raw
    clock.now+=.02
  self.fail('No source actual phase: '+str(f.events[-5:]))
 def test_original_eagle_prefix_tip_binding_numeric_only_no_hidden_learning(self):
  f,r,e=self.ready(8);root=19290001;row=e.stage_row(root,root);old=copy.deepcopy((e.profile,e.state,e.serial,r.store.state));p=source.project(e,root,row)
  self.assertEqual(p['words'][24:29],[2,30,1053609165,1066192077,0]);self.assertNotIn(19180003,e.profile['skills']);self.assertEqual(p['behaviorID'],row['behaviorID']);self.assertEqual(p['selection'],row['selection']);self.assertEqual(source.project(e,root,p),p);self.assertTrue(source.selected_only(e,dict(root=root,skill=root),p));self.assertEqual((e.profile,e.state,e.serial,r.store.state),old)
  standalone=source.eagle_source();standalone['words'][25]+=10;self.assertEqual(source.eagle_source()['words'][25],30)
 def test_zhuifeng_uses_unprojected_learned_lixian_and_future_real_source_wins(self):
  f,r,e=self.ready(3);root=13117001;row=e.stage_row(root,root);p=source.project(e,root,row)
  self.assertEqual(p['words'][24:29],source._current(e,13103001)['words'][24:29]);self.assertFalse(p[source.MARKER]['donor_decorators_copied'])
  source._current(e,root)['logicFunction']='0x1234';self.assertEqual(source.project(e,root,row),row);source._current(e,root)['logicFunction']='0x0'
  e.profile['skills']=[s for s in e.profile['skills']if s!=13103001]
  with self.assertRaises(ValueError):source.project(e,root,row)
 def test_actual_zhuifeng_ground_then_positive_hit_gains50li_once(self):
  f,r,e=self.ready(3);f.effect.powers[9]=(0,100);f.route(13117001,2501);self.assertTrue(e.last_result['accepted'],e.last_result);before=f.effect.powers[9]
  commits,raw=self.advance(f,r,e);hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertTrue(hits);self.assertGreater(hits[-1]['damage'],0);self.assertEqual(f.effect.powers[9],(before[0]+50,100));self.assertIsNotNone(commits[-1].motion)
  old=copy.deepcopy((r.boss,e.state,f.effect.powers,r.rng.getstate()));r.accepted(raw);self.assertEqual((r.boss,e.state,f.effect.powers,r.rng.getstate()),old)
 def test_actual_eagle_root_positive_and_source_callback_unrecovered(self):
  f,r,e=self.ready(8);f.route(19290001,2502);self.assertTrue(e.last_result['accepted'],e.last_result);commits,raw=self.advance(f,r,e)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertTrue(hits);self.assertGreater(hits[-1]['damage'],0);self.assertEqual(commits[-1].phase.issued['root'],19290001);self.assertNotIn(19180003,e.profile['skills'])
 def test_zhuifeng_primary_store_failure_and_retry_never_double_li_or_motion(self):
  f,r,e=self.ready(3);f.effect.powers[9]=(0,100);f.route(13117001,2503);commits,raw=self.advance(f,r,e,fail=True);before,disk=f._support_before
  self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry);self.assertEqual(f.effect.powers[9],(50,100));old=copy.deepcopy((r.boss,e.state,f.effect.powers));r.accepted(retry);self.assertEqual((r.boss,e.state,f.effect.powers),old)
 def test_public_eagle_pojun_primary_and_actual_yingji_area_excludes_primary(self):
  h=ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(8);p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[19112300];p['deco_ids']=expand_groups([19112300]);f.c.profile=p;f.skills.update_profile(p)
  for i in(0,1):f.effect.powers[i]=(p['powers'][i],p['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for i,a in enumerate(actors):h.place(w,a,origin,100+100*i,0)
  first=f.f.target();second=next(a for a in actors if a!=first);before=copy.deepcopy(w.state);f.route(19290001,2504);self.assertTrue(e.last_result['accepted'],e.last_result);commits,raw=self.advance(f,w,e,public=True)
  self.assertEqual(len(commits[-1].action.quotes),1);q=commits[-1].action.quotes[0];self.assertEqual(q['target'],second);self.assertEqual(q['damage_plan']['source_career_root'],19290001);self.assertLess(w.state['mobs'][first]['hp'][0],before['mobs'][first]['hp'][0]);self.assertLess(w.state['mobs'][second]['hp'][0],before['mobs'][second]['hp'][0])

def load_tests(loader,tests,pattern):return unittest.TestSuite(SupportDamageTests(name)for name in SupportDamageTests.__dict__ if name.startswith('test_'))
if __name__=='__main__':unittest.main()
