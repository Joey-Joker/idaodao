"""Conglong clause execution and transactional boundaries, no live Store."""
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
import native_conglong_mechanics as g
ACTOR=281475032260659;TARGET=(2<<48)+991;SCOPE=(ACTOR,10001,'conglong',0)

class ConglongTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.base=load_profiles(130)[10]
 def setUp(self):
  self.profile=copy.deepcopy(self.base);self.state={'kept':[1],NAMESPACE:{'7':{'kept':True}}}
  self.powers={0:(500,1000),1:(100,100),3:(20,100),4:(500,1000),9:(50,100)}
  self.serial=0;self.now=100.;self.plans=[]
 def select(self,*groups):self.profile['_knack_deco_groups']=list(groups);self.profile['deco_ids']=expand_groups(list(groups))
 def fusion(self,root):
  from native_fusion import quote
  p=copy.deepcopy(load_profiles(200)[10]);p['_knack_deco_groups']=self.profile.get('_knack_deco_groups',[]);p['deco_ids']=self.profile.get('deco_ids',[])
  self.profile=quote(dict(actor_id=ACTOR,career=10,level=200),p,{},dict(action='merge',serial=11 if root==g.HUALONG_Q else 24,op=0))['prepared_profile']
 def context(self,root,**kw):
  self.serial+=1
  c=dict(scope=SCOPE,powers=copy.deepcopy(self.powers),now=self.now,root=root,phase=root,
   flow=self.serial,generation=1,ordinal=1,event_id=str(self.serial),target=TARGET,target_generation=1,
   target_alive=True,target_is_enemy=True,target_is_player=False,target_is_elite=False,
   target_hp_before=(1000,1000),target_count=1,player_target_count=0,
   hit=True,damage=100,killed=False,accepted=True,distance_cm=200,
   position=(1000,1000,1000,0),attacker=TARGET,attacker_is_enemy=True)
  c.update(kw);return c
 def apply(self,event,root,**kw):
  c=self.context(root,**kw);before=copy.deepcopy((self.profile,self.state,self.powers))
  p=g.evaluate(event,self.profile,self.state,c);self.assertEqual((self.profile,self.state,self.powers),before)
  p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.powers.update(p.power_changes());self.plans.append(p)
  self.assertEqual(self.state['kept'],[1]);self.assertEqual(self.state[NAMESPACE]['7'],{'kept':True})
  return p
 def step(self,seconds=1,**kw):self.now+=seconds;return self.apply('tick',0,**kw)
 def actions(self,kind=None):
  rows=[a for p in self.plans for a in p.actions];return rows if kind is None else[a for a in rows if a['kind']==kind]
 def short(self,root=g.TIGER,flow=81):
  self.apply('cast',root,flow=80)
  if root!=g.HAN:self.apply('hit',root,flow=80)
  return self.apply('cast',root,flow=flow)
 def feature(self,f):
  forms={60302:11111009,60303:11111008,60304:11111006,60502:11111012,60503:11111011,
   60504:11111010,60702:11111033,60703:11111032,60704:11111034,60902:11111041,
   60903:11111040,60904:11111042,61102:11111024,61103:11111023,61104:11111025,
   61202:11111045,61203:11111044,61204:11111043}
  if f.startswith('knack.')and f!='knack.60903_shared':self.select(forms[int(f.split('.')[1])])
  if f in('kirin.resource','xuan.resource'):
   root=g.KIRIN if f.startswith('kirin')else g.XUAN
   for phase in g.PHASES[root]:self.apply('cast',root,flow=42,phase=phase)
  elif f in('kirin.target','xuan.target'):self.apply('cast',g.KIRIN if f.startswith('kirin')else g.XUAN)
  elif f.endswith('.air'):
   self.apply('cast',{'kirin':g.KIRIN,'han':g.HAN,'xuan':g.XUAN,'tiger':g.TIGER,'guihe':g.GUIHE}[f.split('.')[0]],low_airborne=True)
  elif f in('han.cleanse','han.wuchen'):self.apply('cast',g.HAN)
  elif f=='basic.area':self.apply('before_damage',g.BASIC)
  elif f in('basic.resource','basic.wolf_reset'):
   for phase in g.PHASES[g.BASIC]:self.apply('hit',g.BASIC,phase=phase)
  elif f=='xuan.execute':self.apply('before_damage',g.XUAN,target_hp_before=(200,1000))
  elif f=='xuan.elite':self.apply('hit',g.XUAN,killed=True,target_is_elite=True)
  elif f=='xuan.longzhu':self.apply('hit',g.XUAN,phase=11118411,longzhu_earned=True)
  elif f in('baxia.area','pulao.area','taotie.area'):self.apply('before_damage',{'baxia':g.BAXIA,'pulao':g.PULAO,'taotie':g.TAOTIE}[f.split('.')[0]])
  elif f in('baxia.instant','pulao.instant','taotie.instant'):
   root={'baxia':g.BAXIA,'pulao':g.PULAO,'taotie':g.TAOTIE}[f.split('.')[0]]
   self.apply('cast',root,flow=81);self.apply('before_damage',root,flow=81)
  elif f in('baxia.longzhu','taotie.longzhu'):self.apply('cast',g.BAXIA if f.startswith('baxia')else g.TAOTIE,longzhu_earned=True)
  elif f=='tiger.rush':self.apply('cast',g.TIGER)
  elif f=='tiger.longzhu':self.apply('before_damage',g.TIGER,longzhu_earned=True,total_attack=1230)
  elif f=='taotie.second':self.apply('cast',g.TAOTIE,flow=80);self.apply('hit',g.TAOTIE,flow=80);self.apply('cast',g.TAOTIE,flow=81)
  elif f in('wolf.target','wolf.resource','wolf.longzhu'):self.apply('cast',g.WOLF,longzhu_earned=f=='wolf.longzhu')
  elif f in('guihe.cleanse','guihe.retreat','guihe.launch'):
   self.apply('cast',g.GUIHE)
   if f=='guihe.retreat':self.apply('incoming',0,incoming_ordinary=True,incoming_control_ordinary=True)
  elif f.startswith('feihong.'):
   self.apply('cast',g.FEIHONG)
   if f=='feihong.wuchen':self.apply('incoming',0,incoming_is_attack=True,incoming_source_is_other=True)
   if f=='feihong.restore':self.step()
  elif f=='passive.restore':self.apply('tick',0);self.step()
  elif f.startswith('guard.'):
   self.apply('cast',g.GUARD)
   if f!='guard.stance':self.apply('incoming',0,incoming_is_attack=True,incoming_front=True,incoming_damage=100)
   if f=='guard.counter':self.apply('cast',g.GUARD,distance_cm=1000)
  elif f.startswith('hualong.'):
   root=g.HUALONG_Q if f.endswith('qisha')else g.HUALONG_P
   self.fusion(root);self.apply('cast',root,flow=80)
   self.apply('hit',root,flow=80,phase=g.PHASES[root][1]);self.apply('before_damage',root,flow=80,player_target_count=3)
  elif f=='knack.60302':self.apply('before_damage',g.WOLF)
  elif f=='knack.60303':
   self.apply('before_damage',g.WOLF);self.apply('hit',g.WOLF)
  elif f=='knack.60304':self.apply('hit',g.WOLF,target_count=9)
  elif f in('knack.60502','knack.60503','knack.60504'):self.apply('before_damage',g.BAXIA,target_count=4 if f.endswith('4')else 1)
  elif f in('knack.60702','knack.60703','knack.60704'):
   self.apply('before_damage',g.TAOTIE,target_count=4 if f.endswith('4')else 1)
   if f=='knack.60704':self.apply('hit',g.TAOTIE,player_target_count=2)
  elif f in('knack.60902','knack.60903'):self.short(g.TIGER)
  elif f=='knack.60903_shared':
   self.select(11111040,11111023);self.apply('before_damage',g.XUAN,phase=g.XUAN_QISHA)
  elif f=='knack.60904':self.apply('hit',g.TIGER,target_count=9)
  elif f=='knack.61102':
   from native_knack_semantics import overlay,runtime_row_overlay
   original=next(row for row in self.profile['resources']['rows']if row['id']==g.PULAO);before=copy.deepcopy(original)
   self.assertEqual(original['cdLength'],68000)
   composed=overlay(self.profile,original);self.assertEqual(composed['cdLength'],65000)
   self.assertEqual(composed['_knack_semantics']['applied'],[dict(row_id=11111024,field=64,operation=0,operand=-3000.)])
   self.assertEqual(overlay(self.profile,composed),composed)
   runtime=copy.deepcopy(original);runtime['cdLength']=composed['cdLength']
   effective=runtime_row_overlay(self.profile,runtime,composed);self.assertEqual(effective['cdLength'],65000)
   self.assertEqual(runtime_row_overlay(self.profile,effective,composed),effective)
   self.assertEqual(original,before)
  elif f=='knack.61103':
   self.powers[9]=(100,100)
   cast=self.apply('cast',g.PULAO,flow=81)
   self.assertEqual(cast.power_changes()[9],(0,100))
   self.assertNotIn('cast_time_multiplier',cast.modifiers)
   hit=self.apply('before_damage',g.PULAO,flow=81)
   self.assertEqual(self.powers[9],(0,100));self.assertFalse(hit.power_changes())
  elif f=='knack.61104':self.apply('before_damage',g.PULAO,target_count=4)
  elif f in('knack.61202','knack.61203','knack.61204'):self.apply('cast',g.FEIHONG)
  else:raise AssertionError('No scenario '+f)

 def test_feature_knack_61102(self):
  owner=next(owner for feature,root,description,owner in g.FEATURES if feature=='knack.61102')
  self.assertEqual(owner,'native_knack_semantics')
  self.feature('knack.61102')

 def test_phase_cast_gain_not_at_root_and_not_for_unknown_phase(self):
  self.apply('cast',g.KIRIN,flow=42);self.apply('cast',g.KIRIN,flow=42,phase=999)
  self.assertEqual(self.powers[9],(50,100))
  self.apply('cast',g.KIRIN,flow=42,phase=11112100);self.assertEqual(self.powers[9],(53,100))
  self.apply('cast',g.KIRIN,flow=42,phase=11112100,event_id='retry');self.assertEqual(self.powers[9],(53,100))
 def test_basic_each_phase_single_gain_for_whole_aoe_and_whiff_none(self):
  self.apply('hit',g.BASIC,flow=42,phase=11115101,hit=False)
  self.assertEqual(self.powers[9],(50,100))
  for n in range(3):self.apply('hit',g.BASIC,flow=42,phase=11115101,target=TARGET+n)
  self.assertEqual(self.powers[9],(53,100))
 def test_selected_target_unknown_dead_and_generation_missing_rejected(self):
  for root in g.TARGETED:
   with self.assertRaises(ValueError):self.apply('cast',root,target_alive=None)
   with self.assertRaises(ValueError):self.apply('cast',root,target_generation=None)
 def test_instant_consume_once_no_aoe_charge_no_both_damage_mods(self):
  p=self.apply('cast',g.BAXIA,flow=81);self.assertEqual(self.powers[9],(20,100))
  self.assertNotIn('damage_multiplier',p.modifiers)
  for n in range(3):
   p=self.apply('before_damage',g.BAXIA,flow=81,target=TARGET+n)
   self.assertEqual(p.modifiers['damage_multiplier'],1.5)
  self.assertEqual(self.powers[9],(20,100))
 def test_instant_paid_cost_and_insufficient_and_decline(self):
  self.powers[9]=(5,100);p=self.apply('cast',g.BAXIA,paid_costs={9:30},request_instant=True)
  self.assertNotIn(9,p.power_changes());self.assertEqual(p.modifiers['cast_time_multiplier'],0)
  with self.assertRaises(ValueError):self.apply('cast',g.BAXIA,request_instant=True)
  p=self.apply('cast',g.BAXIA,request_instant=False);self.assertNotIn('cast_time_multiplier',p.modifiers)
 def test_taotie_second_one_bounded_lease_no_resource_fee(self):
  self.apply('cast',g.TAOTIE,flow=80);self.apply('hit',g.TAOTIE,flow=80)
  p=self.apply('cast',g.TAOTIE,flow=81);self.assertEqual(self.powers[9],(20,100))
  self.assertTrue(any(a.get('stage')=='second_slash'and a['charge_again']is False for a in p.actions))
  self.apply('hit',g.TAOTIE,flow=81);self.assertFalse(self.state[NAMESPACE]['10']['statuses'].get('taotie_second'))
 def test_longwei_only_true_long_blade_hits_and_giant_consumes_on_hit(self):
  self.select(11111040);self.short();self.apply('hit',g.TIGER,flow=81)
  tag=g.LONGWEI;self.assertEqual(self.state[NAMESPACE]['10']['statuses'][tag]['layers'],1)
  self.apply('hit',g.BASIC,phase=11115101,weapon_role=None)
  self.assertEqual(self.state[NAMESPACE]['10']['statuses'][tag]['layers'],1)
  for n in range(19):self.apply('hit',g.BASIC,flow=42,phase=11115101,ordinal=n+10,weapon_role='long_blade',target=TARGET+1)
  self.assertEqual(self.state[NAMESPACE]['10']['statuses'][tag]['layers'],20)
  self.apply('cast',g.TIGER,flow=82);self.apply('hit',g.TIGER,flow=82);self.apply('cast',g.TIGER,flow=83)
  p=self.apply('before_damage',g.TIGER,flow=83);self.assertEqual(p.modifiers['damage_multiplier'],10)
  self.assertEqual(p.modifiers['determination_multiplier'],0)
  self.assertEqual(self.state[NAMESPACE]['10']['statuses'][tag]['layers'],20)
  self.apply('hit',g.TIGER,flow=83);self.assertEqual(self.state[NAMESPACE]['10']['statuses'][tag]['layers'],1)
 def test_short_second_is_not_infinite_and_changed_target_or_generation_rejects(self):
  self.select(11111041);self.apply('cast',g.TIGER,flow=80);self.apply('hit',g.TIGER,flow=80)
  with self.assertRaises(ValueError):self.apply('cast',g.TIGER,flow=81,target_generation=2)
  self.now+=3;p=self.apply('cast',g.TIGER,flow=82)
  self.assertFalse(any(a.get('stage')=='short_stab'for a in p.actions))
 def test_wolf_qisha_only_actual_nonplayer_contact_grants_five_once(self):
  self.select(11111008);self.apply('cast',g.WOLF,flow=80)
  for kind in (True,None):
   p=self.apply('before_damage',g.WOLF,flow=80,target_is_player=kind)
   self.assertNotIn('hp_damage_multiplier',p.modifiers)
   self.apply('hit',g.WOLF,flow=80,target_is_player=kind)
  self.apply('hit',g.WOLF,flow=80,hit=False,damage=0,actual_attack_landed=False)
  self.assertEqual(self.powers[9],(60,100))
  self.apply('hit',g.WOLF,flow=80,hit=False,damage=0,actual_attack_landed=True)
  self.apply('hit',g.WOLF,flow=80,target=TARGET+1)
  self.assertEqual(self.powers[9],(65,100))
  self.assertNotIn(f'short_window:{g.WOLF}',self.state[NAMESPACE]['10']['statuses'])
 def test_guard_actual_enemy_front_unknown_and_counter_range(self):
  self.apply('cast',g.GUARD)
  p=self.apply('incoming',0,incoming_is_attack=True,incoming_front=None,attacker_is_enemy=None)
  self.assertNotIn('force_block',p.modifiers);self.assertEqual(self.powers[9],(50,100))
  self.apply('incoming',0,incoming_is_attack=True,incoming_front=True,incoming_damage=100)
  with self.assertRaises(ValueError):self.apply('cast',g.GUARD,requested_stage='counter',distance_cm=1000.01)
  p=self.apply('cast',g.GUARD,requested_stage='counter',distance_cm=1000)
  self.assertTrue(any(a['kind']=='counter_attack'for a in p.actions))
  with self.assertRaises(ValueError):self.apply('cast',g.GUARD,requested_stage='counter')
 def test_guard_gain_total_thirty_and_no_duplicate_hit_credit(self):
  self.apply('cast',g.GUARD)
  for n in range(4):self.apply('incoming',0,incoming_is_attack=True,incoming_front=True,incoming_damage=100,event_id='hit'+str(n))
  self.assertEqual(self.powers[9],(80,100));self.assertEqual(self.state[NAMESPACE]['10']['statuses']['guard']['gained'],30)
 def test_feihong_qisha_replaces_wuchen_with_persistent_nonplayer_bonus(self):
  self.select(11111044);self.apply('cast',g.FEIHONG);self.step();self.assertEqual(self.powers[9],(50,100))
  self.assertNotIn('wuchen',self.state[NAMESPACE]['10']['statuses'])
  p=self.apply('incoming',0,incoming_is_attack=True,incoming_source_is_other=True)
  self.assertNotIn('incoming_damage_multiplier',p.modifiers)
  self.apply('cast',g.BASIC);self.step();self.assertEqual(self.powers[9],(51,100))
  p=self.apply('before_damage',g.BASIC,target_is_player=False);self.assertEqual(p.modifiers['damage_multiplier'],1.2)
  p=self.apply('before_damage',g.BASIC,target_is_player=True);self.assertNotIn('damage_multiplier',p.modifiers)
  self.now=120.;p=self.apply('before_damage',g.BASIC,target_is_player=False)
  self.assertNotIn('damage_multiplier',p.modifiers)
 def test_tick_no_backlog_no_clock_farming_expired_wuchen_no_immunity(self):
  self.apply('cast',g.FEIHONG);self.step();p=self.apply('tick',0)
  self.assertFalse(p.power_changes());self.step(1000);self.assertEqual(self.powers[9],(61,100))
  p=self.apply('incoming',0,incoming_is_attack=True,incoming_source_is_other=True)
  self.assertNotIn('incoming_damage_multiplier',p.modifiers)
 def test_unknown_boss_player_single_and_attack_never_true(self):
  self.select(11111011);p=self.apply('before_damage',g.BAXIA,target_is_player=None)
  self.assertNotIn('damage_multiplier',p.modifiers)
  self.select(11111012);p=self.apply('before_damage',g.BAXIA,target_count=None)
  self.assertNotIn('damage_multiplier',p.modifiers)
  self.apply('cast',g.FEIHONG);p=self.apply('incoming',0,incoming_is_attack=None,incoming_source_is_other=None)
  self.assertNotIn('incoming_damage_multiplier',p.modifiers)
 def test_optional_branch_must_be_learned_and_qisha_unknown_players_zero(self):
  with self.assertRaises(ValueError):self.apply('cast',g.HUALONG_Q)
  self.fusion(g.HUALONG_Q);self.apply('cast',g.HUALONG_Q,flow=80)
  p=self.apply('before_damage',g.HUALONG_Q,flow=80,target_is_player=None);self.assertEqual(p.modifiers['damage_multiplier'],0)
  p=self.apply('before_damage',g.HUALONG_Q,flow=80,target_is_player=False);self.assertNotIn('damage_multiplier',p.modifiers)
 def test_real_killed_elite_only_no_dead_self_resurrection(self):
  self.apply('hit',g.XUAN,killed=True,target_is_elite=None);self.assertEqual(self.powers[0],(500,1000))
  self.powers[0]=(0,1000);p=self.apply('hit',g.XUAN,killed=True,target_is_elite=True);self.assertFalse(p.power_changes())
  self.assertEqual(self.powers[0],(0,1000));self.apply('tick',0)
  self.assertEqual(self.state[NAMESPACE]['10']['statuses'],{})
 def test_source_layer_earlier_owner_and_mowu_stat_not_double(self):
  p=self.apply('cast',g.WOLF,existing_effects=['conglong_wolf_resource']);self.assertFalse(p.power_changes())
  self.select(11111044);self.apply('cast',g.FEIHONG)
  p=self.apply('before_damage',g.BASIC,target_is_player=False,existing_effects=['conglong_mowu_qisha']);self.assertNotIn('damage_multiplier',p.modifiers)
 def test_io_failure_does_not_heal_or_advance_ledger_then_retry_once(self):
  from native_purchase_store import PurchaseStore
  c=self.context(g.XUAN,killed=True,target_is_elite=True);p=g.evaluate('hit',self.profile,self.state,c);before=copy.deepcopy(self.state)
  with tempfile.TemporaryDirectory()as folder:
   store=PurchaseStore(Path(folder)/'conglong.json',ACTOR,{},initial_powers={0:self.powers[0],1:self.powers[1]})
   store._commit(store.state);saved=store.path.read_bytes();proposed=copy.deepcopy(store.state);proposed.powers[0]=p.power_changes()[0]
   with patch('native_purchase_store.os.replace',side_effect=OSError('full')):
    with self.assertRaises(OSError):store._commit(proposed)
   self.assertEqual(store.path.read_bytes(),saved);self.assertEqual(self.state,before);self.assertEqual(self.powers[0],(500,1000))
   store._commit(proposed);self.state=p.install(self.state);self.powers.update(p.power_changes());c['powers']=self.powers
   q=g.evaluate('hit',self.profile,self.state,c);self.assertTrue(q.duplicate);self.assertFalse(q.power_changes())
 def test_duplicate_event_changed_label_and_scene_reused_flow(self):
  self.apply('cast',g.WOLF,flow=42);self.apply('cast',g.WOLF,flow=42,event_id='new')
  self.assertEqual(self.powers[9],(60,100))
  self.apply('cast',g.WOLF,flow=42,scope=(ACTOR,10001,'newscene',0));self.assertEqual(self.powers[9],(70,100))
 def test_optional_qisha_grows_existing_longwei_and_cannot_gain_on_player(self):
  self.select(11111040);self.short();self.apply('hit',g.TIGER,flow=81)
  self.fusion(g.HUALONG_Q)
  self.apply('hit',g.HUALONG_Q,phase=11132003,target_is_player=False)
  self.assertEqual(self.state[NAMESPACE]['10']['statuses'][g.LONGWEI]['layers'],2)
  value=self.powers[9];self.apply('hit',g.HUALONG_Q,phase=11132003,target_is_player=True)
  self.assertEqual(self.powers[9],value)
 def test_hualong_requires_actual_schedule_armor_and_taotie_real_player_count(self):
  self.fusion(g.HUALONG_P);p=self.apply('cast',g.HUALONG_P)
  self.assertTrue(any(a['kind']=='superarmor_request'and a['until_sequence_end']for a in p.actions))
  p=self.apply('incoming',0,incoming_control_ordinary=True);self.assertNotIn('immune_control',p.modifiers)
  self.select(11111034);self.apply('hit',g.TAOTIE,player_target_count=None)
  self.assertFalse(self.state[NAMESPACE]['10']['statuses'].get('taotie_armor'))
 def test_followup_form_changed_rejected_and_original_instance_preserved(self):
  self.select(11111041);self.apply('hit',g.TIGER,flow=80)
  before=copy.deepcopy(self.state);self.select(11111042)
  with self.assertRaises(ValueError):self.apply('cast',g.TIGER,flow=81)
  self.assertEqual(self.state,before)
 def test_two_instant_casts_keep_separate_damage_snapshot(self):
  self.powers[9]=(100,100);self.apply('cast',g.BAXIA,flow=80);self.apply('cast',g.PULAO,flow=81)
  a=self.apply('before_damage',g.BAXIA,flow=80);b=self.apply('before_damage',g.PULAO,flow=81)
  self.assertEqual(a.modifiers['damage_multiplier'],1.5);self.assertEqual(b.modifiers['damage_multiplier'],1.5)
  self.assertEqual(self.powers[9],(40,100))
 def test_native_projected_feihong_cd_does_not_reduce_twice(self):
  self.select(11111045);row=next(x for x in self.profile['resources']['rows']if x['id']==g.FEIHONG)
  row['_knack_semantics']={'applied':[{'row_id':11111045,'field':64}]}
  p=self.apply('cast',g.FEIHONG);self.assertFalse(any(a['kind']=='cooldown'for a in p.actions))
 def test_source_damage_xuan_elite_owner_receipt_not_paid_twice(self):
  p=self.apply('hit',g.XUAN,killed=True,target_is_elite=True,existing_effects=['conglong_blood_elite'])
  self.assertFalse(p.power_changes());self.assertFalse(p.actions)
 def test_cas_profile_resource_namespace_scope_changed_rejects(self):
  c=self.context(g.BAXIA);p=g.evaluate('cast',self.profile,self.state,c)
  changed=copy.deepcopy(c);changed['powers'][9]=(49,100)
  with self.assertRaises(ValueError):p.validate(self.profile,self.state,changed)
  changed=copy.deepcopy(c);changed['scope']=(ACTOR,1,'new',0)
  with self.assertRaises(ValueError):p.validate(self.profile,self.state,changed)
  q=copy.deepcopy(self.profile);q['level']=129
  with self.assertRaises(ValueError):p.validate(q,self.state,c)
  with self.assertRaises(ValueError):p.install(p.install(self.state))

