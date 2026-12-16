"""Paid Shangshan->actual Dungeon._attack->ground->same original Store."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_counter_production as fixture
from native_dungeon_packets import _cast_layout
import native_career_counter_motion as motion

class CounterMotionProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.CounterProductionTests.setUpClass();cls.profiles=fixture.CounterProductionTests.profiles
 guard=fixture.CounterProductionTests.guard
 def pending(self,*,hp=None,boss_id=1,roll_delay=None):
  f,e,root=self.guard(0,armor=True,hp=hp,boss_id=boss_id,roll_delay=roll_delay);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate();flow=f.r.flow
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:self.assertEqual(f.r._attack(f.f.terrain.point),[]);self.assertEqual(saves.call_count,0)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng);self.assertEqual(f.r.flow,flow)
  j=getattr(e,motion.ATTR);self.assertIsNotNone(j);self.assertFalse(hasattr(f.r,'_career_counter_rng_before'))
  return f,e,j,before,rng,flow
 def answer(self,f,j):f.f.terrain.results[j.ticket]=dict(scene=j.guard.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j.points])
 def test_true_original_npc_slot_waits_then_commits_retaliation_300cm_retreat_once(self):
  f,e,j,before,rng,flow=self.pending();self.answer(f,j)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.r.flow,flow+1);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0]);self.assertEqual(f.store.state.powers[0],before[1].powers[0])
  moves=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and 31 in _cast_layout(p)[3]]
  self.assertEqual(len(moves),1);self.assertIn(37,_cast_layout(moves[0])[3])
  self.assertIsNone(getattr(e,motion.ATTR));self.assertFalse(e.state['status']['career_counter_motion_issued']['arrival_verified'])
  self.assertEqual(f.store.state.travel['instance']['location'],before[1].travel['instance']['location'])
 def test_original_npc_jingangsui_uses_owned_live_armor_and_expires_at_its_deadline(self):
  losses={}
  for armor_source in ('alias','lease','expired'):
   with self.subTest(armor_source=armor_source):
    f,e,root=self.guard(0);boss=f.r.boss;before=boss['hp'][0]
    if armor_source=='alias':boss['superarmor']=True
    else:boss['super_armor_until']=f.clock()+(.1 if armor_source=='expired' else 2)
    if armor_source=='expired':f.clock.advance(.1)
    hp=f.store.state.powers[0];flow=f.r.flow
    out=f.r._attack(f.f.terrain.point)
    if armor_source=='expired':
     self.assertLess(boss['hp'][0],before)
     self.assertIsNone(getattr(e,motion.ATTR,None))
     self.assertTrue(e._buff(e.state,boss['actor'],1001,f.clock()))
     self.assertFalse(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))
    else:
     self.assertEqual(out,[]);self.assertEqual(boss['hp'][0],before)
     self.assertEqual((f.store.state.powers[0],f.r.flow),(hp,flow))
     j=getattr(e,motion.ATTR);self.answer(f,j)
     f.clock.advance(.12)
     out=f.r._attack(f.f.terrain.point)
     self.assertTrue(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))
     self.assertLess(boss['hp'][0],before)
     for buff in (1001,1005,1049,1006):self.assertFalse(e._buff(e.state,boss['actor'],buff,f.clock()))
     self.assertEqual((f.store.state.powers[0],f.r.flow),(hp,flow+1))
    self.assertEqual(f.store.state.powers[0],hp)
    losses[armor_source]=before-boss['hp'][0]
  self.assertEqual(losses['alias'],losses['lease'])
  self.assertLessEqual(abs(losses['lease']-2*losses['expired']),1)

 def test_original_npc_armor_expiring_before_ground_requotes_without_retreat(self):
  f,e,root=self.guard(0);boss=f.r.boss;boss['super_armor_until']=f.clock()+.1
  before=boss['hp'][0];flow=f.r.flow
  self.assertEqual(f.r._attack(f.f.terrain.point),[])
  j=getattr(e,motion.ATTR);self.assertIsNotNone(j)
  f.clock.advance(.1)
  out=f.r._attack(f.f.terrain.point)
  self.assertLess(boss['hp'][0],before);self.assertEqual(f.r.flow,flow+1)
  self.assertIsNone(getattr(e,motion.ATTR))
  self.assertTrue(e._buff(e.state,boss['actor'],1005,f.clock()))
  self.answer(f,j)
  self.assertFalse(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))

 def test_real_io_failure_retains_ground_and_original_rng_for_same_event_retry(self):
  f,e,j,before,rng,flow=self.pending();self.answer(f,j)
  with patch.object(f.store,'_commit',side_effect=OSError('actual counter retreat Store IO')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng);self.assertEqual(f.r.flow,flow)
  self.assertIs(getattr(e,motion.ATTR),j)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertTrue(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f));self.assertEqual(f.r.flow,flow+1)
 def test_expired_guard_requotes_original_attack_without_retreat_or_old_protection(self):
  f,e,j,before,rng,flow=self.pending();self.answer(f,j);f.clock.advance(.81)
  out=f.r._attack(f.f.terrain.point);self.assertLess(f.store.state.powers[0][0],before[1].powers[0][0])
  self.assertEqual(f.r.boss['hp'],before[2]['hp']);self.assertIsNone(getattr(e,motion.ATTR))
  self.assertFalse(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))
 def test_paid_roll_requotes_pending_backstep_for_the_same_guard_and_attack(self):
  f,e,old,before,rng,flow=self.pending(roll_delay=1.01);self.answer(f,old)
  f.route(18101001,851)
  self.assertEqual(e.last_result['reason'],'门派招式尚在公共调息')
  self.assertIs(getattr(e,motion.ATTR),old)
  f.route(1107002,852)
  self.assertTrue(e.last_result['accepted'],e.last_result)

  self.assertEqual(f.r._attack(f.f.terrain.point),[])
  fresh=getattr(e,motion.ATTR)
  self.assertNotEqual(fresh.ticket,old.ticket)
  self.assertIs(fresh.guard.cast,old.guard.cast)
  self.assertEqual((fresh.incoming_flow,fresh.deadline),(old.incoming_flow,old.deadline))
  self.assertEqual((f.r.boss['hp'],f.r.flow),(before[2]['hp'],flow))
  self.assertEqual(f.r._attack(f.f.terrain.point),[])

  self.answer(f,fresh);out=f.r._attack(f.f.terrain.point)
  self.assertIsNone(getattr(e,motion.ATTR))
  self.assertEqual(f.r.flow,flow+1)
  self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
  self.assertEqual(f.store.state.powers[0],before[1].powers[0])
  self.assertEqual(sum(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f),1)
 def test_actual_normal_cast_is_rejected_during_guard_then_retires_old_backstep_after_expiry(self):
  f,e,old,before,rng,flow=self.pending();self.answer(f,old)
  generation=e.generation;f.route(18101001,853)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'门派招式尚在公共调息')
  self.assertEqual(e.generation,generation);self.assertIs(getattr(e,motion.ATTR),old)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  f.clock.advance(max(old.guard.lease['until'],f.r.c.fashion_summons.cooldowns[(e.actor,0)])-f.clock()+.001)
  f.route(18101001,854);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertGreater(e.generation,generation);self.assertEqual(f.r.boss['hp'],before[2]['hp'])
  hp=f.store.state.powers[0];out=f.r._attack(f.f.terrain.point)
  self.assertIsNone(getattr(e,motion.ATTR));self.assertEqual(f.r.boss['hp'],before[2]['hp'])
  self.assertLess(f.store.state.powers[0][0],hp[0]);self.assertEqual(f.r.flow,flow+1)
  self.assertFalse(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))
  self.assertNotIn('career_counter_motion_issued',e.state['status'])
 def test_original_stage_transition_rewind_keeps_ground_ticket_and_fresh_original_slot(self):
  f,e,j,before,rng,flow=self.pending(hp=300000,boss_id=4);self.assertEqual(before[2]['phase'],0);self.assertEqual(j.quoted_phase,1)
  self.answer(f,j);out=f.r._attack(f.f.terrain.point);self.assertIsNone(getattr(e,motion.ATTR));self.assertEqual(f.r.boss['phase'],1)
  self.assertTrue(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f))
 def test_ground_denial_preserves_actual_block_counter_damage_without_teleport_or_disconnect(self):
  f,e,j,before,rng,flow=self.pending();self.answer(f,j);f.f.terrain.results[j.ticket]['points'][2]['physical_z']+=1000
  out=f.r._attack(f.f.terrain.point);self.assertEqual(f.store.state.powers[0],before[1].powers[0]);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
  self.assertFalse(any(31 in _cast_layout(p)[3]for p in out if int.from_bytes(p[4:8],'big')==0x15f));self.assertNotIn('career_counter_motion_issued',e.state['status'])

if __name__=='__main__':unittest.main(verbosity=2)
