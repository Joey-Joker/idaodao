"""实际公网喷酒与怒扫：范围伤害逐目标隔离，死亡复生不继承敌醉。"""
import copy,unittest
from unittest.mock import patch
import native_career_phase_bridge as phase
from static.combat import test_entry_world as world_fixture
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_entry_world import snapshot
import native_gaibang_jianghu as spray
import native_career_periodic_owner as periodic
import native_career_tick_owner as tick


class DrunkWorldTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):world_fixture.WorldEntryTests.setUpClass();cls.profile=load_profiles(130)[3]
 def ready(self,*groups):
  f=world_fixture.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
  w=f.w;e=f.skills.entry_skills;f.c.npcs.scene='a'*32;f.f.spawn()
  p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[13108300,*groups];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  f.skills.update_profile(p);f.c.profile=f.skills.profile
  f.effect.powers.update({0:(p['fight'][0],p['fight'][0]),9:(100,100),10:(100,100)})
  w.store.state.powers[0]=f.effect.powers[0];w.store._commit(w.store.state)
  f.skills.movement.position=w._sample()['position'];f.skills.movement.sampled=True
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes']['nMAX_HP']=700000
  for flow in(1,2):
   f.route(13112001,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
   while e.pending:self.pump(f)
  return f,w,e
 def pump(self,f):
  e=f.skills.entry_skills
  if e.pending:f.f.clock.now=max(f.f.clock(),e.pending['next_at'])+.00001
  return f.w.accepted(f.skills.poll_replies())
 def facts(self,w,e,actor):
  context=snapshot(w,dict(spell=13108001,flow=990,target=0))
  context.update(root=13108001,target=actor)
  return spray.facts(w,e,context)
 def first_hit(self,f):
  f.route(13108001,3);self.assertTrue(f.skills.entry_skills.last_result['accepted'])
  for _ in range(8):
   self.pump(f)
   if any(k=='world_mob_hit'and v['spell']==13108001 for k,v in f.events):return
  self.fail('actual public Nusao hit not reached')
 def test_pojun_counts_each_landed_target_and_leaves_drunk_target_free_of_burn(self):
  f,w,e=self.ready();target=f.f.target();other=next(a for a in w.visible if a!=target)
  self.assertTrue(self.facts(w,e,target)['target_drunk']);self.assertFalse(self.facts(w,e,other)['target_drunk'])
  before={a:w.state['mobs'][a]['hp'][0] for a in (target,other)}
  rows=[];original=phase.quote_player
  def capture(p,*args,**kwargs):
   q=original(p,*args,**kwargs);rows.append((q['target'],p.math.damage_factor,q['damage']));return q
  with patch.object(phase,'quote_player',side_effect=capture):self.first_hit(f)
  self.assertEqual({a for a,_,_ in rows},{target,other})
  for actor,factor,damage in rows:
   self.assertAlmostEqual(factor,1.1)
   self.assertGreater(damage,0);self.assertEqual(before[actor]-w.state['mobs'][actor]['hp'][0],damage)
  self.assertFalse(e.state['status'].get(periodic.KEY))
  self.assertFalse(any(row['source']==13108001 for row in e.state['status']['career_effect_leases'].values()
                       if row.get('target') in (target,other)))
 def test_actual_death_and_respawn_do_not_inherit_unexpired_spray(self):
  f,w,e=self.ready(13112300);target=f.f.target();mob=w.state['mobs'][target];point=mob['point_id']
  lease=e.state['status']['career_effect_leases'][f'{target}:13112001:{spray.DRUNK_FEATURE}']
  w.points={**w.points,point:dict(w.points[point],respawn_seconds=1)}
  mob['hp']=w.entries[point]['hp']=(1,700000)
  self.first_hit(f);e.cancel('test_stop_after_actual_death')
  self.assertFalse(w.entries[point]['alive']);self.assertEqual(w.state['mobs'][target]['hp'][0],0)
  with self.assertRaisesRegex(ValueError,'current living hostile'):self.facts(w,e,target)
  f.f.clock.now=w.entries[point]['respawn_at'];self.assertLess(f.f.clock(),lease['until'])
  w.poll_replies();replacement=w.entries[point]['actor']
  self.assertNotEqual(replacement,target);self.assertEqual(w.entries[point]['generation'],2)
  self.assertFalse(self.facts(w,e,replacement)['target_drunk'])
  hp=w.state['mobs'][replacement]['hp'];prepared=tick.prepare(e)
  if prepared:
   self.assertFalse(prepared.action.quotes);tick.commit(prepared)
  self.assertEqual(w.state['mobs'][replacement]['hp'],hp)


if __name__=='__main__':unittest.main(verbosity=2)
