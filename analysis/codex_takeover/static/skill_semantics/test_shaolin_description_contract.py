"""少林门派原文：实际输入、伤害报价、范围与失败Store回滚。"""
import copy,json,math,unittest
from dataclasses import replace
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fx
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
import native_shaolin_mechanics as s
import native_career_phase_bridge as phase
from static.skill_semantics import test_career_area_owner as public
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request,op
from native_career_enhancements import enhance_profile
from native_dungeon_damage import TYPE_WIRES


class ShaolinDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fx.fixture.RuntimeTests.setUpClass();cls.profiles=fx.load_profiles(130)
 def ready(self,group=None,angry=False):
  p=copy.deepcopy(self.profiles[6]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[group]if group else[];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  f=fx.RouteCase(enhance_profile(p));self.addCleanup(f.close);e=f.skills.entry_skills
  if angry:audit.route(f,s.STANCE,7400);audit.pump(f,2)
  return f,f.r,e
 def test_wusheng_wuqu_actual_cd_reduces5seconds_once_and_failed_store_preserves_retry(self):
  durations=[]
  for group,seconds in((None,60),(11013013,55)):
   with self.subTest(group=group):
    f,r,e=self.ready(group);now=f.clock();row=e.row(s.WUSHENG)
    self.assertEqual(row['cdLength'],seconds*1000)
    if group:
     raw=next(a for a in e.profile['resources']['rows']if a['id']==s.WUSHENG)
     self.assertEqual(raw['cdLength'],55000)
     self.assertEqual(row['effective_knack_gcd'],raw['effective_knack_gcd'])
     self.assertEqual({a['row_id']for a in row['effective_knack_gcd'].values()},{11013014})
     self.assertTrue(any(a.get('row_id')==11013013 and a.get('field')==64
      for a in row['_knack_semantics']['applied']))
     before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
     with patch.object(r.store,'_commit',side_effect=OSError('无生武曲调息存档失败'))as save:
      audit.route(f,s.WUSHENG,7494)
     self.assertEqual(save.call_count,1)
     self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),before)
     self.assertEqual(r.store.path.read_bytes(),saved)
    with patch.object(r.store,'_commit',wraps=r.store._commit)as save:
     audit.route(f,s.WUSHENG,7494)
    self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(save.call_count,1)
    deadline=r.cooldowns[s.WUSHENG];durations.append(deadline-now)
    self.assertAlmostEqual(deadline-now,seconds)
    before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
    with patch.object(r.store,'_commit',wraps=r.store._commit)as save:
     audit.route(f,s.WUSHENG,7494)
    self.assertEqual(save.call_count,0);self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),before)
    self.assertEqual(r.store.path.read_bytes(),saved);self.assertEqual(r.cooldowns[s.WUSHENG],deadline)
  self.assertAlmostEqual(durations[0]-durations[1],5)
 def test_wusheng_actual_attack_lease_applied_once_and_expires(self):
  for group,factor,damage in((None,1,1),(11013011,1.1,1),(11013012,1,1.3)):
   with self.subTest(group=group):
    f,r,e=self.ready(group);base=r._player(f.f.terrain.point).stats.external_attack
    audit.route(f,s.WUSHENG,7401);audit.pump(f,2)
    self.assertEqual(r._player(f.f.terrain.point).stats.external_attack,tuple(v*1.2 for v in base))
    rows=[];original=phase.quote_player
    def capture(p,*args,**kw):
     result=original(p,*args,**kw);rows.append((p,args[2],result));return result
    with patch.object(phase,'quote_player',side_effect=capture):
     audit.route(f,s.KING,7402);audit.pump(f,4)
    self.assertTrue(rows);self.assertEqual(rows[0][0].math.external_attack_factor,factor)
    self.assertAlmostEqual(rows[0][0].math.damage_factor,damage)
    self.assertEqual(rows[0][1].stats.external_attack,tuple(v*1.2 for v in base))
    f.clock.now=110;self.assertEqual(r._player(f.f.terrain.point).stats.external_attack,base)
 def test_current_longzhu_ash_normal1200_wuqu1400_near_children200(self):
  for group,reach in((None,1200),(11008012,1400)):
   f,r,e=self.ready(group,angry=True);audit.route(f,s.ASH,7403)
   self.assertTrue(e.last_result['accepted'],e.last_result);st=e.pending['plan']['stages']
   self.assertEqual([a['row']['selection']['distanceMax']for a in st[:2]],[reach,reach])
   self.assertEqual([a['skill']for a in st],[11008000,11008001])
   audit.pump(f,3);f.clock.advance(.81);audit.route(f,s.ASH,7404)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertEqual([a['row']['selection']['distanceMax']for a in e.pending['plan']['stages']],[200])
 def test_jingang_actual1900_hit_local_numeric_and_outside_rejected(self):
  for distance in(1900,1901):
   f,r,e=self.ready(angry=True);origin=f.f.terrain.point
   r.boss['physical']=(origin[0]-distance,*origin[1:]);hp=r.boss['hp']
   audit.route(f,s.DASH,7404)
   if distance==1901:
    self.assertFalse(e.last_result['accepted']);self.assertEqual(r.boss['hp'],hp)
   else:
    self.assertTrue(e.last_result['accepted'],e.last_result)
    row=e.pending['plan']['stages'][0]['row']
    self.assertEqual(row['words'][24:29],e.row(s.BODHI)['words'][24:29])
    self.assertEqual(row['_local_career_damage_source']['skill'],s.BODHI)
    audit.pump(f,3);self.assertLess(r.boss['hp'][0],hp[0])
 def test_luohan_second_original_leaf_charged_break_damage_and_single_cooldown(self):
  f,r,e=self.ready();audit.route(f,s.LUOHAN,7405);audit.pump(f,2)
  cd=r.cooldowns[s.LUOHAN];hp=r.boss['hp'];dp=r.boss['dingli']
  audit.route(f,s.LUOHAN,7406);self.assertTrue(e.last_result['accepted'],e.last_result)
  st=e.pending['plan']['stages'];self.assertEqual(len(st),1);self.assertEqual(st[0]['skill'],11009201)
  self.assertEqual(st[0]['delay'],600);self.assertEqual(st[0]['hold'],.6)
  self.assertEqual(st[0]['career_minimum_gap'],0);self.assertEqual(st[0]['open_routine'],3)
  receipt=f'{s.LUOHAN}:7406:{e.generation}'
  self.assertEqual(st[0]['row']['_current_shaolin_source']['followup_receipt'],receipt)
  self.assertEqual(st[0]['row']['words'][27],e.row(11006201)['words'][27])
  r.accepted(f.skills.poll_replies());self.assertEqual(r.boss['hp'],hp)
  audit.pump(f,.8);self.assertIsNone(e.pending)
  self.assertLess(r.boss['hp'][0],hp[0]);self.assertLess(r.boss['dingli'][0],dp[0])
  self.assertEqual(r.cooldowns[s.LUOHAN],cd)
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockdown')
 def test_bodhi_real_enhanced_basic_has_shorter_hold_same_single_damage(self):
  holds=[];quotes=[]
  for enhanced in(False,True):
   f,r,e=self.ready()
   if enhanced:audit.route(f,s.BODHI,7407);audit.pump(f,2)
   f.effect.powers[9]=(20,100);r.rng.seed(1)
   audit.route(f,s.BASIC,7408);self.assertTrue(e.last_result['accepted'],e.last_result)
   stages=e.pending['plan']['stages'];self.assertEqual(len(stages),1);holds.append(stages[0]['hold'])
   seen=[];original=phase.quote_player;hp=r.boss['hp'][0]
   def capture(p,*args,**kw):
    result=original(p,*args,**kw);seen.append((p.math.damage_factor,result));return result
   with patch.object(phase,'quote_player',side_effect=capture):audit.pump(f,2)
   self.assertEqual(len(seen),1);self.assertGreater(seen[0][1]['damage'],0)
   self.assertEqual(hp-r.boss['hp'][0],seen[0][1]['damage']);quotes.append(seen[0])
  self.assertAlmostEqual(holds[1],holds[0]/1.2)
  self.assertAlmostEqual(quotes[1][0],quotes[0][0]*1.2)
  self.assertGreater(quotes[1][1]['damage'],quotes[0][1]['damage'])
  self.assertEqual(quotes[1][1]['hits'][0]['rolls'],quotes[0][1]['hits'][0]['rolls'])
 def test_bodhi_actual_entry_followup_window_closes_at_five_seconds(self):
  for offset,accepted in((.001,True),(0,False)):
   with self.subTest(seconds_before_deadline=offset,accepted=accepted):
    f,r,e=self.ready();audit.route(f,s.BODHI,7427);self.assertTrue(e.last_result['accepted'],e.last_result)
    audit.pump(f,1)
    window=e.state['career_semantics']['6']['statuses']['bodhi_window']
    f.clock.now=window['until']-offset
    before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
    audit.route(f,s.BODHI,7428)
    self.assertEqual(r.casts.get((s.BODHI,7428),{}).get('accepted',False),accepted)
    if accepted:
     self.assertEqual(e.pending['plan']['stages'][0]['skill'],11003101)
     self.assertEqual(e.state['career_semantics']['6']['statuses']['bodhi_window_second']['cast_receipt'],
      f'{s.BODHI}:7428:{e.generation}')
    else:
     self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),before)
     self.assertEqual(r.store.path.read_bytes(),saved)
    f.close()
 def test_bodhi_second_actual20percent_execute_doubles_quote_and_forces_critical(self):
  rows=[]
  for percent in(21,20,19):
   f,r,e=self.ready();audit.route(f,s.BODHI,7492);audit.pump(f,1)
   maximum=r.boss['hp'][1];r.boss['hp']=(maximum*percent//100,maximum)
   draft=copy.deepcopy(r.store.state)
   draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
   r.store._commit(draft);r.rng.seed(1);seen=[];original=phase.quote_player;hp=r.boss['hp'][0]
   def capture(p,*args,**kw):
    result=original(p,*args,**kw);seen.append((p.math.damage_factor,result));return result
   with patch.object(phase,'quote_player',side_effect=capture):
    audit.route(f,s.BODHI,7493);audit.pump(f,1)
   self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(seen),1)
   self.assertGreater(seen[0][1]['damage'],0);self.assertEqual(hp-r.boss['hp'][0],seen[0][1]['damage'])
   rows.append(seen[0])
  self.assertTrue(all(not h['critical']for h in rows[0][1]['hits']))
  self.assertFalse(rows[0][1]['career_drinking']['base_threshold_selected'])
  self.assertFalse(rows[0][1]['career_drinking']['current_force_critical'])
  for factor,quote in rows[1:]:
   self.assertEqual(factor,rows[0][0]) # 饮血所有者翻倍原系数；职业修饰不能再乘一次。
   self.assertEqual(len(quote['hits']),len(rows[0][1]['hits']))
   for normal,execute in zip(rows[0][1]['hits'],quote['hits']):
    self.assertAlmostEqual(execute['raw_damage'],normal['raw_damage']*2)
    for field in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor'):
     self.assertAlmostEqual(execute['original_fields'][field],normal['original_fields'][field]*2)
   self.assertTrue(quote['hits']);self.assertTrue(all(h['critical']for h in quote['hits']))
   self.assertTrue(all(h['crit_chance']==1 for h in quote['hits']))
   self.assertEqual(quote['hits'][0]['rolls'],rows[0][1]['hits'][0]['rolls'])
   self.assertTrue(quote['career_drinking']['base_threshold_selected'])
   self.assertTrue(quote['career_drinking']['base_and_god_not_summed'])
   self.assertGreater(quote['damage'],rows[0][1]['damage'])
 def test_hear_control_and10zen_without_unmentioned_hp_damage(self):
  from native_career_target_runtime import tick as tick_motion
  f,r,e=self.ready();f.effect.powers[9]=(20,100);hp=r.boss['hp'];origin=f.f.terrain.point
  before=r.boss['physical'];before_distance=math.dist(origin[:2],before[:2])
  audit.route(f,s.HEAR,7409,target=0);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(30,100));audit.pump(f,3)
  self.assertTrue(any(event=='career_target_motion_committed' and data['handled'] for event,data in f.events))
  f.clock.advance(2);tick_motion(r,e)
  self.assertEqual(r.boss['hp'],hp)
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockback')
  self.assertAlmostEqual(math.dist(origin[:2],r.boss['physical'][:2])-before_distance,s.POLICY_VALUES['knockback_cm'],delta=1)
 def test_initial_stance_gate_uses_live_native_buff_when_namespace_is_empty(self):
  f,r,e=self.ready(angry=True)
  self.assertGreater(e.state['buffs'][str(e.actor)]['110100']['until'],f.clock())
  e.state['career_semantics'].pop('6')
  audit.route(f,s.ASH,7422)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'nu')
  hp=r.boss['hp'];audit.route(f,s.BASIC,7423)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual(r.boss['hp'],hp)
 def test_hear_refused_ground_retains_control_and_does_not_move(self):
  import native_career_target_motion_bridge as motion
  f,r,e=self.ready();f.effect.powers[9]=(20,100)
  before=r.boss['physical'];hp=r.boss['hp']
  audit.route(f,s.HEAR,7419,target=0);self.assertTrue(e.last_result['accepted'],e.last_result)
  r.accepted(f.skills.poll_replies())
  pending=next(iter(getattr(e,motion.ATTR)[id(r)].rows.values()))['pending']
  request,=pending.job.requests
  f.f.terrain.results[request.ticket]=dict(scene=pending.job.authority.scope[2],
   points=[dict(**q,ok=False)for q in request.points])
  audit.pump(f,3)
  self.assertEqual((r.boss['physical'],r.boss['hp'],f.effect.powers[9][0]),(before,hp,30))
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockback')
  self.assertTrue(any(event=='career_target_motion_unexecuted' for event,_ in f.events))
 def test_hear_does_not_control_outside_radius_or_through_super_armor(self):
  for delta,armor in ((401,False),(399,True)):
   with self.subTest(delta=delta,armor=armor):
    f,r,e=self.ready();x,y,z,layer=f.f.terrain.point
    before=(x+delta,y,z,layer);r.boss.update(physical=before,super_armor=armor)
    audit.route(f,s.HEAR,7421,target=0);self.assertTrue(e.last_result['accepted'],e.last_result)
    audit.pump(f,3)
    self.assertEqual(r.boss['physical'],before)
    self.assertNotIn(str(r.boss['actor']),e.state.get('status',{}).get('career_controls',{}))
 def test_custom0_waits_for_actual_store_commit_and_retries_once(self):
  f,r,e=self.ready();f.effect.powers[9]=(20,100)
  before_state=copy.deepcopy(e.state);before_store=copy.deepcopy(f.store.state);saved=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('少林禅意存档失败')):
   audit.route(f,s.HEAR,7418)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(f.effect.powers[9],(20,100))
  self.assertEqual(e.state,before_state);self.assertEqual(f.store.state,before_store)
  self.assertEqual(f.store.path.read_bytes(),saved);self.assertNotIn(9,f.store.state.powers)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:
   audit.route(f,s.HEAR,7418)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.effect.powers[9],(30,100));self.assertNotIn(9,f.store.state.powers)
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'nu')
  committed_state=copy.deepcopy(e.state)
  self.assertNotIn('9',json.loads(f.store.path.read_bytes())['powers'])
  audit.route(f,s.HEAR,7418)
  self.assertEqual(f.effect.powers[9],(30,100));self.assertEqual(e.state,committed_state)
 def test_failed_second_cast_preserves_window_cost_and_store_then_retries(self):
  f,r,e=self.ready();audit.route(f,s.LUOHAN,7410);audit.pump(f,2)
  before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.boss));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('少林二段临时存档失败')):audit.route(f,s.LUOHAN,7411)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.boss),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  audit.route(f,s.LUOHAN,7411);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.pending['plan']['stages'][0]['skill'],11009201)
 def test_bodhi_qisha_one_npc_double_hit_and_wuqu_second_launches(self):
  for group in(11003013,11003012):
   f,r,e=self.ready(group);quotes=[];original=phase.quote_player
   def capture(p,*args,**kw):
    result=original(p,*args,**kw);quotes.append((p.math.damage_factor,result['damage']));return result
   with patch.object(phase,'quote_player',side_effect=capture):
    audit.route(f,s.BODHI,7412);audit.pump(f,1)
    first=r.boss['hp'][0];cd=r.cooldowns[s.BODHI];zen=f.effect.powers[9]
    audit.route(f,s.BODHI,7413);audit.pump(f,1)
   self.assertEqual(r.cooldowns[s.BODHI],cd);self.assertEqual(f.effect.powers[9],zen)
   if group==11003012:
    self.assertLess(r.boss['hp'][0],first)
    self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'launch')
   else:
    self.assertNotIn('bodhi_window',e.state['career_semantics']['6']['statuses'])
    self.assertEqual([factor for factor,damage in quotes],[2.])
    self.assertGreater(quotes[0][1],0);self.assertEqual(r.boss['hp'][0],first)
 def test_bodhi_wuqu_first_actual_entry_launches_target(self):
  f,r,e=self.ready(11003012);hp=r.boss['hp'][0]
  audit.route(f,s.BODHI,7415);self.assertTrue(e.last_result['accepted'],e.last_result)
  audit.pump(f,1)
  self.assertLess(r.boss['hp'][0],hp)
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'launch')
 def test_mirror_and_hear_clear_actual_npc_break_and_failed_cast_keeps_source(self):
  from native_entry_runtime import _snapshot
  import native_career_self_conditions as status
  for root in(s.MIRROR,s.HEAR):
   f,r,e=self.ready();r.rng.seed(1);f.effect.powers[3]=(1,f.effect.powers[3][1])
   r._attack(f.f.terrain.point);self.assertEqual(f.effect.powers[3][0],0)
   def facts():return status.facts(e,_snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True)))
   self.assertTrue(facts()['source_dingli_broken']);before=copy.deepcopy((e.state,f.effect.powers,r.store.state))
   with patch.object(r.store,'_commit',side_effect=OSError('少林解破定存档失败')):audit.route(f,root,7414)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,r.store.state),before)
   audit.route(f,root,7414);self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertFalse(facts()['source_dingli_broken']);self.assertEqual(f.effect.powers[3][0],0)
 def test_array_pojun_reflects_actual_boss_hits_half_second_apart_for_three_seconds(self):
  f,r,e=self.ready(11001008);audit.route(f,s.ARRAY,7425)
  self.assertTrue(e.last_result['accepted'],e.last_result);start=f.clock()
  for offset,reflect,protected in((0,True,True),(.499,False,True),(.5,True,True),(3,False,False)):
   f.clock.now=start+offset;r.boss['skill_ready'].clear();r.rng.seed(1)
   boss=r.boss['hp'][0];hp=r.store.state.powers[0]
   r._attack(f.f.terrain.point)
   self.assertEqual(f.events[-1][0],'dungeon_npc_hit');self.assertTrue(f.events[-1][1]['hit'])
   self.assertEqual(r.boss['hp'][0]<boss,reflect)
   self.assertEqual(r.store.state.powers[0]==hp,protected)
 def test_mirror_real_retreat_and_incoming_immunity_expires(self):
  f,r,e=self.ready(angry=True);origin=f.f.terrain.point;audit.route(f,s.MIRROR,7415)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'ya')
  hp=r.store.state.powers[0];r.rng.seed(1);r._attack(f.f.terrain.point)
  self.assertEqual(r.store.state.powers[0],hp)
  self.assertTrue(any(k=='dungeon_npc_hit'and v['damage']==0 for k,v in f.events))
  from native_career_motion_owner import CareerMotionOwner
  paths=[];original=CareerMotionOwner.install_after_store
  def capture(owner,proposal,**kw):
   result=original(owner,proposal,**kw);paths.append(proposal.path);return result
  with patch.object(CareerMotionOwner,'install_after_store',capture):audit.pump(f,1)
  self.assertEqual(len(paths),1);self.assertAlmostEqual(abs(paths[0][-1][0]-paths[0][0][0]),s.POLICY_VALUES['mirror_retreat_cm'],delta=1)
  f.clock.now=max(f.clock()+1,max(r.boss['skill_ready'].values())+.01)
  r.rng.seed(1);r._attack(f.f.terrain.point)
  self.assertLess(r.store.state.powers[0][0],hp[0])
 def test_xp_owns_three_original_damage_phases_five_actions_and_one500_cost(self):
  f,r,e=self.ready();draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,1000)
  r.store._commit(draft);f.effect.powers[4]=(1000,1000);f.effect.powers[9]=(30,100)
  audit.route(f,s.XP,7416);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[4],(500,1000));self.assertEqual(len(e.pending['plan']['stages']),5)
  # 模拟真实轮询变慢，使末段保持超过旧固定6秒；期间不能扣怒僧禅意。
  ticks=[];original=s.evaluate
  def capture(event,profile,state,context):
   p=original(event,profile,state,context)
   if event=='tick':ticks.append((context['now'],context['xp_sequence_active'],p.handled))
   return p
  with patch.object(s,'evaluate',side_effect=capture):
   for _ in range(15):f.clock.advance(.5);r.accepted(f.skills.poll_replies())
  self.assertTrue(any(now>=106 and active for now,active,_ in ticks))
  self.assertTrue(all('stance.drain'not in handled for _,active,handled in ticks if active))
  self.assertTrue(any('stance.drain'in handled for _,active,handled in ticks if not active))
  hits=[v['resolved']for k,v in f.events if k=='dungeon_player_hit']
  self.assertEqual(hits,[11013501,11013502,11013505]);self.assertEqual(f.effect.powers[4],(500,1000))
  before=copy.deepcopy((r.boss,f.effect.powers));audit.route(f,s.XP,7416)
  self.assertEqual((r.boss,f.effect.powers),before)
 def test_xp_cancel_ends_no_drain_at_next_tick(self):
  import native_career_tick_owner as ticks
  f,r,e=self.ready();draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,1000)
  r.store._commit(draft);f.effect.powers[4]=(1000,1000);f.effect.powers[9]=(30,100)
  audit.route(f,s.XP,7417);audit.pump(f,.2);e.cancel('test_authenticated_cancel')
  before=f.effect.powers[9][0];f.clock.advance(1);ticks.poll(e)
  self.assertLess(f.effect.powers[9][0],before)
 def test_actual_angry_stance_projects5percent_defense_and_tenacity_before_npc_quote(self):
  from native_career_incoming import Controller
  f,r,e=self.ready(angry=True);seen=[];original=Controller.pre_quote_stats
  def capture(controller,combatant):
   result=original(controller,combatant);seen.append((combatant.stats,result.stats));return result
  with patch.object(Controller,'pre_quote_stats',capture):r._attack(f.f.terrain.point)
  self.assertEqual(len(seen),1);before,after=seen[0]
  self.assertAlmostEqual(after.external_defense,before.external_defense*1.05)
  self.assertAlmostEqual(after.tenacity,before.tenacity*1.05)
 def test_bodhi_second_actual_drinking_and_registered_elite_kill_heals30_and_resets(self):
  f,r,e=self.ready();audit.route(f,s.BODHI,7418);audit.pump(f,1)
  # 隔离注册敌人使用精英类型；HP损失、终结和奖励仍走原真实所有者。
  r.boss['row']=copy.deepcopy(r.boss['row'])
  r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'
  r.boss['hp']=(1,r.boss['hp'][1]);draft=copy.deepcopy(r.store.state)
  draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
  maximum=draft.powers[0][1];draft.powers[0]=(maximum//2,maximum)
  r.store._commit(draft);f.effect.powers[0]=draft.powers[0];seen=[];original=phase.quote_player
  def capture(*a,**kw):
   result=original(*a,**kw);seen.append(result);return result
  with patch.object(phase,'quote_player',side_effect=capture):audit.route(f,s.BODHI,7419);audit.pump(f,1)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(r.boss['hp'][0],0)
  self.assertEqual(r.store.state.powers[0],(maximum//2+maximum*30//100,maximum))
  self.assertLessEqual(r.cooldowns[s.BODHI],f.clock())
  self.assertTrue(seen);self.assertTrue(all(h['critical']for h in seen[0]['hits']))
 def test_private_basic_cd_once_and_failed_hit_store_retries_without_reward_duplication(self):
  f,r,e=self.ready();audit.route(f,s.BODHI,7420);audit.pump(f,1);cd=r.cooldowns[s.BODHI]
  audit.route(f,s.BASIC,7421);before=copy.deepcopy((e.state,r.boss,f.effect.powers,r.cooldowns))
  disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('三昧命中存档失败')):r.accepted(f.skills.poll_replies())
  self.assertEqual((e.state,r.boss,f.effect.powers,r.cooldowns),before);self.assertEqual(r.store.path.read_bytes(),disk)
  audit.pump(f,2);self.assertAlmostEqual(r.cooldowns[s.BODHI],cd-2)
 def test_basic_landed_npc_hit_reduces_bodhi_cooldown_when_hp_damage_is_clipped(self):
  f,r,e=self.ready();audit.route(f,s.BODHI,7495);audit.pump(f,1);cd=r.cooldowns[s.BODHI]
  before=r.boss['hp'];quotes=[];original=phase.quote_player
  def quote_at_hp_floor(p,owner,skill,caster,target,**kwargs):
   result=original(p,owner,skill,caster,replace(target,hp_floor=target.hp),**kwargs)
   if p.issued['root']==s.BASIC:quotes.append(result)
   return result
  r.rng.seed(1)
  with patch.object(phase,'quote_player',side_effect=quote_at_hp_floor):
   audit.route(f,s.BASIC,7496);audit.pump(f,1)
  self.assertTrue(quotes);self.assertEqual(r.boss['hp'],before)
  self.assertTrue(all(q['damage']==0 and any(hit['hit']for hit in q['hits'])for q in quotes))
  self.assertAlmostEqual(r.cooldowns[s.BODHI],cd-2)

class ShaolinAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):public.ActualOwnerTests.setUpClass()
 def ready(self,group=None,angry=False):
  helper=public.ActualOwnerTests();self.addCleanup(helper.doCleanups);f,w,e=helper.world(6)
  p=copy.deepcopy(helper.profiles[6]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[group]if group else[];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
  p=enhance_profile(p);f.c.profile=p;f.skills.update_profile(p)
  w.scene=f.c.npcs.scene='d'*32;w.state['scene']=w.scene
  for node in w.state['mobs'].values():node['scene']=w.scene
  a,b=helper.mobs(w);helper.place(w,a,f.f.terrain.pos,200,0);helper.place(w,b,f.f.terrain.pos,200,100)
  draft=copy.deepcopy(w.store.state)
  for index in(0,1):draft.powers[index]=(p['powers'][index],p['powers'][index]);f.effect.powers[index]=draft.powers[index]
  w.store._commit(draft);f.effect.powers[9]=(50,100)
  if angry:f.route(s.STANCE,7460);f.drain(1)
  return helper,f,w,e,a,b
 def test_jingang_actual_target_circle_and_forms_use_real_target_count(self):
  for group,single in((11002011,False),(11002013,False),(11002012,True)):
   with self.subTest(group=group):
    h,f,w,e,a,b=self.ready(group,angry=True)
    deadline=e.clock()+60;w.cooldowns[s.ASH]=deadline
    if single:h.place(w,b,f.f.terrain.pos,200,401)
    before={k:v['hp'][0]for k,v in w.state['mobs'].items()};seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((p,q));return q
    with patch.object(phase,'quote_player',side_effect=capture):f.route(s.DASH,7461);f.drain(2)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual({q['target']for p,q in seen},{a}if single else{a,b})
    self.assertTrue(all(p.math.damage_factor==1 and q['damage']>0 for p,q in seen))
    self.assertEqual(deadline-w.cooldowns[s.ASH],11 if group==11002011 else 0)
    controls=e.state.get('status',{}).get('career_controls',{})
    self.assertEqual({k for k,v in controls.items()if v['control']=='launch'},
                     {str(a),str(b)} if group==11002013 else set())
    self.assertEqual({k for k,hp in before.items()if w.state['mobs'][k]['hp'][0]<hp},{a}if single else{a,b})
 def test_bodhi_pojun_only_first_input_has_actual_multiple_targets(self):
  h,f,w,e,a,b=self.ready(11003011);before={k:v['hp'][0]for k,v in w.state['mobs'].items()}
  f.route(s.BODHI,7462);f.drain(1);self.assertLess(w.state['mobs'][a]['hp'][0],before[a])
  adjacent=w.state['mobs'][b]['hp'][0];self.assertLess(adjacent,before[b]);cd=w.cooldowns[s.BODHI]
  primary=w.state['mobs'][a]['hp'][0]
  f.route(s.BODHI,7463);f.drain(1);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertLess(w.state['mobs'][a]['hp'][0],primary)
  self.assertEqual(w.state['mobs'][b]['hp'][0],adjacent);self.assertEqual(w.cooldowns[s.BODHI],cd)
 def test_luohan_second_front_multi_count_pojun_and_knockdown(self):
  h,f,w,e,a,b=self.ready(11009023);f.route(s.LUOHAN,7464);f.drain(1)
  h.place(w,a,f.f.terrain.pos,200,0);h.place(w,b,f.f.terrain.pos,200,100)
  seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   q=original(p,*args,**kw);seen.append((p,q));return q
  with patch.object(phase,'quote_player',side_effect=capture):f.route(s.LUOHAN,7465);f.drain(2)
  self.assertEqual({q['target']for p,q in seen},{a,b})
  self.assertTrue(all(p.math.damage_factor==1.1 for p,q in seen))
  self.assertTrue(all(e.state['status']['career_controls'][str(k)]['control']=='knockdown'for k in(a,b)))
 def test_luohan_qisha_armored_npc_quadruple_one_stage_target_circle(self):
  for distance in(500,501):
   with self.subTest(distance=distance):
    h,f,w,e,a,b=self.ready(11009021,angry=True)
    h.place(w,a,f.f.terrain.pos,1400,0);h.place(w,b,f.f.terrain.pos,1400+distance,0)
    w.state['mobs'][a]['super_armor']=True
    seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((q['target'],p.math.damage_factor,q['damage']));return q
    with patch.object(phase,'quote_player',side_effect=capture):
     f.route(s.LUOHAN,7485);self.assertTrue(e.last_result['accepted'],e.last_result)
     self.assertEqual([stage['skill']for stage in e.pending['plan']['stages']],[11009101])
     f.drain(1)
     self.assertCountEqual([(t,factor)for t,factor,damage in seen],[(a,4),(b,1)]if distance==500 else[(a,4)])
     self.assertTrue(all(damage>0 for t,factor,damage in seen))
     self.assertNotIn(str(b),e.state.get('status',{}).get('career_controls',{}))
     self.assertNotIn('luohan_window',e.state['career_semantics']['6']['statuses'])
     cd=w.cooldowns[s.LUOHAN];seen.clear();f.route(s.LUOHAN,7486);f.drain(1)
     self.assertEqual(seen,[]);self.assertEqual(w.cooldowns[s.LUOHAN],cd)
 def test_basic_three_real_inputs_front_area_grants10_once_and_cd2_2_3(self):
  h,f,w,e,a,b=self.ready();f.route(s.BODHI,7466);f.drain(1);cd=w.cooldowns[s.BODHI]
  zen=f.effect.powers[9][0]
  deltas=[];original=s.evaluate
  def capture(event,profile,state,context):
   p=original(event,profile,state,context)
   if 9 in p.power_changes():deltas.append((event,p.power_changes()[9][0]-context['powers'][9][0]))
   return p
  with patch.object(s,'evaluate',side_effect=capture):
   for i,reduction in enumerate((2,4,7)):
    f.route(s.BASIC,7467+i);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.8)
    self.assertAlmostEqual(w.cooldowns[s.BODHI],cd-reduction)
  self.assertEqual([v for event,v in deltas if event=='hit'],[10])
  self.assertEqual(f.effect.powers[9][0],zen+10+sum(v for event,v in deltas if event=='tick'))
 def test_basic_original_entry_hits_each_front_area_target_once_per_phase(self):
  for x in(300,-300):
   with self.subTest(second_target_x=x):
    h,f,w,e,a,b=self.ready();targets=(a,b)if x>0 else(a,)
    h.place(w,a,f.f.terrain.pos,200,0);h.place(w,b,f.f.terrain.pos,x,100)
    seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((p.issued['skill'],q['target']));return q
    with patch.object(phase,'quote_player',side_effect=capture):
     for index,(flow,sid) in enumerate(zip(range(7488,7491),(11001101,11001201,11001301))):
      if index:
       previous=[row for row in e.issued.values()if row.get('root')==s.BASIC and row.get('flow')==flow-1 and row.get('kind')=='default']
       self.assertEqual(len(previous),1);self.assertTrue(previous[0].get('done'))
      before={k:w.state['mobs'][k]['hp'][0]for k in(a,b)};seen.clear()
      f.route(s.BASIC,flow);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.8)
      self.assertCountEqual(seen,[(sid,k)for k in targets])
      for k in targets:self.assertLess(w.state['mobs'][k]['hp'][0],before[k])
      if x<0:self.assertEqual(w.state['mobs'][b]['hp'][0],before[b])
 def test_king_multiple_actual_npc_hits_reduce_ash11_once(self):
  h,f,w,e,a,b=self.ready(angry=True);f.route(s.ASH,7480);f.drain(1)
  self.assertTrue(e.last_result['accepted'],e.last_result);deadline=w.cooldowns[s.ASH]
  h.place(w,a,f.f.terrain.pos,200,0);h.place(w,b,f.f.terrain.pos,200,100)
  f.route(s.KING,7481);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.pending['plan']['stages'][0]['hold'],.6);f.drain(2)
  self.assertAlmostEqual(w.cooldowns[s.ASH],deadline-11)