ACTION_EXPECT={
 'han.cleanse':('movement',dict(distance_cm=624.8132319450378,direction='negative_owner_facing')),
 'han.wuchen':('targeting_lease',dict(duration=1.5)),
 'basic.area':('attack_shape',dict(replace_target_set=True)),
 'basic.wolf_reset':('cooldown',dict(skill=g.WOLF,reset=True)),
 'xuan.longzhu':('cooldown',dict(skill=g.FEIHONG,delta_ms=-2000)),
 'baxia.area':('attack_shape',dict(no_extra_damage=True)),
 'pulao.area':('attack_shape',dict(no_extra_damage=True)),
 'taotie.area':('attack_shape',dict(no_extra_damage=True)),
 'taotie.second':('entry_branch',dict(stage='second_slash',charge_again=False)),
 'tiger.rush':('movement',dict(direction='owner_facing',distance_cm=1518.3041097521782)),
 'guihe.cleanse':('cleanse',dict(broken_determination=True,usable_while_suppressed=True)),
 'guihe.launch':('control_area',dict(control='launch')),
 'feihong.wuchen':('targeting_lease',dict(duration=8,untargetable_to_others=True)),
 'feihong.speed':('stat_lease',dict(speed_multiplier=1.2)),
 'guard.counter':('counter_attack',dict(target=TARGET,coefficient_from_root=g.TIGER)),
 'knack.60304':('cooldown',dict(skill=g.HAN,delta_ms=-5000)),
 'knack.60902':('entry_branch',dict(stage='short_stab')),
 'knack.60903':('entry_branch',dict(stage='short_stab')),
 'knack.60904':('cooldown',dict(skill=g.TIGER,delta_ms=-4000)),
 'knack.61202':('cooldown',dict(skill=g.FEIHONG,delta_ms=-3000)),
 'knack.61203':('team_aura',dict(duration=20,nonplayer_damage_multiplier=1.2)),
 'knack.61204':('team_aura',dict(duration=8,untargetable_to_others=True))}
