"""墨藏千峰真实文心选择、两连接队伍、原Store与姿态。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.skill_semantics import test_wanxiang_description_contract as current
from native_career_tick_owner import prepare,commit
import native_wanxiang_mechanics as w

QISHA=11163001;POJUN=11163101


class WanxiangFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):current.WanxiangDescriptionTests.setUpClass();cls.profiles=load_profiles(200)
 peer=current.WanxiangDescriptionTests.peer
 advance=current.WanxiangDescriptionTests.advance
 cast=current.WanxiangDescriptionTests.cast
 pump=current.WanxiangDescriptionTests.pump
 healing=current.WanxiangDescriptionTests.healing
 hp=current.WanxiangDescriptionTests.hp
 attack=current.WanxiangDescriptionTests.attack
 add_peer=current.WanxiangDescriptionTests.add_peer
 def ready(self,serial=27,group=None):
  source,target=current.WanxiangDescriptionTests.ready(self,group);f,r,e=source
  p=quote(dict(actor_id=e.actor,career=13,level=200),project(e.profile),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);return source,target
 def test_combat_qisha_actual_resources_twentyfive_seconds_and_paid_party_shield(self):
  (f,r,e),(g,v,d)=self.ready(group=11414100);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4);r.cooldowns[w.GUARD]=130
  before=r.boss['hp'];self.cast(f,e,QISHA);self.assertEqual(f.effect.powers[9],(50,100));self.assertEqual(f.effect.powers[10],(4,4))
  self.assertEqual(r.cooldowns[QISHA],160);self.assertLessEqual(r.cooldowns[w.GUARD],f.clock());self.assertFalse({w.CORE,w.BILUO}&set(e.profile['skills']))
  self.assertEqual(e.state['career_semantics']['13']['statuses']['qiankun']['end_at'],125);self.pump(.5)
  from native_wanxiang_team_source import SHIELDS
  self.assertEqual(sum(s['capacity']for s in d.state['status'][SHIELDS].values()),v.store.state.powers[0][1]//5)
  self.assertEqual(r.boss['hp'],before)
 def test_both_healing_forms_cd_resources_armor_and_real_group_hot_no_extra_ink_cost(self):
  for serial,root,armor in((27,QISHA,2),(28,POJUN,6)):
   (f,r,e),(g,v,d)=self.ready(serial);self.healing();now=f.clock();self.hp(self.source,(1000,r.store.state.powers[0][1]));self.hp(self.target,(1000,v.store.state.powers[0][1]))
   f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4);self.cast(f,e,root,7200);self.assertEqual(f.effect.powers[9],(50,100));self.assertEqual(f.effect.powers[10],(4,4));self.assertEqual(r.cooldowns[root],now+40)
   s=e.state['career_semantics']['13']['statuses'];self.assertEqual(s['core_armor']['until'],now+armor);self.assertTrue(s['biluo']['fusion'])
   self.pump(4.6);expected=4*(v.store.state.powers[0][1]*2//100)
   self.assertEqual(v.store.state.powers[0][0]-1000,expected);self.assertEqual(r.store.state.powers[0][0]-1000,4*(r.store.state.powers[0][1]*2//100))
   self.assertEqual(f.effect.powers[9],(54,100));self.doCleanups()
 def test_qisha_guan_always_first_only_15sec_1300cm_and_does_not_pass_target(self):
  (f,r,e),_=self.ready();x,y,z,l=f.f.terrain.point;r.boss.update(physical=(x+1250,y,z,l),wire=(x+1250,y,500,l));f.effect.powers[10]=(0,4);origin=f.f.terrain.point
  self.cast(f,e,w.GUAN,7300);self.assertEqual(r.cooldowns[w.GUAN],115);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[11160902]);self.pump(1.2)
  self.assertLess(r.boss['hp'][0],700000);self.assertEqual(f.effect.powers[10],(1,4));self.assertEqual(f.f.terrain.point,origin)
  self.assertNotIn('guan_second',e.state['career_semantics']['13']['statuses'])
 def test_combat_qisha_real_damage_15percent_and_exact_expiry(self):
  import native_career_phase_bridge as bridge
  (f,r,e),_=self.ready();self.cast(f,e,QISHA,7400);self.pump(.5);seen=[];real=bridge.bind_math
  def capture(v,**kw):m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,w.POJUN,7401);self.pump(1)
  self.assertTrue(seen);self.assertEqual(set(seen),{1.15})
  self.advance(25);seen.clear()
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,w.POJUN,7402);self.pump(1)
  self.assertEqual(set(seen),{1.})
 def test_combat_pojun_npc_not_counted_no_undescribed_periodic_damage_or_self_heal(self):
  (f,r,e),_=self.ready(28);self.hp(self.source,(1000,r.store.state.powers[0][1]));f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4);self.cast(f,e,POJUN,7500)
  self.assertEqual(f.effect.powers[10],(1,4));self.assertEqual(e.state['career_semantics']['13']['statuses']['core_armor']['until'],102)
  self.pump(6.2);self.assertEqual(r.boss['hp'][0],700000);self.assertEqual(r.store.state.powers[0][0],1000);self.assertEqual(f.effect.powers[9],(62,100))
 def test_healing_biluo_persists_through_other_skill_and_original_special_inputs_work(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.source,(1000,r.store.state.powers[0][1]));self.hp(self.target,(1000,v.store.state.powers[0][1]))
  self.cast(f,e,QISHA,7600);self.pump(.5);self.cast(f,e,w.DIANTAI,7601,target=d.actor);self.pump(.5)
  self.assertTrue(e.state['career_semantics']['13']['statuses']['biluo']['fusion']);self.assertGreaterEqual(v.store.state.powers[0][0],1000+v.store.state.powers[0][1]//5)
  self.advance(.5);self.cast(f,e,w.MOYUN,7602);self.pump(.5);self.assertIn('biluo',e.state['career_semantics']['13']['statuses'])
 def test_fuxin_points_use_twenty_percent_cap_and_enhanced_low_hp_fifty_percent(self):
  for points,low in((0,False),(2,False),(4,False),(4,True)):
   (f,r,e),(g,v,d)=self.ready();self.healing();f.effect.powers[10]=(points,4)
   self.cast(f,e,w.FUXIN,7700);self.pump(.5);self.assertEqual(f.effect.powers[10],(0,4))
   maximum=v.store.state.powers[0][1];initial=maximum//4 if low else maximum*3//4
   self.hp(self.target,(initial,maximum));self.cast(f,e,QISHA,7701);self.pump(1.5)
   expected=int(maximum*.02*(1+.2*points/4)*(1.5 if points==4 and low else 1))
   self.assertEqual(v.store.state.powers[0][0]-initial,expected);self.assertAlmostEqual(e.state['career_semantics']['13']['statuses']['biluo']['multiplier'],1+.2*points/4)
   self.doCleanups()
 def test_actual_self_and_peer_shields_absorb_once_then_expire(self):
  (f,r,e),(g,v,d)=self.ready();self.cast(f,e,QISHA,7800);self.pump(.5)
  from native_wanxiang_team_source import SHIELDS
  capacity=sum(s['capacity']for s in d.state['status'][SHIELDS].values());before=v.store.state.powers[0][0]
  result=self.attack(self.target);self.assertGreater(result.original_damage,0);self.assertLess(result.damage_remaining,result.original_damage)
  left=sum(s['capacity']for s in d.state['status'][SHIELDS].values());self.assertEqual(capacity-left,result.original_damage-result.damage_remaining)
  self.assertEqual(v.store.state.powers[0][0],before-result.damage_remaining)
  self.advance(2);source_hp=r.store.state.powers[0][0];result=self.attack(self.source);self.assertLess(result.damage_remaining,result.original_damage);self.assertEqual(r.store.state.powers[0][0],source_hp-result.damage_remaining)
  self.advance(25);self.pump(.5);self.assertFalse(d.state['status'][SHIELDS])
 def test_original_core_forms_do_not_stack_extra_tick_or_guan_reward(self):
  for serial,root in((27,QISHA),(28,POJUN)):
   for group in(11416100,11416200,11416300):
    (f,r,e),_=self.ready(serial,group=group);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4);self.cast(f,e,root,7900);self.pump(1.3)
    self.assertEqual(f.effect.powers[9],(52,100));self.assertNotIn('original_core_pojun',e.state['career_semantics']['13']['statuses'])
    if serial==27:
     f.effect.powers[10]=(0,4);self.cast(f,e,w.GUAN,7901);self.pump(1);self.assertEqual(f.effect.powers[10],(1,4))
    self.doCleanups()
 def test_twentyfive_ticks_no_backlog_and_expiry_stops_ink(self):
  for healing,root in((False,QISHA),(True,POJUN)):
   (f,r,e),_=self.ready(28 if healing else 27)
   if healing:self.healing()
   start=f.clock();self.cast(f,e,root,8000);f.effect.powers[9]=(0,100)
   self.advance(10);commit(prepare(e));self.assertEqual(f.effect.powers[9],(1 if healing else 2,100))
   self.advance(15.1);commit(prepare(e));value=f.effect.powers[9]
   self.advance(1);commit(prepare(e));self.assertEqual(f.effect.powers[9],value);self.assertNotIn('qiankun',e.state['career_semantics']['13']['statuses']);self.doCleanups()
 def test_initial_store_failure_no_resources_cooldown_or_shield_published(self):
  (f,r,e),(g,v,d)=self.ready();before=copy.deepcopy((e.state,r.store.state,f.effect.powers,r.cooldowns));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('Moqian cast Store')):f.route(QISHA,8100)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.store.state,f.effect.powers,r.cooldowns),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.pump(.5);self.assertFalse((d.state or{}).get('status',{}).get('wanxiang_team_shields'))
 def test_healing_source_and_recipient_store_failures_retain_exact_retry_once(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();maximum=v.store.state.powers[0][1];self.hp(self.target,(1000,maximum));self.cast(f,e,QISHA,8200);self.pump(.5);self.advance(.55)
  p=prepare(e);self.assertIsNotNone(p);before=copy.deepcopy((e.state,r.store.state,f.effect.powers))
  with patch.object(r.store,'_commit',side_effect=OSError('Moqian heal source Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,r.store.state,f.effect.powers),before);r.c.team.refresh_effects();self.assertEqual(v.store.state.powers[0][0],1000)
  commit(prepare(e));r.c.team.refresh_effects();self.advance(.3);p=prepare(d);self.assertIsNotNone(p);before=copy.deepcopy((d.state,v.store.state,g.effect.powers))
  with patch.object(v.store,'_commit',side_effect=OSError('Moqian heal recipient Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((d.state,v.store.state,g.effect.powers),before);commit(prepare(d));self.assertEqual(v.store.state.powers[0][0],1000+int(maximum*.02))
  self.advance(.3);commit(prepare(d));self.assertEqual(v.store.state.powers[0][0],1000+int(maximum*.02))
 def test_recipient_leave_after_source_quote_rejects_delivery_and_self_tick(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,v.store.state.powers[0][1]));self.cast(f,e,QISHA,8300);self.pump(.5);self.advance(.55)
  p=prepare(e);self.assertIsNotNone(p);before=copy.deepcopy((e.state,r.store.state,f.effect.powers));v.c.team.registry.leave(v.c.team.lease)
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual((e.state,r.store.state,f.effect.powers),before)
 def test_pending_tick_crossing_end_cannot_add_late_heal_or_resource(self):
  (f,r,e),_=self.ready();self.healing();self.cast(f,e,QISHA,8400);self.pump(.5);end=e.state['career_semantics']['13']['statuses']['biluo']['end_at'];self.advance(1)
  self.hp(self.target,(1000,self.target[1].store.state.powers[0][1]));p=prepare(e);self.assertIsNotNone(p)
  before=copy.deepcopy((e.state,r.store.state,f.effect.powers));f.clock.now=end+.26
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual((e.state,r.store.state,f.effect.powers),before)
 def test_qisha_guan_thirteen_metre_boundary_cd_and_no_second_press(self):
  for distance,accept in((1300,True),(1301,False)):
   (f,r,e),_=self.ready();x,y,z,l=f.f.terrain.point;r.boss.update(physical=(x+distance,y,z,l),wire=(x+distance,y,500,l))
   f.route(w.GUAN,8500);self.assertEqual(e.last_result.get('accepted',False),accept,e.last_result)
   if accept:
    self.pump(1);f.route(w.GUAN,8501);self.assertEqual(f.events[-1],('dungeon_cast_rejected',dict(spell=w.GUAN,flow=8501,reason='cooldown')));self.assertNotIn('guan_second',e.state['career_semantics']['13']['statuses'])
   self.doCleanups()
 def test_core_refresh_only_actual_guizhen_qisha_and_separation_revokes_fusion(self):
  (f,r,e),_=self.ready();r.cooldowns[w.GUARD]=130;self.cast(f,e,QISHA,8600);self.assertEqual(r.cooldowns[w.GUARD],130)
  p=quote(dict(actor_id=e.actor,career=13,level=200),e.profile,dict(version=1,selected_serial=27,backup=[]),dict(action='separate',serial=27,op=1))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);self.assertNotIn('qiankun',e.state['career_semantics']['13']['statuses']);self.assertTrue({w.CORE,w.BILUO}<=set(e.profile['skills']))
 def test_qian_actual_cost100_boost_and_liuyun_second_damage_and_control(self):
  import native_career_phase_bridge as bridge
  (f,r,e),_=self.ready();self.cast(f,e,QISHA,8700);self.pump(.5);f.effect.powers[9]=(100,100);f.effect.powers[10]=(0,4)
  seen=[];real=bridge.bind_math
  def capture(v,**kw):m=real(v,**kw);seen.append((kw['root'],m.damage_factor));return m
  with patch.object(bridge,'bind_math',capture):
   self.cast(f,e,w.QIAN,8701);self.assertEqual(f.effect.powers[9][0],0);self.assertEqual(f.effect.powers[10][0],2);self.pump(4)
   self.cast(f,e,w.LIUYUN,8702);self.pump(1.3);self.cast(f,e,w.LIUYUN,8703);self.pump(1)
  self.assertTrue(any(root==w.QIAN and abs(factor-1.4*1.15)<1e-9 for root,factor in seen))
  self.assertTrue(any(root==w.LIUYUN and abs(factor-1.2*1.15)<1e-9 for root,factor in seen))
  controls=e.state['status']['career_controls'];self.assertEqual(controls[str(r.boss['actor'])]['control'],'suppress')
 def test_actual_guizhen_extra_damage_has_fusion_bonus(self):
  import native_career_action_owner as actions
  (f,r,e),_=self.ready(group=11414100);self.cast(f,e,QISHA,8800);self.pump(.5);f.effect.powers[10]=(0,4)
  seen=[];real=actions.bind_modifiers
  def capture(v,**kw):m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(actions,'bind_modifiers',capture):self.cast(f,e,w.GUARD,8801)
  self.assertTrue(seen);self.assertEqual(set(seen),{2.3})
 def test_healing_biluo_reduction_is_live_and_ends_without_extending_qisha_armor(self):
  (f,r,e),_=self.ready();self.healing();self.cast(f,e,QISHA,8900);self.pump(.5);self.advance(2)
  result=self.attack(self.source);self.assertEqual(result.damage_remaining,int(result.original_damage*.5))
  s=e.state['career_semantics']['13']['statuses'];self.assertNotIn('core_armor',s)
  self.advance(20);result=self.attack(self.source);self.assertEqual(result.damage_remaining,result.original_damage)
 def test_peer_outside_or_leaves_before_delivery_never_receives_heal(self):
  for mode in('outside','layer','leave'):
   (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,v.store.state.powers[0][1]));self.cast(f,e,QISHA,9000);self.pump(.5)
   if mode=='leave':v.c.team.registry.leave(v.c.team.lease)
   else:
    x,y,z,l=g.f.terrain.point;g.f.terrain.point=(x+3001,y,z,l)if mode=='outside'else(x,y,z,l+1)
   self.pump(4);self.assertEqual(v.store.state.powers[0][0],1000);self.doCleanups()
 def test_cast_while_controlled_healing_does_not_falsely_cleanse_other_controls(self):
  # 明确消费者边界：原NPC尚无真正压制生产者，不能当端到端解控验收。
  (f,r,e),_=self.ready();self.healing();state=e.state
  state['status'].setdefault('career_controls',{})[str(e.actor)]=dict(control='suppression',scope=e.scope,source=999,until=f.clock()+5)
  self.cast(f,e,QISHA,9100);self.assertEqual(e.state['status']['career_controls'][str(e.actor)]['control'],'suppression')
 def test_actual_derived_quote_crosses_fusion_expiry_rejects_before_store(self):
  import native_career_action_owner as actions
  (f,r,e),_=self.ready(group=11414100);self.cast(f,e,QISHA,9200);self.pump(.5);f.effect.powers[10]=(0,4);end=e.state['career_semantics']['13']['statuses']['qiankun']['end_at']
  before=copy.deepcopy((e.state,r.store.state,r.boss,r.rng.getstate(),f.effect.powers,r.cooldowns));real=actions.validate
  def expire(p,**kw):
   if any(q['damage_plan'].get('moqian_derived_stamp')for q in p.quotes):f.clock.now=end+.01
   return real(p,**kw)
  with patch.object(actions,'validate',expire):f.route(w.GUARD,9201)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.store.state,r.boss,r.rng.getstate(),f.effect.powers,r.cooldowns),before)


class WanxiangFusionPlayerTests(unittest.TestCase):
 def test_actual_wuqu_suppression_allows_only_healing_fusion_without_cleanse(self):
  import struct
  from skill_support import build_cast_failure
  from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
  from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
  from static.world_mobs.test_world_mob_runtime import request
  for serial,root,armor in ((27,QISHA,2),(28,POJUN,6)):
   for healing in (False,True):
    with self.subTest(root=root,healing=healing):
     x=PlayerCombatSessionTests();x.setUp(role_level=200,careers=(0,13));self.addCleanup(x.doCleanups)
     owner=x.b;actor=owner.e.actor
     replies=owner.request(0x1b3b,struct.pack('>ii',serial,0))
     merged=next(p for p in replies if p[4:8]==bytes.fromhex('00001b3c'))
     self.assertEqual(struct.unpack_from('>i',merged,20)[0],0)
     x.flush(3)
     if healing:
      owner.dispatch(request(w.STANCE,9300,0,actor=actor,direction=0.))
      self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']),owner.events[-8:])
      x.advance(2)
     x.duel();select_knack(x,44102,18112100)
     x.a.dispatch(request(18112101,9301,0,actor=x.a.e.actor,direction=0.))
     x.advance(2);x.flush(3)
     before=owner.state();lock=before['entry']['status']['player_control_layers']['suppression']
     self.assertGreater(lock['until'],x.now)
     packets=owner.dispatch(request(root,9302,0,actor=actor,direction=0.))
     after=owner.state()
     if healing:
      self.assertNotIn(build_cast_failure(root,9302),packets)
      self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']),owner.events[-8:])
      statuses=after['entry']['career_semantics']['13']['statuses']
      self.assertAlmostEqual(statuses['core_armor']['until'],x.now+armor)
      self.assertAlmostEqual(after['cooldowns'][root],x.now+40)
     else:
      self.assertIn(build_cast_failure(root,9302),packets)
      self.assertEqual((after['entry'],after['file'],after['cooldowns']),
       (before['entry'],before['file'],before['cooldowns']))
     self.assertEqual(after['entry']['status']['player_control_layers']['suppression'],lock)
     x.doCleanups()


class WanxiangFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=27):
  from static.combat.test_entry_world import WorldEntryTests
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);r=f.w;e=f.skills.entry_skills
  p=quote(dict(actor_id=e.actor,career=13,level=200),project(self.profiles[13]),{},dict(action='merge',serial=serial,op=0))['prepared_profile'];f.c.profile=p;f.skills.update_profile(p)
  f.c.npcs.scene='a'*32;f.f.spawn();f.effect.powers.update({i:(v,v)for i,v in enumerate(p['powers'])if v>0 or i in(0,1)});f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4)
  f.effect.powers[0]=(p['fight'][0],p['fight'][0]);draft=copy.deepcopy(r.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1)});r.store._commit(draft)
  for node in r.state['mobs'].values():node.update(control_immune=False,super_armor=False)
  return f,r,e,sorted(r.state['mobs']),tuple(f.f.terrain.pos)
 def place(self,r,actor,origin,dx,layer=0):
  x,y,z,l=origin;r.state['mobs'][actor].update(physical_position=(x+dx,y,z,layer),wire_position=(x+dx,y,500,layer))
 def cast(self,f,r,e,root):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,9500,0,actor=e.actor);pre=r.preflight(0x172,raw);r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def test_actual_six_metre_launch_radius_and_layer_no_npc_damage_or_player_bonus(self):
  for serial,root in((27,QISHA),(28,POJUN)):
   for distance,layer,inside in((600,0,True),(601,0,False),(100,1,False)):
    f,r,e,actors,origin=self.ready(serial);a,b=actors;self.place(r,a,origin,100);self.place(r,b,origin,distance,layer);hp={i:r.state['mobs'][i]['hp']for i in actors}
    self.cast(f,r,e,root);r.accepted(f.skills.poll_replies());controls=e.state['status']['career_controls']
    self.assertIn(str(a),controls);self.assertEqual(str(b)in controls,inside);self.assertEqual({i:r.state['mobs'][i]['hp']for i in actors},hp)
    self.assertEqual(f.effect.powers[10],(4 if serial==27 else 1,4));self.assertEqual(e.state['career_semantics']['13']['statuses']['core_armor']['until'],102);self.doCleanups()


if __name__=='__main__':unittest.main()