class ShaolinSharedKnockbackTests(LongshouPartyCase):
 career_pair=(6,6)

 def start_hear(self,flow,*,answer_heights=True):
  for owner in(self.a,self.b):
   def enable_description_runtime():
    owner.c.profile['_description_semantics_enabled']=True
    owner.c.active[0].entry_skills.update_profile(owner.c.profile)
   owner.call(enable_description_runtime)
  self.enter_pair();actor=self.a.dungeon_state()['boss']['actor']
  x,y,_,layer=self.a.dungeon_state()['boss']['physical']
  self.record(self.b,self.b.at(round(x),round(y-200),layer));self.flush(2)
  self.b.answer_heights=answer_heights
  raw=skill_request(s.HEAR,flow,actor,actor=self.b.role['actor_id'])
  self.record(self.b,self.b.dispatch(raw))
  result={}
  for _ in range(40):
   self.now+=.1
   for owner in(self.a,self.b):owner.call(owner.sample)
   for owner in(self.a,self.b):self.record(owner,owner.pump())
   result=self.b.call(lambda:copy.deepcopy(self.b.e.last_result))
   if result.get('accepted')or result and not result.get('pending_ground'):break
  self.assertTrue(result.get('accepted'),(result,self.b.events[-20:]))
  for _ in range(40):
   self.now+=.1
   for owner in(self.a,self.b):owner.call(owner.sample)
   self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
   job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
   if not answer_heights and any(v['type']=='npc_height_query'and
      v['payload']['points'][0]['key'].startswith('career-npc:')for v in self.b.terrain_messages):
    return actor,raw,job
   if job is not None and job['status']=='prepared':return actor,raw,job
   self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
  self.fail('少林共享NPC没有抵达受方提交阶段')

 def move_packets(self,actor):
  return [p for p in self.sent[self.a.role['actor_id']]if op(p)==7
   and int.from_bytes(p[12:20],'big')==actor and p[30]==4]

 def test_hear_shared_npc_moves_only_after_one_target_store_and_retry(self):
  actor,raw,job=self.start_hear(7810)
  before=self.a.dungeon_state();self.assertIn('target_motion',job['payload'])
  # The shared target owner is the only writer of NPC position and must
  # commit before broadcasting the sealed movement.
  self.assertFalse(self.move_packets(actor))
  with patch.object(self.a.store,'_commit',side_effect=OSError('少林共享击退目标写盘失败'))as save:
   self.record(self.a,self.a.pump())
   self.assertEqual(save.call_count,1)
  self.assertEqual(self.a.dungeon_state()['file'],before['file'])
  self.assertEqual(self.a.dungeon_state()['boss']['physical'],before['boss']['physical'])
  self.assertFalse(self.move_packets(actor))
  self.flush(4)
  after=self.a.dungeon_state();self.assertEqual(after['boss']['hp'],before['boss']['hp'])
  self.assertIsNotNone(after['boss'].get('step'))
  self.assertEqual(len(self.move_packets(actor)),1)
  records=[v for k,v in self.a.events if k=='career_target_motion_committed'and v['target']==actor]
  self.assertEqual([v['handled']for v in records],[['control_area']])
  self.assertTrue(any(v.startswith(f'shared:phase:{s.HEAR}:7810:')
   for v in after['context']['casts']))
  self.record(self.b,self.b.dispatch(raw));self.flush(3)
  self.assertEqual(len(self.move_packets(actor)),1)
  from native_dungeon_units import position
  start=after['boss']['physical'];self.advance(.5)
  current=self.a.call(lambda:position(self.a.c.dungeon.boss,self.now)[0])
  self.assertGreater(current[1],start[1])

 def test_hear_shared_ground_rejection_commits_control_without_fake_motion(self):
  actor,raw,job=self.start_hear(7811,answer_heights=False)
  query=next(v['payload']for v in self.b.terrain_messages if v['type']=='npc_height_query'
   and v['payload']['points'][0]['key'].startswith('career-npc:'))
  rejected=dict(kind='npc_height_result',request_id=query['request_id'],scene=query['scene'],
   actor=query['actor'],map_id=query['map_id'],
   points=[dict(point,ok=False)for point in query['points']])
  self.assertTrue(self.b.call(lambda:self.b.terrain.receive(rejected)))
  before_hp=tuple(self.a.dungeon_state()['boss']['hp'])
  for _ in range(20):
   self.now+=.1
   for owner in(self.a,self.b):owner.call(owner.sample)
   self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
   self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
   state=self.a.dungeon_state()
   if state['context']['casts']:break
  self.assertTrue(any(k=='career_target_motion_unexecuted'for k,_ in self.b.events))
  after=self.a.dungeon_state()
  self.assertEqual(after['boss']['hp'],before_hp)
  self.assertGreater(after['boss'].get('career_control_until',0),self.now)
  self.assertFalse(self.move_packets(actor))
  self.assertTrue(any(v.startswith(f'shared:phase:{s.HEAR}:7811:')for v in after['context']['casts']))

if __name__=='__main__':unittest.main(verbosity=2)
