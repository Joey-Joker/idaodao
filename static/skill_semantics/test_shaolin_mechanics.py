"""Pure Shaolin per-clause effects, unknown facts and real temporary Store IO."""
from pathlib import Path
import copy
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_shaolin_mechanics as s

ACTOR=281475032260659;TARGET=(2<<48)+991;SCOPE=(ACTOR,10001,'shaolin',0)

class ShaolinTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.base=load_profiles(130)[6]
 def setUp(self):
  self.profile=copy.deepcopy(self.base);self.state={'unrelated':[1],NAMESPACE:{'5':{'kept':True}}}
  self.powers={0:(500,1000),1:(100,100),4:(500,1000),9:(50,100)}
  self.now=100.;self.serial=0;self.plans=[]
 def select(self,g):
  self.profile['_knack_deco_groups']=[g];self.profile['deco_ids']=expand_groups([g])
 def context(self,root,**kw):
  self.serial+=1
  c=dict(scope=SCOPE,powers=copy.deepcopy(self.powers),now=self.now,root=root,
   phase=root,flow=self.serial,generation=1,ordinal=1,event_id=str(self.serial),
   target=TARGET,target_alive=True,target_is_enemy=True,target_is_player=False,
   target_super_armor=False,target_hp_before=(1000,1000),target_is_elite=False,
   hit=True,damage=100,killed=False,target_count=1,accepted=True,battle=True,
   native_angry_stance=False,position=(1000,1000,1000,0))
  c.update(kw);return c
 def apply(self,event,root,**kw):
  c=self.context(root,**kw);before=copy.deepcopy((self.profile,self.state,self.powers))
  p=s.evaluate(event,self.profile,self.state,c)
  self.assertEqual((self.profile,self.state,self.powers),before)
  p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.powers.update(p.power_changes());self.plans.append(p)
  self.assertEqual(self.state['unrelated'],[1]);self.assertEqual(self.state[NAMESPACE]['5'],{'kept':True})
  return p
 def actions(self,kind=None):
  a=[a for p in self.plans for a in p.actions];return a if kind is None else[x for x in a if x['kind']==kind]
 def second(self,root):
  self.apply('cast',root,flow=80);return self.apply('cast',root,flow=81)
 def feature(self,f):
  group={59102:11003012,59103:11003013,59104:11003011,59302:11001010,59303:11001009,
   59304:11001008,59502:11008012,59503:11008011,59504:11008013,59702:11009022,
   59703:11009021,59704:11009023,59902:11002012,59903:11002011,59904:11002013,
   60002:11013013,60003:11013012,60004:11013011}
  if f.startswith('knack.'):self.select(group[int(f.split('.')[1])])
  if f=='basic.area':self.apply('before_damage',s.BASIC)
  elif f in('basic.zen','basic.cd'):self.apply('hit',s.BASIC,phase=11001301)
  elif f=='stance.gates':self.apply('cast',s.BASIC)
  elif f=='stance.toggle':self.apply('cast',s.STANCE)
  elif f in('stance.battle','stance.drain'):
   self.apply('cast',s.STANCE);self.now+=1;self.apply('tick',0,battle=f=='stance.battle')
  elif f=='bodhi.first':self.apply('cast',s.BODHI)
  elif f in('bodhi.followup','bodhi.execute','bodhi.elite'):
   self.second(s.BODHI)
   if f=='bodhi.execute':self.apply('before_damage',s.BODHI,flow=81,target_hp_before=(200,1000))
   if f=='bodhi.elite':self.apply('hit',s.BODHI,flow=81,killed=True,target_is_elite=True)
  elif f=='bodhi.enhance':self.apply('cast',s.BODHI);self.apply('before_damage',s.BASIC)
  elif f in('dash.area','king.area'):self.apply('before_damage',s.DASH if f=='dash.area'else s.KING)
  elif f.endswith('.air'):
   root={'dash':s.DASH,'luohan':s.LUOHAN,'mirror':s.MIRROR,'ash':s.ASH,'ferry':s.FERRY}[f.split('.')[0]]
   self.apply('cast',root,source_airborne=True,native_angry_stance=root in s.NU_ONLY)
  elif f in('dash.longzhu','ash.longzhu'):
   self.apply('cast',s.DASH if f.startswith('dash')else s.ASH,longzhu_earned=True,native_angry_stance=True)
  elif f=='luohan.first':self.apply('hit',s.LUOHAN)
  elif f=='luohan.second':self.second(s.LUOHAN);self.apply('hit',s.LUOHAN,flow=81)
  elif f=='luohan.area':self.second(s.LUOHAN);self.apply('before_damage',s.LUOHAN,flow=81)
  elif f=='luohan.stance':self.apply('cast',s.LUOHAN)
  elif f=='king.armor':self.apply('cast',s.KING,native_angry_stance=True);self.apply('incoming',0,incoming_control_ordinary=True)
  elif f=='king.cd':self.apply('hit',s.KING)
  elif f in('mirror.cleanse','mirror.stance','mirror.retreat'):
   self.apply('cast',s.MIRROR,native_angry_stance=True)
   if f=='mirror.retreat':self.apply('incoming',0,incoming_ordinary=True,incoming_control_ordinary=True)
  elif f.startswith('hear.'):
   self.apply('cast',s.HEAR)
   if f=='hear.knockback':self.apply('hit',s.HEAR,phase=s.HEAR,damage_source='owner',hit=False,damage=0)
  elif f.startswith('array.'):
   self.apply('cast',s.ARRAY)
   if f=='array.periodic':self.now+=1;self.apply('tick',0)
   else:self.apply('incoming',0,incoming_ordinary=True,incoming_control_ordinary=True)
  elif f=='ash.rush':self.apply('cast',s.ASH,native_angry_stance=True)
  elif f.startswith('wusheng.'):
   self.apply('cast',s.WUSHENG)
   if f=='wusheng.stats':self.apply('before_damage',s.BASIC)
   if f=='wusheng.once':self.second(s.LUOHAN);self.apply('before_damage',s.LUOHAN,flow=81)
   if f=='wusheng.zen':self.now+=1;self.apply('tick',0,battle=None)
  elif f=='xp.stance':self.apply('cast',s.XP);self.now+=1;self.apply('tick',0,battle=None)
  elif f=='passive.scaling':self.apply('before_damage',s.BASIC)
  elif f=='passive.defense':self.apply('incoming',0,native_angry_stance=True)
  elif f=='knack.59102':self.apply('hit',s.BODHI)
  elif f in('knack.59103','knack.59104'):
   self.apply('cast',s.BODHI,flow=81);self.apply('before_damage',s.BODHI,flow=81)
  elif f=='knack.59302':self.apply('hit',s.ARRAY)
  elif f=='knack.59303':self.apply('before_damage',s.ARRAY,target_count=3)
  elif f=='knack.59304':
   self.apply('cast',s.ARRAY);self.apply('incoming',0,attacker=TARGET,attacker_is_player=False,
    attacker_is_enemy=True,incoming_is_attack=True,distance_cm=3000)
  elif f=='knack.59502':self.apply('cast',s.ASH,native_angry_stance=True)
  elif f=='knack.59503':self.apply('before_damage',s.ASH)
  elif f=='knack.59504':self.apply('hit',s.ASH,killed=True)
  elif f in('knack.59702','knack.59704'):
   self.second(s.LUOHAN);self.apply('before_damage',s.LUOHAN,flow=81,target_count=1 if f.endswith('2')else 4)
  elif f=='knack.59703':self.apply('before_damage',s.LUOHAN,target_super_armor=True)
  elif f=='knack.59902':self.apply('before_damage',s.DASH,target_is_player=True)
  elif f=='knack.59903':self.apply('hit',s.DASH)
  elif f=='knack.59904':self.apply('before_damage',s.DASH,target_player_count=3)
  elif f.startswith('knack.600'):self.apply('cast',s.WUSHENG)
  else:raise AssertionError('Missing feature scenario '+f)

 def test_bodhi_followup_exact_five_seconds_no_free_reopen(self):
  self.apply('cast',s.BODHI,flow=1);self.now=104.999
  p=self.apply('cast',s.BODHI,flow=2);self.assertEqual(p.power_changes(),{})
  self.assertEqual(p.actions[0]['stage'],2);self.assertFalse(p.actions[0]['charge_again'])
  self.now=105
  with self.assertRaisesRegex(ValueError,'window closed'):self.apply('cast',s.BODHI,flow=3,requested_stage=2)
 def test_same_flow_not_second_cast_and_hidden_child_cannot_cast(self):
  self.apply('cast',s.BODHI,flow=1)
  with self.assertRaises(ValueError):self.apply('cast',s.BODHI,flow=1)
  with self.assertRaises(ValueError):self.apply('cast',11003301)
 def test_stance_fee_insufficient_and_zero_force_ya(self):
  self.powers[9]=(9,100)
  with self.assertRaises(ValueError):self.apply('cast',s.STANCE)
  self.assertEqual(self.powers[9],(9,100))
  self.powers[9]=(11,100);self.apply('cast',s.STANCE)
  self.now+=1;self.apply('tick',0,battle=None)
  self.assertEqual(self.powers[9],(0,100));self.assertEqual(self.state[NAMESPACE]['6']['counters']['stance'],'ya')
 def test_stance_gate_and_explicit_counters_do_not_toggle_wrongly(self):
  self.apply('cast',s.LUOHAN,flow=1);self.apply('cast',s.HEAR,flow=2)
  self.assertEqual(self.state[NAMESPACE]['6']['counters']['stance'],'nu')
  with self.assertRaises(ValueError):self.apply('cast',s.BASIC)
  self.apply('cast',s.MIRROR);self.assertEqual(self.state[NAMESPACE]['6']['counters']['stance'],'ya')
  self.assertTrue(all(a.get('native_buff')==110100 for a in self.actions('stance')))
 def test_unknown_stance_uses_live_native_buff_before_root_gate(self):
  self.state['buffs']={str(ACTOR):{'110100':{'until':self.now+10}}}
  c=self.context(s.ASH,native_angry_stance=None)
  p=s.evaluate('cast',self.profile,self.state,c)
  self.assertEqual(p.install(self.state)[NAMESPACE]['6']['counters']['stance'],'nu')
  with self.assertRaises(ValueError):s.evaluate('cast',self.profile,self.state,self.context(s.BASIC,native_angry_stance=None))
 def test_ticks_no_backlog_or_zero_time_farming_and_wusheng_expiry(self):
  self.apply('cast',s.WUSHENG);self.now+=1;self.apply('tick',0,battle=None)
  self.assertEqual(self.powers[9],(52,100))
  self.apply('tick',0,battle=None);self.assertEqual(self.powers[9],(52,100))
  self.now+=1000;self.apply('tick',0,battle=None)
  self.assertEqual(self.powers[9],(50,100));self.assertFalse(self.state[NAMESPACE]['6']['statuses'])
 def test_xp_no_drain_only_while_bounded_sequence_lease(self):
  self.apply('cast',s.XP);self.now+=1;self.apply('tick',0,battle=None)
  self.assertEqual(self.powers[9],(50,100))
  self.now+=1;self.apply('tick',0,battle=None,xp_sequence_active=False)
  self.assertEqual(self.powers[9],(48,100))
 def test_unknown_target_facts_never_npc_armor_elite_or_single(self):
  for gid,root in((11008011,s.ASH),(11009021,s.LUOHAN),(11002011,s.DASH),(11001009,s.ARRAY)):
   self.select(gid);p=self.apply('before_damage',root,target_is_player=None,target_super_armor=None,target_count=None)
   self.assertNotIn('damage_multiplier',p.modifiers)
  self.select(11002012);p=self.apply('hit',s.DASH,target_count=None)
  self.assertFalse(any(a['kind']=='control'for a in p.actions))
 def test_no_hit_no_kill_no_repeat_cooldown_aoe(self):
  p=self.apply('hit',s.KING,hit=False);self.assertFalse(p.actions)
  a=self.apply('hit',s.KING,flow=42);b=self.apply('hit',s.KING,flow=42,target=TARGET+1)
  self.assertEqual(len(a.actions),1);self.assertFalse(b.actions)
 def test_bodhi_second_crit_elite_precise_no_first_stage_reward(self):
  self.apply('cast',s.BODHI,flow=1)
  p=self.apply('before_damage',s.BODHI,flow=1,target_hp_before=(1,1000));self.assertNotIn('force_crit',p.modifiers)
  self.apply('cast',s.BODHI,flow=2)
  p=self.apply('before_damage',s.BODHI,flow=2,target_hp_before=(201,1000));self.assertNotIn('force_crit',p.modifiers)
  p=self.apply('before_damage',s.BODHI,flow=2,target_hp_before=(200,1000));self.assertEqual(p.modifiers['force_crit'],1)
  self.apply('hit',s.BODHI,flow=2,killed=True,target_is_elite=None);self.assertEqual(self.powers[0],(500,1000))
 def test_luohan_qisha_single_stage_and_fourfold_only_for_armored_npc(self):
  self.select(11009021);self.apply('cast',s.LUOHAN,flow=1)
  self.assertNotIn('luohan_window',self.state[NAMESPACE]['6']['statuses'])
  with self.assertRaisesRegex(ValueError,'仅有一段'):self.apply('cast',s.LUOHAN,flow=2,requested_stage=2)
  for player,armor,factor in((False,True,4),(True,True,1),(False,None,1),(None,True,1)):
   plan=self.apply('before_damage',s.LUOHAN,target_is_player=player,target_super_armor=armor)
   self.assertEqual(plan.modifiers.get('damage_multiplier',1),factor)
 def test_dash_forms_require_actual_players_and_one_cooldown_per_cast(self):
  self.select(11002012)
  for player,count,factor in((True,1,1.3),(True,2,1),(False,1,1),(True,None,1)):
   quote=self.apply('before_damage',s.DASH,target_is_player=player,target_count=count)
   self.assertEqual(quote.modifiers.get('damage_multiplier',1),factor)
  self.select(11002013)
  for players,factor in((0,1),(1,1),(2,1.1),(7,1.5)):
   quote=self.apply('before_damage',s.DASH,target_count=8,target_player_count=players)
   self.assertAlmostEqual(quote.modifiers.get('damage_multiplier',1),factor)
  self.select(11002011)
  for kwargs in(dict(target_is_player=True),dict(hit=False,damage=0,actual_attack_landed=False)):
   self.assertFalse(self.apply('hit',s.DASH,flow=80,**kwargs).actions)
  hit=self.apply('hit',s.DASH,flow=80,hit=False,damage=0,actual_attack_landed=True)
  self.assertEqual([(a['skill'],a['delta_ms'])for a in hit.actions],[(s.ASH,-11000)])
  self.assertFalse(self.apply('hit',s.DASH,flow=80,target=TARGET+1).actions)
 def test_array_pojun_reflect_range_and_cadence_shared_by_attackers(self):
  self.select(11001008);self.apply('cast',s.ARRAY)
  for offset,distance,attacker,expected in((0,3001,TARGET,False),(0,3000,TARGET,True),
    (.499,100,TARGET+1,False),(.5,100,TARGET+1,True),(3,100,TARGET,False)):
   self.now=100+offset
   plan=self.apply('incoming',0,attacker=attacker,attacker_is_player=False,attacker_is_enemy=True,
    incoming_is_attack=True,distance_cm=distance)
   self.assertEqual([a['target']for a in plan.actions if a['kind']=='counter_attack'],[attacker]if expected else[])
 def test_basic_third_phase_rewards_once_for_multiple_real_targets(self):
  p=self.apply('hit',s.BASIC,phase=11001301,flow=90)
  self.assertEqual(p.power_changes()[9],(60,100))
  self.assertEqual(p.actions[0]['delta_ms'],-3000)
  p=self.apply('hit',s.BASIC,phase=11001301,flow=90,target=TARGET+1)
  self.assertFalse(p.power_changes());self.assertFalse(p.actions)
 def test_basic_landed_hit_rewards_survive_zero_hp_damage(self):
  self.apply('cast',s.BODHI,flow=90)
  for phase,delta in((11001101,-2000),(11001301,-3000)):
   p=self.apply('hit',s.BASIC,phase=phase,flow=91,hit=False,damage=0,actual_attack_landed=True)
   self.assertEqual(p.actions[0]['delta_ms'],delta)
   if phase==11001301:self.assertEqual(p.power_changes()[9],(70,100))
  p=self.apply('hit',s.BASIC,phase=11001301,flow=92,hit=False,damage=0,actual_attack_landed=False)
  self.assertFalse(p.power_changes());self.assertFalse(p.actions)
 def test_empower_consumed_once_but_all_targets_of_one_second_benefit(self):
  self.apply('cast',s.WUSHENG);self.second(s.LUOHAN)
  p=self.apply('before_damage',s.LUOHAN,flow=81);self.assertEqual(p.modifiers['damage_multiplier'],1.5)
  p=self.apply('before_damage',s.LUOHAN,flow=81,target=TARGET+1);self.assertEqual(p.modifiers['damage_multiplier'],1.5)
  self.apply('cast',s.LUOHAN,flow=82);self.apply('cast',s.LUOHAN,flow=83)
  p=self.apply('before_damage',s.LUOHAN,flow=83);self.assertNotIn('damage_multiplier',p.modifiers)
 def test_ordinary_immunity_does_not_block_unknown_or_special(self):
  self.apply('cast',s.ARRAY)
  p=self.apply('incoming',0,incoming_ordinary=None,incoming_control_ordinary=None)
  self.assertNotIn('incoming_damage_multiplier',p.modifiers);self.assertNotIn('immune_control',p.modifiers)
  self.now+=6;p=self.apply('incoming',0,incoming_ordinary=True)
  self.assertNotIn('incoming_damage_multiplier',p.modifiers)
 def test_dead_actor_cannot_resurrect_and_reset_keeps_other_namespaces(self):
  self.apply('cast',s.WUSHENG);self.powers[0]=(0,1000)
  with self.assertRaises(ValueError):self.apply('cast',s.BODHI)
  p=self.apply('tick',0);self.assertFalse(p.power_changes());self.assertEqual(self.state[NAMESPACE]['6']['statuses'],{})
 def test_same_event_duplicate_and_scene_new_flow_allowed(self):
  c=self.context(s.BODHI,flow=1,event_id='same');p=s.evaluate('cast',self.profile,self.state,c)
  self.state=p.install(self.state);self.powers.update(p.power_changes())
  c['powers']=self.powers;p=s.evaluate('cast',self.profile,self.state,c);self.assertTrue(p.duplicate);self.assertFalse(p.actions)
  c['scope']=(ACTOR,10001,'new-scene',0)
  p=s.evaluate('cast',self.profile,self.state,c);self.assertFalse(p.duplicate);self.assertEqual(p.power_changes()[9],(70,100))
 def test_cas_rejects_profile_power_scope_and_ledger_changes(self):
  c=self.context(s.STANCE);p=s.evaluate('cast',self.profile,self.state,c)
  for field in('powers','scope'):
   changed=copy.deepcopy(c)
   if field=='powers':changed['powers'][9]=(49,100)
   else:changed['scope']=(ACTOR,1,'x',2)
   with self.assertRaises(ValueError):p.validate(self.profile,self.state,changed)
  q=copy.deepcopy(self.profile);q['level']=129
  with self.assertRaises(ValueError):p.validate(q,self.state,c)
  with self.assertRaises(ValueError):p.install(p.install(self.state))
 def test_temp_store_failure_does_not_heal_or_install_then_retry_once(self):
  from native_purchase_store import PurchaseStore
  self.second(s.BODHI)
  c=self.context(s.BODHI,flow=81,killed=True,target_is_elite=True,event_id='io')
  p=s.evaluate('hit',self.profile,self.state,c);before=copy.deepcopy(self.state)
  with tempfile.TemporaryDirectory()as folder:
   store=PurchaseStore(Path(folder)/'shaolin.json',ACTOR,{},initial_powers={0:self.powers[0],1:self.powers[1]})
   store._commit(store.state);saved=store.path.read_bytes();proposed=copy.deepcopy(store.state)
   proposed.powers.update(p.power_changes());p.validate(self.profile,self.state,c)
   with patch('native_purchase_store.os.replace',side_effect=OSError('full')):
    with self.assertRaises(OSError):store._commit(proposed)
   self.assertEqual(store.path.read_bytes(),saved);self.assertEqual(self.state,before);self.assertEqual(self.powers[0],(500,1000))
   store._commit(proposed);self.state=p.install(self.state);self.powers.update(p.power_changes());c['powers']=self.powers
   q=s.evaluate('hit',self.profile,self.state,c);self.assertTrue(q.duplicate);self.assertFalse(q.power_changes())
 def test_existing_native_stat_leases_and_passives_not_multiplied_twice(self):
  self.select(11013012);self.apply('cast',s.WUSHENG)
  p=self.apply('before_damage',s.BASIC,existing_effects=['shaolin_wusheng_stats','shaolin_wusheng_qisha','shaolin_passive_scaling'])
  self.assertFalse(p.modifiers)
  p=self.apply('incoming',0,existing_effects=['shaolin_passive_defense'])
  self.assertFalse(p.modifiers)
 def test_projected_range_and_cd_tail_not_reapplied(self):
  self.select(11008012)
  row=next(x for x in self.profile['resources']['rows']if x['id']==s.ASH)
  row['_knack_semantics']={'applied':[{'row_id':11008012,'field':57}]}
  p=self.apply('cast',s.ASH,native_angry_stance=True)
  self.assertNotIn('range_add_cm',p.modifiers)
  self.select(11013013);row=next(x for x in self.profile['resources']['rows']if x['id']==s.WUSHENG)
  row['_knack_semantics']={'applied':[{'row_id':11013013,'field':64}]}
  p=self.apply('cast',s.WUSHENG)
  self.assertFalse(any(a['kind']=='cooldown'for a in p.actions))
 def test_unaccepted_cast_does_not_grant_zen_or_window(self):
  p=self.apply('cast',s.BODHI,accepted=False)
  self.assertFalse(p.actions);self.assertFalse(p.power_changes());self.assertFalse(self.state[NAMESPACE]['6']['statuses'])

