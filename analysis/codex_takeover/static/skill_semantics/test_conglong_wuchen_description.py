"""七杀按原捕获长提示替换无尘，并只提升NPC伤害。"""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fx
from static.skill_semantics import audit_description_forms as audit
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
import native_career_phase_bridge as phase
import native_career_tick_owner as ticks

ROOT=Path(__file__).resolve().parents[2]
FEIHONG=11128001
WOLF=11126001
QISHA=11111044
TIPS='七杀：飞鸿踏雪使用后，对队友同样增加无尘状态，无尘状态持续时长改为20秒，效果变为对非玩家目标造成的伤害增加20%。'


class ConglongWuchenDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fx.fixture.RuntimeTests.setUpClass();cls.profiles=fx.load_profiles(130)
 def ready(self,*,qisha=True):
  profile=copy.deepcopy(self.profiles[10]);profile['_description_semantics_enabled']=True
  groups=[QISHA]if qisha else[]
  profile['_knack_deco_groups']=groups;profile['deco_ids']=expand_groups(groups)
  fixture=fx.RouteCase(enhance_profile(profile));self.addCleanup(fixture.close);return fixture
 def cast(self,fixture,root,flow):
  audit.route(fixture,root,flow);entry=fixture.skills.entry_skills
  self.assertTrue(entry.last_result['accepted'],entry.last_result)
  audit.pump(fixture,1)

 def test_original_captured_tail_states_teammate_wuchen20_and_nonplayer_damage20(self):
  material=json.loads((ROOT/'static/skill_semantics/knack_tail_material.json').read_bytes())
  self.assertEqual(material['rows'][str(QISHA)]['tail']['tips'],TIPS)
  physical=json.loads((ROOT/'static/knack/deco_groups.json').read_bytes())
  self.assertEqual(physical['groups'][str(QISHA)],[QISHA])
  self.assertEqual(physical['server_meta'][str(QISHA)]['knack_option_id'],61203)
  self.assertEqual(physical['definitions'][str(QISHA)]['level_group_ids'],[str(FEIHONG)])

 def test_without_qisha_feihong_retains_original_self_wuchen_for8seconds(self):
  fixture=self.ready(qisha=False);started=fixture.clock.now;self.cast(fixture,FEIHONG,8699)
  entry=fixture.skills.entry_skills;status=entry.state['career_semantics']['10']['statuses']['wuchen']
  self.assertEqual(status['origin'],FEIHONG)
  self.assertEqual(status['until'],started+8)
  self.assertTrue(status['fast'])
  self.assertTrue(any('conglong_wuchen_speed' in key for key in entry.state['status']['career_effect_leases']))

 def test_real_feihong_entry_replaces_self_wuchen_and_amplifies_npc_quote(self):
  fixture=self.ready();started=fixture.clock.now;flow=8701;self.cast(fixture,FEIHONG,flow)
  entry=fixture.skills.entry_skills;own=entry.state['career_semantics']['10']
  self.assertIn('mowu_qisha',own['statuses'])
  self.assertEqual(own['statuses']['mowu_qisha']['until'],started+20)
  self.assertEqual(own['statuses']['mowu_party']['until'],started+20)
  self.assertNotIn('wuchen',own['statuses'])
  leases=entry.state.get('status',{}).get('career_effect_leases',{})
  self.assertFalse([key for key in leases if 'conglong_wuchen' in key])
  seen=[];original=phase.quote_player;hp=fixture.r.boss['hp'][0]
  def capture(prepared,*args,**kwargs):
   result=original(prepared,*args,**kwargs);seen.append((prepared.math,result));return result
  with patch.object(phase,'quote_player',side_effect=capture):self.cast(fixture,WOLF,flow+1)
  self.assertTrue(seen)
  self.assertTrue(all(value.damage_factor==1.2 for value,result in seen),seen)
  self.assertLess(fixture.r.boss['hp'][0],hp)
  self.assertNotIn('wuchen',entry.state['career_semantics']['10']['statuses'])
  self.assertEqual(entry.state['career_semantics']['10']['statuses']['mowu_qisha']['until'],started+20)

 def test_qisha_self_remains_attackable_and_has_only_passive_longmang_recovery(self):
  fixture=self.ready();fixture.effect.powers[9]=(0,100);self.cast(fixture,FEIHONG,8703)
  runtime=fixture.r;entry=fixture.skills.entry_skills
  fixture.clock.now=101;before=fixture.effect.powers[9][0];ticks.bind(runtime,entry);ticks.poll(entry)
  self.assertEqual(fixture.effect.powers[9][0]-before,1)
  origin=tuple(fixture.f.terrain.point)
  runtime.boss['physical']=(origin[0]+500,*origin[1:])
  runtime.boss['wire']=(origin[0]+500,origin[1],10,origin[3])
  runtime.boss['attack_is_ranged']=True;runtime.rng.seed(1);hp=runtime.store.state.powers[0][0]
  runtime._attack(origin);self.assertLess(runtime.store.state.powers[0][0],hp)

 def test_self_npc_bonus_expires_at_exactly20seconds(self):
  fixture=self.ready();started=fixture.clock.now;self.cast(fixture,FEIHONG,8704)
  fixture.clock.now=started+20;seen=[];original=phase.bind_math
  def capture(values,**kwargs):
   seen.append(copy.deepcopy(values));return original(values,**kwargs)
  with patch.object(phase,'bind_math',side_effect=capture):self.cast(fixture,WOLF,8705)
  self.assertTrue(seen)
  self.assertTrue(all(value.get('damage_multiplier',1)==1 for value in seen),seen)
  self.assertNotIn('mowu_qisha',fixture.skills.entry_skills.state['career_semantics']['10']['statuses'])

if __name__=='__main__':unittest.main(verbosity=2)
