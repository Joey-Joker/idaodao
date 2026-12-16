"""绝命伞真实 Entry 饮血、精英终结和武曲；仅临时 Store。"""
import copy
import random
import unittest
from unittest.mock import patch

from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
from native_skill_cooldowns import binding
import native_career_phase_bridge as phase_bridge
import native_tianxiang_mechanics as tx


class FixedRolls(random.Random):
 def __init__(self,value):super().__init__(0);self.value=value
 def random(self):return self.value
 def __reduce__(self):return type(self),(self.value,)


class BloodEntryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,*,hp=200000,maximum=1000000,wuqu=False,elite=False,miss=False,immune=False):
  p=dict(copy.deepcopy(self.profiles[7]),_description_semantics_enabled=True)
  if wuqu:p.update(_knack_deco_groups=[12104201],deco_ids=expand_groups([12104201]))
  if miss:p['fight'][37]=0;p['level']=1
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,layer=f.f.terrain.point
  node=f.r.boss
  node.update(physical=(x+100,y,z,layer),wire=(x+100,y,10,layer),hp=(hp,maximum),control_immune=immune)
  node['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'if elite else'ET_NORMAL'
  draft=copy.deepcopy(f.store.state)
  draft.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
  maximum_hp=draft.powers[0][1];draft.powers[0]=(maximum_hp//4,maximum_hp)
  f.store._commit(draft);f.effect.powers.update(draft.powers);f.effect.powers[9]=(10,100)
  f.r.rng=FixedRolls(.999999 if miss else .5)
  return f,e
 def phase(self,f,flow=9820):
  f.route(tx.BLOOD,flow);e=f.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(100):
   packets=f.skills.poll_replies()
   if packets:return packets
   f.clock.advance(.05)
  self.fail('绝命伞真实Entry没有伤害阶段')
 def accepted(self,f,packets):
  quotes=[];original=phase_bridge.resolved_hit
  def capture(phase,primary,**kw):
   if phase.controller.profile['id']==7 and phase.issued['root']==tx.BLOOD:
    quotes.append(dict(primary=copy.deepcopy(primary),facts=copy.deepcopy(phase.facts)))
   return original(phase,primary,**kw)
  with patch.object(phase_bridge,'resolved_hit',side_effect=capture):f.r.accepted(packets)
  return quotes
 def state(self,f,e):
  return copy.deepcopy((f.store.state,e.state,e.serial,e.generation,f.effect.powers,f.r.cooldowns,f.r.boss,f.r.rng.getstate()))
 def test_execute_threshold_at_twenty_percent_doubles_original_damage_and_forces_critical(self):
  samples=[]
  for hp in(200001,200000,199999):
   f,e=self.ready(hp=hp);quotes=self.accepted(f,self.phase(f))
   self.assertEqual(len(quotes),1);plan=quotes[0]['primary'];self.assertGreater(plan['damage'],0)
   self.assertEqual(f.r.boss['hp'][0],hp-plan['damage'])
   self.assertEqual(f.store.state.travel['instance']['hp'][str(f.r.boss['actor'])],list(f.r.boss['hp']))
   samples.append(plan);self.doCleanups()
  high,boundary,low=samples
  self.assertFalse(high['career_drinking']['base_threshold_selected'])
  for plan in(boundary,low):
   self.assertTrue(plan['career_drinking']['base_threshold_selected'])
   self.assertTrue(all(h['critical']and h['crit_chance']==1 for h in plan['hits']))
   self.assertAlmostEqual(plan['hits'][0]['raw_damage'],high['hits'][0]['raw_damage']*2)
  self.assertEqual(boundary['damage'],low['damage'])
 def test_elite_finisher_restores_local_thirty_percent_hp_and_xiang_and_resets_cooldown(self):
  for elite in(False,True):
   for maximum in(1,1000000):
    with self.subTest(elite=elite,target_maximum=maximum):
     f,e=self.ready(hp=1,maximum=maximum,elite=elite);raw=self.phase(f)
     before=copy.deepcopy(f.effect.powers);cd=binding(tx.BLOOD)['cd_id']
     self.assertGreater(f.r.cooldowns[cd],f.clock());quotes=self.accepted(f,raw)
     self.assertEqual(len(quotes),1);self.assertTrue(quotes[0]['primary']['killed'])
     self.assertIs(quotes[0]['facts']['target_is_elite'],elite)
     self.assertEqual(f.effect.powers[0],(before[0][0]+before[0][1]*30//100,before[0][1])if elite else before[0])
     self.assertEqual(f.effect.powers[9],(40,100)if elite else(10,100))
     if elite:self.assertLessEqual(f.r.cooldowns.get(cd,0),f.clock())
     else:self.assertGreater(f.r.cooldowns[cd],f.clock())
     self.assertEqual(f.store.state.powers[0],f.effect.powers[0]);self.doCleanups()
 def test_wuqu_npc_hit_never_launches_without_an_actual_player_hit(self):
  for wuqu,miss,immune in((False,False,False),(True,False,False),(True,True,False),(True,False,True)):
   with self.subTest(wuqu=wuqu,miss=miss,immune=immune):
    f,e=self.ready(wuqu=wuqu,miss=miss,immune=immune);quotes=self.accepted(f,self.phase(f))
    self.assertTrue(quotes);self.assertTrue(all((q['primary']['damage']>0)is not miss for q in quotes))
    control=e.state['status'].get('career_controls',{}).get(str(f.r.boss['actor']))
    self.assertIsNone(control)
    self.assertFalse(e.controlled(f.r.boss['actor']))
    self.assertLessEqual(f.r.boss.get('career_control_until',0),f.clock())
    self.doCleanups()
 def test_failed_store_retries_elite_rewards_once_without_npc_wuqu_then_replay_does_not_commit(self):
  for elite in(False,True):
   with self.subTest(elite=elite):
    f,e=self.ready(hp=1 if elite else 200000,elite=elite,wuqu=True);raw=self.phase(f)
    before=self.state(f,e);disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('绝命伞奖励同批Store'))as save:
     failed=self.accepted(f,raw);self.assertGreater(save.call_count,0)
    self.assertEqual(self.state(f,e),before);self.assertEqual(f.store.path.read_bytes(),disk)
    f.clock.advance(.251);retry=f.skills.poll_replies();self.assertTrue(all(p in retry for p in raw))
    with patch.object(f.store,'_commit',wraps=f.store._commit)as save:quotes=self.accepted(f,retry)
    self.assertEqual(save.call_count,1);self.assertEqual(len(quotes),len(failed))
    for actual,previous in zip(quotes,failed):
     for key in('expected_hp','new_hp','damage','killed','hits','career_drinking'):
      self.assertEqual(actual['primary'][key],previous['primary'][key])
    self.assertEqual(f.effect.powers[9],(40,100)if elite else(10,100))
    self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
    self.assertFalse(e.controlled(f.r.boss['actor']))
    after=self.state(f,e);disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=AssertionError('replay must not save')):
     self.assertEqual(self.accepted(f,raw),[])
    self.assertEqual(self.state(f,e),after);self.assertEqual(f.store.path.read_bytes(),disk)


if __name__=='__main__':unittest.main(verbosity=2)
