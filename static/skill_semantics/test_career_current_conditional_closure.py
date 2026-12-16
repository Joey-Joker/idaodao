"""Current CS/CL physical conditions through real172/DEFAULT/tempStore."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_career_phase_bridge as phase
import native_changsheng_mechanics as cs

class ConditionalClosureTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career=12,group=None,power=None):
  profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
  profile['_knack_deco_groups']=[]if group is None else[group];profile['deco_ids']=[]if group is None else expand_groups([group])
  f=fixture.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  if power is not None:
   f.effect.powers[9]=(power,f.effect.powers[9][1])
  return f,f.r,e
 def own(self,e):return e.state[NAMESPACE][str(e.profile['id'])]
 def pump(self,f,seconds=1):
  out=[]
  for _ in range(round(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z,z_factor=2)for p in q['points']])
   out+=f.r.accepted(f.skills.poll_replies());out+=f.r.poll_replies();f.clock.advance(.05)
  return out
 def run_skill(self,f,e,root,flow=2901,seconds=2):
  route(f,root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);quotes=[];original=phase.quote_player
  def spy(p,*args,**kw):
   v=original(p,*args,**kw);quotes.append((p,v));return v
  with patch.object(phase,'quote_player',side_effect=spy):self.pump(f,seconds)
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception']);return quotes
 def test_blood_qisha_real_npc_triple_gain_four_cd_nine_and_no_second(self):
  f,r,e=self.ready(group=11311200,power=0)
  q=self.run_skill(f,e,cs.BLOOD,2901,1)
  self.assertEqual([(p.issued['skill'],p.math.damage_factor) for p,v in q],[(11151402,3)])
  self.assertGreater(q[0][1]['damage'],0)
  self.assertEqual(f.effect.powers[9][0],5)
  self.assertAlmostEqual(r.cooldowns[cs.BLOOD],109)
  self.assertNotIn('blood_second',self.own(e)['statuses'])
  before=(len(r.casts),dict(r.cooldowns),f.effect.powers[9])
  route(f,cs.BLOOD,2902)
  self.assertNotIn((cs.BLOOD,2902),r.casts)
  self.assertEqual((len(r.casts),r.cooldowns,f.effect.powers[9]),before)
 def test_burst_qisha_real_both_original_children_at_2point7(self):
  f,r,e=self.ready(group=11312200);q=self.run_skill(f,e,cs.BURST)
  self.assertEqual([p.issued['skill']for p,v in q],[11150403,11150404]);self.assertEqual([p.math.damage_factor for p,v in q],[2.7,2.7]);self.assertTrue(all(v['damage']>0 for p,v in q))
 def test_high_qisha_real_whole_four_phase_channel_at_double_damage(self):
  f,r,e=self.ready(group=11314200);q=self.run_skill(f,e,cs.HIGH,seconds=3)
  self.assertEqual(len(q),4);self.assertEqual([p.math.damage_factor for p,v in q],[2]*4);self.assertTrue(all(v['damage']>0 for p,v in q));self.assertNotIn('high_channel',self.own(e)['statuses'])
 def test_right_wuqu_real_dingli_at_1point5_with_same_hp_damage(self):
  got=[]
  for group in(None,11313300):
   f,r,e=self.ready(group=group);q=self.run_skill(f,e,cs.RIGHT);self.assertEqual(len(q),1);p,v=q[0];got.append((v['damage'],p.math.damage_factor,p.math.dingli_factor))
  self.assertEqual(got[0][:2],got[1][:2]);self.assertEqual(got[0][2],1);self.assertEqual(got[1][2],1.5)
 def test_core_wuqu_actual_current_cost_and_cd_threshold60_61_100(self):
  for amount,reduction in((60,0),(61,.125),(80,2.5),(100,5)):
   with self.subTest(fengyi=amount):
    f,r,e=self.ready(group=11316300,power=amount);route(f,cs.CORE,2902);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertAlmostEqual(r.cooldowns[cs.CORE],180-reduction);self.assertEqual(f.effect.powers[9][0],amount)
    self.pump(f,3);self.assertIn('fengling',self.own(e)['statuses']);self.assertLessEqual(f.effect.powers[9][0],1)
 def test_core_qisha_real_charge_15sec_any_fengyi_original80sec_root_cd(self):
  for amount in(0,100):
   with self.subTest(fengyi=amount):
    f,r,e=self.ready(group=11316200,power=amount);route(f,cs.CORE,2903);self.assertTrue(e.last_result['accepted']);self.assertAlmostEqual(r.cooldowns[cs.CORE],180)
    self.pump(f,3);lease=self.own(e)['statuses']['fengling'];self.assertAlmostEqual(lease['until']-lease['started'],15)
    f.clock.now=lease['until']+.001;self.pump(f,.1);self.assertNotIn('fengling',self.own(e)['statuses'])
 def test_core_qisha_real_normal_npc_bonus_ends_in_actual_fengling(self):
  f,r,e=self.ready(group=11316200);q=self.run_skill(f,e,cs.RUSH,2904,.7);self.assertTrue(q);self.assertTrue(all(p.math.damage_factor==1.3 for p,v in q))
  route(f,cs.CORE,2905);self.assertTrue(e.last_result['accepted']);self.pump(f,3);q=self.run_skill(f,e,cs.BURST,2906,2)
  self.assertTrue(q);self.assertTrue(all(p.math.damage_factor==1 for p,v in q))
 def test_blood_wuqu_real_second_only_four_second_disorder(self):
  from native_career_target_conditions import restrictions
  f,r,e=self.ready(group=11311300);q=self.run_skill(f,e,cs.BLOOD,2907,1);self.assertEqual(len(q),1)
  self.assertFalse(restrictions(e,r.boss['actor']).get('deny_qinggong'));cd=copy.deepcopy(r.cooldowns)
  q=self.run_skill(f,e,cs.BLOOD,2908,.5);self.assertEqual([p.issued['skill']for p,v in q],[11151403]);self.assertEqual(r.cooldowns,cd)
  self.assertEqual(q[0][0].math.damage_factor,1);self.assertTrue(restrictions(e,r.boss['actor']).get('deny_qinggong'))
  lease=next(iter(e.state['status']['career_target_conditions'].values()));self.assertAlmostEqual(lease['until']-q[0][0].facts['now'],4)
  f.clock.now=lease['until']+.001;self.assertFalse(restrictions(e,r.boss['actor']).get('deny_qinggong'))
 def test_escape_wuqu_real_two_second_immunity_and_fifteen_fengyi(self):
  f,r,e=self.ready(group=11315300,power=0)
  start=f.clock();route(f,cs.ESCAPE,2909)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9][0],15)
  self.assertNotIn(str(r.boss['actor']),e.state['status'].get('career_controls',{}))
  leases=[v for v in e.state['status']['career_effect_leases'].values() if v['source']==cs.ESCAPE]
  self.assertEqual([(v['target'],v['modifiers'],v['until']) for v in leases],[(e.actor,{'immune_control':1},start+2)])
 def test_pulao_wuqu_actual_field64_cd_once_single_and_multi_damage(self):
  from cooldown_protocol import CooldownRow,decode_cooldown
  from native_skill_cooldowns import binding as cd_binding
  from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests
  BoundSelectorTests.setUpClass()
  binding=cd_binding(11121001)
  self.assertEqual(binding['native_cd_ms'],68000)
  for group,single,expected_ms in((None,True,68000),(11111024,True,65000),(11111024,False,65000)):
   with self.subTest(group=group,single=single):
    fixture_case=BoundSelectorTests()
    self.addCleanup(fixture_case.doCleanups)
    f,w,e=fixture_case.public(10,group=group)
    if single:
     other=next(actor for actor in w.state['mobs']if actor!=f.f.target())
     node=w.state['mobs'][other]
     position=node['physical_position'];node['physical_position']=(position[0]+6000,*position[1:])
     wire_position=node['wire_position'];node['wire_position']=(wire_position[0]+6000,*wire_position[1:])
    profile_before=copy.deepcopy(e.profile)
    row=e.row(11121001)
    self.assertEqual(row['cdLength'],expected_ms)
    self.assertEqual(e.row(11121001),row)
    if group is not None:
     applied=[operation for operation in row['_knack_semantics']['applied']if operation['row_id']==11111024]
     self.assertEqual(applied,[dict(row_id=11111024,field=64,operation=0,operand=-3000.)])
     self.assertFalse(row['_description_overrides']['suppressed'])
    started=f.f.clock()
    with patch.object(w.store,'_commit',wraps=w.store._commit)as writes:
     packets=f.route(11121001,2913)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(writes.call_count,1)
    cd_rows=[cd for packet in packets if int.from_bytes(packet[4:8],'big')==0x4269
             for cd in decode_cooldown(packet)[1]if cd.id==binding['cd_id']]
    self.assertEqual(cd_rows,[CooldownRow(1,binding['cd_id'],expected_ms,expected_ms)])
    self.assertAlmostEqual(w.cooldowns[binding['cd_id']],started+expected_ms/1000)
    cooldowns=copy.deepcopy(w.cooldowns)
    costs=[value for event,value in f.events if event=='career_world_entry_cost_committed'
           and value['spell']==11121001 and value['flow']==2913]
    self.assertEqual(len(costs),1)
    quotes=[];original=phase.quote_player
    def spy(p,*args,**kw):
     v=original(p,*args,**kw);quotes.append((p,v));return v
    with patch.object(phase,'quote_player',side_effect=spy):
     for _ in range(60):fixture_case.public_step(f,w)
    hits=[value for event,value in f.events if event=='world_mob_hit'and value['spell']==11121001]
    self.assertEqual(len(hits),1 if single else 2)
    self.assertTrue(all(value['damage']>0 for value in hits))
    self.assertEqual([proposal.math.damage_factor for proposal,value in quotes],[1.5]*len(hits))
    self.assertEqual(w.cooldowns,cooldowns)
    self.assertEqual(e.profile,profile_before)
    self.assertEqual(e.row(11121001),row)
    with patch.object(w.store,'_commit',wraps=w.store._commit)as duplicate_writes:
     self.assertEqual(f.route(11121001,2913),[])
    self.assertEqual(duplicate_writes.call_count,0)
    self.assertEqual(w.cooldowns,cooldowns)
 def test_pulao_wuqu_actual_field64_store_failure_then_same_request_retry(self):
  from cooldown_protocol import CooldownRow,decode_cooldown
  from native_skill_cooldowns import binding as cd_binding
  from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests
  BoundSelectorTests.setUpClass()
  fixture_case=BoundSelectorTests()
  self.addCleanup(fixture_case.doCleanups)
  f,w,e=fixture_case.public(10,group=11111024)
  binding=cd_binding(11121001)
  self.assertEqual(e.row(11121001)['cdLength'],65000)
  before=w.store.state
  disk=w.store.path.read_bytes()
  old_state=copy.deepcopy((e.state,e.generation,w.cooldowns,f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('pulao original field64 cost'))as failed_writes:
   rejected=f.route(11121001,2914)
  self.assertEqual(failed_writes.call_count,1)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual(e.last_result['reason'],'pulao original field64 cost')
  self.assertTrue(any(int.from_bytes(packet[4:8],'big')==0x17d for packet in rejected))
  self.assertFalse(any(int.from_bytes(packet[4:8],'big')==0x4269 for packet in rejected))
  self.assertIs(w.store.state,before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.assertEqual((e.state,e.generation,w.cooldowns,f.effect.powers),old_state)
  self.assertIsNone(e.pending)
  self.assertFalse([value for event,value in f.events if event=='career_world_entry_cost_committed'
                    and value['spell']==11121001 and value['flow']==2914])
  f.f.clock.now+=.31
  started=f.f.clock()
  with patch.object(w.store,'_commit',wraps=w.store._commit)as writes:
   packets=f.route(11121001,2914)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(writes.call_count,1)
  self.assertIsNot(w.store.state,before)
  cd_rows=[cd for packet in packets if int.from_bytes(packet[4:8],'big')==0x4269
           for cd in decode_cooldown(packet)[1]if cd.id==binding['cd_id']]
  self.assertEqual(cd_rows,[CooldownRow(1,binding['cd_id'],65000,65000)])
  self.assertAlmostEqual(w.cooldowns[binding['cd_id']],started+65)
  self.assertEqual(e.row(11121001)['cdLength'],65000)
  self.assertEqual(len([value for event,value in f.events if event=='career_world_entry_cost_committed'
                       and value['spell']==11121001 and value['flow']==2914]),1)
  cooldowns=copy.deepcopy(w.cooldowns)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as duplicate_writes:
   self.assertEqual(f.route(11121001,2914),[])
  self.assertEqual(duplicate_writes.call_count,0)
  self.assertEqual(w.cooldowns,cooldowns)
 def test_core_cast_store_failure_never_activates_or_changes_cd_resources(self):
  f,r,e=self.ready(group=11316300,power=100);before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual core current physical save')):route(f,cs.CORE,2910)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.cooldowns,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
 def test_blood_second_store_failure_keeps_real_lease_then_original_default_retry_once(self):
  from native_career_target_conditions import restrictions
  f,r,e=self.ready(group=11311300);self.run_skill(f,e,cs.BLOOD,2911,1);route(f,cs.BLOOD,2912);self.assertTrue(e.last_result['accepted']);raw=f.skills.poll_replies()
  before=copy.deepcopy((r.boss,e.state,e.serial,r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual second disorder phase save')):r.accepted(raw)
  self.assertEqual((r.boss,e.state,e.serial,r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(restrictions(e,r.boss['actor']).get('deny_qinggong'))
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry);self.assertTrue(restrictions(e,r.boss['actor']).get('deny_qinggong'));hp=r.boss['hp'];r.accepted(retry);self.assertEqual(r.boss['hp'],hp)

if __name__=='__main__':unittest.main()
