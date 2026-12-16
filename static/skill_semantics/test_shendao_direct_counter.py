"""Current Qisha paid root->actual DEFAULT/selection/original damage/Store."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_counter_production as fixture
from native_dungeon_packets import _cast_layout
import native_career_described_motion as described

class ShendaoDirectCounterTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.CounterProductionTests.setUpClass();cls.profiles=fixture.CounterProductionTests.profiles
 guard=fixture.CounterProductionTests.guard
 def ready(self,*,qisha=True):
  f,e,root=self.guard(8,knack=19103020 if qisha else None)
  ps=f.skills.poll_replies();raw=next(v for v in ps if int.from_bytes(v[4:8],'big')==0x15f and(e.authorize(v)or{}).get('kind')=='default')
  return f,e,raw
 def test_true_qisha_direct_counter_hits_once_grants20_and_never_opens_parry(self):
  f,e,raw=self.ready();before=copy.deepcopy(e.profile);hp=f.r.boss['hp'];row=e.pending['plan']['stages'][0]['row']
  self.assertEqual(row['selection']['distanceMax'],500);self.assertEqual(e.row(19191001)['selection']['distanceMax'],0)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  self.assertLess(f.r.boss['hp'][0],hp[0]);self.assertEqual(f.effect.powers[9][0],20);self.assertEqual(e.profile,before)
  self.assertNotIn('parry',e.state['career_semantics']['8']['statuses']);self.assertTrue(e.authorize(raw)['done'])
  self.assertTrue(any(37 in _cast_layout(v)[3]for v in out if int.from_bytes(v[4:8],'big')==0x15f))
  after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
  player=f.store.state.powers[0][0];f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertLess(f.store.state.powers[0][0],player);self.assertEqual(f.effect.powers[9][0],20) # Qisha cannot dismantle.
 def test_original_normal_parry_never_receives_qisha_damage_or_500cm_marker(self):
  f,e,raw=self.ready(qisha=False);hp=f.r.boss['hp'];self.assertNotIn(described.DIRECT_MARKER,e.pending['plan']['stages'][0]['row'])
  f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9][0],0)
  self.assertIn('parry',e.state['career_semantics']['8']['statuses'])
 def test_real_phase_io_replays_original_raw_without_double_damage_or20(self):
  from native_career_phase_guard import poll
  f,e,raw=self.ready();before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('direct counter phase IO')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertFalse(e.authorize(raw).get('done'));f.clock.advance(.26);self.assertEqual(poll(e),[raw])
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0]);self.assertEqual(f.effect.powers[9][0],20)
 def test_no_selected_target_and_outside_local_counter_bound_are_true_whiffs(self):
  for empty in(False,True):
   f,e,raw=self.ready()
   if empty:
    # A new actual Qisha request in a new isolated original role,with an
    # explicit native target union that has selected_target_id0.
    f.close();p=copy.deepcopy(e.profile);f=fixture.audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(0,100)
    request=fixture.audit.fixture.request(19191001,855,0);self.assertIsNone(f.r.preflight(0x172,request));f.r.accepted(f.skills.handle_request(0x172,request)or[])
    raw=next(v for v in f.skills.poll_replies()if int.from_bytes(v[4:8],'big')==0x15f and(e.authorize(v)or{}).get('kind')=='default')
   else:
    x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+600,y,z,l)
   hp=f.r.boss['hp'];f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9][0],0)
 def test_cleared_original_cast_cannot_reuse_the_selection_or_damage_permission(self):
  f,e,raw=self.ready();f.r.casts.clear();before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers))
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r.accepted([raw]);self.assertEqual(saves.call_count,0)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)

if __name__=='__main__':unittest.main(verbosity=2)
