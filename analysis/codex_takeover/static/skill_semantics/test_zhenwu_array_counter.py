"""动愈阵内上善：实际Entry、现有压制状态及多目标Store回归。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_zhenwu_control_channel as control_fixture
from static.combat.test_entry_world import fixture as public
import native_career_sequence as sequence


class ArrayCounterTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  control_fixture.ControlChannelTests.setUpClass()
  cls.profiles=control_fixture.ControlChannelTests.profiles
 def ready(self,*,controlled=True):
  f,w,e=control_fixture.ControlChannelTests.ready(self)
  f.skills.update_profile(e.profile)
  w.scene=f.c.npcs.scene='a'*32;w.state['scene']=w.scene
  origin=f.f.terrain.pos;actors=sorted(w.state['mobs'])
  for n,actor in enumerate(actors):
   node=w.state['mobs'][actor];node['scene']=w.scene
   node['physical_position']=(origin[0]+100*(n+1),*origin[1:])
  self.cast(f,w,e,18109501)
  f.f.clock.now+=.5
  # 既有服务端压制状态作为条件fixture；未伪称NPC已生产此控制。
  if controlled:e.state['status'].update(control_actor=e.actor,control_until=f.f.clock()+2)
  return f,w,e,actors,origin
 def cast(self,*args,**kwargs):return control_fixture.ControlChannelTests.cast(self,*args,**kwargs)
 def test_selected_and_unselected_counter_controls_all_nearby_then_denies_second_stage(self):
  for selected in (False,True):
   with self.subTest(selected=selected):
    f,w,e,actors,origin=self.ready()
    self.assertTrue(e.controlled(e.actor))
    self.cast(f,w,e,18110001,flow=2,target=actors[0]if selected else 0)
    self.assertFalse(e.controlled(e.actor));self.assertTrue(all(e.controlled(a)for a in actors))
    self.assertTrue(e.state['career_semantics']['0']['statuses']['shangshan_guard']['triggered'])
    self.assertNotIn('shangshan_pursuit',e.state['career_semantics']['0']['statuses'])
    self.assertFalse(sequence.allows_recast(e,e.scope,18110001))
    self.assertNotIn(18110001,e._career_recast_views)
    self.assertIsNone(w.preflight(0x172,public.request(18110001,3,0)))
    from skill_support import build_cast_failure
    before=copy.deepcopy((e.state,w.cooldowns,f.effect.powers))
    packets=e.handle_entry(18110001,3,0,0)
    self.assertIn(build_cast_failure(18110001,3),packets);w.accepted(packets)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.cooldowns,f.effect.powers),before)
 def test_area_counter_obeys_real_radius_layer_and_target_immunity(self):
  for mode in ('outside','layer','immune'):
   with self.subTest(mode=mode):
    f,w,e,actors,origin=self.ready();node=w.state['mobs'][actors[-1]]
    if mode=='outside':node['physical_position']=(origin[0]+401,*origin[1:])
    elif mode=='layer':node['physical_position']=(*node['physical_position'][:3],origin[3]+1)
    else:node['control_immune']=True
    self.cast(f,w,e,18110001,flow=2)
    self.assertTrue(e.controlled(actors[0]));self.assertFalse(e.controlled(actors[-1]))
    self.assertFalse(e.controlled(e.actor))
 def test_inside_array_controls_nearby_even_without_existing_suppression(self):
  f,w,e,actors,origin=self.ready(controlled=False)
  f.f.terrain.pos=(origin[0]+350,*origin[1:])
  w.state['mobs'][actors[0]]['physical_position']=(origin[0]+450,*origin[1:])
  w.state['mobs'][actors[1]]['physical_position']=(origin[0]+751,*origin[1:])
  self.assertFalse(e.controlled(e.actor))
  self.cast(f,w,e,18110001,flow=2)
  self.assertTrue(e.controlled(actors[0]))
  self.assertFalse(e.controlled(actors[1]))
  self.assertFalse(sequence.allows_recast(e,e.scope,18110001))
 def test_outside_array_does_not_counter_or_clear_existing_suppression(self):
  f,w,e,actors,origin=self.ready()
  f.f.terrain.pos=(origin[0]+401,*origin[1:])
  for node in w.state['mobs'].values():node['physical_position']=(origin[0]+501,*origin[1:])
  self.cast(f,w,e,18110001,flow=2)
  self.assertFalse(any(e.controlled(a)for a in actors))
  self.assertTrue(e.controlled(e.actor))
 def test_failed_store_preserves_self_suppression_and_grants_no_target_controls(self):
  f,w,e,actors,origin=self.ready();before=copy.deepcopy((e.state,w.state,w.cooldowns,w.store.state))
  disk=w.store.path.read_bytes();self.assertIsNone(w.preflight(0x172,public.request(18110001,2,0)))
  with patch.object(w.store,'_commit',side_effect=OSError('isolated array counter Store failure')):
   w.accepted(e.handle_entry(18110001,2,0,0)or[])
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.state,w.cooldowns,w.store.state),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.assertTrue(e.controlled(e.actor));self.assertFalse(any(e.controlled(a)for a in actors))


if __name__=='__main__':unittest.main()
