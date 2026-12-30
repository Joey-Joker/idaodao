"""真实socketpair队伍的神刀会伤来源进入接收者实际伤害报价。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_team_effects as teams
from static.skill_semantics import test_shendao_description_contract as skill
import native_career_phase_bridge as bridge

class ShendaoTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):teams.TeamEffectTests.setUpClass();cls.profiles=teams.TeamEffectTests.profiles
 peer=teams.TeamEffectTests.peer
 ready=teams.TeamEffectTests.ready
 advance=teams.TeamEffectTests.advance
 def prepare(self,root):
  self.ready(19112200 if root==19290001 else None,career=8,source_career=8)
  for f,w,e in(self.source,self.target):
   x,y,z,l=w.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.skills.movement.sampled=True
  f,w,e=self.source;skill.ShendaoDescriptionTests.cast(self,f,e,root,5300)
  skill.ShendaoDescriptionTests.full_pump(self,f,1.2)
  self.target[0].clock.advance(1.2);self.now+=1.2
  w.c.team.refresh_effects();self.target[1].c.team.refresh_effects()
 def hit(self,flow=5301):
  f,w,e=self.target;actual=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return actual(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):
   skill.ShendaoDescriptionTests.cast(self,f,e,19107001,flow)
   skill.ShendaoDescriptionTests.full_pump(self,f,.15)
  return seen
 def test_real_other_actor_gets_canghai_crit_and_zhuo_qisha_keeps_base(self):
  for root in(19030001,19290001):
   with self.subTest(root=root):
    self.prepare(root);before=copy.deepcopy(self.source[2].state);seen=self.hit()
    self.assertTrue(seen);self.assertTrue(all(v.get('crit_damage_add',0)==(.1 if root==19030001 else 0) for v in seen),seen)
    self.assertEqual(self.source[2].state,before);self.doCleanups()
 def test_leave_and_source_expiry_remove_actual_eligibility(self):
  for mode in('leave','expiry','outside'):
   with self.subTest(mode=mode):
    self.prepare(19030001)
    if mode=='leave':self.registry.leave(self.source[1].c.team.lease)
    elif mode=='expiry':self.advance(15)
    else:
     f,w,e=self.target;x,y,z,l=f.f.terrain.point;self.source[0].f.terrain.point=(x+2001,y,z,l);self.source[1].c.team.refresh_effects()
    self.assertTrue(all(v.get('crit_damage_add',0)==0 for v in self.hit()),mode);self.doCleanups()

if __name__=='__main__':unittest.main(verbosity=2)
