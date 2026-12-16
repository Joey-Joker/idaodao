"""实际副本破定、凤灵解破定及存档重试。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_current_conditional_closure as fixture
from static.skill_semantics.audit_description_forms import route
from native_entry_runtime import _snapshot
import native_career_self_conditions as self_status

class SelfConditionsProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ConditionalClosureTests.setUpClass();cls.profiles=fixture.ConditionalClosureTests.profiles
 ready=fixture.ConditionalClosureTests.ready
 def case(self,group=self_status.GROUP,*,fengling=False):
  f,r,e=self.ready(group=group,power=100 if fengling else 0);r.rng.seed(1)
  if fengling:
   from native_changsheng_mechanics import CORE
   from static.skill_semantics.test_changsheng_current_description import CurrentDescriptionTests
   route(f,CORE,3919);self.assertTrue(e.last_result['accepted'],e.last_result)
   CurrentDescriptionTests.pump(self,f,2.85)
   self.assertIn('fengling',e.state['career_semantics']['12']['statuses'])
   f.clock.advance(r.boss['career_control_until']-f.clock())
  current,maximum=f.effect.powers[3];self.assertGreater(maximum,0)
  # Legitimate initial low resource. The actual original NPC attack,not this
  # resource setup,generates the zero transition and source proof.
  f.effect.powers[3]=(1,maximum);return f,r,e
 def context(self,r,e):return _snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True))
 def fact(self,r,e):return self_status.facts(e,self.context(r,e))
 def state(self,f,r,e):return copy.deepcopy((e.state,e.scope,e.serial,e.generation,r.store.state,r.boss,r.flow,f.effect.powers,r.rng.getstate(),r.cooldowns))
 def break_actual(self,f,r,e):
  before=self.state(f,r,e)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:out=r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertTrue(out);self.assertEqual(f.effect.powers[3][0],0)
  self.assertTrue(self.fact(r,e)['source_dingli_empty']);self.assertTrue(self.fact(r,e)['source_dingli_broken'])
  self.assertFalse(e.controlled(e.actor),'Broken determination is not generic control')
  return before
 def test_normal_wuqu_preserves_actual_break_and_gains_fifteen_fengyi(self):
  f,r,e=self.case();self.break_actual(f,r,e);old=copy.deepcopy(e.state['status'][self_status.KEY]);dp=f.effect.powers[3]
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:route(f,self_status.ROOT,3920);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[3],dp)
  facts=self.fact(r,e);self.assertTrue(facts['source_dingli_empty']);self.assertIs(facts['source_dingli_broken'],True)
  self.assertEqual(e.state['status'][self_status.KEY],old);self.assertEqual(f.effect.powers[9][0],15)
 def test_original_npc_store_io_creates_no_state_no_dp_and_retry_installs_once(self):
  f,r,e=self.case();before=self.state(f,r,e);disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('real incoming self break IO')):
   with self.assertRaises(OSError):r._attack(f.f.terrain.point)
  self.assertEqual(self.state(f,r,e),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.assertIs(self.fact(r,e)['source_dingli_broken'],False)
  self.break_actual(f,r,e)
 def test_cs_cast_store_io_keeps_broken_state_dp_rng_and_retry_consumes_once(self):
  f,r,e=self.case(group=None,fengling=True);self.break_actual(f,r,e);before=self.state(f,r,e)
  with patch.object(r.store,'_commit',side_effect=OSError('CS cleanse cast IO')):route(f,self_status.ROOT,3921)
  self.assertEqual(self.state(f,r,e),before);self.assertTrue(self.fact(r,e)['source_dingli_broken'])
  route(f,self_status.ROOT,3922);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIs(self.fact(r,e)['source_dingli_broken'],False);self.assertEqual(f.effect.powers[3][0],f.effect.powers[3][1])
 def test_normal_escape_no_wuqu_does_not_claim_break_removal_and_empty_unknown_not_source(self):
  f,r,e=self.case(group=None);self.break_actual(f,r,e);route(f,self_status.ROOT,3923)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(self.fact(r,e)['source_dingli_broken'])
  f,r,e=self.case();maximum=f.effect.powers[3][1];f.effect.powers[3]=(0,maximum)
  self.assertIsNone(self.fact(r,e)['source_dingli_broken']);self.assertTrue(self.fact(r,e)['source_dingli_empty'])
  route(f,self_status.ROOT,3924);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIsNone(self.fact(r,e)['source_dingli_broken']);self.assertNotIn(self_status.KEY,e.state['status'])
 def test_natural_dp_recovery_scope_nonce_and_profile_retire_source_not_control(self):
  f,r,e=self.case();self.break_actual(f,r,e);zero=f.effect.powers[3];f.effect.powers[3]=(1,zero[1])
  self.assertIs(self.fact(r,e)['source_dingli_broken'],False)
  state=self_status.clean_state(e,e.state,self.context(r,e));self.assertNotIn(self_status.KEY,state['status'])
  f.effect.powers[3]=zero;nonce=getattr(f.c,'session_nonce',None);f.c.session_nonce='reconnected'
  self.assertIsNone(self.fact(r,e)['source_dingli_broken']);f.c.session_nonce=nonce
  e.profile['level']+=1;self.assertIsNone(self.fact(r,e)['source_dingli_broken'])
 def test_real_death_removes_previous_break_and_actual_retry_positive_dp_has_no_source(self):
  f,r,e=self.case();self.break_actual(f,r,e)
  # The real attack's fatal outcome goes through the original death Store.
  draft=copy.deepcopy(r.store.state);draft.powers[0]=(1,draft.powers[0][1]);r.store._commit(draft);f.effect.powers[0]=draft.powers[0]
  for _ in range(10):
   f.clock.advance(3);r._attack(f.f.terrain.point)
   if r.store.state.powers[0][0]==0:break
  self.assertEqual(r.store.state.powers[0][0],0);self.assertNotIn(self_status.KEY,(e.state or{}).get('status',{}))
  r._retry();self.assertGreater(f.effect.powers[3][0],0);self.assertIs(self.fact(r,e)['source_dingli_broken'],False)
 def test_generic_short_history_eviction_does_not_revoke_installed_break_state(self):
  f,r,e=self.case(fengling=True);self.break_actual(f,r,e)
  # Faithfully exercise the bounded history's observable eviction result.
  # This does not fabricate another NPC hit or authorize any damage replay.
  e._career_incoming_receipts.clear();e._career_action_installed.clear()
  self.assertTrue(self.fact(r,e)['source_dingli_broken']);route(f,self_status.ROOT,3925)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIs(self.fact(r,e)['source_dingli_broken'],False)

if __name__=='__main__':unittest.main(verbosity=2)
