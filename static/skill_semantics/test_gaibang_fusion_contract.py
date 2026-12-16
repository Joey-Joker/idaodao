"""神龙曳尾正式文心选择→实际172/命中/临时Store。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route,pump
import native_fusion as fusion
import native_gaibang_mechanics as g

QISHA=13130001;POJUN=13130003


class FusionContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=4,*,li=0,group=None):
  p=project(self.profiles[3])
  if group:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=[group],deco_ids=expand_groups([group]));p=enhance_profile(p)
  p=fusion.quote(dict(actor_id=fixture.ACTOR,career=3,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(li,100)
  return f,e
 def cast(self,f,e,root,flow=900):
  route(f,root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def hits(self,f,root):return [v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def test_qisha_real_root_hits_and_gains_hundred_force_once(self):
  f,e=self.ready();self.cast(f,e,QISHA);self.assertEqual(f.effect.powers[9],(0,100));pump(f,1.2)
  self.assertTrue(self.hits(f,QISHA));self.assertEqual(f.effect.powers[9],(100,100))
  self.assertEqual(f.r.cooldowns[QISHA],130);self.assertFalse({g.LIXIAN,g.HUWEI}&set(e.profile['skills']))
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'knockup')
 def test_qisha_full_force_cost_and_description_multipliers(self):
  import native_career_phase_bridge as bridge
  for li,factor in((0,4),(100,12)):
   f,e=self.ready(li=li);seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,QISHA);self.assertEqual(f.effect.powers[9],(0,100));pump(f,1.2)
   self.assertEqual(set(seen),{factor});self.assertEqual(f.effect.powers[9],(100,100))
 def test_pojun_real_forward_path_hit_gain_and_uncontrolled_cd(self):
  for li,factor in((0,1),(100,1.5)):
   import native_career_phase_bridge as bridge
   f,e=self.ready(17,li=li);seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,POJUN);pump(f,1.2)
   self.assertEqual(set(seen),{factor},f.events[-8:]);self.assertEqual(f.effect.powers[9],(100,100))
   self.assertEqual(f.r.cooldowns[POJUN],122)
   self.assertEqual(len(self.hits(f,POJUN)),1)
   self.assertTrue(e.state['status']['career_motion_issued']);self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
 def test_each_real_benlei_input_reduces_fusion_cd_once_and_keeps_removed_huwei_absent(self):
  for serial,root in((4,QISHA),(17,POJUN)):
   f,e=self.ready(serial);self.cast(f,e,root);pump(f,1.2);initial=f.r.cooldowns[root]
   for i,total in enumerate((.5,1,2)):
    self.cast(f,e,g.BENLEI,901+i);pump(f,1.2)
    self.assertEqual(f.r.cooldowns[root],initial-total,f.events[-8:])
   self.assertEqual(f.effect.powers[10],(100,100));self.assertNotIn(g.HUWEI,e.profile['skills'])
   self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_fused_zuiyin_second_keeps_original_huwei_coefficient_without_learning_it(self):
  for serial in(4,17):
   f,e=self.ready(serial);self.cast(f,e,g.ZUIYIN);pump(f,1)
   self.cast(f,e,g.ZUIYIN,901);pump(f,1)
   self.assertTrue(self.hits(f,g.ZUIYIN),f.events[-8:]);self.assertNotIn(g.HUWEI,e.profile['skills'])
   self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_full_force_drunk_free_is_preserved_and_original_removed_skills_reject(self):
  for serial,root in((4,QISHA),(17,POJUN)):
   f,e=self.ready(serial);self.cast(f,e,g.ZUIYIN);pump(f,1)
   self.cast(f,e,root,901);self.assertEqual(f.effect.powers[9],(100,100));pump(f,1.2)
   before=copy.deepcopy((e.state,f.r.cooldowns,f.effect.powers));route(f,g.HUWEI,902);route(f,g.LIXIAN,903)
   self.assertEqual((e.state,f.r.cooldowns,f.effect.powers),before)
 def test_initial_store_failure_does_not_consume_full_force_or_set_cd(self):
  for serial,root in((4,QISHA),(17,POJUN)):
   f,e=self.ready(serial,li=100);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
   with patch.object(f.store,'_commit',side_effect=OSError('Shenlong cast Store')):route(f,root,900)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
   self.assertEqual(f.store.path.read_bytes(),disk)
 def test_qisha_hit_store_failure_does_not_gain_force_or_damage_then_retry_once(self):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready(li=100);self.cast(f,e,QISHA);raw=ShenweiDescriptionTests.next_default(self,f,e)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Shenlong hit Store')):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);f.r.accepted([raw]);self.assertEqual(f.effect.powers[9],(100,100));self.assertEqual(len(self.hits(f,QISHA)),1)
  after=copy.deepcopy((e.state,f.effect.powers,f.r.boss));f.r.accepted([raw]);self.assertEqual((e.state,f.effect.powers,f.r.boss),after)
 def test_qisha_original14m_reach_whiff_no_force_and_no_hit_control(self):
  f,e=self.ready();x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x-1401,y,z,l),wire=(x-1401,y,z/2,l))
  self.cast(f,e,QISHA);pump(f,1.2);self.assertEqual(self.hits(f,QISHA),[]);self.assertEqual(f.effect.powers[9],(0,100))
 def test_controlled_pojun_preserves_original_cd_consumer_boundary(self):
  # 真实NPC尚未生产入站压制；这里只检查已有账本消费者，不声称PvP控制已验收。
  f,e=self.ready(17);self.cast(f,e,g.JIANGHU);pump(f,1.2)
  from static.skill_semantics.test_career_known_self_buffs import KnownRecordRealRouteConsumerTests
  KnownRecordRealRouteConsumerTests.record(self,f,f.r,e,1004)
  at=f.clock();self.cast(f,e,POJUN,901);self.assertEqual(f.r.cooldowns[POJUN],at+37)
  self.assertEqual(e.pending['plan']['_career_cast'].mechanic_context['controlled'],True)
 def test_full_force_disorder_has_real_bound_target_lifetime_and_finite_duration(self):
  from native_career_target_conditions import values
  f,e=self.ready(li=100);self.cast(f,e,QISHA);pump(f,1)
  self.assertTrue(values(e,f.r.boss['actor'])['disable_qinggong'])
  f.clock.advance(3.1);self.assertEqual(values(e,f.r.boss['actor']),{})
 def test_normal_npc_parry_keeps_fusion_range_unboosted_by_player_clause(self):
  f,e=self.ready(17);self.cast(f,e,g.ZUIYIN);f.r.rng.seed(1)
  hp=f.store.state.powers[0];f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0],hp)
  self.cast(f,e,POJUN,901);pump(f,1.2)
  self.assertTrue(self.hits(f,POJUN));self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_zongjiu_committed_state_extends_actual_fusion_area_and_damage_until_expiry(self):
  import native_career_phase_bridge as bridge
  for players,expired in ((1,False),(2,False),(3,True)):
   f,e=self.ready(17);self.cast(f,e,g.JIANGHU);pump(f,1.2)
   # 人数奖励来源在联赛用例验证，此处单独验证已提交纵酒的范围与伤害消费者。
   e.state['career_semantics']['3']['statuses']['zongjiu']=dict(source=g.ZUIYIN,until=f.clock()+5,players=players)
   if expired:f.clock.advance(5)
   x,y,z,layer=f.f.terrain.point
   f.r.boss.update(physical=(x-1200,y,z,layer),wire=(x-1200,y,z/2,layer))
   seen=[];original=bridge.quote_player
   def capture(p,*args,**kwargs):
    result=original(p,*args,**kwargs);seen.append(p.math.damage_factor);return result
   with patch.object(bridge,'quote_player',side_effect=capture):
    self.cast(f,e,POJUN,911);pump(f,1.2)
   self.assertEqual(seen,[] if expired or players<2 else [1.5])
   self.assertEqual(len(self.hits(f,POJUN)),0 if expired or players<2 else 1)
   self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_separate_revokes_fusion_entry_and_restores_replaced_roots(self):
  for serial,root in((4,QISHA),(17,POJUN)):
   f,e=self.ready(serial);self.cast(f,e,root);pump(f,1)
   p=fusion.quote(dict(actor_id=e.actor,career=3,level=200),e.profile,
    dict(version=1,selected_serial=serial,backup=[]),dict(action='separate',serial=serial,op=1))['prepared_profile']
   f.skills.update_profile(p);f.c.profile=e.profile
   self.assertFalse({QISHA,POJUN}&set(e.data['entries']));self.assertTrue({g.LIXIAN,g.HUWEI}<=set(e.profile['skills']))


class FusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def world(self,serial=17):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  p=fusion.quote(dict(actor_id=e.actor,career=3,level=200),project(self.profiles[3]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0});f.effect.powers[9]=(0,100)
  state=copy.deepcopy(w.store.state);state.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(state)
  origin=tuple(f.f.terrain.pos);actors=sorted(w.state['mobs'])
  for i,actor in enumerate(actors):
   mob=w.state['mobs'][actor];mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
   self.place(w,actor,origin,100+100*i)
  return f,w,e,actors,origin
 def place(self,w,actor,origin,x,y=0,z=0,layer=None):
  q=(origin[0]+x,origin[1]+y,origin[2]+z,origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=q,wire_position=(q[0],q[1],q[2]/2,q[3]))
 def send(self,f,w,e,root,flow,target=0):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,target,actor=e.actor,direction=0);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def launch(self,f,w,e):
  self.send(f,w,e,POJUN,900);f.f.clock.now+=.03;raw=f.skills.poll_replies();w.accepted(raw)
  job=next(iter(e._career_motion_bridge.rows.values()))['pending'].job
  return raw,job
 def ground(self,f,e,job):
  f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**pt,ok=True,
   physical_z=job.begin['physical_position'][2],wire_z=job.begin['position'][2])for pt in job.points])
 def hits(self,f,root=POJUN):return [v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def test_real_front_rectangle_excludes_back_side_layer_and_refreshed_generation(self):
  for mode in('boundary','behind','side','layer','generation'):
   f,w,e,actors,origin=self.world();a,b=actors;self.place(w,a,origin,300)
   self.place(w,b,origin,300,300 if mode=='boundary'else 0)
   raw,job=self.launch(f,w,e)
   if mode=='behind':self.place(w,b,origin,-1)
   elif mode=='side':self.place(w,b,origin,300,301)
   elif mode=='layer':self.place(w,b,origin,300,layer=origin[3]+1)
   elif mode=='generation':w.state['mobs'][b]['generation']+=1
   self.assertEqual(self.hits(f),[]);self.ground(f,e,job);w.accepted(f.skills.poll_replies())
   self.assertEqual({v['actor']for v in self.hits(f)},{a,b}if mode=='boundary'else{a},f.events[-6:])
   self.assertEqual(f.effect.powers[9],(100,100))
   self.assertFalse(e.state['status']['career_effect_leases'])
 def test_pojun_whiff_and_failed_ground_never_gain_force(self):
  for bad in(False,True):
   f,w,e,actors,origin=self.world()
   for actor in actors:self.place(w,actor,origin,-100)
   raw,job=self.launch(f,w,e);self.ground(f,e,job)
   if bad:f.f.terrain.results[job.ticket]['points'][-1]['ok']=False
   w.accepted(f.skills.poll_replies());self.assertEqual(self.hits(f),[]);self.assertEqual(f.effect.powers[9],(0,100))
   if bad:self.assertTrue(e._career_motion_bridge.failures)
 def test_public_store_failure_keeps_damage_resources_and_rng_then_replays_once(self):
  f,w,e,actors,origin=self.world();raw,job=self.launch(f,w,e);self.ground(f,e,job)
  before=copy.deepcopy((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Shenlong public Store')):w.accepted(f.skills.poll_replies())
  self.assertEqual((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();w.accepted(retry);self.assertEqual(len(self.hits(f)),2)
  after=copy.deepcopy((e.state,w.state,f.effect.powers,w.rng.getstate()));w.accepted(retry)
  self.assertEqual((e.state,w.state,f.effect.powers,w.rng.getstate()),after)
 def test_qisha_selected_only_and_benlei_many_targets_cooldown_not_multiplied(self):
  f,w,e,actors,origin=self.world(4);self.send(f,w,e,QISHA,900,actors[0]);f.drain(.85)
  self.assertEqual({v['actor']for v in self.hits(f,QISHA)},{actors[0]});deadline=w.cooldowns[QISHA]
  for i,total in enumerate((.5,1,2)):
   self.send(f,w,e,g.BENLEI,901+i,actors[0]);f.drain(1)
   self.assertEqual(w.cooldowns[QISHA],deadline-total)
  self.assertTrue(self.hits(f,g.BENLEI));self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])


if __name__=='__main__':unittest.main()
