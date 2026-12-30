"""神威当前描述：实际Entry、技能报价与临时Store回归。"""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route,pump
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile


class ShenweiDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,groups=()):
  p=copy.deepcopy(self.profiles[2]);p['_description_semantics_enabled']=True
  if groups:p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(groups));p=enhance_profile(p)
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def cast(self,f,e,root,flow):
  route(f,root,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.last_result['flow'],flow)
 def set_boss_hp(self,w,pair):
  draft=copy.deepcopy(w.store.state)
  draft.travel['instance']['hp'][str(w.boss['actor'])]=list(pair)
  w.store._commit(draft);w.boss['hp']=pair
 def next_default(self,f,e):
  for _ in range(100):
   f.clock.advance(.05)
   for raw in f.skills.poll_replies():
    owned=e.authorize(raw)
    if owned and owned['kind']=='default':return raw
    f.r.accepted([raw])
  self.fail('实际原DEFAULT未发出')
 def public(self,count=3,groups=()):
  from static.combat import test_entry_world as world
  from native_dungeon_damage import TYPE_WIRES
  world.WorldEntryTests.setUpClass();p=copy.deepcopy(self.profiles[2]);p['_description_semantics_enabled']=True
  if groups:p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(groups));p=enhance_profile(p)
  for i in(2,3,7,8,*[v[0]for v in TYPE_WIRES.values()]):p['fight'][i]=0
  old=world.fixture.Catalog.__init__
  def catalog(c):
   old(c);seed=c.data['points'][0];c.data['points']=[dict(seed,point_id=i,x=1100+(i-1)*60)for i in range(1,count+1)]
  f=world.WorldEntryTests()
  with patch.object(world.fixture.RuntimeTests,'profile',p),patch.object(world.fixture.Catalog,'__init__',catalog):f.setUp()
  self.addCleanup(f.doCleanups);f.c.session_nonce='shenwei-public-description'
  f.c.npcs.scene='b'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.w);f.w.rng.seed(1);return f,f.w,f.skills.entry_skills
 def test_backwater_pojun_actual_three_controls_extend_and_reset_once(self):
  from native_skill_cooldowns import binding
  key=binding(15310001)['cd_id']
  for resisted,count in((None,3),('control_immune',2),('super_armor',2),('superarmor',2)):
   with self.subTest(resisted=resisted):
    f,w,e=self.public(groups=[15311201]);f.route(15310001,4241);self.assertTrue(e.last_result['accepted'],e.last_result)
    deadline=w.cooldowns[key];f.f.clock.now+=.45
    if resisted:next(iter(w.state['mobs'].values()))[resisted]=True
    with patch.object(w.store,'_commit',wraps=w.store._commit)as writes:f.route(15311001,4242)
    self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(writes.call_count,1)
    s=e.state['career_semantics']['2']['statuses']['backwater']
    self.assertEqual(s['control_hit_count'],count);self.assertEqual(s['until'],f.f.clock()+17+count*3)
    self.assertEqual(w.cooldowns[key],f.f.clock()if count==3 else deadline)
    before=copy.deepcopy((s,w.cooldowns));f.route(15311001,4242);f.drain(.2)
    self.assertEqual((e.state['career_semantics']['2']['statuses']['backwater'],w.cooldowns),before)
 def test_backwater_pojun_store_failure_does_not_control_extend_or_reset(self):
  f,w,e=self.public(groups=[15311201]);f.route(15310001,4243);self.assertTrue(e.last_result['accepted'],e.last_result);f.f.clock.now+=.45
  before=copy.deepcopy((e.state,w.state,w.store.state,w.cooldowns,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('backwater control Store failed')):f.route(15311001,4244)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.state,w.store.state,w.cooldowns,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  f.route(15311001,4245);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.state['career_semantics']['2']['statuses']['backwater']['control_hit_count'],3)
 def test_actual_backwater_tiger_25m_and_direct_dragon_extra90cm(self):
  for root,back,distance,hit in((15305001,False,1501,False),(15305001,True,2500,True),
      (15305001,True,2501,False),(15303001,False,590,True),(15303001,False,591,False)):
   with self.subTest(root=root,back=back,distance=distance):
    f,w,e=self.ready();before=copy.deepcopy(e.profile)
    if back:self.cast(f,e,15311001,4250);f.clock.advance(.5)
    x,y,z,layer=f.f.terrain.point;w.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer))
    hp=w.boss['hp'];route(f,root,4251);pump(f,2)
    self.assertEqual(w.boss['hp'][0]<hp[0],hit,[(k,v)for k,v in f.events if 'rejected'in k or 'exception'in k])
    self.assertEqual(e.profile,before)
 def test_three_target_dragon_hit_extends_guard_only_once_per_cast(self):
  f,w,e=self.public();f.route(15310001,4252);self.assertTrue(e.last_result['accepted'],e.last_result);start=f.f.clock()
  f.f.clock.now+=.36;f.route(15303001,4253);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(1)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==15303001]
  self.assertEqual(len(hits),3)
  guard=e.state['career_semantics']['2']['statuses']['no_control'];self.assertEqual(guard['extensions'],1)
  self.assertEqual(guard['until'],start+5)
 def test_liefeng_qisha_actual_area_only_selected_variant(self):
  counts=[]
  for groups in((),(15314200,)):
   f,w,e=self.public(groups=groups);f.route(15314001,4254);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.9)
   f.route(15303001,4255);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(1)
   hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==15303001]
   counts.append(len(hits));self.assertTrue(all(v['damage']>0 for v in hits))
  self.assertEqual(counts,[1,3])
 def test_backwater_pojun_actual_many_control_targets_caps_at40_seconds(self):
  f,w,e=self.public(count=9,groups=[15311201]);f.route(15311001,4256);self.assertTrue(e.last_result['accepted'],e.last_result)
  s=e.state['career_semantics']['2']['statuses']['backwater'];self.assertEqual(s['control_hit_count'],9)
  self.assertEqual(s['until']-f.f.clock(),40)
 def test_kuanglong_real_hit_restores_nine_percent_once_and_backwater_locks(self):
  for back in(False,True):
   f,w,e=self.ready()
   if back:self.cast(f,e,15311001,4257);f.clock.advance(.5)
   maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
   self.cast(f,e,15309001,4258);pump(f,2)
   self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==15309001 for k,v in f.events))
   self.assertEqual(f.effect.powers[9][0],0 if back else int(maximum*.09))
 def test_tiger_longzhu_actual_quote_uses_current_attack_ten_percent(self):
  import native_career_phase_bridge as bridge
  original=bridge.bind_math;observed=[]
  def bind(values,**identity):
   result=original(values,**identity)
   if identity['root']==15305001:observed.append(result)
   return result
  f,w,e=self.ready();stats=w._player(f.f.terrain.point).stats
  expected=(sum(stats.external_attack)+sum(stats.internal_attack))*.05
  with patch.object(bridge,'bind_math',side_effect=bind):self.cast(f,e,15305001,4259);pump(f,1)
  self.assertTrue(observed);self.assertTrue(all(m.raw_add==expected for m in observed))
  self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==15305001 and v['damage']>0 for k,v in f.events))
 def test_tiger_dragon_counter_superarmor_lasts_only_for_committed_phase(self):
  from native_player_combat_control import superarmor
  for followup in(False,True):
   with self.subTest(followup=followup):
    f,w,e=self.ready()
    if followup:self.cast(f,e,15305001,4280);pump(f,1)
    self.cast(f,e,15303001,4281)
    self.assertEqual(superarmor(e,e.state,e.scope,f.clock()),followup)
    pump(f,2)
    self.assertFalse(superarmor(e,e.state,e.scope,f.clock()))
 def test_actual_tianlong_original_charge_and_hit_granted_instant_recast(self):
  f,w,e=self.ready();self.cast(f,e,15307001,4260)
  self.assertEqual(e.pending['plan']['stages'][0]['delay'],800);hp=w.boss['hp'];pump(f,.5);self.assertEqual(w.boss['hp'],hp)
  pump(f,.5);self.assertLess(w.boss['hp'][0],hp[0]);self.cast(f,e,15307001,4261)
  self.assertEqual(e.pending['plan']['stages'][0]['delay'],0);pump(f,.2)
  self.assertEqual(e.state['status']['career_controls'][str(w.boss['actor'])]['control'],'knockdown')
 def test_tiger_qisha_paid_rating_and_instant_without_hit_until_twenty_five_seconds(self):
  import native_career_incoming as incoming
  f,w,e=self.ready([15305200]);f.c.profile['fight'][97]=200
  start=f.clock();before=copy.deepcopy(e.state)
  with patch.object(w.store,'_commit',side_effect=OSError('paid tiger failed')):route(f,15305001,4288)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before)
  self.cast(f,e,15305001,4289)
  self.assertEqual(e.state['career_semantics']['2']['statuses']['tiger_qisha_instant_sky']['until'],start+25)
  original=incoming.Controller.pre_quote_stats;ratings=[]
  def observe(controller,defender):
   projected=original(controller,defender)
   ratings.append((defender.stats.internal_avoid_level,projected.stats.internal_avoid_level))
   return projected
  with patch.object(incoming.Controller,'pre_quote_stats',observe):
   f.clock.advance(24.999);w._attack(f.f.terrain.point)
   f.clock.advance(1.001);w.boss['attack_ready']=0;w._attack(f.f.terrain.point)
  self.assertEqual(ratings,[(200,290),(200,200)])
 def test_tiger_qisha_actual_twenty_five_second_instant_survives_yunlong_hit(self):
  f,w,e=self.ready([15305200]);self.cast(f,e,15305001,4290);pump(f,1)
  self.cast(f,e,15301001,4291);pump(f,1)
  self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==15301001 for k,v in f.events))
  statuses=e.state['career_semantics']['2']['statuses']
  sustained=copy.deepcopy(statuses['tiger_qisha_instant_sky']);single=statuses['instant_sky']
  self.assertEqual(sustained['source'],15305001);self.assertEqual(single['source'],15301001)
  f.clock.advance(single['until']+.01-f.clock());self.assertLess(f.clock(),sustained['until'])
  self.cast(f,e,15307001,4292)
  self.assertEqual(e.pending['plan']['stages'][0]['delay'],0)
  self.assertEqual(e.state['career_semantics']['2']['statuses']['tiger_qisha_instant_sky'],sustained)
 def test_jifeng_wuqu_followup_obeys_original_group_zero_and_one(self):
  for group,delay in ((None,.64),(15304100,.5)):
   with self.subTest(group=group):
    f,w,e=self.ready([group]if group else[]);self.cast(f,e,15304001,4262)
    f.clock.advance(delay-.001);route(f,15303001,4263)
    self.assertFalse(e.last_result['accepted'],e.last_result)
    f.clock.advance(.001);self.cast(f,e,15303001,4264)
 def test_four_frontal_skills_real_three_targets_and_qisha_count(self):
  import native_career_phase_bridge as bridge
  for root in(15304001,15307001,15308001,15309001):
   with self.subTest(root=root):
    f,w,e=self.public(groups=[15309200]if root==15309001 else[])
    original=bridge.quote_player;modifiers=[]
    def quote(p,*args,**kwargs):
     result=original(p,*args,**kwargs)
     if p.facts['root']==root:modifiers.append((p.math.crit_add,p.math.damage_factor))
     return result
    with patch.object(bridge,'quote_player',side_effect=quote):f.route(root,4265);f.drain(1.8)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
    self.assertEqual(len({v['actor']for v in hits}),3)
    if root==15309001:
     self.assertEqual(modifiers,[(0,1.5)]*3)
     self.assertEqual({r['control']for r in e.state['status']['career_controls'].values()},{'knockup'})
 def test_frontal_shape_actual_lateral_boundary_and_generation_lock(self):
  import struct
  for groups,half_width,strike in (([],225,0),([15308100],275,1)):
   with self.subTest(groups=groups):
    f,w,e=self.public(count=9,groups=groups)
    actors=sorted(w.state['mobs'])
    offsets=((100,half_width,0,0),(100,-half_width,0,0),(100,half_width+1,0,0),
             (100,-half_width-1,0,0),(2300,half_width,300,0),(2301,0,0,0),
             (-1,0,0,0),(100,0,0,1),(100,0,0,0))
    for actor,(x,y,z,layer) in zip(actors,offsets):
     node=w.state['mobs'][actor]
     node['physical_position']=(1000+x,1000+y,1000+z,layer)
     node['wire_position']=(1000+x,1000+y,500+z,layer)
    f.route(15308001,4266);self.assertTrue(e.last_result['accepted'],e.last_result)
    stage,=e.pending['plan']['stages'];self.assertEqual(stage['strike_type'],strike)
    for packet in (stage['open'],stage['default']):
     override=bytes([59])+struct.pack('>i',153093)+bytes([58,1])
     self.assertEqual(packet[-15:-8]==override,bool(strike))
    retired=w.state['mobs'][actors[-1]];retired['generation']+=1
    w.entries[retired['point_id']]['generation']+=1
    f.drain(.8);hits=[v['actor']for k,v in f.events if k=='world_mob_hit'and v['spell']==15308001]
    self.assertCountEqual(hits,[actors[0],actors[1],actors[4]])
 def test_tianlong_and_kuanglong_own_rectangle_width_offset_and_far_corners(self):
  for root,length,half_width,offset in ((15307001,2300,250,-100),(15309001,950,300,-50)):
   with self.subTest(root=root):
    f,w,e=self.public(count=8);actors=sorted(w.state['mobs'])
    positions=((offset,0,0),(offset-1,0,0),(100,half_width,0),(100,half_width+1,0),
               (offset+length,-half_width,300),(offset+length+1,0,0),(100,0,301),(100,-half_width-1,0))
    for actor,(x,y,z) in zip(actors,positions):
     node=w.state['mobs'][actor]
     node['physical_position']=(1000+x,1000+y,1000+z,0)
     node['wire_position']=(1000+x,1000+y,500+z,0)
    f.route(root,4267);self.assertTrue(e.last_result['accepted'],e.last_result)
    f.drain(1.8);hits=[v['actor']for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
    self.assertCountEqual(hits,[actors[0],actors[2],actors[4]])
 def test_arrow_wuqu_three_targets_reduce_cooldown_only_three_seconds(self):
  from native_skill_cooldowns import binding
  f,w,e=self.public(groups=[15308100]);f.route(15305001,4267);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.9)
  key=binding(15305001)['cd_id'];before=w.cooldowns[key];f.route(15308001,4268);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.2)
  self.assertEqual(w.cooldowns[key],before-3)
  self.assertEqual(len([v for k,v in f.events if k=='world_mob_hit'and v['spell']==15308001]),3)
  f.f.clock.now+=.3;f.route(15307001,4269);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.pending['plan']['stages'][0]['delay'],0)
 def test_arrow_wuqu_saves_next_charge_until_sky_is_ready_without_shortening_its_cd(self):
  from native_skill_cooldowns import binding
  for groups,delay in (([],800),([15308100],0)):
   f,w,e=self.ready(groups)
   self.cast(f,e,15307001,4301);pump(f,1)
   self.cast(f,e,15307001,4302);pump(f,.8)
   self.cast(f,e,15305001,4303);pump(f,.9)
   tiger=binding(15305001)['cd_id'];sky=binding(15307001)['cd_id']
   tiger_end,sky_end=w.cooldowns[tiger],w.cooldowns[sky]
   self.cast(f,e,15308001,4304);pump(f,.85)
   self.assertEqual(w.cooldowns[tiger],tiger_end-3);self.assertEqual(w.cooldowns[sky],sky_end)
   f.clock.now=sky_end-.001
   route(f,15307001,4305)
   self.assertTrue(any(k=='dungeon_cast_rejected' and v['flow']==4305 and v['reason']=='cooldown' for k,v in f.events))
   f.clock.now=sky_end
   if groups:
    with patch.object(w.store,'_commit',side_effect=OSError('sky payment')):route(f,15307001,4306)
    self.assertFalse(e.last_result['accepted'])
   self.cast(f,e,15307001,4307);self.assertEqual(e.pending['plan']['stages'][0]['delay'],delay)
   self.assertNotIn('arrow_instant_sky',e.state['career_semantics']['2']['counters'])
 def test_yunlong_five_real_inputs_and_fulong_two_actual_resource_gains(self):
  f,w,e=self.ready();children=[]
  summons=f.c.fashion_summons;start=f.clock()
  for index,interval in enumerate((.7,.7,1.3,.5,1.1)):
   paid=f.clock();self.cast(f,e,15301001,4270+index)
   children.append(e.pending['plan']['stages'][0]['skill'])
   self.assertAlmostEqual(summons.cooldowns[(e.actor,79)],start+10.8)
   self.assertAlmostEqual(summons.cooldowns[(e.actor,0)],paid+interval)
   self.assertAlmostEqual(w.cooldowns[w._cd_key(15301001)],start+18)
   pump(f,interval-.05)
   if index<4:
    f.clock.advance(paid+interval-.001-f.clock());route(f,15301001,4370+index)
    self.assertFalse(e.last_result['accepted'],e.last_result)
    self.assertEqual(e.state['career_semantics']['2']['statuses']['cloud_combo']['index'],index+1)
    f.clock.advance(paid+interval-f.clock())
   else:pump(f,.55)
  self.assertEqual(children,e.row(15301001)['subSkills']['values'])
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==15301001]),5)
  self.assertNotIn('cloud_combo',e.state['career_semantics']['2']['statuses'])
  f,w,e=self.ready();maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  self.cast(f,e,15306001,4275);pump(f,.81);self.assertEqual(f.effect.powers[9][0],maximum*2//100)
  self.cast(f,e,15306001,4276);pump(f,.81);self.assertEqual(f.effect.powers[9][0],maximum*2//100+maximum*4//100)
 def test_jifeng_qisha_full_channel_keeps_followup_window(self):
  import native_career_phase_bridge as bridge
  f,w,e=self.ready([15304200]);original=bridge.quote_player;factors=[]
  def observe(proposal,*args,**kwargs):
   result=original(proposal,*args,**kwargs)
   if proposal.facts['root']==15304001:factors.append(proposal.math.damage_factor)
   return result
  with patch.object(bridge,'quote_player',side_effect=observe):
   self.cast(f,e,15304001,4277);pump(f,5.2)
  self.assertEqual(len(factors),10)
  self.assertGreater(factors[-1],factors[0]);self.assertLessEqual(factors[-1],2)
  self.cast(f,e,15303001,4278)
  self.assertEqual(e.state['career_semantics']['2']['statuses']['cast:15303001:4278']['from_skill'],15304001)
 def test_xinghe_actual_original_xp_cost_and_multistage_sequence(self):
  f,w,e=self.ready();f.effect.powers[4]=(1000,1000);draft=copy.deepcopy(w.store.state);draft.powers[4]=(1000,1000);w.store._commit(draft)
  self.cast(f,e,15400001,4279);self.assertEqual(f.effect.powers[4],(500,1000))
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[15400301,15400501,15401201,15400601]);pump(f,7)
  self.assertGreaterEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==15400001]),3)
  self.assertEqual(f.effect.powers[4],(500,1000))
 def test_tiexue_actual_final_profile_passive_once_and_unlearning_restores(self):
  from native_growth_profile import compose_profile
  from native_shenwei_description_source import project_profile
  f,w,e=self.ready();base=copy.deepcopy(self.profiles[2]);base['_description_semantics_enabled']=True
  base['fight'][62]+=137;base['powers'][3]=base['fight'][62]
  absent=copy.deepcopy(base);absent['skills'].remove(15313001)
  no=compose_profile(absent,w.store.state);yes=compose_profile(base,w.store.state)
  self.assertEqual(yes['fight'][62],no['fight'][62]*120//100)
  self.assertEqual(yes['powers'][3],yes['fight'][62]);self.assertEqual(project_profile(yes),yes)
  self.assertEqual(compose_profile(base,w.store.state),yes)
  removed=copy.deepcopy(yes);removed['skills'].remove(15313001);removed=project_profile(removed)
  self.assertEqual(removed['fight'][62],no['fight'][62]);self.assertNotIn('_shenwei_tiexue_dingli',removed)
  self.assertEqual(base['fight'][62],self.profiles[2]['fight'][62]+137)
 def test_backwater_wuqu_restores_dingli_reduces_existing_tiger_and_extends_own_immunity(self):
  f,w,e=self.ready([15311001])
  self.cast(f,e,15305001,4290);pump(f,.8)
  key=w._cd_key(15305001);deadline=w.cooldowns[key];maximum=f.effect.powers[3][1]
  f.effect.powers[3]=(maximum//4,maximum)
  self.cast(f,e,15310001,4291);guard_start=f.clock()
  f.clock.advance(.45);start=f.clock()
  before=copy.deepcopy((e.state,w.cooldowns,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('backwater Wuqu payment failed')):route(f,15311001,4292)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.cooldowns,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.cast(f,e,15311001,4293)
  self.assertEqual(f.effect.powers[3],(maximum,maximum))
  self.assertAlmostEqual(w.cooldowns[key],max(start,deadline-5))
  def immunity(source):
   return max(r['until'] for r in e.state['status']['career_effect_leases'].values()
              if r['source']==source and r['modifiers'].get('immune_control')==1)
  self.assertAlmostEqual(immunity(15311001),start+1);self.assertAlmostEqual(immunity(15310001),guard_start+4)
  route(f,15311001,4293);self.assertAlmostEqual(w.cooldowns[key],max(start,deadline-5))
  f.clock.advance(.4);self.cast(f,e,15303001,4294);pump(f,.8)
  self.assertAlmostEqual(immunity(15311001),start+2);self.assertAlmostEqual(immunity(15310001),guard_start+5)
 def test_backwater_qisha_fixed_duration_at_full_and_low_hp_with_original_sky_reading(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  import native_career_phase_bridge as bridge
  for percent in (100,50,20):
   with self.subTest(percent=percent):
    f,w,e=self.ready([15311101]);maximum=f.effect.powers[0][1]
    CurrentDescriptionTests().powers(f,{0:(maximum*percent//100,maximum)})
    start=f.clock();self.cast(f,e,15311001,4285)
    state=e.state['career_semantics']['2']['statuses']['backwater']
    self.assertEqual(state['until'],start+25);self.assertFalse(state['instant_sky'])
    original=bridge.quote_player;factors=[]
    def observe(p,*args,**kwargs):
     quote=original(p,*args,**kwargs)
     if p.facts['root']==15308001:factors.append(p.math.damage_factor)
     return quote
    hp=w.boss['hp'][0]
    with patch.object(bridge,'quote_player',side_effect=observe):
     f.clock.advance(.5);self.cast(f,e,15308001,4286);pump(f,.85)
    self.assertEqual(factors,[1.2]);self.assertLess(w.boss['hp'][0],hp)
    self.cast(f,e,15307001,4287);self.assertEqual(e.pending['plan']['stages'][0]['delay'],800)
 def test_backwater_variants_actual_original_npc_incoming_hp_and_rage(self):
  outcomes=[]
  for groups in((),(15311001,),(15311101,)):
   f,w,e=self.ready(groups)
   if groups:self.cast(f,e,15311001,4280);f.clock.advance(2.1)
   hp=w.store.state.powers[0][0];rage=f.effect.powers[9][0];w._attack(f.f.terrain.point)
   outcomes.append((hp-w.store.state.powers[0][0],rage-f.effect.powers[9][0]))
  self.assertGreater(outcomes[0][0],0);self.assertEqual(outcomes[1][0],0);self.assertGreater(outcomes[1][1],0)
  self.assertEqual(outcomes[2],(int(outcomes[0][0]*.9),0))
 def test_wuqu_actual_incoming_store_failure_keeps_shield_rage_and_hp(self):
  f,w,e=self.ready([15311001]);self.cast(f,e,15311001,4281);f.clock.advance(2.1)
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('shield incoming Store failed')):
   with self.assertRaises(OSError):w._attack(f.f.terrain.point)
  self.assertEqual((e.state,w.store.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  w._attack(f.f.terrain.point);self.assertLess(f.effect.powers[9][0],before[2][9][0]);self.assertEqual(w.store.state.powers[0],before[1].powers[0])
 def test_arrow_qisha_second_actual_cast_doubles_only_second_damage(self):
  import native_career_phase_bridge as bridge
  f,w,e=self.ready([15308200]);original=bridge.quote_player;factors=[]
  def quote(p,*args,**kwargs):
   result=original(p,*args,**kwargs);factors.append(p.math.damage_factor);return result
  with patch.object(bridge,'quote_player',side_effect=quote):
   self.cast(f,e,15308001,4282);pump(f,1);cd=copy.deepcopy(w.cooldowns)
   self.cast(f,e,15308001,4283);pump(f,1)
  self.assertEqual(factors,[1,2]);self.assertEqual(w.cooldowns[w._cd_key(15308001)],cd[w._cd_key(15308001)])
  self.assertNotIn('arrow_repeat',e.state['career_semantics']['2']['statuses'])
 def test_kuanglong_qisha_single_npc_takes_half_more_damage_and_is_knocked_up(self):
  import native_career_phase_bridge as bridge
  losses=[]
  for groups,expected in (([],1),([15309200],1.5)):
   f,w,e=self.ready(groups);w.rng.seed(33);hp=w.boss['hp'][0]
   original=bridge.quote_player;modifiers=[]
   def quote(p,*args,**kwargs):
    result=original(p,*args,**kwargs)
    modifiers.append((p.math.crit_add,p.math.damage_factor))
    return result
   with patch.object(bridge,'quote_player',side_effect=quote):
    self.cast(f,e,15309001,4284);pump(f,2)
   losses.append(hp-w.boss['hp'][0])
   self.assertEqual(modifiers,[(0,expected)])
   self.assertEqual(e.state['status']['career_controls'][str(w.boss['actor'])]['control'],'knockup')
  self.assertGreater(losses[0],0);self.assertAlmostEqual(losses[1],losses[0]*1.5,delta=1)
 def test_actual_guard_and_backwater_cast_commit_control_and_self_status(self):
  for root,tag in((15310001,'no_control'),(15311001,'backwater')):
   with self.subTest(root=root):
    f,w,e=self.ready();before=f.clock()
    with patch.object(w.store,'_commit',wraps=w.store._commit)as writes:self.cast(f,e,root,4200)
    self.assertEqual(writes.call_count,1);self.assertIn(tag,e.state['career_semantics']['2']['statuses'])
    control=e.state['status']['career_controls'][str(w.boss['actor'])]
    self.assertEqual(control['control'],'knockup');self.assertGreater(control['until'],before)
    hp=w.boss['hp'];pump(f,1);self.assertEqual(w.boss['hp'],hp)
 def test_guard_uses_current_physical_center_and_original_local_500cm_bound(self):
  for distance in(500,501):
   with self.subTest(distance=distance):
    f,w,e=self.ready();x,y,z,layer=f.f.terrain.point
    w.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer))
    self.cast(f,e,15310001,4201)
    self.assertEqual(str(w.boss['actor'])in e.state['status']['career_controls'],distance==500)
 def test_liefeng_wuqu_adds_five_seconds_only_to_actual_followup(self):
  for group,linked,seconds in((None,True,5),(15314100,True,10),(15314100,False,5)):
   with self.subTest(group=group,linked=linked):
    f,w,e=self.ready([group]if group else[])
    if linked:self.cast(f,e,15314001,4210);pump(f,1)
    self.cast(f,e,15303001,4211);when=f.clock();key=w._cd_key(15303001)
    self.assertAlmostEqual(w.cooldowns[key]-when,seconds);pump(f,1)
    self.assertAlmostEqual(w.cooldowns[key]-when,seconds)
    route(f,15303001,4211);self.assertAlmostEqual(w.cooldowns[key]-when,seconds)
    self.assertFalse(any(a.get('kind')=='effective_cooldown_add'for k,v in f.events for a in v.get('unexecuted',())))
 def test_wuqu_failed_followup_store_preserves_state_fee_and_cooldown(self):
  f,w,e=self.ready([15314100]);self.cast(f,e,15314001,4220);pump(f,1)
  before=copy.deepcopy((e.state,w.store.state,w.cooldowns,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('followup Store failed')):route(f,15303001,4221)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,w.cooldowns,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.cast(f,e,15303001,4222);self.assertAlmostEqual(w.cooldowns[w._cd_key(15303001)]-f.clock(),10)
 def test_guard_extension_reaches_actual_immunity_lease_and_expires(self):
  f,w,e=self.ready();self.cast(f,e,15310001,4223);start=f.clock()
  f.clock.advance(.36);self.cast(f,e,15303001,4224);pump(f,.8)
  guard=e.state['career_semantics']['2']['statuses']['no_control']
  self.assertEqual(guard['extensions'],1);self.assertAlmostEqual(guard['until'],start+5)
  leases=[r for r in e.state['status']['career_effect_leases'].values()if r['source']==15310001]
  self.assertAlmostEqual(max(r['until']for r in leases),start+5)
  f.clock.advance(start+4.1-f.clock())
  self.assertTrue(any(f.clock()<r['until']and r['modifiers']['immune_control']==1 for r in leases))
  f.clock.advance(.9);self.assertFalse(any(f.clock()<r['until']for r in leases))
 def test_pojun_nonlethal_drinking_grants_real_crit_window_and_area_control(self):
  f,w,e=self.ready([15314300]);self.set_boss_hp(w,(2000000,10000000))
  self.cast(f,e,15314001,4230);pump(f,1)
  self.assertTrue(0<w.boss['hp'][0]<2000000)
  s=e.state['career_semantics']['2']['statuses']['drinking_crit']
  self.assertTrue(59<s['until']-f.clock()<=60)
  self.assertEqual(e.state['status']['career_controls'][str(w.boss['actor'])]['control'],'knockup')
  before=copy.deepcopy((w.boss['hp'],s,e.state['status']['career_controls']))
  route(f,15314001,4230);pump(f,.1)
  self.assertEqual((w.boss['hp'],e.state['career_semantics']['2']['statuses']['drinking_crit'],e.state['status']['career_controls']),before)
 def test_non_drinking_elite_kill_does_not_grant_pojun_drinking_effect(self):
  f,w,e=self.ready([15314300]);w.boss['row']=copy.deepcopy(w.boss['row'])
  w.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE';self.set_boss_hp(w,(1,1))
  self.cast(f,e,15314001,4231);pump(f,1)
  self.assertEqual(w.boss['hp'][0],0)
  self.assertNotIn('drinking_crit',e.state['career_semantics']['2']['statuses'])
 def test_failed_drinking_phase_then_same_raw_retries_without_early_effect(self):
  f,w,e=self.ready([15314300]);self.set_boss_hp(w,(2000000,10000000))
  self.cast(f,e,15314001,4240);raw=self.next_default(f,e)
  before=copy.deepcopy((e.state,w.store.state,w.boss,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('drinking phase Store failed')):self.assertEqual(w.accepted([raw]),[])
  self.assertEqual((e.state,w.store.state,w.boss,f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.clock.advance(.26);w.accepted([raw]);self.assertTrue(e.authorize(raw)['done'])
  self.assertIn('drinking_crit',e.state['career_semantics']['2']['statuses']);self.assertLess(w.boss['hp'][0],2000000)


if __name__=='__main__':unittest.main()
