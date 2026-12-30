"""离渊已提交4秒阵的护体，实际NPC受击与临时Store回归。"""
import copy,random,unittest
from unittest.mock import patch
from static.skill_semantics import test_zhenwu_control_channel as control_fixture
from static.combat.test_entry_world import fixture as public
from native_career_guard_owner import liyuan_active
import native_career_incoming as incoming
import native_career_tick_owner as tick


class LiyuanWardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  control_fixture.ControlChannelTests.setUpClass()
  cls.profiles=control_fixture.ControlChannelTests.profiles
 def ready(self):
  f,w,e=control_fixture.ControlChannelTests.ready(self,private=True)
  origin=tuple(f.f.terrain.point)
  w.boss['physical']=(origin[0]+500,*origin[1:])
  w.boss['wire']=(origin[0]+500,origin[1],origin[2]/2,origin[3])
  w.boss['attack_is_ranged']=True;w.rng=random.Random(1)
  return f,w,e,origin
 def cast(self,f,w,e,root=18106001,flow=1):
  f.route(root,flow)
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def attack(self,f,w,e,position):
  observed=[];original=incoming.Controller.quote_damage
  def quote(controller,*args,**kwargs):
   out=original(controller,*args,**kwargs);observed.append(out);return out
  with patch.object(incoming.Controller,'quote_damage',quote):packets=w._attack(position)
  self.assertTrue(packets);self.assertEqual(len(observed),1)
  self.assertGreater(observed[0].original_damage,0)
  return observed[0]
 def test_outside_npc_attack_is_absorbed_inside_committed_array(self):
  f,w,e,origin=self.ready();self.cast(f,w,e)
  self.assertFalse(e.controlled(w.boss['actor']))
  f.effect.powers[3]=(20,f.effect.powers[3][1])
  dingli=f.effect.powers[3];hp=w.store.state.powers[0];result=self.attack(f,w,e,origin)
  self.assertEqual(result.damage_remaining,0);self.assertEqual(w.store.state.powers[0],hp)
  self.assertGreater(result.controller.attack_quote['dingli_damage'],0)
  self.assertEqual(f.effect.powers[3],dingli)
  self.assertTrue(result.modifiers['liyuan_prevent_dingli_damage'])
  self.assertEqual(e.state['career_semantics']['0']['statuses']['liyuan_area']['until'],104)
 def test_leave_array_change_layer_or_expire_removes_protection(self):
  for mode in ('outside','layer','expired'):
   with self.subTest(mode=mode):
    f,w,e,origin=self.ready();self.cast(f,w,e)
    if mode=='outside':f.f.terrain.point=(origin[0]+401,*origin[1:])
    elif mode=='layer':
     f.f.terrain.point=(*origin[:3],origin[3]+1)
     w.boss['physical']=(*w.boss['physical'][:3],origin[3]+1)
     w.boss['wire']=(*w.boss['wire'][:3],origin[3]+1)
    else:f.clock.advance(4)
    hp=w.store.state.powers[0][0]
    result=self.attack(f,w,e,tuple(f.f.terrain.point))
    self.assertGreater(result.damage_remaining,0);self.assertLess(w.store.state.powers[0][0],hp)
 def test_another_actual_skill_does_not_cancel_or_extend_array(self):
  f,w,e,origin=self.ready();self.cast(f,w,e)
  initial=copy.deepcopy(e.state['career_semantics']['0']['statuses']['liyuan_area'])
  generation=e.generation;f.clock.advance(.1);self.cast(f,w,e,18109501,flow=2)
  self.assertGreater(e.generation,generation)
  self.assertEqual(e.state['career_semantics']['0']['statuses']['liyuan_area'],initial)
  hp=w.store.state.powers[0];result=self.attack(f,w,e,origin)
  self.assertEqual(result.damage_remaining,0);self.assertEqual(w.store.state.powers[0],hp)
 def test_failed_cast_save_never_grants_ward(self):
  f,w,e,origin=self.ready();before=copy.deepcopy((e.state,w.store.state,w.cooldowns));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('isolated Liyuan cast Store failure')):
   f.route(18106001,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,w.cooldowns),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  result=self.attack(f,w,e,origin);self.assertGreater(result.damage_remaining,0)
 def test_failed_incoming_save_preserves_array_hp_and_disk(self):
  f,w,e,origin=self.ready();self.cast(f,w,e)
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('isolated Liyuan incoming Store failure')):
   with self.assertRaises(OSError):w._attack(origin)
  self.assertEqual((e.state,w.store.state,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
 def test_paid_cast_source_and_scope_are_required(self):
  for mode in ('unpaid','generation','scope','profile','unlearned'):
   with self.subTest(mode=mode):
    f,w,e,origin=self.ready();self.cast(f,w,e);ctx=dict(scope=e.scope,position=origin)
    self.assertTrue(liyuan_active(w,e,ctx))
    if mode=='unpaid':w.casts[(18106001,1)]['charged']=False
    elif mode=='generation':w.casts[(18106001,1)]['entry_generation']+=1
    elif mode=='scope':ctx['scope']=(*e.scope[:3],'other-instance')
    elif mode=='profile':e.state['career_semantics']['0']['profile_sha']='changed'
    else:e.profile['skills'].remove(18106001)
    self.assertFalse(liyuan_active(w,e,ctx))
 def test_expiry_tick_retires_array_and_ward_together(self):
  f,w,e,origin=self.ready();self.cast(f,w,e);f.clock.advance(4)
  tick.poll(e)
  self.assertNotIn('liyuan_area',e.state['career_semantics']['0']['statuses'])
  self.assertFalse(liyuan_active(w,e,dict(scope=e.scope,position=origin)))
  result=self.attack(f,w,e,origin);self.assertGreater(result.damage_remaining,0)


if __name__=='__main__':unittest.main()
