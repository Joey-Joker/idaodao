"""Preserve retained first-stage packet paths without native/process access."""
import math,sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from native_basic_attack_motion import prepare,committed,KNOWN
from native_movement_state import MovementState
from native_skill_motion import apply_rush_path
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import _cast_layout,append_damage_feedback
from emulate_empty_actor import CPU

ACTOR=281475032260659
class BasicMotionTests(unittest.TestCase):
 def fixture(self,career=5,root=17100001,skill=17100101,direction=math.pi/3):
  scope=(ACTOR,10001,'a'*32,0);native=dict(position=[10000,20000,500,0],physical_position=[10000.,20000.,1000.])
  phase=dict(root=root,skill=skill,kind='default',flow=11,generation=7,ordinal=1,valid=True)
  packet=build_cast_visual_probe(skill,ACTOR,11,routine=0x101,caster_direction=direction)
  e=NS(actor=ACTOR,generation=7,scope=scope,handles=lambda sid:sid==root,authorize=lambda raw:phase if raw==packet else None)
  movement=MovementState(ACTOR,(10000,20000,500,0));movement.sampled=True
  host=NS(c=NS(profile={'id':career},active=[NS(entry_skills=e)],scene_ready=True,npcs=NS(scene=scope[2]),movement=movement),
   mall=NS(actor=ACTOR),store=NS(state=NS(powers={0:(10,10)},travel={'pending':None,'instance':None})),
   casts={(root,11):{'request':{'caster_direction':direction}}},terrain=NS(player_sample=lambda *args:native))
  return host,packet,phase,dict(scope=scope,position=(10000.,20000.,1000.,0)),native
 def test_known_first_paths_match_previous_signed_packet_semantics(self):
  for career,root,skill in ((5,17100001,17100101),(0,18101001,18101101),(1,16105001,16105101)):
   with self.subTest(root=root):
    h,p,phase,c,_=self.fixture(career,root,skill);before=h.c.movement.position
    job=prepare(h,p,phase,c);self.assertIsNotNone(job);self.assertEqual(h.c.movement.position,before)
    old_skill=root if career==1 else skill
    old=build_cast_visual_probe(old_skill,ACTOR,11,routine=0x101,caster_direction=math.pi/3)
    clone=MovementState(ACTOR,before);clone.sampled=True
    expected,_=apply_rush_path([old],root,math.pi/3,clone,profile=h.c.profile)
    self.assertEqual(job['packet'][:12],expected[0][:12]);self.assertEqual(job['packet'][16:],expected[0][16:])
    self.assertEqual(int.from_bytes(job['packet'][12:16],'big'),skill)
    self.assertFalse(committed(h,job));phase['done']=True;self.assertTrue(committed(h,job))
    self.assertEqual(h.c.movement.position,clone.position)
 def test_unknown_child_and_start_ack_never_inherit_first_distance(self):
  h,p,phase,c,_=self.fixture();phase['skill']=17100401
  self.assertIsNone(prepare(h,p,phase,c));phase['skill']=17100999
  self.assertIsNone(prepare(h,p,phase,c));phase['skill']=17100101;phase['kind']='root'
  self.assertIsNone(prepare(h,p,phase,c))
 def test_unowned_dead_loading_or_source_drift_cannot_issue_path(self):
  for changed in('unowned','dead','loading','drift'):
   with self.subTest(changed=changed):
    h,p,phase,c,n=self.fixture()
    if changed=='unowned':h.c.active[0].entry_skills.authorize=lambda raw:None
    if changed=='dead':h.store.state.powers[0]=(0,10)
    if changed=='loading':h.c.scene_ready=False
    if changed=='drift':n['physical_position'][0]+=41
    with self.assertRaises(ValueError):prepare(h,p,phase,c)
 def test_prediction_commit_never_overwrites_new_native_move_or_controller(self):
  h,p,phase,c,_=self.fixture();job=prepare(h,p,phase,c);phase['done']=True
  h.c.movement.position=(10001,20000,500,0);self.assertFalse(committed(h,job))
  self.assertEqual(h.c.movement.position,(10001,20000,500,0))
  h.c.movement.position=job['previous_prediction'];h.c.active[0].entry_skills.generation+=1
  self.assertFalse(committed(h,job))
 def test_changed_behavior_suppresses_stale_added_motion_without_claiming_zero(self):
  h,p,phase,c,_=self.fixture()
  with patch('native_knack_effects.base_motion_overridden',return_value=True):self.assertIsNone(prepare(h,p,phase,c))
 def test_real_original_decoder_accepts_child_movement_and_damage_together(self):
  h,p,phase,c,_=self.fixture();job=prepare(h,p,phase,c)
  result=append_damage_feedback(job['packet'],[(562949953421313,48,699952,0)])
  targets,_,_,tags=_cast_layout(result);self.assertEqual(targets,[562949953421313]);self.assertIn(31,tags);self.assertIn(37,tags)
  cpu=CPU(result[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(result)-12))

if __name__=='__main__':unittest.main()
