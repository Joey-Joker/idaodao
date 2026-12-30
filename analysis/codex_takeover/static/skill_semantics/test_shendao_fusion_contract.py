"""神刀文心真实选择→正常172/命中/入伤/临时Store。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_shendao_description_contract as current
import native_shendao_mechanics as sd

QISHA=19300001;POJUN=19030510


class ShendaoFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=9,groups=(),roles=False):
  p=project(self.profiles[8])
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
  p=quote(dict(actor_id=fixture.ACTOR,career=8,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.r)
  f.r.boss.update(super_armor=False,control_immune=False)
  if roles:
   from native_roles import Roles
   from pathlib import Path
   f.c.role=dict(actor_id=e.actor,career=8)
   f.c.roles=Roles(fixture.CORE/'player_speed_candidate.dat',Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  return f,e
 cast=current.ShendaoDescriptionTests.cast
 pump=current.ShendaoDescriptionTests.full_pump
 def test_qisha_full_actual_activation_resources_status_no_undescribed_hp(self):
  f,e=self.ready();f.effect.powers[9]=(0,100);hp=f.r.boss['hp'];self.cast(f,e,QISHA,900);self.pump(f,.1)
  self.assertEqual(f.effect.powers[9],(20,100));self.assertEqual(f.r.boss['hp'],hp)
  self.assertEqual(f.r.cooldowns[QISHA],160);self.assertEqual(e.state['career_semantics']['8']['statuses']['canghai']['until'],115)
  self.assertFalse({sd.CANGHAI,sd.TIANJIANG}&set(e.profile['skills']))
 def test_pojun_actual_eight_body_and_one_finisher_with_original_cd(self):
  f,e=self.ready(22);self.cast(f,e,POJUN,900)
  self.assertEqual(len(e.pending['plan']['stages']),9);self.assertEqual(f.r.cooldowns[POJUN],190)
  for _ in range(10):self.pump(f,.4)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN]
  self.assertEqual(len(hits),9,f.events[-6:]);self.assertTrue(all(h['damage']>0 for h in hits))
 def test_qisha_real_eagle_two_second_gate_and_nonplayer_damage_passive(self):
  import native_career_phase_bridge as bridge,native_career_action_owner as actions
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,1.1);primary=[];extras=[];real=bridge.bind_math;derived=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);primary.append((m.damage_factor,m.external_attack_factor));return m
  def extra(v,**kw):
   m=derived(v,**kw);extras.append((m.damage_factor,m.external_attack_factor));return m
  with patch.object(bridge,'bind_math',capture),patch.object(actions,'bind_modifiers',extra):
   self.cast(f,e,sd.YINGJI,901);self.pump(f,.3)
   self.cast(f,e,sd.LANGZI,902);self.pump(f,.3)
  self.assertTrue(primary);self.assertEqual(set(primary),{(1.2,1.1)})
  self.assertEqual(extras,[(1.2,1.1)],f.events[-8:])
  f.clock.advance(2);self.cast(f,e,sd.XIAO,903);self.pump(f,.3)
  added=[v for k,v in f.events if k=='career_description_phase_committed'and any(a.get('feature')=='tianya.eagle'for a in v.get('unexecuted',()))]
  self.assertFalse(added)
 def test_qisha_all_four_empowerments_keep_original_manual_inputs_and_source(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.1)
  self.cast(f,e,sd.YINGJI,901);plan=e.pending['plan'];self.assertTrue(plan['stages'][0]['_current_shendao_description_hold'])
  self.pump(f,.5);self.cast(f,e,sd.LANGZI,902);self.assertTrue(e.pending['plan']['stages'][0]['_current_shendao_description_hold'])
  self.pump(f,.5);self.cast(f,e,sd.ZHAN,903)
  self.assertEqual(e.pending['plan']['stages'][0]['row']['_shendao_description_range']['add_cm'],2000)
  self.pump(f,.9);self.cast(f,e,sd.KUANG,904);self.pump(f,2)
  self.assertTrue([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==sd.KUANG])
 def test_qisha_does_not_stack_old_canghai_pojun_or_qisha_forms(self):
  import native_career_phase_bridge as bridge
  for group in(19030101,19030201):
   f,e=self.ready(groups=(group,));self.cast(f,e,QISHA,900);self.pump(f,.1);seen=[];real=bridge.bind_math
   def capture(v,**kw):
    m=real(v,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,sd.FENGHUO,901);self.pump(f,3.5)
   self.assertEqual(set(seen),{1.2});self.assertNotIn('windfire',e.state['career_semantics']['8']['statuses'])
 def test_pojun_actual_incoming_increases_only_finisher_and_does_not_cancel_hp(self):
  import native_career_phase_bridge as bridge
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  f,e=self.ready(22);self.cast(f,e,POJUN,900);quote=CurrentDescriptionTests().attack(f,e)
  self.assertGreater(quote.damage_remaining,0);self.assertEqual(quote.damage_remaining,quote.original_damage)
  self.assertEqual(e.state['career_semantics']['8']['statuses']['tianya_spin']['received'],1)
  seen=[];real=bridge.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.pump(f,4)
  self.assertEqual({round(v,6)for v in seen},{1,3.6})
  self.assertNotIn('tianya_spin',e.state['career_semantics']['8']['statuses'])
 def test_pojun_failed_incoming_keeps_hit_count_hp_rng_and_retries(self):
  f,e=self.ready(22);self.cast(f,e,POJUN,900);f.r.rng.seed(1)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.rng.getstate()))
  with patch.object(f.store,'_commit',side_effect=OSError('Tianya incoming Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.rng.getstate()),before)
  f.r._attack(f.f.terrain.point);self.assertEqual(e.state['career_semantics']['8']['statuses']['tianya_spin']['received'],1)
 def test_qisha_real_fenghuo_continuation_after_duan_can_proc_later_eagle(self):
  import native_career_action_owner as actions
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.1);f.effect.powers[9]=(100,100)
  self.cast(f,e,sd.FENGHUO,901);self.pump(f,.5);self.cast(f,e,sd.DUAN,902)
  seen=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);seen.append((kw['root'],m.damage_factor));return m
  with patch.object(actions,'bind_modifiers',capture):self.pump(f,3)
  self.assertTrue(any(root==sd.FENGHUO and factor==1.2 for root,factor in seen),f.events[-8:])
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_pojun_real_speed_packet_and_finished_or_other_skill_restores_it(self):
  import native_career_speed_owner as speed
  for cancel in(False,True):
   f,e=self.ready(22,roles=True);out=self.cast(f,e,POJUN,900)
   sent=[v for k,v in f.events if k=='career_speed_committed'];self.assertEqual(sent[-1]['effective'][0],750)
   if cancel:self.cast(f,e,sd.XIAO,901);self.pump(f,.2)
   else:self.pump(f,4)
   sent=[v for k,v in f.events if k=='career_speed_committed'];self.assertEqual(sent[-1]['effective'][0],500)
   self.assertNotIn('tianya_spin',e.state['career_semantics']['8']['statuses'])
 def test_initial_and_eagle_phase_store_failure_no_resources_hp_or_cooldown_leak(self):
  f,e=self.ready();f.effect.powers[9]=(0,100);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('Tianya initial Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  self.cast(f,e,QISHA,901);self.pump(f,.1);self.cast(f,e,sd.YINGJI,902)
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  raw=ShenweiDescriptionTests.next_default(self,f,e);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Tianya eagle Store'))as commit:f.r.accepted([raw])
  commit.assert_called_once()
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);f.r.accepted([raw]);after=copy.deepcopy((e.state,f.r.boss,f.effect.powers));f.r.accepted([raw])
  self.assertEqual((e.state,f.r.boss,f.effect.powers),after)
  self.assertGreater(e.state['career_semantics']['8']['statuses']['canghai']['eagle_next'],f.clock())
 def test_qisha_passive_regeneration_doubles_and_expiry_restores(self):
  import native_career_tick_owner as tick
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.1);f.effect.powers[9]=(0,100);f.r.boss['aggro']=True
  f.clock.now=101.1;tick.commit(tick.prepare(e));f.clock.advance(1.1);tick.commit(tick.prepare(e));self.assertEqual(f.effect.powers[9],(6,100))
  f.clock.now=115.1;tick.commit(tick.prepare(e));f.effect.powers[9]=(0,100);f.clock.advance(1.1);tick.commit(tick.prepare(e))
  self.assertEqual(f.effect.powers[9],(3,100))
 def test_separation_revokes_qisha_benefits_and_restores_original_roots(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.1)
  p=quote(dict(actor_id=e.actor,career=8,level=200),e.profile,
   dict(version=1,selected_serial=9,backup=[]),dict(action='separate',serial=9,op=1))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  self.assertNotIn('canghai',e.state['career_semantics']['8']['statuses']);self.assertNotIn(QISHA,e.data['entries'])
  self.assertTrue({sd.CANGHAI,sd.TIANJIANG}<=set(e.profile['skills']))
 def test_pojun_cancellation_clears_speed_and_no_later_finisher(self):
  f,e=self.ready(22,roles=True);self.cast(f,e,POJUN,900);self.pump(f,.45)
  count=len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN]);self.cast(f,e,sd.XIAO,901);self.pump(f,4)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN]),count)
  self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN])
 def test_expired_eagle_source_cannot_commit_quoted_followup(self):
  import native_career_action_owner as actions
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,e=self.ready();self.cast(f,e,QISHA,900);self.pump(f,.1);f.clock.now=114.6;self.cast(f,e,sd.XIAO,901)
  raw=ShenweiDescriptionTests.next_default(self,f,e);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate()));real=actions.validate
  def expire(p,**kw):
   if any(q['damage_plan']['source_career_root']==sd.XIAO for q in p.quotes):f.clock.now=115.01
   return real(p,**kw)
  with patch.object(actions,'validate',expire):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate()),before)
 def test_pojun_final_store_failure_keeps_received_bonus_and_speed_until_retry(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  f,e=self.ready(22,roles=True);self.cast(f,e,POJUN,900);CurrentDescriptionTests().attack(f,e)
  f.r.accepted(f.skills.poll_replies())
  for _ in range(7):f.clock.advance(.37501);f.r.accepted(f.skills.poll_replies())
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN]),8)
  f.clock.advance(.37501);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate()))
  with patch.object(f.store,'_commit',side_effect=OSError('Tianya finisher Store')):f.r.accepted(raw)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate()),before)
  self.assertEqual(e.state['career_semantics']['8']['statuses']['tianya_spin']['received'],1)
  f.clock.advance(.31);retry=f.skills.poll_replies();f.r.accepted(retry)
  self.assertNotIn('tianya_spin',e.state['career_semantics']['8']['statuses'])
  self.assertEqual([v for k,v in f.events if k=='career_speed_committed'][-1]['effective'][0],500)
  after=copy.deepcopy((e.state,f.r.boss));f.r.accepted(retry);self.assertEqual((e.state,f.r.boss),after)
 def test_pojun_four_second_deadline_never_replays_late_pending_damage(self):
  f,e=self.ready(22);self.cast(f,e,POJUN,900);f.clock.now=104.1;hp=f.r.boss['hp'];self.pump(f,.2)
  self.assertEqual(f.r.boss['hp'],hp);self.assertFalse([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN])
 def test_real_common_roll_atomic_spin_and_speed_cancel_after_failed_payment(self):
  from native_offline_learning import decorate_profile
  import native_career_speed_owner as speed
  f,e=self.ready(22,roles=True);f.skills.update_profile(decorate_profile(e.profile));f.c.profile=e.profile
  self.cast(f,e,POJUN,900);self.pump(f,.1);before=copy.deepcopy((e.state,f.store.state,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Tianya roll Store')):failed=f.route(1107001,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse([p for p in failed if len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11])
  packets=f.route(1107001,902);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertNotIn('tianya_spin',e.state['career_semantics']['8']['statuses'])
  self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==POJUN])
  speeds=[speed.decode(p)['walk']for p in packets if len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11]
  self.assertEqual(speeds,[500]);count=len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN])
  self.pump(f,4);self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==POJUN]),count)


class ShendaoFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=22):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  p=quote(dict(actor_id=e.actor,career=8,level=200),project(self.profiles[8]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0})
  d=copy.deepcopy(w.store.state);d.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(d)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000);mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes']['nMAX_HP']=700000
  return f,w,e,sorted(w.state['mobs']),tuple(f.f.terrain.pos)
 def cast(self,f,w,e,root,flow=900,target=0):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,target,actor=e.actor,direction=0);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def place(self,w,actor,origin,x,y=0,layer=None):
  p=(origin[0]+x,origin[1]+y,origin[2],origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=p,wire_position=(p[0],p[1],p[2]/2,p[3]))
 def step(self,f,w,seconds=0):f.f.clock.now+=seconds;return w.accepted(f.skills.poll_replies())
 def hits(self,f,root):return[v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def test_spin_body_all_around_and_finisher_only_front_once(self):
  f,w,e,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,300);self.place(w,b,origin,-300)
  self.cast(f,w,e,POJUN);self.step(f,w)
  for _ in range(8):self.step(f,w,.37501)
  self.assertEqual(len(self.hits(f,POJUN)),17,f.events[-5:])
  self.assertEqual([v['actor']for v in self.hits(f,POJUN)].count(a),9)
  self.assertEqual([v['actor']for v in self.hits(f,POJUN)].count(b),8)
 def test_qisha_multi_target_phase_only_one_eagle_and_no_original_activation_damage(self):
  import native_career_action_owner as actions
  f,w,e,actors,origin=self.ready(9);self.cast(f,w,e,QISHA);self.step(f,w)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]==700000 for a in actors))
  seen=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);seen.append((kw['target'],m.damage_factor));return m
  with patch.object(actions,'bind_modifiers',capture):
   self.cast(f,w,e,sd.YINGJI,901,actors[0]);self.step(f,w);self.step(f,w,.25)
  self.assertEqual(len(seen),1);self.assertEqual(seen[0][1],1.2)
  self.assertEqual(len(self.hits(f,sd.YINGJI)),3)
 def test_public_phase_store_failure_preserves_all_hp_rng_then_retries_once(self):
  f,w,e,actors,origin=self.ready();self.cast(f,w,e,POJUN);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Tianya public Store')):w.accepted(raw)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();w.accepted(retry);self.assertEqual(len(self.hits(f,POJUN)),2)
  after=copy.deepcopy((e.state,w.state,w.rng.getstate()));w.accepted(retry);self.assertEqual((e.state,w.state,w.rng.getstate()),after)
 def test_public_spin_500_boundary_layers_and_initial_generation_lock(self):
  for mode in('boundary','outside','layer','refresh'):
   f,w,e,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,100);self.place(w,b,origin,500)
   self.cast(f,w,e,POJUN)
   if mode=='outside':self.place(w,b,origin,501)
   elif mode=='layer':self.place(w,b,origin,100,layer=1)
   elif mode=='refresh':w.state['mobs'][b]['generation']+=1
   self.step(f,w);self.assertEqual({v['actor']for v in self.hits(f,POJUN)},{a,b}if mode=='boundary'else{a})
 def test_qisha_eagle_is_not_triggered_by_actual_miss_or_after_buff_expires(self):
  import native_career_phase_bridge as bridge,native_career_action_owner as actions
  from dataclasses import replace
  f,w,e,actors,origin=self.ready(9);self.cast(f,w,e,QISHA);self.step(f,w)
  quoted=bridge.quote_player;seen=[];extra=actions.bind_modifiers
  def miss(p,*args,**kw):
   args=list(args);args[2]=replace(args[2],level=1,stats=replace(args[2].stats,hit_rate=0))
   return quoted(p,*args,**kw)
  def capture(v,**kw):seen.append(v);return extra(v,**kw)
  # 实际原命中公式低等级/低命中测试，原随机数不伪造命中结果。
  w.rng.seed(20)
  with patch.object(bridge,'quote_player',miss),patch.object(actions,'bind_modifiers',capture):
   self.cast(f,w,e,sd.YINGJI,901,actors[0]);self.step(f,w);self.step(f,w,.25)
  positives=sum(v['damage']>0 for v in self.hits(f,sd.YINGJI))
  self.assertEqual(positives,0,self.hits(f,sd.YINGJI));self.assertFalse(seen)
  f.f.clock.now=115.1
  with patch.object(actions,'bind_modifiers',capture):self.cast(f,w,e,sd.XIAO,902,actors[0]);self.step(f,w);self.step(f,w,.3)
  self.assertFalse(seen)
 def test_qisha_global_damage_and_passive_apply_to_original_zhuo_area_once(self):
  import native_career_action_owner as actions
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  f,w,e,actors,origin=self.ready(9);p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[19112300],deco_ids=expand_groups([19112300]))
  f.skills.update_profile(enhance_profile(p));f.c.profile=e.profile;self.cast(f,w,e,QISHA);self.step(f,w)
  seen=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);seen.append((m.damage_factor,m.external_attack_factor));return m
  with patch.object(actions,'bind_modifiers',capture):
   self.cast(f,w,e,sd.ZHUO,901,actors[0]);self.step(f,w);self.step(f,w,.3)
  self.assertEqual(seen,[(1.2,1.1),(1.2,1.1)])


class ShendaoFusionTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics import test_career_team_effects as teams
  teams.TeamEffectTests.setUpClass();cls.profiles=load_profiles(200)
 def peer(self,*args,**kw):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  return TeamEffectTests.peer(self,*args,**kw)
 def ready(self):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  TeamEffectTests.ready(self,source_career=8,career=1);f,w,e=self.source
  p=quote(dict(actor_id=e.actor,career=8,level=200),project(self.profiles[8]),{},dict(action='merge',serial=9,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  for f,w,e in(self.source,self.target):
   x,y,z,l=w.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  self.send(self.source,QISHA,900);w=self.source[1];w.c.team.refresh_effects()
 def send(self,peer,root,flow):
  from static.world_mobs.test_world_mob_runtime import request
  f,w,e=peer;raw=request(root,flow,w.boss['actor'],actor=e.actor,direction=0);pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def test_real_peer_critical_damage_buff_and_leave_expiry_radius(self):
  import native_career_phase_bridge as bridge
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  for mode in('active','leave','expiry','outside'):
   self.ready();sf,sw,se=self.source;f,w,e=self.target
   if mode=='leave':self.registry.leave(sw.c.team.lease)
   elif mode=='expiry':TeamEffectTests.advance(self,15.1)
   elif mode=='outside':x,y,z,l=sf.f.terrain.point;sf.f.terrain.point=(x+2001,y,z,l);sw.c.team.refresh_effects()
   seen=[];real=bridge.bind_math
   def capture(v,**kw):
    m=real(v,**kw);seen.append(m.crit_damage_add);return m
   with patch.object(bridge,'bind_math',capture):self.send(self.target,16108001,901);current.ShendaoDescriptionTests.full_pump(self,f,.1)
   self.assertTrue(seen);self.assertEqual(set(seen),{.1}if mode=='active'else{0});self.doCleanups()
 def test_peer_leave_after_actual_quote_rejects_damage_before_store(self):
  import native_career_phase_bridge as bridge
  self.ready();f,w,e=self.target;self.send(self.target,16108001,901);f.clock.advance(.03);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,w.store.state,w.boss,w.rng.getstate()));real=bridge.finish
  def leave(*args,**kwargs):
   self.registry.leave(self.source[1].c.team.lease);return real(*args,**kwargs)
  with patch.object(bridge,'finish',leave):w.accepted(raw)
  self.assertEqual((e.state,w.store.state,w.boss,w.rng.getstate()),before)


if __name__=='__main__':unittest.main()