ACTION_EXPECT={
 'basic.area':('attack_shape',{'replace_target_set':True}),
 'stance.gates':('entry_branch',{}),
 'stance.toggle':('stance',{'stance':'nu','native_buff':110100}),
 'bodhi.followup':('entry_branch',{'stage':2,'charge_again':False}),
 'dash.area':('attack_shape',{'shape':'target_circle'}),
 'luohan.first':('control',{'control':'knockback'}),
 'luohan.second':('control',{'control':'knockdown'}),
 'luohan.area':('attack_shape',{'shape':'original_front','no_extra_damage':True}),
 'luohan.stance':('stance',{'stance':'nu'}),
 'king.area':('attack_shape',{'replace_target_set':True}),
 'king.cd':('cooldown',{'skill':s.ASH,'delta_ms':-11000}),
 'mirror.cleanse':('cleanse',{'broken_determination':True,'usable_while_suppressed':True}),
 'mirror.stance':('stance',{'stance':'ya'}),
 'mirror.retreat':('movement',{'distance_cm':s.POLICY_VALUES['mirror_retreat_cm'],'direction':'negative_owner_facing'}),
 'hear.cleanse':('cleanse',{'control':True}),
 'hear.knockback':('control_area',{'radius_cm':400}),
 'hear.stance':('stance',{'stance':'nu'}),
 'array.periodic':('periodic_area_damage',{'source_root':s.ARRAY,'coefficient_from_root':s.ARRAY}),
 'ash.rush':('movement',{'target':TARGET,'mode':'rush_to_target'}),
 'wusheng.stats':('stat_lease',{'duration':10,'speed_multiplier':1.2}),
 'wusheng.stance':('stance',{'stance':'nu'}),
 'xp.stance':('delegate',{'no_extra_xp_charge':True}),
 'knack.59102':('control',{'control':'launch'}),
 'knack.59104':('attack_shape',{'replace_target_set':True}),
 'knack.59302':('control',{'control':'knockback'}),
 'knack.59304':('counter_attack',{'target':TARGET,'maximum_range_cm':3000}),
 'knack.59504':('cooldown',{'skill':s.DASH,'reset':True}),
 'knack.59903':('cooldown',{'skill':s.ASH,'delta_ms':-11000}),
 'knack.59904':('attack_shape',{'replace_target_set':True}),
 'knack.60002':('cooldown',{'skill':s.WUSHENG,'delta_ms':-5000}),
 'knack.60003':('team_aura',{'nonplayer_damage_multiplier':1.3,'radius_cm':3000}),
 'knack.60004':('team_aura',{'external_attack_multiplier':1.1})}
