"""原唐门形神/自替身输入与傀儡 ACK 的同事务跟进攻击。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_tangmen_channels as fixture
from native_local_server import wire
import native_career_action_owner as actions

class TangmenFollowupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.TangmenChannelTests.setUpClass()
 def ready(self,group=None,*,miss=False):
  h=fixture.TangmenChannelTests();self.addCleanup(h.doCleanups)
  from static.skill_semantics.test_career_puppet_runtime import RuntimeTests
  from native_knack_effects import expand_groups
  old=RuntimeTests.profiles[4];profile=copy.deepcopy(old)
  if group:
   groups=[group]if type(group)is int else list(group);profile['_knack_deco_groups']=groups;profile['deco_ids']=expand_groups(groups)
  if miss:profile['level']=73;profile['fight'][37]=1000
  RuntimeTests.profiles[4]=profile
  try:f,e,r,tx,rx=h.ready()
  finally:RuntimeTests.profiles[4]=old
  return h,f,e,r,tx,rx
 def ack(self,r,tx,rx):
  for packet in r.bridge.pending_outbox():self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
 def shape(self,ack=True):
  h,f,e,r,tx,rx=self.ready();f.route(14109001,990);h.step(f)
  p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:]);f.route(14119001,991)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  if ack:self.ack(r,tx,rx)
  return h,f,e,r,tx,rx
 def test_shape_actual_ground_ack_first_hit_adds_one_derived_original_numeric_hit(self):
  h,f,e,r,tx,rx=self.shape();quotes=[];original=actions.quote_player
  def capture(*a,**kw):q=original(*a,**kw);quotes.append(q);return q
  with patch.object(actions,'quote_player',side_effect=capture):
   for _ in range(30):h.step(f,.05)
  self.assertEqual(len(quotes),1);self.assertGreater(quotes[0]['damage'],0)
  self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['position'],f.f.terrain.point)
  self.assertEqual(e.state['career_semantics']['4']['statuses']['xingshen']['uses'],2)
 def test_shape_no_ack_does_not_claim_puppet_arrival_or_deal_coattack(self):
  h,f,e,r,tx,rx=self.shape(False);quotes=[];original=actions.quote_player
  def capture(*a,**kw):quotes.append(kw);return original(*a,**kw)
  with patch.object(actions,'quote_player',side_effect=capture):
   for _ in range(30):h.step(f,.05)
  self.assertEqual(quotes,[]);self.assertTrue(r.bridge.pending_outbox())
  self.assertFalse(r.augment(dict(scope=e.scope))['puppet']['pose_fresh'])
 def test_shape_failed_cast_store_does_not_consume_use_or_place(self):
  h,f,e,r,tx,rx=self.ready();f.route(14109001,992);h.step(f)
  before=copy.deepcopy((e.state,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('合击施放存储失败')):f.route(14119001,993)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(r.bridge.pending_outbox())
 def test_shape_failed_hit_store_rolls_back_primary_and_coattack_then_retry_once(self):
  h,f,e,r,tx,rx=self.shape();raw=[]
  for _ in range(40):
   raw=f.skills.poll_replies()
   if any((e.authorize(q)or{}).get('kind')=='default'for q in raw):break
   f.r.accepted(raw);f.clock.advance(.05)
  self.assertTrue(raw);before=copy.deepcopy((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('合击伤害存储失败')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertLess(f.r.boss['hp'][0],before[1]['hp'][0]);hp=f.r.boss['hp'];f.r.accepted(retry);self.assertEqual(f.r.boss['hp'],hp)
 def test_substitute_pojun_actual_two_delayed_explosions_cost_once(self):
  h,f,e,r,tx,rx=self.ready(14111300);f.effect.powers[9]=(80,200);f.route(14111001,994)
  before=f.r.boss['hp'][0];h.step(f,1.99);self.assertEqual(f.r.boss['hp'][0],before)
  h.step(f,.26);first=f.r.boss['hp'][0];self.assertLess(first,before);self.assertEqual(f.effect.powers[9][0],65)
  h.step(f,.31);self.assertLess(f.r.boss['hp'][0],first);self.assertEqual(f.effect.powers[9][0],65)
  hp=f.r.boss['hp'];h.step(f,.31);self.assertEqual(f.r.boss['hp'],hp)
 def test_substitute_automatic_first_tick_failure_preserves_cost_and_damage(self):
  h,f,e,r,tx,rx=self.ready(14111300);f.effect.powers[9]=(80,200);f.route(14111001,995)
  before=copy.deepcopy((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()));disk=f.store.path.read_bytes();f.clock.advance(2.01)
  with patch.object(f.store,'_commit',side_effect=OSError('自动爆存储失败')):f.skills.poll_replies()
  self.assertEqual((e.state,f.r.boss,f.effect.powers,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.r.accepted(f.skills.poll_replies());self.assertLess(f.r.boss['hp'][0],before[1]['hp'][0]);self.assertEqual(f.effect.powers[9][0],65)
 def test_automatic_second_phase_whiff_outside_radius_restores_five_once(self):
  h,f,e,r,tx,rx=self.ready(14111300);f.effect.powers[9]=(80,200);f.route(14111001,996);h.step(f,2.01)
  self.ack(r,tx,rx);before=f.effect.powers[9][0];p=f.r.boss['physical'];f.r.boss['physical']=(p[0]+2000,*p[1:])
  h.step(f,.31);self.assertEqual(f.effect.powers[9][0],before+5);hp=f.r.boss['hp'];h.step(f,.31)
  self.assertEqual(f.effect.powers[9][0],before+5);self.assertEqual(f.r.boss['hp'],hp)
 def test_automatic_second_phase_all_miss_restores_five(self):
  h,f,e,r,tx,rx=self.ready(14111300,miss=True);f.r.rng.seed(2);f.effect.powers[9]=(80,200)
  f.route(14111001,997);before=f.r.boss['hp'];h.step(f,2.01);self.ack(r,tx,rx);h.step(f,.31)
  self.assertEqual(f.r.boss['hp'],before);self.assertEqual(f.effect.powers[9][0],70)
 def test_automatic_wuqu_reduced_fee_and_second_phase_knockup(self):
  h,f,e,r,tx,rx=self.ready((14111300,14113100));f.effect.powers[9]=(80,200);f.route(14111001,998)
  h.step(f,2.01);self.assertEqual(f.effect.powers[9][0],85);h.step(f,.26)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'knockup')
 def test_automatic_pojun_keeps_actual_placement_and_advances_ruyan_on_second_hit(self):
  h,f,e,r,tx,rx=self.ready((14111300,14113300));f.effect.powers[9]=(80,200);f.route(14111001,999)
  ready=e.state['career_semantics']['4']['counters']['ruyan_ready_at'];h.step(f,2.01);h.step(f,.31)
  self.assertFalse(r.bridge.pending_outbox());self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['mode'],'placed')
  self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],ready-2)
 def test_qianhun_acknowledged_path_hits_each_original_generation_once(self):
  h=fixture.TangmenChannelTests();self.addCleanup(h.doCleanups);f,w,e,r,tx,rx=h.public(path_targets=True)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==14110001]
  self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']>0 for v in hits));before=copy.deepcopy(w.state)
  f.f.clock.now+=1.01;w.accepted(f.skills.poll_replies());self.assertEqual(w.state,before)
 def test_qianhun_unconfirmed_transport_never_damages_path(self):
  from static.skill_semantics.test_career_puppet_request import PlacementTests
  h,f,e,r,tx,rx=self.ready();h.step(f,1.01)
  # 新放置从现有500cm处返回主人，真实首领放在路径中间。
  p=f.f.terrain.point;f.r.boss['physical']=(p[0]+250,*p[1:])
  import struct
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(14110001,1001,0,target_type=2,target_raw=struct.pack('>4i',p[3],p[0],p[1],-1))
  self.assertIsNone(f.r.preflight(0x172,raw));f.r.accepted(f.skills.handle_request(0x172,raw));PlacementTests().answer(f,e,1001)
  f.r.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result)
  before=f.r.boss['hp'];h.step(f,.26);self.assertEqual(f.r.boss['hp'],before)
  self.ack(r,tx,rx);h.step(f,1.01);self.assertLess(f.r.boss['hp'][0],before[0])
 def test_fenghua_qisha_movement_before_first_hit_preserves_cast_cooldown(self):
  from native_skill_cooldowns import binding
  h,f,e,r,tx,rx=self.ready(14114200);f.route(14114001,1002);self.assertTrue(e.last_result['accepted'],e.last_result)
  cd=binding(14114001)['cd_id'];deadline=f.r.cooldowns[cd]
  self.assertGreater(deadline,f.clock());before=f.r.boss['hp']
  p=f.f.terrain.point;f.f.terrain.point=(p[0]+10,*p[1:]);h.step(f,1.01);self.assertEqual(f.r.boss['hp'],before)
  self.assertEqual(f.r.cooldowns[cd],deadline)
 def test_shape_four_dark_roots_each_have_one_actual_coattack(self):
  for root in (14101001,14103001,14114001,14119001):
   with self.subTest(root=root):
    h,f,e,r,tx,rx=self.ready();f.route(14109001,1010);h.step(f)
    p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:]);f.route(root,1011)
    self.assertTrue(e.last_result['accepted'],e.last_result);self.ack(r,tx,rx)
    quotes=[];original=actions.quote_player
    def capture(*a,**kw):q=original(*a,**kw);quotes.append(q);return q
    with patch.object(actions,'quote_player',side_effect=capture):
     for _ in range(30):h.step(f,.05)
    self.assertEqual(len(quotes),1);self.assertGreater(quotes[0]['damage'],0)
 def test_shape_baoyu_each_derived_actual_hit_also_restores_five(self):
  h,f,e,r,tx,rx=self.ready();f.route(14109001,1012);h.step(f);f.effect.powers[9]=(80,200)
  f.route(14103001,1013);self.ack(r,tx,rx);h.step(f)
  self.assertEqual(f.effect.powers[9][0],90)
 def test_shape_source_nonce_revocation_does_not_commit_old_derived_hit(self):
  h,f,e,r,tx,rx=self.shape();before=f.r.boss['hp'];f.r.c.session_nonce='replaced-session'
  for _ in range(30):h.step(f,.05)
  self.assertEqual(f.r.boss['hp'],before)
 def test_fenghua_three_actual_hits_total2point5_and_wuqu_third_readies_ruyan(self):
  h,f,e,r,tx,rx=self.ready(14114100);values=[];critical=[];native_critical=[];quotes=[]
  import native_career_phase_bridge as phase
  original=phase.quote_player
  def capture(p,owner,skill,caster,target,**kw):
   values.append(p.math.damage_factor);critical.append(p.math.crit_add)
   native_critical.append(p.event.crit_add if p.event is not None else 0.)
   baseline=min(.8,max(0.,caster.stats.crit_rate-target.stats.tenacity))
   plan=original(p,owner,skill,caster,target,**kw);quotes.append((plan,baseline));return plan
  with patch.object(phase,'quote_player',side_effect=capture):
   f.route(14114001,1021);h.step(f);h.step(f,.25001);h.step(f,.25001)
  self.assertEqual(values,[.5,1,1])
  # 首段由原生 PreCast 加25%，后两段由描述层接续；最终报价每段只加一次。
  self.assertEqual(native_critical,[.25,0.,0.]);self.assertEqual(critical,[0.,.25,.25])
  self.assertEqual(len(quotes),3);self.assertEqual(len(h.hits(f,14114001)),3)
  for plan,baseline in quotes:
   self.assertEqual(len(plan['hits']),1)
   self.assertLess(baseline+.25,1.)
   self.assertAlmostEqual(plan['hits'][0]['crit_chance'],min(1.,baseline+.25))
  self.assertIn('ruyan_ready',e.state['career_semantics']['4']['statuses'])
 def test_fenghua_qisha_keeps_cast_cooldown_until_actual_npc_hit(self):
  from native_skill_cooldowns import binding
  h,f,e,r,tx,rx=self.ready(14114200);root=14114001;cd=binding(root)['cd_id']
  f.route(root,1026);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertGreater(f.r.cooldowns[cd],f.clock())
  h.step(f);self.assertEqual(len(h.hits(f,root)),1)
  self.assertGreater(h.hits(f,root)[0]['damage'],0);self.assertEqual(f.r.cooldowns[cd],f.clock())
 def test_fenghua_qisha_miss_does_not_reset_cooldown(self):
  from native_skill_cooldowns import binding
  h,f,e,r,tx,rx=self.ready(14114200,miss=True);root=14114001;cd=binding(root)['cd_id']
  f.route(root,1027);self.assertTrue(e.last_result['accepted'],e.last_result);deadline=f.r.cooldowns[cd]
  self.assertGreater(deadline,f.clock());f.r.rng.seed(2);h.step(f)
  self.assertEqual(len(h.hits(f,root)),1);self.assertEqual(h.hits(f,root)[0]['damage'],0)
  self.assertEqual(f.r.cooldowns[cd],deadline)
 def test_fenghua_qisha_failed_hit_store_preserves_cooldown_then_retry_resets_once(self):
  from native_skill_cooldowns import binding
  h,f,e,r,tx,rx=self.ready(14114200);root=14114001;cd=binding(root)['cd_id']
  f.route(root,1028);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertGreater(f.r.cooldowns[cd],f.clock());raw=f.skills.poll_replies();self.assertTrue(raw)
  before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('风花七杀存储失败'))as writer:
   self.assertEqual(f.r.accepted(raw),[]);self.assertTrue(writer.called)
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(f.r.cooldowns[cd],f.clock());self.assertEqual(len(h.hits(f,root)),1)
  committed=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns));disk=f.store.path.read_bytes()
  self.assertEqual(f.r.accepted(retry),[])
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),f.r.cooldowns),committed)
  self.assertEqual(f.store.path.read_bytes(),disk)
 def test_xp_original_six_phases_and_fee500(self):
  h,f,e,r,tx,rx=self.ready();f.effect.powers[4]=(1000,1000);f.store.state.powers[4]=(1000,1000)
  p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:])
  f.route(14400001,1022);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(e.pending['plan']['stages']),6)
  h.step(f)
  for _ in range(5):h.step(f,.80001)
  self.assertEqual(len(h.hits(f,14400001)),4);self.assertEqual(f.store.state.powers[4][0],500)
  self.assertEqual(len([v for k,v in f.events if k=='career_entry_phase_committed'and v['root']==14400001]),6)
 def test_display_real_toggle_then_hidden_puppet_can_be_placed_again(self):
  h,f,e,r,tx,rx=self.ready();f.r.boss['aggro']=False;h.step(f,1.01)
  f.route(14108001,1023);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(r.augment(dict(scope=e.scope))['puppet']['displayed']);self.ack(r,tx,rx)
  self.assertTrue(r.augment(dict(scope=e.scope))['puppet']['displayed']);h.step(f,.6);h.step(f,1.01)
  f.route(14108001,1024);self.assertTrue(e.last_result['accepted'],e.last_result);self.ack(r,tx,rx)
  snap=r.augment(dict(scope=e.scope))['puppet'];self.assertFalse(snap['displayed']);self.assertTrue(snap['cosmetic_hidden'])
  self.assertEqual(snap['mode'],'missing');self.assertEqual(r.poll(),[]);h.step(f,.6);h.step(f,1.01)
  from static.skill_semantics.test_career_puppet_request import PlacementTests
  helper=PlacementTests();helper.route(f,e,1025);helper.answer(f,e,1025);f.r.accepted(e.poll())
  self.assertTrue(e.last_result['accepted'],e.last_result);self.ack(r,tx,rx)
  self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['mode'],'placed')
 def test_display_entering_combat_recalls_actual_entity_after_store_and_send(self):
  h,f,e,r,tx,rx=self.ready();f.r.boss['aggro']=False;h.step(f,1.01);f.route(14108001,1026);self.ack(r,tx,rx)
  self.assertTrue(r.augment(dict(scope=e.scope))['puppet']['displayed']);f.r.boss['aggro']=True
  h.step(f,1.01);self.assertTrue(r.bridge.pending_outbox());self.ack(r,tx,rx)
  self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['mode'],'missing')
  f.route(14108001,1027);self.assertFalse(e.last_result['accepted']);self.assertIn('nonbattle',e.last_result['reason'])
 def test_display_failed_store_never_changes_entity_or_emits_toggle(self):
  h,f,e,r,tx,rx=self.ready();f.r.boss['aggro']=False;h.step(f,1.01);before=copy.deepcopy(e.state)
  with patch.object(f.store,'_commit',side_effect=OSError('展示存储失败')):f.route(14108001,1028)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before);self.assertFalse(r.bridge.pending_outbox())
 def test_konghe_keeps_fenghua_remaining_hits_after_actual_puppet_cast(self):
  for group in (None,14114200):
   with self.subTest(group=group):
    h,f,e,r,tx,rx=self.ready(group);f.route(14114001,1030);h.step(f)
    self.assertEqual(len(h.hits(f,14114001)),1);f.clock.advance(.1);f.route(14112001,1031)
    self.assertTrue(e.last_result['accepted'],e.last_result);h.step(f,.15001);h.step(f,.25001)
    self.assertEqual(len(h.hits(f,14114001)),3)
 def test_konghe_failed_puppet_cast_preserves_original_fenghua_and_retries_once(self):
  h,f,e,r,tx,rx=self.ready();f.route(14114001,1032);h.step(f);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()))
  f.clock.advance(.1)
  with patch.object(f.store,'_commit',side_effect=OSError('并行傀儡存储失败')):f.route(14112001,1033)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before)
  h.step(f,.15001);h.step(f,.25001);self.assertEqual(len(h.hits(f,14114001)),3)
 def test_fenghua_qisha_movement_after_first_impact_cancels_remaining_channel(self):
  h,f,e,r,tx,rx=self.ready(14114200);f.route(14114001,1034);h.step(f);self.assertEqual(len(h.hits(f,14114001)),1)
  before=f.r.boss['hp'];p=f.f.terrain.point;f.f.terrain.point=(p[0]+10,*p[1:])
  h.step(f,.25001);h.step(f,.25001);self.assertEqual(f.r.boss['hp'],before)
 def test_public_owned_fenghua_drinking_kill_refills_and_resets_selected_knack_once(self):
  from static.combat import audit_normal_skill_routes as audit
  from native_dungeon_damage import TYPE_WIRES
  from native_knack_effects import expand_groups
  p=copy.deepcopy(audit.load_profiles(130)[4]);p['_knack_deco_groups']=[14114300];p['deco_ids']=expand_groups([14114300])
  for i in(2,3,7,8,49,91,*[v[0]for v in TYPE_WIRES.values()]):p['fight'][i]=0
  h=fixture.TangmenChannelTests();self.addCleanup(h.doCleanups);f,w,e,r,tx,rx=h.public(profile=p)
  f.route(14114001,1035);w.accepted(f.skills.poll_replies());actor=f.f.target();node=w.state['mobs'][actor]
  self.assertGreater(node['hp'][0],0);node['hp']=(1,node['hp'][1]);f.effect.powers[9]=(10,200)
  w.cooldowns[14101001]=f.f.clock()+20;w.cooldowns[14109001]=f.f.clock()+20
  f.f.clock.now+=.25001;packets=f.skills.poll_replies();self.assertTrue(packets);w.accepted(packets)
  self.assertEqual(w.state['mobs'][actor]['hp'][0],0);self.assertEqual(f.effect.powers[9][0],200)
  self.assertLessEqual(w.cooldowns[14101001],f.f.clock());self.assertLessEqual(w.cooldowns[14109001],f.f.clock())
  before=copy.deepcopy((w.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns));w.accepted(packets)
  self.assertEqual((w.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns),before)
 def test_konghe_puppet_cast_before_first_default_keeps_all_paid_dark_phases(self):
  for root,count in ((14101001,1),(14103001,6),(14114001,3),(14119001,1)):
   with self.subTest(root=root):
    h,f,e,r,tx,rx=self.ready();p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:])
    f.route(root,1036);self.assertTrue(e.last_result['accepted'],e.last_result)
    f.route(14112001,1037);self.assertTrue(e.last_result['accepted'],e.last_result)
    h.step(f)
    for _ in range(16):h.step(f,.20001)
    self.assertEqual(len(h.hits(f,root)),count)
 def test_konghe_xingyu_settled_first_stage_can_continue_original_second_input(self):
  h,f,e,r,tx,rx=self.ready();f.route(14101001,1039);f.route(14112001,1040);h.step(f)
  self.assertEqual(len(h.hits(f,14101001)),1);h.step(f,1.01);f.route(14101001,1041)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],14101201)
  h.step(f);self.assertEqual(len(h.hits(f,14101001)),2)
 def test_ruyan_enhanced_actual_default_is_immediate(self):
  h,f,e,r,tx,rx=self.ready();h.step(f,7.01);p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:])
  self.assertIn('ruyan_ready',e.state['career_semantics']['4']['statuses'])
  f.route(14119001,1038);h.step(f);self.assertEqual(len(h.hits(f,14119001)),1)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'knockup')
 def test_konghe_first_xingyu_after_coattack_ack_keeps_derived_hit(self):
  h,f,e,r,tx,rx=self.ready();f.route(14109001,1042);h.step(f);f.route(14101001,1043);self.ack(r,tx,rx)
  f.route(14112001,1044);self.assertTrue(e.last_result['accepted'],e.last_result)
  original=actions.quote_player;quotes=[]
  def capture(*a,**kw):q=original(*a,**kw);quotes.append(q);return q
  with patch.object(actions,'quote_player',side_effect=capture):h.step(f)
  self.assertEqual(len(h.hits(f,14101001)),1);self.assertEqual(len(quotes),1);self.assertGreater(quotes[0]['damage'],0)
 def test_konghe_queued_unsettled_original_default_cannot_double_new_owned_first_hit(self):
  h,f,e,r,tx,rx=self.ready();f.route(14114001,1045);old=f.skills.poll_replies();self.assertTrue(old)
  f.route(14112001,1046);self.assertTrue(e.last_result['accepted'],e.last_result);before=f.r.boss['hp']
  self.assertEqual(f.r.accepted(old),[]);self.assertEqual(f.r.boss['hp'],before)
  h.step(f);h.step(f,.25001);h.step(f,.25001);self.assertEqual(len(h.hits(f,14114001)),3)

if __name__=='__main__':unittest.main(verbosity=2)
