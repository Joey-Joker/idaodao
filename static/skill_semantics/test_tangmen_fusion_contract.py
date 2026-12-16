"""实际傀儡初始化/安置/回执后，正式融合根与同Store阶段结算。"""
import copy,struct,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.skill_semantics import test_career_tangmen_channels as channels
from static.skill_semantics import test_career_puppet_runtime as puppets

QISHA=14405006;POJUN=14405009


class TangmenFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):channels.TangmenChannelTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=5,placed=True):
  h=channels.TangmenChannelTests();self.addCleanup(h.doCleanups)
  p=quote(dict(actor_id=281475032260659,career=4,level=200),project(self.profiles[4]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  old=puppets.RuntimeTests.profiles[4];puppets.RuntimeTests.profiles[4]=p
  try:f,e,r,tx,rx=h.ready(placed=placed)
  finally:puppets.RuntimeTests.profiles[4]=old
  return h,f,e,r,tx,rx
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def test_qisha_first_blast_and_one_hundred_actual_puppet_hits_with_original_cd(self):
  h,f,e,r,tx,rx=self.ready();at=f.clock();self.cast(f,e,QISHA)
  self.assertEqual(len(e.pending['plan']['stages']),101);self.assertEqual(f.r.cooldowns[QISHA],at+15)
  h.step(f);h.step(f)
  for _ in range(99):h.step(f,.100001)
  self.assertEqual(len(h.hits(f,QISHA)),101,f.events[-5:])
  self.assertFalse({14103001,14113001}&set(e.profile['skills']))
 def test_pojun_actual_two_puppet_phases_and_original_cooldown(self):
  h,f,e,r,tx,rx=self.ready(18);at=f.clock();self.cast(f,e,POJUN)
  self.assertEqual(len(e.pending['plan']['stages']),2);self.assertEqual(f.r.cooldowns[POJUN],at+10)
  h.step(f);h.step(f,.31);h.step(f,.31)
  self.assertEqual(len(h.hits(f,POJUN)),2,f.events[-5:])
 def test_qisha_first_only_armor_singleton_and_xingyu_boost_not_periodic(self):
  import native_career_phase_bridge as phase
  import native_career_tangmen_owned_channel as owned
  for star,armor,expected in((False,False,2),(False,True,2.88),(True,True,5.76)):
   h,f,e,r,tx,rx=self.ready();f.r.boss['super_armor']=armor
   if star:self.cast(f,e,14101001,899);h.step(f,.1)
   seen=[];normal=phase.bind_math;dedicated=owned.bind_math
   def initial(v,**kw):
    m=normal(v,**kw);seen.append(m.damage_factor);return m
   def tick(v,**kw):
    m=dedicated(v,**kw);seen.append(m.damage_factor);return m
   with patch.object(phase,'bind_math',initial),patch.object(owned,'bind_math',tick):
    self.cast(f,e,QISHA);h.step(f);h.step(f);h.step(f,.10001)
   self.assertAlmostEqual(seen[0],expected);self.assertEqual(set(seen),{expected,.3})
   self.assertNotIn('linghua_star',e.state['career_semantics']['4']['statuses'])
 def test_qisha_failed_cast_preserves_star_and_cd_then_success_consumes(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,14101001,899);h.step(f,.1)
  before=copy.deepcopy((e.state,f.effect.powers,f.store.state,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Linghua initial Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.store.state,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.cast(f,e,QISHA,901)
  self.assertNotIn('linghua_star',e.state['career_semantics']['4']['statuses'])
 def test_pojun_needs_placed_puppet_and_qisha_can_use_following_puppet(self):
  for serial,root,ok in((5,QISHA,True),(18,POJUN,False)):
   h,f,e,r,tx,rx=self.ready(serial,placed=False);f.route(root,900)
   self.assertEqual(e.last_result['accepted'],ok,e.last_result)
   if ok:h.step(f);h.step(f);self.assertTrue(h.hits(f,QISHA))
 def test_qisha_stays_on_actual_puppet_when_other_dark_cast_changes_generation(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);h.step(f);h.step(f)
  before=len(h.hits(f,QISHA));self.cast(f,e,14119001,901);h.step(f,.10001)
  self.assertGreater(len(h.hits(f,QISHA)),before,f.events[-6:])
  self.cast(f,e,14109001,902);h.step(f,.10001)
  self.assertGreater(len(h.hits(f,QISHA)),before+1)
  self.assertNotIn(14103001,e.profile['skills']);self.assertEqual(f.r.cooldowns[QISHA],100.26+15)
 def test_actual_pojun_second_hit_reduces_ruyan_preparation_two_seconds(self):
  h,f,e,r,tx,rx=self.ready(18);before=e.state['career_semantics']['4']['counters']['ruyan_ready_at']
  self.cast(f,e,POJUN);h.step(f);h.step(f,.30001)
  self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before)
  h.step(f,.30001);self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before-2)
 def test_qisha_periodic_store_failure_rolls_back_hp_rng_budget_then_retry_once(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);h.step(f);raw=f.skills.poll_replies()
  import native_career_tangmen_owned_channel as owned
  service=owned._service(e,root=QISHA)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),service.done));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Linghua tick Store')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.boss,f.r.rng.getstate(),service.done),before)
  self.assertEqual(f.store.path.read_bytes(),disk);f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw)
  f.r.accepted(retry);self.assertEqual(len(h.hits(f,QISHA)),2)
  after=copy.deepcopy((e.state,f.effect.powers,f.r.boss,service.done));f.r.accepted(retry)
  self.assertEqual((e.state,f.effect.powers,f.r.boss,service.done),after)
 def test_qisha_no_catchup_and_expiry_drops_prepared_but_unpaid_tick(self):
  h,f,e,r,tx,rx=self.ready();at=f.clock();self.cast(f,e,QISHA);h.step(f);h.step(f,9)
  self.assertEqual(len(h.hits(f,QISHA)),2)
  f.clock.now=at+9.5;raw=f.skills.poll_replies();before=f.r.boss['hp'];f.clock.now=at+10.001
  self.assertEqual(f.r.accepted(raw),[]);self.assertEqual(f.r.boss['hp'],before)
  h.step(f,1);self.assertEqual(len(h.hits(f,QISHA)),2)
 def test_pojun_interrupted_before_first_stage_keeps_original_charge(self):
  h,f,e,r,tx,rx=self.ready(18);at=f.clock();self.cast(f,e,POJUN);self.cast(f,e,14119001,901)
  h.step(f,.1);self.assertEqual(h.hits(f,POJUN),[])
  h.step(f,.20001);self.assertEqual(len(h.hits(f,POJUN)),1)
 def test_star_expiry_cannot_be_reused_by_next_cast_or_extended_after_payment(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,14101001,899);h.step(f,.1)
  until=e.state['career_semantics']['4']['statuses']['linghua_star']['until'];f.clock.now=until+.01
  self.cast(f,e,QISHA);self.assertFalse(e.state['career_semantics']['4']['statuses']['linghua:'+str(QISHA)]['star'])
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);h.step(f);self.cast(f,e,14101001,901);h.step(f,.10001)
  self.assertFalse(e.state['career_semantics']['4']['statuses']['linghua:'+str(QISHA)]['star'])
 def test_separation_revokes_dedicated_budget_and_removed_roots_stay_unlearned_until_then(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);h.step(f);h.step(f)
  p=quote(dict(actor_id=e.actor,career=4,level=200),e.profile,
   dict(version=1,selected_serial=5,backup=[]),dict(action='separate',serial=5,op=1))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile;before=f.r.boss['hp'];h.step(f,.2)
  self.assertEqual(f.r.boss['hp'],before);self.assertNotIn(QISHA,e.data['entries'])
  self.assertTrue({14103001,14113001}<=set(e.profile['skills']))
 def test_pojun_guard_filter_keeps_original_resource_and_requires_actual_placed_source(self):
  h,f,e,r,tx,rx=self.ready(18);original=copy.deepcopy(e.row(POJUN));self.cast(f,e,POJUN)
  self.assertEqual(e.row(POJUN),original)
  self.assertTrue(original['functions']['NeedsStatusFunc']['frames'])
  self.assertFalse({14103001,14113001}&set(e.profile['skills']))
 def test_xingyu_three_manual_inputs_survive_real_parallel_fusion_cast(self):
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,14101001,899);self.cast(f,e,QISHA,900)
  for _ in range(12):h.step(f,.100001)
  self.cast(f,e,14101001,901)
  for _ in range(9):h.step(f,.100001)
  self.cast(f,e,14101001,902)
  for _ in range(12):h.step(f,.100001)
  self.assertEqual(len(h.hits(f,14101001)),3)
  self.assertGreater(len(h.hits(f,QISHA)),20)
 def test_replacement_waits_for_actual_puppet_transport_then_uses_new_center(self):
  from static.world_mobs.test_world_mob_runtime import request
  from native_local_server import wire
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);h.step(f);h.step(f)
  x,y,z,l=f.f.terrain.point
  raw=request(14110001,901,0,actor=e.actor,target_type=2,target_raw=struct.pack('>4i',l,x+2000,y,-999))
  self.assertIsNone(f.r.preflight(0x172,raw));self.assertEqual(f.skills.handle_request(0x172,raw),[])
  job=e._career_puppet_requests[(14110001,901)]['job']
  f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**pt,ok=True,physical_z=z,wire_z=10)for pt in job.points])
  out=f.r.accepted(e.poll());packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
  hp=f.r.boss['hp'];h.step(f,.10001);self.assertEqual(f.r.boss['hp'],hp)
  r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
  self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['position'][0],x+2000)
  h.step(f,.10001);self.assertEqual(f.r.boss['hp'],hp)
 def test_expired_star_quote_cannot_be_paid_after_its_deadline(self):
  import native_career_cast_bridge as bridge
  h,f,e,r,tx,rx=self.ready();self.cast(f,e,14101001,899);h.step(f,.1)
  until=e.state['career_semantics']['4']['statuses']['linghua_star']['until'];original=bridge.prepare_commit
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns))
  def expire(*args,**kw):f.clock.now=until+.01;return original(*args,**kw)
  with patch.object(bridge,'prepare_commit',expire):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertIn('Xingyu source expired',e.last_result['reason'])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)


class TangmenFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):channels.TangmenChannelTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=5):
  h=channels.TangmenChannelTests();self.addCleanup(h.doCleanups)
  p=quote(dict(actor_id=281475032260659,career=4,level=200),project(self.profiles[4]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f,w,e,r,tx,rx=h.public(profile=p)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  return h,f,w,e,r,tx,rx
 def cast(self,f,e,root,flow=900):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
 def step(self,f,w,seconds=0):
  f.f.clock.now+=seconds;return w.accepted(f.skills.poll_replies())
 def hits(self,f,root):return [v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def place(self,w,actor,x,y=1000,layer=0):
  w.state['mobs'][actor].update(physical_position=(x,y,1000,layer),wire_position=(x,y,500,layer))
 def test_qisha_actual_puppet_center_original1000cm_boundary_and_layer(self):
  for outside,layer,count in((0,0,2),(1,0,1),(0,1,1)):
   h,f,w,e,r,tx,rx=self.ready();a,b=sorted(w.state['mobs']);self.place(w,a,2400);self.place(w,b,2500+outside,layer=layer)
   self.cast(f,e,QISHA);self.step(f,w);self.step(f,w)
   self.assertEqual(len(self.hits(f,QISHA)),count*2,f.events[-6:])
   self.assertEqual({v['actor']for v in self.hits(f,QISHA)},{a,b}if count==2 else{a})
 def test_qisha_first_multiple_has_no_singleton_boost_and_periodic_rechecks_generation(self):
  import native_career_phase_bridge as phase
  h,f,w,e,r,tx,rx=self.ready();a,b=sorted(w.state['mobs']);seen=[];real=phase.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append(m.damage_factor);return m
  with patch.object(phase,'bind_math',capture):self.cast(f,e,QISHA);self.step(f,w)
  self.assertEqual(seen[-2:],[1,1]);w.state['mobs'][b]['generation']+=1
  hp=w.state['mobs'][b]['hp'];self.step(f,w);self.step(f,w,.10001)
  self.assertEqual(w.state['mobs'][b]['hp'],hp);self.assertEqual([v['actor']for v in self.hits(f,QISHA)[2:]],[a,a])
 def test_pojun_second_two_actual_hits_reduce_four_seconds_once(self):
  h,f,w,e,r,tx,rx=self.ready(18);before=e.state['career_semantics']['4']['counters']['ruyan_ready_at']
  self.cast(f,e,POJUN);self.step(f,w);self.step(f,w,.30001)
  self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before)
  f.f.clock.now+=.30001;raw=f.skills.poll_replies();w.accepted(raw)
  self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before-4)
  self.assertEqual(len(self.hits(f,POJUN)),4)
  w.accepted(raw);self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before-4)
 def test_pojun_second_whiff_has_no_ruyan_discount(self):
  h,f,w,e,r,tx,rx=self.ready(18);before=e.state['career_semantics']['4']['counters']['ruyan_ready_at']
  self.cast(f,e,POJUN);self.step(f,w);self.step(f,w,.30001)
  for actor in w.state['mobs']:self.place(w,actor,5000)
  self.step(f,w,.30001);self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],before)
  self.assertEqual(len(self.hits(f,POJUN)),2)
 def test_periodic_public_store_failure_rolls_back_entire_batch_then_retry_once(self):
  h,f,w,e,r,tx,rx=self.ready();self.cast(f,e,QISHA);self.step(f,w)
  raw=f.skills.poll_replies();before=copy.deepcopy((w.state,e.state,w.store.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  from battle_state_protocol import build_battle_state_sync
  self.assertTrue(any(k=='world_mob_hit' and v['damage']>0 for k,v in f.events))
  with patch.object(w.store,'_commit',side_effect=OSError('Linghua public Store')) as save:
   self.assertEqual(w.accepted(raw),[build_battle_state_sync(e.actor,2)])
   save.assert_called_once()
  self.assertEqual((w.state,e.state,w.store.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();w.accepted(retry);self.assertEqual(len(self.hits(f,QISHA)),4)
  after=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));w.accepted(retry)
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),after)
 def test_parallel_first_blast_counts_successful_hits_not_range_candidates(self):
  import native_career_tangmen_owned_channel as owned,world_mob_combat as combat
  from dataclasses import replace
  h,f,w,e,r,tx,rx=self.ready();a,b=sorted(w.state['mobs']);self.cast(f,e,QISHA);self.cast(f,e,14119001,901)
  original=combat._mob;math=owned.bind_math;seen=[]
  def mob(row,context,**kw):
   c=original(row,context,**kw)
   return replace(c,stats=replace(c.stats,evasion_rate=100))if c.actor_id==b else c
  def bind(v,**kw):
   m=math(v,**kw)
   if kw['root']==QISHA:seen.append((kw['target'],m.damage_factor))
   return m
  with patch.object(combat,'_mob',mob),patch.object(owned,'bind_math',bind):self.step(f,w)
  hits=self.hits(f,QISHA);self.assertEqual(len(hits),2);self.assertEqual(sum(v['damage']>0 for v in hits),1)
  self.assertEqual(seen[-2:],[(a,2),(b,2)])
 def test_fusion_first_lethal_commits_single_existing_death_and_no_future_corpse_damage(self):
  h,f,w,e,r,tx,rx=self.ready();a,b=sorted(w.state['mobs'])
  for actor in(a,b):w.state['mobs'][actor]['hp']=(1,700000)
  self.cast(f,e,QISHA);self.step(f,w);self.step(f,w);self.step(f,w,.1)
  hits=self.hits(f,QISHA);self.assertEqual(len(hits),2);self.assertTrue(all(v['killed']for v in hits))
  self.assertTrue(all(w.state['mobs'][actor]['hp'][0]==0 for actor in(a,b)))


if __name__=='__main__':unittest.main()