MOD_EXPECT={'xuan.execute':('force_crit',1),'tiger.longzhu':('damage_flat_add',123),
 'baxia.longzhu':('range_add_cm',100),'taotie.longzhu':('range_add_cm',100),
 'guihe.retreat':('incoming_damage_multiplier',0),'knack.60302':('determination_multiplier',1.2),
 'knack.60303':('hp_damage_multiplier',2),'knack.60903_shared':('determination_multiplier',0),
 'knack.60502':('damage_multiplier',1.3),'knack.60503':('damage_multiplier',2),
 'knack.60504':('damage_multiplier',1.3),'knack.60702':('damage_multiplier',1.2),
 'knack.60703':('damage_multiplier',1.5),'knack.60704':('damage_multiplier',1.3),
 'knack.61103':('damage_multiplier',4.),
 'knack.61104':('damage_multiplier',1.3)}
def _feature_test(feature):
 def test(self):
  self.feature(feature);self.assertTrue(any(feature in p.handled for p in self.plans),feature)
  if feature in ACTION_EXPECT:
   kind,fields=ACTION_EXPECT[feature]
   self.assertTrue(any(all(a.get(k)==v for k,v in fields.items())for a in self.actions(kind)),(feature,self.actions()))
  if feature in MOD_EXPECT:
   k,v=MOD_EXPECT[feature];self.assertTrue(any(k in p.modifiers and abs(p.modifiers[k]-v)<1e-9 for p in self.plans),feature)
  if feature.endswith('.air'):self.assertEqual(self.plans[-1].modifiers['allow_low_airborne'],1)
  if feature in('baxia.instant','pulao.instant','taotie.instant'):
   self.assertEqual(self.powers[9],(20,100));self.assertEqual(self.plans[-1].modifiers['damage_multiplier'],1.5)
  if feature=='kirin.resource':self.assertEqual(self.powers[9],(65,100))
  if feature in('xuan.resource','basic.resource'):self.assertEqual(self.powers[9],(60,100))
  if feature=='xuan.elite':self.assertEqual(self.powers[0],(800,1000));self.assertEqual(self.powers[9],(100,100));self.assertEqual(self.powers[4],(550,1000))
  if feature=='wolf.resource':self.assertEqual(self.powers[9],(60,100))
  if feature=='wolf.longzhu':self.assertEqual(self.powers[9],(60,100))
  if feature=='knack.60303':self.assertEqual(self.powers[9],(55,100))
  if feature=='feihong.restore':self.assertEqual(self.powers[9],(60,100))
  if feature=='passive.restore':self.assertEqual(self.powers[9],(51,100))
  if feature=='guard.resource':self.assertEqual(self.powers[9],(60,100))
  if feature=='guard.stance':self.assertEqual(self.state[NAMESPACE]['10']['statuses']['guard']['until'],103)
  if feature.startswith('hualong.'):self.assertEqual(self.powers[9],(51,100))
  self.assertEqual(self.powers[1],(100,100))
 return test
for f,root,description,owner in g.FEATURES:
 if owner=='new':setattr(ConglongTests,'test_feature_'+f.replace('.','_'),_feature_test(f))
if __name__=='__main__':unittest.main(verbosity=2)
