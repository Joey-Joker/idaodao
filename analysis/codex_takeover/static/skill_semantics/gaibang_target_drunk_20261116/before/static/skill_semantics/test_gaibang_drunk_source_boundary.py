"""No target drunken producer is invented from self drinking or spray."""
import copy,unittest
from static.combat import audit_normal_skill_routes as audit

class DrunkSourceBoundaryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profile=audit.load_profiles(130)[3]
 def test_real_self_drink_and_spray_do_not_fake_target_drunk_for_nusao_burn(self):
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True;p['_knack_deco_groups']=[13108300]
  p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([13108300])));p=enhance_profile(p)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(100,100);f.effect.powers[10]=(100,100)
  from static.skill_semantics import test_career_target_motion_bridge as motion
  motion.TargetBridgeTests().facing(f.r);x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.r.rng.seed(1)
  for root,flow in[(13110001,980),(13112001,981),(13112001,982),(13108001,983)]:
   f.clock.advance(.8);f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain()
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==13108001]
  self.assertTrue(hits);self.assertTrue(all(v['damage']>0 for v in hits))
  self.assertTrue(e.state['buffs'][str(e.actor)][str(131100)]['native']) # Actual self stance is not a target status.
  burns=e.state['status'].get('career_periodic_sources',{})
  self.assertFalse(any(v.get('root')==13108001 for v in burns.values()))
  deferred=[a for k,v in f.events if k=='career_description_phase_committed'for a in v.get('unexecuted',())]
  self.assertTrue(any(v.get('kind')=='requires_fact'and v.get('fact')=='target_drunk'for v in deferred))

if __name__=='__main__':unittest.main(verbosity=2)
