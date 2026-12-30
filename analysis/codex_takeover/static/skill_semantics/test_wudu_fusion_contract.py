"""寄魂摄魄真实融合选择/原172/资源/有限二段，临时Store。"""
import copy,struct,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import pump

QISHA=17150001;POJUN=17150011


class WuduFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=6,group=None):
  p=project(self.profiles[5])
  if group:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=[group],deco_ids=expand_groups([group]));p=enhance_profile(p)
  p=quote(dict(actor_id=fixture.ACTOR,career=5,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close)
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.r)
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.r.rng.seed(1)
  return f,f.skills.entry_skills
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);result=f.skills.wudu_advanced.last_result if root==17104001 else e.last_result
  self.assertTrue(result['accepted'],result);self.assertEqual(result['flow'],flow)
 def statuses(self,e):return e.state['career_semantics']['5']['statuses']
 def test_qisha_actual_entry_fifteen_seconds_and_no_undescribed_initial_damage(self):
  f,e=self.ready();hp=f.r.boss['hp'];self.cast(f,e,QISHA)
  self.assertEqual(len(e.pending['plan']['stages']),1);pump(f,.1)
  self.assertEqual(f.r.boss['hp'],hp)
  self.assertEqual(self.statuses(e)['jihun_enhanced']['until'],115)
  self.assertEqual(self.statuses(e)['jihun_enhanced']['stacks'],0)
  self.assertEqual(f.r.cooldowns[QISHA],155)
 def test_second_actual_stealth_marker_five_seconds_keeps_first_cd(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901)
  self.assertEqual(f.r.cooldowns[QISHA],155);self.assertEqual(self.statuses(e)['stealth']['until'],f.clock()+5)
  self.assertIn(171110,f.skills.wudu_advanced._buffs)
  self.assertNotIn(17111001,e.profile['skills']);self.assertNotIn(17110001,e.profile['skills'])
 def test_ten_actual_hits_accumulate_then_kuang_consumes_and_actual_damage_is_amplified(self):
  import native_career_phase_bridge as bridge
  for full in(False,True):
   with self.subTest(full_shenshi=full):
    f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1)
    for n in range(10):
     self.cast(f,e,17100001,901+n);pump(f,.15);f.clock.advance(.5)
    self.assertEqual(self.statuses(e)['jihun_enhanced']['stacks'],10)
    maximum=f.effect.powers[9][1];f.effect.powers[9]=(maximum if full else maximum-1,maximum)
    seen=[];real=bridge.bind_math
    def capture(v,**kw):
     m=real(v,**kw);seen.append(m.damage_factor);return m
    with patch.object(bridge,'bind_math',capture):self.cast(f,e,17121901,920);pump(f,.2)
    self.assertEqual(self.statuses(e)['jihun_enhanced']['stacks'],0);self.assertTrue(seen)
    for factor in seen:self.assertAlmostEqual(factor,10*1.25*(1.1 if full else 1))
 def test_initial_store_failure_never_grants_status_cd_or_stealth_marker(self):
  f,e=self.ready();before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns,f.skills.wudu_advanced._buffs));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Jihun initial Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns,f.skills.wudu_advanced._buffs),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
 def test_second_store_failure_preserves_lease_then_success_no_third(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);before=copy.deepcopy((e.state,f.store.state,f.skills.wudu_advanced._buffs))
  with patch.object(f.store,'_commit',side_effect=OSError('Jihun stealth Store')):f.route(QISHA,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.skills.wudu_advanced._buffs),before)
  self.cast(f,e,QISHA,902);pump(f,.1);f.route(QISHA,903)
  self.assertTrue(any(k=='dungeon_cast_rejected'and v['flow']==903 and v['reason']=='cooldown'for k,v in f.events))
 def test_stealth_no_old_ghost_immunity_and_real_incoming_removes_marker(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901)
  result=CurrentDescriptionTests().attack(f,e)
  self.assertGreater(result.damage_remaining,0);self.assertNotIn('stealth',self.statuses(e))
  f.skills.poll_replies();self.assertNotIn(171110,f.skills.wudu_advanced._buffs)
 def test_shadow_actual_three_original_coefficients_summed_and_marker_consumed(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  self.cast(f,e,17100001,902);row=e.pending['plan']['stages'][0]['row']
  original=[e.row(s)for s in(17100101,17100201,17100301)]
  unpack=lambda n:struct.unpack('<f',struct.pack('<I',n))[0]
  self.assertEqual(row['words'][25],sum(r['words'][25]for r in original))
  self.assertAlmostEqual(unpack(row['words'][26]),sum(unpack(r['words'][26])for r in original),places=6)
  self.assertNotIn('stealth',self.statuses(e));self.assertNotIn(171110,f.skills.wudu_advanced._buffs)
  pump(f,.2);self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==17100001 for k,v in f.events))
 def test_feique_free_with_zero_resource_and_qisha_landing_refreshes_second(self):
  f,e=self.ready(group=19002200);self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  self.cast(f,e,17104001,902);self.assertEqual(f.effect.powers[9],(0,maximum));pump(f,2)
  self.assertIn('jihun_second',self.statuses(e),f.events[-6:])
  self.cast(f,e,QISHA,903);self.assertIn(171110,f.skills.wudu_advanced._buffs)
  self.assertEqual(f.r.cooldowns[QISHA],155)
 def test_pojun_rejects_npc_and_never_creates_player_effects(self):
  f,e=self.ready(19);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));f.route(POJUN,900)
  self.assertFalse(e.last_result['accepted']);self.assertIn('hostile-player',e.last_result['reason'])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
 def test_qisha_first_needs_explicit_nonplayer_selection_but_second_does_not(self):
  from static.world_mobs.test_world_mob_runtime import request
  f,e=self.ready();raw=request(QISHA,900,0,actor=e.actor)
  self.assertIsNone(f.r.preflight(0x172,raw));f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertFalse(e.last_result['accepted']);self.assertNotIn(QISHA,f.r.cooldowns)
  self.cast(f,e,QISHA,901);pump(f,.1);raw=request(QISHA,902,0,actor=e.actor)
  self.assertIsNone(f.r.preflight(0x172,raw));f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIn(171110,f.skills.wudu_advanced._buffs)
 def test_free_feique_quote_expired_before_store_is_rejected_without_spend(self):
  import native_career_dedicated_bridge as bridge
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);f.effect.powers[9]=(0,f.effect.powers[9][1])
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs,f.r.cooldowns));original=bridge.validate
  def expire(p):f.clock.now=115.01;return original(p)
  with patch.object(bridge,'validate',expire):f.route(17104001,901)
  result=f.skills.wudu_advanced.last_result;self.assertFalse(result['accepted']);self.assertIn('source expired',result['reason'])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs,f.r.cooldowns),before)
 def test_second_expiry_and_failed_incoming_do_not_prematurely_remove_marker(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);expiry=self.statuses(e)['stealth']['until']
  f.r.rng.seed(1);before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs,f.r.rng.getstate()))
  with patch.object(f.store,'_commit',side_effect=OSError('Jihun incoming Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs,f.r.rng.getstate()),before)
  f.clock.now=expiry+.01;f.skills.poll_replies();self.assertNotIn(171110,f.skills.wudu_advanced._buffs)
 def test_quick_refresh_leaves_first_cd_and_new_shadow_internal_cd_is_reset(self):
  f,e=self.ready(group=19002200);self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  self.cast(f,e,17100001,902);pump(f,.1);old=e.state['career_semantics']['5']['counters']['jihun_shadow_ready_at']
  self.cast(f,e,17104001,903);pump(f,1.1)
  self.assertLess(e.state['career_semantics']['5']['counters']['jihun_shadow_ready_at'],old)
  self.cast(f,e,QISHA,904);self.cast(f,e,17100001,905);pump(f,.1)
  self.assertEqual(f.r.cooldowns[QISHA],155)
 def test_non_qisha_feique_does_not_refresh_second_and_expired_slayer_restores_fee(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  self.cast(f,e,17104001,902);pump(f,1.2);self.assertNotIn('jihun_second',self.statuses(e))
  f,e=self.ready();self.cast(f,e,QISHA);f.clock.now=115.01;maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  f.route(17104001,903);self.assertFalse(f.skills.wudu_advanced.last_result['accepted'])
  self.assertEqual(f.effect.powers[9],(0,maximum))
 def test_fused_suoming_does_not_authorize_launch_but_implants_soul(self):
  f,e=self.ready();self.cast(f,e,17107001);pump(f,1.2)
  self.assertIn(f.r.boss['actor'],f.r.wudu_tracking.marks);self.assertNotIn('launch_ready',self.statuses(e))
 def test_separation_revokes_fusion_state_marker_and_restores_original_roots(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  p=quote(dict(actor_id=e.actor,career=5,level=200),e.profile,
   dict(version=1,selected_serial=6,backup=[]),dict(action='separate',serial=6,op=1))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;f.skills.poll_replies()
  self.assertNotIn(171110,f.skills.wudu_advanced._buffs);self.assertTrue({17111001,17110001}<=set(e.profile['skills']))
  self.assertNotIn(QISHA,e.data['entries'])
 def test_ten_stack_kuang_store_failure_preserves_stacks_and_retry_consumes_once(self):
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1)
  for n in range(10):self.cast(f,e,17100001,901+n);pump(f,.15);f.clock.advance(.5)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Jihun burst Store')):f.route(17121901,920)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.cast(f,e,17121901,921);pump(f,.2)
  self.assertEqual(self.statuses(e)['jihun_enhanced']['stacks'],0)
 def test_original_unfused_stealth_shadow_actual_numeric_sum_preserves_original_ghost(self):
  import struct
  from static.skill_semantics.test_wudu_description_contract import WuduDescriptionTests
  h=WuduDescriptionTests();h.setUpClass();self.addCleanup(h.doCleanups);f,e=h.ready()
  h.cast(f,e,17111001,900)
  self.assertEqual(e.state['career_semantics']['5']['statuses']['stealth']['ghost_until'],101.5)
  h.cast(f,e,17100001,901);row=e.pending['plan']['stages'][0]['row'];seen=[]
  import native_career_phase_bridge as bridge
  real=bridge.quote_player
  def capture(p,*args,**kw):
   q=real(p,*args,**kw);seen.append(q);return q
  with patch.object(bridge,'quote_player',capture):pump(f,.2)
  self.assertEqual(row['words'][25],sum(e.row(s)['words'][25]for s in(17100101,17100201,17100301)))
  self.assertTrue(seen);self.assertGreater(seen[-1]['damage'],0)
  self.assertTrue(row['_wudu_shadow_aggregate']);self.assertNotIn('aggregate_original_chain',str(f.events[-6:]))
 def test_slayer_bonus_reaches_actual_soul_explosion_and_not_second_bleed_multiplier(self):
  import native_career_action_owner as actions
  for full in(False,True):
   with self.subTest(full_shenshi=full):
    f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,17121901,901);pump(f,.2)
    maximum=f.effect.powers[9][1];f.effect.powers[9]=(maximum if full else maximum-1,maximum)
    seen=[];real=actions.bind_modifiers
    def capture(v,**kw):
     m=real(v,**kw);seen.append(m.damage_factor);return m
    with patch.object(actions,'bind_modifiers',capture):self.cast(f,e,17112001,902);pump(f,.2)
    self.assertEqual(len(seen),1);self.assertAlmostEqual(seen[0],1.25*(1.1 if full else 1))
  f,e=self.ready(group=19001200);self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,17105001,901);pump(f,.5)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==17105001]
  self.assertEqual(len(hits),1)
  self.assertGreater(hits[0]['damage'],0)
  self.assertFalse(e.state['status'].get('career_periodic_sources'))
 def test_soul_bonus_quote_cannot_commit_after_slayer_expiry(self):
  import native_career_action_owner as actions
  f,e=self.ready();self.cast(f,e,QISHA);pump(f,.1);f.clock.now=114.7;self.cast(f,e,17121901,901);pump(f,.1)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));real=actions.validate
  def expire(p,**kw):
   if any('jihun_slayer_until'in q['damage_plan']for q in p.quotes):f.clock.now=115.01
   return real(p,**kw)
  with patch.object(actions,'validate',expire):f.route(17112001,902)
  self.assertFalse(e.last_result['accepted']);self.assertIn('derived source expired',e.last_result['reason'])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before)
 def test_real_common_roll_consumes_stealth_state_and_marker_atomically(self):
  from native_offline_learning import decorate_profile
  f,e=self.ready();f.skills.update_profile(decorate_profile(e.profile));f.c.profile=e.profile
  self.cast(f,e,QISHA);pump(f,.1);self.cast(f,e,QISHA,901);pump(f,.1)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs))
  with patch.object(f.store,'_commit',side_effect=OSError('Jihun common roll Store')):f.route(1107001,902)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.skills.wudu_advanced._buffs),before)
  self.cast(f,e,1107001,903);self.assertNotIn('stealth',self.statuses(e));self.assertNotIn(171110,f.skills.wudu_advanced._buffs)
  self.assertNotIn('launch_ready',self.statuses(e))
  self.cast(f,e,17100001,904);self.assertNotIn('_wudu_shadow_aggregate',e.pending['plan']['stages'][0]['row'])


class WuduFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_wudu_description_contract import WuduDescriptionTests
  WuduDescriptionTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,group=None):
  from static.skill_semantics.test_wudu_description_contract import WuduDescriptionTests
  f,e=WuduDescriptionTests.public(self,3,group)
  p=project(self.profiles[5])
  if group:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=[group],deco_ids=expand_groups([group]));p=enhance_profile(p)
  p=quote(dict(actor_id=e.actor,career=5,level=200),p,{},dict(action='merge',serial=6,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  for mob in f.w.state['mobs'].values():
   mob['hp']=f.w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  return f,f.w,e
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def step(self,f,w,seconds=.03):f.clock.now+=seconds;w.accepted(f.skills.poll_replies())
 def test_each_positive_basic_target_adds_one_stack_but_duplicate_phase_does_not(self):
  f,w,e=self.ready();self.cast(f,e,QISHA);self.step(f,w);self.cast(f,e,17100001,901)
  f.clock.now+=.03;raw=f.skills.poll_replies();w.accepted(raw)
  self.assertEqual(e.state['career_semantics']['5']['statuses']['jihun_enhanced']['stacks'],3)
  w.accepted(raw);self.assertEqual(e.state['career_semantics']['5']['statuses']['jihun_enhanced']['stacks'],3)
 def test_black_actual_three_targets_stack_and_expiry_removes_bonus(self):
  import native_career_phase_bridge as bridge
  f,w,e=self.ready();self.cast(f,e,QISHA);self.step(f,w);seen=[];real=bridge.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,17105001,901);self.step(f,w);self.step(f,w,.3)
  self.assertEqual(e.state['career_semantics']['5']['statuses']['jihun_enhanced']['stacks'],3)
  self.assertEqual(set(seen),{1.25})
  f.clock.now=115.01;seen=[]
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,17100001,902);self.step(f,w)
  self.assertEqual(set(seen),{1});self.assertNotIn('jihun_enhanced',e.state['career_semantics']['5']['statuses'])
 def test_actual_black_batch_store_failure_keeps_all_hp_stacks_rng_then_retry(self):
  f,w,e=self.ready();self.cast(f,e,QISHA);self.step(f,w);self.cast(f,e,17105001,901);self.step(f,w);f.clock.now+=.3;raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Jihun stacks Store')):w.accepted(raw)
  self.assertEqual((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.clock.now+=.31;w.accepted(f.skills.poll_replies())
  self.assertEqual(e.state['career_semantics']['5']['statuses']['jihun_enhanced']['stacks'],3)
 def test_whiff_out_of_range_and_refreshed_spawn_do_not_add_stacks(self):
  f,w,e=self.ready();self.cast(f,e,QISHA);self.step(f,w);self.cast(f,e,17100001,901)
  for i,node in enumerate(w.state['mobs'].values()):
   if i==0:node['generation']+=1
   else:node['physical_position']=(5000,5000,1000,0);node['wire_position']=(5000,5000,500,0)
  self.step(f,w);self.assertEqual(e.state['career_semantics']['5']['statuses']['jihun_enhanced']['stacks'],0)
 def test_public_shadow_consumption_has_one_store_and_failure_keeps_marker(self):
  f,w,e=self.ready();self.cast(f,e,QISHA);self.step(f,w);self.cast(f,e,QISHA,901);self.step(f,w)
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers,f.skills.wudu_advanced._buffs));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Jihun shadow Store')):f.route(17100001,902)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,f.effect.powers,f.skills.wudu_advanced._buffs),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as writes:self.cast(f,e,17100001,903)
  self.assertEqual(writes.call_count,1);self.assertNotIn(171110,f.skills.wudu_advanced._buffs);self.step(f,w)
  self.assertTrue([v for k,v in f.events if k=='world_mob_hit'and v['spell']==17100001])


if __name__=='__main__':unittest.main()
