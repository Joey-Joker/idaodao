"""正式文心选择→真实172/阵内施法/原Store，临时角色。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import pump

QISHA=11001810;POJUN=11001820;ASH=11008005


class ShaolinFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=2):
  p=quote(dict(actor_id=fixture.ACTOR,career=6,level=200),project(self.profiles[6]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,z/2,l))
  return f,e
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def test_original_fusion_cd_and_actual_ash_reduction_and_no_idle_damage(self):
  from native_skill_cooldowns import binding
  for serial,root,seconds in((2,QISHA,12),(15,POJUN,25)):
   f,e=self.ready(serial);key=(binding(ASH)or{}).get('cd_id',ASH);f.r.cooldowns[key]=130
   self.cast(f,e,root);self.assertEqual(f.r.cooldowns[root],100+seconds);self.assertEqual(f.r.cooldowns[key],119)
   self.assertFalse({11001800,11006001}&set(e.profile['skills']))
   hp=f.r.boss['hp'];pump(f,.1);self.assertEqual(f.r.boss['hp'],hp)
 def test_actual_cast_inside_field_resonates_and_respects_one_second_limit(self):
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
  hp=f.r.boss['hp'];self.cast(f,e,11003101,901)
  self.assertLess(f.r.boss['hp'][0],hp[0]);first=f.r.boss['hp'];self.cast(f,e,11001001,902)
  self.assertEqual(f.r.boss['hp'],first)
  pump(f,.9);first=f.r.boss['hp'];f.clock.now=101.2
  self.cast(f,e,11001001,903);self.assertLess(f.r.boss['hp'][0],first[0])
 def test_king_local_original_nu_stance_real_delayed_impact(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready(15);self.cast(f,e,11015001,899);pump(f,.1);hp=f.r.boss['hp'];seen=[];real=bridge.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):
   self.cast(f,e,POJUN);self.assertEqual(e.pending['plan']['stages'][0]['delay'],600)
   pump(f,.5);self.assertEqual(f.r.boss['hp'],hp);pump(f,.2)
  self.assertLess(f.r.boss['hp'][0],hp[0]);self.assertEqual(set(seen),{1.5})
  self.assertNotIn(11006001,e.profile['skills'])
 def test_failed_resonance_cast_keeps_hp_rng_trigger_clock_and_cd_then_retry(self):
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Zhuxie resonance Store')):f.route(11003101,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.cast(f,e,11003101,902)
  self.assertLess(f.r.boss['hp'][0],before[3]['hp'][0])
  self.assertEqual(e.state['career_semantics']['6']['statuses']['zhuxie_field']['pulses'],1)
 def test_initial_store_failure_keeps_ash_cd_and_no_field(self):
  from native_skill_cooldowns import binding
  f,e=self.ready();key=binding(ASH)['cd_id'];f.r.cooldowns[key]=130
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('Zhuxie initial Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
 def test_outside_caster_and_expired_field_do_not_resonate_and_no_old_immunity(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  for mode in('outside','expired'):
   f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
   if mode=='outside':
    x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+501,y,z,l)
   else:f.clock.now=106.01
   hp=f.r.boss['hp'];self.cast(f,e,11003101,901);self.assertEqual(f.r.boss['hp'],hp)
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
  self.assertGreater(CurrentDescriptionTests().attack(f,e).damage_remaining,0)
 def test_six_second_end_does_not_allow_prepared_resonance_to_pay_late(self):
  import native_career_cast_bridge as bridge
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1);f.clock.now=105.9
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.cooldowns));real=bridge.prepare_commit
  def expire(*args,**kw):f.clock.now=106.01;return real(*args,**kw)
  with patch.object(bridge,'prepare_commit',expire):f.route(11003101,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.cooldowns),before)
 def test_separation_removes_field_and_preserves_learned_original_skills(self):
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
  p=quote(dict(actor_id=e.actor,career=6,level=200),e.profile,
   dict(version=1,selected_serial=15,backup=[]),dict(action='separate',serial=15,op=1))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;hp=f.r.boss['hp'];self.cast(f,e,11003101,901)
  self.assertEqual(f.r.boss['hp'],hp);self.assertNotIn(POJUN,e.data['entries'])
  self.assertTrue({11001800,11006001}<=set(e.profile['skills']))
 def test_no_autonomous_pulse_and_empty_cast_still_consumes_one_second_trigger(self):
  import native_career_tick_owner as tick
  f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1);hp=f.r.boss['hp'];f.clock.now=101.1
  tick.commit(tick.prepare(e));self.assertEqual(f.r.boss['hp'],hp)
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+600,y,z,l),wire=(x+600,y,z/2,l))
  self.cast(f,e,11003101,901);self.assertEqual(f.r.boss['hp'],hp)
  self.assertEqual(e.state['career_semantics']['6']['statuses']['zhuxie_field']['pulses'],1)
  f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,z/2,l));self.cast(f,e,11001001,902)
  self.assertEqual(f.r.boss['hp'],hp)
 def test_stance_does_not_resonate_and_no_old_selected_array_extra_damage(self):
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  import native_career_action_owner as actions
  f,e=self.ready(15);p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[11001009],deco_ids=expand_groups([11001009]))
  f.skills.update_profile(enhance_profile(p));f.c.profile=e.profile
  self.cast(f,e,POJUN);pump(f,.1);hp=f.r.boss['hp'];self.cast(f,e,11015001,901);self.assertEqual(f.r.boss['hp'],hp)
  factors=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);factors.append(m.damage_factor);return m
  with patch.object(actions,'bind_modifiers',capture):self.cast(f,e,11010000,902)
  self.assertEqual(factors,[3]);self.assertNotIn('array',e.state['career_semantics']['6']['statuses'])
 def test_wusheng_qisha_nonplayer_bonus_applies_to_resonance_once(self):
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  import native_career_action_owner as actions
  f,e=self.ready(15);p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[11013012],deco_ids=expand_groups([11013012]))
  f.skills.update_profile(enhance_profile(p));f.c.profile=e.profile
  self.cast(f,e,11013002,899);pump(f,.1);self.cast(f,e,POJUN);pump(f,.7)
  factors=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);factors.append(m.damage_factor);return m
  with patch.object(actions,'bind_modifiers',capture):self.cast(f,e,11010000,901)
  self.assertEqual(factors,[3*1.3])
 def test_current_paid_zen_drives_resonance_hit_or_crit_passive_once(self):
  import native_career_action_owner as actions
  for stance in('ya','nu'):
   f,e=self.ready(15);self.cast(f,e,POJUN);pump(f,.1)
   if stance=='nu':self.cast(f,e,11015001,899);pump(f,.1)
   f.effect.powers[9]=(40,100);seen=[];real=actions.bind_modifiers
   def capture(v,**kw):
    m=real(v,**kw);seen.append((m.hit_add,m.crit_add));return m
   with patch.object(actions,'bind_modifiers',capture):self.cast(f,e,11003101 if stance=='ya'else 11010000,901)
   self.assertEqual(f.effect.powers[9],(50,100))
   self.assertEqual(seen,[(.05,0)]if stance=='ya'else[(0,.05)])


class ShaolinFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=2):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  p=quote(dict(actor_id=e.actor,career=6,level=200),project(self.profiles[6]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;f.c.npcs.scene='a'*32;f.f.spawn()
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(w)
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0})
  state=copy.deepcopy(w.store.state);state.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(state)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  return f,w,e,sorted(w.state['mobs']),tuple(f.f.terrain.pos)
 def place(self,w,a,origin,x,y=0,layer=None):
  q=(origin[0]+x,origin[1]+y,origin[2],origin[3]if layer is None else layer)
  w.state['mobs'][a].update(physical_position=q,wire_position=(q[0],q[1],q[2]/2,q[3]))
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def answer(self,w,p):
  for req in p.job.requests:
   if req.ticket:w.terrain.results[req.ticket]=dict(scene=p.job.authority.scope[2],points=[dict(**pt,ok=True,
    physical_z=req.target.physical[2],wire_z=req.target.physical[2]/2,z_factor=2)for pt in req.points])
 def test_qisha_real_gather_waits_ground_and_commit_before_npc_move(self):
  f,w,e,actors,origin=self.ready()
  for i,a in enumerate(actors):self.place(w,a,origin,200+100*i)
  self.cast(f,e,QISHA);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,w.state,w.store.state));w.accepted(raw)
  self.assertEqual((e.state,w.state,w.store.state),before)
  bridge=next(iter(e._career_target_motion_bridges.values()));p=next(iter(bridge.rows.values()))['pending']
  self.assertEqual(len(p.job.requests),2)
  self.assertTrue(all((req.points[-1]['x'],req.points[-1]['y'])==origin[:2]for req in p.job.requests))
  self.answer(w,p);retry=f.skills.poll_replies();w.accepted(retry)
  self.assertTrue(e.state['career_semantics']['6']['statuses']['zhuxie_field']['gathered'])
  self.assertTrue([v for k,v in f.events if k=='career_target_motion_committed'])
  for a in actors:
   self.assertEqual(w.state['mobs'][a]['hp'],(700000,700000))
  after=copy.deepcopy((e.state,w.state,w.store.state));w.accepted(retry);self.assertEqual((e.state,w.state,w.store.state),after)
 def test_actual_resonance_circle_hit_each_enemy_once_excludes_layer_and_distance(self):
  for mode,count in(('boundary',2),('outside',1),('layer',1)):
   f,w,e,actors,origin=self.ready(15);a,b=actors;self.place(w,a,origin,100)
   self.place(w,b,origin,500 if mode=='boundary'else 501 if mode=='outside'else 100,layer=1 if mode=='layer'else None)
   self.cast(f,e,POJUN);w.accepted(f.skills.poll_replies());self.cast(f,e,11003101,901)
   changed=[a for a in actors if w.state['mobs'][a]['hp'][0]<700000]
   self.assertEqual(len(changed),count,f.events[-5:])
   field=e.state['career_semantics']['6']['statuses']['zhuxie_field'];self.assertEqual(field['pulses'],1)
 def test_gather_store_failure_keeps_target_pose_and_flag_then_actual_retry(self):
  f,w,e,actors,origin=self.ready();self.cast(f,e,QISHA);raw=f.skills.poll_replies();w.accepted(raw)
  bridge=next(iter(e._career_target_motion_bridges.values()));p=next(iter(bridge.rows.values()))['pending'];self.answer(w,p)
  retry=f.skills.poll_replies();before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Zhuxie gather Store')):w.accepted(retry)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;w.accepted(f.skills.poll_replies())
  self.assertTrue(e.state['career_semantics']['6']['statuses']['zhuxie_field']['gathered'])
  self.assertTrue([v for k,v in f.events if k=='career_target_motion_committed'])
 def test_gather_does_not_move_immune_outside_or_refreshed_hostile(self):
  for mode in('immune','armor','armor_alias','outside','layer','refresh'):
   f,w,e,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,200)
   if mode=='immune':w.state['mobs'][b]['control_immune']=True
   elif mode=='armor':w.state['mobs'][b]['super_armor']=True
   elif mode=='armor_alias':w.state['mobs'][b]['superarmor']=True
   elif mode=='outside':self.place(w,b,origin,501)
   elif mode=='layer':self.place(w,b,origin,200,layer=1)
   self.cast(f,e,QISHA)
   if mode=='refresh':w.state['mobs'][b]['generation']+=1
   raw=f.skills.poll_replies();w.accepted(raw)
   bridge=next(iter(e._career_target_motion_bridges.values()));pending=list(bridge.rows.values())
   if pending:self.answer(w,pending[0]['pending']);w.accepted(f.skills.poll_replies())
   events=[v for k,v in f.events if k=='career_target_motion_committed']
   self.assertTrue(events,f.events[-6:]);changed=w.state['mobs'][b]
   self.assertEqual(changed['physical_position'][0],origin[0]+(501 if mode=='outside'else 200))
   self.assertNotIn(b,{row['target']for event in events for row in event['handled']if row['target']not in {s.get('actor')for s in event['skipped']}})
 def test_public_resonance_lethal_counts_original_deaths_once_and_failed_store_rolls_back(self):
  f,w,e,actors,origin=self.ready(15);self.cast(f,e,POJUN);w.accepted(f.skills.poll_replies())
  for actor in actors:w.state['mobs'][actor]['hp']=(1,700000)
  before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Zhuxie public resonance Store')):f.route(11003101,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate()),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.cast(f,e,11003101,902)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]==0 for a in actors))
  after=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate()));f.route(11003101,902)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate()),after)
 def test_unselected_qisha_gathers_real_hostiles_and_failed_ground_never_moves_them(self):
  from static.world_mobs.test_world_mob_runtime import request
  f,w,e,actors,origin=self.ready();raw=request(QISHA,900,0,actor=e.actor,direction=0)
  self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);w.accepted(f.skills.poll_replies())
  bridge=next(iter(e._career_target_motion_bridges.values()));p=next(iter(bridge.rows.values()))['pending'];self.answer(w,p)
  for req in p.job.requests:
   if req.ticket:w.terrain.results[req.ticket]['points'][-1]['ok']=False
  before={a:w.state['mobs'][a]['physical_position']for a in actors};w.accepted(f.skills.poll_replies())
  self.assertEqual({a:w.state['mobs'][a]['physical_position']for a in actors},before)
  self.assertTrue([v for k,v in f.events if k=='career_target_motion_unexecuted'])
 def test_field_expiry_while_gather_ground_pending_does_not_move_npcs(self):
  f,w,e,actors,origin=self.ready();self.cast(f,e,QISHA);raw=f.skills.poll_replies();w.accepted(raw)
  bridge=next(iter(e._career_target_motion_bridges.values()));p=next(iter(bridge.rows.values()))['pending'];self.answer(w,p)
  before={a:w.state['mobs'][a]['physical_position']for a in actors};f.f.clock.now=106.01;w.accepted(f.skills.poll_replies())
  self.assertEqual({a:w.state['mobs'][a]['physical_position']for a in actors},before)
  self.assertFalse([v for k,v in f.events if k=='career_target_motion_committed'])


class ShaolinFusionTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics import test_career_team_effects as teams
  teams.TeamEffectTests.setUpClass();cls.profiles=load_profiles(200)
 def peer(self,*args,**kwargs):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  return TeamEffectTests.peer(self,*args,**kwargs)
 def ready(self):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  TeamEffectTests.ready(self,group=11013012,source_career=6,career=6)
  f,w,e=self.target
  p=quote(dict(actor_id=e.actor,career=6,level=200),project(self.profiles[6]),{},dict(action='merge',serial=15,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  self.send(*self.source,11013002,899);self.source[1].c.team.refresh_effects()
  self.send(f,w,e,POJUN,900);return f,w,e
 def send(self,f,w,e,root,flow):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,w.boss['actor'],actor=e.actor,direction=0);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def test_real_peer_wusheng_qisha_bonuses_on_resonance_and_leave_removes_them(self):
  import native_career_action_owner as actions
  for leave in(False,True):
   f,w,e=self.ready()
   if leave:self.registry.leave(self.source[1].c.team.lease)
   seen=[];real=actions.bind_modifiers
   def capture(v,**kw):
    m=real(v,**kw);seen.append((m.damage_factor,m.external_attack_factor));return m
   with patch.object(actions,'bind_modifiers',capture):self.send(f,w,e,11003101,901)
   self.assertEqual(seen,[(3,1)]if leave else[(3*1.3,1.2)])
   self.doCleanups()
 def test_peer_leave_after_resonance_quote_rejects_whole_payment(self):
  import native_career_action_owner as actions
  f,w,e=self.ready();before=copy.deepcopy((e.state,w.store.state,w.boss,w.cooldowns,f.effect.powers));real=actions.validate
  def revoke(p,**kw):
   if any('zhuxie_team_sources'in q['damage_plan']for q in p.quotes):self.registry.leave(self.source[1].c.team.lease)
   return real(p,**kw)
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(11003101,901,w.boss['actor'],actor=e.actor,direction=0);self.assertIsNone(w.preflight(0x172,raw))
  with patch.object(actions,'validate',revoke):w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertFalse(e.last_result['accepted']);self.assertIn('team source changed',e.last_result['reason'])
  self.assertEqual((e.state,w.store.state,w.boss,w.cooldowns,f.effect.powers),before)


if __name__=='__main__':unittest.main()
