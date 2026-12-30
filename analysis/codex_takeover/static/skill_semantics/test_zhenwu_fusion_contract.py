"""已选文心融合→正常172→同Store伤害与四点地形聚拢；临时存档。"""
import copy,struct,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from static.combat import audit_normal_skill_routes as fixture
import native_fusion as fusion
import native_zhenwu_fusion as rules
import native_career_tick_owner as tick
import native_career_target_motion_bridge as target_motion


class FusionContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=1):
  from native_career_description_gate import project
  profile=fusion.quote(dict(actor_id=fixture.ACTOR,career=0,level=200),project(self.profiles[0]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(profile);self.addCleanup(f.close)
  from native_zhenwu_shadow import CareerPuppet
  f.c.shadow=CareerPuppet(dict(actor_id=f.skills.entry_skills.actor,career=0,model='00000000'),lambda *a,**k:None)
  f.c.shadow.on_ground_sample(f.movement)
  return f,f.r,f.skills.entry_skills
 def cast(self,serial=1):
  f,r,e=self.ready(serial);root=e.profile['_fusion']['target']
  for pool in(3,9,10):f.effect.powers[pool]=(0,f.effect.powers[pool][1])
  f.route(root,901);self.assertTrue(e.last_result['accepted'],e.last_result)
  return f,r,e
 def answer(self,r,e):
  for b in getattr(e,target_motion.ATTR,{}).values():
   for row in b.rows.values():
    p=row['pending']
    for req in p.job.requests:
     if req.ticket:r.terrain.results[req.ticket]=dict(scene=p.job.authority.scope[2],
      points=[dict(**pt,ok=True,physical_z=req.target.physical[2],wire_z=req.target.physical[2]/2,z_factor=2)for pt in req.points])
 def pulse(self,r,e):
  p=tick.prepare(e)
  if p is None:
   self.answer(r,e);p=tick.prepare(e)
  self.assertIsNotNone(p)
  return p
 def second(self,serial=1):
  f,r,e=self.cast(serial);f.clock.advance(4.6);tick.commit(tick.prepare(e))
  x,y,z,layer=f.f.terrain.point
  r.boss['physical']=(x+1000,y,z,layer);r.boss['wire']=(x+1000,y,z/2,layer)
  root=e.profile['_fusion']['target'];cd=copy.deepcopy(r.cooldowns)
  f.route(root,902);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(r.cooldowns,cd)
  raw=f.skills.poll_replies();before=r.boss['hp'][0];self.assertEqual(r.accepted(raw),[])
  self.assertEqual(r.boss['hp'][0],before)
  b=e._career_motion_bridge;self.assertEqual(len(b.rows),1)
  job=next(iter(b.rows.values()))['pending'].job
  r.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**pt,ok=True,
   physical_z=z,wire_z=z/2,z_factor=2)for pt in job.points])
  return f,r,e,raw,job
 def test_selected_roots_restore_resources_and_create_finite_field(self):
  for serial in(1,14):
   with self.subTest(serial=serial):
    f,r,e=self.cast(serial)
    root=e.profile['_fusion']['target']
    for pool in(3,9,10):
     current,maximum=f.effect.powers[pool]
     self.assertEqual(current==maximum,root==rules.POJUN or pool==3)
    self.assertEqual(set(rules.ROOTS)&set(e.data['entries']),{e.profile['_fusion']['target']})
    self.assertFalse({18110001,18106001}&set(e.profile['skills']))
    self.assertEqual(e.state['career_semantics']['0']['statuses'][rules.FIELD]['until'],f.clock()+4)
    self.assertTrue(any(x['kind']=='superarmor'for x in e.state['status']['career_effect_leases'].values()))
 def test_first_cast_places_the_original_bound_shadow_and_second_does_not_reposition_it(self):
  for serial in(1,14):
   with self.subTest(serial=serial):
    f,r,e=self.cast(serial)
    root=e.profile['_fusion']['target'];index=e.row(root)['selection']['cooperatorType']-1
    self.assertEqual(index,4)
    shadow,config=next((actor,config) for slot,actor,config in f.c.shadow.bindings if slot==index)
    placed,=[p for p in f.outputs if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9]
    self.assertEqual(struct.unpack_from('>QBBBB',placed,12),(e.actor,1,0,9,1))
    expected=tuple(f.f.terrain.point)
    actor,owner,template,state,selectable,slot,x,y,z,layer=struct.unpack_from('>QQIBBBiiiB',placed,24)
    self.assertEqual((actor,owner,template,state,selectable,slot),(shadow,e.actor,config,2,0,index))
    self.assertEqual((x,y,layer),(expected[0],expected[1],expected[3]))
    self.assertEqual(z,10)
    # Elapsed field and second press keep using the original fusion root.
    f.clock.advance(4.6);tick.commit(tick.prepare(e))
    r.boss['physical']=(x+1000,y,expected[2],layer);r.boss['wire']=(x+1000,y,z,layer)
    out=f.route(root,902);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9 for p in out))
 def test_fused_shouzhong_does_not_shorten_unlearned_shangshan_or_fusion(self):
  f,r,e=self.ready();root=e.profile['_fusion']['target']
  f.route(18109501,902);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertNotIn(root,r.cooldowns)
 def test_actual_periodic_damage_and_gather_wait_for_ground(self):
  f,r,e=self.cast();before=copy.deepcopy((e.state,r.boss,r.store.state,r.rng.getstate()))
  self.assertIsNone(tick.prepare(e));self.assertEqual((e.state,r.boss,r.store.state,r.rng.getstate()),before)
  self.answer(r,e);p=tick.prepare(e);self.assertIsNotNone(p)
  self.assertEqual(len(p.action.quotes),1);q=p.action.quotes[0]['damage_plan']
  self.assertEqual(q['coefficient_policy'],rules.POLICY);self.assertGreater(q['damage'],0)
  tick.commit(p);self.assertEqual(r.boss['hp'][0],before[1]['hp'][0]-q['damage'])
  self.assertTrue(any(k=='career_target_motion_committed'for k,v in f.events))
  self.assertIsNone(tick.prepare(e))
 def test_failed_pulse_store_does_not_spend_rng_hp_or_schedule(self):
  f,r,e=self.cast();p=self.pulse(r,e)
  before=copy.deepcopy((e.state,r.boss,r.store.state,r.rng.getstate(),f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('fusion Store failure')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual((e.state,r.boss,r.store.state,r.rng.getstate(),f.effect.powers),before)
  self.assertEqual(r.store.path.read_bytes(),disk);tick.commit(p)
 def test_qisha_committed_pulse_uses_original_shadow_and_reports_actual_npc_damage(self):
  from native_dungeon_packets import _cast_layout
  from static.mall.emulate_empty_actor import CPU,OUTPUT
  f,r,e=self.cast();p=self.pulse(r,e);q,=p.action.quotes;plan=q['damage_plan']
  before=r.boss['hp'][0]
  with patch.object(r.store,'_commit',side_effect=OSError('fusion Store failure')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(r.boss['hp'][0],before)
  out=tick.commit(p)
  visuals=[packet for packet in out if struct.unpack_from('>I',packet,4)[0]==0x15f
       and struct.unpack_from('>I',packet,12)[0]==18150002]
  self.assertEqual(len(visuals),1)
  packet,=visuals
  targets,count_at,_,tags=_cast_layout(packet)
  self.assertEqual(targets,[r.boss['actor']])
  self.assertEqual(tags,[57,37])
  self.assertEqual(packet[count_at+1:count_at+4],bytes((57,1,4)))
  self.assertEqual(struct.unpack_from('>IQQ',packet,12),(18150002,e.actor,0))
  self.assertEqual(struct.unpack_from('>HH',packet,41),(901,0x101))
  self.assertEqual(struct.unpack_from('>BBBBiiiBi',packet,count_at+4),
       (37,2,1,0,plan['damage'],0,0,int(any(h['critical']for h in plan['hits'])),r.boss['hp'][0]))
  self.assertEqual(before-r.boss['hp'][0],plan['damage'])
  cpu=CPU(packet[12:])
  self.assertEqual(cpu.run(0x3BEFEF0),(0,len(packet)-12))
  self.assertEqual(cpu.bytes(OUTPUT+0x219,4),bytes((2,57,1,4)))
  # Stop at the original caster's virtual slot lookup and inspect its arguments.
  caster,table=OUTPUT+0x20000,OUTPUT+0x21000
  cpu.put('r14',OUTPUT);cpu.put('r13',0);cpu.put('r9',caster);cpu.put('r8',0)
  cpu.write(caster,table,8)
  cpu.run(0x3717f69)
  self.assertEqual(cpu.calls[-1][:4],('0x3717fda','0x0',hex(caster),'0x5'))
  self.assertIsNone(tick.prepare(e))
 def test_field_end_opens_finite_second_and_removes_armor(self):
  f,r,e=self.cast(14);f.clock.advance(4.01);p=tick.prepare(e);self.assertIsNotNone(p);tick.commit(p)
  statuses=e.state['career_semantics']['0']['statuses']
  self.assertNotIn(rules.FIELD,statuses);self.assertAlmostEqual(statuses[rules.SECOND]['until'],f.clock()+4.99)
  self.assertFalse(any(x['kind']=='superarmor'for x in e.state['status']['career_effect_leases'].values()))
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockup')
 def test_second_uses_actual_ground_and_single_paid_finite_recast(self):
  for serial in(1,14):
   with self.subTest(serial=serial):
    f,r,e,raw,job=self.second(serial);before=r.boss['hp'][0]
    replies=f.skills.poll_replies();self.assertTrue(replies)
    r.accepted(replies)
    self.assertLess(r.boss['hp'][0],before,[(k,v)for k,v in f.events if 'reject'in k or 'fail'in k])
    hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),1)
    after=copy.deepcopy((r.boss,r.store.state));r.accepted(raw);self.assertEqual((r.boss,r.store.state),after)
    rejected=f.route(e.profile['_fusion']['target'],903)
    self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
 def test_qisha_second_range_rejects_before_consuming_the_window_and_retries_at_boundary(self):
  f,r,e=self.cast();f.clock.advance(4.6);tick.commit(tick.prepare(e))
  x,y,z,layer=f.f.terrain.point
  def place(distance):
   r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,z/2,layer))
  place(2501)
  before=copy.deepcopy((e.state,e.generation,r.cooldowns,f.effect.powers))
  disk=f.store.path.read_bytes();hp=r.boss['hp']
  f.route(rules.QISHA,902)
  self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=rules.QISHA,flow=902))
  self.assertEqual((e.state,e.generation,r.cooldowns,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertEqual(r.boss['hp'],hp)
  place(2500);f.route(rules.QISHA,902)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(r.cooldowns,before[2])
  row=e.pending['plan']['stages'][0]['row']
  self.assertEqual(struct.unpack('<iifff',struct.pack('<5I',*row['words'][24:29])),
    (8,149,.648589015007019,.8107362389564514,0.))
  self.assertEqual(row['_original_daquying_second_source']['source_leaf'],18150003)
  self.assertEqual(r.accepted(f.skills.poll_replies()),[])
  job=next(iter(e._career_motion_bridge.rows.values()))['pending'].job
  r.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,
   physical_z=z,wire_z=z/2,z_factor=2)for p in job.points])
  from native_career_phase_bridge import quote_player
  with patch('native_career_phase_bridge.quote_player',wraps=quote_player) as quote:
   r.accepted(f.skills.poll_replies())
  self.assertEqual(quote.call_count,1)
  self.assertAlmostEqual(quote.call_args.kwargs['career_modifiers'].damage_factor,2.7)
  self.assertLess(r.boss['hp'][0],hp[0])
  self.assertNotIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])

 def test_private_qisha_second_rechecks_height_before_preparing_approach(self):
  f,r,e=self.cast();f.clock.advance(4.6);tick.commit(tick.prepare(e))
  x,y,z,layer=f.f.terrain.point

  def place(height):
   r.boss.update(physical=(x+1000,y,z+height,layer),wire=(x+1000,y,(z+height)/2,layer))

  place(300)
  f.route(rules.QISHA,902)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  hp=r.boss['hp'];move_queries=len(r.terrain.calls)

  place(301)
  packets=r.accepted(f.skills.poll_replies())
  self.assertEqual(len(r.terrain.calls),move_queries)
  self.assertEqual(r.boss['hp'],hp)
  self.assertFalse(e._buff(e.state,r.boss['actor'],1005,f.clock()))
  from skill_support import build_cast_failure
  self.assertEqual(packets,[build_cast_failure(rules.QISHA,902)])
  errors=[v for k,v in f.events if 'outside original movement height' in str(v)]
  self.assertTrue(errors,f.events[-10:])

 def test_pojun_second_uses_all_original_player_thresholds(self):
  expected=(1.,1.,1.1,1.3,1.4,1.6,1.7,2.1,2.2,2.3,2.4,2.5,2.5)
  self.assertEqual(tuple(rules.pojun_second_multiplier(n) for n in range(len(expected))),expected)

 def test_original_armor_instance_follows_field_lifetime(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  from static.mall.emulate_empty_actor import CPU,OUTPUT
  for serial,buff in ((1,181540),(14,181544)):
   with self.subTest(buff=buff):
    f,r,e=self.cast(serial)
    field=e.state['career_semantics']['0']['statuses'][rules.FIELD]
    armor=e.state['buffs'][str(e.actor)][str(buff)]
    self.assertEqual((armor['source'],armor['until'],armor['daquying_cast']),
      (e.actor,field['until'],field['cast_key']))
    packet=build_buff_add(e.actor,buff,e.actor,armor['serial'],4000)
    self.assertEqual(f.outputs.count(packet),1)
    cpu=CPU(packet[12:])
    self.assertEqual(cpu.run(0x3bf05b0),(0,len(packet)-12))
    record=OUTPUT+12
    self.assertEqual((cpu.read(OUTPUT,8),cpu.read(record,4),cpu.read(record+12,4)),
      (e.actor,buff,armor['serial']))
    f.clock.advance(4.6)
    packets=tick.commit(tick.prepare(e))
    removal=build_buff_remove(e.actor,buff,armor['serial'])
    self.assertEqual(packets.count(removal),1)
    self.assertNotIn(str(buff),e.state['buffs'].get(str(e.actor),{}))
    self.assertIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])
    self.assertNotIn(removal,e.poll())

 def test_original_armor_retires_when_lifecycle_revokes_field(self):
  from native_buff_protocol import build_buff_remove
  from native_career_lifecycle import revoke
  for serial,buff in ((1,181540),(14,181544)):
   with self.subTest(buff=buff):
    f,r,e=self.cast(serial)
    armor=e.state['buffs'][str(e.actor)][str(buff)]
    removal=build_buff_remove(e.actor,buff,armor['serial'])
    self.assertEqual(revoke(e,'scene_reset').count(removal),1)
    self.assertNotIn(str(buff),e.state['buffs'].get(str(e.actor),{}))
    statuses=e.state['career_semantics']['0']['statuses']
    self.assertNotIn(rules.FIELD,statuses)
    self.assertNotIn(rules.SECOND,statuses)
    self.assertNotIn(removal,e.poll())

 def test_original_replacement_buff_expires_with_same_instance(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  for serial,buff in ((1,181541),(14,181545)):
   with self.subTest(buff=buff):
    f,r,e=self.cast(serial)
    f.clock.advance(4.6)
    packets=tick.commit(tick.prepare(e))
    window=e.state['career_semantics']['0']['statuses'][rules.SECOND]
    marker=e.state['buffs'][str(e.actor)][str(buff)]
    self.assertAlmostEqual(marker['until'],window['until'])
    self.assertIn(build_buff_add(e.actor,buff,e.actor,marker['serial'],4400),packets)
    f.clock.advance(4.401)
    self.assertIn(build_buff_remove(e.actor,buff,marker['serial']),e.poll())
    self.assertNotIn(str(buff),e.state['buffs'].get(str(e.actor),{}))

 def test_original_replacement_buff_retires_when_lifecycle_revokes_second(self):
  from native_buff_protocol import build_buff_remove
  from native_career_lifecycle import revoke
  f,r,e=self.cast(14)
  f.clock.advance(4.6)
  tick.commit(tick.prepare(e))
  marker=e.state['buffs'][str(e.actor)]['181545']
  self.assertIn(build_buff_remove(e.actor,181545,marker['serial']),revoke(e,'scene_reset'))
  self.assertNotIn('181545',e.state['buffs'].get(str(e.actor),{}))
  self.assertNotIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])

 def test_expired_or_unended_field_cannot_grant_second(self):
  for elapsed in(0.2,9.1):
   f,r,e=self.cast();f.clock.advance(elapsed)
   if elapsed>4:tick.commit(tick.prepare(e))
   before=copy.deepcopy((e.state,r.store.state,f.effect.powers))
   rejected=f.route(rules.QISHA,902)
   self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
   self.assertEqual((e.state,r.store.state,f.effect.powers),before)
 def test_failed_initial_store_does_not_restore_or_create_field(self):
  f,r,e=self.ready()
  for pool in(3,9,10):f.effect.powers[pool]=(0,f.effect.powers[pool][1])
  before=copy.deepcopy((e.state,r.store.state,f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('fusion cast Store failure')):out=f.route(rules.QISHA,901)
  self.assertFalse(e.last_result['accepted'])
  self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0xda3,0x161) for p in out))
  self.assertEqual((e.state,r.store.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
 def test_move_ends_field_without_late_pulse_or_lingering_armor(self):
  f,r,e=self.cast();x,y,z,layer=f.f.terrain.point;f.f.terrain.point=(x+11,y,z,layer)
  p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p)
  self.assertNotIn(rules.FIELD,e.state['career_semantics']['0']['statuses'])
  self.assertIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])
  self.assertFalse(e.state['status']['career_effect_leases'])
 def test_shouzhong_opener_is_blocked_without_ending_field(self):
  for serial in(1,14):
   with self.subTest(serial=serial):
    f,r,e=self.cast(serial);f.clock.advance(1)
    before=copy.deepcopy((e.state,e.generation,r.store.state,f.effect.powers,r.cooldowns))
    disk=r.store.path.read_bytes()
    f.route(18109501,902)
    self.assertEqual(e.last_result.get('reason'),'original_daquying_SkillOut_blocked',e.last_result)
    self.assertEqual((e.state,e.generation,r.store.state,f.effect.powers,r.cooldowns),before)
    self.assertEqual(r.store.path.read_bytes(),disk)
    f.clock.advance(3.3);tick.commit(tick.prepare(e))
    self.assertIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])
    f.route(18109501,902)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
 def test_separate_clears_field_second_damage_and_target_ground_jobs(self):
  f,r,e=self.cast();self.assertIsNone(tick.prepare(e))
  separated=fusion.quote(dict(actor_id=e.actor,career=0,level=200),e.profile,
   dict(version=1,selected_serial=1,backup=[]),dict(action='separate',serial=1,op=1))['prepared_profile']
  f.skills.update_profile(separated);f.c.profile=f.skills.profile
  self.assertFalse(rules.ROOTS&set(e.profile['skills']))
  self.assertFalse(rules.ROOTS&set(e.data['entries']))
  self.assertFalse((e.state or{}).get('career_semantics',{}).get('0',{}).get('statuses',{}))
  self.assertFalse(any(b.rows for b in getattr(e,target_motion.ATTR,{}).values()))
 def test_qisha_refills_yinyang_each_real_pulse_but_pojun_does_not(self):
  for serial in(1,14):
   f,r,e=self.cast(serial)
   f.effect.powers[9]=(0,f.effect.powers[9][1]);f.effect.powers[10]=(0,f.effect.powers[10][1])
   tick.commit(self.pulse(r,e))
   for pool in(9,10):self.assertEqual(f.effect.powers[pool][0],f.effect.powers[pool][1]if serial==1 else 0)
 def test_late_ground_does_not_apply_expired_pulse(self):
  f,r,e=self.cast();self.assertIsNone(tick.prepare(e));self.answer(r,e)
  before=r.boss['hp'];f.clock.advance(4.01);p=tick.prepare(e)
  self.assertFalse(p.action.quotes);tick.commit(p);self.assertEqual(r.boss['hp'],before)
 def test_pulse_quote_cannot_commit_across_field_expiry(self):
  f,r,e=self.cast();f.clock.advance(3.9);p=self.pulse(r,e);f.clock.advance(.2)
  with self.assertRaisesRegex(ValueError,'Daquying ended'):tick.commit(p)
 def test_hostile_immunity_prevents_gather_but_not_damage(self):
  f,r,e=self.cast();r.boss['control_immune']=True
  p=self.pulse(r,e);self.assertEqual(len(p.action.quotes),1);tick.commit(p)
  self.assertFalse(e.controlled(r.boss['actor']))
  rows=[v for k,v in f.events if k=='career_target_motion_committed'];self.assertTrue(rows)
  self.assertTrue(rows[-1]['skipped'])
 def test_lethal_pulse_commits_original_death_once_without_moving_corpse(self):
  f,r,e=self.cast();r.boss['hp']=(1,r.boss['hp'][1])
  state=copy.deepcopy(r.store.state);state.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp']);r.store._commit(state)
  p=tick.prepare(e);self.assertIsNotNone(p);self.assertEqual(len(p.death_receipts),1)
  self.assertIsNone(p.fusion_motion);tick.commit(p)
  self.assertEqual(r.boss['hp'][0],0);self.assertEqual(r.context['dead'].count(r.boss['actor']),1)
  with self.assertRaises(ValueError):tick.commit(p)


class FusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 def world(self,serial=14):
  from static.combat.test_entry_world import WorldEntryTests
  from native_career_description_gate import project
  f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  profile=fusion.quote(dict(actor_id=e.actor,career=0,level=200),project(self.profiles[0]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.skills.update_profile(profile);f.c.profile=e.profile
  f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0})
  state=copy.deepcopy(w.store.state);state.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(state)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  for i,a in enumerate(actors):self.place(w,a,origin,100+100*i,0)
  return f,w,e,actors,origin
 def place(self,w,actor,origin,x,y,layer=None):
  q=(origin[0]+x,origin[1]+y,origin[2],origin[3]if layer is None else layer)
  w.state['mobs'][actor].update(physical_position=q,wire_position=(q[0],q[1],q[2]/2,q[3]))
 answer=FusionContractTests.answer
 pulse=FusionContractTests.pulse
 def test_unselected_public_pulse_hits_each_registered_enemy_and_counts_them(self):
  for serial,multiplier in((1,.5),(14,1.)):
   f,w,e,actors,origin=self.world(serial)
   from static.combat.test_entry_world import fixture as request_fixture
   from native_zhenwu_shadow import CareerPuppet
   from native_dungeon_packets import _cast_layout
   f.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**k:None)
   f.c.shadow.initialize(origin)
   root=e.profile['_fusion']['target'];raw=request_fixture.request(root,701,0)
   self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
   self.assertTrue(e.last_result['accepted'],e.last_result)
   p=self.pulse(w,e);self.assertEqual({q['target']for q in p.action.quotes},set(actors))
   action=next(a for a in p.batch.actions if a['kind']=='periodic_area_damage')
   self.assertAlmostEqual(action['multiplier'],multiplier)
   if serial==14:
    for q in p.action.quotes:
     fields=q['damage_plan']['hits'][0]['original_fields']
     self.assertEqual(fields,dict(m_eLifeDamageType=8,m_nLifeDamageValue=27,
      m_fLifeDamageFactor=.12564000487327576,m_fLifeDamageParam=.6281999945640564,m_fGongLiDamageFactor=0.))
   before={a:w.state['mobs'][a]['hp'][0]for a in actors};out=tick.commit(p)
   for a in actors:self.assertLess(w.state['mobs'][a]['hp'][0],before[a])
   skill=rules.QISHA_PULSE_SKILL if serial==1 else rules.POJUN_PULSE_SKILL
   packet,=[packet for packet in out if struct.unpack_from('>I',packet,4)[0]==0x15f
       and struct.unpack_from('>I',packet,12)[0]==skill]
   targets,_,_,tags=_cast_layout(packet)
   self.assertEqual(set(targets),set(actors))
   expected_tags=[57]
   for q in p.action.quotes:
    expected_tags.append(37)
    if q['damage_plan']['killed']:expected_tags.append(13)
   self.assertEqual(tags,expected_tags)
 def test_pulse_radius_layer_and_target_refresh_revalidate_before_store(self):
  for offset,layer,in_range in((1000,None,True),(1001,None,False),(100,1,False)):
   f,w,e,actors,origin=self.world();self.place(w,actors[1],origin,offset,0,layer)
   f.route(rules.POJUN,702);p=self.pulse(w,e)
   self.assertEqual({q['target']for q in p.action.quotes},set(actors if in_range else actors[:1]))
   actions=p.batch.actions
   self.assertEqual(next(a for a in actions if a['kind']=='periodic_area_damage')['multiplier'],1.)
   self.assertEqual([a['target']for a in actions if a.get('feature')=='daquying.gather'],actors[:1])
   w.state['mobs'][actors[0]]['generation']+=1
   with self.assertRaises(ValueError):tick.commit(p)
 def test_pojun_pulse_uses_original_round_radius_at_a_different_height(self):
  f,w,e,actors,origin=self.world()
  raised=(*origin[:2],origin[2]+1200,origin[3])
  inside,outside=actors
  self.place(w,inside,raised,1000,0)
  self.place(w,outside,raised,1001,0)
  before={a:w.state['mobs'][a]['hp'][0]for a in actors}
  f.route(rules.POJUN,702)
  p=self.pulse(w,e)
  self.assertEqual([q['target']for q in p.action.quotes],[inside])
  self.assertFalse(any(a.get('feature')=='daquying.gather'for a in p.batch.actions))
  tick.commit(p)
  self.assertLess(w.state['mobs'][inside]['hp'][0],before[inside])
  self.assertEqual(w.state['mobs'][outside]['hp'][0],before[outside])

 def test_qisha_uses_original_damage_radius_and_height_separately_from_gather(self):
  for dx,dz,expected in ((1000,0,True),(1001,0,False),(1000,300,True),(1000,-300,True),(800,301,False)):
   with self.subTest(distance=dx,height=dz):
    f,w,e,actors,origin=self.world(1);far=actors[1]
    self.place(w,far,(*origin[:2],origin[2]+dz,origin[3]),dx,0)
    before=w.state['mobs'][far]['hp'][0]
    f.route(rules.QISHA,702);p=self.pulse(w,e)
    self.assertEqual(far in {q['target']for q in p.action.quotes},expected)
    self.assertEqual([a['target']for a in p.batch.actions if a.get('feature')=='daquying.gather'],actors[:1])
    tick.commit(p)
    self.assertEqual(w.state['mobs'][far]['hp'][0]<before,expected)
 def test_second_actual_ground_path_hits_only_corridor_and_counts_actual_targets(self):
  import native_career_area_owner as area
  for offset,count,raised in((0,2,False),(201,1,False),(201,1,True)):
   f,w,e,actors,origin=self.world();f.route(rules.POJUN,703);f.f.clock.now+=4.6;tick.commit(tick.prepare(e))
   if raised:
    ridge=(*origin[:2],origin[2]+380,origin[3])
    self.place(w,actors[0],ridge,700,188)
    self.place(w,actors[1],ridge,700,offset)
   else:
    self.place(w,actors[0],origin,100,0);self.place(w,actors[1],origin,900,offset)
   f.route(rules.POJUN,704);w.accepted(f.skills.poll_replies())
   b=e._career_motion_bridge;j=next(iter(b.rows.values()))['pending'].job
   heights=(0,80,80,0)if raised else(0,0,0,0)
   f.f.terrain.results[j.ticket]=dict(scene=e.scope[2],points=[dict(**q,ok=True,
    physical_z=origin[2]+height,wire_z=(origin[2]+height)/2)for q,height in zip(j.points,heights)])
   before={a:w.state['mobs'][a]['hp'][0]for a in actors};seen=[];original=area.select_targets
   def select(*a,**kw):
    result=original(*a,**kw)
    if result is not None:seen.append(result)
    return result
   from native_career_phase_bridge import quote_player
   with (patch.object(area,'select_targets',side_effect=select),
         patch('native_career_phase_bridge.quote_player',wraps=quote_player) as quote):
    w.accepted(f.skills.poll_replies())
   self.assertTrue(seen);self.assertEqual(len(seen[-1].actors),count)
   self.assertGreaterEqual(quote.call_count,count)
   self.assertTrue(all(call.kwargs['career_modifiers'].damage_factor==1. for call in quote.call_args_list))
   for a in actors[:count]:self.assertLess(w.state['mobs'][a]['hp'][0],before[a])
   if count==1:self.assertEqual(w.state['mobs'][actors[1]]['hp'][0],before[actors[1]])
 def test_public_qisha_second_requires_reachable_npc_and_preserves_the_window(self):
  from static.combat.test_entry_world import fixture as request_fixture
  f,w,e,actors,origin=self.world(1);target=actors[0]
  f.route(rules.QISHA,710);f.f.clock.now+=4.6;tick.commit(tick.prepare(e))
  self.place(w,target,origin,2501,0)
  before=copy.deepcopy((e.state,e.generation,w.cooldowns,f.effect.powers))
  disk=w.store.path.read_bytes()
  def route(selected):
   raw=request_fixture.request(rules.QISHA,711,selected)
   self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
  for selected,reason in ((target,'target_out_of_range'),(0,'target_required')):
   route(selected)
   self.assertEqual(e.last_result,dict(accepted=False,reason=reason,spell=rules.QISHA,flow=711))
   self.assertEqual((e.state,e.generation,w.cooldowns,f.effect.powers),before)
   self.assertEqual(w.store.path.read_bytes(),disk)
  self.place(w,target,origin,2500,0)
  route(target)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  hp=w.state['mobs'][target]['hp']
  self.assertEqual(w.accepted(f.skills.poll_replies()),[])
  job=next(iter(e._career_motion_bridge.rows.values()))['pending'].job
  self.assertEqual(job.points[-1]['x']-origin[0],2400)
  self.assertEqual(job.points[-1]['y'],origin[1])
  f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,
   physical_z=origin[2],wire_z=origin[2]/2,z_factor=2)for p in job.points])
  w.accepted(f.skills.poll_replies())
  self.assertLess(w.state['mobs'][target]['hp'][0],hp[0])
  self.assertEqual(e.state['status']['career_motion_issued']['endpoint'][:2],(origin[0]+2400,origin[1]))

 def test_public_qisha_second_uses_original_height_boundary_before_payment(self):
  from static.combat.test_entry_world import fixture as request_fixture
  f,w,e,actors,origin=self.world(1);target=actors[0]
  f.route(rules.QISHA,710);f.f.clock.now+=4.6;tick.commit(tick.prepare(e))
  before=copy.deepcopy((e.state,e.generation,w.cooldowns,f.effect.powers))
  disk=w.store.path.read_bytes();hp=w.state['mobs'][target]['hp']
  raw=request_fixture.request(rules.QISHA,711,target)

  def cast_at(height):
   self.place(w,target,(origin[0],origin[1],origin[2]+height,origin[3]),1000,0)
   self.assertIsNone(w.preflight(0x172,raw))
   w.accepted(f.skills.handle_request(0x172,raw)or[])

  for height in (301,-301):
   cast_at(height)
   self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_height',spell=rules.QISHA,flow=711))
   self.assertEqual((e.state,e.generation,w.cooldowns,f.effect.powers),before)
   self.assertEqual(w.store.path.read_bytes(),disk)
   self.assertEqual(w.state['mobs'][target]['hp'],hp)

  cast_at(-300)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(w.accepted(f.skills.poll_replies()),[])
  job=next(iter(e._career_motion_bridge.rows.values()))['pending'].job
  f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(**p,ok=True,
   physical_z=origin[2],wire_z=origin[2]/2)for p in job.points])
  w.accepted(f.skills.poll_replies())
  self.assertLess(w.state['mobs'][target]['hp'][0],hp[0])
  self.assertNotIn(rules.SECOND,e.state['career_semantics']['0']['statuses'])

 def test_pojun_second_uses_original_dash_and_rectangle_bounds(self):
  for offset,expected in (((1800,200,300),True),((1801,0,0),False),((1700,201,0),False),
                          ((1700,0,301),False),((-200,200,0),True),((-201,0,0),False)):
   with self.subTest(offset=offset):
    f,w,e,actors,origin=self.world()
    f.route(rules.POJUN,703);f.f.clock.now+=4.6;tick.commit(tick.prepare(e))
    x,y,z=offset;target=actors[1]
    self.place(w,target,(origin[0],origin[1],origin[2]+z,origin[3]),x,y)
    before=w.state['mobs'][target]['hp'][0]
    f.route(rules.POJUN,704)
    self.assertEqual(w.accepted(f.skills.poll_replies()),[])
    pending,=e._career_motion_bridge.rows.values();job=pending['pending'].job
    self.assertEqual(job.points[-1]['x']-job.points[0]['x'],1700)
    self.assertEqual(job.points[-1]['y'],job.points[0]['y'])
    f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(q,ok=True,
     physical_z=origin[2],wire_z=origin[2]/2,z_factor=2)for q in job.points])
    w.accepted(f.skills.poll_replies())
    self.assertEqual(w.state['mobs'][target]['hp'][0]<before,expected)
    self.assertEqual(e.state['status']['career_motion_issued']['endpoint'][:2],
                     (job.points[-1]['x'],job.points[-1]['y']))

 def test_second_damage_follows_the_clipped_caster_path(self):
  from common_motion_protocol import _one
  import native_dungeon_tangxuanling_motion as terrain_limit
  from native_dungeon_packets import _cast_layout
  from static.combat.test_entry_world import fixture as request_fixture

  for serial,clip_distance,second_hit in ((1,500,False),(1,780,False),(1,799,True),(1,800,True),(14,500,False)):
   with self.subTest(serial=serial,clip_distance=clip_distance):
    def clip(owner,physical,wire):
     return tuple((p[0],(p[0][0]+clip_distance,*p[0][1:])) for p in (physical,wire))

    f,w,e,actors,origin=self.world(serial)
    root=e.profile['_fusion']['target']
    f.route(root,710);f.f.clock.now+=4.6;tick.commit(tick.prepare(e))
    self.place(w,actors[0],origin,200 if serial==1 else 500,0)
    self.place(w,actors[1],origin,900 if serial==1 else 501,0)
    if serial==1:
     mob=w.state['mobs'][actors[1]]
     mob['hp']=w.entries[mob['point_id']]['hp']=(1000000,1000000)
     mob['original_definition']=copy.deepcopy(mob['original_definition'])
     mob['original_definition']['attributes']['nMAX_HP']=1000000
    raw=request_fixture.request(root,711,actors[1]if serial==1 else 0)
    self.assertIsNone(w.preflight(0x172,raw))
    w.accepted(f.skills.handle_request(0x172,raw)or[])
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(w.accepted(f.skills.poll_replies()),[])
    pending,=e._career_motion_bridge.rows.values();job=pending['pending'].job
    f.f.terrain.results[job.ticket]=dict(scene=e.scope[2],points=[dict(q,ok=True,
     physical_z=origin[2],wire_z=origin[2]/2)for q in job.points])
    before={a:w.state['mobs'][a]['hp'][0]for a in actors}
    with patch.object(terrain_limit,'constrain',side_effect=clip):
     out=w.accepted(f.skills.poll_replies())
    self.assertEqual(w.state['mobs'][actors[1]]['hp'][0]<before[actors[1]],second_hit)
    if serial==1:
     self.assertEqual(w.state['mobs'][actors[0]]['hp'][0],before[actors[0]])
     self.assertEqual('1005' in e.state['buffs'].get(str(actors[1]),{}),second_hit)
    else:
     self.assertLess(w.state['mobs'][actors[0]]['hp'][0],before[actors[0]])
    casts=[(p,_cast_layout(p)) for p in out if int.from_bytes(p[4:8],'big')==0x15f]
    (p,(_,count_at,_,tags)),=[(p,layout)for p,layout in casts if 31 in layout[3]]
    self.assertEqual(tags.count(31),1)
    self.assertEqual(int.from_bytes(p[12:16],'big'),root)
    cursor=count_at+1
    events={}
    for tag in tags[:tags.index(31)+1]:
     end=_one(p,cursor)
     events[tag]=p[cursor:end]
     cursor=end
    self.assertEqual(int.from_bytes(events.get(59,b'')[1:],'big'),181503 if serial==1 else 18150012)
    move=events[31]
    self.assertEqual(move[1:2],b'\0')
    self.assertEqual(move[4],2)
    self.assertEqual(int.from_bytes(move[5:8],'big'),origin[0])
    self.assertEqual(int.from_bytes(move[15:18],'big'),origin[0]+clip_distance)
    result=copy.deepcopy(w.state)
    self.assertEqual(w.accepted([pending['pending'].raw]),[])
    self.assertEqual(w.state,result)


if __name__=='__main__':unittest.main()
