"""长生当前门派武功：完整成长/诀要组合与实际临时Store施放。"""
import copy,random,unittest
from types import SimpleNamespace
from unittest.mock import patch
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from native_career_enhancements import enhance_profile
from knack_state import catalog
from static.combat import audit_normal_skill_routes as fixture
import native_changsheng_mechanics as cs

class CurrentDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
 def ready(self,groups=(),*,common=False):
  p=dict(copy.deepcopy(self.profiles[12]),_description_semantics_enabled=True)
  growth=SimpleNamespace(cultivation={'jingmai':{'nodes':[{'channel':1,'position':0,'level':1},{'channel':1,'position':5,'level':1}]}},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
  ids=[next((o['iKnackID']for o in catalog().options(12,slot)if o['iSkillDecoID']in groups),0)for slot in range(6)]
  growth.cultivation['knack']={'active':0,'pages':[{'name':'审计','is_default':0,'knack_ids':ids}]}
  p=compose_profile(p,growth)
  self.assertEqual(set(p['_knack_deco_groups']),set(groups))
  if common:
   from native_offline_learning import decorate_profile
   p=decorate_profile(p)
  f=fixture.RouteCase(enhance_profile(p));self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+100,y,z,l);f.r.boss['wire']=(x+100,y,10,l)
  return f,e
 def powers(self,f,changes):
  draft=copy.deepcopy(f.store.state);draft.powers.update({i:v for i,v in changes.items()if i in(0,1,4)});f.store._commit(draft);f.effect.powers.update(changes)
 def pump(self,f,seconds):
  for _ in range(round(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
   f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
 def cast(self,f,e,root,flow=1):
  out=f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual((e.last_result['spell'],e.last_result['flow']),(root,flow));return out
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def activate(self,f,e,amount=100):
  self.powers(f,{9:(amount,100)});self.cast(f,e,cs.CORE,900);self.pump(f,2.85)
  self.assertIn('fengling',e.state['career_semantics']['12']['statuses'])
 def attack(self,f,e):
  import native_career_incoming as incoming
  f.r.boss['attack_is_ranged']=True;f.r.rng=random.Random(1);seen=[];original=incoming.Controller.quote_damage
  def capture(controller,*args,**kw):
   result=original(controller,*args,**kw);seen.append(result);return result
  with patch.object(incoming.Controller,'quote_damage',capture):f.r._attack(tuple(f.f.terrain.point))
  self.assertEqual(len(seen),1);self.assertGreater(seen[0].original_damage,0);return seen[0]
 def test_actual_core_charge_uses_initial_fengyi_and_consumes_current_at_finish(self):
  f,e=self.ready();self.powers(f,{9:(80,100)});self.cast(f,e,cs.CORE);self.pump(f,2.6)
  self.assertNotIn('fengling',e.state['career_semantics']['12']['statuses']);self.pump(f,.3)
  s=e.state['career_semantics']['12']['statuses']['fengling'];self.assertAlmostEqual(s['until'],119.7)
  self.assertLessEqual(f.effect.powers[9][0],1)
 def test_actual_escape_pojun_reduces_npc_damage_by_ninety_percent(self):
  f,e=self.ready((11315100,));self.cast(f,e,cs.ESCAPE);q=self.attack(f,e)
  self.assertEqual(q.damage_remaining,int(q.original_damage*.1))
  f.clock.advance(3.1);after=self.attack(f,e);self.assertEqual(after.damage_remaining,after.original_damage)
 def test_actual_fengling_damage_and_dingli_multipliers_once_for_all_boosted_roots(self):
  import native_career_phase_bridge as bridge
  for root,factor,dingli,count in((cs.FIVE,1.5,1.5,1),(cs.HIGH,1.5,1.5,4),(cs.BLOOD,1.25,1.25,1),(cs.SUPPORT,2,1.5,1),(cs.XP,1.25,1,4)):
   for stance in(False,True):
    with self.subTest(root=root,stance=stance):
     f,e=self.ready();self.powers(f,{4:(1000,1000)})
     if stance:self.activate(f,e)
     seen=[];original=bridge.bind_math
     def capture(values,**kw):
      m=original(values,**kw);seen.append((m.damage_factor,m.dingli_factor));return m
     with patch.object(bridge,'bind_math',capture):self.cast(f,e,root);self.pump(f,6)
     self.assertTrue(seen);self.assertEqual(set(seen),{(factor,dingli)if stance else(1,1)})
     self.assertEqual(len(self.hits(f,root)),count);self.assertTrue(all(h['damage']>0 for h in self.hits(f,root)))
     self.assertFalse([a for k,v in f.events for a in v.get('unexecuted',())if a.get('fact')in('effect_owners.fengling_boost','effect_owners.fengling_range','effect_owners.missing_damage')]);self.doCleanups()
 def test_actual_current_numeric_knacks_do_not_stack_legacy_scalars(self):
  import native_career_phase_bridge as bridge
  for root,group,factor,dingli in((cs.BURST,11312200,2.7,1),(cs.RIGHT,11313300,1,1.5),(cs.RIGHT,11313200,1.5,1),(cs.HIGH,11314200,2,1),(cs.BLOOD,11311200,3,1),(cs.BASIC,11316200,1.3,1)):
   with self.subTest(group=group):
    f,e=self.ready((group,));seen=[];original=bridge.bind_math
    def capture(values,**kw):
     m=original(values,**kw);seen.append((m.damage_factor,m.dingli_factor));return m
    with patch.object(bridge,'bind_math',capture):self.cast(f,e,root);self.pump(f,3.5)
    self.assertTrue(seen);self.assertEqual(set(seen),{(factor,dingli)});self.doCleanups()
 def test_actual_fengling_range_reaches_beyond_original_boundaries(self):
  for root,distance in((cs.RUSH,2100),(cs.RIGHT,850),(cs.BLOOD,800),(cs.HIGH,750),(cs.SUPPORT,600),(cs.BURST,1500)):
   for stance in(False,True):
    with self.subTest(root=root,stance=stance):
     f,e=self.ready()
     if stance:self.activate(f,e)
     x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+distance,y,z,l);f.r.boss['wire']=(x+distance,y,10,l)
     self.cast(f,e,root);hp=f.r.boss['hp'][0];self.pump(f,3.5)
     self.assertEqual(f.r.boss['hp'][0]<hp,stance);self.doCleanups()
 def test_actual_high_and_burst_pojun_immunity_tracks_paid_sequence_until_last_phase(self):
  from native_career_sequence_immunity import active
  for root,groups in((cs.HIGH,()),(cs.BURST,(11312100,))):
   f,e=self.ready(groups);self.cast(f,e,root)
   leases=e.state['status']['career_effect_leases'];lease=next(v for v in leases.values()if v['source']==root)
   self.assertIn('sequence_owner',lease);self.pump(f,.9 if root==cs.BURST else 2.1)
   self.assertTrue(active(e,lease,f.clock()));self.assertTrue(any(v['source']==root for v in e.state['status']['career_effect_leases'].values()))
   self.pump(f,1.5);self.assertFalse(any(v['source']==root for v in e.state['status']['career_effect_leases'].values()));self.doCleanups()
 def test_actual_basic_three_and_five_inputs_advance_once_without_recharging(self):
  for root,ids in((cs.BASIC,[11150002,11150003,11150004]),(cs.FIVE,[11150102,11150103,11150104,11150105,11150106])):
   f,e=self.ready();self.powers(f,{9:(0,100)});mp=f.effect.powers[1]
   for n in range(len(ids)):
    self.cast(f,e,root,n+1);self.pump(f,.9);self.assertEqual(len(self.hits(f,root)),n+1)
   self.assertEqual([h['resolved']for h in self.hits(f,root)],ids);self.assertEqual(f.effect.powers[1],mp);self.doCleanups()
 def test_actual_basic_landed_zero_damage_still_restores_fengyi_once(self):
  from dataclasses import replace
  import native_career_phase_bridge as phase
  f,e=self.ready();self.powers(f,{9:(0,100)});seen=[];original=phase.quote_player
  def quote_at_hp_floor(p,owner,skill,caster,target,**kwargs):
   result=original(p,owner,skill,caster,replace(target,hp_floor=target.hp),**kwargs)
   seen.append(result)
   return result
  with patch.object(phase,'quote_player',side_effect=quote_at_hp_floor):
   self.cast(f,e,cs.BASIC,8801);self.pump(f,.9)
  hits=self.hits(f,cs.BASIC)
  self.assertEqual(len(hits),1);self.assertEqual(hits[0]['damage'],0)
  self.assertTrue(seen);self.assertEqual(f.effect.powers[9],(2,100))
  self.pump(f,.2);self.assertEqual(f.effect.powers[9],(2,100))
 def test_actual_right_blood_and_rush_two_inputs_preserve_first_cooldown(self):
  from native_skill_cooldowns import binding
  for root,ids in((cs.RIGHT,[cs.RIGHT,cs.RIGHT]),(cs.BLOOD,[11151402,11151403]),(cs.RUSH,[cs.RUSH,cs.RUSH])):
   f,e=self.ready();self.cast(f,e,root);cd=f.r.cooldowns[binding(root)['cd_id']];self.pump(f,.9);self.cast(f,e,root,2);self.pump(f,.9)
   self.assertEqual([h['resolved']for h in self.hits(f,root)],ids);self.assertEqual(f.r.cooldowns[binding(root)['cd_id']],cd);self.doCleanups()
 def test_actual_core_reduces_both_alias_cooldowns_by_seven_once(self):
  from native_skill_cooldowns import binding
  for root in(cs.FIVE,cs.BURST):
   f,e=self.ready();self.cast(f,e,root);self.pump(f,2.6);key=binding(root)['cd_id'];before=f.r.cooldowns[key];self.activate(f,e)
   self.assertEqual(f.r.cooldowns[key],before-7);self.pump(f,1);self.assertEqual(f.r.cooldowns[key],before-7);self.doCleanups()
 def test_actual_core_current_wuqu_and_qisha_durations_and_cooldown(self):
  from native_skill_cooldowns import binding
  for group,amount,seconds,cd in((11316300,100,20,75),(11316300,60,14,80),(11316200,20,15,80),(11316200,100,15,80)):
   f,e=self.ready((group,));self.activate(f,e,amount);s=e.state['career_semantics']['12']['statuses']['fengling']
   self.assertAlmostEqual(s['until']-s['started'],seconds);self.assertEqual(f.r.cooldowns[binding(cs.CORE)['cd_id']],100+cd);self.doCleanups()
 def test_actual_common_roll_cancels_core_without_spending_fengyi_or_late_activation(self):
  f,e=self.ready(common=True);self.powers(f,{9:(70,100)});self.cast(f,e,cs.CORE);self.pump(f,.1);self.cast(f,e,1107005,2);self.pump(f,.4)
  self.assertNotIn('core_pending',e.state['career_semantics']['12']['statuses']);self.assertEqual(f.effect.powers[9][0],70)
  self.pump(f,3);self.assertNotIn('fengling',e.state['career_semantics']['12']['statuses'])
  self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==cs.CORE])
 def test_actual_guard_blocks_and_retreat_then_fengling_counter_damages_once(self):
  for stance in(False,True):
   f,e=self.ready()
   if stance:self.activate(f,e);self.pump(f,1.1)
   self.powers(f,{9:(0,100)});self.cast(f,e,cs.GUARD);guard_at=f.clock();self.pump(f,.5);hp=f.store.state.powers[0];self.assertEqual(self.attack(f,e).damage_remaining,0)
   self.assertEqual(f.store.state.powers[0],hp);self.assertEqual(f.effect.powers[9][0],0 if stance else 1)
   self.cast(f,e,cs.GUARD,2);self.assertEqual(f.effect.powers[9][0],10 if stance else 11);self.pump(f,.9)
   self.assertEqual(f.f.terrain.calls[-1]['points'][-1]['x']-f.f.terrain.calls[-1]['points'][0]['x'],-300)
   if stance:
    f.clock.advance(guard_at+3-f.clock());self.cast(f,e,cs.GUARD,3);self.pump(f,1);self.assertEqual(len(self.hits(f,cs.GUARD)),1);self.assertGreater(self.hits(f,cs.GUARD)[0]['damage'],0)
   self.doCleanups()
 def test_actual_space_seal_once_blocks_npc_attack_and_blocking_with_same_root_cd(self):
  from dataclasses import replace
  from native_skill_cooldowns import binding
  f,e=self.ready();self.activate(f,e);cd=f.r.cooldowns[binding(cs.CORE)['cd_id']];self.cast(f,e,cs.CORE,901)
  control=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertEqual(control['control'],'space_seal');self.assertEqual(control['until'],f.clock()+3)
  npc=f.r._npc();npc=replace(npc,stats=replace(npc.stats,block_rate=1))
  self.assertEqual(e.modify_combatant(npc).stats.block_rate,0);self.assertEqual(f.r._attack(tuple(f.f.terrain.point)),[])
  self.assertEqual(f.r.cooldowns[binding(cs.CORE)['cd_id']],cd);before=copy.deepcopy(e.state);f.route(cs.CORE,902);self.assertEqual(e.state,before)
  f.clock.advance(3.01);self.assertEqual(e.modify_combatant(npc).stats.block_rate,1)
 def test_actual_blood_elite_execute_heals_ten_percent_gives_fifty_xp_and_resets(self):
  from native_skill_cooldowns import binding
  f,e=self.ready();maximum=f.store.state.powers[0][1];self.powers(f,{0:(10000,maximum),4:(0,1000)})
  f.r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE';f.r.boss['hp']=(100,700000)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[100,700000];f.store._commit(draft)
  self.cast(f,e,cs.BLOOD);self.pump(f,.9);self.assertEqual(f.effect.powers[0][0],10000+maximum//10);self.assertEqual(f.effect.powers[4],(50,1000))
  self.assertEqual(f.r.cooldowns[binding(cs.BLOOD)['cd_id']],100);self.assertEqual(len(self.hits(f,cs.BLOOD)),1)
 def test_actual_one_wujin_uses_basic_adapter_then_returns_to_ordinary_input(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready();self.activate(f,e);seen=[];original=bridge.bind_math
  def capture(values,**kw):
   m=original(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,cs.BASIC);self.pump(f,1.2)
  self.assertEqual(set(seen),{2});self.assertEqual([h['resolved']for h in self.hits(f,cs.BASIC)],[11150004]);self.assertGreater(self.hits(f,cs.BASIC)[0]['damage'],0)
  self.assertEqual(e.state['career_semantics']['12']['statuses']['fengling']['wujin_remaining'],0);seen.clear()
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,cs.BASIC,2);self.pump(f,.9)
  self.assertEqual(set(seen),{1});self.assertEqual(len(self.hits(f,cs.BASIC)),2)
 def test_actual_fengling_escape_fills_dingli_backsteps_and_opens_only_blood_first(self):
  f,e=self.ready();self.activate(f,e);self.powers(f,{3:(0,100)});self.cast(f,e,cs.ESCAPE)
  self.assertEqual(f.effect.powers[3],(100,100));self.pump(f,.9);call=f.f.terrain.calls[-1]
  self.assertLess(call['points'][-1]['x'],call['points'][0]['x']);self.cast(f,e,cs.BLOOD,2);self.pump(f,.9)
  self.assertEqual([h['resolved']for h in self.hits(f,cs.BLOOD)],[11151402]);self.assertNotIn('blood_second',e.state['career_semantics']['12']['statuses'])
 def test_actual_blood_wuqu_second_only_four_second_disorder(self):
  from native_skill_cooldowns import binding
  from native_career_target_conditions import values
  f,e=self.ready((11311300,));self.cast(f,e,cs.BLOOD);cd=f.r.cooldowns[binding(cs.BLOOD)['cd_id']];self.assertEqual(cd,115)
  self.pump(f,.9);self.assertFalse(values(e,f.r.boss['actor']));self.cast(f,e,cs.BLOOD,2);self.pump(f,.1)
  self.assertTrue(values(e,f.r.boss['actor'])['disable_qinggong']);self.assertEqual(f.r.cooldowns[binding(cs.BLOOD)['cd_id']],cd)
  self.pump(f,4.1);self.assertFalse(values(e,f.r.boss['actor']))
 def test_actual_core_and_wujin_store_failure_preserves_budget_state_and_rng(self):
  f,e=self.ready();self.powers(f,{9:(80,100)});before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('core Store')):f.route(cs.CORE,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.activate(f,e);before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('wujin Store')):f.route(cs.BASIC,2)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.cast(f,e,cs.BASIC,3);self.pump(f,1.2);self.assertEqual(len(self.hits(f,cs.BASIC)),1)
 def test_actual_high_phase_store_failure_preserves_hp_rng_resources_then_retry_once(self):
  f,e=self.ready();self.activate(f,e);self.cast(f,e,cs.HIGH);raw=None
  for _ in range(20):
   for packet in f.skills.poll_replies():
    phase=e.authorize(packet)
    if phase and phase['kind']=='default':raw=packet
    else:f.r.accepted([packet])
   if raw:break
   f.clock.advance(.05)
  self.assertIsNotNone(raw);before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('high phase Store')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.26);f.r.accepted(f.skills.poll_replies());self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0]);after=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));f.r.accepted([raw])
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),after)
 def test_actual_peace_loses_ten_and_original_hit_enters_combat_gaining_one_per_second(self):
  f,e=self.ready();self.powers(f,{9:(50,100)});self.cast(f,e,cs.ESCAPE);self.pump(f,.15)
  before=f.effect.powers[9][0];f.clock.advance(1.01);f.r.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[9][0],before-10)
  self.cast(f,e,cs.BASIC,2);self.pump(f,1.1);self.assertTrue(f.r.boss['aggro']);self.assertTrue(e.state['career_semantics']['12']['counters']['fengyi_clock']['combat'])
  before=f.effect.powers[9][0];f.clock.advance(1.01);f.r.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[9][0],before+1)
 def test_actual_escape_all_knacks_preserve_motion_and_wuqu_self_immunity(self):
  for groups in((),(11315300,),(11315200,),(11315100,)):
   for stance in(False,True):
    with self.subTest(groups=groups,stance=stance):
     f,e=self.ready(groups)
     if stance:self.activate(f,e);self.pump(f,1.1)
     before=f.r.boss['hp'];at=f.clock();self.powers(f,{9:(10,100)});self.cast(f,e,cs.ESCAPE)
     self.assertEqual(f.effect.powers[9][0],25 if groups==(11315300,) and not stance else 10)
     self.pump(f,.9)
     self.assertEqual(f.r.boss['hp'],before);self.assertFalse(self.hits(f,cs.ESCAPE));self.assertTrue(f.f.terrain.calls)
     if groups==(11315300,):
      row=next(v for v in e.state['status']['career_effect_leases'].values() if v['source']==cs.ESCAPE)
      self.assertEqual((row['target'],row['until'],row['modifiers']),(e.actor,at+2,{'immune_control':1}))
     self.doCleanups()
 def test_actual_fengling_installs_original_speed_buff_without_duplicate_absolute_speed_packet(self):
  from pathlib import Path
  from native_roles import Roles
  import native_career_speed_owner as speed
  f,e=self.ready();f.c.role=dict(actor_id=e.actor,career=12)
  f.c.roles=Roles(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  out=[];original=f.r.accepted
  def capture(packets):
   result=original(packets);out.extend(result);return result
  with patch.object(f.r,'accepted',side_effect=capture):self.activate(f,e)
  buff=e.state['buffs'][str(e.actor)]['260002'];self.assertTrue(buff['native']);self.assertEqual(buff['career_effect_source'],cs.CORE)
  projection=e.state['status'][speed.KEY];self.assertTrue(projection['suppress260002']);self.assertEqual(tuple(projection['effective']),(500,300))
  self.assertFalse([p for p in out if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]);self.assertFalse([v for k,v in f.events if k=='career_speed_unexecuted'])
 def test_actual_fengling_right_airborne_blood_suppression_and_high_wuqu_conditions(self):
  for root,groups,stance,dp,expected in((cs.RIGHT,(),True,100,'airborne'),(cs.BLOOD,(),True,100,'suppression'),
      (cs.HIGH,(11314300,),False,100000,'suppression'),(cs.HIGH,(11314300,),True,100000,None),(cs.HIGH,(11314300,),True,1,'suppression')):
   with self.subTest(root=root,stance=stance,dp=dp):
    f,e=self.ready(groups)
    if stance:self.activate(f,e);self.pump(f,1.1)
    f.r.boss['dingli']=(dp,100000);self.cast(f,e,root);self.pump(f,.9)
    row=e.state['status']['career_controls'].get(str(f.r.boss['actor']))
    self.assertEqual(row['control']if row and row['source']==root else None,expected)
    self.assertTrue(self.hits(f,root));self.doCleanups()
 def test_actual_burst_wuqu_consumes_fengling_right_airborne_target_fact(self):
  f,e=self.ready((11312300,));self.activate(f,e);self.cast(f,e,cs.RIGHT);self.pump(f,.85)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'airborne')
  self.cast(f,e,cs.BURST,2)
  stages=e.pending['plan']['stages'];self.assertEqual([s['hold'] for s in stages[:2]],[.1,.72])
  f.r.accepted(f.skills.poll_replies())
  f.clock.advance(.099);f.r.accepted(f.skills.poll_replies());self.assertFalse(self.hits(f,cs.BURST))
  f.clock.advance(.001);f.r.accepted(f.skills.poll_replies())
  self.assertEqual([h['resolved'] for h in self.hits(f,cs.BURST)],[11150403])
  row=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertEqual((row['source'],row['control']),(cs.BURST,'suppression'))

if __name__=='__main__':unittest.main()
