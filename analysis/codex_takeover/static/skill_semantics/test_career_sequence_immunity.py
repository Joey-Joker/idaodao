"""Actual paid casts, real schedule and temporary original Store only."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
from native_career_sequence_immunity import active

class SequenceImmunityTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self):
  p=copy.deepcopy(self.profiles[1]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[16122300];p['deco_ids']=expand_groups([16122300])
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  audit.route(f,16102001,2601);audit.pump(f,1)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  return f,e
 def leases(self,e):return [v for v in e.state['status']['career_effect_leases'].values()if v.get('sequence_owner')]
 def test_empowered_twenty_two_hits_keep_immunity_past_old_two_seconds_then_remove(self):
  f,e=self.ready();start=len(f.events);audit.route(f,16106001,2602);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(len(e.pending['plan']['stages']),22);leases=self.leases(e);self.assertEqual(len(leases),1)
  lease=leases[0];self.assertAlmostEqual(lease['until']-f.clock(),6.72)
  audit.pump(f,3);self.assertTrue(active(e,lease,f.clock()));self.assertTrue(self.leases(e))
  audit.pump(f,4.);self.assertFalse(self.leases(e))
  self.assertEqual(len([v for k,v in f.events[start:]if k=='dungeon_player_hit']),22)
 def test_new_real_cast_revokes_only_old_sequence_immunity_and_failed_cast_preserves(self):
  f,e=self.ready();audit.route(f,16106001,2603);before=copy.deepcopy(e.state);lease=self.leases(e)[0]
  audit.pump(f,1);f.clock.advance(1)
  # Move past the original admission hold without completing all22 leaves.
  before=copy.deepcopy((e.state,e.generation,f.store.state));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('same original cast Store failed')):audit.route(f,16108001,2604)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.generation,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertTrue(active(e,lease,f.clock()))
  audit.route(f,16108001,2605);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(active(e,lease,f.clock()))
 def test_no_paid_schedule_never_substitutes_fixed_two_seconds(self):
  f,e=self.ready()
  from native_career_sequence_immunity import route
  state,actions=route(e,[dict(kind='control_immunity_request',source_root=16106001,until_sequence_end=True)],e.state,
   dict(scope=e.scope,root=16106001,flow=999,now=f.clock()))
  self.assertIn('_sequence_immunity_unresolved',actions[0]);self.assertNotIn('seconds',actions[0]);self.assertEqual(state,e.state)

 def burst_final(self):
  p=copy.deepcopy(self.profiles[12]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[11312100];p['deco_ids']=expand_groups([11312100])
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  audit.route(f,11150401,2610);self.assertTrue(e.last_result['accepted'],e.last_result)
  lease=self.leases(e)[0]
  while e.pending['index']<len(e.pending['plan']['stages']):
   f.clock.advance(max(0,e.pending['next_at']-f.clock()))
   e._next_entry_phase()
  raw,phase=next((raw,phase)for raw,phase in e.issued.items()
   if phase.get('last')and phase['kind']=='default')
  f.clock.advance(max(0,lease['sequence_owner']['until']-f.clock())+.05)
  self.assertIs(e.authorize(raw),phase)
  self.assertLess(f.clock(),phase['expires'])
  return f,e,lease,raw,phase

 def test_burst_paid_final_authority_keeps_immunity_after_original_cutoff(self):
  f,e,lease,raw,phase=self.burst_final()
  self.assertGreater(f.clock(),lease['sequence_owner']['until'])
  self.assertEqual(phase['skill'],11150404)
  self.assertTrue(active(e,lease,f.clock()))
  from native_career_sequence_immunity import end
  leases=e.state['status']['career_effect_leases']
  end(leases,dict(cast_key=lease['cast_key']),e.scope)
  self.assertFalse(any(row.get('cast_key')==lease['cast_key']for row in leases.values()))

 def test_burst_cutoff_extension_rejects_unpaid_or_unauthorized_phase(self):
  f,e,lease,raw,phase=self.burst_final()
  self.assertTrue(active(e,lease,f.clock()))
  with patch.dict(e.pending['plan'],_career_sequence='11150401:2610:1'):
   self.assertFalse(active(e,lease,f.clock()))
  with patch.object(e,'authorize',return_value=copy.copy(phase)):
   self.assertFalse(active(e,lease,f.clock()))
  for field,value in(('root',11151601),('flow',2611),('generation',e.generation+1),
                      ('last',False),('kind','open'),('skill',11150402),('done',True)):
   with self.subTest(field=field,value=value),patch.dict(phase,{field:value}):
    self.assertFalse(active(e,lease,f.clock()))
  with patch.dict(phase,expires=f.clock()):
   self.assertFalse(active(e,lease,f.clock()))
  for field,value in(('scope',e.scope[:-1]+(e.scope[-1]+1,)),('profile','foreign-profile')):
   with self.subTest(field=field),patch.dict(lease['sequence_owner'],{field:value}):
    self.assertFalse(active(e,lease,f.clock()))
  self.assertTrue(active(e,lease,f.clock()))

if __name__=='__main__':unittest.main()
