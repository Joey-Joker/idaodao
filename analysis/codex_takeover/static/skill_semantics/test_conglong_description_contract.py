"""从龙原文的真实Entry/命中/受击/事务回滚，不使用裸组选中夹具。"""
import copy,math,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fx
from static.skill_semantics import audit_description_forms as a
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
import native_conglong_mechanics as s
import native_career_phase_bridge as phase


class ConglongDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fx.fixture.RuntimeTests.setUpClass();cls.profiles=fx.load_profiles(130)
 def ready(self,groups=(),common=False):
  p=copy.deepcopy(self.profiles[10]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  if common:
   from native_offline_learning import decorate_profile
   p=decorate_profile(p)
  f=fx.RouteCase(enhance_profile(p));self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def cast(self,f,root,flow,seconds=1):
  a.route(f,root,flow);e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  a.pump(f,seconds)
  self.assertFalse([(k,v)for k,v in f.events if k=='career_description_phase_exception'])
 def test_wolf_current10_resource_once_and_failed_store_has_no_gain(self):
  f,r,e=self.ready();f.effect.powers[9]=(20,100);before=copy.deepcopy((e.state,f.effect.powers,r.store.state))
  with patch.object(r.store,'_commit',side_effect=OSError('封狼施放失败')):a.route(f,s.WOLF,8301)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,r.store.state),before)
  a.route(f,s.WOLF,8301);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(30,100));r.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[9],(30,100))
 def test_real_four_xuan_inputs_positive_fourth_and_feihong_minus2(self):
  f,r,e=self.ready();f.effect.powers[9]=(20,100);r.cooldowns[s.FEIHONG]=160;seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   result=original(p,*args,**kw);seen.append((p,result));return result
  with patch.object(phase,'quote_player',side_effect=capture):
   for n in range(4):self.cast(f,s.XUAN,8310+n)
  self.assertEqual([p.actual_leaf for p,q in seen],[11118101,11118201,11118301,11118411])
  self.assertTrue(all(q['damage']>0 for p,q in seen));self.assertEqual(r.cooldowns[s.FEIHONG],158)
  self.assertEqual(f.effect.powers[9][0],33) # 原四段10，期间自然每秒+1共三次。
 def test_kirin_five_actual_inputs_grant15_and_basic_three_hits10_reset_wolf(self):
  for root,count,expected in((s.KIRIN,5,35),(s.BASIC,3,30)):
   f,r,e=self.ready();f.effect.powers[9]=(20,100);r.cooldowns[s.WOLF]=160
   for n in range(count):self.cast(f,root,8320+n)
   self.assertEqual(f.effect.powers[9][0],expected+count-1)
   if root==s.BASIC:self.assertLessEqual(r.cooldowns[s.WOLF],f.clock.now)
 def test_instant_three_roots_remove_real_charge_pay30_once_and_buff_damage(self):
  for root in(s.BAXIA,s.PULAO,s.TAOTIE):
   for resource in(20,100):
    with self.subTest(root=root,resource=resource):
     f,r,e=self.ready();f.effect.powers[9]=(resource,100);seen=[];original=phase.quote_player
     def capture(p,*args,**kw):
      result=original(p,*args,**kw);seen.append(p);return result
     a.route(f,root,8330);self.assertTrue(e.last_result['accepted'],e.last_result);st=e.pending['plan']['stages'][0]
     self.assertEqual(st['delay']==0,resource==100);self.assertEqual(f.effect.powers[9][0],70 if resource==100 else 20)
     with patch.object(phase,'quote_player',side_effect=capture):a.pump(f,3)
     self.assertTrue(seen);self.assertEqual(seen[0].math.damage_factor,1.5 if resource==100 else 1)
 def test_baxia_and_taotie_current_range_plus100_only_first_slash(self):
  for root,reach in((s.BAXIA,2000),(s.TAOTIE,1200)):
   f,r,e=self.ready();a.route(f,root,8331);self.assertTrue(e.last_result['accepted'],e.last_result)
   row=e.pending['plan']['stages'][0]['row'];self.assertEqual(row['selection']['range'],reach)
   self.assertEqual(row['selection']['distanceMax'],reach)
   if root==s.TAOTIE:
    start=f.clock();a.pump(f,1);f.clock.advance(start+1.75-f.clock());cd=r.cooldowns[root];a.route(f,root,8332)
    self.assertTrue(e.last_result['accepted'],e.last_result);st=e.pending['plan']['stages'][0]
    self.assertEqual(st['row']['selection']['range'],1100);self.assertEqual(st['delay'],0)
    a.pump(f,1);self.assertEqual(r.cooldowns[root],cd)
 def test_tiger_actual_total_attack_flat10percent_and_short_does_not_inherit_it(self):
  f,r,e=self.ready((11111040,));seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   result=original(p,*args,**kw);seen.append(p);return result
  with patch.object(phase,'quote_player',side_effect=capture):self.cast(f,s.TIGER,8340)
  self.assertTrue(seen);self.assertGreater(seen[0].facts['total_attack'],0)
  self.assertEqual(seen[0].math.raw_add,int(seen[0].facts['total_attack']*.1))
  # 原虎翼前冲后，二按仍须按实际500cm目标距离判定。
  r.boss['physical']=tuple(f.f.terrain.point);r.boss['wire']=tuple(f.f.terrain.point)
  seen.clear()
  with patch.object(phase,'quote_player',side_effect=capture):self.cast(f,s.TIGER,8341)
  self.assertTrue(seen);self.assertEqual(seen[0].facts['weapon_role'],'long_blade')
  self.assertEqual(seen[0].math.raw_add,0)
  self.assertEqual(seen[0].math.dingli_factor,0)
 def test_xuan_stab_shares_tiger_qisha_and_han_has_no_second_stab(self):
  f,r,e=self.ready((11111040,11111023));seen=[];original=phase.quote_player
  self.cast(f,s.HAN,8342)
  self.assertNotIn(f'short_window:{s.HAN}',e.state['career_semantics']['10']['statuses'])
  origin=tuple(f.f.terrain.point);r.boss['physical']=r.boss['wire']=origin
  hp=r.boss['hp'][0]
  def capture(p,*args,**kwargs):
   result=original(p,*args,**kwargs);seen.append(p);return result
  with patch.object(phase,'quote_player',side_effect=capture):self.cast(f,s.XUAN,8343)
  self.assertEqual([(p.actual_leaf,p.facts['weapon_role'],p.math.damage_factor,p.math.dingli_factor) for p in seen],
                   [(s.XUAN_QISHA,'short_blade',2,0)])
  self.assertLess(r.boss['hp'][0],hp)
  self.assertEqual(e.state['career_semantics']['10']['statuses'][s.LONGWEI]['layers'],1)
 def test_two_escape_roots_clear_actual_npc_break_and_no_unmentioned_guihe_damage(self):
  from native_entry_runtime import _snapshot
  import native_career_self_conditions as status
  for root in(s.HAN,s.GUIHE):
   f,r,e=self.ready();r.rng.seed(1);f.effect.powers[3]=(1,f.effect.powers[3][1]);r._attack(f.f.terrain.point)
   self.assertEqual(f.effect.powers[3][0],0)
   def facts():return status.facts(e,_snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True)))
   self.assertTrue(facts()['source_dingli_broken']);hp=r.boss['hp']
   before=copy.deepcopy((e.state,f.effect.powers,r.store.state))
   with patch.object(r.store,'_commit',side_effect=OSError('从龙解控存档失败')):a.route(f,root,8350)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,r.store.state),before)
   self.cast(f,root,8350);self.assertFalse(facts()['source_dingli_broken'])
   self.assertEqual(f.effect.powers[3][0],0);self.assertEqual(r.boss['hp'],hp)
 def test_han_real_entry_outputs_wuchen_for_exactly_1point5_seconds(self):
  f,r,e=self.ready();started=f.clock.now
  a.route(f,s.HAN,8351)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  status=e.state['career_semantics']['10']['statuses']['wuchen']
  self.assertEqual(status['origin'],s.HAN)
  self.assertEqual(status['until'],started+1.5)
  self.assertEqual(status['next_tick'],started+1)
  self.assertFalse(status['fast'])
 def test_wuchen_real_incoming_zero_and_skill_removes_immunity_restore_speed_lease(self):
  f,r,e=self.ready();self.cast(f,s.FEIHONG,8360);hp=r.store.state.powers[0];r.rng.seed(1)
  r._attack(f.f.terrain.point);self.assertEqual(r.store.state.powers[0],hp)
  self.cast(f,s.WOLF,8361);self.assertNotIn('wuchen',e.state['career_semantics']['10']['statuses'])
  self.assertFalse(e.state['status']['career_effect_leases'])
  f.clock.now=104;r.rng.seed(1);r._attack(f.f.terrain.point);self.assertLess(r.store.state.powers[0][0],hp[0])
 def test_paid_feihong_npc_rejection_has_no_quote_rng_store_or_control_side_effect(self):
  f,r,e=self.ready();self.cast(f,s.FEIHONG,8362)
  before=copy.deepcopy((e.state,r.boss,r.store.state,f.effect.powers,r.rng.getstate(),r.flow))
  raw=r.store.path.read_bytes()
  with patch('native_dungeon_runtime.quote_npc_attack',side_effect=AssertionError('Wuchen must reject before NPC quote')):
   self.assertEqual(r._attack(f.f.terrain.point),[])
  self.assertEqual((e.state,r.boss,r.store.state,f.effect.powers,r.rng.getstate(),r.flow),before)
  self.assertEqual(r.store.path.read_bytes(),raw)
 def test_current_real_knack_scalar_overlay_damage_factors(self):
  cases=((s.BAXIA,11111012,1.3),(s.BAXIA,11111011,2),(s.PULAO,11111024,1.0),
   (s.PULAO,11111023,4.),(s.TAOTIE,11111033,1.2),(s.TAOTIE,11111032,1.5))
  for root,group,factor in cases:
   f,r,e=self.ready((group,));f.effect.powers[9]=(100 if group==11111023 else 0,100);seen=[];original=phase.quote_player
   def capture(p,*args,**kw):
    result=original(p,*args,**kw);seen.append(p);return result
   with patch.object(phase,'quote_player',side_effect=capture):
    a.route(f,root,8370);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(f.effect.powers[9],(0,100))
    if group==11111023:
     row=e.pending['plan']['stages'][0]['row']
     self.assertEqual(row['_current_conglong_pulao_qisha']['resource_cost'],100)
     self.assertNotIn('_current_conglong_instant',row)
    a.pump(f,3)
   self.assertFalse([(k,v)for k,v in f.events if k=='career_description_phase_exception'])
   self.assertTrue(seen);self.assertEqual(seen[0].math.damage_factor,factor)
   if group==11111023:self.assertEqual(seen[0].facts['conglong_pulao_qisha_cast']['resource_cost'],100)

 def test_delayed_poll_preserves_paid_instant_and_short_hit_but_window_expires(self):
  f,r,e=self.ready();f.effect.powers[9]=(100,100);a.route(f,s.BAXIA,8380);f.clock.advance(3)
  seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   result=original(p,*args,**kw);seen.append(p);return result
  with patch.object(phase,'quote_player',side_effect=capture):a.pump(f,1)
  self.assertEqual(seen[0].math.damage_factor,1.5)
  f,r,e=self.ready((11111040,));self.cast(f,s.TIGER,8381)
  r.boss['physical']=r.boss['wire']=tuple(f.f.terrain.point)
  a.route(f,s.TIGER,8382);self.assertTrue(e.last_result['accepted'],e.last_result);f.clock.advance(3);seen.clear()
  with patch.object(phase,'quote_player',side_effect=capture):a.pump(f,1)
  self.assertEqual(seen[0].math.damage_factor,2);self.assertEqual(seen[0].math.dingli_factor,0)

 def test_actual_long_blades_build20_then_short_giant_consumes_and_replants(self):
  f,r,e=self.ready((11111040,));self.cast(f,s.TIGER,8390)
  r.boss['physical']=r.boss['wire']=tuple(f.f.terrain.point)
  self.cast(f,s.TIGER,8391)
  def mark():return e.state['career_semantics']['10']['statuses'][s.LONGWEI]
  self.assertEqual(mark()['layers'],1)
  for n in range(19):self.cast(f,s.BASIC,8392+n)
  self.assertEqual(mark()['layers'],20)
  self.cast(f,s.TIGER,8420);seen=[];original=phase.quote_player
  r.boss['physical']=r.boss['wire']=tuple(f.f.terrain.point)
  def capture(p,*args,**kw):
   result=original(p,*args,**kw);seen.append(p);return result
  with patch.object(phase,'quote_player',side_effect=capture):self.cast(f,s.TIGER,8421)
  self.assertEqual(seen[0].math.damage_factor,10);self.assertEqual(mark()['layers'],1)

 def test_guard_real_npc_block_and_counter1000_store_rollback(self):
  f,r,e=self.ready();f.effect.powers[9]=(0,100);self.cast(f,s.GUARD,8430,.9)
  hp=r.store.state.powers[0];r.rng.seed(1);r._attack(f.f.terrain.point)
  self.assertEqual(r.store.state.powers[0],hp);self.assertEqual(f.effect.powers[9][0],10)
  self.assertIn('guard_counter',e.state['career_semantics']['10']['statuses'])
  cd=r.cooldowns[s.GUARD];origin=f.f.terrain.point;r.boss['physical']=(origin[0]-1000,*origin[1:]);r.boss['wire']=r.boss['physical']
  before=copy.deepcopy((e.state,r.boss,r.store.state,f.effect.powers))
  with patch.object(r.store,'_commit',side_effect=OSError('格反失败')):a.route(f,s.GUARD,8431)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.boss,r.store.state,f.effect.powers),before)
  self.cast(f,s.GUARD,8431);self.assertLess(r.boss['hp'][0],before[1]['hp'][0])
  self.assertEqual(r.cooldowns[s.GUARD],cd);self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockdown')

 def test_xp_four_original_actions_three_actual_hits_and500cost(self):
  f,r,e=self.ready();draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,1000)
  r.store._commit(draft);f.effect.powers[4]=draft.powers[4];a.route(f,s.XP,8440)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([st['skill']for st in e.pending['plan']['stages']],[11117101,11117201,11117301,11117501])
  a.pump(f,8);self.assertEqual(r.store.state.powers[4],(500,1000))
  self.assertEqual([v['resolved']for k,v in f.events if k=='dungeon_player_hit'],[11117101,11117201,11117501])

 def test_actual_common_roll_clears_wuchen_only_after_success(self):
  f,r,e=self.ready(common=True);self.cast(f,s.FEIHONG,8441)
  before=copy.deepcopy((e.state,r.store.state,f.effect.powers))
  with patch.object(r.store,'_commit',side_effect=OSError('无尘翻滚失败')):f.route(1107005,8442)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.store.state,f.effect.powers),before)
  f.route(1107005,8442);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertNotIn('wuchen',e.state['career_semantics']['10']['statuses'])
  self.assertFalse(e.state['status']['career_effect_leases'])

 def test_actual_elite_execute_is_critical_heals30_grants50longmang50xp_and_resets(self):
  for groups,expected_leaf,expected_longmang in (((),11118101,52),((11111023,),s.XUAN_QISHA,60)):
   with self.subTest(groups=groups):
    f,r,e=self.ready(groups);r.boss['row']=copy.deepcopy(r.boss['row'])
    r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE';r.boss['hp']=(1,700000)
    draft=copy.deepcopy(r.store.state);hpmax=draft.powers[0][1];draft.powers[0]=(hpmax//2,hpmax)
    draft.powers[4]=(0,1000);draft.travel['instance']['hp'][str(r.boss['actor'])]=[1,700000]
    r.store._commit(draft);f.effect.powers.update(draft.powers);f.effect.powers[9]=(0,100)
    seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     result=original(p,*args,**kw);seen.append((p,result));return result
    with patch.object(phase,'quote_player',side_effect=capture):self.cast(f,s.XUAN,8443)
    self.assertEqual([p.actual_leaf for p,_ in seen],[expected_leaf])
    self.assertTrue(seen[0][1]['hits'][0]['critical']);self.assertTrue(seen[0][1]['killed'])
    self.assertEqual(r.store.state.powers[0][0],hpmax//2+hpmax*30//100)
    self.assertEqual(r.store.state.powers[4][0],50);self.assertEqual(f.effect.powers[9][0],expected_longmang)
    self.assertLessEqual(r.cooldowns[s.XUAN],f.clock.now)

 def test_guihe_real_retreat_immunity_then_expiry_allows_damage(self):
  f,r,e=self.ready();a.route(f,s.GUIHE,8444);self.assertTrue(e.last_result['accepted'],e.last_result)
  hp=r.store.state.powers[0];r.boss['physical']=(f.f.terrain.point[0]-700,*f.f.terrain.point[1:])
  r.boss['wire']=r.boss['physical'];r.boss['attack_is_ranged']=True;r.rng.seed(1)
  r._attack(f.f.terrain.point);self.assertEqual(r.store.state.powers[0],hp)
  a.pump(f,1);f.clock.now=104;r.rng.seed(1);r._attack(f.f.terrain.point)
  self.assertLess(r.store.state.powers[0][0],hp[0]);self.assertTrue(f.f.terrain.calls)

 def test_actual_wuchen10_per_second_plus_passive_and8second_expiry(self):
  import native_career_tick_owner as tick
  f,r,e=self.ready();f.effect.powers[9]=(0,100);a.route(f,s.FEIHONG,8445);r.accepted(f.skills.poll_replies())
  f.clock.now=101;tick.bind(r,e);tick.poll(e);self.assertEqual(f.effect.powers[9][0],11)
  f.clock.now=104;tick.poll(e);self.assertEqual(f.effect.powers[9][0],22)
  f.clock.now=108;tick.poll(e);self.assertEqual(f.effect.powers[9][0],23)
  self.assertNotIn('wuchen',e.state['career_semantics']['10']['statuses'])


class ConglongPublicDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics import test_career_area_owner as public
  public.ActualOwnerTests.setUpClass()
 def ready(self,groups=()):
  from static.skill_semantics import test_career_area_owner as public
  h=public.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(10)
  p=copy.deepcopy(h.profiles[10]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups);p=enhance_profile(p)
  f.c.profile=p;f.skills.update_profile(p);draft=copy.deepcopy(w.store.state)
  w.scene=f.c.npcs.scene='e'*32;w.state['scene']=w.scene
  for mob in w.state['mobs'].values():
   mob['scene']=w.scene;mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes']['nMAX_HP']=700000
  for index in(0,1):
   draft.powers[index]=(p['powers'][index],p['powers'][index]);f.effect.powers[index]=draft.powers[index]
  w.store._commit(draft);f.effect.powers[9]=(0,100)
  return h,f,w,e
 def drain(self,f,seconds):
  answered=set()
  for _ in range(int(seconds*20)):
   for ticket,scene,points in f.f.terrain.calls:
    if ticket not in answered:
     f.f.terrain.results[ticket]=dict(scene=scene,points=[dict(**p,ok=True,wire_z=500,physical_z=1000,z_factor=2)for p in points]);answered.add(ticket)
   f.w.accepted(f.skills.poll_replies());f.f.clock.now+=.05
 def test_basic_three_original_inputs_hit_current_front_area_per_child(self):
  h,f,w,e=self.ready();actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  hits_by_input=[]
  for flow,positions,children in((8601,(100,200),(11115101,11115101)),
                                 (8602,(100,-500),(11115201,)),
                                 (8603,(100,200),(11115301,11115301))):
   for actor,x in zip(actors,positions):h.place(w,actor,origin,x,0)
   before=len([1 for k,_ in f.events if k=='world_mob_hit'])
   f.route(s.BASIC,flow);self.drain(f,1.2)
   hits=[v for k,v in f.events if k=='world_mob_hit'][before:]
   self.assertEqual([v['resolved'] for v in hits],list(children))
   self.assertTrue(all(v['damage']>0 for v in hits))
   if flow==8602:self.assertEqual(hits[0]['actor'],actors[0])
   else:self.assertEqual({v['actor'] for v in hits},set(actors))
   hits_by_input.append(hits)
  self.assertEqual([len(hits) for hits in hits_by_input],[2,1,2])
  self.assertLessEqual(w.cooldowns[s.WOLF],f.f.clock.now)
 def test_xuan_qisha_hits_only_selected_public_mob_and_grants_ten(self):
  h,f,w,e=self.ready((11111023,11111040))
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for actor in actors:h.place(w,actor,origin,200,0)
  f.route(s.XUAN,8650)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9][0],0)
  self.drain(f,.6)
  hits=[v for k,v in f.events if k=='world_mob_hit']
  self.assertEqual([(v['actor'],v['resolved']) for v in hits],[(actors[0],s.XUAN_QISHA)])
  self.assertGreater(hits[0]['damage'],0)
  self.assertEqual(f.effect.powers[9][0],10)
  self.assertEqual(e.state['career_semantics']['10']['statuses'][s.LONGWEI]['layers'],1)

 def test_wolf_wuqu_actual_npc_damage_changes_dingli_only(self):
  observed=[]
  original=phase.quote_player
  for groups in((),(11111009,),(11111008,)):
   h,f,w,e=self.ready(groups);actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
   h.place(w,actors[0],origin,200,0);h.place(w,actors[1],origin,1300,0)
   mob=w.state['mobs'][actors[0]];mob['dingli']=(1000,1000)
   mob['original_definition']['attributes']['nMAX_DINGLI']='1000'
   plans=[]
   def capture(p,*args,**kwargs):
    result=original(p,*args,**kwargs);plans.append((p,result));return result
   with patch.object(phase,'quote_player',side_effect=capture):
    f.route(s.WOLF,8610);self.drain(f,1)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertEqual(len(plans),1)
   hit=next(v for k,v in f.events if k=='world_mob_hit' and v['actor']==actors[0])
   phase_plan,plan=plans[0]
   observed.append(dict(group=groups,damage=plan['damage'],dingli_damage=plan['dingli_damage'],
                        hp_loss=700000-w.state['mobs'][actors[0]]['hp'][0],
                        dingli_loss=1000-w.state['mobs'][actors[0]]['dingli'][0],
                        hit_actor=hit['actor'],dingli_factor=phase_plan.math.dingli_factor))
  self.assertEqual(observed[0]['damage'],observed[1]['damage'])
  self.assertEqual(observed[0]['hp_loss'],observed[1]['hp_loss'])
  self.assertEqual([x['dingli_factor']for x in observed],[1,1.2,1])
  base=observed[0]['dingli_damage']
  self.assertGreater(base,0)
  self.assertEqual(observed[1]['dingli_damage'],math.ceil(base*1.2))
  self.assertEqual(observed[2]['dingli_damage'],base)
  self.assertEqual(observed[2]['hp_loss'],2*observed[0]['hp_loss'])
  for result in observed:self.assertEqual(result['dingli_loss'],result['dingli_damage'])
  self.assertEqual(observed[0]['hit_actor'],observed[1]['hit_actor'])
 def test_feihong_wuqu_commits_67second_deadline_and_wire_once_after_store_retry(self):
  from cooldown_protocol import decode_cooldown
  from native_skill_cooldowns import binding
  for groups,duration in(((),70000),((11111045,),67000)):
   with self.subTest(groups=groups):
    h,f,w,e=self.ready(groups);started=f.f.clock.now
    maximum=f.effect.powers[3][1]
    f.effect.powers[3]=(11,maximum)
    before=copy.deepcopy((w.cooldowns,w.store.state,e.state,f.effect.powers))
    disk=w.store.path.read_bytes()
    with patch.object(w.store,'_commit',side_effect=OSError('飞鸿武曲冷却提交失败')):
     rejected=f.route(s.FEIHONG,8620)
    self.assertFalse(e.last_result['accepted'])
    self.assertEqual((w.cooldowns,w.store.state,e.state,f.effect.powers),before)
    self.assertEqual(w.store.path.read_bytes(),disk)
    self.assertFalse([p for p in rejected if int.from_bytes(p[4:8],'big')==0x4269])
    packets=f.route(s.FEIHONG,8620)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(w.cooldowns[s.FEIHONG],started+duration/1000)
    self.assertEqual(f.effect.powers[3],(maximum if groups else 11,maximum))
    cd_id=binding(s.FEIHONG)['cd_id']
    rows=[row for packet in packets if int.from_bytes(packet[4:8],'big')==0x4269
          for row in decode_cooldown(packet)[1] if row.id==cd_id]
    self.assertEqual([(row.type,row.left,row.total)for row in rows],[(1,duration,duration)])
    before=copy.deepcopy((w.cooldowns,w.store.state,e.state,f.effect.powers))
    disk=w.store.path.read_bytes()
    self.assertEqual(f.route(s.FEIHONG,8620),[])
    self.assertEqual((w.cooldowns,w.store.state,e.state,f.effect.powers),before)
    self.assertEqual(w.store.path.read_bytes(),disk)
 def test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu(self):
  for root,group,length in((s.BAXIA,11111010,2000),(s.TAOTIE,11111034,1200),(s.TIGER,11111042,1700)):
   h,f,w,e=self.ready((group,));actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
   for actor,x in zip(actors,(100,length)):h.place(w,actor,origin,x,0)
   rows=[];original=phase.quote_player
   def capture(p,*args,**kw):
    result=original(p,*args,**kw);rows.append(p);return result
   with patch.object(phase,'quote_player',side_effect=capture):f.route(root,8450);self.drain(f,4)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   hits=[v for k,v in f.events if k=='world_mob_hit'];self.assertEqual({v['actor']for v in hits},set(actors),(root,f.events[-10:]))
   self.assertEqual(len(hits),2)
   if root!=s.TIGER:self.assertTrue(all(p.math.damage_factor==1.1 for p in rows))
   else:self.assertAlmostEqual(w.cooldowns[root],100+e.row(root)['cdLength']/1000-2)
 def test_rectangle_excludes_rear_side_layer_and_longzhu_outside(self):
  for x,y,layer in((2001,0,0),(100,201,0),(-100,0,0),(100,0,1)):
   h,f,w,e=self.ready();a1,b1=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
   h.place(w,a1,origin,1950,0);h.place(w,b1,origin,x,y,layer=layer)
   f.route(s.BAXIA,8451);f.drain(4)
   self.assertEqual([v['actor']for k,v in f.events if k=='world_mob_hit'],[a1])
 def test_wolf_anchor700_circle_edge1200_hits_both_and701_anchor_rejected(self):
  h,f,w,e=self.ready((11111006,));actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for actor,x in zip(actors,(700,1200)):h.place(w,actor,origin,x,0)
  w.cooldowns[s.HAN]=160;f.route(s.WOLF,8452);f.drain(3)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual({v['actor']for k,v in f.events if k=='world_mob_hit'},set(actors))
  self.assertEqual(w.cooldowns[s.HAN],159)
  h,f,w,e=self.ready();actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  h.place(w,actors[0],origin,701,0);f.route(s.WOLF,8453)
  self.assertFalse(e.last_result['accepted']);self.assertFalse([v for k,v in f.events if k=='world_mob_hit'])
 def test_pulao_retains_original_selected600_circle_at2500_and_front(self):
  h,f,w,e=self.ready((11111025,));actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for actor,x in zip(actors,(2400,2500)):h.place(w,actor,origin,x,0)
  f.route(s.PULAO,8454);f.drain(3);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual({v['actor']for k,v in f.events if k=='world_mob_hit'},set(actors))
 def test_wolf_qisha_two_npcs_gain_five_once_after_successful_area_retry(self):
  h,f,w,e=self.ready((11111008,));actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for actor,x in zip(actors,(100,200)):h.place(w,actor,origin,x,0)
  f.route(s.WOLF,8455);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(10,100))
  raw=f.skills.poll_replies()
  before=copy.deepcopy((w.state,e.state,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('封狼斩命中写盘失败')) as commit:w.accepted(raw)
  self.assertTrue(commit.called)
  self.assertEqual((w.state,e.state,f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies()
  plans=[];original=phase.quote_player
  def capture(p,*args,**kw):
   q=original(p,*args,**kw);plans.append(p.math.hp_damage_factor);return q
  with patch.object(phase,'quote_player',side_effect=capture):w.accepted(retry)
  w.accepted(retry)
  hits=[v for k,v in f.events if k=='world_mob_hit']
  self.assertCountEqual([v['actor'] for v in hits],actors)
  self.assertEqual(plans,[2,2])
  for hit in hits:self.assertEqual(700000-w.state['mobs'][hit['actor']]['hp'][0],hit['damage'])
  self.assertEqual(f.effect.powers[9],(15,100))
  self.assertNotIn(f'short_window:{s.WOLF}',e.state['career_semantics']['10']['statuses'])

if __name__=='__main__':unittest.main(verbosity=2)
