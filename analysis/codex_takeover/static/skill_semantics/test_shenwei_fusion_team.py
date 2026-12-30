"""真实socketpair队伍、正式融合和接收者付款CD；仅临时角色。"""
import copy,math,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_skill_cooldowns import binding
from static.skill_semantics import test_career_team_effects as teams
from static.skill_semantics.test_shenwei_fusion_contract import QISHA
import native_fusion as fusion


class FusionTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):teams.TeamEffectTests.setUpClass();cls.profiles=load_profiles(200)
 peer=teams.TeamEffectTests.peer
 ready=teams.TeamEffectTests.ready
 advance=teams.TeamEffectTests.advance
 def send(self,f,w,e,root,flow):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,w.boss['actor'],actor=e.actor,direction=math.pi)
  pre=w.preflight(0x172,raw)
  return pre if pre is not None else w.accepted(f.skills.handle_request(0x172,raw)or[])
 def prepare(self):
  self.ready(career=1,source_career=2)
  f,w,e=self.source
  p=fusion.quote(dict(actor_id=e.actor,career=2,level=200),project(self.profiles[2]),{},
   dict(action='merge',serial=7,op=0))['prepared_profile']
  f.skills.update_profile(p);w.c.profile=e.profile
  f.route(QISHA,900);self.assertTrue(e.last_result['accepted'],e.last_result)
  w.c.team.refresh_effects();self.advance(.1)
 def target_cast(self,root=16108001,flow=901):
  f,w,e=self.target;at=f.clock();self.send(f,w,e,root,flow)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
  return w.cooldowns[(binding(root)or{}).get('cd_id',root)]-at
 def test_other_career_real_paid_cooldown_reduced_and_source_unchanged(self):
  self.prepare();before=copy.deepcopy((self.source[1].store.state,self.source[2].state))
  self.assertAlmostEqual(self.target_cast(),self.target[2].row(16108001)['cdLength']/1000*.8)
  self.assertEqual((self.source[1].store.state,self.source[2].state),before)
 def test_leave_expiry_distance_layer_and_stale_source_remove_discount(self):
  for mode in('leave','expiry','distance','layer','stale'):
   self.prepare();f,w,e=self.source
   if mode=='leave':self.registry.leave(w.c.team.lease)
   elif mode=='expiry':self.advance(10)
   elif mode=='stale':self.advance(1.01,publish=False)
   else:
    x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+5001,y,z,l)if mode=='distance'else(x,y,z,l+1)
    w.c.team.refresh_effects()
   self.assertAlmostEqual(self.target_cast(),self.target[2].row(16108001)['cdLength']/1000)
   self.doCleanups()
 def test_target_store_failure_does_not_pay_or_set_discounted_cd(self):
  self.prepare();f,w,e=self.target
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.cooldowns));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Longgang target Store')):self.send(f,w,e,16108001,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,f.effect.powers,w.cooldowns),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.assertAlmostEqual(self.target_cast(flow=902),e.row(16108001)['cdLength']/1000*.8)
 def test_source_revocation_between_quote_and_commit_rejects_payment(self):
  import native_career_cast_bridge as bridge
  for mode in('leave','expiry'):
   self.prepare();f,w,e=self.target;original=bridge.prepare_commit
   def revoke(*args,**kw):
    if mode=='leave':self.registry.leave(self.source[1].c.team.lease)
    else:self.advance(10)
    return original(*args,**kw)
   before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.cooldowns))
   with patch.object(bridge,'prepare_commit',revoke):self.send(f,w,e,16108001,901)
   self.assertFalse(e.last_result['accepted']);self.assertIn('龙罡队伍调息来源',e.last_result['reason'])
   self.assertEqual((e.state,w.store.state,f.effect.powers,w.cooldowns),before);self.doCleanups()
 def test_support_cooldown_retained_and_self_discount_expires_at_ten_seconds(self):
  self.prepare()
  self.assertAlmostEqual(self.target_cast(root=16111001),self.target[2].row(16111001)['cdLength']/1000)
  f,w,e=self.source;self.advance(10);at=f.clock();f.route(15303001,902)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertAlmostEqual(w.cooldowns[binding(15303001)['cd_id']]-at,e.row(15303001)['cdLength']/1000*.6)


if __name__=='__main__':unittest.main()
