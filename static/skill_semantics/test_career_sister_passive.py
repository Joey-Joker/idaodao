"""Real hit light threshold and numeric owned sister stat projection."""
import copy,unittest
from static.skill_semantics import test_career_sister_combat_production as fixture
from native_career_sister_passive import filter_status_actions

class SisterPassiveTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.SisterCombatProductionTests.setUpClass();cls.profiles=fixture.SisterCombatProductionTests.profiles
 ready=fixture.SisterCombatProductionTests.ready;route=fixture.SisterCombatProductionTests.route;summon=fixture.SisterCombatProductionTests.summon;source=fixture.SisterCombatProductionTests.source
 def active(self):
  f,e,r,raw=self.source();base=r.service.defender();f.effect.powers[9]=(98,100);f.r.accepted([raw])
  lease=e.state['career_semantics']['11']['statuses']['sister_attack10'];self.assertEqual(lease['actor'],base.actor_id)
  return f,e,r,raw,base
 def test_actual_light100_consumed_once_then_own_sister_attack_stats20percent_for10seconds(self):
  f,e,r,raw,base=self.active();q=r.service.defender()
  self.assertEqual(q.stats.external_attack,tuple(v*1.2 for v in base.stats.external_attack));self.assertEqual(q.stats.internal_attack,tuple(v*1.2 for v in base.stats.internal_attack));self.assertEqual(f.effect.powers[9],(0,100))
  self.assertEqual(r.service.defender().stats,q.stats);f.r.accepted([raw]);self.assertEqual(r.service.defender().stats,q.stats)
  f.clock.advance(10.01);self.assertEqual(r.service.defender().stats,base.stats)
 def test_only_matching_renderer_can_consume_generic_status_diagnostic(self):
  f,e,r,raw,base=self.active();action=dict(kind='status',feature='passive.light100',target=base.actor_id,status='attack_multiplier',value=1.2,seconds=10,source_actor=e.actor,source_root=11141018)
  remaining,handled=filter_status_actions(f.r,e,[action],e.state);self.assertFalse(remaining);self.assertTrue(handled[0]['duplicate_generic_status_suppressed'])
  for key,value in(('target',base.actor_id+1),('value',1.3),('seconds',20)):
   bad=dict(action);bad[key]=value
   with self.assertRaises(ValueError):filter_status_actions(f.r,e,[bad],e.state)
 def test_forged_foreign_actor_lease_rejected_and_other_scope_not_applied(self):
  f,e,r,raw,base=self.active();state=copy.deepcopy(e.state)
  e.state['career_semantics']['11']['statuses']['sister_attack10']['actor']+=1
  with self.assertRaises(ValueError):r.service.defender()
  e.state=state;e.state['career_semantics']['11']['scope']=[e.actor,99999,*r.service.scope[2:]]
  self.assertEqual(r.service.defender().stats,base.stats)

if __name__=='__main__':unittest.main(verbosity=2)
