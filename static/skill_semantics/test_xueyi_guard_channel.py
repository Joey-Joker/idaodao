"""Actual sister socket/Store fixture and genuine current guard DEFAULTs."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_sister_production import ProductionTests
from native_career_mechanic_state import NAMESPACE
import native_xueyi_guard_channel as guard

class GuardChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):ProductionTests.setUpClass()
 def ready(self,summoned=True,group=None):
  fixture=ProductionTests();self.addCleanup(fixture.doCleanups)
  old=ProductionTests.profiles[11]
  if group:
   from native_knack_effects import expand_groups
   profile=copy.deepcopy(old);profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group]);ProductionTests.profiles[11]=profile
  try:f,e,r,tx,rx=fixture.summon()if summoned else fixture.ready()
  finally:ProductionTests.profiles[11]=old
  f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100);f.clock.advance(1 if summoned else .26)
  return f,e,r
 def route(self,f,e,flow=1201):
  f.route(guard.ROOT,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
 def step(self,f,seconds=0):f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def hits(self,f):return [v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==guard.ROOT]
 def test_original_prefix_and_physical_guard_binding_do_not_grant_unproved_counter33(self):
  s=guard.sources();self.assertEqual(s['rows'][guard.ROOT]['words'][24:29],[0]*5)
  self.assertEqual(s['rows'][guard.ROOT+1]['words'][24:29],[14,10,1056964608,1069547520,0])
  self.assertEqual(s['physical']['level_group_ids'],[str(guard.ROOT)]);self.assertEqual(s['gcd']['lengths'],[2000.0])
 def test_real_six_half_second_positive_guard_phases_restore_light_and_shadow_once_each(self):
  f,e,r=self.ready();profile=copy.deepcopy(e.profile);self.route(f,e)
  self.assertEqual(len(e.pending['plan']['stages']),6);source=e.pending['plan']['stages'][0]['row']
  self.assertEqual(source['words'][24:29],e.row(guard.LEAF)['words'][24:29]);self.assertEqual(source['behaviorID'],e.row(guard.ROOT)['behaviorID'])
  self.assertEqual(source['selection'],e.stage_row(guard.ROOT,guard.ROOT)['selection'])
  times=[];original=f.r.emit
  def emit(kind,**kw):
   original(kind,**kw)
   if kind=='dungeon_player_hit'and kw.get('spell')==guard.ROOT:times.append(f.clock())
  f.r.emit=emit;self.step(f)
  for _ in range(5):self.step(f,.50001)
  self.assertEqual(len(self.hits(f)),6);self.assertTrue(all(h['damage']>0 for h in self.hits(f)))
  self.assertEqual(f.effect.powers[9],(30,100));self.assertEqual(f.effect.powers[10],(30,100))
  self.assertTrue(all(abs(b-a-.5)<.001 for a,b in zip(times,times[1:])));self.assertEqual(e.profile,profile)
  self.assertNotIn(guard.ROOT+1,e.profile['skills']);self.assertNotIn(guard.LEAF,e.profile['skills'])
 def test_failed_actual_guard_phase_store_replays_original_raw_without_double_light_shadow_or_rng(self):
  f,e,r=self.ready();self.route(f,e,1202);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual guard primary Store failed')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(f.effect.powers[10],(5,100))
  hp=f.r.boss['hp'];f.r.accepted(retry);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9],(5,100))
 def test_guard_group_recovers_light_and_shadow_without_sister(self):
  f,e,r=self.ready(summoned=False);self.route(f,e,1209);self.step(f)
  self.assertEqual(len(self.hits(f)),1)
  self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(f.effect.powers[10],(5,100))
 def test_real_block_then_counter_consumes_guard_without_replaying_six_damage_phases(self):
  f,e,r=self.ready();self.route(f,e,1203);self.step(f)
  f.r.rng.seed(1)
  f.r._attack(f.f.terrain.point);self.assertIn('guard_follow',e.state[NAMESPACE]['11']['statuses'])
  f.clock.advance(4);self.route(f,e,1204)
  self.assertEqual(len(e.pending['plan']['stages']),1);self.assertEqual(e.pending['plan']['stages'][0]['row']['words'][24:29],[0]*5)
  count=len(self.hits(f));self.step(f);self.assertEqual(len(self.hits(f)),count)
  self.assertNotIn('guard',e.state[NAMESPACE]['11']['statuses']);self.assertTrue(e.controlled(f.r.boss['actor']))
 def test_new_real_owner_cast_cancels_guard_periodic_generation(self):
  f,e,r=self.ready(group=11241038);self.route(f,e,1205);self.step(f)
  f.clock.advance(2);f.route(11141018,1206);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.step(f,.50001);self.assertEqual(len(self.hits(f)),1)
 def test_public_two_original_targets_receive_one_actual_area_quote_and_group_gain_once(self):
  from static.skill_semantics.test_career_sister_public import SisterPublicTests
  SisterPublicTests.setUpClass();fixture=SisterPublicTests();self.addCleanup(fixture.doCleanups)
  x,w,e,s,raw,phase,ctx=fixture.ready(root=guard.ROOT);w.rng.seed(1);before=copy.deepcopy(x.effect.powers)
  import native_career_phase_bridge as bridge
  original=bridge.quote_player;factors=[]
  def quote(p,*args,**kw):factors.append((p.facts['target_count'],p.math.damage_factor));return original(p,*args,**kw)
  with patch.object(bridge,'quote_player',side_effect=quote),patch.object(w.store,'_commit',wraps=w.store._commit)as save:
   w.accepted([raw]);self.assertEqual(save.call_count,1)
  hits=[v for k,v in x.events if k=='world_mob_hit'and v['spell']==guard.ROOT]
  self.assertEqual(len(hits),2);self.assertTrue(all(h['damage']>0 for h in hits));self.assertEqual(factors,[(2,1.1),(2,1.1)])
  self.assertEqual(x.effect.powers[9][0]-before[9][0],10);self.assertEqual(x.effect.powers[10][0]-before[10][0],10)
 def test_qisha_block_prevents_ordinary_npc_damage_without_counter(self):
  f,e,r=self.ready(summoned=False,group=11241038)
  self.route(f,e,1210)
  self.step(f)
  hp=f.store.state.powers[0]
  f.r.rng.seed(1)
  f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0],hp)
  self.assertNotIn('guard_follow',e.state[NAMESPACE]['11']['statuses'])
  from native_career_guard_owner import modifiers
  self.assertEqual(modifiers(f.r,e,dict(attacker_is_player=True),{})['block_chance_override'],0)
  self.assertEqual(modifiers(f.r,e,dict(attacker_is_player=False),{})['block_chance_override'],1)

 def test_original_selected_physical_guard_gcd_overlay_remains_intact_in_all_six_real_stages(self):
  f,e,r=self.ready(group=11241038);self.route(f,e,1207)
  original=e.row(guard.ROOT)
  self.assertEqual(original['effective_knack_gcd']['gcd_lengths']['operands'],[2000.0])
  self.assertEqual(original['gcdLengths']['values'],[4000]) # Original authored row stays immutable.
  for stage in e.pending['plan']['stages']:
   for key in('gcdGroups','gcdLengths','gcdFactors'):self.assertEqual(stage['row'][key],original[key])
   self.assertEqual(stage['row']['effective_knack_gcd'],original['effective_knack_gcd'])
  self.step(f);self.assertEqual(len(self.hits(f)),1)
 def test_expired_actual_guard_never_replays_unissued_half_second_backlog(self):
  f,e,r=self.ready();self.route(f,e,1208);self.step(f);self.step(f,3.2)
  self.assertEqual(len(self.hits(f)),1);self.assertIsNone(e.pending)

if __name__=='__main__':unittest.main()
