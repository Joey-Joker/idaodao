"""移花原文的真实入口、实际NPC和临时Store回归。"""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import pump

class YihuaDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,forms=(),normal=False):
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  from native_solo_team import SoloTeam
  p=copy.deepcopy(self.profiles[9]);p.update(_description_semantics_enabled=True,_knack_deco_groups=list(forms),deco_ids=expand_groups(forms))
  f=fixture.RouteCase(enhance_profile(p));self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.skills.movement.sampled=True
  f.r.boss.update(super_armor=False,control_immune=False)
  if normal:f.r.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_NORMAL'))
  f.c.session_nonce='yihua-description';f.c.team=SoloTeam(dict(actor_id=e.actor),f.c.session_nonce,lambda:{},f.emit,clock=f.clock)
  return f,e
 def cast(self,f,e,root,flow=6000,target=None):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,f.r.boss['actor']if target is None else target,actor=e.actor,direction=0)
  pre=f.r.preflight(0x172,raw);out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);return out
 def full_pump(self,f,seconds):
  for _ in range(int(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
   f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
 def issued_phase_packets(self,f,e,skill):
  captured=[];accepted=f.r.accepted
  def hold(packets,request=None):
   if any((e.authorize(packet)or{}).get('skill')==skill and(e.authorize(packet)or{}).get('kind')=='default'for packet in packets):
    if not captured:captured.append(list(packets))
    return []
   return accepted(packets,request)
  with patch.object(f.r,'accepted',side_effect=hold):pump(f,1)
  if captured:return captured[0]
  self.fail('移花指定真实Entry阶段未被发出：'+str(skill))
 def test_actual_huasha_cast_gains_yuling_ten_in_the_entry_transaction(self):
  f,e=self.ready();maximum=f.effect.powers[9][1];f.effect.powers[9]=(20,maximum)
  self.cast(f,e,20002001);self.assertEqual(f.effect.powers[9],(30,maximum))
  self.full_pump(f,1);self.assertEqual(f.effect.powers[9],(30,maximum))
 def prepare_huasha_finisher(self,f,*,elite,hp,maximum):
  self_maximum=f.store.state.powers[0][1];self_hp=self_maximum//2
  player=copy.deepcopy(f.store.state);player.powers[0]=(self_hp,self_maximum);f.store._commit(player);f.effect.powers[0]=(self_hp,self_maximum)
  f.r.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_ELITE'if elite else'ET_NORMAL'))
  f.r.boss['hp']=(hp,maximum)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,maximum];f.store._commit(draft)
  return f.r._cd_key(20002001)
 def test_actual_full_health_elite_huasha_finisher_resets_without_low_health_drinking(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready();cooldown=self.prepare_huasha_finisher(f,elite=True,hp=100,maximum=100)
  seen=[];original=bridge.quote_player
  def capture(p,*args,**kw):
   result=original(p,*args,**kw);seen.append(result['career_drinking']);return result
  with patch.object(bridge,'quote_player',capture):self.cast(f,e,20002001);self.full_pump(f,.5)
  hit,=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20002001]
  self.assertEqual(hit['hp'],(0,100));self.assertTrue(seen);self.assertTrue(all(not v['current_force_critical']for v in seen))
  expected=(f.effect.powers[0][1]//2+f.effect.powers[0][1]*30//100,f.effect.powers[0][1])
  self.assertEqual(f.effect.powers[0],expected);self.assertEqual(f.store.state.powers[0],expected)
  self.assertLessEqual(f.r.cooldowns[cooldown],f.clock())
 def test_actual_huasha_nonelite_kill_and_nonlethal_elite_do_not_reset(self):
  for elite,hp,maximum in((False,100,100),(True,700000,700000)):
   with self.subTest(elite=elite,hp=hp):
    f,e=self.ready();cooldown=self.prepare_huasha_finisher(f,elite=elite,hp=hp,maximum=maximum)
    self.cast(f,e,20002001);self.full_pump(f,.5)
    hit,=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20002001]
    self.assertGreater(hit['damage'],0);self.assertEqual(hit['hp'][0]==0,not elite);self.assertGreater(f.r.cooldowns[cooldown],f.clock())
    self.assertEqual(f.effect.powers[0][0],f.effect.powers[0][1]//2)
    self.doCleanups()
 def test_actual_huasha_elite_finisher_store_retry_and_replay_refresh_once(self):
  f,e=self.ready();cooldown=self.prepare_huasha_finisher(f,elite=True,hp=100,maximum=100)
  self.cast(f,e,20002001);raw=None
  for _ in range(80):
   values=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('skill')==20002001 and(e.authorize(p)or{}).get('kind')=='default'for p in values):raw=values;break
   f.r.accepted(values);f.clock.advance(.05)
  self.assertIsNotNone(raw);before=copy.deepcopy((f.r.boss,f.r.rng.getstate(),f.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Yihua elite finisher Store failure')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((f.r.boss,f.r.rng.getstate(),f.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(f.r.boss['hp'],(0,100));self.assertLessEqual(f.r.cooldowns[cooldown],f.clock())
  maximum=before[-1][0][1];self.assertEqual(f.effect.powers[0],(maximum//2+maximum*30//100,maximum));self.assertEqual(f.store.state.powers[0],f.effect.powers[0])
  after=copy.deepcopy((f.r.boss,f.r.rng.getstate(),f.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers));f.r.accepted(retry)
  self.assertEqual((f.r.boss,f.r.rng.getstate(),f.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers),after)
 def test_actual_xp_uses_declared_three_damage_children_and_costs500_once(self):
  f,e=self.ready();f.effect.powers[4]=(1000,1000);draft=copy.deepcopy(f.store.state);draft.powers[4]=(1000,1000);f.store._commit(draft)
  self.cast(f,e,20014001);pump(f,8)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),3);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(f.effect.powers[4][0],500)
 def test_actual_shuyu_positive_single_double_and30_once(self):
  f,e=self.ready();f.effect.powers[9]=(0,100);import native_career_phase_bridge as bridge
  real=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return real(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):self.cast(f,e,20007001);pump(f,2)
  self.assertLess(f.r.boss['hp'][0],700000);self.assertEqual(f.effect.powers[9][0],30);self.assertEqual(seen[0]['damage_multiplier'],2.)
 def test_actual_shuyu_zero_damage_confirmed_hit_still_gains_yuling_once(self):
  from dataclasses import replace
  import native_career_phase_bridge as bridge
  f,e=self.ready();f.effect.powers[9]=(0,100);original=bridge.quote_player;plans=[]
  def zero_damage(p,owner,skill,caster,target,**kwargs):
   result=original(p,owner,skill,caster,replace(target,hp_damage_multiplier=0.),**kwargs);plans.append(result);return result
  with patch.object(bridge,'quote_player',side_effect=zero_damage):self.cast(f,e,20007001);pump(f,2)
  self.assertTrue(plans);self.assertTrue(all(any(hit['hit']for hit in plan['hits'])and plan['damage']==0 for plan in plans))
  self.assertEqual(f.effect.powers[9][0],30)
 def test_actual_shuyu_qisha_boosts_registered_boss_only(self):
  import native_career_phase_bridge as bridge
  for normal,expected in((False,2.5),(True,2.)):
   with self.subTest(normal=normal):
    f,e=self.ready((20007020,),normal=normal);seen=[];original=bridge.quote_player
    def capture(p,*args,**kwargs):
     seen.append((p.facts['target_is_boss'],p.math.damage_factor))
     return original(p,*args,**kwargs)
    with patch.object(bridge,'quote_player',side_effect=capture):
     self.cast(f,e,20007001);pump(f,2)
    self.assertTrue(seen)
    self.assertTrue(all((is_boss is(not normal))and factor==expected for is_boss,factor in seen),seen)
    hit,=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20007001]
    self.assertGreater(hit['damage'],0)
 def test_shuyu_pojun_excludes_misses_and_caps_extra_damage(self):
  from dataclasses import replace
  from static.skill_semantics.test_tianxiang_mark_cooldown import FixedRolls
  import native_career_phase_bridge as bridge,native_career_primary_batch as batch
  original_quote=bridge.quote_player;original_batch=batch.quote
  for candidates,expected in((3,1.1),(8,1.5)):
   with self.subTest(candidates=candidates):
    f,e=self.ready((20007030,));x,y,z,layer=f.f.terrain.point;boss=f.r.boss['actor'];miss=boss+candidates-1
    draft=copy.deepcopy(f.store.state)
    for index in range(1,candidates):
     node=copy.deepcopy(f.r.boss);actor=boss+index
     node.update(actor=actor,physical=(x+100,y+index*5,z,layer),wire=(x+100,y+index*5,10,layer))
     f.r.dungeon_units[actor]=node;draft.travel['instance']['hp'][str(actor)]=list(node['hp'])
    f.store._commit(draft);f.r.rng=FixedRolls(.5);quoted=[]
    def miss_one(p,owner,skill,caster,target,**kwargs):
     if target.actor_id==miss:target=replace(target,stats=replace(target.stats,evasion_rate=100.))
     return original_quote(p,owner,skill,caster,target,**kwargs)
    def capture(*args,**kwargs):
     result=original_batch(*args,**kwargs)
     if result is not None and result.quotes:quoted.append(result)
     return result
    with patch.object(bridge,'quote_player',side_effect=miss_one),patch.object(batch,'quote',side_effect=capture):
     self.cast(f,e,20007001);self.full_pump(f,1)
    self.assertTrue(quoted);result=quoted[-1];plans={q['target']:q['damage_plan']for q in result.quotes}
    self.assertEqual(set(plans),set(range(boss,boss+candidates)));self.assertEqual(result.actual_hit_count,candidates-1)
    self.assertEqual(result.attempts,2);self.assertAlmostEqual(result.phase.math.damage_factor,expected)
    self.assertFalse(any(hit['hit']for hit in plans[miss]['hits']));self.assertGreater(plans[boss]['damage'],0)
    self.assertEqual(f.r.boss['hp'],plans[boss]['new_hp']);self.assertEqual(f.r.dungeon_units[miss]['hp'],plans[miss]['expected_hp'])
    self.doCleanups()
 def test_actual_rumeng_qisha_has_positive_boss_damage(self):
  f,e=self.ready((20009320,));self.cast(f,e,20011001);pump(f,2)
  self.assertLess(f.r.boss['hp'][0],700000);self.assertFalse(e.controlled(f.r.boss['actor']))
 def test_actual_rumeng_wuqu_binds_nonboss_four_seconds(self):
  f,e=self.ready((20009310,),normal=True);self.cast(f,e,20011001);pump(f,1)
  row=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertEqual(row['control'],'bind');self.assertAlmostEqual(row['until']-100,4.)
 def test_actual_tiandi_second_damage_and_local_armor(self):
  f,e=self.ready((20009230,));self.cast(f,e,20009001);pump(f,1);f.clock.advance(.8)
  self.assertEqual(f.r.boss['hp'][0],700000);self.cast(f,e,20009001,6001);pump(f,.5)
  self.assertLess(f.r.boss['hp'][0],700000);self.assertTrue(e.state['career_semantics']['9']['statuses']['tiandi']['second_used'])
  statuses=e.state['career_semantics']['9']['statuses'];armor=statuses['tiandi_team_armor']
  self.assertEqual(armor['allies'],[])
  self.assertAlmostEqual(statuses['tiandi_second_armor']['until']-armor['start'],2.)
 def test_actual_taxue_has_hit_and_grounded_forward_then_manual_return(self):
  f,e=self.ready();origin=f.f.terrain.point;self.cast(f,e,20004001);self.full_pump(f,1)
  self.assertLess(f.r.boss['hp'][0],700000)
  self.assertTrue(any(k=='career_description_phase_committed'and v['motion_issued']for k,v in f.events),[v for k,v in f.events if 'reject'in k or 'exception'in k])
  f.clock.advance(.8);self.cast(f,e,20004001,6001);self.full_pump(f,1)
  self.assertNotIn('taxue',e.state['career_semantics']['9']['statuses'])
 def test_actual_taxue_return_over_thirty_meters_is_rejected_without_consuming_anchor(self):
  f,e=self.ready();self.cast(f,e,20004001);self.full_pump(f,1)
  status=copy.deepcopy(e.state['career_semantics']['9']['statuses']['taxue'])
  from static.world_mobs.test_world_mob_runtime import request
  x,y,z,layer=f.f.terrain.point
  for flow,position,reason in((6001,(x+3001,y,z,layer),'Taxue original thirty meter return limit'),
                              (6002,(x,y,z,layer+1),'Actual target fact is on another physical layer')):
   f.f.terrain.point=position
   raw=request(20004001,flow,f.r.boss['actor'],actor=e.actor,direction=0)
   pre=f.r.preflight(0x172,raw)
   if pre is not None:f.r.accepted(pre)
   else:f.r.accepted(f.skills.handle_request(0x172,raw)or[])
   self.assertFalse(e.last_result['accepted'])
   self.assertEqual(e.last_result['reason'],reason)
   self.assertEqual(e.state['career_semantics']['9']['statuses']['taxue'],status)
 def test_actual_taxue_pojun_returns_once_after7s_even_after_another_cast(self):
  f,e=self.ready((20009130,));origin=f.f.terrain.point;self.cast(f,e,20004001);self.full_pump(f,1)
  f.f.terrain.point=(origin[0]+1300,*origin[1:]);f.clock.advance(.8);self.cast(f,e,20015003,6001);self.full_pump(f,5.5)
  self.assertEqual(sum(k=='career_yihua_return_committed'for k,v in f.events),1,[v for k,v in f.events if 'exception'in k or 'reject'in k or k=='career_description_tick_deferred'])
  self.assertNotIn('taxue_auto',e.state['career_semantics']['9']['counters']);self.assertNotIn('taxue',e.state['career_semantics']['9']['statuses'])
  hp=f.r.boss['hp'];self.full_pump(f,2);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(sum(k=='career_yihua_return_committed'for k,v in f.events),1)
 def test_actual_guiqu_uses_original_motion_time_for_damage_immunity(self):
  f,e=self.ready();f.r.boss['control_immune']=True;self.cast(f,e,20006001);self.full_pump(f,.15)
  import native_career_incoming as incoming
  old=incoming.Controller.quote_damage;seen=[]
  def spy(ctl,*a,**kw):v=old(ctl,*a,**kw);seen.append(v);return v
  for when in(.3,.9,2.6):
   f.clock.now=100+when;f.r.rng.seed(1);f.r.boss.update(next_attack=0,skill_ready={},skill_index=0)
   with patch.object(incoming.Controller,'quote_damage',new=spy):f.r._attack(f.f.terrain.point)
  self.assertEqual(len(seen),3);self.assertGreater(seen[0].damage_remaining,0);self.assertEqual(seen[1].damage_remaining,0);self.assertGreater(seen[2].damage_remaining,0)
  self.assertTrue(any(a['kind']=='prevent_control'and a.get('feature')=='guiqu.guard'for a in seen[1].batch.actions))
 def test_actual_huajian_immunizes_one_attack_and_huanding2s(self):
  f,e=self.ready();self.cast(f,e,20012001);import native_career_incoming as incoming
  old=incoming.Controller.quote_damage;seen=[]
  def spy(ctl,*a,**kw):v=old(ctl,*a,**kw);seen.append(v);return v
  with patch.object(incoming.Controller,'quote_damage',new=spy):f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertEqual(seen[0].damage_remaining,0);self.assertNotIn('huajian',e.state['career_semantics']['9']['statuses'])
  row=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertEqual(row['control'],'huanding');self.assertEqual(row['until'],102)
 def test_actual_huajian_guard_expires_without_immune_damage(self):
  f,e=self.ready();self.cast(f,e,20012001);f.clock.advance(.81);import native_career_incoming as incoming
  old=incoming.Controller.quote_damage;seen=[]
  def spy(ctl,*a,**kw):v=old(ctl,*a,**kw);seen.append(v);return v
  with patch.object(incoming.Controller,'quote_damage',new=spy):f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertEqual(len(seen),1);self.assertGreater(seen[0].damage_remaining,0)
  self.assertNotIn('huajian',seen[0].batch.modifiers)
  self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
 def test_actual_huajian_store_failure_preserves_guard_and_retry_consumes_once(self):
  f,e=self.ready();self.cast(f,e,20012001);import native_career_incoming as incoming
  old=incoming.Controller.quote_damage;seen=[]
  def spy(ctl,*a,**kw):v=old(ctl,*a,**kw);seen.append(v);return v
  before=(copy.deepcopy(f.store.state),copy.deepcopy(e.state),e.serial,copy.deepcopy(f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(incoming.Controller,'quote_damage',new=spy):
   with patch.object(f.store,'_commit',side_effect=OSError('Huajian guard Store failure')) as writer:
    f.r.rng.seed(1)
    with self.assertRaisesRegex(OSError,'Huajian guard Store failure'):f.r._attack(f.f.terrain.point)
   writer.assert_called_once()
   self.assertEqual(seen[-1].damage_remaining,0)
   self.assertEqual((f.store.state,e.state,e.serial,f.effect.powers),before)
   self.assertEqual(f.store.path.read_bytes(),disk)
   self.assertIn('huajian',e.state['career_semantics']['9']['statuses'])
   f.r.boss['next_attack']=0;f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertEqual(len(seen),2);self.assertEqual(seen[-1].damage_remaining,0)
  self.assertNotIn('huajian',e.state['career_semantics']['9']['statuses'])
  row=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual((row['control'],row['until']),('huanding',102))
 def test_actual_tiandi_wuqu_paid_schedule_has_finite_armor(self):
  f,e=self.ready((20009210,));self.cast(f,e,20009001)
  leases=[s for s in e.state['status']['career_effect_leases'].values()if s['source']==20009001]
  self.assertEqual(len(leases),1);self.assertAlmostEqual(leases[0]['until'],100.8);self.assertEqual(leases[0]['modifiers']['immune_control'],1)
 def test_actual_caiyu_third_resets_shuyu_and_taxue_hit_empowers(self):
  f,e=self.ready();self.cast(f,e,20007001);pump(f,1);f.clock.advance(.8)
  self.cast(f,e,20004001,6030);self.full_pump(f,1);f.clock.advance(.8)
  import native_career_phase_bridge as bridge
  old=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return old(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):
   for i in range(3):self.cast(f,e,20005001,6031+i);pump(f,1);f.clock.advance(.8)
  self.assertTrue(all(v['damage_multiplier']==1.5 for v in seen));self.assertLessEqual(f.r.cooldowns[f.r._cd_key(20007001)],f.clock())
 def test_actual_caiyu_third_miss_does_not_reset_shuyu(self):
  f,e=self.ready();self.cast(f,e,20007001);pump(f,1);f.clock.advance(.8)
  key=f.r._cd_key(20007001)
  self.cast(f,e,20005001,6031);pump(f,1);f.clock.advance(.8)
  self.cast(f,e,20005001,6032);pump(f,1);f.clock.advance(.8)
  f.r.cooldowns[key]=f.clock()+60;cooldown=f.r.cooldowns[key]
  self.cast(f,e,20005001,6033)
  import native_career_phase_bridge as bridge
  from dataclasses import replace
  original=bridge.quote_player;quoted=[]
  def miss_third(phase,*args,**kwargs):
   owner,skill,caster,target,*rest=args
   if skill==20005301:
    quoted.append(skill);caster=replace(caster,level=1,stats=replace(caster.stats,hit_rate=0))
   return original(phase,owner,skill,caster,target,*rest,**kwargs)
  with patch.object(bridge,'quote_player',side_effect=miss_third):
   packets=self.issued_phase_packets(f,e,20005301);f.r.accepted(packets)
  entry,=[v for k,v in f.events if k=='career_entry_phase_committed'and v['root']==20005001 and v['skill']==20005301]
  self.assertIn(20005301,quoted);self.assertIsNone(entry['reason'])
  phases=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20005001]
  third,=[v for v in phases if v['resolved']==20005301]
  self.assertEqual(third['damage'],0);self.assertEqual(f.r.cooldowns[key],cooldown)
 def test_actual_caiyu_third_store_failure_retries_and_replay_resets_once(self):
  f,e=self.ready();self.cast(f,e,20007001);pump(f,1);f.clock.advance(.8)
  key=f.r._cd_key(20007001)
  for flow in(6031,6032):
   self.cast(f,e,20005001,flow);pump(f,1);f.clock.advance(.8)
  f.r.cooldowns[key]=f.clock()+60;cooldown=f.r.cooldowns[key]
  self.cast(f,e,20005001,6033);packets=self.issued_phase_packets(f,e,20005301)
  self.assertEqual(sum((e.authorize(packet)or{}).get('skill')==20005301 for packet in packets),1)
  before=copy.deepcopy((f.store.state,e.state,e.serial,f.r.cooldowns,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  self.assertGreater(before[3][key],f.clock())
  with patch.object(f.store,'_commit',side_effect=OSError('裁玉第三段重置漱玉调息 Store')):f.r.accepted(packets)
  self.assertEqual((f.store.state,e.state,e.serial,f.r.cooldowns,f.r.boss,f.r.rng.getstate(),f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(f.r.cooldowns[key],before[3][key])
  retry=self.issued_phase_packets(f,e,20005301)
  self.assertEqual(retry,packets)
  self.assertEqual(sum((e.authorize(packet)or{}).get('skill')==20005301 for packet in retry),1)
  f.r.accepted(retry);self.assertLessEqual(f.r.cooldowns[key],f.clock())
  committed=copy.deepcopy((f.store.state,e.state,e.serial,f.r.cooldowns,f.r.boss,f.r.rng.getstate(),f.effect.powers))
  committed_hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20005001]
  committed_third,=[v for v in committed_hits if v['resolved']==20005301]
  self.assertGreater(committed_third['damage'],0)
  f.r.accepted(retry)
  self.assertEqual((f.store.state,e.state,e.serial,f.r.cooldowns,f.r.boss,f.r.rng.getstate(),f.effect.powers),committed)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==20005001 and v['resolved']==20005301]),1)
 def test_taxue_pojun_automatic_store_failure_retries_without_second_damage(self):
  f,e=self.ready((20009130,));origin=f.f.terrain.point;self.cast(f,e,20004001);self.full_pump(f,1)
  f.f.terrain.point=(origin[0]+1300,*origin[1:]);f.clock.now=107.01
  import native_career_tick_owner as tick
  from native_yihua_return_owner import AwaitReturn
  with self.assertRaises(AwaitReturn):tick.prepare(e)
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in q['points']])
  proposal=tick.prepare(e);self.assertIsNotNone(proposal.yihua_return_motion)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual automatic return Store')):
   with self.assertRaises(OSError):tick.commit(proposal)
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  proposal=tick.prepare(e);tick.commit(proposal);self.assertEqual(f.r.boss,before[3]);self.assertTrue(e._career_yihua_return.done)
 def test_actual_shuyu_longzhu_proc_uses_staged_rng(self):
  f,e=self.ready();key=f.r._cd_key(20013001);f.r.cooldowns[key]=120
  import native_career_phase_bridge as bridge
  old=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return old(v,**kw)
  # 原原子命中RNG种子：最终是否触发必须与已提交的真实20%receipt一致。
  f.r.rng.seed(2);self.cast(f,e,20007001);pump(f,1)
  events=[r for r in e.state['status']['career_hit_rng'].values()if r['feature']=='shuyu.longzhu'];self.assertEqual(len(events),1)
  self.assertEqual(f.r.cooldowns[key],117.5 if events[0]['roll']<.2 else 120)
  self.assertLess(events[0]['roll'],.2)
 def test_actual_tiandi_qisha_adds_ten_percent_only_against_boss(self):
  import native_career_phase_bridge as bridge
  for normal in (False,True):
   losses=[]
   for forms in ((),(20009220,)):
    f,e=self.ready(forms,normal=normal);self.cast(f,e,20009001);pump(f,1);f.clock.advance(.8)
    f.r.rng.seed(1);hp=f.r.boss['hp'][0];original=bridge.quote_player;quotes=[]
    def observe(phase,*args,**kw):
     result=original(phase,*args,**kw)
     quotes.append((phase.math.damage_factor,phase.math.force_crit,result['hits'][0]['critical']))
     return result
    with patch.object(bridge,'quote_player',side_effect=observe):self.cast(f,e,20002001,6040);pump(f,2)
    self.assertEqual(quotes,[(1.1 if forms and not normal else 1.,False,False)])
    losses.append(hp-f.r.boss['hp'][0])
   self.assertGreater(losses[0],0)
   self.assertAlmostEqual(losses[1],losses[0]*(1 if normal else 1.1),delta=1)
 def test_actual_shuyu_longzhu_failed_store_keeps_rng_cooldown_hp_and_resource(self):
  f,e=self.ready();key=f.r._cd_key(20013001);f.r.cooldowns[key]=120;f.r.rng.seed(2)
  self.cast(f,e,20007001);before=copy.deepcopy((f.r.boss,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Shuyu Longzhu actual Store')):pump(f,.5)
  self.assertEqual((f.r.boss,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  pump(f,1);self.assertEqual(f.r.cooldowns[key],117.5);self.assertLess(f.r.boss['hp'][0],before[0]['hp'][0])
  self.assertEqual(len([r for r in e.state['status']['career_hit_rng'].values()if r['feature']=='shuyu.longzhu']),1)
 def test_actual_flute_toggle_projects_walking_speed_and_restores_same_baseline(self):
  f,e=self.ready();from pathlib import Path
  from native_roles import Roles
  from native_career_speed_owner import decode
  f.c.role=dict(actor_id=e.actor,career=9)
  f.c.roles=Roles(Path('player_speed_candidate.dat'),Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  base=next(decode(p)for p in f.c.roles.scene_packets if len(p)==32 and p[22]==11)
  self.cast(f,e,20015003);pump(f,1)
  self.assertEqual(e.state['status']['career_speed_projection']['effective'],(round(base['walk']/2),round(base['back']/2)))
  f.clock.advance(1);self.cast(f,e,20015003,6041);pump(f,1)
  self.assertEqual(e.state['status']['career_speed_projection']['effective'],(base['walk'],base['back']))

from static.skill_semantics import test_yihua_dayin_owner as dayin_fixture
class YihuaPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):dayin_fixture.DayinProductionTests.setUpClass()
 def ready(self,form=0):
  h=dayin_fixture.DayinProductionTests();self.addCleanup(h.doCleanups)
  f,r,e,b,tx,rx,c,actors=h.start(public=True,form=form);f.skills.movement.sampled=True
  return f,r,e,c,actors
 def cast(self,f,r,e,root,flow=6300):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,sorted(r.state['mobs'])[0],actor=e.actor,direction=0);pre=r.preflight(0x172,raw)
  r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def test_actual_front_rectangle_two_targets_has_no_single_bonus_and_gain_once(self):
  f,r,e,c,actors=self.ready(20007030);f.effect.powers[9]=(0,100);before={a:r.state['mobs'][a]['hp'][0]for a in actors}
  import native_career_phase_bridge as bridge
  old=bridge.quote_player;seen=[]
  def spy(p,*a,**kw):seen.append(p.math.damage_factor);return old(p,*a,**kw)
  with patch.object(bridge,'quote_player',side_effect=spy):self.cast(f,r,e,20007001);f.drain(1)
  self.assertTrue(all(r.state['mobs'][a]['hp'][0]<before[a]for a in actors));self.assertEqual(seen,[1+min(.5,.1*(len(actors)-1))]*len(actors))
  self.assertEqual(f.effect.powers[9][0],30)
 def test_actual_shuyu_pojun_counts_zero_damage_confirmed_hit(self):
  import native_career_phase_bridge as bridge,native_career_primary_batch as batch
  from dataclasses import replace
  f,r,e,c,actors=self.ready(20007030);quoted=[];hp_before=r.state['mobs'][actors[1]]['hp']
  original_quote=bridge.quote_player;original_batch=batch.quote
  def zero_damage_for_one_target(p,owner,skill,caster,target,**kwargs):
   if target.actor_id==actors[1]:target=replace(target,hp_damage_multiplier=0.)
   return original_quote(p,owner,skill,caster,target,**kwargs)
  def capture(*args,**kwargs):
   result=original_batch(*args,**kwargs)
   if result is not None and result.quotes:quoted.append(result)
   return result
  with patch.object(bridge,'quote_player',side_effect=zero_damage_for_one_target),patch.object(batch,'quote',side_effect=capture):
   self.cast(f,r,e,20007001);f.drain(1)
  self.assertTrue(quoted);result=quoted[-1];zero_plan=next(q['damage_plan']for q in result.quotes if q['target']==actors[1])
  self.assertTrue(any(hit['hit']for hit in zero_plan['hits']));self.assertEqual(zero_plan['damage'],0)
  self.assertEqual(r.state['mobs'][actors[1]]['hp'],hp_before)
  self.assertEqual(result.actual_hit_count,2);self.assertEqual(result.phase.facts['target_count'],2)
  self.assertEqual(result.phase.math.damage_factor,1.1)
 def test_actual_front_width_and_backward_exclusion(self):
  for front,side,included in((200,217,True),(200,219,False),(-200,0,False),(1795,217,True),(1801,0,False)):
   f,r,e,c,actors=self.ready();node=r.state['mobs'][actors[1]];p=c['position'];node['physical_position']=(p[0]+front,p[1]+side,p[2],p[3]);node['wire_position']=(p[0]+front,p[1]+side,p[2]/2,p[3])
   hp=node['hp'][0];self.cast(f,r,e,20007001);f.drain(1)
   self.assertEqual(r.state['mobs'][actors[1]]['hp'][0]<hp,included,(front,side));self.doCleanups()

from static.skill_semantics import test_career_team_effects as teams
class YihuaTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):teams.TeamEffectTests.setUpClass();cls.profiles=teams.TeamEffectTests.profiles
 def peer(self,actor,career=0,group=None):
  f,w,e=teams.TeamEffectTests.peer(self,actor,career,group);w.c.role.update(career=career,model='00000000');return f,w,e
 advance=teams.TeamEffectTests.advance
 def ready(self,group=None):return teams.TeamEffectTests.ready(self,group=group,career=8,source_career=9)
 def cast(self,f,e,root,flow=6200):return YihuaDescriptionTests.cast(self,f,e,root,flow)
 def test_actual_peer_tiandi_ramp_second_armor_and_scope_expiry(self):
  (f,w,e),(g,v,d)=self.ready(20009230)
  self.cast(f,e,20009001);pump(f,1);w.c.team.refresh_effects();self.advance(10)
  import native_career_phase_bridge as bridge
  old=bridge.bind_math;seen=[]
  def spy(values,**kw):seen.append(values);return old(values,**kw)
  x,y,z,l=v.boss['physical'];g.f.terrain.point=(x-100,y,z,l)
  with patch.object(bridge,'bind_math',side_effect=spy):self.cast(g,d,19107001);pump(g,1)
  self.assertTrue(any(.349<v.get('crit_damage_add',0)<.36 for v in seen),seen)
  self.cast(f,e,20009001,6201);pump(f,1);w.c.team.refresh_effects();self.advance(.3)
  from native_career_tick_owner import bind,poll
  bind(v,d);poll(d)
  self.assertTrue(any(s['kind']=='superarmor'and s['source']==20009001 for s in d.state['status']['career_effect_leases'].values()))
  w.c.team.registry.leave(w.c.team.lease);self.advance(1);poll(d)
  self.assertFalse(any(k.startswith('yihua-team-armor:')for k in d.state['status']['career_effect_leases']))
 def test_actual_rumeng_pojun_peer_within25m_grants10_mingyu(self):
  (f,w,e),(g,v,d)=self.ready(20009330);w.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_NORMAL'));w.boss['control_immune']=False
  self.cast(f,e,20011001);pump(f,1)
  self.assertEqual(e.state['career_semantics']['9']['counters']['mingyu']['layers'],10)
  f.clock.advance(1);import native_career_phase_bridge as bridge
  old=bridge.quote_player;seen=[]
  def spy(p,*a,**kw):seen.append(p.math.damage_factor);return old(p,*a,**kw)
  with patch.object(bridge,'quote_player',side_effect=spy):self.cast(f,e,20002001,6201);pump(f,1)
  self.assertEqual(seen,[4.]);self.assertEqual(e.state['career_semantics']['9']['counters']['mingyu']['layers'],0)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppression')
 def test_actual_late_tiandi_second_armor_outlives_initial20s(self):
  (f,w,e),(g,v,d)=self.ready(20009230);self.cast(f,e,20009001);pump(f,.5);self.advance(19)
  self.cast(f,e,20009001,6201);pump(f,.3);w.c.team.refresh_effects();self.advance(1)
  from native_career_tick_owner import bind,poll
  bind(v,d);poll(d)
  leases=[s for tag,s in d.state['status']['career_effect_leases'].items()if tag.startswith('yihua-team-armor:')]
  armor=e.state['career_semantics']['9']['statuses']['tiandi_team_armor']
  self.assertEqual(armor['allies'],[d.actor]);self.assertAlmostEqual(armor['until']-armor['start'],3.)
  self.assertEqual(len(leases),1);self.assertAlmostEqual(leases[0]['until'],armor['until'])
  self.advance(armor['until']-d.clock()+.001);poll(d);self.assertFalse(any(tag.startswith('yihua-team-armor:')for tag in d.state['status']['career_effect_leases']))

if __name__=='__main__':unittest.main(verbosity=2)
