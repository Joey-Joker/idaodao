"""原已付款/送达自身幻象＋真实本体范围命中共享原Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_owner as fixture
from static.dungeons.test_dungeon_runtime import request
import native_career_phase_bridge as bridge


class OwnAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ImageOwnerTests.setUpClass()
 def ready(self):
  h=fixture.ImageOwnerTests();self.addCleanup(h.doCleanups);value=h.active(20013001)
  f,e,b,tx,rx,c,*_=value;x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.clock.advance(1.01)
  return h,f,e,b,c
 def cast(self,f,e,root=20007001,flow=981,target=None):
  raw=request(root,flow,f.r.boss['actor']if target is None else target)
  pre=f.r.preflight(0x172,raw);self.assertIsNone(pre);out=f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(30):
   f.clock.advance(.05);out+=f.r.accepted(f.skills.poll_replies())
   if any(k=='own_image_area_committed'for k,v in f.events):break
  return out
 def test_actual_shuyu_two_targets_single_bonus_off_and_once_resource_shared_hp(self):
  h,f,e,b,c=self.ready();f.effect.powers[9]=(0,100);seen=[];original=bridge.quote_player
  def observe(*a,**kw):
   result=original(*a,**kw);seen.append((a[0].facts.get('target'),a[0].facts['target_count'],a[0].math.damage_factor,copy.deepcopy(result)));return result
  with patch.object(bridge,'quote_player',observe):out=self.cast(f,e)
  self.assertEqual(len(seen),2,f.events[-8:]);self.assertEqual([x[1]for x in seen],[2,2]);self.assertEqual([x[2]for x in seen],[1.,1.])
  self.assertEqual(f.r.boss['hp'][0],700000-sum(x[3]['damage']for x in seen));self.assertEqual(f.effect.powers[9][0],30)
  self.assertEqual(seen[1][3]['expected_hp'],seen[0][3]['new_hp'])
  self.assertEqual(f.r.boss['dingli'],seen[0][3]['new_dingli'])
  self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['hp'],f.r.boss['hp'])
  image=b.augment(c,purpose='jieyu')['image']['actor'];self.assertTrue(any(image.to_bytes(8,'big')in p for p in out))
 def test_only_image_inside_area_hits_shared_subject_without_subject_dingli_change(self):
  h,f,e,b,c=self.ready();before=f.r.boss['dingli'];x,y,z,l=f.r.boss['physical'];f.r.boss['physical']=(x+2000,y,z,l)
  out=self.cast(f,e,target=0)
  events=[v for k,v in f.events if k=='own_image_area_committed'];self.assertTrue(events,f.events[-8:])
  self.assertEqual(events[-1]['hit_count'],1);self.assertLess(f.r.boss['hp'][0],700000);self.assertEqual(f.r.boss['dingli'],before)
 def test_lethal_direct_hit_does_not_reflect_into_dead_subject_or_reward_twice(self):
  h,f,e,b,c=self.ready();draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000]
  f.r._commit(draft);f.r.boss['hp']=(1,700000);calls=[];f.r.reward_provider=lambda *a:calls.append(a[:2])or[]
  self.cast(f,e);self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(len(calls),1)
  self.assertEqual(f.r.context['dead'].count(f.r.boss['actor']),1)
 def test_area_store_failure_rolls_back_both_hits_rng_resource_and_image_hp(self):
  h,f,e,b,c=self.ready();f.effect.powers[9]=(0,100);raw=request(20007001,982,f.r.boss['actor'])
  f.r.preflight(0x172,raw);f.r.accepted(f.skills.handle_request(0x172,raw)or[]);due=[]
  for _ in range(20):
   f.clock.advance(.05);due=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('kind')=='default'for p in due):break
   f.r.accepted(due)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('own area Store failed')):f.r.accepted(due)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);f.r.accepted(due);self.assertLess(f.r.boss['hp'][0],700000);self.assertEqual(f.effect.powers[9][0],30)
  frozen=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate()));f.r.accepted(due)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate()),frozen)
 def test_actual_mirror_lethal_reflection_shares_hp_and_one_original_reward(self):
  h,f,e,b,c=self.ready();hp=200;draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,700000]
  f.r._commit(draft);f.r.boss['hp']=(hp,700000);f.r.rng.seed(0);calls=[];f.r.reward_provider=lambda *a:calls.append(a[:2])or[]
  seen=[];quote=bridge.quote_player
  def observe(*a,**kw):
   result=quote(*a,**kw);seen.append(copy.deepcopy(result));return result
  with patch.object(bridge,'quote_player',observe):self.cast(f,e,flow=983)
  self.assertEqual(len(seen),2,f.events[-8:]);self.assertFalse(seen[0]['killed']);self.assertTrue(seen[1]['killed'])
  self.assertEqual(sum(x['damage']for x in seen),hp);self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(len(calls),1)
  self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['phase'],'cleanup')
 def test_own_image_created_after_source_cast_is_excluded_from_old_area(self):
  import native_career_image_runtime as images
  helper=fixture.ImageOwnerTests();self.addCleanup(helper.doCleanups);f,e,b,tx,rx,c=helper.start()
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  source,_,_=helper.route(f,e,b,20013001)
  raw=request(20007001,984,f.r.boss['actor']);f.r.preflight(0x172,raw)
  self.assertNotIn('own_image_lock',f.r.casts[(20007001,984)])
  helper.answer(f,source);helper.settle(f,e,images.next_prepare(f.r,e));packet=b.pending_outbox()[0]
  b.send_packet(tx,packet);rx.recv(8192);helper.settle(f,e,images.next_prepare(f.r,e));f.clock.advance(1.01)
  self.assertTrue(b.augment(c,purpose='jieyu')['image']['alive'])
  f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(20):f.clock.advance(.05);f.r.accepted(f.skills.poll_replies())
  self.assertFalse(any(k=='own_image_area_committed'for k,v in f.events));self.assertLess(f.r.boss['hp'][0],700000)
 def test_feedback_has_distinct_actor_slots_and_exact_shared_hp_values(self):
  import struct
  h,f,e,b,c=self.ready();image=b.augment(c,purpose='jieyu')['image']['actor'];out=self.cast(f,e,flow=985)
  feedback=next(p for p in out if p[4:8]==b'\0\0\x01_'and image.to_bytes(8,'big')in p)
  count=feedback[32];targets=struct.unpack_from('>'+str(count)+'Q',feedback,33)
  self.assertEqual(set(targets),{f.r.boss['actor'],image});self.assertEqual(len(targets),2)
  from native_dungeon_packets import _unit
  with self.assertRaises(ValueError):_unit(image)
  from static.combat.test_native_dungeon_packets import DungeonPacketTests,OUTPUT
  cpu=DungeonPacketTests().decode_cast(feedback)
  self.assertEqual(cpu.read(OUTPUT+0x14,1),2)
  decoded=[cpu.read(OUTPUT+0x15+8*i,8)for i in range(2)];self.assertEqual(set(decoded),set(targets))
  events=[]
  for i in range(cpu.read(OUTPUT+0x219,1)):
   pos=OUTPUT+0x21a+i*0x111
   if cpu.read(pos,1)==37:events.append((cpu.read(pos+1,1),cpu.read(pos+4,4),cpu.read(pos+17,4)))
  self.assertEqual(len(events),2);self.assertEqual({r[0]for r in events},{2,3})
  self.assertEqual(sum(r[1]for r in events),700000-f.r.boss['hp'][0]);self.assertEqual(events[-1][2],f.r.boss['hp'][0])
 def test_subject_replaced_or_image_expired_before_store_cannot_apply_either_hit(self):
  import native_career_image_area as area
  for mode in('subject','expiry'):
   with self.subTest(mode=mode):
    h,f,e,b,c=self.ready();raw=request(20007001,986,f.r.boss['actor']);f.r.preflight(0x172,raw)
    f.r.accepted(f.skills.handle_request(0x172,raw)or[]);original=area.bridge.finish
    def mutate(*args,**kwargs):
     p=original(*args,**kwargs)
     if mode=='subject':f.r.boss=copy.deepcopy(f.r.boss)
     else:f.clock.advance(5)
     return p
    disk=f.store.path.read_bytes()
    for _ in range(15):
     f.clock.advance(.05);due=f.skills.poll_replies()
     if any((e.authorize(p)or{}).get('kind')=='default'for p in due):
      with patch.object(area.bridge,'finish',mutate):f.r.accepted(due)
      break
     f.r.accepted(due)
    self.assertEqual(f.r.boss['hp'][0],700000);self.assertFalse(any(k=='own_image_area_committed'for k,v in f.events))
    self.doCleanups()
 def test_explicit_image_selection_retains_raw_request_and_hits_whole_original_area(self):
  h,f,e,b,c=self.ready();image=b.augment(c,purpose='jieyu')['image']['actor']
  self.cast(f,e,flow=993,target=image)
  events=[v for k,v in f.events if k=='own_image_area_committed'];self.assertTrue(events,f.events[-6:]);self.assertEqual(events[-1]['hit_count'],2)
  cast=f.r.casts[(20007001,993)];self.assertEqual(cast['request']['selected_target_id'],image)
  self.assertEqual(cast['image_alias'].original_request['selected_target_id'],image)
 def test_real_one_miss_uses_one_hit_multiplier_and_preserves_rng_once(self):
  import random
  h,f,e,b,c=self.ready();f.r.boss['row']=copy.deepcopy(f.r.boss['row']);f.r.boss['row']['original_definition']['attributes']['nLevel']=1000
  seed=31 # 原random流：本体命中、镜像闪避；珑铸原独立概率也保留。
  f.r.rng.seed(seed);seen=[];quote=bridge.quote_player
  def observe(*a,**kw):
   p=quote(*a,**kw);seen.append((a[0].math.damage_factor,p));return p
  with patch.object(bridge,'quote_player',observe):self.cast(f,e,flow=994)
  self.assertGreaterEqual(len(seen),4);final=seen[-2:]
  self.assertEqual([v[0]for v in final],[2.,2.]);self.assertGreater(final[0][1]['damage'],0);self.assertEqual(final[1][1]['damage'],0)
  self.assertEqual(f.r.boss['hp'][0],700000-final[0][1]['damage'])
  expected=random.Random(seed)
  for _ in range(5):expected.random()
  self.assertEqual(f.r.rng.getstate(),expected.getstate())


class FusionOwnAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_yihua_fusion_contract import YihuaFusionTests
  YihuaFusionTests.setUpClass()
 cast=OwnAreaTests.cast
 def ready(self):
  from static.skill_semantics.test_yihua_fusion_contract import YihuaFusionTests,QISHA
  h=YihuaFusionTests();self.addCleanup(h.doCleanups);f,e,b,tx,rx,c,*_=h.active(QISHA)
  f.clock.advance(1.01);return h,f,e,b,c
 def test_selected_fusion_source_owns_image_and_both_hits_keep_boss_bonus_once(self):
  h,f,e,b,c=self.ready();seen=[];quote=bridge.quote_player
  def observe(*a,**kw):
   result=quote(*a,**kw);seen.append((a[0].math.damage_factor,a[0].facts['target_count'],copy.deepcopy(result)));return result
  with patch.object(bridge,'quote_player',observe):self.cast(f,e)
  self.assertEqual([v[:2]for v in seen],[(1.1,2),(1.1,2)]);self.assertEqual(f.r.boss['hp'][0],700000-sum(x[2]['damage']for x in seen))
  self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['source_root'],20013011)
  self.assertNotIn(20013001,e.profile['skills']);self.assertNotIn(20009001,e.profile['skills'])
 def test_fusion_lethal_attack_is_single_original_death_reward(self):
  h,f,e,b,c=self.ready();draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000]
  f.r._commit(draft);f.r.boss['hp']=(1,700000);calls=[];f.r.reward_provider=lambda *a:calls.append(a[:2])or[]
  self.cast(f,e,flow=989);self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(len(calls),1)
  self.assertEqual(f.r.context['dead'].count(f.r.boss['actor']),1)


class OwnAndTeamAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_career_image_remote import RemoteImageTests
  RemoteImageTests.setUpClass();cls.profiles=RemoteImageTests.profiles
 def test_own_and_teammate_mirrors_use_shared_local_hp_and_independent_remote_hp(self):
  from static.skill_semantics.test_career_image_remote import RemoteImageTests
  import native_career_image_runtime as runtime
  import native_career_image_transfer as transfer
  h=RemoteImageTests();h.setUpClass();h.attacker_career=9;self.addCleanup(h.doCleanups)
  h.ready();h.deliver();f,w,e=h.target;sf,sw,se=h.source
  raw=request(20013001,987,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[]);self.assertTrue(e.last_result['accepted'])
  image=w.c.career_image_owner
  for g in image._jobs.values():w.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=g.origin[2],wire_z=10)for p in g.points])
  fixture.ImageOwnerTests.settle(h,f,e,runtime.next_prepare(w,e));packet=image.pending_outbox()[0]
  image.send_packet(w.c.connection,packet);h.sockets[e.actor][1].recv(8192);fixture.ImageOwnerTests.settle(h,f,e,runtime.next_prepare(w,e))
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  TeamEffectTests.advance(h,1.01);f.effect.powers[9]=(0,100)
  raw=request(20007001,988,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(20):
   if transfer.blocked(e):break
   TeamEffectTests.advance(h,.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-7:]);pending=e._remote_image_pending
  self.assertEqual(pending.offer['area_facts']['target_count'],3);self.assertEqual(f.effect.powers[9][0],30)
  local=w.boss['hp'];self.assertLess(local[0],700000);self.assertEqual(sw.boss['hp'][0],700000)
  h.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'],local)
  self.assertEqual(sw.boss['hp'][0],700000-pending.result['damage']);self.assertEqual(f.effect.powers[9][0],30)


class PublicOwnAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  DayinProductionTests.setUpClass()
 def ready(self):
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  import native_career_image_runtime as runtime
  h=DayinProductionTests();self.addCleanup(h.doCleanups);f,w,e,b,tx,rx,c,actors=h.start(public=True)
  raw=request(20013001,990,actors[0]);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for g in b._jobs.values():w.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=g.origin[2],wire_z=round(g.target.wire[2]))for p in g.points])
  plan=runtime.next_prepare(w,e);fixture.ImageOwnerTests.settle(self,f,e,plan);packet=b.pending_outbox()[0]
  b.send_packet(tx,packet);rx.recv(8192);fixture.ImageOwnerTests.settle(self,f,e,runtime.next_prepare(w,e));f.clock.now+=1.01
  return f,w,e,b,c,actors
 def test_public_normal_npcs_and_own_image_share_subject_hp_and_lifetime(self):
  f,w,e,b,c,actors=self.ready();before={a:w.state['mobs'][a]['hp'][0]for a in actors};seen=[];quote=bridge.quote_player
  def observe(*a,**kw):
   p=quote(*a,**kw);seen.append((a[0].facts.get('own_area_image'),p));return p
  raw=request(20007001,991,actors[0]);w.preflight(0x172,raw)
  with patch.object(bridge,'quote_player',observe):
   w.accepted(f.skills.handle_request(0x172,raw)or[])
   for _ in range(25):
    f.clock.now+=.05;w.accepted(f.skills.poll_replies())
    if any(k=='own_image_area_committed'for k,v in f.events):break
  self.assertEqual(len(seen),3,f.events[-8:]);self.assertEqual(sum(bool(a)for a,p in seen),1)
  primary=[p for a,p in seen if not a];reflected=next(p for a,p in seen if a)
  self.assertEqual(w.state['mobs'][actors[0]]['hp'][0],before[actors[0]]-primary[0]['damage']-reflected['damage'])
  self.assertEqual(w.state['mobs'][actors[1]]['hp'][0],before[actors[1]]-primary[1]['damage'])
  entity=e.state['career_image_owner']['entities']['jieyu'];self.assertEqual(entity['subject_identity'],id(w.state['mobs'][actors[0]]))
  self.assertEqual(entity['hp'],w.state['mobs'][actors[0]]['hp']);self.assertTrue(b.augment(c,purpose='jieyu')['image']['alive'])
 def test_public_shared_subject_death_installs_original_respawn_once(self):
  f,w,e,b,c,actors=self.ready();actor=actors[0];node=w.state['mobs'][actor];node['hp']=(1,node['hp'][1]);w.entries[node['point_id']]['hp']=node['hp']
  raw=request(20007001,992,actor);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(20):f.clock.now+=.05;w.accepted(f.skills.poll_replies())
  entry=w.entries[node['point_id']];self.assertFalse(entry['alive']);self.assertIsNotNone(entry['respawn_at'])
  self.assertEqual(len(w.state['deaths']),1)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['actor']==actor and v['spell']==20007001]
  self.assertEqual(len(hits),1);self.assertEqual(hits[0]['damage'],1)


if __name__=='__main__':unittest.main()
