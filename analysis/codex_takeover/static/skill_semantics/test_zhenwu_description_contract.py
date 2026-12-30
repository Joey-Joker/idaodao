"""真武描述契约：实际施法、命中、冷却和临时存档回归。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_zhenwu_control_channel as control_fixture
from static.combat.test_entry_world import fixture as public
from native_dungeon_damage import TYPE_WIRES
import native_career_sequence as sequence
import native_career_tick_owner as tick


class DescriptionContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  control_fixture.ControlChannelTests.setUpClass()
  cls.profiles=control_fixture.ControlChannelTests.profiles
 def ready(self,**kwargs):return control_fixture.ControlChannelTests.ready(self,**kwargs)
 def cast(self,*args,**kwargs):return control_fixture.ControlChannelTests.cast(self,*args,**kwargs)
 def test_base_and_all_forms_finish_array_early_once_without_recharging_cooldown(self):
  for group in (None,18109501,18109601,18109701):
   with self.subTest(group=group):
    f,w,e=self.ready(private=True,group=group)
    self.cast(f,w,e,18109501)
    original_cd=copy.deepcopy(w.cooldowns)
    f.clock.advance(3)
    self.cast(f,w,e,18109501,flow=2)
    array=e.state['career_semantics']['0']['statuses']['shouzhong_array']
    self.assertEqual((array['ready_at'],array['until']),(f.clock(),f.clock()+20))
    self.assertEqual(w.cooldowns,original_cd)
    self.assertFalse(sequence.allows_recast(e,e.scope,18109501))
    self.assertNotIn(18109501,e._career_recast_views)
    raw=public.request(18109501,3,0)
    self.assertIsNotNone(w.preflight(0x172,raw))
 def test_naturally_charged_array_closes_recast_but_can_still_be_claimed(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  f,w,e=self.ready(private=True)
  self.cast(f,w,e,18109501)
  aura=e.state['buffs'][str(e.actor)]['181501'];remove=build_buff_remove(e.actor,181501,aura['serial'])
  origin=f.f.terrain.point
  f.f.terrain.point=(origin[0]+500,*origin[1:])
  f.clock.advance(10)
  self.assertFalse(sequence.allows_recast(e,e.scope,18109501))
  packets=tick.poll(e)
  self.assertEqual(packets.count(remove),1)
  self.assertFalse(e._buff(e.state,e.actor,181501,f.clock()))
  ready=e.state['buffs'][str(e.actor)]['181503']
  self.assertEqual(ready['until'],f.clock()+20)
  self.assertEqual(packets.count(build_buff_add(e.actor,181503,e.actor,ready['serial'],20000)),1)
  self.assertIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
  f.f.terrain.point=origin;f.clock.advance(1)
  self.assertEqual(tick.poll(e).count(build_buff_remove(e.actor,181503,ready['serial'])),1)
  self.assertNotIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
  self.assertEqual(f.effect.powers[9],(100,100))
  self.assertEqual(f.effect.powers[10],(3,3))
 def test_ready_array_expires_twenty_seconds_after_early_completion(self):
  from native_buff_protocol import build_buff_remove
  f,w,e=self.ready(private=True)
  f.effect.powers.update({9:(1,100),10:(1,3)})
  self.cast(f,w,e,18109501)
  origin=f.f.terrain.point;f.f.terrain.point=(origin[0]+500,*origin[1:])
  f.clock.advance(3);self.cast(f,w,e,18109501,flow=2)
  ready=e.state['buffs'][str(e.actor)]['181503'];self.assertEqual(ready['until'],f.clock()+20)
  f.clock.advance(20);f.f.terrain.point=origin
  self.assertEqual(tick.poll(e).count(build_buff_remove(e.actor,181503,ready['serial'])),1)
  self.assertNotIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
  self.assertEqual((f.effect.powers[9],f.effect.powers[10]),((1,100),(1,3)))
 def test_shouzhong_wuqu_increases_real_one_second_dingli_restore_by_33_percent(self):
  for group,expected in ((None,10),(18109501,13)):
   with self.subTest(group=group):
    f,w,e=self.ready(private=True,group=group)
    f.effect.powers[3]=(0,100)
    self.cast(f,w,e,18109501)
    f.clock.advance(1.1)
    tick.poll(e)
    self.assertEqual(f.effect.powers[3],(expected,100))
    f.clock.advance(.9)
    tick.poll(e)
    self.assertEqual(f.effect.powers[3],(2*expected,100))
 def test_pojun_slows_yang_decay_only_outside_combat(self):
  for group,in_combat,interval in ((None,False,60),(18108300,False,600),(18108300,True,60)):
   with self.subTest(group=group,in_combat=in_combat):
    f,w,e=self.ready(private=True,group=group);f.effect.powers[10]=(2,3);w.boss['aggro']=in_combat
    context=tick._snapshot(w,e);context['battle']=not in_combat
    facts,_=tick._facts(w,e,context);self.assertIs(facts['in_combat'],in_combat)
    start=f.clock();tick.poll(e)
    decay=e.state['career_semantics']['0']['statuses']['yang_decay']
    self.assertEqual(decay['next_tick'],start+interval)
    f.clock.advance(interval);tick.poll(e)
    self.assertEqual(f.effect.powers[10],(1,3))
 def test_scene_reset_retires_charge_aura_without_claiming_resources(self):
  from native_buff_protocol import build_buff_remove
  f,w,e=self.ready(private=True)
  self.cast(f,w,e,18109501)
  aura=e.state['buffs'][str(e.actor)]['181501'];remove=build_buff_remove(e.actor,181501,aura['serial'])
  before=copy.deepcopy(f.effect.powers)
  e.reset()
  self.assertIsNone(e.state)
  self.assertEqual(e.poll().count(remove),1)
  self.assertNotIn(remove,e.poll())
  self.assertEqual(f.effect.powers,before)
 def test_failed_early_array_save_retains_original_charge_and_recast_permission(self):
  f,w,e=self.ready(private=True)
  self.cast(f,w,e,18109501);f.clock.advance(1)
  before=copy.deepcopy((e.state,w.cooldowns,w.store.state));disk=w.store.path.read_bytes()
  raw=public.request(18109501,2,0);self.assertIsNone(w.preflight(0x172,raw))
  with patch.object(w.store,'_commit',side_effect=OSError('isolated early-array Store failure')):
   w.accepted(e.handle_entry(18109501,2,0,0)or[])
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,w.cooldowns,w.store.state),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  self.assertTrue(sequence.allows_recast(e,e.scope,18109501))
 def guixuan(self,group,*,immune=False,armored=False,first_at_one_hp=False):
  f,w,e=self.ready(group=group);f.skills.update_profile(e.profile)
  # 原公共fixture起始角色为五毒，切到真武时同步其真实资源上限与场景格式。
  w.scene=f.c.npcs.scene='a'*32;w.state['scene']=w.scene
  origin=f.f.terrain.pos
  for n,node in enumerate(w.state['mobs'].values()):
   node['scene']=w.scene
   node['physical_position']=(origin[0]+400,origin[1]+n*50,*origin[2:])
   if armored:node['super_armor']=True
  actors=sorted(w.state['mobs'])
  if first_at_one_hp:
   first=w.state['mobs'][actors[0]]
   first['hp']=(1,first['hp'][1])
   w.entries[first['point_id']]['hp']=first['hp']
  if immune:w.state['mobs'][actors[-1]]['control_immune']=True
  # 小额真实伤害保留两只靶怪，便于核验同一首击的范围控制。
  for index in (7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):e.profile['fight'][index]=1
  draft=copy.deepcopy(w.store.state)
  for index in (0,1):
   draft.powers[index]=(e.profile['powers'][index],e.profile['powers'][index])
   f.effect.powers[index]=draft.powers[index]
  w.store._commit(draft)
  if armored:f.effect.powers[9]=(0,100)
  self.cast(f,w,e,18112101,target=actors[-1] if armored else actors[0])
  for _ in range(40):
   packets=f.skills.poll_replies();w.accepted(packets)
   hits=[v for k,v in f.events if k=='world_mob_hit']
   if hits:
    self.assertEqual({v['actor']for v in hits},set(actors))
    return f,w,e,actors
   f.f.clock.now+=.05
  self.fail('归玄首个实际范围命中未发生')
 def test_guixuan_qisha_first_armored_contact_can_differ_from_selected_npc(self):
  f,w,e,actors=self.guixuan(18112200,armored=True)
  anchor,= [value for name,value in e.state['career_semantics']['0']['statuses'].items() if name.startswith('guixuan_follow:')]
  self.assertEqual(anchor['actor'],actors[0])
  x,y,z,layer=f.f.terrain.pos
  for actor,tx,ty in ((actors[0],x-1200,y-500),(actors[1],x+899,y)):
   w.state['mobs'][actor].update(physical_position=(tx,ty,z,layer),wire_position=(tx,ty,z/2,layer))
  f.drain(5)
  actual=[v['actor']for k,v in f.events if k=='world_mob_hit']
  self.assertEqual(actual,actors+[actors[0]]*4)
  self.assertEqual(f.effect.powers[9],(60,100))

 def test_guixuan_qisha_keeps_first_contact_when_that_npc_dies_on_hit(self):
  f,w,e,actors=self.guixuan(18112200,armored=True,first_at_one_hp=True)
  self.assertFalse(w.state['mobs'][actors[0]]['alive'])
  self.assertEqual(f.effect.powers[9],(20,100))
  x,y,z,layer=f.f.terrain.pos
  w.state['mobs'][actors[1]].update(physical_position=(x-1500,y,z,layer),wire_position=(x-1500,y,z/2,layer))
  f.drain(4)
  hits=[v['actor'] for k,v in f.events if k=='world_mob_hit']
  self.assertEqual(hits,actors)

 def test_guixuan_wuqu_first_hit_suppresses_each_actual_area_target(self):
  f,w,e,actors=self.guixuan(18112100)
  controls=e.state['status']['career_controls']
  self.assertEqual({a:controls[str(a)]['control']for a in actors},{a:'suppression'for a in actors})
 def test_guixuan_wuqu_applies_native_damage_once_with_short_charge_and_first_suppression(self):
  from native_career_phase_bridge import quote_player
  observed={}
  for group in (None,18112100):
   quotes=[]
   def record(phase,*args,**kwargs):
    result=quote_player(phase,*args,**kwargs)
    if phase is not None and phase.issued['root']==18112101:
     quotes.extend((hit['original_fields'],hit['raw_damage'],phase.math.damage_factor)for hit in result['hits'])
    return result
   with patch('native_career_phase_bridge.quote_player',side_effect=record):
    f,w,e,actors=self.guixuan(group)
   self.assertEqual(len(quotes),len(actors))
   stages=e.pending['plan']['stages']
   self.assertEqual([stage['skill']for stage in stages],[18112301]+[18112201]*4)
   self.assertNotIn(18112401,e.rows)
   self.assertFalse(e.handles(18112401))
   observed[group]=(stages[1]['delay'],quotes)
   if group is not None:
    controls=e.state['status']['career_controls']
    self.assertEqual([controls[str(a)]['control']for a in actors],['suppression']*len(actors))
   self.doCleanups()
  delay,base=observed[None];shortened,wuqu=observed[18112100]
  self.assertEqual(delay-shortened,300)
  for (plain,original,factor),(enhanced,raw,enhanced_factor) in zip(base,wuqu,strict=True):
   self.assertEqual((factor,enhanced_factor),(1,1))
   for key in ('m_fLifeDamageFactor','m_fLifeDamageParam'):
    self.assertAlmostEqual(enhanced[key],plain[key]*1.2,delta=1e-6)
   self.assertAlmostEqual(raw,original*1.2,delta=1)
 def test_guixuan_pojun_uses_original_short_charge_and_keeps_five_waves(self):
  from native_career_phase_bridge import quote_player
  _,_,e,_=self.guixuan(None)
  base=e.pending['plan']['stages'][1:]
  self.doCleanups()
  factors=[]
  def record(phase,*args,**kwargs):
   result=quote_player(phase,*args,**kwargs)
   if phase is not None and phase.issued['root']==18112101:
    self.assertGreater(result['damage'],0)
    factors.append(phase.math.damage_factor)
   return result
  with patch('native_career_phase_bridge.quote_player',side_effect=record):
   _,_,e,actors=self.guixuan(18112300)
  stages=e.pending['plan']['stages'][1:]
  self.assertEqual(stages[0]['delay'],base[0]['delay']-300)
  self.assertEqual([stage['skill']for stage in stages],[18112201]*5)
  self.assertAlmostEqual(sum(stage['hold']for stage in stages)-sum(stage['hold']for stage in base),.7)
  # 两个目标均为 NPC，破军按命中玩家人数增伤。
  self.assertEqual(factors,[1.0]*len(actors))
 def test_guixuan_wuqu_area_respects_each_targets_control_immunity(self):
  f,w,e,actors=self.guixuan(18112100,immune=True)
  self.assertTrue(e.controlled(actors[0]));self.assertFalse(e.controlled(actors[1]))
 def test_base_guixuan_multi_target_hit_does_not_gain_single_target_knockdown(self):
  f,w,e,actors=self.guixuan(None)
  self.assertTrue(all(not e.controlled(a)for a in actors))


if __name__=='__main__':unittest.main()
