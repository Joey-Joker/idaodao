"""神刀云体真实 typed Entry/临时 Store；原 Air 与同范围地形取证。"""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_air_fact import POLICY
from native_skill_facts import SkillFacts
from native_shendao_mechanics import CLOUD_BODY_ROOTS,CLOUD_BODY_MAX_HEIGHT_CM
from static.skill_semantics import test_shendao_description_contract as description


class ShendaoCloudBodyTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  description.ShendaoDescriptionTests.setUpClass();cls.profiles=description.ShendaoDescriptionTests.profiles
 ready=description.ShendaoDescriptionTests.ready
 def fixture(self,height):
  f,e=self.ready();terrain=f.f.terrain
  original=terrain.player_sample
  x,y,_,layer=terrain.point;terrain.point=(x,y,1000+height,layer);terrain.wire_z=500+height/2
  def sample(scene,actor,map_id):
   return dict(original(scene,actor,map_id),actor=str(actor),map_id=map_id,scene=scene,z_factor=2,
    native_air=dict(policy=POLICY,known=True,value=True,flags=0x40000,forced=0,extra=0))
  terrain.player_sample=sample
  scope=(e.actor,f.r.context['map_id'],f.c.npcs.scene,f.r.context['id'])
  f.c.world_mobs=None
  f.c._request_boundary=None
  f.c.power4_scope=lambda:dict(actor=scope[0],map_id=scope[1],scene=scope[2],instance=scope[3])
  f.c.skill_facts=SkillFacts(f.c,terrain,f.emit,clock=f.clock)
  return f,e,scope
 def ground(self,f):
  for q in f.f.terrain.calls:
   if q['id'] not in f.f.terrain.results:
    f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
 def prove(self,f,scope,height):
  facts=f.c.skill_facts;facts.poll();self.ground(f);facts.poll()
  self.assertEqual(facts.height(scope,f.f.terrain.player_sample(scope[2],scope[0],scope[1])),height)
 def pump(self,f):
  for _ in range(35):
   self.ground(f);f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
 def raw(self,f,e,root,flow):
  from static.world_mobs.test_world_mob_runtime import request
  return request(root,flow,f.r.boss['actor'],actor=e.actor,direction=0)
 def dispatch(self,f,raw):
  pre=f.r.preflight(0x172,raw)
  return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
 def saved(self,f,e):
  return copy.deepcopy((e.state,e.generation,e.pending,f.effect.powers,f.r.cooldowns,f.store.state,f.r.boss)),f.store.path.read_bytes()
 def test_both_original_roots_hit_at100_and_existing250_boundary(self):
  from native_zhenwu_mechanics import CLOUD_BODY_MAX_HEIGHT_CM as existing_limit
  self.assertEqual(CLOUD_BODY_MAX_HEIGHT_CM,existing_limit)
  for root in sorted(CLOUD_BODY_ROOTS):
   for height in(100,CLOUD_BODY_MAX_HEIGHT_CM):
    with self.subTest(root=root,height=height):
     f,e,scope=self.fixture(height);self.prove(f,scope,height);hp=f.r.boss['hp'][0]
     self.dispatch(f,self.raw(f,e,root,5800));self.assertTrue(e.last_result['accepted'],e.last_result);self.pump(f)
     self.assertLess(f.r.boss['hp'][0],hp)
     self.assertFalse([v for k,v in f.events if k=='career_entry_phase_committed'and v.get('reason')])
     if root==19106001:
      issued=e.state['status']['career_motion_issued']
      self.assertEqual((issued['root'],issued['low_airborne_height_cm'],issued['endpoint'][2]),(root,height,500))
      self.assertFalse(issued['arrival_verified'])
 def test_above_boundary_rejects_before_resources_cooldowns_or_store(self):
  for root in sorted(CLOUD_BODY_ROOTS):
   with self.subTest(root=root):
    f,e,scope=self.fixture(CLOUD_BODY_MAX_HEIGHT_CM+1);self.prove(f,scope,CLOUD_BODY_MAX_HEIGHT_CM+1)
    before=self.saved(f,e);self.dispatch(f,self.raw(f,e,root,5810))
    self.assertFalse(e.last_result['accepted'],e.last_result)
    self.assertEqual(e.last_result['reason'],'shendao_cloud_body_height')
    self.assertEqual(self.saved(f,e),before)
 def test_first_air_sample_waits_for_ground_proof_then_resumes_once(self):
  for root in sorted(CLOUD_BODY_ROOTS):
   for height in(100,CLOUD_BODY_MAX_HEIGHT_CM,CLOUD_BODY_MAX_HEIGHT_CM+1):
    with self.subTest(root=root,height=height):
     f,e,scope=self.fixture(height);facts=f.c.skill_facts;raw=self.raw(f,e,root,5820);before=self.saved(f,e)
     self.assertEqual(facts.defer_cloud_body(raw),[]);self.assertEqual(facts.defer_cloud_body(raw),[])
     self.assertEqual(self.saved(f,e),before);self.prove(f,scope,height)
     facts.resume_cloud_body(lambda mid,packet:self.dispatch(f,packet))
     self.assertEqual(facts.resume_cloud_body(lambda *args:self.fail('duplicate deferred cast')),[])
     if height>CLOUD_BODY_MAX_HEIGHT_CM:
      self.assertEqual(e.last_result['reason'],'shendao_cloud_body_height');self.assertEqual(self.saved(f,e),before)
     else:
      self.assertTrue(e.last_result['accepted'],e.last_result);self.pump(f)
      self.assertLess(f.r.boss['hp'][0],before[0][-1]['hp'][0])
 def test_direct_entry_with_unknown_height_rejects_without_payment(self):
  for root in sorted(CLOUD_BODY_ROOTS):
   with self.subTest(root=root):
    f,e,_=self.fixture(100);before=self.saved(f,e);self.dispatch(f,self.raw(f,e,root,5830))
    self.assertEqual(e.last_result['reason'],'shendao_cloud_body_height_unavailable')
    self.assertEqual(self.saved(f,e),before)


if __name__=='__main__':unittest.main(verbosity=2)
