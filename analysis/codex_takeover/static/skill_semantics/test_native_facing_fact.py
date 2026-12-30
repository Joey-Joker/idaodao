import copy,math,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_facing_fact import POLICY,project,sample_arguments
from static.skill_semantics import test_career_incoming_runtime as runtime_fixture
import native_career_incoming as incoming


class FacingTests(unittest.TestCase):
 def source(self):
  c=dict(scope=(99,10011,'a'*32,0),position=(100,200,300,0))
  s=dict(actor='99',map_id=10011,scene='a'*32,position=(100,200,150,0),physical_position=(100,200,300),
   native_facing=dict(policy=POLICY,known=True,vector=[0,1],physical_vector=[1,0],unit=[0,1],
    direction_mode=2,getter=0x1a91640,component_getter=0x182d6f0))
  return c,s
 def test_uses_logical_getter_vector_not_interpolated_or_old_cast_direction(self):
  c,s=self.source();c['caster_direction']=math.pi
  f=project(c,s);self.assertEqual(f['original_native_facing'],(0,1));self.assertEqual(f['original_native_facing_radians'],math.pi/2)
  self.assertNotIn('original_native_facing',c)
 def test_optional_unknown_preserves_context(self):
  c,s=self.source();s['native_facing']=dict(policy=POLICY,known=False)
  self.assertEqual(project(c,s),c);self.assertEqual(project(c,{}),c)
 def test_wrong_actor_scene_getter_and_normalization_are_rejected(self):
  c,s=self.source()
  for mutate in(lambda x:x.update(actor='100'),lambda x:x.update(scene='b'*32),
   lambda x:x['native_facing'].update(getter=123),lambda x:x['native_facing'].update(unit=[1,0]),
   lambda x:x['native_facing'].update(vector=[0,0])):
   b=copy.deepcopy(s);mutate(b)
   with self.assertRaises(ValueError):project(c,b)
 def test_actual_private_incoming_automatically_observes_fresh_owner_sample(self):
  runtime_fixture.IncomingRuntimeTests.setUpClass();fixture=runtime_fixture.IncomingRuntimeTests();x=fixture.case(0);self.addCleanup(fixture.doCleanups)
  e=x.skills.entry_skills;old=x.f.terrain.player_sample
  def sample(*a):
   s=old(*a);s.update(scene=a[0],actor=str(a[1]),map_id=a[2]);s['native_facing']=dict(policy=POLICY,known=True,vector=[-1,0],physical_vector=[0,1],unit=[-1,0],
    direction_mode=1,getter=0x1a91640,component_getter=0x182d6f0)
   return s
  x.f.terrain.player_sample=sample
  context=dict(scope=(e.actor,x.r.context['map_id'],x.c.npcs.scene,x.r.context['id']),
   position=x.f.terrain.point,powers={**x.effect.powers,**x.store.state.powers},private=True)
  p=incoming.bind(x.r,e,context,attacker=x.r.boss['actor'],skill=62105,flow=1)
  self.assertEqual(p._facing,math.pi)
  facts=p._facts(context['powers'],0,'actual-heading-test')
  dx=x.r.boss['physical'][0]-context['position'][0]
  self.assertEqual(facts['incoming_front'],dx<=0)
  # Moving the cached source away never becomes a fresh facing permission.
  context['position']=(context['position'][0]+1,*context['position'][1:])
  self.assertEqual(sample_arguments(x.r,e,context),{})

if __name__=='__main__':unittest.main()
