"""当前雪衣完整增强profile、真实施放/妹妹ACK/命中/受击与Store。"""
import copy,math,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_sister_production import ProductionTests
from static.skill_semantics import audit_description_forms as a
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_career_tick_owner import prepare,commit
import native_career_phase_bridge as phase


class XueyiDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):ProductionTests.setUpClass()
 def ready(self,groups=(),summoned=False,settle_landing=True):
  x=ProductionTests();self.addCleanup(x.doCleanups)
  original=ProductionTests.profiles[11];p=copy.deepcopy(original)
  p['_description_semantics_enabled']=True;p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  ProductionTests.profiles[11]=enhance_profile(p)
  try:f,e,r,tx,rx=x.summon()if summoned else x.ready()
  finally:ProductionTests.profiles[11]=original
  f.clock.advance(.26);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100);f.r.rng.seed(1)
  if summoned:
   bx,by,bz,layer=f.r.boss['wire'];f.r.boss['wire']=(bx,by,500,layer)
  if summoned and settle_landing:
   f.clock.advance(1)
   prepare(e)
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in q['points']])
   commit(prepare(e))
   from native_career_target_motion_bridge import tick
   f.clock.advance(2);tick(e);commit(prepare(e))
  return f,e,r
 def cast(self,f,root,flow,seconds=2):
  a.route(f,root,flow);e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  a.pump(f,seconds)
  self.assertFalse([(k,v)for k,v in f.events if k=='career_description_phase_exception'])
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def set_hp(self,f,current):
  draft=copy.deepcopy(f.store.state);draft.powers[0]=(current,draft.powers[0][1]);f.store._commit(draft);f.effect.powers[0]=draft.powers[0]
 def arm(self,f,e):
  # 真实五连合击，妹妹第十点影达到100，触发下一次未满强化。
  f.effect.powers[10]=(90,100);self.cast(f,11141026,8600,1)
  self.assertIn('weiman_ready',e.state['career_semantics']['11']['statuses']);f.clock.advance(.3)
 def test_huanxue_longzhu_actual_hit_5_without_sister15_with_sister_and_store_retry(self):
  for summoned,expected in((False,5),(True,15)):
   f,e,r=self.ready(summoned=summoned);a.route(f,11141047,8601);self.assertTrue(e.last_result['accepted'],e.last_result)
   raw=f.skills.poll_replies();before=copy.deepcopy((e.state,f.r.boss,f.effect.powers,f.store.state))
   with patch.object(f.store,'_commit',side_effect=OSError('涣雪命中失败')):f.r.accepted(raw)
   self.assertEqual((e.state,f.r.boss,f.effect.powers,f.store.state),before)
   f.clock.advance(.3);f.r.accepted(raw);self.assertEqual(f.effect.powers[9],(expected,100))
   f.r.accepted(raw);self.assertEqual(f.effect.powers[9],(expected,100))
 def test_rebirth_sacrifice_plus_maximum5_in_one_real_tick_store(self):
  f,e,r=self.ready(summoned=True);maximum=f.store.state.powers[0][1];self.set_hp(f,maximum//20)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers));sister=r.service.ledger()['entity'];transfer=min(sister['hp'][0],sister['hp'][1]//2)
  f.clock.advance(1)
  with patch.object(f.store,'_commit',side_effect=OSError('重生存档失败')):
   with self.assertRaises(OSError):commit(prepare(e))
  self.assertEqual((e.state,f.store.state,f.effect.powers),before);self.assertIsNotNone(r.service.ledger()['entity'])
  commit(prepare(e));self.assertEqual(f.store.state.powers[0][0],min(maximum,maximum//20+transfer+maximum*5//100))
  self.assertIsNone(r.service.ledger()['entity']);self.assertEqual(e.state['career_semantics']['11']['counters']['rebirth_ready_at'],f.clock()+180)
  hp=f.store.state.powers[0];f.clock.advance(1);commit(prepare(e));self.assertEqual(f.store.state.powers[0],hp)
 def test_weiman_three_actual_hits_current_width_and_same_store_retry(self):
  f,e,r=self.ready();a.route(f,11141022,8610);self.assertTrue(e.last_result['accepted'],e.last_result)
  stages=e.pending['plan']['stages'];self.assertEqual(len(stages),3)
  self.assertEqual([s['row']['_current_xueyi_description']['source_leaf']for s in stages],[11141022,11141024,11141025])
  self.assertTrue(all(s['row']['_current_xueyi_description']['width']==440 for s in stages))
  self.assertTrue(any(l['kind']=='superarmor'for l in e.state['status']['career_effect_leases'].values()))
  raw=f.skills.poll_replies();before=copy.deepcopy((e.state,f.r.boss,f.effect.powers,f.store.state))
  with patch.object(f.store,'_commit',side_effect=OSError('未满第一击失败')):f.r.accepted(raw)
  self.assertEqual((e.state,f.r.boss,f.effect.powers,f.store.state),before)
  f.clock.advance(.3);f.r.accepted(raw);a.pump(f,3)
  self.assertEqual(len(self.hits(f,11141022)),3);self.assertTrue(all(v['damage']>0 for v in self.hits(f,11141022)))
 def test_weiman_enhanced_real_shadow100_last_reach_and_slow_poll_keeps_paid_bonus(self):
  f,e,r=self.ready((11241011,),summoned=True);self.arm(f,e)
  a.route(f,11141022,8611);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([s['row']['selection']['range']for s in e.pending['plan']['stages']],[650,650,850])
  f.clock.advance(6);seen=[];original=phase.quote_player
  def quote(p,*args,**kw):
   result=original(p,*args,**kw);seen.append((p,result));return result
  with patch.object(phase,'quote_player',side_effect=quote):a.pump(f,2)
  self.assertEqual(len(seen),3);self.assertTrue(all(p.math.damage_factor==1.5 for p,q in seen))
  self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
 def test_weiman_qisha_three_npc_hits_normal_and_enhanced(self):
  for enhanced,factor in ((False,1.5),(True,2.25)):
   with self.subTest(enhanced=enhanced):
    f,e,r=self.ready((11241010,),summoned=enhanced)
    if enhanced:self.arm(f,e)
    seen=[];original=phase.quote_player
    def quote(p,*args,**kw):
     seen.append(p.math.damage_factor)
     return original(p,*args,**kw)
    with patch.object(phase,'quote_player',side_effect=quote):self.cast(f,11141022,8612)
    self.assertEqual(seen,[factor]*3)
    self.assertEqual(len(self.hits(f,11141022)),3)
 def test_cleanse_current_light10_full_dingli_real_retreat_immunity_and_expiry(self):
  f,e,r=self.ready();f.effect.powers[3]=(0,f.effect.powers[3][1]);before=copy.deepcopy((e.state,f.effect.powers,f.store.state))
  with patch.object(f.store,'_commit',side_effect=OSError('解控施法失败')):a.route(f,11141076,8620)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.store.state),before)
  self.cast(f,11141076,8621,.2);self.assertEqual(f.effect.powers[9],(10,100));self.assertEqual(f.effect.powers[3][0],f.effect.powers[3][1])
  self.assertIsNotNone(getattr(e,'_xueyi_cleanse_motion',None));hp=f.store.state.powers[0];f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0],hp)
  f.clock.advance(3);f.r.rng.seed(1);f.r._attack(f.f.terrain.point);self.assertLess(f.store.state.powers[0][0],hp[0])

 def test_shadow100_real_defense_and_recall_real_attack_expire(self):
  f,e,r=self.ready(summoned=True);base=f.r._player(f.f.terrain.point).stats;self.arm(f,e)
  active=f.r._player(f.f.terrain.point).stats
  self.assertEqual(active.external_defense,base.external_defense*1.2);self.assertEqual(active.internal_defense,base.internal_defense*1.2)
  f.clock.advance(35);self.cast(f,11141006,8622,1)
  active=f.r._player(f.f.terrain.point).stats;self.assertEqual(active.external_defense,base.external_defense)
  self.assertEqual(active.external_attack,tuple(v*1.2 for v in base.external_attack));self.assertEqual(active.internal_attack,tuple(v*1.2 for v in base.internal_attack))
  self.assertIn('weiman_ready',e.state['career_semantics']['11']['statuses'])
  f.clock.advance(10.1);self.assertEqual(f.r._player(f.f.terrain.point).stats.external_attack,base.external_attack)

 def test_cleanse_late_ground_immunity_starts_at_actual_commit_and_expires(self):
  f,e,r=self.ready();a.route(f,11141076,8623);self.assertTrue(e.last_result['accepted'],e.last_result)
  f.r.accepted(f.skills.poll_replies());bridge=e._career_motion_bridge
  pending=next(iter(bridge.rows.values()))['pending'];f.clock.advance(2.1)
  hp=f.store.state.powers[0];f.r.rng.seed(1);f.r.boss.update(next_attack=0,skill_ready={},skill_index=0);f.r._attack(f.f.terrain.point)
  self.assertLess(f.store.state.powers[0][0],hp[0])
  j=pending.job;f.f.terrain.results[j.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j.points])
  self.assertTrue(f.r.accepted([pending.raw]),f.events[-5:]);self.assertIsNotNone(e._xueyi_cleanse_motion)
  hp=f.store.state.powers[0];f.r.rng.seed(1);f.r.boss.update(next_attack=0,skill_ready={},skill_index=0);f.r._attack(f.f.terrain.point);self.assertEqual(f.store.state.powers[0],hp)
  f.clock.advance(1.71);f.r.rng.seed(1);f.r.boss.update(next_attack=0,skill_ready={},skill_index=0);f.r._attack(f.f.terrain.point);self.assertLess(f.store.state.powers[0][0],hp[0])

 def test_real_landing_gather_waits_terrain_and_store_wuqu_control_once(self):
  from native_career_target_motion_bridge import _get,Prepared,tick
  f,e,r=self.ready((11241043,),summoned=True,settle_landing=False);f.clock.advance(1)
  # 已经过真实172、地形、Store、0x58d发送和ACK；下一Tick处理落地。
  old=copy.deepcopy((e.state,f.store.state,f.r.boss));self.assertIsNone(prepare(e))
  bridge=_get(f.r,e);self.assertEqual(len(bridge.rows),1,bridge.failures)
  row=next(iter(bridge.rows.values()));job=row['pending'].job
  self.assertEqual((e.state,f.store.state,f.r.boss),old)
  for request in job.requests:
   f.f.terrain.results[request.ticket]=dict(scene=e.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=500,z_factor=2)for q in request.points])
  proposal=prepare(e);self.assertIsInstance(proposal.xueyi_motion,Prepared,bridge.failures)
  with patch.object(f.store,'_commit',side_effect=OSError('妹妹聚拢失败')):
   with self.assertRaises(OSError):commit(proposal)
  self.assertEqual((e.state,f.store.state,f.r.boss),old)
  proposal=prepare(e);packets=commit(proposal)
  self.assertTrue(packets);control=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual((control['source'],control['control']),(11141068,'knockup'))
  self.assertNotIn('summon_pending',e.state['career_semantics']['11']['counters'])
  f.clock.advance(2);tick(e);self.assertEqual(tuple(f.r.boss['physical']),tuple(r.service.ledger()['entity']['position']))
  f.clock.advance(1);commit(prepare(e));self.assertFalse(bridge.rows)

 def test_paid_jingang_slow_poll_never_emits_sister_or_additional_light(self):
  f,e,r=self.ready(summoned=True);f.r.boss.update(super_armor=True,control_immune=True)
  a.route(f,11141026,8630);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertTrue(all('_current_jingang_local_source'in s['row']for s in e.pending['plan']['stages']))
  self.assertEqual(f.effect.powers[9],(20,100));f.clock.advance(6);a.pump(f,2)
  self.assertEqual(len(self.hits(f,11141026)),2);self.assertEqual(f.effect.powers[9],(20,100));self.assertEqual(f.effect.powers[10],(0,100))

 def test_confirmed_summon_delayed_tick_keeps_landing_and_birth_qisha(self):
  f,e,r=self.ready((11241042,),summoned=True,settle_landing=False);f.clock.advance(6)
  self.assertIsNone(prepare(e))
  from native_career_target_motion_bridge import _get
  bridge=_get(f.r,e);self.assertEqual(len(bridge.rows),1,bridge.failures)
  job=next(iter(bridge.rows.values()))['pending'].job
  for request in job.requests:
   f.f.terrain.results[request.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=500,z_factor=2)for p in request.points])
  commit(prepare(e));birth=e.state['career_semantics']['11']['counters']['birth_qisha']
  self.assertEqual((birth['actor'],birth['summoned_at']),(r.service.ledger()['entity']['actor'],r.service.ledger()['entity']['summoned_at']))

 def test_birth_qisha_applies_to_first_actual_sister_attack_before_landing_tick(self):
  f,e,r=self.ready((11241042,),summoned=True,settle_landing=False);seen=[];original=phase.quote_player
  def quote(p,*args,**kw):seen.append(p.math.damage_factor);return original(p,*args,**kw)
  f.clock.advance(.74)
  with patch.object(phase,'quote_player',side_effect=quote):self.cast(f,11141037,8632,.2)
  self.assertEqual(seen,[2.8]);self.assertTrue(any(v['damage']>0 for v in self.hits(f,11141037)))

 def test_original_summon_guard_coattack_heal_and_rest(self):
  import native_career_sister_combat as combat
  for group,guard_factor,rest in ((11241042,8.4,0),(11241041,1.,30)):
   with self.subTest(group=group):
    f,e,r=self.ready((group,),summoned=True,settle_landing=False)
    entity=r.service.ledger()['entity']
    self.assertEqual(entity['source_root'],11141068)
    self.assertTrue(e.handles(11141022))
    self.assertTrue(all(not e.handles(root) for root in (11144068,11144070,11144072)))
    x,y,z,layer=f.r.boss['physical']
    f.f.terrain.point=(x+300,y,z,layer)
    f.r._attack(f.f.terrain.point)
    hp,maximum=r.service.ledger()['entity']['hp']
    self.assertLess(hp,maximum)
    f.clock.advance(.74)
    a.route(f,11141032,8870)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    factors=[];original=combat.quote_attack
    def quote(*args,**kw):
     factors.append(kw['career_modifiers'].damage_factor)
     return original(*args,**kw)
    with patch.object(combat,'quote_attack',quote):
     f.r.accepted(f.skills.poll_replies())
    self.assertEqual(len(factors),1)
    self.assertAlmostEqual(factors[0],guard_factor)
    self.assertEqual(r.service.ledger()['entity']['hp'][0],min(maximum,hp+maximum//100) if rest==0 else hp)
    f.clock.advance(35)
    a.route(f,11141006,8871)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertAlmostEqual(r.service.ledger()['ready_at'],f.clock()+rest)
    leave=r.service.pending_outbox()[0]
    self.assertTrue(r.send_owned_response(r.service.connection,leave))
    f.clock.advance(1)
    commit(prepare(e))
    ProductionTests().route(f,e,11141068,8872)
    self.assertEqual(bool(e.last_result.get('pending_ground')),rest==0,e.last_result)

 def test_original_summon_wing_damage_cooldown_and_source(self):
  import native_xueyi_autonomous as auto
  for group,factor in ((11241042,11.2),(11241041,1.)):
   with self.subTest(group=group):
    f,e,r=self.ready((group,),summoned=True)
    entity=r.service.ledger()['entity']
    ready=entity['cooldowns'].get(auto.WING)
    if ready:f.clock.advance(ready-f.clock())
    import native_dungeon_damage as damage
    seen=[];original=damage.quote_attack
    def quote(skill,*args,**kw):
     if skill==auto.WING:seen.append(kw['career_modifiers'].damage_factor)
     return original(skill,*args,**kw)
    with patch.object(damage,'quote_attack',quote):
     proposal=prepare(e)
    self.assertEqual(seen,[factor])
    hit=proposal.action.quotes[0]['damage_plan']
    self.assertEqual((hit['source_career_root'],hit['caster'],hit['skill_id']),(11141068,entity['actor'],auto.WING))
    self.assertGreater(hit['damage'],0)
    commit(proposal)
    self.assertAlmostEqual(r.service.ledger()['entity']['cooldowns'][auto.WING],f.clock()+10)
    self.assertNotIn(auto.KEY,e.state['status'])

 def test_original_pojun_halves_area_damage_and_preserves_direct_damage(self):
  from static.skill_semantics.test_career_sister_owner import SisterOwnerTests
  f,e,r=self.ready((11241041,),summoned=True)
  service=r.service;hp=service.ledger()['entity']['hp']
  original=SisterOwnerTests.npc_quote(self,f,service)
  for area,factor in ((True,.5),(False,1.)):
   proposal=service.prepare_damage(original,dict(scope=e.scope,event_id='original-pojun',attacker_generation=id(f.r.boss),is_area_damage=area))
   self.assertEqual(proposal.applied[0]['area_multiplier'],factor)
   self.assertEqual(proposal.state['career_sister_owner']['entity']['hp'][0],hp[0]-min(hp[0],max(1,round(original['incoming_damage']*factor))))

 def test_normal_five_real_hit_suppresses_target(self):
  f,e,r=self.ready();self.cast(f,11141026,8631,.2)
  control=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual((control['source'],control['control']),(11141026,'suppression'))

 def test_bianchi_qisha_only_third_body_hit_reduces_guard_by_four_seconds(self):
  f,e,r=self.ready((11241038,))
  initial=f.clock()+60
  f.r.cooldowns[11141032]=initial
  for step in range(3):
   self.cast(f,11141018,8780+step,.85)
   self.assertEqual(len(self.hits(f,11141018)),step+1)
   self.assertAlmostEqual(f.r.cooldowns[11141032],initial-(4 if step==2 else 0))

 def test_assist_guard_range_and_shadow_at_distance_and_time_boundaries(self):
  for group,block,delay,distance,expected in (
      (11241024,True,14.999,1500,True),(11241024,True,5,1501,False),
      (11241024,True,15,601,False),(11241024,False,5,601,False),(11241023,True,5,601,False)):
   with self.subTest(group=group,block=block,delay=delay,distance=distance):
    f,e,r=self.ready((group,),summoned=True)
    a.route(f,11141032,8790)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    f.r.accepted(f.skills.poll_replies())
    if block:
     f.r.rng.seed(1)
     f.r._attack(f.f.terrain.point)
     self.assertIn('guard_follow',e.state['career_semantics']['11']['statuses'])
    f.clock.advance(delay)
    x,y,z,layer=r.service.ledger()['entity']['position']
    f.r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,z//2,layer))
    before=f.effect.powers[10][0]
    self.cast(f,11141037,8791,1)
    self.assertEqual(len(self.hits(f,11141037)),int(expected))
    self.assertEqual(f.effect.powers[10][0]-before,10 if expected else 0)

 def test_assist_selected_knacks_real_sister_damage_shadow_and_cooldown(self):
  for group,factor,shadow in((None,1.,10),(11241023,1.,40),(11241022,3.,10),(11241024,1.,10)):
   with self.subTest(group=group):
    f,e,r=self.ready((group,) if group else (),summoned=True);seen=[];original=phase.quote_player;started=f.clock()
    def quote(p,*args,**kw):
     result=original(p,*args,**kw);seen.append((p,result));return result
    with patch.object(phase,'quote_player',side_effect=quote):self.cast(f,11141037,8633,.2)
    self.assertEqual(len(seen),1);p,q=seen[0]
    self.assertEqual(p.math.damage_factor,factor);self.assertGreater(q['damage'],0)
    self.assertEqual(q['caster'],r.service.ledger()['entity']['actor'])
    self.assertEqual(f.effect.powers[10],(shadow,100))
    control=e.state['status']['career_controls'][str(f.r.boss['actor'])]
    self.assertEqual((control['source'],control['control']),(11141037,'knockup'))
    if group==11241024:self.assertAlmostEqual(f.r.cooldowns[11141037]-started,25)


class XueyiPublicDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_career_sister_public import SisterPublicTests
  SisterPublicTests.setUpClass()
 def ready(self,root,groups=()):
  from static.skill_semantics.test_career_sister_public import SisterPublicTests
  f=SisterPublicTests();self.addCleanup(f.doCleanups);old=SisterPublicTests.profile
  p=copy.deepcopy(old);p['_description_semantics_enabled']=True;p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  SisterPublicTests.profile=enhance_profile(p)
  try:x,w,e,s,raw,ph,ctx=f.ready(root)
  finally:SisterPublicTests.profile=old
  w.rng.seed(1);return x,w,e,s,raw,ph,ctx
 def set_positions(self,w,positions):
  actors=list(w.state['mobs'])
  for actor,pos in zip(actors,positions):
   node=w.state['mobs'][actor];node['physical_position']=pos;node['hp']=(100000,100000)
   node['original_definition']=copy.deepcopy(node['original_definition']);node['original_definition']['attributes']['nMAX_HP']=100000
   w.entries[node['point_id']]['hp']=node['hp']
  return actors
 def test_actual_weiman_width220_side_boundary_and_three_area_phases(self):
  x,w,e,s,raw,ph,ctx=self.ready(11141022);origin=ctx['position']
  actors=self.set_positions(w,[(origin[0]+200,origin[1]+220,origin[2],origin[3]),(origin[0]+200,origin[1]+221,origin[2],origin[3])])
  w.accepted([raw])
  for _ in range(3):x.f.clock.now+=.50001;w.accepted(x.skills.poll_replies())
  hits=[v for k,v in x.events if k=='world_mob_hit'and v['spell']==11141022]
  self.assertEqual(len(hits),3,x.events[-6:]);self.assertTrue(all(v['actor']==actors[0]for v in hits))
  self.assertEqual(w.state['mobs'][actors[1]]['hp'],(100000,100000))

 def test_weiman_height_boundary_at_far_corner(self):
  x,w,e,s,raw,ph,ctx=self.ready(11141022);ox,oy,oz,layer=ctx['position']
  inside,outside=self.set_positions(w,[(ox+650,oy+220,oz+300,layer),(ox+650,oy+220,oz+301,layer)])
  w.accepted([raw])
  for _ in range(3):x.f.clock.now+=.50001;w.accepted(x.skills.poll_replies())
  hits=[v for k,v in x.events if k=='world_mob_hit'and v['spell']==11141022]
  self.assertEqual([v['actor']for v in hits],[inside]*3,x.events[-6:])
  self.assertLess(w.state['mobs'][inside]['hp'][0],100000)
  self.assertEqual(w.state['mobs'][outside]['hp'],(100000,100000))

 def test_xp_four_original_area_phases_cost500_once_and_replay_no_damage(self):
  from static.world_mobs.test_world_mob_runtime import request
  x,w,e,s,unused,ph,ctx=self.ready(11141018);origin=ctx['position']
  actors=self.set_positions(w,[(origin[0]+200,origin[1],origin[2],origin[3]),(origin[0]+250,origin[1]+50,origin[2],origin[3])])
  draft=copy.deepcopy(w.store.state);draft.powers[4]=(1000,1000);w.store._commit(draft);x.effect.powers[4]=(1000,1000)
  x.f.clock.now+=.3;raw=request(11141070,8640,ctx['target'],direction=0.)
  pre=w.preflight(0x172,raw);self.assertIsNone(pre)
  w.accepted(x.skills.handle_request(0x172,raw)or[]);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([q['skill']for q in e.pending['plan']['stages']],[11141071,11141072,11141073,11141074])
  used=[]
  for _ in range(100):
   packets=x.skills.poll_replies();used.extend(packets);w.accepted(packets);x.f.clock.now+=.05
   if not e.pending:break
  hits=[v for k,v in x.events if k=='world_mob_hit'and v['spell']==11141070]
  self.assertEqual(len(hits),8,x.events[-8:]);self.assertTrue(all(v['damage']>0 for v in hits))
  self.assertEqual({v['actor']for v in hits},set(actors));self.assertEqual(x.effect.powers[4],(500,1000))
  before=copy.deepcopy((w.state,e.state,w.store.state,x.effect.powers));w.accepted(used)
  self.assertEqual((w.state,e.state,w.store.state,x.effect.powers),before)
 def test_inverse_qisha_real_sister_area_primary4_neighbor3_and_no_control(self):
  x,w,e,s,raw,ph,ctx=self.ready(11141045,(11241030,));origin=ctx['position'];anchor=ctx['target']
  actors=self.set_positions(w,[(origin[0]+200,origin[1],origin[2],origin[3]),(origin[0]+300,origin[1],origin[2],origin[3])]);seen=[];original=phase.quote_player
  def quote(p,*args,**kw):
   result=original(p,*args,**kw);seen.append((p,result));return result
  before=copy.deepcopy((w.state,e.state,w.store.state))
  self.assertFalse(w.accepted([raw]));job=e._xueyi_sister_command_jobs[raw]
  w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=origin[2],wire_z=500)for p in job['points']])
  with patch.object(w.store,'_commit',side_effect=OSError('逆骨范围失败')):w.accepted([raw])
  self.assertEqual((w.state,e.state,w.store.state),before);x.f.clock.now+=.3
  with patch.object(phase,'quote_player',side_effect=quote):out=w.accepted([raw])
  self.assertEqual(len(seen),2,x.events[-7:]);self.assertEqual({p.facts['target']:p.math.damage_factor for p,q in seen},{actor:4 if actor==anchor else 3 for actor in actors})
  self.assertTrue(all(q['caster']==s.ledger()['entity']['actor']and q['damage']>0 for p,q in seen))
  self.assertEqual(x.effect.powers[10],(40,100));self.assertFalse(e.state['status'].get('career_controls'))
  self.assertTrue(all(w.state['mobs'][actor]['hp'][0]<100000 for actor in actors))
  self.assertEqual(int.from_bytes(out[0][4:8],'big'),0xf)
  old_position=tuple(s.ledger()['entity']['position']);expected=tuple(job['ready']['physical'])
  self.assertNotEqual(old_position,expected);self.assertEqual(tuple(s.ledger()['entity']['position']),old_position)
  self.assertTrue(w.c.sister_runtime.send_owned_response(s.connection,out[0]))
  # 实际socket sendall形成回执；原运行时接回执后才安装妹妹的新坐标。
  ack=w.c.sister_runtime.prepare_poll();self.assertIsNotNone(ack)
  with patch.object(w.store,'_commit',side_effect=OSError('妹妹瞬移ACK失败')):
   with self.assertRaises(OSError):w.store._commit(ack.after_store_state)
  self.assertEqual(tuple(s.ledger()['entity']['position']),old_position)
  w.store._commit(ack.after_store_state);w.c.sister_runtime.installed(ack,committed_store=w.store.state)
  self.assertEqual(tuple(s.ledger()['entity']['position']),expected)
  self.assertAlmostEqual(expected[0],round(w.state['mobs'][anchor]['physical_position'][0]-100*math.cos(job['facing'])))

 def test_inverse_wuqu_and_pojun_single_npc_damage_and_control(self):
  for group,factor in((11241031,1.),(11241032,1.)):
   with self.subTest(group=group):
    x,w,e,s,raw,ph,ctx=self.ready(11141045,(group,));seen=[];original=phase.quote_player
    self.assertFalse(w.accepted([raw]));job=e._xueyi_sister_command_jobs[raw]
    w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=ctx['position'][2],wire_z=500)for p in job['points']])
    def quote(p,*args,**kw):
     result=original(p,*args,**kw);seen.append((p,result));return result
    with patch.object(phase,'quote_player',side_effect=quote):w.accepted([raw])
    self.assertEqual(len(seen),1,x.events[-6:]);p,q=seen[0]
    self.assertEqual(p.math.damage_factor,factor);self.assertGreater(q['damage'],0)
    self.assertEqual(q['caster'],s.ledger()['entity']['actor'])
    if group==11241031:
     control=e.state['status']['career_controls'][str(ctx['target'])]
     self.assertEqual(control['control'],'suppression');self.assertAlmostEqual(control['until']-p.facts['now'],3)
    else:self.assertFalse(e.state['status'].get('career_controls'))

 def test_inverse_ground_target_move_cancels_old_command_without_hit(self):
  x,w,e,s,raw,ph,ctx=self.ready(11141045);before=copy.deepcopy((e.state,w.store.state))
  self.assertFalse(w.accepted([raw]));job=e._xueyi_sister_command_jobs[raw]
  w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=500)for p in job['points']])
  node=w.state['mobs'][ctx['target']];old_hp=node['hp'];pos=node['physical_position'];node['physical_position']=(pos[0]+1,*pos[1:])
  from native_xueyi_sister_command import poll
  self.assertFalse(poll(e));self.assertFalse(e._xueyi_sister_command_jobs);self.assertEqual(node['hp'],old_hp)
  self.assertEqual(w.store.state,before[1]);self.assertTrue(any(k=='xueyi_inverse_ground_rejected'for k,v in x.events))

 def test_dash_pojun_actual1700_path_two_targets10percent_and_ground_failure_no_damage(self):
  from native_entry_motion import jobs,poll
  for good in(True,False):
   x,w,e,s,raw,ph,ctx=self.ready(11141034,(11241040,));origin=ctx['position']
   actors=self.set_positions(w,[(origin[0]+500,origin[1],origin[2],origin[3]),(origin[0]+1700,origin[1]+200,origin[2]+300,origin[3])])
   before=copy.deepcopy((w.state,e.state,w.store.state));self.assertFalse(w.accepted([raw]));self.assertEqual((w.state,e.state,w.store.state),before)
   job=next(iter(jobs(w).values()));self.assertEqual(job['distance_total'],1700)
   w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=good,physical_z=origin[2],wire_z=10)for p in job['points']])
   seen=[];original=phase.quote_player
   def quote(p,*args,**kw):
    result=original(p,*args,**kw);seen.append((p,result));return result
   with patch.object(phase,'quote_player',side_effect=quote):poll(w)
   if good:
    self.assertEqual(len(seen),2,x.events[-8:]);self.assertTrue(all(p.facts['actual_travel_hit']and p.math.damage_factor==1.1 for p,q in seen))
    self.assertTrue(all(w.state['mobs'][actor]['hp'][0]<100000 for actor in actors))
   else:self.assertFalse(seen);self.assertTrue(all(w.state['mobs'][actor]['hp']==(100000,100000)for actor in actors))

if __name__=='__main__':unittest.main()
