"""Actual paid guard/NPC quote with isolated original ground continuations.

These helper tests deliberately model only the existing _attack RNG rewind;
the separate production suite verifies runtime hookup without mocked hooks.
"""
import copy,unittest,math
from unittest.mock import patch
from static.skill_semantics import test_career_counter_owner as fixture
from native_dungeon_packets import _cast_layout
import native_career_counter_motion as motion

class CounterMotionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.CounterOwnerTests.setUpClass();cls.profiles=fixture.CounterOwnerTests.profiles
 guard=fixture.CounterOwnerTests.guard;proposal=fixture.CounterOwnerTests.proposal
 def ready(self):
  original=fixture.quote_npc_attack;snapshot={}
  def capture(*args,**kwargs):
   snapshot['rng']=kwargs['rng'].getstate();return original(*args,**kwargs)
  with patch.object(fixture,'quote_npc_attack',side_effect=capture):f,e,d,q,c,b,p=self.proposal(0,armor=True)
  f.r._career_counter_rng_before=snapshot['rng'];post=f.r.rng.getstate()
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers))
  with self.assertRaises(motion.AwaitCounterGround)as ctx:motion.prepare(p)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),post)
  j=ctx.exception.marker;self.assertIs(getattr(e,motion.ATTR),j)
  f.r.rng.setstate(snapshot['rng']) # Exact existing outer _attack pre-Store unwind.
  return f,e,p,j,post,before
 def answer(self,f,j):f.f.terrain.results[j.ticket]=dict(scene=j.guard.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j.points])
 def test_ground_reads_never_move_before_store_then_original_counter_packet_has_single31(self):
  f,e,p,j,post,before=self.ready();self.assertFalse(motion.incoming_ready(f.r,e));self.answer(f,j);self.assertTrue(motion.incoming_ready(f.r,e))
  f.r.rng.setstate(post);result=motion.prepare(p)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),post)
  self.assertEqual(result.quotes,p.quotes);self.assertEqual(result.powers,p.powers)
  self.assertEqual(_cast_layout(result.packets[0])[3].count(31),1)
  self.assertIn(37,_cast_layout(result.packets[0])[3]);self.assertNotIn(motion.FEATURE,[a.get('feature')for a in result.actions])
  self.assertFalse(result.state['status']['career_counter_motion_issued']['arrival_verified'])
  self.assertEqual(abs(j.points[-1]['x']-j.points[0]['x']),300)
  self.assertEqual(result.store.travel['instance']['location'],p.store.travel['instance']['location'])
 def test_guard_expiry_never_extends_admitted_half_second_counter_or_old_rng(self):
  f,e,p,j,post,before=self.ready();f.clock.advance(.81);self.assertTrue(motion.incoming_ready(f.r,e));self.assertIsNone(getattr(e,motion.ATTR))
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),j.rng)
 def test_real_lifetime_hp_and_pose_changes_discard_read_job_without_install(self):
  for change in('generation','hp','pose','profile'):
   f,e,p,j,post,before=self.ready()
   if change=='generation':e.generation+=1
   elif change=='hp':f.r.boss['hp']=(f.r.boss['hp'][0]-1,f.r.boss['hp'][1])
   elif change=='pose':x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+100,y,z,l)
   else:e.profile=copy.deepcopy(e.profile);e.profile['deco_ids']=[1]
   self.assertTrue(motion.incoming_ready(f.r,e));self.assertIsNone(getattr(e,motion.ATTR));self.assertNotIn('career_counter_motion_issued',e.state['status'])
 def test_nonmatching_ground_height_or_scene_cannot_encode_move(self):
  for wrong in('scene','step','key'):
   f,e,p,j,post,before=self.ready();self.answer(f,j);answer=f.f.terrain.results[j.ticket]
   if wrong=='scene':answer['scene']='b'*32
   elif wrong=='step':answer['points'][2]['physical_z']+=1000
   else:answer['points'][2]['key']='forged'
   self.assertTrue(motion.incoming_ready(f.r,e));f.r.rng.setstate(post)
   result=motion.prepare(p);self.assertNotIn(31,_cast_layout(result.packets[0])[3])
   self.assertEqual(result.quotes,p.quotes);self.assertTrue(any(a['kind']=='owned_counter_retreat_unexecuted'for a in result.applied))
   self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)
 def test_changed_pending_direction_cannot_use_an_old_ground_ticket(self):
  f,e,p,j,post,before=self.ready();j.points[3]['x']+=1000
  self.assertTrue(motion.incoming_ready(f.r,e));self.assertIsNone(getattr(e,motion.ATTR));self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)

if __name__=='__main__':unittest.main(verbosity=2)
