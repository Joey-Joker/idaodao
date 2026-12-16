"""Original nine contracts: pure facts + actual Entry/Store/terrain routes."""
import copy,unittest,math
from unittest.mock import patch
from static.skill_semantics import test_wanxiang_mechanics as pure
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
import native_wanxiang_mechanics as base
import native_wanxiang_original_attack_knacks as original

class PureContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):pure.WanxiangTests.setUpClass()
 def setUp(self):
  self.h=pure.WanxiangTests();self.h.setUp();self.h.profile['_description_semantics_enabled']=True
 def choose(self,*groups):self.h.profile['_knack_deco_groups']=list(groups);self.h.profile['deco_ids']=expand_groups(groups)
 def apply(self,event,root,**kw):
  h=self.h;c=h.context(root,**kw);old=copy.deepcopy((h.profile,h.state,h.powers,c));b=base.evaluate(event,h.profile,h.state,c);q=original.apply(event,h.profile,h.state,c,b)
  self.assertEqual((h.profile,h.state,h.powers,c),old);q.validate(h.profile,h.state,c);h.state=q.install(h.state);h.powers.update(q.power_changes());return q,c
 def test_original_source_nine_mutual_exclusion_and_unknown_player_not_fabricated(self):
  self.assertEqual(len(original.FORM_IDS),9)
  self.choose(11411100);q,_=self.apply('before_damage',original.LIUYUN,target_is_player=None);self.assertEqual(q.modifiers.get('damage_multiplier',1),1)
  self.choose(11411100,11411200)
  with self.assertRaises(ValueError):self.apply('before_damage',original.LIUYUN)
 def test_liuyun_qisha_npc_bonus_tick_cd_once_and_wuqu_exact_player_air(self):
  self.choose(11411100,11415100);q,_=self.apply('before_damage',original.LIUYUN);self.assertEqual(q.modifiers['damage_multiplier'],2.5)
  q,c=self.apply('hit',original.LIUYUN,flow=8,ordinal=1,phase=11160602)
  self.assertTrue(any(a['kind']=='target_displacement_request'for a in q.actions));self.assertEqual(len([a for a in q.actions if a['kind']=='cooldown'and a['skill']==original.QIAN]),1)
  q,_=self.apply('hit',original.LIUYUN,flow=8,ordinal=1,phase=11160602,event_id='second-target',target=999,target_generation=2)
  self.assertFalse(any(a['kind']=='cooldown'and a['skill']==original.QIAN for a in q.actions))
  self.choose(11411200)
  for players,air,want in((1,True,1.1),(2,True,1),(1,None,1)):
   q,_=self.apply('before_damage',original.LIUYUN,phase=11160602,target_is_player=True,player_target_count=players,target_airborne=air);self.assertEqual(q.modifiers.get('damage_multiplier',1),want)
 def test_liuyun_wuqu_only_first_form_player_air_bonus_and_suppression(self):
  self.choose(11411200)
  for phase,want in((11160602,1.1),(11160604,1)):
   facts=dict(phase=phase,flow=phase,target_is_player=True,player_target_count=1,target_airborne=True)
   q,_=self.apply('before_damage',original.LIUYUN,**facts)
   self.assertEqual(q.modifiers.get('damage_multiplier',1),want)
   q,_=self.apply('hit',original.LIUYUN,**facts)
   controls=[a for a in q.actions if a.get('feature')=='original_liuyun_wuqu']
   self.assertEqual(len(controls),1 if phase==11160602 else 0)
 def test_pojun_qisha_point_once_wuqu_dingli_and_pojun_multiplayer_bounded(self):
  self.choose(11412100);self.h.powers[10]=(0,4);q,_=self.apply('before_damage',original.POJUN);self.assertEqual(q.modifiers['damage_multiplier'],2.5)
  self.apply('hit',original.POJUN,flow=12);self.assertEqual(self.h.powers[10],(1,4))
  self.apply('hit',original.POJUN,flow=12,target=999,target_generation=2,event_id='another-target');self.assertEqual(self.h.powers[10],(1,4))
  self.choose(11412200);q,_=self.apply('before_damage',original.POJUN);self.assertEqual(q.modifiers['dingli_damage_multiplier'],1.4)
  self.choose(11412300);q,_=self.apply('before_damage',original.POJUN,player_target_count=64);self.assertEqual(q.modifiers['damage_multiplier'],1.5)
 def test_zong_qisha_free_twenty_once_even_at_zero_ink_and_pojun_never_consumes(self):
  for ink in(0,50):
   self.setUp();self.choose(11413100);self.h.powers[9]=(ink,100)
   self.apply('cast',original.ZONG,flow=20);q,_=self.apply('before_damage',original.ZONG,flow=20);self.assertAlmostEqual(q.modifiers['damage_multiplier'],3.6)
   q,_=self.apply('hit',original.ZONG,flow=20);self.assertEqual(self.h.powers[9],(ink,100));self.assertEqual(self.h.powers[10],(1,4))
   self.assertEqual(len([a for a in q.actions if a['kind']=='area_damage_request']),1)
  self.setUp();self.choose(11413300);self.apply('cast',original.ZONG,flow=21);q,_=self.apply('before_damage',original.ZONG,flow=21)
  self.assertEqual(q.modifiers.get('damage_multiplier',1),1);self.apply('hit',original.ZONG,flow=21);self.assertEqual(self.h.powers[9],(50,100));self.assertEqual(self.h.powers[10],(0,4))
 def test_pojun_spin_lock_six_seconds_no_second_window_then_expire(self):
  self.choose(11411300);q,c=self.apply('cast',original.LIUYUN,flow=30)
  statuses=self.h.state['career_semantics']['13']['statuses'];self.assertNotIn('liuyun_second',statuses);self.assertNotIn('liuyun_first',statuses)
  self.assertEqual(statuses['original_liuyun_pojun_spin']['until'],106)
  with self.assertRaises(ValueError):self.apply('cast',original.POJUN)
  self.h.now=106.01;self.apply('cast',original.POJUN)
 def test_wuqu_luo_finite_two_point_cost_grab_miss_and_derived_guard(self):
  self.choose(11413200);self.h.powers[10]=(4,4);self.apply('cast',original.ZONG,flow=40)
  self.h.now+=1;q,c=self.apply('cast',original.ZONG,flow=41);self.assertEqual(self.h.powers[10],(2,4));self.assertFalse(any(a['kind']=='movement'for a in q.actions))
  q,_=self.apply('hit',original.ZONG,flow=41);self.assertTrue(any(a['kind']=='control_request'and a['control']=='grab'for a in q.actions))
  b=base.evaluate('before_damage',self.h.profile,self.h.state,c)
  self.assertIs(original.apply('before_damage',self.h.profile,self.h.state,dict(c,derived_event=True),b),b)

class ProductionContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,*groups):
  p=copy.deepcopy(self.profiles[13]);p['_description_semantics_enabled']=True;p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.skills.entry_skills
 def answer(self,f,e):
  bridge=getattr(e,'_career_motion_bridge',None)
  if bridge:
   for r in bridge.rows.values():
    if r['prepared']is not None:continue
    j=r['pending'].job;f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**p,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for p in j.points])
  for bridge in getattr(e,'_career_target_motion_bridges',{}).values():
   for r in bridge.rows.values():
    for req in r['pending'].job.requests:
     if req.ticket:f.f.terrain.results[req.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=req.target.physical[2],wire_z=math.trunc(req.target.physical[2]/2),z_factor=2)for p in req.points])
 def pump(self,f,e,seconds=8):
  end=f.clock()+seconds
  while f.clock()<end:self.answer(f,e);f.r.accepted(f.skills.poll_replies());f.clock.advance(.025)
 def test_actual_pojun_qisha_positive_twopointfive_and_one_shenyun(self):
  damage=[]
  for group in(None,11412100):
   f,e=self.ready(*([]if group is None else[group]));f.effect.powers[10]=(0,4);hp=f.r.boss['hp'][0]
   audit.route(f,original.POJUN,2821);self.pump(f,e,4);self.assertTrue(e.last_result['accepted'],e.last_result)
   damage.append(hp-f.r.boss['hp'][0]);self.assertEqual(f.effect.powers[10],(1 if group else 0,4))
  self.assertAlmostEqual(damage[1]/damage[0],2.5,delta=.01)
 def test_actual_liuyun_pojun_twentyfour_positive_no_second_and_lock(self):
  f,e=self.ready(11411300);f.effect.powers[9]=(0,100);audit.route(f,original.LIUYUN,2822)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(e.pending['plan']['stages']),24)
  audit.route(f,original.POJUN,2823);self.assertFalse(e.last_result['accepted'])
  self.pump(f,e,8);hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==original.LIUYUN]
  self.assertEqual(len(hits),24);self.assertEqual(f.effect.powers[9],(72,100));self.assertFalse(original.allows_recast(e,e.scope,original.LIUYUN))
 def test_actual_zong_free_resource_one_derived_extra_no_hidden_permission(self):
  f,e=self.ready(11413100);f.effect.powers[9]=(50,100);f.effect.powers[10]=(0,4)
  import native_career_phase_bridge as phase
  captured=[];old=phase.finish
  def observe(*a,**kw):
   c=old(*a,**kw)
   if c:captured.append(c)
   return c
  with patch.object(phase,'finish',side_effect=observe):audit.route(f,original.ZONG,2824);self.pump(f,e,6)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9],(50,100));self.assertEqual(f.effect.powers[10],(1,4))
  quotes=[q for c in captured for q in c.action.quotes];self.assertEqual(len(quotes),1);self.assertGreater(quotes[0]['damage_plan']['damage'],0)
  self.assertFalse(any(s==11160308 for s in e.profile['skills']))
 def test_actual_liuyun_qisha_four_grounded_gathers_and_four_cd_seconds(self):
  f,e=self.ready(11411100,11415100);f.r.cooldowns[original.QIAN]=f.clock()+100
  x,y,z,layer=f.r.boss['physical'];f.r.boss['wire']=(x,y,math.trunc(z/2),layer)
  audit.route(f,original.LIUYUN,2825);self.pump(f,e,5)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==original.LIUYUN]
  moves=[v for k,v in f.events if k=='career_target_motion_committed']
  self.assertEqual(len(hits),4)
  self.assertEqual(len(moves),4,dict(hit_damage=[v['damage']for v in hits],motion=[(k,v)for k,v in f.events if k in('career_target_motion_committed','career_target_motion_unexecuted')]))
  self.assertEqual(f.r.cooldowns[original.QIAN],196)
  self.assertTrue(all(not v['arrival_verified']for v in moves));self.assertTrue(f.r.boss.get('owned_facing_verified'))
 def test_actual_pojun_wuqu_increases_dingli_without_extra_hp(self):
  values=[]
  for group in(None,11412200):
   f,e=self.ready(*([]if group is None else[group]));hp=f.r.boss['hp'][0];dp=f.r.boss['dingli'][0]
   audit.route(f,original.POJUN,2826);self.pump(f,e,4);values.append((hp-f.r.boss['hp'][0],dp-f.r.boss['dingli'][0]))
  self.assertEqual(values[0][0],values[1][0]);self.assertAlmostEqual(values[1][1]/values[0][1],1.4,delta=.01)
 def test_actual_luo_second_real_input_spends_two_once_grab_and_lease_ends(self):
  f,e=self.ready(11413200);f.effect.powers[10]=(4,4)
  audit.route(f,original.ZONG,2827);self.pump(f,e,3);self.assertTrue(original.allows_recast(e,e.scope,original.ZONG));cd=copy.deepcopy(f.r.cooldowns)
  audit.route(f,original.ZONG,2828);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[10],(2,4))
  self.assertEqual(e.pending['plan']['stages'][0]['row'][original.MARKER]['source_leaf'],11160308)
  self.pump(f,e,1.1);self.assertTrue(any(r.get('control')=='grab'for r in e.state.get('status',{}).get('career_controls',{}).values()))
  self.assertFalse(original.allows_recast(e,e.scope,original.ZONG));self.assertEqual(f.r.cooldowns,cd);self.assertNotIn(11160308,e.profile['skills'])
 def test_actual_zong_primary_extra_same_store_failure_original_retry_once(self):
  import native_career_phase_bridge as phase
  f,e=self.ready(11413100);f.effect.powers[9]=(50,100);f.effect.powers[10]=(0,4)
  audit.route(f,original.ZONG,2829);seen=[];old=phase.finish;before=None;raw=None
  def observe(*a,**kw):
   q=old(*a,**kw)
   if q and q.action.quotes:seen.append(q)
   return q
  with patch.object(phase,'finish',side_effect=observe):
   for _ in range(180):
    self.answer(f,e);raw=f.skills.poll_replies();before=copy.deepcopy((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual Zong primary+extra same Store IO')):f.r.accepted(raw)
    if seen:break
    f.clock.advance(.025)
  self.assertTrue(seen);self.assertEqual((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry);self.assertLess(f.r.boss['hp'][0],before[0]['hp'][0]);self.assertEqual(f.effect.powers[10],(1,4));self.assertEqual(f.effect.powers[9],(50,100))
  saved=copy.deepcopy((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));f.r.accepted(retry)
  self.assertEqual((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),saved)
 def public_extra(self,root):
  from static.skill_semantics import test_career_area_owner as area
  import native_career_phase_bridge as phase
  area.ActualOwnerTests.setUpClass();h=area.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(13)
  p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[11413100];p['deco_ids']=expand_groups([11413100]);f.c.profile=p;f.skills.update_profile(p)
  f.c.npcs.scene='a'*32;f.f.spawn()
  for i in(0,1):f.effect.powers[i]=(p['powers'][i],p['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  # Primary is on the actual forward path;secondary is outside the LOCAL
  # halfwidth250 but within radius500 of it. This tests genuine extra area
  # without assuming the repaired Zong path remains selected-only.
  for i,actor in enumerate(actors):h.place(w,actor,origin,100+50*i,0 if i==0 else 350)
  before=copy.deepcopy(w.state);seen=[];old=phase.finish
  def observe(*a,**kw):
   q=old(*a,**kw)
   if q:seen.append(q)
   return q
  with patch.object(phase,'finish',side_effect=observe):
   if root==original.GUAN:
    f.route(original.ZONG,2829);self.assertTrue(e.last_result['accepted'],e.last_result)
   f.route(root,2830);self.assertTrue(e.last_result['accepted'],e.last_result)
   for _ in range(200):
    self.answer(f,e);w.accepted(f.skills.poll_replies())
    if seen:break
    f.f.clock.now+=.025
  self.assertTrue(seen);quotes=seen[-1].action.quotes
  primary=seen[-1].phase.facts['target'];expected=set(actors)-({primary}if root==original.GUAN or not w.state['mobs'][primary]['alive']else set())
  self.assertEqual({q['target']for q in quotes},expected)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]<before['mobs'][a]['hp'][0]for a in actors))
  self.assertTrue(all(q['damage_plan']['derived_event']and not q['damage_plan']['trigger_recursive']for q in quotes))
 def test_public_zong_qisha_extra_uses_actual_two_locked_npcs_only(self):self.public_extra(original.ZONG)
 def test_actual_zong_cast_empowers_real_public_guan_first_area(self):self.public_extra(original.GUAN)
 def test_actual_wuqu_dash_uses_sealed_seventeen_meter_terrain_path(self):
  f,e=self.ready(11413200);origin=f.f.terrain.point
  audit.route(f,original.DASH,2831);self.pump(f,e,4)
  issued=e.state.get('status',{}).get('career_motion_issued');self.assertIsNotNone(issued)
  self.assertEqual(issued['root'],original.DASH);self.assertAlmostEqual(math.dist(origin[:2],issued['endpoint'][:2]),1700,delta=1)
  self.assertFalse(issued['arrival_verified']);self.assertEqual(len(e.state['status']['career_motion_receipts']),1)
  self.assertTrue(any(k=='dungeon_player_hit'and v['damage']>0 for k,v in f.events))

if __name__=='__main__':unittest.main()
