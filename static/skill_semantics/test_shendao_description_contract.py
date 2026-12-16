"""神刀门派原文的真实入口/临时Store验证。"""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics import test_shendao_flaw_production as original
from static.skill_semantics.audit_description_forms import pump,route

class ShendaoDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  original.FlawProductionTests.setUpClass();cls.profiles=original.FlawProductionTests.profiles
 public=original.FlawProductionTests.public
 world_cast=original.FlawProductionTests.world_cast
 def public_pump(self,f,seconds):
  for _ in range(int(seconds/.05)):
   for key,scene,points in f.f.terrain.calls:
    if key not in f.f.terrain.results:f.f.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,wire_z=500,physical_z=1000,z_factor=2)for p in points])
   f.f.clock.now+=.05;f.w.accepted(f.skills.poll_replies());f.w.poll_replies()
 def public_cast(self,f,e,root,flow):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,sorted(f.w.visible)[0],actor=e.actor,direction=0);pre=f.w.preflight(0x172,raw)
  f.w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def ready(self,forms=()):
  f,e=original.FlawProductionTests.ready(self,forms)
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.skills.movement.sampled=True
  f.r.boss['super_armor']=False;f.r.boss['control_immune']=False
  return f,e
 def cast(self,f,e,root,flow,target=None):
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(root,flow,f.r.boss['actor']if target is None else target,actor=e.actor,direction=0)
  pre=f.r.preflight(0x172,raw);f.r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
 def full_pump(self,f,seconds):
  packets=[]
  for _ in range(int(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
   packets.extend(f.r.accepted(f.skills.poll_replies()));f.clock.advance(.05)
  return packets
 def _eagle_states(self,packets):
  states=[]
  for packet in packets:
   if int.from_bytes(packet[4:8],'big')!=0xda3 or packet[22:23]!=b'\x09':continue
   self.assertEqual(packet[20:23],b'\x01\x00\x09');count=packet[23]
   self.assertEqual(len(packet),24+36*count)
   for offset in range(24,len(packet),36):
    row=struct.unpack_from('>QQIBBBiiiB',packet,offset)
    self.assertEqual(row[1],int.from_bytes(packet[12:20],'big'));states.append(row)
  return states
 def _eagle_ready(self,gender=0):
  from native_zhenwu_shadow import CareerPuppet
  from native_career_puppet_owner import resource_catalog
  f,e=self.ready();f.r.boss['aggro']=False
  role=dict(actor_id=e.actor,career=8,model=gender.to_bytes(4,'big').hex())
  f.c.shadow=CareerPuppet(role,f.emit)
  sample=f.f.terrain.player_sample(f.c.npcs.scene,e.actor,f.c.npcs.map_id)
  states=self._eagle_states(f.c.shadow.initialize(sample['position']))
  self.assertEqual([row[5]for row in states],[0,1]);bound=states[0]
  self.assertEqual(bound[1:3],(e.actor,40+3*gender))
  self.assertEqual(bound[6:],tuple(sample['position']))
  self.assertNotEqual(bound[8],sample['physical_position'][2])
  config=resource_catalog()['rows'][bound[2]]
  self.assertEqual((config['m_eMasterCareer'],int(config['m_nConfigIdx'])),('AC_SHENDAO',0))
  return f,e,bound
 def test_eagle_entry_rejects_unknown_or_positive_combat_and_accepts_verified_peace(self):
  from static.world_mobs.test_world_mob_runtime import request
  for aggro,native,accepted in ((None,None,False),(True,False,False),(False,True,False),
                              (False,None,True),(None,False,True)):
   with self.subTest(aggro=aggro,native=native):
    f,e,_=self._eagle_ready();f.r.boss['aggro']=aggro
    sample=f.f.terrain.player_sample
    def battle_sample(*args):
     row=sample(*args)
     return dict(row,native_status={**row['native_status'],'battle':dict(known=native is not None,value=native)})
    raw=request(19200001,5099,0,actor=e.actor,direction=0)
    with patch.object(f.f.terrain,'player_sample',side_effect=battle_sample):
     pre=f.r.preflight(0x172,raw)
     if pre is None:f.r.accepted(f.skills.handle_request(0x172,raw)or[])
    self.assertEqual(e.last_result.get('accepted',False),accepted,e.last_result)
    state=(e.state or{}).get('career_semantics',{}).get('8',{}).get('statuses',{})
    self.assertEqual('eagle_shown' in state,accepted)
 def test_eagle_tick_recalls_on_native_battle_without_server_aggro(self):
  f,e,_=self._eagle_ready();self.cast(f,e,19200001,5301)
  self.assertIn('eagle_shown',e.state['career_semantics']['8']['statuses'])
  sample=f.f.terrain.player_sample
  def battle_sample(*args):
   row=sample(*args)
   return dict(row,native_status={**row['native_status'],'battle':dict(known=True,value=True)})
  with patch.object(f.f.terrain,'player_sample',side_effect=battle_sample):self.full_pump(f,.3)
  self.assertNotIn('eagle_shown',e.state['career_semantics']['8']['statuses'])
 def test_eagle_actual_entry_toggles_only_bound_slot_zero(self):
  from native_career_puppet_owner import resource_catalog
  f,e,bound=self._eagle_ready(gender=1);bindings=f.c.shadow.bindings
  for step,raw_state in enumerate((2,0)):
   with self.subTest(state=raw_state):
    start=len(f.events);out=route(f,19200001,5400+step,target=0)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(self._eagle_states(out),[bound[:3]+(raw_state,)+bound[4:]])
    self.assertEqual('eagle_shown'in e.state['career_semantics']['8']['statuses'],raw_state==2)
    buffs=[p for p in out if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[12:20],'big')==bound[0]]
    if raw_state==2:
     self.assertEqual(len(buffs),1);buff=int(resource_catalog()['rows'][bound[2]]['m_nBuffID'])
     self.assertEqual(struct.unpack_from('>QiIQIBIHB',buffs[0],12),(bound[0],1,buff,e.actor,0x53560000,1,0,1,0))
     self.assertEqual(buffs[0][48:],b'\0')
    else:self.assertEqual(buffs,[])
    self.assertEqual(f.c.shadow.bindings,bindings);self.assertTrue(f.c.shadow.created)
    self.assertFalse(any(a.get('kind')=='pet_visibility'for k,v in f.events[start:]if k.endswith('_committed')for a in v.get('unexecuted',())))
    f.clock.advance(1.1)
 def test_eagle_actual_entry_store_failure_emits_no_visibility_packet(self):
  f,e,bound=self._eagle_ready()
  for step,raw_state in enumerate((2,0)):
   with self.subTest(state=raw_state):
    before=copy.deepcopy((e.state,e.scope,e.generation,e.serial,f.store.state,f.effect.powers,f.r.cooldowns,f.c.shadow.bindings,f.c.shadow.created))
    disk=f.store.path.read_bytes();start=len(f.events)
    with patch.object(f.store,'_commit',side_effect=OSError('eagle visibility Store'))as writes:
     out=route(f,19200001,5410+2*step,target=0)
    self.assertEqual(writes.call_count,1);self.assertFalse(e.last_result['accepted'],e.last_result)
    self.assertEqual(self._eagle_states(out),[])
    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[12:20],'big')==bound[0]for p in out))
    self.assertEqual((e.state,e.scope,e.generation,e.serial,f.store.state,f.effect.powers,f.r.cooldowns,f.c.shadow.bindings,f.c.shadow.created),before)
    self.assertEqual(f.store.path.read_bytes(),disk)
    self.assertFalse(any(k.endswith('_committed')for k,v in f.events[start:]))
    out=route(f,19200001,5411+2*step,target=0)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(self._eagle_states(out),[bound[:3]+(raw_state,)+bound[4:]])
    self.assertEqual('eagle_shown'in e.state['career_semantics']['8']['statuses'],raw_state==2)
    f.clock.advance(1.1)
 def test_eagle_native_combat_recalls_bound_slot_once(self):
  f,e,bound=self._eagle_ready(gender=2);out=route(f,19200001,5420,target=0)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(self._eagle_states(out),[bound])
  sample=f.f.terrain.player_sample
  def battle_sample(*args):
   row=sample(*args)
   return dict(row,native_status={**row['native_status'],'battle':dict(known=True,value=True)})
  with patch.object(f.f.terrain,'player_sample',side_effect=battle_sample):
   out=self.full_pump(f,.3)
   self.assertEqual(self._eagle_states(out),[bound[:3]+(0,)+bound[4:]])
   self.assertNotIn('eagle_shown',e.state['career_semantics']['8']['statuses'])
   self.assertEqual(self._eagle_states(self.full_pump(f,1.3)),[])
  self.assertFalse(f.r.boss['aggro']);self.assertTrue(f.c.shadow.created)
 def test_eagle_combat_recall_store_failure_preserves_shown_and_retries(self):
  f,e,bound=self._eagle_ready();out=route(f,19200001,5430,target=0)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(self._eagle_states(out),[bound])
  self.assertEqual(self._eagle_states(self.full_pump(f,1.1)),[])
  self.assertIsNone(e.pending);f.clock.advance(1.01);sample=f.f.terrain.player_sample
  def battle_sample(*args):
   row=sample(*args)
   return dict(row,native_status={**row['native_status'],'battle':dict(known=True,value=True)})
  with patch.object(f.f.terrain,'player_sample',side_effect=battle_sample):
   before=copy.deepcopy((e.state,e.scope,e.generation,e.serial,f.store.state,f.effect.powers,f.r.cooldowns,f.c.shadow.bindings,f.c.shadow.created))
   disk=f.store.path.read_bytes();start=len(f.events)
   with patch.object(f.store,'_commit',side_effect=OSError('eagle recall Store'))as writes:
    out=f.r.accepted(f.skills.poll_replies())
   self.assertEqual(writes.call_count,1);self.assertEqual(self._eagle_states(out),[])
   self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[12:20],'big')==bound[0]for p in out))
   self.assertEqual((e.state,e.scope,e.generation,e.serial,f.store.state,f.effect.powers,f.r.cooldowns,f.c.shadow.bindings,f.c.shadow.created),before)
   self.assertEqual(f.store.path.read_bytes(),disk);self.assertIn('eagle_shown',e.state['career_semantics']['8']['statuses'])
   self.assertFalse(any(k=='career_description_tick_committed'for k,v in f.events[start:]))
   f.clock.advance(.26);out=f.r.accepted(f.skills.poll_replies())
   self.assertEqual(self._eagle_states(out),[bound[:3]+(0,)+bound[4:]])
   self.assertNotIn('eagle_shown',e.state['career_semantics']['8']['statuses'])
   self.assertEqual(self._eagle_states(self.full_pump(f,1.3)),[])
  self.assertTrue(f.c.shadow.created)
 def test_eagle_uninitialized_binding_rejects_before_store_without_visibility(self):
  f,e,bound=self._eagle_ready();f.c.shadow.reset();disk=f.store.path.read_bytes()
  before=copy.deepcopy((e.state,e.scope,e.generation,e.serial,f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writes:out=route(f,19200001,5440,target=0)
  self.assertFalse(e.last_result['accepted'],e.last_result);self.assertEqual(writes.call_count,0)
  self.assertEqual(self._eagle_states(out),[])
  self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[12:20],'big')==bound[0]for p in out))
  self.assertEqual((e.state,e.scope,e.generation,e.serial,f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(f.c.shadow.created)
 def test_canghai_actual_activation_no_hp_hit_has_launch_marker_and_crit_lease(self):
  f,e=self.ready();f.effect.powers[9]=(0,100);hp=f.r.boss['hp']
  self.cast(f,e,19030001,5100);self.full_pump(f,1.1)
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9][0],20)
  self.assertTrue(e.controlled(f.r.boss['actor']))
  self.assertIn('19150002',e.state['buffs'][str(e.actor)])
  self.assertTrue(any(v['source']==19030001 and v['modifiers'].get('crit_damage_add')==.1 for v in e.state['status']['career_effect_leases'].values()))
  dropped=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())if 'causal source'in a.get('reason','')]
  self.assertEqual(dropped,[])
 def test_actual_first_hit_passive_is_exact_component_once(self):
  f,e=self.ready();import native_career_phase_bridge as bridge
  real=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return real(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):self.cast(f,e,19107001,5101);pump(f,1)
  self.assertTrue(seen);self.assertTrue(all(v['external_attack_multiplier']==1.05 for v in seen))
  self.assertFalse(any(v.get('modifiers',{}).get('external_attack_multiplier')==1.05 for v in e.state['status']['career_effect_leases'].values()))
 def test_four_actual_zhan_inputs_each_damage_and_final_retains_original_behavior(self):
  f,e=self.ready()
  for i in range(4):
   hp=f.r.boss['hp'][0];self.cast(f,e,19101001,5110+i)
   self.assertEqual(e.pending['plan']['stages'][0]['skill'],19101101+100*i)
   pump(f,1);self.assertLess(f.r.boss['hp'][0],hp);f.clock.advance(.8)
 def test_actual_xp_three_damage_stages_charge_once(self):
  f,e=self.ready();f.effect.powers[4]=(1000,1000);draft=copy.deepcopy(f.store.state);draft.powers[4]=(1000,1000);f.store._commit(draft)
  self.cast(f,e,19140001,5120);pump(f,7)
  hits=[v for k,v in f.events if k=='dungeon_player_hit']
  self.assertEqual(len(hits),3);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(f.effect.powers[4][0],500)
 def test_yingji_front_actual_multiple_targets_gains20_once(self):
  f,e=self.public(3);f.skills.movement.sampled=True;f.effect.powers[9]=(0,100)
  before=copy.deepcopy(f.w.state);self.world_cast(f,e,19170201,5130,sorted(f.w.visible)[0])
  self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<m['hp'][0]for a,m in before['mobs'].items()))
  self.assertEqual(f.effect.powers[9][0],20)
 def test_canghai_zhan_actual_range_add_and_fourth_still_positive(self):
  f,e=self.ready();self.cast(f,e,19030001,5140);self.full_pump(f,1.2)
  x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+2200,y,z,l);f.r.boss['wire']=(x+2200,y,10,l)
  hp=f.r.boss['hp'][0];self.cast(f,e,19101001,5141)
  self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['distanceMax'],2300)
  pump(f,1);self.assertLess(f.r.boss['hp'][0],hp)
 def test_actual_kuang_canghai_crit_uses_original25_once(self):
  f,e=self.ready();self.cast(f,e,19030001,5150);self.full_pump(f,1.2)
  import native_career_phase_bridge as bridge
  actual=bridge.quote_player;seen=[]
  def spy(p,*args,**kw):seen.append((p.event.crit_add if p.event else 0,p.math.crit_add));return actual(p,*args,**kw)
  with patch.object(bridge,'quote_player',side_effect=spy):self.cast(f,e,19108001,5151);pump(f,4)
  self.assertEqual(len(seen),6);self.assertTrue(all(abs(a+b-.25)<1e-10 for a,b in seen),seen)
 def test_fenghuo_additional_duan_preserves_all_eight_original_ticks(self):
  f,e=self.ready();f.effect.powers[9]=(60,100)
  self.cast(f,e,19130001,5160);self.full_pump(f,.5);self.cast(f,e,19120001,5161);self.full_pump(f,3)
  hits=[v['spell']for k,v in f.events if k=='dungeon_player_hit']
  self.assertEqual(hits.count(19130001),8);self.assertEqual(hits.count(19120001),1)
  self.assertEqual(e._shendao_fenghuo_owner.done,set(range(1,11)));self.assertFalse(e._shendao_fenghuo_owner.active)
 def test_owned_fenghuo_failed_store_retries_same_phase_without_damage_resource_or_rng(self):
  f,e=self.ready();f.effect.powers[9]=(60,100);self.cast(f,e,19130001,5170);self.full_pump(f,.5);self.cast(f,e,19120001,5171)
  import native_shendao_fenghuo_owner as owned
  f.clock.advance(.3)
  raw=owned.poll(e)[0];before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('spin remaining Store')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.25);self.assertEqual(owned.poll(e),[raw]);f.r.accepted([raw]);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
  after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
 def test_other_actual_input_stops_remaining_spin(self):
  f,e=self.ready();self.cast(f,e,19130001,5180);self.full_pump(f,.5);self.cast(f,e,19120001,5181);self.full_pump(f,.6);f.clock.advance(.05)
  self.cast(f,e,19170201,5182);count=sum(k=='dungeon_player_hit'and v['spell']==19130001 for k,v in f.events)
  self.full_pump(f,3);self.assertEqual(sum(k=='dungeon_player_hit'and v['spell']==19130001 for k,v in f.events),count)
 def test_eight_actual_spin_miss_ticks_restore80_without_target(self):
  f,e=self.ready();f.effect.powers[9]=(0,100);x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+1000,y,z,l)
  self.cast(f,e,19130001,5190,target=0);self.full_pump(f,3.5)
  self.assertEqual(f.effect.powers[9],(80,100));self.assertEqual(f.r.boss['hp'][0],700000)
 def test_canghai_pojun_public_concurrent_spin_pulls_three_and_scales_stats(self):
  f,e=self.public(3,forms=(19030201,));f.skills.movement.sampled=True
  self.public_cast(f,e,19030001,5210);self.public_pump(f,1.2);self.public_cast(f,e,19130001,5211)
  self.public_pump(f,.15);self.public_cast(f,e,19120001,5212);self.public_pump(f,3.3)
  pulls=[v for k,v in f.events if k=='career_target_motion_committed']
  self.assertEqual(len(pulls),1);self.assertFalse(pulls[0]['cancelled']);self.assertEqual(len(pulls[0]['handled']),3)
  stats=e.state['career_semantics']['8']['statuses']['windfire']['modifiers'];self.assertTrue(all(v==1.1 for v in stats.values()))
  self.assertEqual(e._shendao_fenghuo_owner.done,set(range(1,11)))
 def test_actual_both_channels_apply_longzhu_tenpercent_incoming(self):
  import native_career_incoming as incoming
  for root in(19130001,19108001):
   f,e=self.ready();self.cast(f,e,root,5220);old=incoming.Controller.quote_damage;seen=[]
   def spy(ctl,*a,**kw):v=old(ctl,*a,**kw);seen.append(v);return v
   f.r.rng.seed(1)
   with patch.object(incoming.Controller,'quote_damage',new=spy):f.r._attack(f.f.terrain.point)
   self.assertEqual(len(seen),1);self.assertGreater(seen[0].original_damage,0)
   self.assertEqual(seen[0].damage_remaining,int(seen[0].original_damage*.9))
 def test_actual_duan_whiff_refunds30_and_no_flaw(self):
  f,e=self.ready();f.effect.powers[9]=(60,100);x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+3000,y,z,l)
  self.cast(f,e,19120001,5230,target=0);pump(f,2)
  self.assertEqual(f.effect.powers[9],(30,100));self.assertEqual(f.r.boss['hp'][0],700000)
 def test_actual_eagle_base_blind_distance_cost50_cd28(self):
  for distance,seconds in((1000,3),(2000,2),(2500,1.5)):
   f,e=self.ready();f.effect.powers[9]=(100,100);x,y,z,l=f.f.terrain.point
   f.r.boss.update(physical=(x+distance,y,z,l),wire=(x+distance,y,10,l));self.cast(f,e,19290001,5240)
   pump(f,.2);row=e.state['status']['career_controls'][str(f.r.boss['actor'])]
   self.assertEqual(row['control'],'blind');self.assertAlmostEqual(row['until']-100,seconds)
   self.assertEqual(f.effect.powers[9][0],50);self.assertEqual(f.r.cooldowns[f.r._cd_key(19290001)],128)
 def test_actual_zhuo_pojun_primary_and_two_neighbors_share_original_store(self):
  f,e=self.public(3,forms=(19112300,));f.skills.movement.sampled=True;before=copy.deepcopy(f.w.state)
  self.public_cast(f,e,19290001,5250);self.public_pump(f,.2)
  self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<m['hp'][0]for a,m in before['mobs'].items()))
  self.assertFalse(any(a.get('kind')=='area_damage_request' for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())))
 def test_actual_talang_near50crit_and_hongchen_plus500_range(self):
  f,e=self.ready((19107100,));import native_career_phase_bridge as bridge
  old=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append((kw['root'],v));return old(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):self.cast(f,e,19106001,5260);pump(f,.3)
  self.assertTrue(any(r==19106001 and v.get('crit_add')==.5 for r,v in seen));f.clock.advance(.8)
  self.cast(f,e,19104001,5261);row=e.pending['plan']['stages'][0]['row']
  self.assertEqual(row['_shendao_description_range']['add_cm'],500)
  self.assertEqual(row['selection']['distanceMax'],e.row(19104001)['selection']['distanceMax']+500)
  pump(f,.3);self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppression')
 def test_xiao_wuqu_actual_range_and_determination_bonus(self):
  import native_career_phase_bridge as bridge
  quotes=[]
  for forms,reach,factor in(((),600,1),((19107100,),800,1.55)):
   f,e=self.ready(forms);original=bridge.quote_player;before=f.r.boss['hp'][0]
   def capture(p,*args,**kwargs):
    q=original(p,*args,**kwargs)
    self.assertEqual(p.math.dingli_factor,factor);quotes.append(q);return q
   f.r.rng.seed(19)
   with patch.object(bridge,'quote_player',side_effect=capture):
    self.cast(f,e,19104001,5321)
    self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['distanceMax'],reach)
    pump(f,1)
   self.assertEqual(before-f.r.boss['hp'][0],quotes[-1]['damage'])
  self.assertEqual(len(quotes),2);ordinary,wuqu=quotes
  self.assertGreater(ordinary['dingli_damage'],0)
  self.assertAlmostEqual(wuqu['dingli_damage'],ordinary['dingli_damage']*1.55,delta=1)
  self.assertEqual(wuqu['damage'],ordinary['damage'])
 def test_xiao_issues_terrain_validated_approach_toward_selected_target(self):
  f,e=self.ready();x,y,z,l=f.f.terrain.point
  f.r.boss.update(physical=(x+500,y,z,l),wire=(x+500,y,500,l))
  target=f.r.boss['physical'];self.cast(f,e,19104001,5262);pump(f,1)
  issued=e.state['status']['career_motion_issued']
  self.assertEqual(issued['root'],19104001);self.assertTrue(issued['motion_issued'])
  self.assertFalse(issued['arrival_verified'])
  self.assertAlmostEqual(((issued['endpoint'][0]-target[0])**2+
                          (issued['endpoint'][1]-target[1])**2)**.5,100,delta=2)
 def test_actual_yingji_qisha_nonplayer_damage50percent(self):
  import native_career_phase_bridge as bridge
  for forms,factor in(((),1),((19108200,),1.5)):
   with self.subTest(forms=forms):
    f,e=self.ready(forms);old=bridge.bind_math;seen=[];hp=f.r.boss['hp'][0]
    def spy(v,**kw):
     if kw['root']==19170201:seen.append(old(v,**kw));return seen[-1]
     return old(v,**kw)
    with patch.object(bridge,'bind_math',side_effect=spy):self.cast(f,e,19170201,5265);pump(f,1)
    self.assertTrue(seen);self.assertEqual({m.damage_factor for m in seen},{factor})
    self.assertTrue(all(m.root==19170201 and m.target==f.r.boss['actor']for m in seen))
    hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==19170201]
    self.assertEqual(len(hits),1);self.assertGreater(hits[0]['damage'],0)
    self.assertEqual(hp-f.r.boss['hp'][0],hits[0]['damage'])
 def test_kuang_qisha_actual300ms_three_local_body_and_superarmor3point5(self):
  import native_career_phase_bridge as bridge
  for armor,factor in((False,1),(True,3.5)):
   with self.subTest(armor=armor):
    f,e=self.ready((19113200,));f.r.boss['super_armor']=armor;old=bridge.quote_player;seen=[]
    self.assertTrue({19113200,19113201,19113202}<=set(e.profile['deco_ids']))
    def spy(prepared,*args,**kw):
     result=old(prepared,*args,**kw);seen.append(prepared.math);return result
    with patch.object(bridge,'quote_player',side_effect=spy):
     self.cast(f,e,19108001,5270);self.assertEqual(e.pending['plan']['stages'][0]['delay'],300);pump(f,3)
    self.assertEqual(len({m.phase for m in seen}),4)
    self.assertEqual([m.skill for m in seen],[19108201]*3+[19108301])
    self.assertTrue(all(m.damage_factor==factor for m in seen))
    self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),4)

 def test_actual_xiao_qisha_fills_before_damage_and_following_attacks_keep_base_crit(self):
  f,e=self.ready((19107200,));f.effect.powers[9]=(0,100)
  self.cast(f,e,19104001,5280);self.assertEqual(f.effect.powers[9],(100,100))
  pump(f,1);f.clock.advance(.8)
  import native_career_phase_bridge as bridge
  old=bridge.quote_player;seen=[]
  def spy(p,*a,**kw):seen.append((p.math.root,p.math.force_crit));return old(p,*a,**kw)
  with patch.object(bridge,'quote_player',side_effect=spy):
   self.cast(f,e,19107001,5281);pump(f,1);f.clock.advance(.8);self.cast(f,e,19107001,5282);pump(f,1)
  self.assertEqual([critical for root,critical in seen],[False,False])
  self.assertNotIn('next_critical',e.state['career_semantics']['8']['statuses'])
 def test_public_xiao_qisha_fills_at_cast_and_only_adds_half_damage(self):
  import native_career_phase_bridge as bridge
  actual=[]
  for groups in((),(19107200,)):
   f,e=self.public(count=1,forms=groups);target=next(iter(f.w.visible));f.effect.powers[9]=(13,100)
   hp=f.w.state['mobs'][target]['hp'][0];seen=[];old=bridge.quote_player
   def spy(p,*args,**kwargs):
    q=old(p,*args,**kwargs);seen.append((p.math,q));return q
   with patch.object(bridge,'quote_player',side_effect=spy):
    self.public_cast(f,e,19104001,5283)
    self.assertEqual(f.effect.powers[9],(100 if groups else 13,100))
    self.public_pump(f,1)
   self.assertEqual(len(seen),1);m,q=seen[0];actual.append(q)
   self.assertEqual(m.damage_factor,1.5 if groups else 1);self.assertFalse(m.force_crit)
   self.assertEqual(hp-f.w.state['mobs'][target]['hp'][0],q['damage']);self.assertGreater(q['damage'],0)
  self.assertEqual(actual[0]['hits'][0]['original_fields'],actual[1]['hits'][0]['original_fields'])
  self.assertEqual(actual[0]['hits'][0]['raw_damage'],actual[1]['hits'][0]['raw_damage'])
  self.assertIn(actual[1]['damage'],(int(actual[0]['damage']*1.5),int(actual[0]['damage']*1.5)+1))
 def test_actual_xiao_pojun_drinking_resets_fenghuo_and_elite_execution_recovers(self):
  f,e=self.ready((19107300,));self.cast(f,e,19130001,5290);pump(f,3.5);f.clock.advance(.8)
  f.r.boss['hp']=(1,700000);f.r.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_ELITE'))
  draft=copy.deepcopy(f.store.state);mx=draft.powers[0][1];draft.powers[0]=(mx//2,mx);draft.powers[4]=(0,draft.powers[4][1])
  draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(f.r.boss['hp']);f.store._commit(draft)
  f.effect.powers[0]=draft.powers[0];f.effect.powers[4]=draft.powers[4];f.effect.powers[9]=(0,100)
  self.cast(f,e,19104001,5291);pump(f,1)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertGreater(f.effect.powers[0][0],mx//2)
  self.assertGreaterEqual(f.effect.powers[9][0],20);self.assertGreaterEqual(f.effect.powers[4][0],50)
  self.assertLessEqual(f.r.cooldowns.get(f.r._cd_key(19130001),0),f.clock())
  self.assertLessEqual(f.r.cooldowns.get(f.r._cd_key(19104001),0),f.clock())
 def test_actual_yingji_pojun_cast_at_original_position_preserves_kuang_cooldown(self):
  f,e=self.ready((19108300,));self.cast(f,e,19108001,5300);pump(f,3.5);f.clock.advance(.8)
  key=f.r._cd_key(19108001);before=f.r.cooldowns[key];origin=f.f.terrain.point
  self.cast(f,e,19170201,5301);pump(f,1)
  self.assertEqual(f.r.cooldowns[key],before);self.assertEqual(f.f.terrain.point,origin)
  self.assertNotEqual(e.state.get('status',{}).get('career_motion_issued',{}).get('root'),19170201)
 def test_actual_canghai_wuqu_second_press_activates_once_preserves_reduced_cd(self):
  f,e=self.ready((19030001,));f.effect.powers[9]=(0,100);self.cast(f,e,19030001,5310)
  end=f.r.cooldowns[f.r._cd_key(19030001)];self.full_pump(f,.3);self.cast(f,e,19030001,5311);self.full_pump(f,1.1)
  self.assertEqual(f.effect.powers[9][0],20);self.assertEqual(f.r.cooldowns[f.r._cd_key(19030001)],end)
  self.assertEqual(end,157);self.assertEqual(e.row(19030001)['cdLength'],57000)
  self.assertIn('canghai',e.state['career_semantics']['8']['statuses'])
 def test_actual_npc_break_escape_clears_source_and_attack_recovers_dingli(self):
  f,e=self.ready();import native_career_self_conditions as condition
  from native_entry_runtime import _snapshot
  f.effect.powers[3]=(1,f.effect.powers[3][1]);f.r._attack(f.f.terrain.point)
  context=lambda:_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True))
  self.assertTrue(condition.facts(e,context())['source_dingli_broken']);self.assertEqual(f.effect.powers[3][0],0)
  self.cast(f,e,19190001,5320);self.assertIs(condition.facts(e,context())['source_dingli_broken'],False)
  self.assertEqual(f.effect.powers[3][0],0);pump(f,1);self.assertGreater(f.effect.powers[3][0],0)
 def test_actual_escape_store_failure_preserves_broken_source_and_resources(self):
  f,e=self.ready();import native_career_self_conditions as condition
  f.effect.powers[3]=(1,f.effect.powers[3][1]);f.r._attack(f.f.terrain.point)
  before=copy.deepcopy((e.state,f.effect.powers,f.store.state));disk=f.store.path.read_bytes()
  from static.world_mobs.test_world_mob_runtime import request
  raw=request(19190001,5330,f.r.boss['actor'],actor=e.actor,direction=0)
  with patch.object(f.store,'_commit',side_effect=OSError('escape Store')):f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertEqual((e.state,f.effect.powers,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse(e.state['status'][condition.KEY]['cleared'])
 def test_actual_kuang_pojun_extended_body_reaches900_and_final_scalar_once(self):
  f,e=self.ready((19113300,));x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+900,y,z,l),wire=(x+900,y,10,l))
  self.cast(f,e,19108001,5340);stages=e.pending['plan']['stages'];self.assertAlmostEqual(stages[1]['row']['selection']['distanceMax'],960,places=3)
  self.assertAlmostEqual(stages[-1]['row']['selection']['distanceMax'],1200,places=3)
  import native_career_phase_bridge as bridge
  old=bridge.bind_math;seen=[]
  def spy(v,**kw):seen.append(v);return old(v,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):pump(f,3)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),6)
  self.assertTrue(all(v.get('damage_multiplier',1)==1 for v in seen),'原经脉末击2倍已组合，机制不重复乘算')

if __name__=='__main__':unittest.main(verbosity=2)
