"""少林低空招式只消费真实 Entry 快照中的原生 IsAir 事实。"""
import copy
import unittest
from unittest.mock import patch
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics import test_shaolin_description_contract as fixture
import native_career_cast_bridge as cast_bridge
import native_shaolin_mechanics as shaolin


class ShaolinAirEntryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ShaolinDescriptionTests.setUpClass();cls.profiles=fixture.ShaolinDescriptionTests.profiles
 ready=fixture.ShaolinDescriptionTests.ready

 def test_five_air_roots_use_only_guarded_native_fact_and_replay_once(self):
  for root in sorted(shaolin.AIR):
   for air in(True,False,None):
    with self.subTest(root=root,air=air):
     f,r,e=self.ready(angry=root in shaolin.NU_ONLY)
     original_sample=f.f.terrain.player_sample
     def sample(scene,actor,map_id):
      native=original_sample(scene,actor,map_id)
      if native is None:return None
      fact=dict(policy='original-owned-air-fields-read-only',known=air is not None,
       flags=0x40000 if air else 0,forced=0,extra=0,value=air is True)
      return dict(native,actor=str(actor),map_id=map_id,scene=scene,native_air=fact)
     f.f.terrain.player_sample=sample
     captured=[];original_plan=cast_bridge.plan
     def capture(*args,**kwargs):
      proposal=original_plan(*args,**kwargs)
      captured.append(proposal['_career_cast'])
      return proposal
     flow=9300+sorted(shaolin.AIR).index(root)
     try:
      with patch.object(cast_bridge,'plan',side_effect=capture):
       audit.route(f,root,flow)
      self.assertTrue(e.last_result['accepted'],e.last_result)
      self.assertEqual(len(captured),1)
      cast=captured[0]
      context=cast.mechanic_context
      self.assertEqual(context.get('source_airborne'),air)
      if air is None:self.assertNotIn('source_airborne',context)
      else:self.assertEqual(context['fact_origins']['source_airborne'],'original guarded native IsAir fields')
      if air is True:self.assertEqual(cast.batch.modifiers.get('allow_low_airborne'),1)
      else:self.assertNotIn('allow_low_airborne',cast.batch.modifiers)
      committed=(copy.deepcopy(e.state),copy.deepcopy(r.cooldowns),copy.deepcopy(f.effect.powers),
       copy.deepcopy(r.store.state),r.store.path.read_bytes())
      audit.route(f,root,flow)
      self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state,r.store.path.read_bytes()),committed)
     finally:f.close()


if __name__=='__main__':unittest.main()
