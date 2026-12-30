"""万象当前原文：真实已组合Entry、实际连接队伍和临时Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_team_effects as teams
from static.world_mobs.test_world_mob_runtime import request
import native_wanxiang_mechanics as w

class WanxiangDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):teams.TeamEffectTests.setUpClass();cls.profiles=teams.TeamEffectTests.profiles
 def peer(self,actor,career=0,group=None):
  f,r,e=teams.TeamEffectTests.peer(self,actor,career,group);r.c.role.update(career=career,model='00000000')
  x,y,z,l=r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.skills.movement.sampled=True;r.boss.update(super_armor=False,control_immune=False)
  return f,r,e
 def ready(self,group=None):
  self.others=[];return teams.TeamEffectTests.ready(self,group=group,career=8,source_career=13)
 def advance(self,seconds,publish=True):
  self.now+=seconds
  for f,r,e in(self.source,self.target,*self.others):f.clock.advance(seconds)
  if publish:
   for f,r,e in(self.source,self.target,*self.others):r.c.team.refresh_effects()
 def add_peer(self,career):
  peer=self.peer(self.source[2].actor+2+len(self.others),career);peer[0].clock.advance(self.source[0].clock()-peer[0].clock())
  invite=self.source[1].c.team.invite(peer[2].actor);peer[1].c.team.answer(invite,True);self.others.append(peer)
  for f,r,e in(self.source,self.target,*self.others):r.c.team.poll_replies()
  return peer
 def attack(self,peer):
  saved=self.target;self.target=peer
  try:return teams.TeamEffectTests.attack(self)
  finally:self.target=saved
 def cast(self,f,e,root,flow=7100,target=None):
  raw=request(root,flow,f.r.boss['actor']if target is None else target,actor=e.actor,direction=0)
  pre=f.r.preflight(0x172,raw);out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual((e.last_result['spell'],e.last_result['flow']),(root,flow));return out
 def pump(self,seconds):
  for _ in range(round(seconds/.05)):
   for f,r,e in(self.source,self.target,*self.others):
    for q in f.f.terrain.calls:
     if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
    r.accepted(f.skills.poll_replies())
   self.advance(.05)
 def healing(self):
  f,r,e=self.source;self.cast(f,e,w.STANCE,target=0);self.pump(2)
 def hp(self,fixture,pair):
  f,r,e=fixture;s=copy.deepcopy(r.store.state);s.powers[0]=pair;r.store._commit(s);f.effect.powers[0]=pair;r.c.team.refresh_effects()
 def test_actual_mark_and_hot_heal_real_peer_and_mark_self(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.source,(5000,10720));self.hp(self.target,(1000,10720))
  self.cast(f,e,w.DIANTAI,target=d.actor);self.pump(.5);self.assertEqual(v.store.state.powers[0][0],2072)
  self.advance(1);self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(1.6)
  self.assertEqual(v.store.state.powers[0][0],2715);self.assertEqual(r.store.state.powers[0][0],5536)
  self.assertEqual(f.effect.powers[9][0],75)
 def test_actual_self_mark_and_hot_admitted_without_hostile_target(self):
  (f,r,e),_=self.ready();self.healing();self.hp(self.source,(1000,10720))
  self.cast(f,e,w.DIANTAI,target=e.actor);self.pump(.5);self.assertEqual(r.store.state.powers[0][0],2072)
  self.advance(1);self.cast(f,e,w.RANQING,7101,target=e.actor);self.pump(1.6);self.assertEqual(r.store.state.powers[0][0],2715)
 def test_actual_biluo_group_ticks_and_special_inputs_keep_channel(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.source,(1000,10720));self.hp(self.target,(1000,10720))
  self.cast(f,e,w.BILUO);self.pump(1.3);self.assertGreater(v.store.state.powers[0][0],1000)
  before=v.store.state.powers[0][0];self.cast(f,e,w.DIANTAI,7101,target=d.actor);self.pump(.2)
  self.assertGreaterEqual(v.store.state.powers[0][0]-before,2144);self.assertIn('biluo',e.state['career_semantics']['13']['statuses'])
  self.advance(1);before=r.store.state.powers[0][0];self.cast(f,e,w.RANQING,7102,target=d.actor);self.pump(.3)
  self.assertGreaterEqual(r.store.state.powers[0][0]-before,1072);self.assertEqual(f.effect.powers[9][0],80)
 def test_actual_ward_delivers_four_shields_and_consumes_finite_capacity_on_npc_hit(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.cast(f,e,w.WARD);self.pump(4.5)
  from native_wanxiang_team_source import SHIELDS
  rows=d.state['status'][SHIELDS];self.assertEqual(len(rows),5);capacity=sum(s['capacity']for s in rows.values())
  self.assertEqual(capacity,4288)
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  result=TeamEffectTests.attack(self);self.assertLess(result.damage_remaining,result.original_damage)
  self.assertEqual(capacity-sum(s['capacity']for s in d.state['status'][SHIELDS].values()),result.original_damage-result.damage_remaining)
 def test_actual_fuxin_four_points_enhanced_ward_all_four_immediate(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();f.effect.powers[10]=(4,4)
  self.cast(f,e,w.FUXIN);self.pump(1.2);self.assertEqual(f.effect.powers[10][0],0)
  self.cast(f,e,w.WARD,7101);self.pump(.4)
  from native_wanxiang_team_source import SHIELDS
  self.assertEqual(len(d.state['status'][SHIELDS]),5);self.assertEqual(sum(s['capacity']for s in d.state['status'][SHIELDS].values()),6432)
 def test_actual_heal_source_store_failure_never_publishes(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720))
  before=copy.deepcopy((e.state,r.store.state,f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('Wanxiang mark actual source Store')):
   with self.assertRaises(AssertionError):self.cast(f,e,w.DIANTAI,target=d.actor)
  self.assertEqual((e.state,r.store.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.pump(.5);self.assertEqual(v.store.state.powers[0][0],1000)
 def test_actual_recipient_store_failure_preserves_delivery_for_retry_once(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720));self.cast(f,e,w.DIANTAI,target=d.actor);r.c.team.refresh_effects()
  from native_career_tick_owner import bind,prepare,commit
  bind(v,d);proposal=prepare(d);self.assertIsNotNone(proposal);before=copy.deepcopy((d.state,v.store.state,g.effect.powers));disk=v.store.path.read_bytes()
  with patch.object(v.store,'_commit',side_effect=OSError('Wanxiang receiver Store')):
   with self.assertRaises(OSError):commit(proposal)
  self.assertEqual((d.state,v.store.state,g.effect.powers),before);self.assertEqual(v.store.path.read_bytes(),disk)
  commit(prepare(d));self.assertEqual(v.store.state.powers[0][0],2072);self.pump(.5);self.assertEqual(v.store.state.powers[0][0],2072)
 def test_actual_leaving_party_before_delivery_never_heals_foreign_member(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720));self.cast(f,e,w.DIANTAI,target=d.actor)
  r.c.team.refresh_effects();r.c.team.registry.leave(r.c.team.lease);self.pump(.5);self.assertEqual(v.store.state.powers[0][0],1000)
 def test_actual_xumo_five_seconds_converts100_wenmo_from500_neixi(self):
  (f,r,e),_=self.ready();self.healing();f.effect.powers[9]=(0,100);s=copy.deepcopy(r.store.state);s.powers[1]=(600,758);r.store._commit(s);f.effect.powers[1]=(600,758)
  self.cast(f,e,w.XUMO);self.pump(5.3);self.assertEqual(f.effect.powers[9][0],100);self.assertEqual(r.store.state.powers[1][0],100)
 def test_actual_xp_uses_original_stages_and_cost500_once(self):
  (f,r,e),_=self.ready();s=copy.deepcopy(r.store.state);s.powers[4]=(1000,1000);r.store._commit(s);f.effect.powers[4]=(1000,1000)
  self.cast(f,e,w.XP);self.pump(8);self.assertLess(r.boss['hp'][0],700000);self.assertEqual(f.effect.powers[4][0],500)
 def test_actual_retreat_original_motion_immunity_and_end_boundary(self):
  (f,r,e),_=self.ready();self.cast(f,e,w.DUN);self.pump(.9)
  q=self.attack(self.source);self.assertEqual(q.damage_remaining,0)
  self.pump(3);q=self.attack(self.source);self.assertGreater(q.damage_remaining,0)
 def test_actual_break_cleanse_and_nijun_true_hit_restores_determination(self):
  from native_entry_runtime import _snapshot
  import native_career_self_conditions as conditions
  for root in(w.NIJUN,w.DUN):
   with self.subTest(root=root):
    (f,r,e),_=self.ready();f.effect.powers[3]=(1,100);self.attack(self.source)
    def facts():return conditions.facts(e,_snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True)))
    self.assertTrue(facts()['source_dingli_broken']);self.cast(f,e,root)
    self.assertIs(facts()['source_dingli_broken'],False)
    self.pump(1)
    if root==w.NIJUN:self.assertGreater(f.effect.powers[3][0],0)
    self.doCleanups()
 def test_actual_core_twenty_five_ticks_and_qian_double_resource_conversion(self):
  (f,r,e),_=self.ready();f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,4)
  self.cast(f,e,w.CORE);self.assertEqual((f.effect.powers[9][0],f.effect.powers[10][0]),(50,1))
  self.pump(25.3);self.assertEqual(f.effect.powers[9][0],100)
  self.doCleanups();(f,r,e),_=self.ready();f.effect.powers[9]=(50,100);f.effect.powers[10]=(0,4)
  self.cast(f,e,w.CORE);self.pump(1.2);self.cast(f,e,w.QIAN,7101)
  self.assertEqual((f.effect.powers[9][0],f.effect.powers[10][0]),(0,3))
  boost=next(v for k,v in e.state['career_semantics']['13']['statuses'].items()if k.startswith('qian_boost:'))
  self.assertEqual(boost['multiplier'],1.4)
 def test_actual_enhanced_ranqing_applies_party_and_flushes_remaining_below_half(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();f.effect.powers[10]=(4,4);self.cast(f,e,w.FUXIN);self.pump(1.2)
  self.hp(self.source,(8000,10720));self.hp(self.target,(8000,10720));self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(1.6)
  self.assertEqual(r.store.state.powers[0][0],8160);self.assertEqual(v.store.state.powers[0][0],8160)
  self.hp(self.target,(1000,10720));self.pump(.4)
  self.assertEqual(v.store.state.powers[0][0],4055);self.assertNotIn('ranqing:'+str(d.actor),e.state['career_semantics']['13']['statuses'])
 def test_actual_ranqing_rank_comes_from_paid_fuxin_points(self):
  for points in range(5):
   with self.subTest(points=points):
    (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.source,(8000,10720));self.hp(self.target,(8000,10720))
    f.effect.powers[10]=(points,4);self.cast(f,e,w.FUXIN);self.pump(1.2)
    self.assertEqual(f.effect.powers[10][0],0)
    self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(.3)
    hot=e.state['career_semantics']['13']['statuses']['ranqing:'+str(d.actor)]
    self.assertEqual((hot['rank'],hot['multiplier'],hot['enhanced']),(1+points,1+points/8,points==4))
    self.assertEqual(f.effect.powers[9][0],90);self.doCleanups()
 def test_actual_ranqing_weaker_recast_keeps_stronger_ticks_and_rolls_back_on_store_failure(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720))
  f.effect.powers[10]=(2,4);self.cast(f,e,w.FUXIN);self.pump(10)
  self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(10.3)
  tag='ranqing:'+str(d.actor);old=copy.deepcopy(e.state['career_semantics']['13']['statuses'][tag])
  self.assertNotIn('fuxin',e.state['career_semantics']['13']['statuses'])
  before=copy.deepcopy((e.state,r.store.state,f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('染青低等级补施Store失败')):
   with self.assertRaises(AssertionError):self.cast(f,e,w.RANQING,7102,target=d.actor)
  self.assertEqual((e.state,r.store.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.cast(f,e,w.RANQING,7102,target=d.actor)
  hot=e.state['career_semantics']['13']['statuses'][tag]
  expected=dict(old,until=old['until']+1,end_at=old['end_at']+1,ticks_left=old['ticks_left']+1)
  self.assertEqual(hot,expected);self.assertEqual(f.effect.powers[9][0],80)
  hp=v.store.state.powers[0][0];self.pump(hot['end_at']-f.clock()+.4)
  self.assertEqual(v.store.state.powers[0][0]-hp,134*expected['ticks_left'])
  self.assertNotIn(tag,e.state['career_semantics']['13']['statuses'])
 def test_actual_ranqing_stronger_and_equal_rank_replace_twenty_seconds(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720))
  self.cast(f,e,w.RANQING,target=d.actor);self.pump(1.5)
  tag='ranqing:'+str(d.actor);first=copy.deepcopy(e.state['career_semantics']['13']['statuses'][tag])
  f.effect.powers[10]=(2,4);self.cast(f,e,w.FUXIN,7101);self.pump(1.2)
  for flow in (7102,7103):
   now=f.clock();self.cast(f,e,w.RANQING,flow,target=d.actor)
   hot=e.state['career_semantics']['13']['statuses'][tag]
   self.assertEqual((hot['rank'],hot['ticks_left'],hot['end_at']),(3,20,now+20))
   self.assertNotEqual(hot['receipt'],first['receipt']);first=copy.deepcopy(hot);self.pump(1.6)
 def test_actual_ranqing_retained_enhancement_settles_only_remaining_healing(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.source,(8000,10720));self.hp(self.target,(8000,10720))
  f.effect.powers[10]=(4,4);self.cast(f,e,w.FUXIN);self.pump(10)
  self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(10.3)
  tag='ranqing:'+str(d.actor);old=copy.deepcopy(e.state['career_semantics']['13']['statuses'][tag])
  self.hp(self.target,(1000,10720));self.cast(f,e,w.RANQING,7102,target=d.actor);self.pump(.3)
  expected=int(10720*(old['ticks_left']+1)/100*1.5)
  self.assertLess(expected,3216);self.assertEqual(v.store.state.powers[0][0],1000+expected)
  self.assertNotIn(tag,e.state['career_semantics']['13']['statuses'])
 def test_actual_ranqing_final_tick_grace_does_not_preserve_expired_stronger_effect(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();self.hp(self.target,(1000,10720))
  f.effect.powers[10]=(2,4);self.cast(f,e,w.FUXIN);self.pump(1.6)
  self.cast(f,e,w.RANQING,7101,target=d.actor);self.pump(.1);self.advance(20)
  now=f.clock();self.cast(f,e,w.RANQING,7102,target=d.actor)
  hot=e.state['career_semantics']['13']['statuses']['ranqing:'+str(d.actor)]
  self.assertEqual((hot['rank'],hot['ticks_left'],hot['end_at']),(1,20,now+20))
 def test_actual_channel_armor_and_defense_stop_when_interrupted(self):
  (f,r,e),_=self.ready();self.healing();self.cast(f,e,w.BILUO);self.pump(.3)
  rows=e.state['status']['career_effect_leases'];self.assertTrue(any(v['kind']=='superarmor'and v['source']==w.BILUO for v in rows.values()))
  q=self.attack(self.source);self.assertEqual(q.damage_remaining,q.original_damage//2)
  self.cast(f,e,w.XUMO,7101);self.pump(3)
  self.assertFalse(any(v['kind']=='superarmor'and v['source']==w.BILUO for v in e.state['status']['career_effect_leases'].values()))
  q=self.attack(self.source);self.assertEqual(q.damage_remaining,q.original_damage)
 def test_actual_enhanced_mark_increases_tianxiang_heal_once_and_profile_change_retires(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();third=self.add_peer(7);h,z,t=third
  f.effect.powers[10]=(4,4);self.cast(f,e,w.FUXIN);self.pump(1.2);self.cast(f,e,w.DIANTAI,7101,target=d.actor);self.pump(.4)
  self.hp(self.target,(1000,10720));self.cast(h,t,12101001,7102);self.pump(.3);self.assertEqual(v.store.state.powers[0][0],2393)
  self.pump(6.2);e.profile['level']+=1;r.c.team.refresh_effects();self.hp(self.target,(1000,10720));self.cast(h,t,12101001,7103);self.pump(.6)
  self.assertEqual(v.store.state.powers[0][0],2072)
 def test_actual_second_wanxiang_mark_replaces_party_claim_and_old_extra_heal(self):
  (f,r,e),(g,v,d)=self.ready();self.healing();h,z,t=self.add_peer(13);self.cast(h,t,w.STANCE);self.pump(2)
  self.cast(f,e,w.DIANTAI,7101,target=d.actor);self.pump(1.2);self.cast(h,t,w.DIANTAI,7102,target=t.actor);self.pump(.3)
  self.hp(self.source,(1000,10720));self.hp(self.target,(1000,10720));self.cast(f,e,w.RANQING,7103,target=d.actor);self.pump(.4)
  self.assertEqual(r.store.state.powers[0][0],1000);self.assertEqual(v.store.state.powers[0][0],1000)
 def test_actual_moyun_speed_uses_original_roles_baseline_and_expires(self):
  from pathlib import Path
  from native_roles import Roles
  from native_career_speed_owner import decode
  (f,r,e),_=self.ready();self.healing()
  f.c.roles=Roles(Path('player_speed_candidate.dat'),Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  base=next(decode(p)for p in f.c.roles.scene_packets if len(p)==32 and p[22]==11)
  self.cast(f,e,w.MOYUN);self.pump(.3)
  self.assertEqual(e.state['status']['career_speed_projection']['effective'],(round(base['walk']*1.5),round(base['back']*1.5)))
  self.assertEqual(e.state['status']['career_motion_issued']['root'],w.MOYUN);self.pump(10.2)
  self.assertEqual(e.state['status']['career_speed_projection']['effective'],(base['walk'],base['back']))
 def test_actual_healing_zong_ten_second_cooldown_no_ink_or_shenyun(self):
  (f,r,e),_=self.ready();self.healing();f.effect.powers[9]=(50,100);f.effect.powers[10]=(0,4);at=f.clock()
  self.cast(f,e,w.ZONG);self.assertAlmostEqual(r.cooldowns[w.ZONG]-at,10);self.pump(2)
  self.assertEqual((f.effect.powers[9][0],f.effect.powers[10][0]),(50,0));self.assertLess(r.boss['hp'][0],700000)
 def test_actual_yong_five_manual_inputs_refresh_guan_only_on_final_hit(self):
  (f,r,e),_=self.ready();r.cooldowns[w.GUAN]=f.clock()+60;stages=[]
  for index in range(5):
   self.cast(f,e,w.YONG,7300+index);stages.extend(s['skill']for s in e.pending['plan']['stages']);self.pump(1)
   if index<4:self.assertGreater(r.cooldowns[w.GUAN],f.clock())
  self.assertEqual(len(stages),5);self.assertEqual(len(set(stages)),5);self.assertLessEqual(r.cooldowns[w.GUAN],f.clock())

if __name__=='__main__':unittest.main(verbosity=2)
