"""正式文心选择、正常172和原Store事务；真实存档不参与。"""
import copy,math,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route,pump
import native_fusion as fusion

QISHA=15322441;POJUN=15322450


class FusionContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=7,groups=()):
  p=project(self.profiles[2])
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
  p=fusion.quote(dict(actor_id=fixture.ACTOR,career=2,level=200),p,{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,z/2,l))
  return f,e
 def cast(self,f,e,root,flow):
  route(f,root,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.last_result['flow'],flow)
 def statuses(self,e):return e.state['career_semantics']['2']['statuses']
 def test_qisha_actual_entry_full_rage_and_forty_second_state(self):
  f,e=self.ready();maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  self.cast(f,e,QISHA,900)
  self.assertEqual(f.effect.powers[9],(maximum,maximum))
  self.assertEqual(self.statuses(e)['backwater']['until'],140)
  self.assertEqual(f.r.cooldowns[QISHA],160)
  self.assertFalse({15310001,15311001}&set(e.profile['skills']))
  self.assertEqual({QISHA,POJUN}&set(e.data['entries']),{QISHA})
 def test_qisha_second_only_once_preserves_own_cd_and_resources(self):
  f,e=self.ready();self.cast(f,e,QISHA,900);pump(f,.8)
  maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  deadline=f.r.cooldowns[QISHA];self.cast(f,e,QISHA,901)
  self.assertEqual(self.statuses(e)['no_control']['until'],f.clock()+4)
  self.assertEqual(f.r.cooldowns[QISHA],deadline);self.assertEqual(f.effect.powers[9],(0,maximum))
  self.assertEqual(self.statuses(e)['backwater']['until'],140)
  pump(f,.8);route(f,QISHA,902)
  self.assertTrue(any(k=='dungeon_cast_rejected'and v['flow']==902 and v['reason']=='cooldown'for k,v in f.events))
 def test_initial_store_failure_has_no_state_resources_or_cd_change(self):
  f,e=self.ready();maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Longgang initial Store')):route(f,QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
 def test_qisha_actual_dragon_discount_blood_floor_and_hit_rage_lock(self):
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  for ratio in(.2,.199):
   f,e=self.ready();self.cast(f,e,QISHA,900);pump(f,.8)
   hpmax=f.effect.powers[0][1];hp=math.ceil(hpmax*ratio)if ratio==.2 else int(hpmax*ratio)
   CurrentDescriptionTests().powers(f,{0:(hp,hpmax)})
   rage=f.effect.powers[9];self.cast(f,e,15303001,901);pump(f,.81)
   self.assertEqual(f.effect.powers[9][0],rage[0]-math.ceil(rage[1]*.15))
   self.assertEqual(f.effect.powers[0][0],hp-(hpmax*15//1000 if hp*5>=hpmax else 0))
   value=f.effect.powers[9];self.cast(f,e,15306001,902);pump(f,.81)
   self.assertEqual(f.effect.powers[9],value)
 def test_qisha_actual_outgoing_incoming_and_no_old_backwater_overlap(self):
  import native_career_phase_bridge as bridge
  from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
  for groups in((),(15311001,),(15311101,)):
   f,e=self.ready(groups=groups);self.cast(f,e,QISHA,900);pump(f,.8);seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,15308001,901);pump(f,1)
   self.assertEqual(set(seen),{1.2});rage=f.effect.powers[9];f.clock.now=102.1
   q=CurrentDescriptionTests().attack(f,e)
   self.assertEqual(q.damage_remaining,int(q.original_damage*.9));self.assertEqual(f.effect.powers[9],rage)
 def test_qisha_actual_cd_rules_and_no_unwritten_sky_instant(self):
  from native_skill_cooldowns import binding
  for root,factor in((15308001,.8),(15303001,.48),(15307001,.48)):
   f,e=self.ready();self.cast(f,e,QISHA,900);pump(f,.8);at=f.clock();self.cast(f,e,root,901)
   key=(binding(root)or{}).get('cd_id',root)
   self.assertAlmostEqual(f.r.cooldowns[key]-at,e.row(root)['cdLength']/1000*factor)
   if root==15307001:self.assertEqual(e.pending['plan']['stages'][0]['delay'],800)
 def test_pojun_actual_landing_damage_five_seconds_and_second_no_damage_replay(self):
  f,e=self.ready(20);maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  hp=f.r.boss['hp'];self.cast(f,e,POJUN,900)
  self.assertEqual(f.effect.powers[9],(maximum,maximum));self.assertEqual(f.r.cooldowns[POJUN],190)
  self.assertNotIn('backwater',self.statuses(e));pump(f,1)
  self.assertGreater(self.statuses(e)['backwater']['until'],105)
  self.assertLess(f.r.boss['hp'][0],hp[0],f.events[-8:])
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppress')
  hp=f.r.boss['hp'];self.cast(f,e,POJUN,901);pump(f,1)
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.r.cooldowns[POJUN],190)
  self.assertEqual(self.statuses(e)['no_control']['source'],POJUN)
 def test_pojun_skill_hit_can_regain_rage_and_sky_is_instant(self):
  f,e=self.ready(20);self.cast(f,e,POJUN,900);pump(f,.8)
  maximum=f.effect.powers[9][1];f.effect.powers[9]=(0,maximum)
  self.cast(f,e,15306001,901);pump(f,.81);self.assertEqual(f.effect.powers[9][0],maximum*2//100)
  self.cast(f,e,15307001,902);self.assertEqual(e.pending['plan']['stages'][0]['delay'],0)
 def test_pojun_cloud_manual_input_uses_two_paid_stage_hits(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready(20);self.cast(f,e,POJUN,900);pump(f,.8);seen=[];real=bridge.bind_math
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x-100,y,z,l),wire=(x-100,y,z/2,l))
  def capture(values,**kw):
   m=real(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):
   self.cast(f,e,15301001,901);pump(f,.8)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==15301001]
  self.assertEqual(len(hits),2,f.events[-8:]);self.assertEqual(set(seen),{.75})
  self.assertEqual(self.statuses(e)['cloud_combo']['index'],1)
 def test_pojun_all_five_manual_cloud_inputs_keep_distinct_two_hit_budgets(self):
  f,e=self.ready(20);self.cast(f,e,POJUN,900);pump(f,.8);children=[]
  for i in range(5):
   self.cast(f,e,15301001,901+i);children.append([s['skill']for s in e.pending['plan']['stages']]);pump(f,1.6 if i==4 else .8)
  original=e.row(15301001)['subSkills']['values']
  self.assertEqual(children,[[r,r]for r in original])
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==15301001]
  self.assertEqual(len(hits),10);self.assertNotIn('cloud_combo',self.statuses(e))
 def test_pojun_actual_kuanglong_seventy_percent_and_guard_does_not_extend(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready(20);self.cast(f,e,POJUN,900);pump(f,.8);seen=[];real=bridge.bind_math
  def capture(values,**kw):
   m=real(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,15309001,901);pump(f,1.1)
  self.assertEqual(set(seen),{1.7})
  self.cast(f,e,POJUN,902);deadline=self.statuses(e)['no_control']['until'];pump(f,.8)
  self.cast(f,e,15303001,903);pump(f,.8)
  self.assertEqual(self.statuses(e)['no_control']['until'],deadline)
 def test_second_store_failure_keeps_lease_then_success_and_expiry_rejects(self):
  for serial,root in((7,QISHA),(20,POJUN)):
   f,e=self.ready(serial);self.cast(f,e,root,900);pump(f,.8)
   before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
   with patch.object(f.store,'_commit',side_effect=OSError('Longgang second Store')):route(f,root,901)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.cooldowns),before)
   self.assertEqual(f.store.path.read_bytes(),disk);self.cast(f,e,root,902)
   f,e=self.ready(serial);self.cast(f,e,root,900);pump(f,.8)
   f.clock.now=self.statuses(e)['longgang_second']['until']+.01;route(f,root,901)
   self.assertTrue(any(k=='dungeon_cast_rejected'and v['flow']==901 and v['reason']=='cooldown'for k,v in f.events))
 def test_fusion_separation_clears_state_and_restores_original_roots(self):
  for serial,root in((7,QISHA),(20,POJUN)):
   f,e=self.ready(serial);self.cast(f,e,root,900);pump(f,.8)
   p=fusion.quote(dict(actor_id=e.actor,career=2,level=200),e.profile,
    dict(version=1,selected_serial=serial,backup=[]),dict(action='separate',serial=serial,op=1))['prepared_profile']
   f.skills.update_profile(p);f.c.profile=e.profile
   self.assertFalse({QISHA,POJUN}&set(e.data['entries']))
   self.assertTrue({15310001,15311001}<=set(e.profile['skills']))
   self.assertFalse((e.state or{}).get('career_semantics',{}).get('2',{}).get('statuses',{}))


class FusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  ShenweiDescriptionTests.setUpClass();cls.profiles=load_profiles(200)
 def world(self):
  from static.skill_semantics.test_shenwei_description_contract import ShenweiDescriptionTests
  f,w,e=ShenweiDescriptionTests.public(self)
  p=fusion.quote(dict(actor_id=e.actor,career=2,level=200),project(self.profiles[2]),{},
   dict(action='merge',serial=20,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0})
  state=copy.deepcopy(w.store.state);state.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(state)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  return f,w,e,sorted(w.state['mobs']),tuple(f.f.terrain.pos)
 def place(self,w,actor,origin,x,y=0,layer=None):
  p=(origin[0]+x,origin[1]+y,origin[2],origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=p,wire_position=(p[0],p[1],p[2]/2,p[3]))
 def launch(self,f,w,e,target,point=None):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(POJUN,900,target,actor=e.actor,direction=0)
  if point is not None:
   import struct
   blob=bytearray(raw);blob[38]=2;blob[39:39]=struct.pack('>4i',point[3],point[0],point[1],987654321)
   struct.pack_into('>I',blob,0,len(blob));raw=bytes(blob)
  pre=w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
  f.f.clock.now+=.03;w.accepted(f.skills.poll_replies())
  f.f.clock.now+=.41;raw=f.skills.poll_replies();w.accepted(raw)
  b=e._career_motion_bridge;job=next(iter(b.rows.values()))['pending'].job
  return raw,job
 def ground(self,f,e,job):
  f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**pt,ok=True,
   physical_z=job.begin['physical_position'][2],wire_z=job.begin['position'][2],z_factor=2)for pt in job.points])
 def hits(self,f):return [v for k,v in f.events if k=='world_mob_hit'and v['spell']==POJUN]
 def test_landing_uses_ground_endpoint_radius_layer_and_generation(self):
  for mode in('boundary','layer','generation'):
   f,w,e,actors,origin=self.world();a,b,c=actors
   self.place(w,a,origin,500);self.place(w,b,origin,1500);self.place(w,c,origin,1501)
   raw,job=self.launch(f,w,e,a);before={a:w.state['mobs'][a]['hp']for a in actors}
   self.assertEqual(self.hits(f),[]);self.assertNotIn('backwater',e.state['career_semantics']['2']['statuses'])
   if mode=='layer':self.place(w,b,origin,1500,layer=origin[3]+1)
   if mode=='generation':w.state['mobs'][b]['generation']+=1
   self.ground(f,e,job);w.accepted(f.skills.poll_replies())
   self.assertEqual({v['actor']for v in self.hits(f)},{a,b}if mode=='boundary'else{a},f.events[-6:])
   self.assertEqual(w.state['mobs'][c]['hp'],before[c]);self.assertEqual(e.state['career_semantics']['2']['statuses']['backwater']['until'],f.f.clock()+5)
 def test_failed_landing_store_rolls_back_damage_motion_rng_and_buff_then_retry_once(self):
  f,w,e,actors,origin=self.world();raw,job=self.launch(f,w,e,actors[0]);self.ground(f,e,job)
  before=copy.deepcopy((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate(),f.skills.movement.position));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Longgang landing Store')):w.accepted(f.skills.poll_replies())
  self.assertEqual((e.state,w.state,w.store.state,f.effect.powers,w.rng.getstate(),f.skills.movement.position),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.assertEqual(self.hits(f),[])
  f.f.clock.now+=.31;retry=f.skills.poll_replies();w.accepted(retry)
  self.assertEqual({v['actor']for v in self.hits(f)},set(actors),f.events[-6:])
  after=copy.deepcopy((e.state,w.state,f.effect.powers,w.rng.getstate()));w.accepted(retry)
  self.assertEqual((e.state,w.state,f.effect.powers,w.rng.getstate()),after)
 def test_no_target_at_completed_landing_still_gets_five_seconds(self):
  f,w,e,actors,origin=self.world()
  # 真实type2选择空地，encodedZ故意不同；高度只由实际地形回包确定。
  raw,job=self.launch(f,w,e,0,(origin[0]+2400,*origin[1:]));self.ground(f,e,job)
  w.accepted(f.skills.poll_replies())
  self.assertEqual(self.hits(f),[])
  self.assertEqual(e.state['career_semantics']['2']['statuses']['backwater']['until'],f.f.clock()+5)
 def test_type2_point_boundary_and_failed_ground_do_not_grant_landing_state(self):
  from static.world_mobs.test_world_mob_runtime import request
  import struct
  for distance,layer in((2501,0),(500,1)):
   f,w,e,actors,origin=self.world();blob=bytearray(request(POJUN,900,0,actor=e.actor,direction=0));blob[38]=2
   blob[39:39]=struct.pack('>4i',layer,origin[0]+distance,origin[1],0);struct.pack_into('>I',blob,0,len(blob));raw=bytes(blob)
   before=copy.deepcopy((e.state,w.store.state,w.cooldowns,f.effect.powers));w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,w.cooldowns,f.effect.powers),before)
  f,w,e,actors,origin=self.world();raw,job=self.launch(f,w,e,0,(origin[0]+2500,*origin[1:]))
  self.ground(f,e,job);f.f.terrain.results[job.ticket]['points'][-1]['ok']=False
  before=copy.deepcopy((w.state,w.store.state,f.effect.powers));w.accepted(f.skills.poll_replies())
  self.assertEqual((w.state,w.store.state,f.effect.powers),before)
  self.assertNotIn('backwater',e.state['career_semantics']['2']['statuses'])
  self.assertTrue(e._career_motion_bridge.failures)
 def test_qisha_public_paid_source_can_publish_without_private_created_field(self):
  from native_shenwei_team_source import _own
  from native_entry_world import snapshot
  f,w,e,actors,origin=self.world()
  separated=fusion.quote(dict(actor_id=e.actor,career=2,level=200),e.profile,
   dict(version=1,selected_serial=20,backup=[]),dict(action='separate',serial=20,op=1))['prepared_profile']
  profile=fusion.quote(dict(actor_id=e.actor,career=2,level=200),separated,{},dict(action='merge',serial=7,op=0))['prepared_profile']
  f.skills.update_profile(profile);f.c.profile=e.profile;f.route(QISHA,901);self.assertTrue(e.last_result['accepted'],e.last_result)
  ctx=snapshot(w,dict(spell=QISHA,flow=901,observe_only=True));ctx['now']=e.clock()
  source=_own(w,e,ctx);self.assertEqual(source['until']-source['created'],10)
 def test_learned_pojun_player_request_starts_paid_landing_without_early_transfer(self):
  import struct
  from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
  from static.world_mobs.test_world_mob_runtime import request
  player=PlayerCombatSessionTests();self.addCleanup(player.doCleanups)
  player.setUp(role_level=200,careers=(2,0))
  replies=player.a.request(0x1b3b,struct.pack('>ii',20,0))
  merged=next(packet for packet in replies if int.from_bytes(packet[4:8],'big')==0x1b3c)
  self.assertEqual(struct.unpack_from('>i',merged,20)[0],0)
  player.flush(3);player.duel()
  self.assertEqual(player.a.call(lambda:player.a.e.profile['_fusion']['target']),POJUN)
  self.assertIn(POJUN,player.a.call(lambda:player.a.e.profile['skills']))
  before_a=player.a.state();before_b=player.b.state()
  before_jobs=tuple(player.service.transfers.jobs)
  commands=[];player.a.call(lambda:player.a.terrain.bind(commands.append))
  player.a.call(player.a.sample);player.b.call(player.b.sample);player.flush(2)
  raw=bytearray(request(POJUN,905,0,actor=player.a.e.actor,direction=0.))
  raw[38]=2;raw[39:39]=struct.pack('>4i',0,player.b.x,player.b.y,987654321)
  struct.pack_into('>I',raw,0,len(raw));raw=bytes(raw)
  replies=player.a.dispatch(raw);player.flush(2)
  self.assertTrue(player.a.call(lambda:player.a.e.last_result['accepted']),player.a.events[-12:])
  self.assertFalse(any(int.from_bytes(packet[4:8],'big')==0x17d for packet in replies),replies)
  self.assertEqual(tuple(player.service.transfers.jobs),before_jobs)
  after=player.b.state()
  for key in('hp','powers','file','entry','cooldowns'):
   self.assertEqual(after[key],before_b[key],(player.b.e.actor,key))
  player.advance(.44)
  before_hit_b=player.b.state()
  query=next(row['payload']for row in commands if row['type']=='npc_height_query'
             and len(row['payload']['points'])==4)
  self.assertTrue(player.a.call(lambda:player.a.terrain.receive(dict(query,kind='npc_height_result',points=[
   dict(point,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for point in query['points']]))))
  with patch.object(player.b.store,'_commit',side_effect=OSError('Longgang player landing Store')) as writer:
   player.flush(6)
   writer.assert_called()
  failed=player.b.state()
  for key in('hp','powers','file','entry','cooldowns'):
   self.assertEqual(failed[key],before_hit_b[key],(player.b.e.actor,key))
  source_failed=player.a.state()
  self.assertNotIn('backwater',source_failed['entry']['career_semantics']['2']['statuses'])
  self.assertTrue(player.a.call(lambda:player.a.c.player_combat.shenwei_pojun is not None))
  waiting=[job for job in player.service.transfers.jobs.values()
           if job.request.payload.get('source',{}).get('facts',{}).get('root')==POJUN]
  self.assertEqual(len(waiting),2)
  self.assertEqual([job.status for job in waiting],['settled','pending'])
  self.assertTrue(waiting[0].contact_verified)
  self.assertFalse(waiting[1].target_committed)
  player.now+=.26
  for owner in(player.a,player.b):owner.call(owner.sample)
  hp_changes=[];commit=player.b.store._commit
  def observe_commit(draft):
   old=player.b.store.state.powers[0][0]
   result=commit(draft)
   new=player.b.store.state.powers[0][0]
   if old!=new:hp_changes.append((old,new))
   return result
  with patch.object(player.b.store,'_commit',side_effect=observe_commit):
   player.flush(6)
  landings=[data for event,data in player.a.events if event=='player_shenwei_pojun_landing_started']
  self.assertEqual(len(landings),1,(player.a.events[-15:],commands))
  landing=landings[0]
  self.assertEqual(landing['target_count'],1,player.a.events[-12:])
  jobs=[job for job in player.service.transfers.jobs.values()
        if job.request.payload.get('source',{}).get('facts',{}).get('root')==POJUN]
  self.assertEqual(len(jobs),2,[(job.status,job.ack and job.ack.error)for job in jobs])
  self.assertTrue(all(job.status=='settled'and job.ack.accepted for job in jobs))
  self.assertEqual([job.request.payload['source']['facts']['shenwei_pojun_stage']for job in jobs],
                   ['contact','apply'])
  self.assertTrue(jobs[-1].ack.value['hit'])
  self.assertTrue(jobs[-1].target_committed)
  finished=[data for event,data in player.a.events if event=='player_shenwei_pojun_landing_finished']
  self.assertEqual(len(finished),1)
  self.assertEqual(finished[0]['hit_actors'],[player.b.e.actor])
  self.assertIsNone(player.a.call(lambda:player.a.c.player_combat.shenwei_pojun))
  backwater=player.a.state()['entry']['career_semantics']['2']['statuses']['backwater']
  self.assertAlmostEqual(backwater['until']-player.now,5)
  after=player.b.state()
  self.assertEqual(hp_changes,[(before_hit_b['hp'][0],after['hp'][0])])
  self.assertEqual(before_hit_b['hp'][0]-after['hp'][0],jobs[-1].ack.value['plan']['damage'])
  self.assertLess(after['hp'][0],before_b['hp'][0])
  saved=(after['hp'],after['entry'],after['cooldowns'])
  player.a.dispatch(raw);player.flush(3)
  replayed=player.b.state()
  self.assertEqual((replayed['hp'],replayed['entry'],replayed['cooldowns']),saved)

 def test_learned_pojun_counts_two_actual_enemy_league_receipts_once(self):
  import struct
  from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
  from static.world_mobs.test_world_mob_runtime import request
  from native_player_combat_shenwei_pojun import damage_factor
  from native_skill_cooldowns import binding
  player=PlayerCombatSessionTests();self.addCleanup(player.doCleanups)
  player.setUp(role_level=200,careers=(2,0))
  replies=player.a.request(0x1b3b,struct.pack('>ii',20,0))
  merged=next(packet for packet in replies if int.from_bytes(packet[4:8],'big')==0x1b3c)
  self.assertEqual(struct.unpack_from('>i',merged,20)[0],0)
  player.flush(3)
  from family_league import FIRST_START
  third,week,wall,_,_,_=player.prepare_league(third_is_opponent=True)
  wall[0]=week+FIRST_START
  player.advance(.5,extra=(third,))
  source_lease=player.a.c.player_combat.lease
  opponents=player.service.relations.combat_opponents(source_lease)
  self.assertEqual(len(opponents),2,(player.a.c.instance_id,player.b.c.instance_id,third.c.instance_id,
   player.service.relations._battle_side(source_lease),player.service.relations._battle_side(player.b.c.player_combat.lease),
   player.service.relations._battle_side(third.c.player_combat.lease),
   player.service.relations.peers.shown.get(source_lease.token),player.a.e.actor,player.b.e.actor,third.e.actor,
   player.a.x,player.b.x,third.x,player.a.events[-8:],player.b.events[-8:],third.events[-8:]))
  before={owner.e.actor:owner.state() for owner in(player.b,third)}
  cd=binding(POJUN);cd_id=cd['cd_id'] if cd else POJUN
  raw=bytearray(request(POJUN,906,0,actor=player.a.e.actor,direction=0.))
  raw[38]=2;raw[39:39]=struct.pack('>4i',0,player.b.x,player.b.y,987654321)
  struct.pack_into('>I',raw,0,len(raw));raw=bytes(raw)
  commands=[];player.a.call(lambda:player.a.terrain.bind(commands.append))
  player.a.call(player.a.sample);player.b.call(player.b.sample);third.call(third.sample)
  player.flush(2,extra=(third,));player.a.dispatch(raw)
  self.assertTrue(player.a.call(lambda:player.a.e.last_result['accepted']))
  paid_deadline=player.a.call(lambda:player.a.c.world_mobs.cooldowns[cd_id])
  player.flush(2,extra=(third,))
  player.advance(.44,extra=(third,))
  query=next(row['payload']for row in commands if row['type']=='npc_height_query'
             and len(row['payload']['points'])==4)
  self.assertTrue(player.a.call(lambda:player.a.terrain.receive(dict(query,kind='npc_height_result',points=[
   dict(point,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for point in query['points']]))))
  for _ in range(16):
   player.flush(extra=(third,))
   if any(name=='player_shenwei_pojun_landing_finished' and data['flow']==906 for name,data in player.a.events):break
  jobs=[job for job in player.service.transfers.jobs.values()
        if job.request.payload.get('source',{}).get('facts',{}).get('root')==POJUN]
  outcomes=[(job.status,job.error,job.ack and job.ack.error)for job in jobs]
  self.assertEqual(len(jobs),4,outcomes)
  self.assertTrue(all(job.status=='settled'and job.ack.accepted for job in jobs),outcomes)
  self.assertEqual([job.request.payload['source']['facts']['shenwei_pojun_stage']for job in jobs],
                   ['contact','contact','apply','apply'])
  self.assertEqual([job.request.payload['source']['facts']['target_player_count']for job in jobs],
                   [1,1,2,2])
  self.assertEqual([job.ack.value['source_modifiers']['damage_factor']for job in jobs[2:]],
                   [damage_factor(2)]*2)
  for owner in(player.b,third):
   after=owner.state()
   self.assertLess(after['hp'][0],before[owner.e.actor]['hp'][0])
  source=player.a.state();statuses=source['entry']['career_semantics']['2']['statuses']
  self.assertAlmostEqual(statuses['backwater']['until']-player.now,15)
  self.assertAlmostEqual(statuses['no_control']['until']-player.now,5)
  self.assertAlmostEqual(statuses['longgang_team']['until']-player.now,10)
  actual_cd=player.a.call(lambda:player.a.c.world_mobs.cooldowns[cd_id])
  self.assertAlmostEqual(actual_cd,paid_deadline-1,places=5)


if __name__=='__main__':unittest.main()
