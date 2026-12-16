"""Actual final growth composition and original tempStore Tick display proof."""
import copy,unittest
from types import SimpleNamespace
from unittest.mock import patch
from career_profiles import load_profiles
from native_growth_profile import compose_profile,derived
from native_changsheng_mechanics import PASSIVE,BASIC
from native_career_mechanic_state import NAMESPACE
import native_changsheng_primary_balance as balance
from static.combat import audit_normal_skill_routes as fixture

class PrimaryBalanceOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
 def state(self):return SimpleNamespace(cultivation={'jingmai':{'nodes':[{'channel':1,'position':0,'level':1},{'channel':1,'position':5,'level':1}]}},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
 def composed(self,enabled):return compose_profile(dict(copy.deepcopy(self.profiles[12]),_description_semantics_enabled=enabled),self.state())
 def test_actual_final_compose_displays_mean_and_preserves_unsplit6_and_ratings_no_second_fight(self):
  original=self.composed(False);current=self.composed(True);proof=balance.verify(current);self.assertEqual(proof['source_primary'],original['primary']);self.assertEqual(proof['source_primary_cache'],original['primary_cache'])
  self.assertGreater(len(set(proof['source_primary'][:5])),1);self.assertEqual(current['primary'][:5],[sum(original['primary'][:5])//5]*5);self.assertEqual(current['primary'][5],original['primary'][5])
  self.assertEqual(current['fight'],original['fight']);self.assertEqual(current['powers'],original['powers']);self.assertEqual(current['_rating_basis'],original['_rating_basis']);self.assertEqual(current['primary_cache'][6:],original['primary_cache'][6:])
  self.assertEqual(derived(current,proof['source_primary']),derived(current,proof['exact_balanced']));self.assertIs(balance.project(current),current)
  with self.assertRaises(ValueError):compose_profile(current,self.state())
 def test_actual_tick_consumes_only_display_action_and_persists_unsplit_source_dedupe(self):
  profile=self.composed(True);before=copy.deepcopy(profile);f=fixture.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  f.route(BASIC,2990);self.assertTrue(e.last_result['accepted']);f.r.accepted(f.skills.poll_replies());f.clock.advance(.26);f.r.accepted(f.skills.poll_replies())
  proof=balance.verify(e.profile);own=e.state[NAMESPACE]['12'];self.assertEqual(own['counters']['primary_balance_source'],proof['source_primary'])
  events=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertTrue(events)
  self.assertFalse([a for v in events for a in v['unexecuted']if a.get('kind')=='primary_balance'or a.get('fact')=='primary_attributes'])
  self.assertEqual(e.profile['fight'],before['fight']);self.assertEqual(e.profile['_rating_basis'],before['_rating_basis'])
  f.clock.advance(1.01);f.r.accepted(f.skills.poll_replies());self.assertEqual(e.state[NAMESPACE]['12']['counters']['primary_balance_source'],proof['source_primary'])
 def test_gate_other_career_missing_passive_and_source_damage_mutation_fail_closed(self):
  for p in(self.composed(False),dict(self.composed(True),id=11)):
   self.assertIs(balance.project(p),p)
  p=self.composed(True);p['skills'].remove(PASSIVE);self.assertIs(balance.project(p),p)
  for field in('primary','fight','primary_cache'):
   p=self.composed(True);p[field][0]+=1
   with self.assertRaises(ValueError):balance.verify(p)
  p=dict(copy.deepcopy(self.profiles[12]),_description_semantics_enabled=True)
  with self.assertRaisesRegex(ValueError,'growth-composed'):balance.project(p)
 def test_native_equal_columns_are_actual_all13_fields_and_exact_total_fraction_retained(self):
  columns=balance.columns();self.assertEqual(columns['career'],'AC_CHANGSHENG');self.assertEqual(len(columns['primary_names']),5);self.assertEqual(len(columns['coefficients']),13)
  p=self.composed(True);proof=balance.verify(p);self.assertEqual(sum(proof['source_primary'][:5]),sum(proof['exact_balanced'][:5]));self.assertEqual(proof['source_primary'][5],proof['exact_balanced'][5])
 def test_actual_native515_cache_carries_balanced_integer_values_and_original_fight(self):
  import struct
  from build_full_attr_cache_probe import build_cache_sync
  p=self.composed(True);proof=balance.verify(p);packet=build_cache_sync(p['primary_cache'],p['fight'])
  self.assertEqual(int.from_bytes(packet[4:8],'big'),0x515);self.assertEqual(struct.unpack_from('>h',packet,12)[0],8)
  got=[struct.unpack_from('>Biii',packet,14+i*13)for i in range(8)]
  self.assertEqual([r[1]for r in got[:6]],proof['display_primary']);self.assertEqual([r[2]for r in got[:6]],proof['display_primary']);self.assertEqual([r[1]for r in got[6:]],proof['source_primary_cache'][6:])
  start=14+8*13;self.assertEqual(struct.unpack_from('>h',packet,start)[0],169)
  self.assertEqual([struct.unpack_from('>Biii',packet,start+2+i*13)[1]for i in range(169)],p['fight'])
 def test_original_profile_store_failure_does_not_advance_dedupe_or_change_display_source(self):
  profile=self.composed(True);f=fixture.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills;f.route(BASIC,2991)
  before=copy.deepcopy((e.state,e.profile));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual display-only Tick save')):f.r.accepted(f.skills.poll_replies())
  self.assertEqual(e.profile,before[1]);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertNotIn('primary_balance_source',e.state.get(NAMESPACE,{}).get('12',{}).get('counters',{}))

if __name__=='__main__':unittest.main()
