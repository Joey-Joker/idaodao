"""五毒当前原文的真实入口、命中和原NPC入站结算。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_wudu_parasite_production as parasite_tests
from static.skill_semantics.audit_description_forms import pump

class WuduDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  parasite_tests.ParasiteProductionTests.setUpClass();cls.profiles=parasite_tests.ParasiteProductionTests.profiles
 ready=parasite_tests.ParasiteProductionTests.fixture
 def public(self,count,group=None):
  from static.combat import test_entry_world as public
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  from native_dungeon_damage import TYPE_WIRES
  from static.skill_semantics import test_career_target_motion_bridge as motion
  public.WorldEntryTests.setUpClass();profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
  if group:profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group])
  for index in(2,3,7,8):profile['fight'][index]=5
  for index,_ in TYPE_WIRES.values():profile['fight'][index]=0
  profile=enhance_profile(profile);original=public.fixture.Catalog.__init__
  def catalog_init(c):
   original(c);seed=c.data['points'][0];c.data['points']=[dict(seed,point_id=i,x=1100+(i-1)*60)for i in range(1,count+1)]
  f=public.WorldEntryTests()
  with patch.object(public.fixture.RuntimeTests,'profile',profile),patch.object(public.fixture.Catalog,'__init__',catalog_init):f.setUp()
  self.addCleanup(f.doCleanups);f.clock=f.f.clock;f.store=f.w.store;e=f.skills.entry_skills
  f.skills.movement.sampled=True
  f.c.npcs.scene='a'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
  motion.TargetBridgeTests().facing(f.w);f.w.rng.seed(1)
  self.assertEqual(len(f.w.visible),count)
  return f,e
 def public_pump(self,f,seconds=1):
  for _ in range(int(seconds/.05)):
   for key,scene,points in f.f.terrain.calls:
    if key not in f.f.terrain.results:f.f.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,wire_z=500,physical_z=1000,z_factor=2)for p in points])
   f.clock.now+=.05;f.w.accepted(f.skills.poll_replies());f.w.poll_replies()
 def ground_request(self,f,e,spell,flow,dx=0,*,hover=0,layer=None):
  import struct
  from static.world_mobs.test_world_mob_runtime import request
  private=hasattr(f,'r');owner=f.r if private else f.w
  x,y,_,l=f.f.terrain.point if private else (*owner._sample()['physical_position'],owner._sample()['position'][3])
  raw=request(spell,flow,hover,actor=e.actor,target_type=2,target_raw=struct.pack('>4i',l if layer is None else layer,x+dx,y,32767))
  pre=owner.preflight(0x172,raw)
  return pre if pre is not None else owner.accepted(f.skills.handle_request(0x172,raw) or [])
 def complete_ground(self,f,e):
  job=e._feique_ground
  if not job:return []
  owner=job['owner']
  if hasattr(f,'r'):self.answer_ground(f)
  else:
   ticket,scene,points=f.f.terrain.calls[-1]
   f.f.terrain.results[ticket]=dict(scene=scene,points=[dict(**p,ok=True,wire_z=500,physical_z=1000,z_factor=2) for p in points])
  return owner.accepted(f.skills.poll_replies())
 def cast(self,f,e,root,flow):
  if root==17104001 and e.handles(root):
   self.ground_request(f,e,root,flow);self.complete_ground(f,e)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   return
  f.route(root,flow)
  actual=f.skills.wudu_advanced.last_result if root in(17104001,17111001)else e.last_result
  self.assertTrue(actual['accepted'],actual)
 def answer_ground(self,f):
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:
    f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,
     physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
 def test_parasite_implants_without_undescribed_initial_hp_attack(self):
  f,e=self.ready();hp=f.r.boss['hp'];self.cast(f,e,17110001,4700);pump(f,1)
  self.assertEqual(f.r.boss['hp'],hp)
  self.assertEqual(e.state['career_semantics']['5']['statuses']['parasite:'+str(f.r.boss['actor'])]['stacks'],0)
 def test_suoming_actual_hit_always_implants_described_soul(self):
  f,e=self.ready();self.cast(f,e,17107001,4701);pump(f,2)
  self.assertIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
  self.assertIn('launch_ready',e.state['career_semantics']['5']['statuses'])
 def test_kuang_wuqu_actual_close_knockdown_reduces_lingshe_two_seconds(self):
  f,e=self.ready(19003100);key=f.r._cd_key(17106001);f.r.cooldowns[key]=f.clock()+10
  self.cast(f,e,17121901,4702);pump(f,1)
  self.assertAlmostEqual(f.r.cooldowns[key],108)
 def test_stealth_actual_three_senses_keep_one_marker_and_ghost(self):
  f,e=self.ready();self.cast(f,e,17111001,4703);serial=f.skills.wudu_advanced._buffs[171110][0]
  for i in range(3):f.clock.advance(.1);self.cast(f,e,17111001,4704+i)
  status=e.state['career_semantics']['5']['statuses']['stealth']
  self.assertEqual(status['senses'],3);self.assertEqual(status['until'],109.5)
  self.assertEqual(f.skills.wudu_advanced._buffs[171110],(serial,109.5))
  from native_career_target_conditions import restrictions
  self.assertTrue(restrictions(e,f.r.boss['actor'])['deny_qinggong']);self.assertFalse(e.controlled(f.r.boss['actor']))
 def test_pojun_stealth_uses_original_ten_second_marker_and_disables_blind_bat(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  f,e=self.ready(19002300);w=f.skills.wudu_advanced;now=f.clock()
  packets=f.route(17111001,5060);self.assertTrue(w.last_result['accepted'])
  self.assertEqual(w.last_result['active_buffs'],[171113])
  serial,until=w._buffs[171113];self.assertEqual(until,now+10)
  self.assertIn(build_buff_add(e.actor,171113,e.actor,serial,10000),packets)
  self.assertNotIn(171110,w._buffs)
  for index,sid in enumerate((17111001,17111101,17111201,17111301,17111401)):
   packets=f.route(sid,5061+index)
   self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets))
   self.assertEqual(w._buffs,{171113:(serial,until)})
  f.clock.now=until-.001
  self.assertNotIn(build_buff_remove(e.actor,171113,serial),f.skills.poll_replies())
  f.clock.now=until
  self.assertEqual(f.skills.poll_replies().count(build_buff_remove(e.actor,171113,serial)),1)
  self.assertNotIn(171113,w._buffs);self.assertEqual(f.r.cooldowns[f.r._cd_key(17111001)],now+90)
 def test_pojun_stealth_survives_real_damage_and_breaks_on_accepted_attack(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  for group,marker in ((None,171110),(19002300,171113)):
   f,e=self.ready(group);self.cast(f,e,17111001,5070);f.clock.advance(2)
   before=f.store.state.powers[0][0];w=f.skills.wudu_advanced
   hit=CurrentDescriptionTests().attack(f,e);f.skills.poll_replies()
   self.assertGreater(hit.damage_remaining,0);self.assertLess(f.store.state.powers[0][0],before)
   self.assertEqual(marker in w._buffs,bool(group))
   self.assertEqual('stealth' in e.state['career_semantics']['5']['statuses'],bool(group))
   if group:
    self.cast(f,e,17100001,5071);pump(f,.2)
    self.assertNotIn(171113,w._buffs);self.assertNotIn('stealth',e.state['career_semantics']['5']['statuses'])
 def test_pojun_shadow_uses_original_single_selected_target_in_public_map(self):
  import json,struct
  from pathlib import Path
  source=json.loads(Path(__file__).with_name('wudu_feique_pojun_original_20261127.json').read_bytes())['skills']['17109010']['fields']
  words=[source['m_eLifeDamageType'],source['m_nLifeDamageValue'],*struct.unpack('<3I',struct.pack('<3f',
   source['m_fLifeDamageFactor'],source['m_fLifeDamageParam'],source['m_fGongLiDamageFactor']))]
  for requested in (17100001,17109010):
   f,e=self.public(3,19002300);self.cast(f,e,17111001,5080)
   mobs=f.w.state['mobs'];locked=f.f.target();before={rid:m['hp'] for rid,m in mobs.items()}
   packets=f.route(requested,5081);self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==requested for p in packets))
   stage=e.pending['plan']['stages'][0];self.assertEqual(stage['behavior'],source['m_nBehaviorID'])
   self.assertEqual(stage['row']['words'][24:29],words)
   self.assertEqual(int.from_bytes(stage['default'][12:16],'big'),17109010)
   self.public_pump(f,.3);after={rid:m['hp'] for rid,m in f.w.state['mobs'].items()}
   self.assertEqual([rid for rid in before if before[rid]!=after[rid]],[locked])
   self.assertLess(after[locked][0],before[locked][0]);self.assertNotIn(171113,f.skills.wudu_advanced._buffs)
   self.assertNotIn(17109010,f.skills.spells)
   f.route(requested,5081);self.assertEqual({rid:m['hp'] for rid,m in f.w.state['mobs'].items()},after)
 def test_pojun_shadow_requires_live_marker_and_seven_metre_reach(self):
  for group,distance,delay,accepted in ((None,100,0,False),(19002300,700,0,True),
                                         (19002300,701,0,False),(19002300,100,10,False)):
   with self.subTest(group=group,distance=distance,delay=delay):
    f,e=self.ready(group);self.cast(f,e,17111001,5090);f.clock.advance(delay)
    x,y,z,layer=f.f.terrain.point;boss=f.r.boss
    boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,f.f.terrain.wire_z,layer));hp=boss['hp']
    packets=f.route(17109010,5091)
    self.assertEqual(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets),not accepted)
    pump(f,.3);self.assertEqual(boss['hp'][0]<hp[0],accepted)
    self.assertEqual(171113 in f.skills.wudu_advanced._buffs,group==19002300 and distance==701)
    if accepted:self.assertIn(boss['actor'],f.r.wudu_tracking.marks)
 def test_pojun_shadow_failed_store_preserves_stealth_for_same_request(self):
  f,e=self.ready(19002300);self.cast(f,e,17111001,5095);boss=f.r.boss;hp=boss['hp']
  marker=f.skills.wudu_advanced._buffs[171113]
  with patch.object(f.store,'_commit',side_effect=OSError('影刺保存失败')):
   f.route(17109010,5096)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual(f.skills.wudu_advanced._buffs[171113],marker);self.assertEqual(boss['hp'],hp)
  f.route(17109010,5096);self.assertTrue(e.last_result['accepted'],e.last_result)
  pump(f,.3);self.assertLess(boss['hp'][0],hp[0]);self.assertNotIn(171113,f.skills.wudu_advanced._buffs)
 def test_phoenix_six_actual_inputs_implant_only_last_and_suppress(self):
  f,e=self.ready()
  for n in range(6):
   self.cast(f,e,17102001,4730+n);self.assertEqual(e.pending['plan']['stages'][0]['skill'],17102101+n*100)
   pump(f,.15);self.assertEqual(f.r.boss['actor']in f.r.wudu_tracking.marks,n==5)
   self.assertTrue(e.controlled(f.r.boss['actor']));f.clock.advance(.7)
 def test_actual_basic_final_resets_black_and_shadow_aggregates_refreshes_phoenix(self):
  f,e=self.ready();black=f.r._cd_key(17105001);f.r.cooldowns[black]=f.clock()+20
  for n in range(3):self.cast(f,e,17100001,4740+n);pump(f,.15);f.clock.advance(.7)
  self.assertLessEqual(f.r.cooldowns.get(black,0),f.clock())
  phoenix=f.r._cd_key(17102001);f.r.cooldowns[phoenix]=f.clock()+20
  self.cast(f,e,17111001,4744);f.clock.advance(.1);self.cast(f,e,17100001,4745)
  self.assertEqual(len(e.pending['plan']['stages']),1)
  pump(f,.2);self.assertLessEqual(f.r.cooldowns.get(phoenix,0),f.clock())
  self.assertIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
  self.assertNotIn('stealth',e.state['career_semantics']['5']['statuses'])
 def test_baohun_pojun_takes_damage_without_retreat_or_soul_and_armor_expires(self):
  import struct
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  for requested,delay,protected in ((17101001,0,True),(17101009,1.499,True),(17101009,1.5,False)):
   with self.subTest(requested=requested,delay=delay):
    f,e=self.ready(19002300);boss=f.r.boss;hp=boss['hp'];role_hp=f.store.state.powers[0][0]
    packets=f.route(requested,5100);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertIn(requested,[int.from_bytes(p[12:16],'big')for p in packets if int.from_bytes(p[4:8],'big')==0x15f])
    stage=e.pending['plan']['stages'][0]
    self.assertEqual((stage['wire_skill'],stage['behavior']),(17101109,17101109))
    damage=stage['row']['words'][24:29]
    self.assertEqual(damage[:2],[6,38])
    for actual,expected in zip(struct.unpack('<3f',struct.pack('<3I',*damage[2:])),(.225,.525,0),strict=True):
     self.assertAlmostEqual(actual,expected)
    f.clock.advance(delay)
    with patch.object(f.r.document_control,'prepare',wraps=f.r.document_control.prepare)as control:
     incoming=CurrentDescriptionTests().attack(f,e)
    self.assertTrue(control.called);self.assertEqual(bool(incoming.modifiers.get('immune_control')),protected)
    self.assertEqual(f.store.state.powers[0][0],role_hp-incoming.damage_remaining)
    self.assertGreater(incoming.damage_remaining,0);self.assertEqual(boss['hp'],hp)
    self.assertNotIn('wudu_baohun_incoming_motion',e.state['status'])
    self.assertNotIn(boss['actor'],f.r.wudu_tracking.marks)
  f,e=self.ready()
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in f.route(17101009,5101)))
 def baohun_pojun_roll_fixture(self):
  from static.combat.test_roll_completion_repair import audit,decorate_profile
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[19002300];p['deco_ids']=expand_groups([19002300])
  f=audit.RouteCase(decorate_profile(enhance_profile(p)));self.addCleanup(f.close);e=f.skills.entry_skills
  self.cast(f,e,17101009,5105);f.clock.advance(1.069)
  return f,e
 def test_baohun_pojun_manual_roll_issues_original_second_without_soul(self):
  f,e=self.baohun_pojun_roll_fixture()
  boss=f.r.boss;hp=boss['hp'][0];deadline=f.r.cooldowns[f.r._cd_key(17101001)]
  packets=f.route(1107001,5106)
  self.assertEqual([int.from_bytes(p[12:16],'big')for p in packets if int.from_bytes(p[4:8],'big')==0x15f],
                   [1107001,17101209])
  self.assertLess(boss['hp'][0],hp);self.assertNotIn(boss['actor'],f.r.wudu_tracking.marks)
  self.assertNotIn('baohun_armed',e.state['career_semantics']['5']['statuses'])
  self.assertEqual(f.r.cooldowns[f.r._cd_key(17101001)],deadline)
  hp=boss['hp'];f.route(1107001,5106);self.assertEqual(boss['hp'],hp)
 def test_baohun_pojun_second_action_armor_expires_and_accepted_cast_interrupts(self):
  import json
  from pathlib import Path
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  source=json.loads(Path(__file__).with_name('wudu_feique_pojun_original_20261127.json').read_bytes())
  strike,=[s for s in source['baohun_behaviors']['rows']['17101209']['strikes'] if s['role']=='mAttackerInfos']
  self.assertEqual(strike['seconds'],1)
  for elapsed,interrupt,protected in ((.999,False,True),(1.,False,False),(.3,True,False)):
   with self.subTest(elapsed=elapsed,interrupt=interrupt):
    f,e=self.baohun_pojun_roll_fixture()
    start=f.clock();f.route(1107001,5111)
    self.assertEqual(e.state['career_semantics']['5']['statuses']['baohun_second_armor']['until'],start+strike['seconds'])
    if interrupt:
     f.clock.advance(.1);f.route(17102001,5112)
     self.assertTrue(e.last_result['accepted']);self.assertEqual(e.last_result['flow'],5112)
    else:
     f.clock.advance(.1)
     self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in f.route(17101009,5113)))
    f.clock.now=start+elapsed
    hp=f.store.state.powers[0][0];incoming=CurrentDescriptionTests().attack(f,e)
    self.assertEqual(bool(incoming.modifiers.get('immune_control')),protected)
    self.assertGreater(incoming.damage_remaining,0)
    self.assertEqual(f.store.state.powers[0][0],hp-incoming.damage_remaining)
    self.assertNotIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
 def test_actual_baohun_incoming_releases_original_second_and_soul(self):
  f,e=self.ready();self.cast(f,e,17101001,4710);hp=f.r.boss['hp'][0]
  f.r._attack(f.f.terrain.point)
  self.assertEqual(f.r.boss['hp'][0],hp);self.answer_ground(f);packets=f.r._attack(f.f.terrain.point)
  self.assertLess(f.r.boss['hp'][0],hp)
  self.assertIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
  self.assertNotIn('baohun_armed',e.state['career_semantics']['5']['statuses'])
  motion=e.state['status']['wudu_baohun_incoming_motion'];self.assertTrue(motion['issued'])
  self.assertAlmostEqual(motion['endpoint'][0],f.f.terrain.point[0]-300)
  self.assertTrue(packets)
 def test_baohun_first_hit_does_not_implant_until_original_second(self):
  f,e=self.ready();self.cast(f,e,17101001,4711);pump(f,.2)
  self.assertLess(f.r.boss['hp'][0],700000);self.assertNotIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
 def test_actual_baohun_incoming_failed_store_preserves_hp_mark_rng_and_retry(self):
  f,e=self.ready();self.cast(f,e,17101001,4712)
  f.r._attack(f.f.terrain.point);self.answer_ground(f)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Baohun incoming Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(f.r.wudu_tracking.marks,{})
  f.r._attack(f.f.terrain.point);self.assertLess(f.r.boss['hp'][0],before[3]['hp'][0]);self.assertIn(f.r.boss['actor'],f.r.wudu_tracking.marks)
 def test_black_ordinary_and_three_knacks_rectangle_edges_at_impact(self):
  import math,struct
  from static.combat.test_entry_world import fixture
  for group,length,half in ((None,1050,250),(19001100,1050,250),(19001200,550,200),(19001300,550,250)):
   for rotated in (False,True):
    with self.subTest(group=group,rotated=rotated):
     f,e=self.public(8,group);actors=sorted(f.w.state['mobs'])
     points=((100,0,0),(-50,0,0),(-51,0,0),(100,half,0),(100,half+1,0),
             (length-50,-half,0),(length-49,0,0),(100,0,1))
     for actor,(x,y,layer) in zip(actors,points):
      if rotated:x,y=-y,x
      mob=f.w.state['mobs'][actor];mob['physical_position']=(1000+x,1000+y,1000,layer)
      mob['wire_position']=(1000+x,1000+y,500,layer)
     raw=fixture.request(17105001,4750,f.f.target(),direction=math.pi/2 if rotated else 0.)
     self.assertIsNone(f.w.preflight(0x172,raw));f.w.accepted(f.skills.handle_request(0x172,raw)or[])
     self.assertTrue(e.last_result['accepted'],e.last_result)
     stage,=e.pending['plan']['stages']
     self.assertEqual(stage['behavior'],171051)
     expected={19001200:(171120,0),19001300:(171051,1)}.get(group)
     if expected:
      override=struct.pack('>BiBB',59,expected[0],58,expected[1])
      for packet in (stage['open'],stage['default']):self.assertEqual(packet[-15:-8],override)
     else:self.assertIsNone(stage.get('override'))
     self.public_pump(f,1)
     hits=[v['actor'] for k,v in f.events if k=='world_mob_hit' and v['spell']==17105001]
     self.assertCountEqual(hits,[actors[i] for i in (0,1,3,5)])
 def test_black_qisha_deals_twenty_percent_more_to_each_npc_without_later_ticks(self):
  for count,ordinary,qisha in ((1,[21],[25]),(3,[33,21,33],[40,25,40])):
   for group,expected in ((None,ordinary),(19001200,qisha)):
    with self.subTest(count=count,group=group):
     f,e=self.public(count,group);before={a:n['hp'][0] for a,n in f.w.state['mobs'].items()}
     self.cast(f,e,17105001,4711);self.public_pump(f,.75)
     losses=[hp-f.w.state['mobs'][a]['hp'][0] for a,hp in before.items()]
     self.assertEqual(losses,expected)
     self.assertFalse(e.state['status'].get('career_periodic_sources'))
     self.public_pump(f,6)
     self.assertEqual([hp-f.w.state['mobs'][a]['hp'][0] for a,hp in before.items()],losses)
 def test_black_stationary_forms_use_original_windup_and_only_qisha_boosts_npc_damage(self):
  losses=[]
  for group in (19001200,19001300):
   f,e=self.public(3,group);before=copy.deepcopy(f.w.state);self.cast(f,e,17105001,4720)
   self.assertEqual(e.pending['plan']['stages'][0]['delay'],260)
   self.public_pump(f,.25);self.assertEqual(f.w.state,before)
   self.public_pump(f,1)
   self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<m['hp'][0]for a,m in before['mobs'].items()))
   losses.append([m['hp'][0]-f.w.state['mobs'][a]['hp'][0]for a,m in before['mobs'].items()])
  self.assertTrue(all(a>b for a,b in zip(*losses)))
 def test_parasite_pojun_actual_double_cast_reach_boundary(self):
  for group,distance,accepted in((None,1001,False),(17110301,2000,True),(17110301,2001,False)):
   f,e=self.ready(group);x,y,z,layer=f.f.terrain.point
   f.r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer));f.route(17110001,4721)
   self.assertEqual(e.last_result['accepted'],accepted,e.last_result)
   if accepted:self.assertIn('parasite:'+str(f.r.boss['actor']),e.state['career_semantics']['5']['statuses'])
 def test_kuang_pojun_actual_drinking_hits_neighbours_and_attack_expires_at_twenty_seconds(self):
  from native_dungeon_damage import player_from_profile
  f,e=self.public(3,19003300);target=f.f.target()
  f.w.state['mobs'][target]['hp']=(20,112)
  before=copy.deepcopy(f.w.state);base=player_from_profile(e.profile,e.actor)
  self.cast(f,e,17121901,4722);self.public_pump(f,.4)
  self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<m['hp'][0]for a,m in before['mobs'].items()),f.events[-8:])
  leases=e.state['status']['career_effect_leases']
  row,=[v for v in leases.values() if v['source']==17121901]
  self.assertEqual((row['target'],row['modifiers']),(e.actor,{'external_attack_multiplier':1.1}))
  self.assertAlmostEqual(row['until'],120.05)
  f.clock.now=row['until']-.001
  self.assertEqual(e.modify_combatant(base).stats.external_attack,tuple(v*1.1 for v in base.stats.external_attack))
  f.clock.now=row['until']
  self.assertEqual(e.modify_combatant(base).stats.external_attack,base.stats.external_attack)

 def test_kuang_pojun_external_attack_changes_actual_damage_and_preserves_critical_rolls(self):
  import native_career_image_damage as image_damage
  from native_dungeon_damage import player_from_profile
  trials=[]
  for group in (None,19003300):
   f,e=self.public(3,group)
   e.profile['fight'][7:9]=[1000,2000]
   for mob in f.w.state['mobs'].values():
    mob['hp']=f.w.entries[mob['point_id']]['hp']=(700000,700000)
    mob['original_definition']=copy.deepcopy(mob['original_definition'])
    mob['original_definition']['attributes']['nMAX_HP']=700000
   first=f.f.target();mob=f.w.state['mobs'][first]
   mob['hp']=f.w.entries[mob['point_id']]['hp']=(140000,700000)
   self.cast(f,e,17121901,4722);self.public_pump(f,.4);f.clock.now+=.2
   second=next(actor for actor in sorted(f.w.visible)if actor!=first);f.f.target=lambda:second
   stats=[];plans=[];quote_player=image_damage.quote_player
   def capture(phase,owner,skill,caster,target,**kwargs):
    stats.append(caster.stats)
    plan=quote_player(phase,owner,skill,caster,target,**kwargs);plans.append(plan);return plan
   baseline=player_from_profile(e.profile,e.actor).stats
   before={a:n['hp'][0] for a,n in f.w.state['mobs'].items()}
   f.w.rng.seed(1)
   with patch.object(image_damage,'quote_player',side_effect=capture):
    self.cast(f,e,17100001,4801);self.public_pump(f,.4)
   self.assertEqual(len(plans),3)
   for st,plan in zip(stats,plans):
    self.assertEqual(st.external_attack,(1100,2200) if group else (1000,2000))
    self.assertEqual((st.internal_attack,st.crit_rate),(baseline.internal_attack,baseline.crit_rate))
    self.assertEqual(before[plan['target']]-f.w.state['mobs'][plan['target']]['hp'][0],plan['damage'])
   trials.append([(p['damage'],p['hits'][0]) for p in plans])
  for (normal,a),(enhanced,b) in zip(*trials):
   self.assertGreater(enhanced,normal)
   self.assertEqual((a['rolls'],a['critical'],a['crit_chance']),(b['rolls'],b['critical'],b['crit_chance']))
  self.assertTrue(any(not hit['critical'] for damage,hit in trials[1]))
 def test_kuang_pojun_drinking_threshold_and_refresh_without_stacking(self):
  from native_dungeon_damage import player_from_profile
  f,e=self.public(3,19003300);base=player_from_profile(e.profile,e.actor)
  actors=sorted(f.w.visible)
  for mob in f.w.state['mobs'].values():
   mob['hp']=f.w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes']['nMAX_HP']=700000
  for i,(now,hp) in enumerate(((100,140001),(110,140000),(119,140000))):
   f.clock.now=now;actor=actors[i];f.f.target=lambda:actor
   mob=f.w.state['mobs'][actor];mob['hp']=f.w.entries[mob['point_id']]['hp']=(hp,700000)
   self.cast(f,e,17121901,4901+i);self.public_pump(f,.4)
   leases=[v for v in e.state['status'].get('career_effect_leases',{}).values() if v['source']==17121901]
   self.assertEqual(len(leases),int(i>0))
   if leases:
    self.assertAlmostEqual(leases[0]['until'],now+20.05)
    self.assertEqual(e.modify_combatant(base).stats.external_attack,tuple(v*1.1 for v in base.stats.external_attack))
 def test_kuang_pojun_uses_original_extended_drinking_and_target_exclusion(self):
  from static.shenbing.test_passive_damage import progress
  for level,hp,excluded,qualified in ((28,168000,False,True),(28,168001,False,False),
                                      (32,210000,False,True),(32,210001,False,False),(32,140000,True,False)):
   with self.subTest(level=level,hp=hp,excluded=excluded):
    f,e=self.public(2,19003300);target=f.f.target()
    state=copy.deepcopy(f.store.state);state.shenbing=progress(level);f.store._commit(state)
    for actor,mob in f.w.state['mobs'].items():
     mob['hp']=f.w.entries[mob['point_id']]['hp']=(hp if actor==target else 700000,700000)
     mob['original_definition']=copy.deepcopy(mob['original_definition'])
     mob['original_definition']['attributes']['nMAX_HP']=700000
    self.cast(f,e,17121901,4910)
    if excluded:
     e.state['buffs'].setdefault(str(target),{})['151110']=dict(id=151110,group=151110,until=f.clock()+5,
         native=True,source=target,definition_captured=True,serial=1,categories=[])
    self.public_pump(f,.4)
    self.assertLess(f.w.state['mobs'][target]['hp'][0],hp)
    neighbor=next(mob for actor,mob in f.w.state['mobs'].items() if actor!=target)
    self.assertEqual(neighbor['hp'][0]<700000,qualified)
    leases=e.state['status'].get('career_effect_leases',{}).values()
    self.assertEqual(any(v['source']==17121901 for v in leases),qualified)
 def test_kuang_pojun_area_store_failure_keeps_all_targets_and_retries_once(self):
  f,e=self.public(3,19003300);target=f.f.target();f.w.state['mobs'][target]['hp']=(20,112)
  self.cast(f,e,17121901,4723);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,f.w.state,f.w.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual drinking area Store')):self.assertEqual(f.w.accepted(raw),[])
  self.assertEqual((e.state,f.w.state,f.w.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.now+=.31;f.w.accepted(f.skills.poll_replies())
  self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<m['hp'][0]for a,m in before[1]['mobs'].items()))
  leases=[v for v in e.state['status']['career_effect_leases'].values() if v['source']==17121901]
  self.assertEqual(len(leases),1);self.assertEqual(leases[0]['modifiers'],dict(external_attack_multiplier=1.1))
  done=copy.deepcopy((e.state,f.w.state));f.w.accepted(raw);self.assertEqual((e.state,f.w.state),done)
 def test_soul_qisha_exact_five_percent_once_and_ends_on_activation(self):
  from native_career_target_conditions import values
  from native_career_mechanic_facts import augment
  from native_entry_runtime import _snapshot
  f,e=self.ready(19004200);self.cast(f,e,17121901,4750);pump(f,.2);f.clock.advance(.7)
  target=f.r.boss['actor'];self.assertEqual(values(e,target)['incoming_damage_multiplier'],1.05)
  context=_snapshot(f.r,dict(spell=17100001,flow=4751,target=target,observe_only=True))
  facts=augment(f.r,e,context,root=17100001,flow=4751,generation=e.generation)
  self.assertIn('wudu_soul_vulnerability',facts['existing_effects'])
  self.cast(f,e,17112001,4751);self.assertEqual(values(e,target).get('incoming_damage_multiplier',1),1)
 def test_soul_wuqu_actual_activation_doubles_and_five_second_debuff_excludes_armor(self):
  from native_career_target_conditions import values
  losses=[]
  for group,armor in((None,False),(19004100,False),(19004100,True)):
   f,e=self.ready(group);f.r.boss['super_armor']=armor;self.cast(f,e,17121901,4752);pump(f,.2);f.clock.advance(.7)
   before=f.r.boss['hp'][0];f.r.rng.seed(1);self.cast(f,e,17112001,4753);losses.append(before-f.r.boss['hp'][0])
   expected=.7 if group and not armor else 1
   self.assertEqual(values(e,f.r.boss['actor']).get('outgoing_damage_multiplier',1),expected)
   f.clock.advance(5.01);self.assertEqual(values(e,f.r.boss['actor']).get('outgoing_damage_multiplier',1),1)
  self.assertTrue(abs(losses[1]-2*losses[0])<=1,losses)
 def test_shenyi_at_soul_deadline_consumes_expiry_in_cast_transaction_once(self):
  from native_career_target_conditions import values
  import native_career_wudu_tracking as tracking
  f,e=self.ready(19004100);self.cast(f,e,17121901,4830);pump(f,.2)
  target=f.r.boss['actor'];deadline=f.r.wudu_tracking.marks[target][1]
  f.clock.advance(deadline-f.clock());maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  hp=f.r.boss['hp'][0];proposals=[];original=tracking.prepare
  def capture(*args,**kwargs):
   proposal=original(*args,**kwargs)
   if proposal is not None:proposals.append(proposal)
   return proposal
  with patch.object(tracking,'prepare',side_effect=capture),patch.object(f.store,'_commit',wraps=f.store._commit)as writes:
   self.cast(f,e,17112001,4831)
  self.assertEqual(writes.call_count,1)
  consumes=[row for p in proposals for row in p.handled if row['kind']=='tracking_consume']
  self.assertEqual([(row['target'],row['reason'])for row in consumes],[(target,'expiry')])
  bursts=[row for p in proposals for row in p.actions if row['kind']=='soul_damage']
  self.assertEqual([(row['reason'],row['multiplier'])for row in bursts],[('expiry',1)])
  self.assertLess(f.r.boss['hp'][0],hp);self.assertNotIn(target,f.r.wudu_tracking.marks)
  self.assertEqual(f.effect.powers[9],(maximum*30//100,maximum))
  self.assertEqual(values(e,target).get('outgoing_damage_multiplier',1),1)
  settled=(f.r.boss['hp'],tuple(f.effect.powers[9]));pump(f,.5)
  self.assertEqual((f.r.boss['hp'],tuple(f.effect.powers[9])),settled)

 def test_shaqi_real_role_speed_and_external_factor_are_single_and_condition_bound(self):
  from pathlib import Path
  from native_roles import Roles
  from native_career_speed_owner import KEY
  from native_career_mechanic_facts import augment
  from native_entry_runtime import _snapshot
  import native_career_tick_owner as tick
  f,e=self.ready();f.c.role=dict(actor_id=e.actor,career=5)
  f.c.roles=Roles(parasite_tests.audit.CORE/'player_speed_candidate.dat',Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  self.cast(f,e,17100001,4754);pump(f,.2);f.clock.advance(1.1);p=tick.prepare(e);tick.commit(p)
  self.assertEqual(e.state['status'][KEY]['effective'][0],600)
  context=_snapshot(f.r,dict(spell=17100001,flow=4755,target=f.r.boss['actor'],observe_only=True))
  facts=augment(f.r,e,context,root=17100001,flow=4755,generation=e.generation)
  self.assertIn('wudu_shaQi',facts['existing_effects'])
  base=f.r._player(f.f.terrain.point);enhanced=e.modify_combatant(base)
  self.assertEqual(enhanced.stats.external_attack,base.stats.external_attack)
  import native_wudu_mechanics as mechanics
  quote=mechanics.evaluate('before_damage',e.profile,e.state,facts)
  self.assertEqual(quote.modifiers['damage_multiplier'],1.1)
  self.assertNotIn('external_attack_multiplier',quote.modifiers)
  f.effect.powers[9]=(1,f.effect.powers[9][1]);self.assertEqual(e.modify_combatant(base).stats.external_attack,base.stats.external_attack)
  f.clock.advance(1.1);p=tick.prepare(e);tick.commit(p);self.assertEqual(e.state['status'][KEY]['effective'][0],500)
 def test_shaqi_actual_primary_damage_is_one_point_one_times_under_same_rng(self):
  import native_career_image_damage as image_damage
  import native_career_tick_owner as tick
  def quote_at(full,flow):
   f,e=self.ready();self.cast(f,e,17100001,flow);pump(f,.2)
   maximum=f.effect.powers[9][1];self.assertGreater(maximum,1)
   f.effect.powers[9]=(maximum if full else maximum-1,maximum)
   f.clock.advance(1.1);p=tick.prepare(e);tick.commit(p)
   f.r.rng.seed(8341);plans=[];original=image_damage.quote_player
   def capture(*args,**kwargs):
    plan=original(*args,**kwargs);plans.append(plan);return plan
   with patch.object(image_damage,'quote_player',side_effect=capture):
    self.cast(f,e,17100001,flow+1);pump(f,.2)
   self.assertEqual(len(plans),1)
   return plans[0]['damage'],plans[0]['target']
  full,full_target=quote_at(True,4800);almost_full,almost_full_target=quote_at(False,4800)
  self.assertEqual(full_target,almost_full_target)
  self.assertGreater(almost_full,0);self.assertGreater(full,almost_full)
  self.assertLessEqual(abs(full-almost_full*1.1),2)
 def test_shaqi_actual_tracking_soul_damage_is_one_point_one_times_once(self):
  import native_career_action_owner as action_owner
  import native_career_wudu_tracking as tracking
  def quote_at(full,flow):
   f,e=self.public(1);self.cast(f,e,17121901,flow);self.public_pump(f,.2);f.clock.now+=.4
   self.assertEqual(len(tracking._tracker(f.w).marks),1)
   maximum=f.effect.powers[9][1];self.assertGreater(maximum,1)
   f.effect.powers[9]=(maximum if full else maximum-1,maximum);f.w.rng.seed(6283)
   proposals=[];original=action_owner.prepare_actions
   def capture(*args,**kwargs):
    proposal=original(*args,**kwargs);proposals.append(proposal);return proposal
   with patch.object(action_owner,'prepare_actions',side_effect=capture):
    self.cast(f,e,17112001,flow);self.public_pump(f,.3)
   plans=[q['damage_plan']for proposal in proposals for q in proposal.quotes
    if q['damage_plan'].get('source_career_root')==17131101]
   self.assertEqual(len(plans),1)
   return plans[0]['damage'],next(q['target']for proposal in proposals for q in proposal.quotes
    if q['damage_plan'].get('source_career_root')==17131101)
  full,full_target=quote_at(True,4820);almost_full,almost_full_target=quote_at(False,4820)
  self.assertEqual(full_target,almost_full_target)
  self.assertGreater(almost_full,0);self.assertGreater(full,almost_full)
  self.assertLessEqual(abs(full-almost_full*1.1),2)
 def test_soul_head_recovers_more_than_normal_npc_from_same_settler(self):
  values=[]
  for kind in('ET_MONSTER','ET_BOSS'):
   f,e=self.ready();f.r.boss['row']=copy.deepcopy(f.r.boss['row']);f.r.boss['row']['original_definition']['attributes']['enumNpcType']=kind
   self.cast(f,e,17121901,4713);pump(f,.2);f.clock.advance(.6);maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
   self.cast(f,e,17112001,4714);values.append(f.effect.powers[9][0])
  self.assertEqual(values,[maximum*20//100,maximum*30//100])
 def test_soul_pojun_actual_burst_damages_nearby_and_infects_unmarked_once(self):
  import native_career_wudu_tracking as tracking
  f,e=self.public(3,19004300);self.cast(f,e,17121901,4715);self.public_pump(f,.2)
  t=tracking._tracker(f.w);self.assertEqual(len(t.marks),1);first=set(t.marks);before=copy.deepcopy(f.w.state)
  f.clock.now+=.6;maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writes:self.cast(f,e,17112001,4716)
  self.assertEqual(writes.call_count,1);self.assertEqual(set(t.marks),set(f.w.visible)-first)
  self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<row['hp'][0]for a,row in before['mobs'].items()))
  self.assertEqual(f.effect.powers[9][0],maximum//5)
 def test_feique_actual_multiple_targets_grant_six_second_twelve_percent_reduction(self):
  f,e=self.public(3);self.cast(f,e,17104001,4717);self.public_pump(f,1.2)
  row=e.state['career_semantics']['5']['statuses']['feique_reduction']
  self.assertAlmostEqual(row['reduction'],.24);self.assertTrue(5<row['until']-f.clock()<=6)
 def test_lingshe_actual_all_three_hits_commit_grounded_pull(self):
  f,e=self.public(3);self.cast(f,e,17106001,4760);self.public_pump(f,1)
  rows=[v for k,v in f.events if k=='career_target_motion_committed']
  self.assertEqual(len(rows),1);self.assertEqual(len(rows[0]['handled']),3);self.assertFalse(rows[0]['skipped'])
 def test_feique_actual_whiff_refunds_half_paid_and_wuqu_respects_six_metres(self):
  f,e=self.public(1);node=f.w.state['mobs'][f.f.target()]
  x,y,z,layer=node['physical_position'];node['physical_position']=(x+1000,y,z,layer)
  x,y,z,layer=node['wire_position'];node['wire_position']=(x+1000,y,z,layer)
  maximum=f.effect.powers[9][1];self.cast(f,e,17104001,4761);paid=maximum-f.effect.powers[9][0]
  self.public_pump(f,1.2);self.assertEqual(f.effect.powers[9][0],maximum-paid+paid//2)
  for group in (None,19002100):
   f,e=self.public(1,group);node=f.w.state['mobs'][f.f.target()]
   x,y,z,layer=node['physical_position'];node['physical_position']=(1650,y,z,layer)
   x,y,z,layer=node['wire_position'];node['wire_position']=(1650,y,z,layer)
   before=node['hp'][0];self.cast(f,e,17104001,4762);self.public_pump(f,1.2)
   self.assertEqual(f.w.state['mobs'][f.f.target()]['hp'][0],before)
 def test_feique_wuqu_private_landing_respects_original_radius(self):
  for group in (None,19002100):
   for distance in (600,601):
    with self.subTest(group=group,distance=distance):
     f,e=self.ready(group);boss=f.r.boss;x,y,z,layer=boss['physical']
     f.f.terrain.point=(x+distance,y,z,layer)
     self.cast(f,e,17104001,4970);hp=boss['hp'][0]
     f.clock.advance(.90001);f.r._poll_feique_landing()
     self.assertEqual(hp>boss['hp'][0],distance==600)
     hits=[v for k,v in f.events if k=='dungeon_player_hit']
     self.assertEqual([v['resolved']for v in hits],[17104301]if distance==600 else[])
 def test_feique_actual_seven_targets_cap_reduction_at_sixty_percent(self):
  f,e=self.public(7);self.cast(f,e,17104001,4763);self.public_pump(f,1.2)
  self.assertEqual(e.state['career_semantics']['5']['statuses']['feique_reduction']['reduction'],.6)
 def test_feique_pojun_selected_ground_both_entries_original_cast_and_cylinder(self):
  from static.combat.test_basic_attack_real_routes import watch_numbers,fallback_rows
  for private in (False,True):
   for dx,dz,hit in ((600,300,True),(601,0,False),(0,301,False)) if private else ((600,300,True),):
    with self.subTest(private=private,dx=dx,dz=dz):
     f,e=self.ready(19002300) if private else self.public(5,19002300)
     owner=f.r if private else f.w
     notices=watch_numbers(owner,owner.c.npcs.scene,e.actor,owner.c.npcs.map_id)
     if private:
      x,y,z,l=f.f.terrain.point;nodes=[owner.boss];points=[(2500+dx,dz)]
     else:
      x,y,z=f.w._sample()['physical_position'];l=f.w._sample()['position'][3]
      nodes=sorted(owner.state['mobs'].values(),key=lambda m:m['actor'])
      points=[(100,0),(2500,0),(2500+dx,dz),(3101,0),(2500,301)]
     actors=[n['actor'] for n in nodes];hp=[n['hp'][0] for n in nodes]
     for n,(offset,height) in zip(nodes,points):
      pos=(x+offset,y,z+height,l);wire=(pos[0],y,round(pos[2]/2),l)
      if private:n.update(physical=pos,wire=wire)
      else:n.update(physical_position=pos,wire_position=wire)
     self.assertEqual(self.ground_request(f,e,17104404,6321,2500,hover=actors[0]),[])
     self.assertTrue(e.last_result['pending_ground'])
     ticket=e._feique_ground['ticket']
     self.assertEqual(self.ground_request(f,e,17104404,6321,1),[])
     self.assertTrue(self.ground_request(f,e,17104404,6322,5))
     self.assertEqual(e._feique_ground['ticket'],ticket)
     packets=self.complete_ground(f,e)
     self.assertIn(17104404,[int.from_bytes(p[12:16],'big') for p in packets if int.from_bytes(p[4:8],'big')==0x15f])
     phase,=e.pending['plan']['stages'];self.assertEqual((phase['skill'],phase['delay']),(17104404,810))
     self.assertEqual([n['hp'][0] for n in nodes],hp)
     if private:pump(f,1.2)
     else:self.public_pump(f,1.2)
     after=[owner.boss['hp'][0]] if private else [owner.state['mobs'][a]['hp'][0] for a in actors]
     self.assertEqual([a>b for a,b in zip(hp,after)],[hit] if private else [False,True,True,False,False])
     self.assertEqual(self.ground_request(f,e,17104001,6321,2500),[])
     expected=sorted((actor,before-hp_now,hp_now)for actor,before,hp_now in zip(actors,hp,after) if before>hp_now)
     self.assertEqual(sorted((int(h['target']),h['amount'],h['current_hp'])for h in fallback_rows(notices)),expected)
 def test_feique_pojun_invalid_point_airborne_and_scene_cancel_remain_unpaid(self):
  f,e=self.ready(19002300);owner=f.r;before=tuple(f.effect.powers[9])
  for i,(dx,layer) in enumerate(((2501,0),(100,1))):
   rejected=self.ground_request(f,e,17104404,6340+i,dx,layer=layer)
   self.assertEqual(int.from_bytes(rejected[0][12:16],'big'),17104404)
   self.assertFalse(e.last_result['accepted']);self.assertNotIn(17104001,owner.cooldowns)
  self.ground_request(f,e,17104404,6342,100)
  job=e._feique_ground;self.answer_ground(f)
  source=f.f.terrain.results[job['ticket']]['points'][1];source['physical_z']-=301
  owner.accepted(f.skills.poll_replies());self.assertFalse(e.last_result['accepted'])
  self.assertIsNone(e._feique_ground);self.assertNotIn(17104001,owner.cooldowns)
  self.ground_request(f,e,17104404,6343,100);self.assertIsNotNone(e._feique_ground)
  e.reset();self.answer_ground(f);owner.accepted(f.skills.poll_replies())
  self.assertIsNone(e._feique_ground);self.assertNotIn(17104001,owner.cooldowns)
  self.assertEqual(f.effect.powers[9],before)
 def test_feique_pojun_npc_hurt_time_and_immunity_at_selected_ground(self):
  from native_career_effects import controlled
  for private in (False,True):
   with self.subTest(private=private):
    f,e=self.ready(19002300) if private else self.public(3,19002300)
    owner=f.r if private else f.w
    if private:
     x,y,z,l=f.f.terrain.point;nodes=[owner.boss]
    else:
     x,y,z=owner._sample()['physical_position'];l=owner._sample()['position'][3]
     nodes=sorted(owner.state['mobs'].values(),key=lambda m:m['actor'])
     nodes[1]['super_armor']=True;nodes[2]['control_immune']=True
    ids=[n['actor'] for n in nodes];hp=[n['hp'][0] for n in nodes]
    for n in nodes:
     if private:n.update(physical=(x+1800,y,z,l),wire=(x+1800,y,10,l))
     else:n.update(physical_position=(x+1800,y,z,l),wire_position=(x+1800,y,500,l))
    self.ground_request(f,e,17104404,6379,1800);self.complete_ground(f,e)
    for _ in range(30):
     if private:
      start=f.clock();pump(f,.05)
     else:
      self.public_pump(f,.05);start=f.clock()
     if controlled(e,ids[0]):break
    controls=e.state['status']['career_controls']
    self.assertEqual(set(controls),{str(ids[0])})
    own=e.state['career_semantics']['5']['statuses']
    self.assertNotIn('feique_reduction',own);self.assertNotIn('feique_control_immunity',own)
    row=controls[str(ids[0])];self.assertEqual(row['control'],'hit_stun')
    self.assertAlmostEqual(row['until']-start,2.)
    after=[owner.boss['hp'][0]] if private else [owner.state['mobs'][a]['hp'][0] for a in ids]
    self.assertTrue(all(before>current for before,current in zip(hp,after)))
    f.clock.now=row['until']-.001;self.assertTrue(controlled(e,ids[0]))
    f.clock.now=row['until'];self.assertFalse(controlled(e,ids[0]))
 def test_feique_pojun_payment_failure_retries_original_form_once(self):
  for private in (False,True):
   with self.subTest(private=private):
    f,e=self.ready(19002300) if private else self.public(1,19002300)
    owner=f.r if private else f.w;original=owner.store.path.read_bytes()
    self.ground_request(f,e,17104404,6325)
    with patch.object(owner.store,'_commit',side_effect=OSError('temporary fee write failure')):
     failed=self.complete_ground(f,e)
    self.assertFalse(e.last_result['accepted']);self.assertEqual(owner.store.path.read_bytes(),original)
    self.assertNotIn(17104001,owner.cooldowns);self.assertIsNone(e._feique_ground)
    self.assertEqual(int.from_bytes(failed[0][12:16],'big'),17104404)
    self.ground_request(f,e,17104404,6325);self.complete_ground(f,e)
    self.assertTrue(e.last_result['accepted']);self.assertEqual(owner.cooldowns[17104001],f.clock()+30)
    self.assertEqual(self.ground_request(f,e,17104404,6325),[])
 def test_feique_pojun_equipped_native_replacement_sent_once_and_revoked(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  f,e=self.public(1,19002300);w=f.skills.wudu_advanced
  packets=f.skills.poll_replies();first=w._pojun_form_instance
  add=build_buff_add(e.actor,171245,e.actor,first,0,run_forever=True)
  self.assertEqual(packets.count(add),1);self.assertNotIn(add,f.skills.poll_replies())
  e.profile['_knack_deco_groups']=[];e.profile['deco_ids']=[];e._refresh_resources()
  remove=build_buff_remove(e.actor,171245,first)
  self.assertIn(remove,f.skills.poll_replies());self.assertNotIn(remove,f.skills.poll_replies())
  self.assertTrue(self.ground_request(f,e,17104404,6344,100));self.assertNotIn(17104001,f.w.cooldowns)
 def test_feique_pojun_free_cast_and_thirty_second_cooldown_at_both_entries(self):
  from cooldown_protocol import decode_cooldown
  for private in (False,True):
   for current in (0,1000):
    with self.subTest(private=private,current=current):
     f,e=self.ready(19002300) if private else self.public(1,19002300)
     owner=f.r if private else f.w;root=17104001;start=f.clock()
     f.effect.powers[9]=(current,1000)
     for i,(offset,accepted) in enumerate(((0,True),(29.999,False),(30,True))):
      f.clock.now=start+offset;flow=8930+i;packets=self.ground_request(f,e,root,flow)
      if getattr(e,'_feique_ground',None):packets+=self.complete_ground(f,e)
      rows=[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269
            for r in decode_cooldown(p)[1] if r.id==root]
      self.assertEqual([(r.left,r.total) for r in rows],[(30000,30000)] if accepted else [])
      self.assertEqual(e.last_result.get('flow')==flow and e.last_result['accepted'],accepted)
      self.assertEqual(owner.cooldowns[root],start+(60 if i==2 else 30))
      self.assertEqual(f.effect.powers[9],(current,1000))
 def test_feique_actual_single_qisha_and_pojun_damage_counts(self):
  losses=[]
  for count,group in((1,None),(1,19002200),(3,None),(3,19002300),(3,19002200)):
   f,e=self.public(count,group);before={a:m['hp'][0]for a,m in f.w.state['mobs'].items()}
   self.cast(f,e,17104001,4764);self.public_pump(f,1.2)
   losses.append([before[a]-m['hp'][0]for a,m in f.w.state['mobs'].items()])
  self.assertTrue(abs(losses[0][0]-losses[2][1]*1.5)<=1)
  self.assertTrue(abs(losses[1][0]-losses[0][0]*1.3)<=1)
  self.assertTrue(all(abs(b-a*1.3)<=1 for a,b in zip(losses[2],losses[4])))
  self.assertTrue(all(value>0 for value in losses[3]))
 def test_actual_suoming_launch_wait_ten_seconds_and_black_wuqu_clears_it(self):
  f,e=self.ready(19001100);self.cast(f,e,17107001,4765);pump(f,.2);f.clock.advance(.7)
  self.cast(f,e,17100001,4766);pump(f,.2)
  first=e.state['career_semantics']['5']['counters']['launch_ready_at'];self.assertTrue(first>f.clock()+9)
  f.clock.advance(.7);self.cast(f,e,17100001,4767);pump(f,.2)
  self.assertEqual(e.state['career_semantics']['5']['counters']['launch_ready_at'],first)
  f.clock.advance(.7);self.cast(f,e,17105001,4768);pump(f,.6)
  self.assertLess(e.state['career_semantics']['5']['counters']['launch_ready_at'],first)
  f.clock.advance(.3);self.cast(f,e,17100001,4769);pump(f,.2)
  self.assertGreater(e.state['career_semantics']['5']['counters']['launch_ready_at'],first)
 def test_feique_owned_mark_pursuit_uses_current_thirty_eight_metre_boundary(self):
  for distance,expected in((3800,17104201),(3801,17104101)):
   f,e=self.ready();self.cast(f,e,17121901,4718);pump(f,.2);f.clock.advance(.6)
   x,y,z,layer=f.f.terrain.point;f.r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer))
   self.cast(f,e,17104001,4719)
   self.assertEqual(f.skills.wudu_advanced.last_result['visual_branch'],expected)

if __name__=='__main__':unittest.main()
