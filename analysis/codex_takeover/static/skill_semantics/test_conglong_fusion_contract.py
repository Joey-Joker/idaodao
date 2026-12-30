"""化龙千斩正式融合选择→原172→实际NPC多斩和原Store。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_yihua_description_contract as helper
import native_conglong_mechanics as cl

QISHA=11132001;POJUN=11132005


class ConglongFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=11,groups=()):
  p=project(self.profiles[10])
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
  p=quote(dict(actor_id=fixture.ACTOR,career=10,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  f.r.boss.update(super_armor=False,control_immune=False)
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.r)
  return f,e
 cast=helper.YihuaDescriptionTests.cast
 pump=helper.YihuaDescriptionTests.full_pump
 def test_both_real_entries_eight_blades_paid_once_and_each_positive_blade_gains_one(self):
  import native_career_phase_bridge as phase
  for serial,root in((11,QISHA),(24,POJUN)):
   f,e=self.ready(serial);f.effect.powers[9]=(0,100);self.cast(f,e,root,900)
   self.assertEqual(len(e.pending['plan']['stages']),9)
   self.assertEqual(f.r.cooldowns[root],120);self.assertEqual(f.effect.powers[9],(0,100))
   self.assertFalse({cl.KIRIN,cl.GUARD}&set(e.profile['skills']))
   gains=[];real=phase.finish
   def capture(p,*args,**kw):
    result=real(p,*args,**kw)
    if p and p.issued['ordinal']>1:gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
    return result
   with patch.object(phase,'finish',capture):self.pump(f,2.5)
   hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
   self.assertEqual(len(hits),8,f.events[-8:]);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(gains,[1]*8)
   self.assertEqual(f.r.cooldowns[root],120)
 def test_failed_activation_has_no_hp_cd_resource_or_immunity(self):
  f,e=self.ready(24);before=copy.deepcopy((e.state,f.r.boss,f.r.cooldowns,f.effect.powers,f.store.state))
  with patch.object(f.store,'_commit',side_effect=OSError('Hualong cast Store')):f.route(POJUN,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.r.boss,f.r.cooldowns,f.effect.powers,f.store.state),before)
 def test_positive_phase_store_failure_then_retry_awards_only_one(self):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();f.effect.powers[9]=(0,100);self.cast(f,e,QISHA,900);f.r.accepted(f.skills.poll_replies());f.clock.advance(.21)
  raw=ShenweiDescriptionTests.next_default(self,f,e);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Hualong blade Store')):f.r.accepted([raw])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);f.r.accepted([raw]);self.assertEqual(f.effect.powers[9][0],before[3][9][0]+1)
  frozen=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),frozen)
 def test_no_selected_enemy_front_whiff_does_not_generate_blade_resource(self):
  import native_career_phase_bridge as phase
  f,e=self.ready();x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x-100,y,z,l),wire=(x-100,y,10,l))
  self.cast(f,e,QISHA,900,target=0);gains=[];real=phase.finish
  def capture(p,*args,**kw):
   result=real(p,*args,**kw)
   if p:gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
   return result
  with patch.object(phase,'finish',capture):self.pump(f,2.5)
  self.assertEqual(f.r.boss['hp'][0],700000);self.assertTrue(gains);self.assertEqual(set(gains),{0})
 def test_real_target_death_stops_blade_hits_no_second_reward(self):
  f,e=self.ready();f.r.boss['hp']=(1,700000);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000];f.store._commit(draft)
  self.cast(f,e,QISHA,900);self.pump(f,2.5)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.store.state.travel['instance']['dead'].count(f.r.boss['actor']),1)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==QISHA]),1)
 def test_late_phase_after_three_seconds_is_rejected_without_hp_or_resource(self):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();self.cast(f,e,QISHA,900);f.r.accepted(f.skills.poll_replies());f.clock.advance(.21);raw=ShenweiDescriptionTests.next_default(self,f,e)
  f.clock.now=103.01;before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state));f.r.accepted([raw])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state),before)
 def test_source_expiry_between_quote_and_store_rejects_whole_hit(self):
  import native_career_phase_bridge as phase
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();self.cast(f,e,QISHA,900);f.r.accepted(f.skills.poll_replies());f.clock.advance(.21);raw=ShenweiDescriptionTests.next_default(self,f,e)
  before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state));real=phase.finish
  def expire(*args,**kw):f.clock.now=103.01;return real(*args,**kw)
  with patch.object(phase,'finish',expire):f.r.accepted([raw])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state),before)
 def test_paid_pojun_armor_entire_live_sequence_then_finish_or_other_cast(self):
  from native_career_sequence_immunity import active
  for cancel in(False,True):
   f,e=self.ready(24);self.cast(f,e,POJUN,900)
   leases=[v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN];self.assertEqual(len(leases),1)
   lease=leases[0];self.assertTrue(active(e,lease,f.clock()))
   self.pump(f,.6);self.assertTrue(active(e,lease,f.clock()))
   if cancel:self.cast(f,e,cl.BASIC,901);self.pump(f,.1)
   else:self.pump(f,2)
   self.assertFalse(active(e,lease,f.clock()))
   self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN])
 def test_paid_pojun_armor_survives_delayed_live_phase_but_not_three_second_deadline(self):
  from native_career_sequence_immunity import active
  f,e=self.ready(24);self.cast(f,e,POJUN,900);f.r.accepted(f.skills.poll_replies())
  lease=next(v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN)
  f.clock.now=102.3;self.assertTrue(active(e,lease,f.clock()));f.clock.now=103;self.assertFalse(active(e,lease,f.clock()))
 def test_actual_short_stab_mark_grows_per_fusion_blade_without_creating_mark(self):
  for seeded in(False,True):
   f,e=self.ready(groups=(11111040,))
   if seeded:
    self.cast(f,e,cl.TIGER,880);self.pump(f,1)
    f.r.boss['physical']=tuple(f.f.terrain.point);f.r.boss['wire']=tuple(f.f.terrain.point)
    self.cast(f,e,cl.TIGER,881);self.pump(f,.8)
   tag=cl.LONGWEI
   if seeded:self.assertEqual(e.state['career_semantics']['10']['statuses'][tag]['layers'],1)
   self.cast(f,e,QISHA,900);self.pump(f,2.5)
   statuses=e.state['career_semantics']['10']['statuses']
   if seeded:self.assertEqual(statuses[tag]['layers'],9)
   else:self.assertNotIn(tag,statuses)
 def test_actual_separation_cancels_remaining_blades_and_reinstates_original_roots(self):
  f,e=self.ready(24);self.cast(f,e,POJUN,900);self.pump(f,.6);hp=f.r.boss['hp']
  p=quote(dict(actor_id=e.actor,career=10,level=200),e.profile,dict(version=1,selected_serial=24,backup=[]),dict(action='separate',serial=24,op=1))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);self.pump(f,2)
  self.assertEqual(f.r.boss['hp'],hp);self.assertTrue({cl.KIRIN,cl.GUARD}<=set(e.profile['skills']))
  self.assertFalse(e.handles(POJUN));self.assertNotIn('hualong_channel',e.state['career_semantics']['10']['statuses'])
 def test_real_common_roll_success_ends_channel_and_failed_store_keeps_it(self):
  from native_offline_learning import decorate_profile
  f,e=self.ready(24);f.skills.update_profile(decorate_profile(e.profile));f.c.profile=e.profile
  self.cast(f,e,POJUN,900);self.pump(f,.1);before=copy.deepcopy((e.state,f.store.state,f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('Hualong roll Store')):f.route(1107005,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers),before)
  f.route(1107005,902);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertNotIn('hualong_channel',e.state['career_semantics']['10']['statuses'])
  self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN])
  hp=f.r.boss['hp'];self.pump(f,3);self.assertEqual(f.r.boss['hp'],hp)
 def test_pojun_does_not_inherit_removed_guard_block_or_damage_immunity(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  f,e=self.ready(24);self.cast(f,e,POJUN,900);result=CurrentDescriptionTests().attack(f,e)
  self.assertGreater(result.original_damage,0);self.assertEqual(result.damage_remaining,result.original_damage)
  self.assertNotIn('guard',e.state['career_semantics']['10']['statuses'])
 def test_fusion_donor_is_not_learned_or_accepted_as_a_new_cast(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.4)
  for root in(cl.KIRIN,cl.GUARD,11112100,11132003):
   self.assertNotIn(root,e.profile['skills']);self.assertFalse(e.handles(root))
   before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state));f.route(root,950)
   self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.store.state),before)


class ConglongFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=11):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  p=quote(dict(actor_id=e.actor,career=10,level=200),project(self.profiles[10]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0});f.effect.powers[9]=(0,100)
  d=copy.deepcopy(w.store.state);d.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(d)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000);mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  return f,w,e,sorted(w.state['mobs']),tuple(f.f.terrain.pos)
 def cast(self,f,w,e,root,flow=900,target=0):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,target,actor=e.actor,direction=0);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def place(self,w,actor,origin,x,y=0,z=0,layer=None):
  p=(origin[0]+x,origin[1]+y,origin[2]+z,origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=p,wire_position=(round(p[0]),round(p[1]),round(p[2]/2),p[3]))
 def step(self,f,w,seconds=0):f.f.clock.now+=seconds;return w.accepted(f.skills.poll_replies())
 def hits(self,f,root):return[v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def test_original_body_front_geometry_with_width_offset_height_and_layer(self):
  for serial,root,front in((11,QISHA,450),(24,POJUN,700)):
   for x,y,z,layer in((front+1,0,0,0),(100,351,0,0),(-51,0,0,0),(100,0,301,0),(100,0,0,1)):
    f,w,e,actors,origin=self.ready(serial);a,b=actors;self.place(w,a,origin,front);self.place(w,b,origin,x,y,z,layer)
    self.cast(f,w,e,root);self.step(f,w)
    for _ in range(8):self.step(f,w,.25001)
    hits=self.hits(f,root);self.assertEqual([v['actor']for v in hits],[a]*8,f.events[-8:]);self.doCleanups()
 def test_each_multitarget_blade_gains_one_and_npc_count_does_not_raise_pojun_damage(self):
  import native_career_phase_bridge as phase
  f,w,e,actors,origin=self.ready(24)
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  self.cast(f,w,e,POJUN);self.step(f,w);gains=[];scalars=[];real=phase.finish;bind=phase.bind_math
  def capture(p,*args,**kw):
   result=real(p,*args,**kw);gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0]);return result
  def maths(v,**kw):
   m=bind(v,**kw);scalars.append(m.damage_factor);return m
  with patch.object(phase,'finish',capture),patch.object(phase,'bind_math',maths):
   for _ in range(8):self.step(f,w,.25001)
  self.assertEqual(len(self.hits(f,POJUN)),16);self.assertEqual(gains,[1]*8);self.assertEqual(set(scalars),{1.})
 def test_one_miss_one_hit_grants_one_whole_blade_resource_after_actual_hit_count_requote(self):
  f,w,e,actors,origin=self.ready();a,b=actors
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  w.state['mobs'][a]['original_definition']['attributes']['nLevel']=200
  w.state['mobs'][b]['original_definition']['attributes']['nLevel']=1
  w.rng.seed(2)
  self.cast(f,w,e,QISHA);self.step(f,w);before=f.effect.powers[9][0];self.step(f,w,.25001)
  self.assertEqual(f.effect.powers[9][0],before+1)
  self.assertEqual(w.state['mobs'][a]['hp'][0],700000);self.assertLess(w.state['mobs'][b]['hp'][0],700000)
 def test_new_spawn_generation_cannot_join_paid_multislash(self):
  f,w,e,actors,origin=self.ready();a,b=actors
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  self.cast(f,w,e,QISHA);self.step(f,w);w.state['mobs'][b]['generation']+=1
  self.step(f,w,.25001);self.assertEqual([v['actor']for v in self.hits(f,QISHA)],[a]);self.assertEqual(w.state['mobs'][b]['hp'][0],700000)
 def test_multitarget_store_failure_preserves_both_hp_rng_and_one_resource_retry(self):
  f,w,e,actors,origin=self.ready(24)
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  self.cast(f,w,e,POJUN);self.step(f,w);f.f.clock.now+=.25001;packets=f.skills.poll_replies()
  before=copy.deepcopy((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Hualong public Store')):w.accepted(packets)
  self.assertEqual((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;w.accepted(packets);self.assertEqual(len(self.hits(f,POJUN)),2);self.assertEqual(f.effect.powers[9][0],before[4][9][0]+1)
  after=copy.deepcopy((w.state,e.state,w.rng.getstate(),f.effect.powers));w.accepted(packets)
  self.assertEqual((w.state,e.state,w.rng.getstate(),f.effect.powers),after)
 def test_actual_heading_rotates_original_rectangle_and_hundred_ms_poll_keeps_one_per_blade(self):
  import math
  from static.world_mobs.test_world_mob_runtime import request
  f,w,e,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,0,450);self.place(w,b,origin,450,0)
  raw=request(QISHA,900,0,actor=e.actor,direction=math.pi/2);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(28):self.step(f,w,.1)
  self.assertEqual([v['actor']for v in self.hits(f,QISHA)],[a]*8)


if __name__=='__main__':unittest.main()
