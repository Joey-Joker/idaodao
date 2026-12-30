"""幻灵斩尘正式融合、原阶段与临时Store生产路径。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_changsheng_current_description as current
from static.skill_semantics import test_yihua_description_contract as routes
import native_changsheng_mechanics as cs

QISHA=11150405;POJUN=11150411


def attach(test,f,e,gender=0):
 import socket
 tx,rx=socket.socketpair();test.addCleanup(tx.close);test.addCleanup(rx.close);rx.settimeout(.05)
 f.c.connection=tx;f.c.role=dict(actor_id=e.actor,career=12,model=gender.to_bytes(4,'big').hex());f.c.session_nonce='fusion-shadow-contract'
 f.shadow_peer=rx


def deliver(f,packets):
 from native_changsheng_shadow_owner import send_owned_response
 from native_local_server import wire
 for p in packets:
  if send_owned_response(f.c,f.c.connection,p):
   # Exact current committed outbox;old consumed frames produce no new bytes.
   import socket
   try:data=f.shadow_peer.recv(16384)
   except socket.timeout:continue
   if data!=wire(p):raise AssertionError('actual bound shadow bytes differ')


class ChangshengFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=13,groups=()):
  p=project(self.profiles[12])
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
  p=quote(dict(actor_id=fixture.ACTOR,career=12,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,500,l))
  attach(self,f,e)
  return f,e
 cast=routes.YihuaDescriptionTests.cast
 def pump(self,f,seconds):
  for _ in range(round(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
   out=f.r.accepted(f.skills.poll_replies());deliver(f,out);f.clock.advance(.05)
 powers=current.CurrentDescriptionTests.powers
 activate=current.CurrentDescriptionTests.activate
 def test_two_real_damage_stages_fengyi_one_each_qisha_factor_and_root_cd(self):
  import native_career_phase_bridge as bridge
  for serial,root,factor in((13,QISHA,2.7),(26,POJUN,1.)):
   f,e=self.ready(serial);f.effect.powers[9]=(0,100);seen=[];gains=[];real=bridge.bind_math;finish=bridge.finish
   def math(v,**kw):m=real(v,**kw);seen.append(m.damage_factor);return m
   def end(p,*args,**kw):
    result=finish(p,*args,**kw)
    if p and p.issued['skill']in(11150403,11150404):gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
    return result
   self.cast(f,e,root,900);self.assertEqual(f.r.cooldowns[root],118)
   self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[11150402,11150403,11150404])
   with patch.object(bridge,'bind_math',math),patch.object(bridge,'finish',end):self.pump(f,3)
   self.assertEqual(set(seen),{factor});self.assertEqual(gains,[1,1])
   hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root];self.assertEqual(len(hits),2)
   self.assertFalse({cs.BURST,cs.SHADOW}&set(e.profile['skills']))
 def test_fengling_original_expanded_range_behavior_and_no_phase_resource(self):
  import native_career_phase_bridge as bridge
  from native_career_sequence import resolve_phase_row
  from native_career_area_owner import geometry
  for serial,root in((13,QISHA),(26,POJUN)):
   f,e=self.ready(serial);self.activate(f,e);f.effect.powers[9]=(0,100);seen=[];gains=[];real=bridge.finish
   self.cast(f,e,root,901)
   stages=e.pending['plan']['stages'];self.assertEqual([s['row']['selection']['range']for s in stages],[0,1200,1700])
   self.assertEqual([geometry(s['row'])['width']for s in stages[1:]],[900,1200])
   def capture(p,*args,**kw):
    result=real(p,*args,**kw)
    if p and p.issued['root']==root and p.issued['skill']in(11150403,11150404):
     seen.append(p.facts['actual_stage_precast']['override']['override']);gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
    return result
   with patch.object(bridge,'finish',capture):self.pump(f,3)
   self.assertEqual(seen,[11150502,11150503]);self.assertEqual(gains,[0,0])
 def test_current_stance_expiry_mid_sequence_restores_range_and_fengyi_gain(self):
  import native_career_phase_bridge as bridge
  from native_career_sequence import resolve_phase_row
  from native_career_area_owner import geometry
  f,e=self.ready();self.activate(f,e);until=e.state['career_semantics']['12']['statuses']['fengling']['until'];f.clock.now=until-1
  self.cast(f,e,QISHA,901);seen=[];real=bridge.finish
  def capture(p,*args,**kw):
   result=real(p,*args,**kw)
   if p and p.issued['skill']in(11150403,11150404):
    row=resolve_phase_row(e,p.issued,p.facts);seen.append((row['selection']['range'],geometry(row)['width'],result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0]))
   return result
  with patch.object(bridge,'finish',capture):self.pump(f,3)
  self.assertEqual(seen,[(1200,900,0),(1100,800,1)])
 def test_expiry_between_quote_and_store_rejects_old_expanded_hit(self):
  import native_career_phase_bridge as bridge
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();self.activate(f,e);until=e.state['career_semantics']['12']['statuses']['fengling']['until'];f.clock.now=until-1
  self.cast(f,e,QISHA,901);self.pump(f,.5);f.clock.advance(.31);raw=ShenweiDescriptionTests.next_default(self,f,e)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));real=bridge.finish
  def expire(*args,**kw):f.clock.now=until+.01;return real(*args,**kw)
  with patch.object(bridge,'finish',expire):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before)
 def test_core_does_not_reset_or_shorten_replaced_root_or_fusion_cd(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,3);cd=f.r.cooldowns[QISHA];self.activate(f,e)
  self.assertEqual(f.r.cooldowns[QISHA],cd);self.assertNotIn(cs.BURST,f.r.cooldowns)
 def test_old_burst_forms_do_not_stack_damage_or_control_immunity_on_fusion(self):
  import native_career_phase_bridge as bridge
  for group in(11312300,11312200,11312100):
   f,e=self.ready(groups=(group,));seen=[];real=bridge.bind_math
   def capture(v,**kw):m=real(v,**kw);seen.append(m.damage_factor);return m
   self.cast(f,e,QISHA,900)
   with patch.object(bridge,'bind_math',capture):self.pump(f,3)
   self.assertEqual(set(seen),{2.7});self.assertFalse(e.state['status']['career_controls'])
   self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v.get('source')in(cs.BURST,QISHA)])
 def test_initial_and_damage_phase_store_failure_then_retry_awards_once(self):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();f.effect.powers[9]=(0,100);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('Huanling cast Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns),before)
  self.cast(f,e,QISHA,901);self.pump(f,.5);f.clock.advance(.31);raw=ShenweiDescriptionTests.next_default(self,f,e)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Huanling phase Store')):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);f.r.accepted([raw]);self.assertEqual(f.effect.powers[9][0],before[4][9][0]+1)
  after=copy.deepcopy((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()));f.r.accepted([raw]);self.assertEqual((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()),after)
 def test_proxy_authority_is_exact_selected_root_and_original_directory(self):
  from native_skill_event_modifiers import _reachable
  f,e=self.ready();self.assertTrue(_reachable(e,QISHA,11150403));self.assertFalse(_reachable(e,QISHA,11150102))
  self.assertFalse(e.handles(11150403));self.assertNotIn(11150403,e.profile['skills'])
  e.data['entries'][QISHA]['stages']=[11150102]
  self.assertFalse(_reachable(e,QISHA,11150403));self.assertFalse(_reachable(e,QISHA,11150102))
 def test_successful_separation_restores_original_roots_and_stops_old_phases(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,1);hp=f.r.boss['hp']
  p=quote(dict(actor_id=e.actor,career=12,level=200),e.profile,dict(version=1,selected_serial=13,backup=[]),dict(action='separate',serial=13,op=1))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);self.pump(f,3)
  self.assertEqual(f.r.boss['hp'],hp);self.assertTrue({cs.BURST,cs.SHADOW}<=set(e.profile['skills']));self.assertNotIn(QISHA,e.profile['skills'])
 def test_empty_front_has_no_fengyi_and_no_undeclared_control(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready();x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x-500,y,z,l),wire=(x-500,y,500,l))
  self.cast(f,e,QISHA,900,target=0);gains=[];real=bridge.finish
  def capture(p,*args,**kw):
   result=real(p,*args,**kw)
   if p:gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
   return result
  with patch.object(bridge,'finish',capture):self.pump(f,3)
  self.assertEqual(f.r.boss['hp'][0],700000);self.assertTrue(gains);self.assertEqual(set(gains),{0});self.assertFalse(e.state['status']['career_controls'])
 def test_actual_lethal_stage_rewards_once_no_later_corpse_damage(self):
  f,e=self.ready();f.r.boss['hp']=(1,700000);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000];f.store._commit(draft)
  self.cast(f,e,QISHA,900)
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as rewards:self.pump(f,3)
  self.assertEqual(rewards.call_count,1);self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.store.state.travel['instance']['dead'].count(f.r.boss['actor']),1)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==QISHA]),1)
 def test_pojun_hit_resource_uses_expired_stance_instead_of_initial_snapshot(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready(26);self.activate(f,e);until=e.state['career_semantics']['12']['statuses']['fengling']['until'];f.clock.now=until-1;self.cast(f,e,POJUN,901)
  gains=[];real=bridge.finish
  def capture(p,*args,**kw):
   result=real(p,*args,**kw)
   if p and p.issued['skill']in(11150403,11150404):gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
   return result
  with patch.object(bridge,'finish',capture):self.pump(f,3)
  self.assertEqual(gains,[0,1])
 def test_real_common_roll_and_other_cast_cancel_remaining_fusion_hit(self):
  from native_offline_learning import decorate_profile
  for interrupt in(1107005,cs.BASIC):
   f,e=self.ready();p=decorate_profile(e.profile);f.c.profile=p;f.skills.update_profile(p)
   self.cast(f,e,QISHA,900);self.pump(f,1);hp=f.r.boss['hp'];count=len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==QISHA])
   before=copy.deepcopy((e.state,f.store.state,f.r.cooldowns,f.effect.powers))
   with patch.object(f.store,'_commit',side_effect=OSError('Huanling interrupt Store')):f.route(interrupt,901)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.r.cooldowns,f.effect.powers),before)
   f.route(interrupt,902);self.assertTrue(e.last_result['accepted'],e.last_result);self.pump(f,3)
   self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==QISHA]),count)
 def test_other_core_qisha_nonstance_bonus_remains_once_and_does_not_double_old_burst(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready(groups=(11316200,11312200));values=[];real=bridge.bind_math
  def capture(v,**kw):m=real(v,**kw);values.append(m.damage_factor);return m
  self.cast(f,e,QISHA,900)
  with patch.object(bridge,'bind_math',capture):self.pump(f,3)
  self.assertTrue(values);self.assertTrue(all(abs(v-2.7*1.3)<1e-8 for v in values))


class ChangshengFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=13):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  p=quote(dict(actor_id=e.actor,career=12,level=200),project(self.profiles[12]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if v>0 or i in(0,1)});f.effect.powers[9]=(0,100);f.effect.powers[4]=(500,1000)
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000);mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  attach(self,f,e)
  return f,w,e,sorted(w.state['mobs']),tuple(f.f.terrain.pos)
 def cast(self,f,w,e,root,flow=900,target=0,direction=0):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,target,actor=e.actor,direction=direction);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def place(self,w,actor,origin,x,y=0,z=0,layer=None):
  p=(origin[0]+x,origin[1]+y,origin[2]+z,origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=p,wire_position=(round(p[0]),round(p[1]),round(p[2]/2),p[3]))
 def step(self,f,w,seconds=0):
  f.f.clock.now+=seconds;packets=w.accepted(f.skills.poll_replies());deliver(f,packets);return packets
 def pump(self,f,w,seconds):
  for _ in range(round(seconds/.05)):
   for key,scene,points in f.f.terrain.calls:
    if key not in f.f.terrain.results:f.f.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in points])
   self.step(f,w,.05)
 def stance(self,f,w,e):
  f.effect.powers[9]=(100,100);self.cast(f,w,e,cs.CORE,880);self.pump(f,w,2.85)
  self.assertIn('fengling',e.state['career_semantics']['12']['statuses']);f.effect.powers[9]=(0,100)
 def hits(self,f,root):return[v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def test_two_enemies_each_stage_gain_once_not_player_count_bonus(self):
  import native_career_phase_bridge as bridge
  f,w,e,actors,origin=self.ready(26)
  for n,a in enumerate(actors):self.place(w,a,origin,100+n*100)
  self.cast(f,w,e,POJUN);gains=[];factors=[];real=bridge.finish;math=bridge.bind_math
  def end(p,*args,**kw):
   result=real(p,*args,**kw)
   if p.issued['skill']in(11150403,11150404):gains.append(result.changes.get(9,p.facts['powers'][9])[0]-p.facts['powers'][9][0])
   return result
  def values(v,**kw):m=math(v,**kw);factors.append(m.damage_factor);return m
  with patch.object(bridge,'finish',end),patch.object(bridge,'bind_math',values):self.pump(f,w,3)
  self.assertEqual(len(self.hits(f,POJUN)),4);self.assertEqual(gains,[1,1]);self.assertEqual(set(factors),{1.})
 def test_original_range_offset_width_and_layer_with_expanded_fengling(self):
  for stance in(False,True):
   f,w,e,actors,origin=self.ready();a,b=actors
   if stance:self.stance(f,w,e)
   self.place(w,a,origin,1000,420);self.place(w,b,origin,1550,500)
   self.cast(f,w,e,QISHA,901);self.pump(f,w,3);hits=self.hits(f,QISHA)
   self.assertEqual([h['actor']for h in hits],[a,a,b]if stance else[])
  for x,y,z,layer in((-101,0,0,0),(100,601,0,0),(1601,0,0,0),(100,0,301,0),(100,0,0,1)):
   f,w,e,actors,origin=self.ready();self.stance(f,w,e);a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,x,y,z,layer)
   self.cast(f,w,e,QISHA,901);self.pump(f,w,3);self.assertEqual([h['actor']for h in self.hits(f,QISHA)],[a,a]);self.doCleanups()
 def test_each_phase_actual_facing_and_new_spawn_not_in_paid_generation(self):
  import math
  f,w,e,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,0,400);self.place(w,b,origin,501,0)
  self.cast(f,w,e,QISHA,direction=math.pi/2);self.pump(f,w,3);self.assertEqual([h['actor']for h in self.hits(f,QISHA)],[a,a])
  f,w,e,actors,origin=self.ready();a,b=actors
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  self.cast(f,w,e,QISHA);self.step(f,w);w.state['mobs'][b]['generation']+=1;self.pump(f,w,3)
  self.assertEqual([h['actor']for h in self.hits(f,QISHA)],[a,a])
 def test_public_failed_stage_rolls_back_whole_batch_rng_and_resource_then_once(self):
  f,w,e,actors,origin=self.ready()
  for n,a in enumerate(actors):self.place(w,a,origin,100+n*100)
  self.cast(f,w,e,QISHA);self.pump(f,w,.5);f.f.clock.now+=.36;raw=f.skills.poll_replies()
  before=copy.deepcopy((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Huanling public Store')):w.accepted(raw)
  self.assertEqual((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;w.accepted(raw);self.assertEqual(len(self.hits(f,QISHA)),2);self.assertEqual(f.effect.powers[9][0],before[4][9][0]+1)
  after=copy.deepcopy((w.state,e.state,w.rng.getstate(),f.effect.powers));w.accepted(raw);self.assertEqual((w.state,e.state,w.rng.getstate(),f.effect.powers),after)
 def test_one_hit_one_miss_recovers_one_based_on_actual_positive_hit_set(self):
  f,w,e,actors,origin=self.ready();a,b=actors
  for n,actor in enumerate(actors):self.place(w,actor,origin,100+n*100)
  w.state['mobs'][a]['original_definition']['attributes']['nLevel']=200;w.rng.seed(2)
  self.cast(f,w,e,QISHA);self.pump(f,w,.5);before=f.effect.powers[9][0];self.step(f,w,.36)
  self.assertEqual(w.state['mobs'][a]['hp'][0],700000);self.assertLess(w.state['mobs'][b]['hp'][0],700000);self.assertEqual(f.effect.powers[9][0],before+1)


if __name__=='__main__':unittest.main()
