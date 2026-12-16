"""Captured original351 source,real paid34/native ground/one Store."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_combat_production as fixture
from native_xueyi_dash_source import source,project_plan,facts,WORDS,MARKER
from native_dungeon_packets import _cast_layout
from native_entry_motion import jobs,poll

class XueyiDashSourceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.SisterCombatProductionTests.setUpClass();cls.profiles=fixture.SisterCombatProductionTests.profiles
 ready=fixture.SisterCombatProductionTests.ready;route=fixture.SisterCombatProductionTests.route;summon=fixture.SisterCombatProductionTests.summon;source_case=fixture.SisterCombatProductionTests.source
 def actual(self,wuqu=False):
  if wuqu:
   self.profiles=copy.deepcopy(type(self).profiles);self.profiles[11]['_knack_deco_groups']=[11241039]
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p=self.profiles[11];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([11241039])));self.profiles[11]=enhance_profile(p)
  f,e,r,raw=self.source_case(root=11141034);self.assertIn(MARKER,e.pending['plan']['stages'][0]['row'])
  return f,e,r,raw
 def test_prefix_original_positive351_is_not_invented_child_or_c2s_permission(self):
  row=source();self.assertEqual(row['id'],111410351);self.assertEqual(tuple(row['words'][24:29]),WORDS)
  f,e,r,raw=self.actual();plan=e.pending['plan'];before=copy.deepcopy(e.rows);out=project_plan(e,plan,{})
  self.assertEqual(out['stages'][0]['skill'],11141034);self.assertEqual(out['stages'][0]['row']['id'],11141034)
  self.assertEqual(e.rows,before);self.assertNotIn(111410351,e.profile['skills']);self.assertNotIn(111410351,e.rows)
  self.assertFalse(out['stages'][0]['row'][MARKER]['original_callback_restored']);self.assertFalse(out['stages'][0]['row'][MARKER]['hidden_skill_learned'])
 def finish(self,f,e,r,raw,*,fail=False):
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));out=f.r.accepted([raw]);self.assertFalse(out)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)
  j=next(iter(jobs(f.r).values()));f.f.terrain.results[j['ticket']]=dict(scene=j['scope'][2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j['points']])
  if fail:
   with patch.object(f.store,'_commit',side_effect=OSError('actual dash phase IO')):poll(f.r)
   self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);f.clock.advance(.6)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=poll(f.r);self.assertEqual(saves.call_count,1)
  return out
 def test_actual_original_grounded_dash_now_deals_source351_damage_once(self):
  f,e,r,raw=self.actual();old=f.r.boss['hp'];out=self.finish(f,e,r,raw)
  damage=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and 37 in _cast_layout(p)[3]]
  self.assertEqual(len(damage),1,[(k,v.get('reason'))for k,v in f.events[-4:]]);self.assertIn(31,_cast_layout(damage[0])[3]);self.assertLess(f.r.boss['hp'][0],old[0])
  after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
 def test_actual_dash_io_retry_preserves_original_raw_and_resources(self):
  f,e,r,raw=self.actual();out=self.finish(f,e,r,raw,fail=True)
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f and 37 in _cast_layout(p)[3]for p in out));self.assertTrue(e.authorize(raw)['done'])
 def test_selected_wuqu_uses_verified351_source_dingli_bonus_once(self):
  f,e,r,raw=self.actual();old=f.r.boss['dingli'][0];self.finish(f,e,r,raw);loss=old-f.r.boss['dingli'][0]
  f,e,r,raw=self.actual(wuqu=True);old=f.r.boss['dingli'][0];self.finish(f,e,r,raw);bonus=old-f.r.boss['dingli'][0]
  self.assertGreater(loss,0);self.assertEqual(bonus,int(__import__('math').ceil(loss*1.5)))

if __name__=='__main__':unittest.main(verbosity=2)
