"""琴心三叠低空事实使用原 IsAir 和同范围地形高度；250cm 为 LOCAL。"""
import copy,unittest
from unittest.mock import patch
from native_air_fact import POLICY
from native_skill_facts import SkillFacts
from native_zhenwu_mechanics import CLOUD_BODY_MAX_HEIGHT_CM
import native_career_cast_bridge as cast_bridge
import native_tianxiang_mechanics as tx
from static.skill_semantics import test_tianxiang_current_description as description


class TianxiangAirEntryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  description.CurrentDescriptionTests.setUpClass();cls.profiles=description.CurrentDescriptionTests.profiles
 ready=description.CurrentDescriptionTests.ready
 pump=description.CurrentDescriptionTests.pump
 def air_fixture(self,height,air,prove=True):
  f,e=self.ready();terrain=f.f.terrain;original=terrain.player_sample
  x,y,_,layer=terrain.point;terrain.point=(x,y,1000+height,layer);terrain.wire_z=500+height/2
  def sample(scene,actor,map_id):
   return dict(original(scene,actor,map_id),actor=str(actor),map_id=map_id,scene=scene,z_factor=2,
    native_air=dict(policy=POLICY,known=air is not None,value=air is True,flags=0x40000 if air else 0,forced=0,extra=0))
  terrain.player_sample=sample
  scope=(e.actor,f.r.context['map_id'],f.c.npcs.scene,f.r.context['id'])
  f.c.world_mobs=None
  f.c._request_boundary=None
  f.c.power4_scope=lambda:dict(actor=scope[0],map_id=scope[1],scene=scope[2],instance=scope[3])
  f.c.skill_facts=SkillFacts(f.c,terrain,f.emit,clock=f.clock)
  if prove:
   f.c.skill_facts.poll()
   for q in terrain.calls:
    if q['id']not in terrain.results:
     terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
   f.c.skill_facts.poll()
   self.assertEqual(f.c.skill_facts.height(scope,sample(scope[2],scope[0],scope[1])),height)
  return f,e
 def capture(self,f,flow):
  captured=[];original_plan=cast_bridge.plan
  def plan(*args,**kwargs):
   proposal=original_plan(*args,**kwargs);captured.append(proposal['_career_cast']);return proposal
  with patch.object(cast_bridge,'plan',side_effect=plan):f.route(tx.QIN,flow)
  self.assertTrue(f.skills.entry_skills.last_result['accepted'],f.skills.entry_skills.last_result)
  self.assertEqual(len(captured),1)
  return captured[0]
 def saved(self,f,e):
  return copy.deepcopy((e.state,e.serial,e.pending,f.effect.powers,f.r.cooldowns,f.store.state,f.r.boss)),f.store.path.read_bytes()
 def prove(self,f):
  facts=f.c.skill_facts;facts.poll()
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:
    f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
  facts.poll()
 def dispatch(self,f,raw):
  pre=f.r.preflight(0x172,raw)
  return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
 def test_first_air_sample_defers_until_proof_then_retries_same_flow_once(self):
  from static.world_mobs.test_world_mob_runtime import request
  for height in(100,250,251):
   with self.subTest(height=height):
    f,e=self.air_fixture(height,True,False);facts=f.c.skill_facts
    raw=request(tx.QIN,6322,f.r.boss['actor'],actor=e.actor,direction=0)
    before=self.saved(f,e);self.assertEqual(facts.defer_cloud_body(raw),[])
    self.assertEqual(facts.defer_cloud_body(raw),[]);self.assertEqual(self.saved(f,e),before)
    self.assertEqual(facts.resume_cloud_body(lambda *args:self.fail('unproved height dispatched')),[])
    self.prove(f);facts.resume_cloud_body(lambda mid,packet:self.dispatch(f,packet))
    self.assertEqual(facts.resume_cloud_body(lambda *args:self.fail('duplicate deferred cast')),[])
    if height>250:
     self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'tianxiang_qin_low_air_height')
     self.assertEqual(self.saved(f,e),before)
    else:
     self.assertTrue(e.last_result['accepted'],e.last_result);committed=self.saved(f,e)
     self.dispatch(f,raw);self.assertEqual(self.saved(f,e),committed)
     hp=f.r.boss['hp'][0];self.pump(f,1.05);self.assertLess(f.r.boss['hp'][0],hp)
    self.doCleanups()
 def test_unproved_air_timeout_never_pays_or_dispatches(self):
  from static.world_mobs.test_world_mob_runtime import request
  f,e=self.air_fixture(100,True,False);facts=f.c.skill_facts
  raw=request(tx.QIN,6323,f.r.boss['actor'],actor=e.actor,direction=0);before=self.saved(f,e)
  self.assertEqual(facts.defer_cloud_body(raw),[]);f.clock.advance(3)
  packets=facts.resume_cloud_body(lambda *args:self.fail('expired air request dispatched'))
  self.assertEqual(len(packets),1);self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0x17d)
  self.assertEqual(self.saved(f,e),before);self.assertIsNone(facts.cloud_body_request)
 def test_verified_low_air_commits_original_hit_control_and_replay_once(self):
  self.assertEqual(CLOUD_BODY_MAX_HEIGHT_CM,250)
  for height in(100,CLOUD_BODY_MAX_HEIGHT_CM):
   with self.subTest(height=height):
    f,e=self.air_fixture(height,True);proposal=self.capture(f,6320)
    self.assertIs(proposal.mechanic_context['low_airborne'],True)
    self.assertEqual(proposal.mechanic_context['native_height'],height)
    self.assertIn('LOCAL',proposal.mechanic_context['fact_origins']['low_airborne'])
    self.assertEqual(proposal.batch.modifiers['allow_low_airborne'],1)
    committed=self.saved(f,e);f.route(tx.QIN,6320);self.assertEqual(self.saved(f,e),committed)
    hp=f.r.boss['hp'][0];self.pump(f,1.05)
    self.assertLess(f.r.boss['hp'][0],hp)
    self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppress')
    self.doCleanups()
 def test_ground_high_unknown_air_and_unproved_height_never_grant_low_air(self):
  for height,air,prove in((0,True,True),(251,True,True),(100,False,True),(100,None,True),(100,True,False)):
   with self.subTest(height=height,air=air,prove=prove):
    f,e=self.air_fixture(height,air,prove);before=self.saved(f,e)
    if air is True:
     f.route(tx.QIN,6321)
     self.assertFalse(e.last_result['accepted'],e.last_result)
     self.assertEqual(e.last_result['reason'],'tianxiang_qin_low_air_height')
     self.assertEqual(self.saved(f,e),before)
    else:
     proposal=self.capture(f,6321)
     self.assertIs(proposal.mechanic_context['low_airborne'],False)
     self.assertNotIn('allow_low_airborne',proposal.batch.modifiers)
    self.doCleanups()


if __name__=='__main__':unittest.main()
