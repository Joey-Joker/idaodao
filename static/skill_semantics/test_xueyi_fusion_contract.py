"""双翼残痕正式融合、真实妹妹terrain/Store/socket交付与命中。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.skill_semantics import test_career_sister_production as sister_fixture
from static.skill_semantics import test_career_sister_combat_production as combat_fixture
from native_career_tick_owner import prepare,commit
from native_local_server import wire

QISHA=11144068;POJUN=11144070


class XueyiFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):sister_fixture.ProductionTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=12,groups=()):
  h=sister_fixture.ProductionTests();self.addCleanup(h.doCleanups);h.profiles=copy.deepcopy(self.profiles)
  p=project(h.profiles[11])
  if groups:
   from native_career_enhancements import enhance_profile
   from native_knack_effects import expand_groups
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)));p=enhance_profile(p)
  h.profiles[11]=quote(dict(actor_id=sister_fixture.audit.ACTOR,career=11,level=200),p,{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  return h.ready()
 route=combat_fixture.SisterCombatProductionTests.route
 hits=combat_fixture.SisterCombatProductionTests.hits
 def summon(self,serial=12,groups=()):
  f,e,r,tx,rx=self.ready(serial,groups);root=QISHA if serial==12 else POJUN
  self.route(f,e,root,711);self.assertTrue(e.last_result.get('pending_ground'),e.last_result)
  job=e._career_sister_requests[(root,711)]['job']
  f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
  out=f.r.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result)
  packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0x58d)
  self.assertFalse(r.service.augment(dict(scope=e.scope))['sister']['exists'])
  self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(16384),wire(packet));commit(prepare(e))
  self.assertTrue(r.service.augment(dict(scope=e.scope))['sister']['exists']);return f,e,r,tx,rx
 def test_both_fusions_summon_own_actual_source_without_old_skill_or_player_damage(self):
  for serial,root in((12,QISHA),(25,POJUN)):
   f,e,r,tx,rx=self.summon(serial);entity=r.service.ledger()['entity']
   self.assertEqual(entity['parent_cast'],f'{root}:1:711');self.assertEqual(entity['source_root'],root)
   self.assertFalse({11141068,11141022}&set(e.profile['skills']));self.assertFalse(e.handles(11141022))
   self.assertEqual(f.r.boss['hp'][0],700000)
 def source(self,serial=12,root=11141018,groups=(),wound=False):
  import math
  f,e,r,tx,rx=self.summon(serial,groups);f.effect.powers[9]=(0,100);f.effect.powers[10]=(30 if root==11141037 else 0,100);f.r.rng.seed(1)
  if root==11141070:
   f.effect.powers[4]=(1000,1000);draft=copy.deepcopy(f.store.state);draft.powers[4]=(1000,1000);f.store._commit(draft)
  if wound:
   x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+300,y,z,l);old=r.service.ledger()['entity']['hp'][0]
   f.r._attack(f.f.terrain.point);self.assertLess(r.service.ledger()['entity']['hp'][0],old)
  f.clock.advance(.26);self.route(f,e,root,714,target=f.r.boss['actor'],direction=math.pi)
  self.assertTrue(e.last_result['accepted'],e.last_result);raw=None
  for _ in range(15):
   raw=next((p for p in f.skills.poll_replies()if(e.authorize(p)or{}).get('kind')=='default'),None)
   if raw:break
   f.clock.advance(.1)
  self.assertIsNotNone(raw);return f,e,r,raw
 def test_actual_coattack_qisha_2point8_and_real_npc_wound_heals_in_same_store(self):
  import native_career_sister_combat as combat
  f,e,r,raw=self.source(wound=True);entity=r.service.ledger()['entity'];hp=entity['hp'];before=f.store.state.powers[0]
  observed=[];real=combat.quote_attack
  def quote(*args,**kw):observed.append(kw['career_modifiers'].damage_factor);return real(*args,**kw)
  with patch.object(combat,'quote_attack',quote),patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw])
  self.assertEqual(saves.call_count,1);self.assertEqual(observed,[2.8]);self.assertEqual(len(self.hits(out)),2)
  self.assertEqual(r.service.ledger()['entity']['hp'],(min(hp[1],hp[0]+max(1,hp[1]//100)),hp[1]))
  self.assertEqual(f.store.state.powers[0],before);self.assertEqual(f.effect.powers[10],(10,100))
 def test_actual_shuangsheng_is_separate_from_wing_keeps_cd_launch_and_qisha_heal(self):
  import native_career_phase_bridge as bridge
  for serial,factor in((12,2.8),(25,1.)):
   f,e,r,raw=self.source(serial,root=11141037,wound=True);entity=r.service.ledger()['entity'];hp=entity['hp'];seen=[];real=bridge.bind_math
   def bind(v,**kw):m=real(v,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',bind):out=f.r.accepted([raw])
   self.assertEqual(set(seen),{factor});self.assertEqual([h['actor']for h in self.hits(out)],[entity['actor']],f.events[-8:])
   self.assertAlmostEqual(f.r.cooldowns[11141037],100.26+35)
   self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'knockup')
   self.assertEqual(r.service.ledger()['entity']['hp'][0],min(hp[1],hp[0]+max(1,hp[1]//100))if serial==12 else hp[0])
 def test_qisha_heal_damage_and_shadow_rollback_then_retry_once(self):
  f,e,r,raw=self.source(wound=True);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('Shuangyi shared Store')):out=f.r.accepted([raw])
  self.assertFalse(self.hits(out));self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before)
  f.clock.advance(.31);out=f.r.accepted([raw]);self.assertEqual(len(self.hits(out)),2)
  after=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),after)
 def test_actual_recall_qisha_ready_immediately_pojun_still_thirty_seconds(self):
  for serial,root,rest in((12,QISHA,0),(25,POJUN,30)):
   f,e,r,tx,rx=self.summon(serial);f.clock.advance(35.1);self.route(f,e,11141006,712)
   self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIsNone(r.service.ledger()['entity'])
   self.assertAlmostEqual(r.service.ledger()['ready_at'],f.clock()+rest)
   packet=r.service.pending_outbox()[0];self.assertTrue(r.send_owned_response(tx,packet));rx.recv(16384);commit(prepare(e))
   f.clock.advance(1);commit(prepare(e));self.route(f,e,root,713)
   if rest:self.assertFalse(e.last_result.get('accepted',False));self.assertIn('rest',e.last_result['reason'])
   else:self.assertTrue(e.last_result.get('pending_ground'),e.last_result)
 def test_original_ground_must_bind_selected_fusion_root_and_failed_store_keeps_absent(self):
  f,e,r,tx,rx=self.ready();self.route(f,e,QISHA,711);job=e._career_sister_requests[(QISHA,711)]['job']
  self.assertEqual(job.root,QISHA);f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('Shuangyi summon Store')):f.r.accepted(e.poll())
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers),before)
  self.assertIsNone(r.service.ledger()['entity']);self.assertFalse(r.service.pending_outbox())
 def test_actual_huameng_six_pulses_sync_real_sister_and_qisha_factor(self):
  import native_career_sister_combat as combat
  for serial,factor in((12,8.4),(25,3.)):
   f,e,r,raw=self.source(serial,root=11141032);actor=r.service.ledger()['entity']['actor'];seen=[];real=combat.quote_attack
   def capture(*args,**kw):seen.append(kw['career_modifiers'].damage_factor);return real(*args,**kw)
   with patch.object(combat,'quote_attack',capture):
    packets=f.r.accepted([raw])
    for _ in range(5):f.clock.advance(.50001);packets.extend(f.r.accepted(f.skills.poll_replies()))
   self.assertEqual(len(seen),6,f.events[-8:]);self.assertTrue(all(abs(v-factor)<1e-8 for v in seen))
   synchronous=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==11141032]
   self.assertEqual(len([h for h in self.hits(synchronous)if h['actor']==actor]),6)
   self.assertEqual(len([h for h in self.hits(synchronous)if h['actor']==e.actor]),6)
 def test_huameng_shared_store_failure_keeps_both_hits_and_heal_then_retries_once(self):
  f,e,r,raw=self.source(root=11141032,wound=True);actor=r.service.ledger()['entity']['actor']
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Huameng synchronous Store')):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);packets=f.r.accepted([raw]);self.assertEqual({h['actor']for h in self.hits(packets)},{e.actor,actor})
  after=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),after)
 def test_huameng_sister_can_hit_when_target_is_outside_owner_circle(self):
  f,e,r,tx,rx=self.summon();x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+900,y,z,l);f.clock.advance(.26)
  self.route(f,e,11141032,714,target=0);self.assertTrue(e.last_result['accepted'],e.last_result);packets=f.r.accepted(f.skills.poll_replies())
  self.assertEqual([h['actor']for h in self.hits(packets)],[r.service.ledger()['entity']['actor']],f.events[-6:])
 def test_original_npc_area_quote_reduction_qisha_point2_pojun_point5(self):
  from static.skill_semantics.test_career_sister_owner import SisterOwnerTests
  for serial,factor in((12,.2),(25,.5)):
   f,e,r,tx,rx=self.summon(serial);s=r.service;hp=s.ledger()['entity']['hp'];player=f.store.state.powers[0]
   original=SisterOwnerTests.npc_quote(self,f,s);facts=dict(scope=s.scope,event_id='fusion-area-1',attacker_generation=id(f.r.boss),is_area_damage=True)
   p=s.prepare_damage(original,facts);self.assertEqual(p.applied[0]['area_multiplier'],factor)
   amount=min(hp[0],max(1,round(original['incoming_damage']*factor)))
   self.assertEqual(p.state['career_sister_owner']['entity']['hp'][0],hp[0]-amount)
   s.validate(p);f.store._commit(p.after_store_state);s.install_after_store(p,committed_store=f.store.state)
   self.assertEqual(f.store.state.powers[0],player)
 def test_pojun_active_npc_sequence_reduces_area_damage_only_inside_announced_aim(self):
  import native_all_dungeon_attacks as attacks
  for inside in (True,False):
   with self.subTest(inside=inside):
    f,e,r,tx,rx=self.summon(25);runtime=f.r;service=r.service;boss=runtime.boss
    runtime.attack_provider=attacks
    options=runtime._phase_attack_choices()
    boss['skill_index']=next(i for i,row in enumerate(options)if row['skill_id']==78965)
    x,y,z,layer=boss['physical'];position=(x+(300 if inside else -300),y,z,layer)
    f.f.terrain.point=position;runtime.rng.seed(1)
    self.assertTrue(runtime._attack(position));job=boss['battle_sequence']
    self.assertEqual(job['stages'][job['index']]['skill_id'],78966)
    f.clock.advance(boss['next_attack']-f.clock()+.001)
    hp=service.ledger()['entity']['hp'][0];player=f.store.state.powers[0]
    with patch.object(service,'prepare_damage',wraps=service.prepare_damage)as quote,patch.object(f.store,'_commit',wraps=f.store._commit)as save:
     self.assertTrue(runtime._attack(position))
    self.assertEqual(save.call_count,1);self.assertEqual(job['index'],1)
    if inside:
     quote.assert_called_once();amount=quote.call_args.args[0]['incoming_damage'];self.assertGreater(amount,1)
     self.assertEqual(service.ledger()['entity']['hp'][0],hp-max(1,round(amount*.5)))
     self.assertEqual(f.store.state.powers[0],player)
    else:
     quote.assert_not_called();self.assertEqual(service.ledger()['entity']['hp'][0],hp)
     self.assertLess(f.store.state.powers[0][0],player[0])
 def test_old_summon_qisha_does_not_double_fusion_sister_bonus(self):
  import native_career_sister_combat as combat
  f,e,r,raw=self.source(groups=(11241042,));self.assertNotIn('birth_qisha',e.state['career_semantics']['11']['counters']);values=[];real=combat.quote_attack
  def capture(*args,**kw):values.append(kw['career_modifiers'].damage_factor);return real(*args,**kw)
  with patch.object(combat,'quote_attack',capture):f.r.accepted([raw])
  self.assertEqual(values,[2.8])
 def test_fusion_landing_gather_waits_original_ground_and_uses_actual_new_root(self):
  f,e,r,tx,rx=self.summon();x,y,z,l=f.r.boss['wire'];f.r.boss['wire']=(x,y,500,l)
  f.clock.advance(1.01);pending=prepare(e);self.assertIsNone(pending)
  from native_career_target_motion_bridge import ATTR
  jobs=[row['pending']for b in getattr(e,ATTR,{}).values()for row in b.rows.values()if row.get('pending')]
  self.assertTrue(jobs)
  for job in jobs:
   self.assertEqual({a['source_root']for a in job.job.authority.actions},{QISHA})
   for q in job.job.requests:
    if q.ticket:f.f.terrain.results[q.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=q.target.physical[2],wire_z=500,z_factor=2)for p in q.points])
  f.clock.advance(.05);p=prepare(e);self.assertIsNotNone(p);self.assertIsNotNone(p.xueyi_motion);commit(p)
  self.assertNotIn('summon_pending',e.state['career_semantics']['11']['counters'])
  self.assertFalse([v for k,v in f.events if k=='career_target_motion_unexecuted'])
 def test_huameng_sister_finisher_uses_original_death_reward_once(self):
  f,e,r,raw=self.source(root=11141032);packets=f.r.accepted([raw]);owner_hit=next(h for h in self.hits(packets)if h['actor']==e.actor)
  f,e,r,raw=self.source(root=11141032);hp=owner_hit['damage']+1;f.r.boss['hp']=(hp,700000)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,700000];f.store._commit(draft)
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as rewards:
   packets=f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(rewards.call_count,1)
   f.r.accepted([raw]);self.assertEqual(rewards.call_count,1)
  self.assertEqual(len(self.hits(packets)),2);self.assertEqual(f.store.state.travel['instance']['dead'].count(f.r.boss['actor']),1)
 def test_unchanged_shayang_has_no_fusion_huameng_coattack(self):
  f,e,r,raw=self.source(root=11141070);packets=f.r.accepted([raw]);self.assertFalse([h for h in self.hits(packets)if h['actor']!=e.actor])
 def test_separation_releases_actual_sister_and_restores_owner_weiman(self):
  f,e,r,tx,rx=self.summon();old=r.service
  p=quote(dict(actor_id=e.actor,career=11,level=200),e.profile,dict(version=1,selected_serial=12,backup=[]),dict(action='separate',serial=12,op=1))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);new=r.ensure();self.assertIsNot(new,old);self.assertIsNone(new.ledger()['entity'])
  self.assertTrue({11141022,11141068}<=set(e.profile['skills']));self.assertNotIn(QISHA,e.profile['skills'])
  with self.assertRaises(ValueError):old.augment(dict(scope=old.scope))
 def test_unsent_spawn_never_grants_sister_attack(self):
  f,e,r,tx,rx=self.ready();self.route(f,e,QISHA,711);job=e._career_sister_requests[(QISHA,711)]['job']
  f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points]);f.r.accepted(e.poll())
  self.assertIsNone(r.service.ledger()['entity']);f.clock.advance(1);before=f.r.boss['hp'];self.route(f,e,11141037,714,target=f.r.boss['actor'])
  self.assertFalse(e.last_result['accepted']);self.assertEqual(f.r.boss['hp'],before)


class XueyiFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 route=combat_fixture.SisterCombatProductionTests.route
 def ready(self):
  import socket
  from static.combat.test_entry_world import WorldEntryTests
  from native_career_sister_runtime import SisterRuntime
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills;f.r=w
  p=quote(dict(actor_id=e.actor,career=11,level=200),project(self.profiles[11]),{},dict(action='merge',serial=12,op=0))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p);f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(p['powers'])if v>0 or i in(0,1,4)});f.effect.powers[0]=(p['fight'][0],p['fight'][0]);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
  f.effect.powers[4]=(500,1000)
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  f.c.role=dict(actor_id=e.actor,career=11,model='00000002');f.c.session_nonce='shuangyi-public';f.c.world_mobs=w;f.c.dungeon=None;f.c.npcs.map_id=w.map_id
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.1);f.c.connection=tx
  r=SisterRuntime(f.c,tx,w.emit);f.c.sister_runtime=r;r.scene_loaded(w.map_id)
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000);mob['original_definition']=copy.deepcopy(mob['original_definition']);mob['original_definition']['attributes']['nMAX_HP']=700000
  self.route(f,e,QISHA,711);self.assertTrue(e.last_result.get('pending_ground'),e.last_result);job=e._career_sister_requests[(QISHA,711)]['job']
  f.f.terrain.results[job.ticket]=dict(scene=e.scope[2]if e.scope else f.c.npcs.scene,points=[dict(**p,ok=True,physical_z=1000,wire_z=500)for p in job.points])
  packets=w.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result);packet=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x58d)
  r.send_owned_response(tx,packet);rx.recv(16384);commit(prepare(e));f.f.clock.now+=.26
  return f,w,e,r,tx,rx
 def test_huameng_actual_two_targets_sister_own_circle_and_single_resource_per_pulse(self):
  from native_dungeon_packets import _cast_layout
  f,w,e,r,tx,rx=self.ready();entity=r.service.ledger()['entity'];origin=entity['position'];actors=sorted(w.state['mobs'])
  for n,actor in enumerate(actors):
   p=(origin[0]+100+n*100,origin[1],origin[2],origin[3]);w.state['mobs'][actor].update(physical_position=p,wire_position=(p[0],p[1],500,p[3]))
  self.route(f,e,11141032,714,target=0);self.assertTrue(e.last_result['accepted'],e.last_result)
  before=copy.deepcopy((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers));raw=f.skills.poll_replies()
  with patch.object(w.store,'_commit',side_effect=OSError('public synchronous batch')):w.accepted(raw)
  self.assertEqual((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  f.f.clock.now+=.31;packets=w.accepted(raw)
  sibling=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[16:24],'big')==entity['actor']and 37 in _cast_layout(p)[3]]
  self.assertEqual(len(sibling),2,f.events[-8:]);self.assertEqual({a for p in sibling for a in _cast_layout(p)[0]},set(actors))
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]<700000 for a in actors))
  self.assertEqual(f.effect.powers[9],(10,100));self.assertEqual(f.effect.powers[10],(20,100))
  after=copy.deepcopy((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers));w.accepted(raw);self.assertEqual((w.state,e.state,w.store.state,w.rng.getstate(),f.effect.powers),after)


if __name__=='__main__':unittest.main()