MOD_EXPECT={'bodhi.execute':('damage_multiplier',2),'bodhi.enhance':('attack_speed_multiplier',1.2),
 'king.armor':('immune_control',1),'array.protection':('incoming_damage_multiplier',0),
 'wusheng.once':('damage_multiplier',1.5),'passive.scaling':('hit_add',.05),
 'passive.defense':('external_defense_multiplier',1.05),
 'knack.59303':('damage_multiplier',1.5),
 'knack.59503':('damage_multiplier',1.3),
 'knack.59702':('damage_multiplier',1.2),'knack.59703':('damage_multiplier',4),
 'knack.59704':('damage_multiplier',1.3),'knack.59902':('damage_multiplier',1.3)}
MOD_EXPECT['knack.59904']=('damage_multiplier',1.2)
MOD_EXPECT['knack.59103']=('damage_multiplier',2)

def _feature_test(feature):
 def test(self):
  self.feature(feature);self.assertTrue(any(feature in p.handled for p in self.plans),feature)
  if feature in ACTION_EXPECT and feature!='stance.gates':
   kind,fields=ACTION_EXPECT[feature]
   self.assertTrue(any(all(a.get(k)==v for k,v in fields.items())for a in self.actions(kind)),(feature,self.actions()))
  if feature in MOD_EXPECT:
   key,value=MOD_EXPECT[feature]
   self.assertTrue(any(key in p.modifiers and abs(p.modifiers[key]-value)<1e-9 for p in self.plans),(feature,[p.modifiers for p in self.plans]))
  if feature.endswith('.air'):self.assertEqual(self.plans[-1].modifiers['allow_low_airborne'],1)
  if feature in('bodhi.first','hear.zen'):self.assertEqual(self.powers[9],(60,100))
  if feature=='bodhi.elite':self.assertEqual(self.powers[0],(800,1000));self.assertEqual(self.actions('cooldown')[-1]['skill'],s.BODHI)
  if feature=='stance.battle':self.assertEqual(self.powers[9],(39,100))
  if feature=='stance.drain':self.assertEqual(self.powers[9],(28,100))
  if feature=='wusheng.zen':self.assertEqual(self.powers[9],(52,100))
  self.assertEqual(self.powers[1],(100,100))
 return test
for feature,root,description,owner in s.FEATURES:
 if owner=='new':setattr(ShaolinTests,'test_feature_'+feature.replace('.','_'),_feature_test(feature))
if __name__=='__main__':unittest.main(verbosity=2)
