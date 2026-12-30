"""真实妹妹58D交付、普通父命令与远端镜像源Store/ACK。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as remote
from static.skill_semantics.test_career_sister_production import ProductionTests
from static.skill_semantics.test_career_team_effects import TeamEffectTests
import native_career_tick_owner as ticks
import native_career_image_transfer as transfer


class SisterImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.RemoteImageTests.setUpClass();cls.profiles=remote.RemoteImageTests.profiles
 peer=remote.RemoteImageTests.peer
 ready=remote.RemoteImageTests.ready
 activate=remote.RemoteImageTests.activate
 packets=remote.RemoteImageTests.packets
 deliver=remote.RemoteImageTests.deliver
 raw=remote.RemoteImageTests.raw
 start_cast=remote.RemoteImageTests.start_cast
 pending_hit=remote.RemoteImageTests.pending_hit
 receive_hit=remote.RemoteImageTests.receive_hit
 def summon(self,groups=(),fusion=None):
  self.attacker_career=11;self.ready();self.deliver();f,w,e=self.target
  if groups or fusion:
   from native_career_enhancements import enhance_profile
   from native_knack_effects import expand_groups
   p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
   if fusion:
    from native_fusion import quote
    p=quote(dict(actor_id=e.actor,career=11,level=200),p,{},dict(action='merge',serial=fusion,op=0))['prepared_profile']
   w.c.profile=p;f.skills.update_profile(p)
   from native_career_sister_runtime import SisterRuntime
   w.c.sister_runtime.close();w.c.sister_runtime=SisterRuntime(w.c,w.c.connection,f.emit);w.c.sister_runtime.scene_loaded(w.c.npcs.map_id)
  runtime=w.c.sister_runtime;root=11144068 if fusion==12 else 11144070 if fusion==25 else 11141068
  ProductionTests.route(self,f,e,root,1101);job=e._career_sister_requests[(root,1101)]['job']
  w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
  out=w.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result)
  spawn=next(p for p in out if int.from_bytes(p[4:8],'big')==0x58d);runtime.send_owned_response(w.c.connection,spawn)
  self.sockets[e.actor][1].recv(16384);ticks.commit(ticks.prepare(e));self.assertTrue(runtime.service.augment(dict(scope=e.scope))['sister']['exists'])
  f.effect.powers[10]=(30,100);TeamEffectTests.advance(self,1.);return runtime.service
 def test_actual_sister_assist_hits_remote_subject_and_awards_shadow_after_ack(self):
  service=self.summon();f,w,e=self.target;local=copy.deepcopy(w.boss);hp=self.source[1].boss['hp'][0];shadow=f.effect.powers[10][0]
  pending=self.pending_hit(11141037,1102)
  self.assertTrue(pending.result['actual_remote_sister']);self.assertEqual(pending.result['caster'],service.ledger()['entity']['actor'])
  self.assertNotEqual(pending.result['caster'],e.actor);self.assertEqual(self.source[1].boss['hp'][0],hp)
  paid=f.effect.powers[10][0];self.receive_hit();out=f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e),f.events[-10:]);self.assertEqual(self.source[1].boss['hp'][0],hp-pending.result['damage'])
  self.assertEqual(w.boss,local);self.assertEqual(f.effect.powers[10][0],min(100,paid+10))
  visual=next(p for p in out if p[4:8]==b'\0\0\x01_');self.assertEqual(int.from_bytes(visual[16:24],'big'),pending.result['caster'])
 def test_sister_numeric_cap_rejects_plain_or_modified_source(self):
  import native_career_sister_image as owned
  from dataclasses import replace
  service=self.summon();pending=self.pending_hit(11141037,1103);f,w,e=self.target
  cap,_=e._remote_sister_quotes[(id(pending.phase),pending.offer['image'])]
  self.assertEqual(owned.validate_cap(cap,pending.row['id'],cap.caster,cap.target),'outgoing')
  with self.assertRaises(ValueError):owned.validate_cap(dict(actor=cap.caster.actor_id),pending.row['id'],cap.caster,cap.target)
  with self.assertRaises(ValueError):owned.validate_cap(replace(cap,revision=cap.revision+1),pending.row['id'],cap.caster,cap.target)
  from native_dungeon_damage import quote_attack,DamageRejected
  with self.assertRaises(DamageRejected):quote_attack(pending.row['id'],cap.caster,cap.target,policy='offline-dungeon-combat-v1')
 def test_inverse_waits_for_original_ground_then_same_sister_damage_and_position_delivery(self):
  service=self.summon();f,w,e=self.target;sf,sw,se=self.source
  before_position=service.ledger()['entity']['position'];hp=sw.boss['hp'][0]
  out=self.start_cast(11141045,1104);w.accepted(out or[])
  for _ in range(20):
   if e.__dict__.get('_xueyi_sister_command_jobs'):break
   TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  jobs=e._xueyi_sister_command_jobs;self.assertEqual(len(jobs),1,f.events[-8:])
  self.assertEqual(sw.boss['hp'][0],hp);self.assertFalse(transfer.blocked(e));self.assertEqual(service.ledger()['entity']['position'],before_position)
  job=next(iter(jobs.values()));g=job['points']
  w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in g])
  TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies());self.assertTrue(transfer.blocked(e),f.events[-8:])
  pending=e._remote_image_pending;self.receive_hit();out=f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],hp-pending.result['damage'])
  position=next(p for p in out if int.from_bytes(p[4:8],'big')==0xf)
  self.assertEqual(int.from_bytes(out[0][4:8],'big'),0xf)
  self.assertEqual(service.ledger()['entity']['position'],before_position)
  self.assertTrue(w.c.sister_runtime.send_owned_response(w.c.connection,position));self.sockets[e.actor][1].recv(16384)
  TeamEffectTests.advance(self,.26);ticks.commit(ticks.prepare(e))
  self.assertEqual(service.ledger()['entity']['position'],job['ready']['physical'])
  self.assertFalse(e._xueyi_sister_command_jobs)
 def inverse_pending(self,flow):
  f,w,e=self.target;out=self.start_cast(11141045,flow);w.accepted(out or[])
  for _ in range(20):
   if e.__dict__.get('_xueyi_sister_command_jobs'):break
   TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  job=next(iter(e._xueyi_sister_command_jobs.values()))
  w.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job['points']])
  TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies());self.assertTrue(transfer.blocked(e),f.events[-6:])
  return e._remote_image_pending
 def test_sender_stage_store_failure_keeps_rng_shadow_and_never_offers_damage(self):
  self.summon();f,w,e=self.target;raw=self.raw(11141037,1105);w.preflight(0x172,raw)
  w.accepted(f.skills.handle_request(0x172,raw)or[]);due=[]
  for _ in range(20):
   TeamEffectTests.advance(self,.05);due=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('kind')=='default'for p in due):break
   w.accepted(due)
  self.assertTrue(due);before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('sister image sender Store')):w.accepted(due)
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  self.assertFalse(transfer.incoming(self.source[1],self.source[2]));TeamEffectTests.advance(self,.31);w.accepted(due)
  self.assertTrue(transfer.blocked(e));self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
 def test_receiver_and_ack_failure_do_not_repeat_sister_damage_or_shadow(self):
  self.summon();pending=self.pending_hit(11141037,1106);f,w,e=self.target;sf,sw,se=self.source
  w.c.team.refresh_effects();ticks.bind(sw,se);p=ticks.prepare(se);hp=sw.boss['hp'];shadow=f.effect.powers[10]
  with patch.object(sw.store,'_commit',side_effect=OSError('sister image target Store')):
   with self.assertRaises(OSError):ticks.commit(p)
  self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10],shadow)
  ticks.commit(p);sw.c.team.refresh_effects();hp=sw.boss['hp']
  before=copy.deepcopy((w.store.state,e.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('sister image ACK Store')):f.skills.poll_replies()
  self.assertEqual((w.store.state,e.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(sw.boss['hp'],hp)
  f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10][0],shadow[0]+10)
  w.accepted([pending.raw]);self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10][0],shadow[0]+10)
 def test_actual_assist_wuqu_adds_thirty_shadow_to_original_ten_once(self):
  self.summon(groups=(11241023,));f,w,e=self.target;f.effect.powers[10]=(0,100)
  self.pending_hit(11141037,1107);self.assertEqual(f.effect.powers[10][0],0);self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(40,100))
 def test_real_sister_lethal_remote_hit_uses_original_subject_death_reward_once(self):
  self.summon();f,w,e=self.target;sf,sw,se=self.source
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects();calls=[]
  sw.reward_provider=lambda *a:calls.append(a[:2])or[];pending=self.pending_hit(11141037,1108)
  self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
  self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls),1);self.assertEqual(sw.context['dead'].count(sw.boss['actor']),1)
  w.accepted([pending.raw]);self.assertEqual(len(calls),1)
 def test_actual_fusion_qisha_multiplier_and_wounded_sister_heal(self):
  service=self.summon(fusion=12);f,w,e=self.target;entity=service.ledger()['entity'];x,y,z,l=f.f.terrain.point
  f.f.terrain.point=(x+400,y,z,l);w.rng.seed(1);old=entity['hp'];w._attack(f.f.terrain.point)
  injured=service.ledger()['entity']['hp'];self.assertLess(injured[0],old[0]);f.f.terrain.point=(x,y,z,l)
  TeamEffectTests.advance(self,.26);seen=[]
  import native_career_sister_image as sister;original=sister.quote
  def observe(p,row):seen.append(p.math.damage_factor);return original(p,row)
  with patch.object(sister,'quote',observe):self.pending_hit(11141037,1109)
  self.assertEqual(seen,[2.8]);self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
  self.assertEqual(service.ledger()['entity']['hp'][0],min(injured[1],injured[0]+max(1,injured[1]//100)))
 def test_actual_coordinator_feedback_uses_sister_caster_once(self):
  import socket
  from static.test_career_session_integration import CareerSessionTests,CANDIDATE
  from native_local_server import ReplaySession,wire
  from native_career_team_effects import snapshot
  service=self.summon();f,w,e=self.target;case=CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
  c=case.session;c.__dict__.update(vars(w.c));w.c=c;f.c=c;f.f.c=c;c.team.c=c;c.sister_runtime.c=c
  c.team.effects=lambda:snapshot(c,f.f.terrain)
  p=self.pending_hit(11141037,1110);self.receive_hit();out=w.accepted(f.skills.poll_replies())
  packet=next(v for v in out if int.from_bytes(v[4:8],'big')==0x15f)
  self.assertEqual(int.from_bytes(packet[16:24],'big'),service.ledger()['entity']['actor'])
  session=ReplaySession(CANDIDATE,[c]);self.assertTrue(session.send_owned_response(c.connection,packet))
  self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet));self.assertTrue(session.send_owned_response(c.connection,packet))
  with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(8192)
 def kill_sister(self,service):
  f,w,e=self.target;x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+500,y,z,l)
  # 明确强攻击NPC夹具，仍走原真实NPC命中/原SisterOwner致死Store。
  w.boss['row']=copy.deepcopy(w.boss['row']);attrs=w.boss['row']['original_definition']['attributes']
  for key in('nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX'):attrs[key]=10000000
  w.rng.seed(1);w._attack(f.f.terrain.point);self.assertIsNone(service.ledger()['entity'])
  w.c.team.refresh_effects()
 def test_sister_death_before_source_commit_retires_outgoing_request_without_damage(self):
  service=self.summon();p=self.pending_hit(11141037,1114);f,w,e=self.target
  self.kill_sister(service);self.assertFalse(transfer.incoming(self.source[1],self.source[2]));hp=self.source[1].boss['hp']
  TeamEffectTests.advance(self,p.offer['until']-f.clock()+.01);f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp);self.assertIsNone(service.ledger()['entity'])
 def test_sister_dies_after_committed_hit_ack_still_grants_ten_shadow_without_reviving_sister(self):
  service=self.summon();p=self.pending_hit(11141037,1115);self.receive_hit();f,w,e=self.target
  self.kill_sister(service);before=f.effect.powers[10][0];hp=self.source[1].boss['hp'];f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10][0],before+10);self.assertIsNone(service.ledger()['entity'])
  self.assertEqual(self.source[1].boss['hp'],hp)
 def test_inverse_committed_hit_after_real_sister_death_does_not_emit_old_blink(self):
  service=self.summon();p=self.inverse_pending(1116);self.receive_hit();f,w,e=self.target;self.kill_sister(service)
  before=f.effect.powers[10][0];out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
  self.assertFalse(any(v[4:8]==b'\0\0\0\x0f'for v in out));self.assertIsNone(service.ledger()['entity'])
  self.assertEqual(f.effect.powers[10][0],before+10);self.assertFalse(e._xueyi_sister_command_jobs)
 def test_inverse_wuqu_and_pojun_single_npc_keep_actual_sister_source(self):
  import native_career_sister_image as sister
  for group,factor in((11241031,1.),(11241032,1.)):
   with self.subTest(group=group):
    service=self.summon(groups=(group,));seen=[];original=sister.quote
    def observe(p,row):seen.append(p.math.damage_factor);return original(p,row)
    with patch.object(sister,'quote',observe):p=self.inverse_pending(1117)
    self.assertEqual(seen,[factor]);self.assertEqual(p.result['caster'],service.ledger()['entity']['actor'])
    self.receive_hit();self.target[0].skills.poll_replies();self.assertFalse(transfer.blocked(self.target[2]));self.doCleanups()
 def test_inverse_invalid_ground_never_damages_or_blinks(self):
  service=self.summon();f,w,e=self.target;before=copy.deepcopy((service.ledger()['entity'],w.boss,self.source[1].boss))
  out=self.start_cast(11141045,1118);w.accepted(out or[])
  for _ in range(20):
   if e.__dict__.get('_xueyi_sister_command_jobs'):break
   TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  job=next(iter(e._xueyi_sister_command_jobs.values()));w.terrain.results[job['ticket']]=dict(scene=e.scope[2],
   points=[dict(**p,ok=False,physical_z=1000,wire_z=10)for p in job['points']])
  TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies());self.assertFalse(transfer.blocked(e))
  self.assertEqual((service.ledger()['entity'],w.boss,self.source[1].boss),before)
  self.assertTrue(any(k=='xueyi_inverse_ground_rejected'for k,v in f.events))
 def test_inverse_unknown_source_facing_is_rejected_without_inventing_behind_pose(self):
  service=self.summon();f,w,e=self.target;sf,sw,se=self.source;sw.boss.pop('owned_facing_verified');sw.c.team.refresh_effects()
  self.start_cast(11141045,1119)
  for _ in range(20):TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],700000)
  self.assertTrue(any('朝向'in v.get('error','')for k,v in f.events if k=='career_description_phase_exception'))
 def test_assist_normal_numeric_range_uses_real_sister_location(self):
  service=self.summon();f,w,e=self.target;sf,sw,se=self.source
  # 原妹妹已送达在这里，姐姐移动不会把其真实攻击原点一起移动。
  entity=service.ledger()['entity'];x,y,z,l=entity['position'];f.f.terrain.point=(x+500,y,z,l)
  p=self.pending_hit(11141037,1120);self.assertEqual(p.result['caster'],entity['actor'])
  self.assertLess(p.result['distance'],700);self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
 def test_outside_original_assist_range_is_clean_whiff_without_shadow_or_quote(self):
  service=self.summon();f,w,e=self.target;x,y,z,l=service.ledger()['entity']['position'];f.f.terrain.point=(x+2000,y,z,l)
  self.start_cast(11141037,1121);before=f.effect.powers[10]
  for _ in range(20):TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'][0],700000)
  self.assertEqual(f.effect.powers[10],before);self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_inverse_qisha_local_and_two_remote_mirrors_keep_single_blink_and_shadow_reward(self):
  from static.skill_semantics.test_career_image_auto_area import AutomaticAreaTests
  service=self.summon(groups=(11241030,));third=AutomaticAreaTests.third_source(self)
  f,w,e=self.target;before=f.effect.powers[10][0];out=self.start_cast(11141045,1122);w.accepted(out or[])
  for _ in range(20):
   if e.__dict__.get('_xueyi_sister_command_jobs'):break
   for pf,pw,pe in(self.source,self.target,third):pf.clock.advance(.05);pw.c.team.refresh_effects()
   self.now+=.05;w.accepted(f.skills.poll_replies())
  job=next(iter(e._xueyi_sister_command_jobs.values()));w.terrain.results[job['ticket']]=dict(scene=e.scope[2],
    points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job['points']])
  for pf,pw,pe in(self.source,self.target,third):pf.clock.advance(.05);pw.c.team.refresh_effects()
  self.now+=.05;initial=w.accepted(f.skills.poll_replies());pendings=transfer._all_pending(e)
  self.assertEqual(len(pendings),2);self.assertLess(w.boss['hp'][0],700000);self.assertEqual(f.effect.powers[10][0],before+10)
  self.assertEqual(sum(p[4:8]==b'\0\0\0\x0f'for p in initial),1)
  for sf,sw,se in(self.source,third):
   ticks.bind(sw,se);p=ticks.prepare(se);self.assertIsNotNone(p);ticks.commit(p);sw.c.team.refresh_effects()
  outputs=[]
  for _ in range(2):outputs.extend(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10][0],before+10)
  self.assertFalse(any(p[4:8]==b'\0\0\0\x0f'for p in outputs));self.assertFalse(e._xueyi_sister_command_jobs)
  caster=service.ledger()['entity']['actor'];visuals=[p for p in initial+outputs if p[4:8]==b'\0\0\x01_']
  self.assertTrue(visuals);self.assertTrue(all(int.from_bytes(p[16:24],'big')==caster for p in visuals))


class PublicSisterImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.PublicRemoteImageTests.setUpClass();cls.profiles=remote.PublicRemoteImageTests.profiles
 def peer(self,actor,career):
  result=remote.PublicRemoteImageTests.peer(self,actor,11 if career==1 else career)
  if career==1:
   from native_career_sister_runtime import SisterRuntime
   f,w,e=result;w.c.npcs.map_id=w.map_id;w.c.sister_runtime=SisterRuntime(w.c,w.c.connection,lambda *a,**kw:f.events.append((a[0],kw)))
   w.c.sister_runtime.scene_loaded(w.map_id)
  return result
 ready=remote.PublicRemoteImageTests.ready
 packets=remote.PublicRemoteImageTests.packets
 deliver=remote.PublicRemoteImageTests.deliver
 raw=remote.PublicRemoteImageTests.raw
 start_cast=remote.PublicRemoteImageTests.start_cast
 pending_hit=remote.PublicRemoteImageTests.pending_hit
 receive_hit=remote.RemoteImageTests.receive_hit
 def test_public_real_sister_caster_uses_remote_original_hp_owner(self):
  self.ready();f,w,e=self.target;sf,sw,se=self.source;r=w.c.sister_runtime
  ProductionTests.route(self,f,e,11141068,1111);job=e._career_sister_requests[(11141068,1111)]['job']
  z=w._sample()['physical_position'][2];wirez=w._sample()['position'][2]
  w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=z,wire_z=wirez)for p in job.points])
  out=w.accepted(e.poll());spawn=next(v for v in out if v[4:8]==b'\0\0\x05\x8d')
  r.send_owned_response(w.c.connection,spawn);self.sockets[e.actor][1].recv(16384);ticks.commit(ticks.prepare(e))
  TeamEffectTests.advance(self,1.);f.effect.powers[10]=(30,100);local=copy.deepcopy(w.state['mobs'])
  p=self.pending_hit(11141037,1112);self.receive_hit();out=w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(w.state['mobs'],local)
  self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],700000-p.result['damage'])
  self.assertTrue(any(int.from_bytes(v[16:24],'big')==r.service.ledger()['entity']['actor']for v in out if v[4:8]==b'\0\0\x01_'))


if __name__=='__main__':unittest.main()
