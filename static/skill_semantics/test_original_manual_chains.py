"""Real CSfive/SDfour actualC2S inputs,original20secCD and finite lease."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
import native_changsheng_five_source as chains

class ManualChainTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career):
  f=fixture.RouteCase(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True));self.addCleanup(f.close);e=f.skills.entry_skills;b=f.f.terrain.point
  f.r.boss['physical']=(b[0]+200,*b[1:]);f.r.boss['wire']=(b[0]+200,b[1],f.f.terrain.wire_z,b[3]);root=11150101 if career==12 else 19101001;return f,e,root
 def step(self,f,seconds=0):f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def test_n_real_inputs_emit_n_original_positive_stages_not_one_key_auto_and_keep_first_cd(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);stages=chains.SPECS[(career,root)];cd=None
    for i,sid in enumerate(stages):
     f.route(root,1900+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[sid]);self.step(f)
     if cd is None:cd=copy.deepcopy(f.r.cooldowns)
     self.assertEqual(f.r.cooldowns[root],cd[root]);self.assertEqual(len(self.hits(f,root)),i+1);self.assertGreater(self.hits(f,root)[-1]['damage'],0);self.step(f,.80001)
    self.assertEqual([v['resolved']for v in self.hits(f,root)],list(stages));hp=f.r.boss['hp'];f.route(root,1910);self.assertIsNot(f.r.casts.get((root,1910),{}).get('charged'),True);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.r.cooldowns[root],cd[root])
 def test_one_input_alone_never_autoplays_remaining_native_budget(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);f.route(root,1911);self.step(f)
    for _ in range(70):self.step(f,.05)
    self.assertEqual([h['resolved']for h in self.hits(f,root)],[chains.SPECS[(career,root)][0]])
 def test_before_actual_phase_store_or_original_hold_no_recast_grant(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);f.route(root,1912);f.clock.advance(.9);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
    before=f.store.path.read_bytes();f.route(root,1913);self.assertIsNot(f.r.casts.get((root,1913),{}).get('charged'),True);self.assertEqual(f.store.path.read_bytes(),before)
    self.step(f);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()));self.step(f,.80001);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))
    f,e,root=self.ready(career);f.route(root,1914);self.step(f);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()));f.route(root,1915);self.assertIsNot(f.r.casts.get((root,1915),{}).get('charged'),True)
 def test_real_committed_whiff_consumes_stage_and_next_input_uses_next_leaf(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);f.route(root,1916);body=f.f.terrain.point;p=f.r.boss['physical'];f.r.boss['physical']=(body[0]+9000,*p[1:]);self.step(f);self.assertEqual(self.hits(f,root),[])
    self.step(f,.80001);f.r.boss['physical']=p;f.route(root,1917);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],chains.SPECS[(career,root)][1])
 def test_first_cast_and_repeat_cast_store_io_do_not_advance_native_cursor_or_cd(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);before=copy.deepcopy((e.state,e.serial,f.r.cooldowns));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual first manual rootStore')):f.route(root,1918)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)
    f.route(root,1919);self.assertTrue(e.last_result['accepted']);self.step(f);self.step(f,.80001);before=copy.deepcopy((e.state,e.serial,f.r.cooldowns));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual repeat manual rootStore')):f.route(root,1920)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)
    f.route(root,1921);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],chains.SPECS[(career,root)][1])
 def test_window_nonce_profile_other_cast_revoke_manual_root_permission(self):
  for mode in('window','nonce','profile','othercast'):
   with self.subTest(mode=mode):
    f,e,root=self.ready(12);f.route(root,1922);self.step(f);self.step(f,.80001);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))
    if mode=='window':f.clock.advance(3.1)
    elif mode=='nonce':f.r.c.session_nonce='newnonce'
    elif mode=='profile':e.update_profile(dict(e.profile,level=e.profile['level']-1));f.r.c.profile=e.profile
    elif mode=='othercast':f.route(11150301,1923);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
 def test_actual_first_phase_store_failure_cannot_unlock_next_input_until_retry(self):
  f,e,root=self.ready(12);f.route(root,1924);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual first manual DEFAULT Store')):f.r.accepted(raw)
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk);f.clock.advance(.9);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()));f.r.accepted(raw);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))

 def cdrows(self,packets,root):
  from cooldown_protocol import decode_cooldown
  from native_skill_cooldowns import binding
  bid=binding(root)['cd_id']
  return[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]if r.type==1 and r.id==bid]
 def test_actual_cd_wire_opens_at_original_hold_then_restores_remaining_each_input_and_last(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);count=len(chains.SPECS[(career,root)])
    first=f.route(root,1930);self.assertEqual(self.cdrows(first,root)[-1].left,20000);self.step(f);cooldowns=copy.deepcopy(f.r.cooldowns)
    self.assertAlmostEqual(e._career_tick_cursor['next_at'],100.8)
    self.assertEqual(self.cdrows(self.step(f,.799),root),[]);self.assertNotIn(root,e._career_recast_views)
    rows=self.cdrows(self.step(f,.00101),root);self.assertEqual([(r.left,r.total)for r in rows],[(0,0)]);self.assertIn(root,e._career_recast_views)
    for n in range(1,count):
     rows=self.cdrows(f.route(root,1930+n),root);self.assertTrue(rows);self.assertGreater(rows[-1].left,0);self.assertEqual(rows[-1].total,20000)
     self.assertAlmostEqual(rows[-1].left,(120-f.clock())*1000,delta=1);self.assertNotIn(root,e._career_recast_views);self.step(f)
     rows=self.cdrows(self.step(f,.80001),root)
     if n<count-1:self.assertEqual([(r.left,r.total)for r in rows],[(0,0)])
     else:self.assertFalse(any(r.left==0 for r in rows));self.assertNotIn(root,e._career_recast_views)
     self.assertEqual(f.r.cooldowns,cooldowns)
 def test_actual_cd_wire_expiry_restore_and_tick_store_io_no_premature_zero(self):
  for career in(12,8):
   with self.subTest(career=career):
    f,e,root=self.ready(career);f.route(root,1940);self.step(f);cooldowns=copy.deepcopy(f.r.cooldowns);disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual manual cooldown Tick Store')):rows=self.cdrows(self.step(f,.80001),root)
    self.assertEqual(rows,[]);self.assertNotIn(root,e._career_recast_views);self.assertEqual(f.store.path.read_bytes(),disk)
    rows=self.cdrows(self.step(f,.01),root);self.assertEqual([(r.left,r.total)for r in rows],[(0,0)])
    rows=self.cdrows(self.step(f,2.20001),root);self.assertEqual(len(rows),1);self.assertGreater(rows[0].left,0);self.assertAlmostEqual(rows[0].left,(120-f.clock())*1000,delta=1);self.assertNotIn(root,e._career_recast_views);self.assertEqual(f.r.cooldowns,cooldowns)
 def test_actual_sealed_phase_input_facts_and_existing_fourth_source_single_owner(self):
  import native_career_phase_bridge as bridge
  original=bridge.prepare;seen=[]
  def spy(*a,**kw):
   result=original(*a,**kw)
   if result is not None:seen.append(result)
   return result
  f,e,root=self.ready(8)
  with patch.object(bridge,'prepare',side_effect=spy):
   for i in range(4):f.route(root,1950+i);self.step(f);self.step(f,.80001)
  fourth=[p for p in seen if p.issued['skill']==19101401]
  self.assertTrue(fourth);self.assertTrue(all(p.facts['input_segment']==4 and p.facts['input_phase']==1 for p in fourth));self.assertTrue(all(p.facts['effect_owners']['missing_damage']=='existing'for p in fourth))
  self.assertEqual(len(self.hits(f,root)),4);self.assertEqual([h['resolved']for h in self.hits(f,root)],list(chains.SPECS[(8,root)]));self.assertEqual(e.row(19101401)['words'][24:29],[0]*5)
  row=fourth[-1].issued['career_sequence'].sequence.plan['stages'][0]['row'];self.assertEqual(row['words'][24:29],e.row(19101301)['words'][24:29]);self.assertEqual(row['behaviorID'],19101401);self.assertEqual(row['selection'],__import__('native_career_sequence')._source_stage(e,root,19101401)['selection']);self.assertEqual(row['functions']['NeedsStatusFunc'],e.row(19101401)['functions']['NeedsStatusFunc'])

if __name__=='__main__':unittest.main()

