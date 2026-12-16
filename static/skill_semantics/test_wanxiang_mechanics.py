"""Wanxiang real resource/phase/party proposals, placeholder forms not invented."""
from pathlib import Path
import copy,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_wanxiang_mechanics as w
A=281475032260659;ALLY=A+1;T=(2<<48)+991;SCOPE=(A,10001,'wanxiang',0)
class WanxiangTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.base=load_profiles(130)[13]
 def setUp(self):
  self.profile=copy.deepcopy(self.base);self.state={'keep':[1],NAMESPACE:{'10':{'keep':True}}}
  self.powers={0:(500,1000),1:(600,600),3:(20,100),4:(500,1000),9:(50,100),10:(0,4)}
  self.party=[dict(actor=a,hp=hp,scope=(a,*SCOPE[1:]),generation=1,is_party=True,alive=True,distance_cm=500)for a,hp in((A,(500,1000)),(ALLY,(100,1000)))]
  self.now=100.;self.serial=0;self.plans=[]
 def select(self,g):self.profile['_knack_deco_groups']=[g];self.profile['deco_ids']=expand_groups([g])
 def context(self,root,**kw):
  self.serial+=1
  c=dict(scope=SCOPE,powers=copy.deepcopy(self.powers),now=self.now,root=root,phase=root,
   flow=self.serial,generation=1,ordinal=1,event_id=str(self.serial),target=ALLY if root in(w.DIANTAI,w.RANQING)else T,
   target_generation=1,target_alive=True,target_is_enemy=True,target_is_player=False,target_is_elite=False,
   target_hp_before=(1000,1000),target_count=1,hit=True,damage=100,killed=False,accepted=True,
   native_healing_stance=False,battle=False,party_authorized=True,party_id='party-proof',
   trusted_party=copy.deepcopy(self.party),attacker=T,attacker_generation=1,attacker_is_enemy=True,
   distance_cm=200,position=(1000,1000,1000,0))
  c.update(kw);return c
 def apply(self,event,root,**kw):
  c=self.context(root,**kw);before=copy.deepcopy((self.profile,self.state,self.powers))
  p=w.evaluate(event,self.profile,self.state,c);self.assertEqual((self.profile,self.state,self.powers),before)
  p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.powers.update(p.power_changes());self.plans.append(p)
  self.assertEqual(self.state['keep'],[1]);self.assertEqual(self.state[NAMESPACE]['10'],{'keep':True})
  return p
 def actions(self,kind=None):
  rows=[a for p in self.plans for a in p.actions];return rows if kind is None else[a for a in rows if a['kind']==kind]
 def step(self,seconds=1,**kw):self.now+=seconds;return self.apply('tick',0,**kw)
 def fuxin(self,points=4):
  self.powers[10]=(points,4);self.apply('cast',w.FUXIN,native_healing_stance=True)
 def guardblock(self,**kw):return self.apply('incoming',0,incoming_is_attack=True,incoming_front=True,**kw)
 def second(self,root):
  self.apply('cast',root,flow=80)
  if root==w.GUAN:self.apply('hit',root,flow=80)
  return self.apply('cast',root,flow=81)
 def feature(self,f):
  if f=='stance.toggle':self.apply('cast',w.STANCE)
  elif f=='stance.gates':self.apply('cast',w.BASIC)
  elif f in('basic.area','pojun.area','qian.area'):self.apply('before_damage',{'basic':w.BASIC,'pojun':w.POJUN,'qian':w.QIAN}[f.split('.')[0]])
  elif f=='basic.wenmo':self.apply('hit',w.BASIC,phase=11160002)
  elif f=='guard.start':self.apply('cast',w.GUARD)
  elif f in('guard.counter','guard.strong','guard.mobility','guard.shenyun','guard.guizhen'):
   self.apply('cast',w.GUARD)
   p=self.guardblock()
   if f=='guard.shenyun':self.apply('hit',w.GUARD,counter_receipt=p.event_key)
   if f=='guard.guizhen':
    for _ in range(3):self.guardblock()
    self.apply('cast',w.GUARD)
  elif f=='guard.fourpoints':self.powers[10]=(4,4);self.apply('cast',w.GUARD)
  elif f=='pojun.wenmo':self.apply('hit',w.POJUN)
  elif f=='zong.rush':self.apply('cast',w.ZONG);self.apply('hit',w.ZONG)
  elif f=='zong.consume':self.apply('before_damage',w.ZONG,flow=81);self.apply('hit',w.ZONG,flow=81)
  elif f in('zong.air','guan.air'):self.apply('cast',w.ZONG if f.startswith('zong')else w.GUAN,low_airborne=True)
  elif f=='zong.healing':self.apply('cast',w.ZONG,native_healing_stance=True)
  elif f=='qian.consume':self.apply('cast',w.QIAN,flow=81);self.apply('before_damage',w.QIAN,flow=81)
  elif f=='qian.core':self.apply('cast',w.CORE);self.apply('cast',w.QIAN,flow=81);self.apply('before_damage',w.QIAN,flow=81)
  elif f=='yong.target':self.apply('cast',w.YONG)
  elif f=='yong.control':self.apply('hit',w.YONG)
  elif f=='yong.reset':self.apply('hit',w.YONG,phase=11160506)
  elif f=='liuyun.tick':self.apply('cast',w.LIUYUN);self.step(.25)
  elif f=='liuyun.wenmo':self.apply('hit',w.LIUYUN,phase=11160602)
  elif f=='liuyun.second':self.second(w.LIUYUN)
  elif f=='liuyun.core':self.apply('cast',w.CORE);self.second(w.LIUYUN);self.apply('before_damage',w.LIUYUN,flow=81)
  elif f in('nijun.cleanse','nijun.launch'):self.apply('cast',w.NIJUN);self.apply('hit',w.NIJUN)
  elif f=='huidingli.restore':self.apply('cast',w.DUN);self.apply('hit',w.BASIC,phase=11160002)
  elif f=='dun.retreat':self.apply('cast',w.DUN);self.apply('incoming',0,incoming_ordinary=True,incoming_control_ordinary=True)
  elif f=='guan.rush':self.apply('cast',w.GUAN)
  elif f=='guan.second':self.second(w.GUAN)
  elif f=='guan.execute':self.apply('before_damage',w.GUAN,target_hp_before=(200,1000))
  elif f=='guan.elite':self.apply('hit',w.GUAN,killed=True,target_is_elite=True)
  elif f in('core.resource','core.control'):self.apply('cast',w.CORE)
  elif f in('diantai.cost','diantai.mark'):self.apply('cast',w.DIANTAI,native_healing_stance=True)
  elif f=='diantai.extra':
   self.apply('cast',w.DIANTAI,native_healing_stance=True)
   self.apply('cast',w.RANQING,qinran_claim=dict(source_actor=A,party_id='party-proof',target=ALLY,target_generation=1,claim_serial=1))
  elif f in('diantai.fuxin','diantai.enhanced'):self.fuxin();self.apply('cast',w.DIANTAI)
  elif f in('ranqing.hot','ranqing.cost'):
   self.apply('cast',w.RANQING,native_healing_stance=True)
   if f=='ranqing.hot':self.step()
  elif f=='ranqing.rank':self.fuxin(2);self.apply('cast',w.RANQING);self.fuxin(0);self.apply('cast',w.RANQING)
  elif f in('ranqing.fuxin','ranqing.enhanced'):self.fuxin();self.apply('cast',w.RANQING)
  elif f=='biluo.channel':self.apply('cast',w.BILUO,native_healing_stance=True);self.step()
  elif f=='biluo.special':self.apply('cast',w.BILUO,native_healing_stance=True);self.apply('cast',w.DIANTAI)
  elif f=='biluo.fuxin':self.fuxin();self.apply('cast',w.BILUO);self.step()
  elif f=='biluo.defense':self.apply('cast',w.BILUO,native_healing_stance=True);self.apply('incoming',0,attacker_is_player=False,incoming_control_ordinary=True)
  elif f=='biluo.cost':self.apply('cast',w.BILUO,native_healing_stance=True)
  elif f in('ward.initial','ward.cost','ward.four','ward.absorb','ward.defense'):
   self.apply('cast',w.WARD,native_healing_stance=True)
   if f=='ward.four':
    for _ in range(4):self.step()
   if f=='ward.absorb':self.apply('incoming',0,incoming_damage=350)
   if f=='ward.defense':self.apply('incoming',0,attacker_is_player=False,incoming_control_ordinary=True)
  elif f in('ward.fuxin','ward.enhanced'):self.fuxin();self.apply('cast',w.WARD)
  elif f in('moyun.retreat','moyun.speed'):self.apply('cast',w.MOYUN,native_healing_stance=True)
  elif f=='xumo.convert':self.apply('cast',w.XUMO,native_healing_stance=True);self.step()
  elif f=='fuxin.consume':self.fuxin()
  elif f=='dash.rush':self.apply('cast',w.DASH,low_airborne=True)
  else:raise AssertionError('Missing '+f)

 def test_stance_gates_battle_switch_and_zong_exception(self):
  with self.assertRaises(ValueError):self.apply('cast',w.STANCE,battle=True)
  with self.assertRaises(ValueError):self.apply('cast',w.DIANTAI)
  self.apply('cast',w.STANCE)
  with self.assertRaises(ValueError):self.apply('cast',w.BASIC)
  p=self.apply('cast',w.ZONG);self.assertEqual(next(a for a in p.actions if a['kind']=='set_cooldown')['total_ms'],10000)
 def test_aoe_resource_phase_once_not_per_target_and_unknown_phase_none(self):
  for n in range(5):self.apply('hit',w.BASIC,flow=42,phase=11160002,target=T+n)
  self.assertEqual(self.powers[9],(60,100));self.apply('hit',w.BASIC,phase=999);self.assertEqual(self.powers[9],(60,100))
 def test_zong_miss_never_costs_and_hit_cost_once(self):
  self.apply('before_damage',w.ZONG,flow=42);self.apply('hit',w.ZONG,flow=42,hit=False)
  self.assertEqual(self.powers[9],(50,100));self.apply('hit',w.ZONG,flow=42)
  self.assertEqual(self.powers[9],(0,100));self.assertEqual(self.powers[10],(1,4))
  self.apply('hit',w.ZONG,flow=42,target=T+1);self.assertEqual(self.powers[10],(1,4))
 def test_qian_100_bonus_doubles_to40_not144_and_paid_receipt(self):
  self.apply('cast',w.CORE);self.apply('cast',w.QIAN,flow=42)
  p=self.apply('before_damage',w.QIAN,flow=42);self.assertEqual(p.modifiers['damage_multiplier'],1.4)
  self.assertEqual(self.powers[9],(0,100));self.assertEqual(self.powers[10],(3,4))
 def test_four_guard_blocks_auto_one_manual_no_infinite_manual(self):
  self.apply('cast',w.GUARD)
  for _ in range(4):self.guardblock()
  self.assertEqual(len(self.actions('followup_damage')),1)
  p=self.apply('cast',w.GUARD);self.assertTrue(any(a.get('stage')=='guizhen'for a in p.actions))
  p=self.apply('cast',w.GUARD);self.assertFalse(any(a.get('stage')=='guizhen'for a in p.actions))
 def test_guard_unknown_enemy_or_frontal_cannot_manufacture_counter(self):
  self.apply('cast',w.GUARD)
  p=self.apply('incoming',0,incoming_is_attack=True,incoming_front=None,attacker_is_enemy=None)
  self.assertFalse(p.actions);self.assertNotIn('force_block',p.modifiers)
 def test_counter_shenyun_requires_matching_target_generation_receipt_hit(self):
  self.apply('cast',w.GUARD);p=self.guardblock();key=p.event_key
  self.apply('hit',w.GUARD,counter_receipt=key,target_generation=2);self.assertEqual(self.powers[10],(0,4))
  self.apply('hit',w.GUARD,counter_receipt=key);self.assertEqual(self.powers[10],(1,4))
  self.apply('hit',w.GUARD,counter_receipt=key,event_id='again');self.assertEqual(self.powers[10],(1,4))
 def test_guard_10s_liuyun_second_determination_and_bounded_recast(self):
  self.apply('cast',w.GUARD);self.guardblock();self.now+=9.999
  self.apply('cast',w.LIUYUN,flow=42);p=self.apply('before_damage',w.LIUYUN,flow=42)
  self.assertEqual(p.modifiers['determination_multiplier'],2)
  with self.assertRaises(ValueError):self.apply('cast',w.LIUYUN,requested_stage='second')
 def test_ward_four_stages_have_finite_capacity_and_expire_no_refund(self):
  self.apply('cast',w.WARD,native_healing_stance=True)
  for _ in range(4):self.step()
  self.assertEqual(len(self.actions('shield_visual')),5)
  p=self.apply('incoming',0,incoming_damage=600)
  self.assertEqual(p.modifiers['incoming_damage_override'],200)
  self.step(31);p=self.apply('incoming',0,incoming_damage=10);self.assertNotIn('incoming_damage_override',p.modifiers)
 def test_ward_enhanced_all_four_now_does_not_add_again_on_ticks(self):
  self.fuxin();self.apply('cast',w.WARD);self.assertEqual(len(self.actions('shield_visual')),5)
  for _ in range(4):self.step()
  self.assertEqual(len(self.actions('shield_visual')),5)
 def test_no_party_no_fake_targets_and_mark_requires_actual_party_id(self):
  with self.assertRaises(ValueError):self.apply('cast',w.DIANTAI,native_healing_stance=True,party_authorized=False)
  p=self.apply('cast',w.WARD,native_healing_stance=True,party_authorized=False)
  self.assertFalse(any(a['kind'].startswith('shield_')for a in p.actions))
 def test_ranqing_higher_source_rank_extends_exact_one_tick_and_no_downgrade(self):
  self.fuxin(2);self.apply('cast',w.RANQING);self.fuxin(0);self.apply('cast',w.RANQING)
  hot=self.state[NAMESPACE]['13']['statuses']['ranqing:'+str(ALLY)]
  self.assertEqual((hot['rank'],hot['end_at'],hot['ticks_left']),(3,121,21))
 def test_ranqing_new_target_generation_does_not_inherit_previous_stronger_hot(self):
  self.fuxin(2);self.apply('cast',w.RANQING);self.fuxin(0)
  self.party[1]['generation']=2;self.apply('cast',w.RANQING,target_generation=2)
  hot=self.state[NAMESPACE]['13']['statuses']['ranqing:'+str(ALLY)]
  self.assertEqual((hot['rank'],hot['target_generation'],hot['ticks_left']),(1,2,20))
 def test_ranqing_retained_enhanced_low_hp_settles_remaining_not_fresh_twenty(self):
  self.party[1]['hp']=(600,1000);self.fuxin(4);self.apply('cast',w.RANQING)
  self.step();self.step();self.fuxin(0);self.party[1]['hp']=(100,1000)
  p=self.apply('cast',w.RANQING)
  heals=[a for a in p.actions if a['kind']=='heal_target'and a['target']==ALLY]
  self.assertEqual([a['amount']for a in heals],[285])
  self.assertNotIn('ranqing:'+str(ALLY),self.state[NAMESPACE]['13']['statuses'])
 def test_enhanced_ranqing_low_hp_flushes_all_immediately_not_next_second(self):
  self.fuxin();p=self.apply('cast',w.RANQING)
  self.assertEqual(next(a for a in p.actions if a['kind']=='heal_target')['amount'],300)
  self.assertNotIn('ranqing:'+str(ALLY),self.state[NAMESPACE]['13']['statuses'])
 def test_biluo_special_diantai_does_not_charge_or_replace_mark(self):
  self.apply('cast',w.BILUO,native_healing_stance=True);p=self.apply('cast',w.DIANTAI)
  self.assertFalse(p.power_changes().get(9));self.assertFalse(any(a['kind']=='party_mark_replace'for a in p.actions))
 def test_xumo_minimum_mana25_and_five_actual_ticks_cap100(self):
  self.powers[9]=(0,100);self.apply('cast',w.XUMO,native_healing_stance=True)
  for _ in range(5):self.step()
  self.assertEqual(self.powers[9],(100,100));self.assertEqual(self.powers[1],(100,600))
  self.step(100);self.assertEqual(self.powers[9],(100,100))
 def test_unknown_player_npc_and_low_hp_never_become_true(self):
  self.apply('cast',w.BILUO,native_healing_stance=True)
  p=self.apply('incoming',0,attacker_is_player=None);self.assertNotIn('incoming_damage_multiplier',p.modifiers)
  p=self.apply('before_damage',w.GUAN,target_hp_before=None);self.assertNotIn('force_crit',p.modifiers)
 def test_placeholder_forms_do_not_invent_damage_control_or_rewards(self):
  for family in w.KNACK_FAMILIES:
   for gid in family:
    self.select(gid);p=self.apply('before_damage',w.POJUN)
    self.assertFalse(p.modifiers);self.assertFalse(any(a['kind']=='control'for a in p.actions))
 def test_verified_original_selected_scalar_delegate_no_second_application(self):
  self.select(11413200);p=self.apply('cast',w.ZONG)
  a=next(a for a in p.actions if a['kind']=='delegate')
  self.assertIn([w.ZONG,'cdLength',14000],a['verified_scalars']);self.assertFalse(a['apply_twice'])
  self.select(11413300);p=self.apply('cast',w.DASH)
  self.assertTrue(any(a.get('behavior')==11160308 and a['physical_row']==11413301 for a in p.actions))
 def test_shield_quote_io_failure_no_capacity_consumption_or_hp_change(self):
  from native_purchase_store import PurchaseStore
  self.apply('cast',w.WARD,native_healing_stance=True);before=copy.deepcopy(self.state)
  c=self.context(0,incoming_damage=150);p=w.evaluate('incoming',self.profile,self.state,c)
  self.assertEqual(p.modifiers['incoming_damage_override'],0)
  with tempfile.TemporaryDirectory()as folder:
   store=PurchaseStore(Path(folder)/'wanxiang.json',A,{},initial_powers={0:self.powers[0],1:self.powers[1]})
   store._commit(store.state);saved=store.path.read_bytes()
   candidate=copy.deepcopy(store.state);candidate.powers[0]=(candidate.powers[0][0]-1,candidate.powers[0][1])
   with patch('native_purchase_store.os.replace',side_effect=OSError('full')):
    with self.assertRaises(OSError):store._commit(candidate)
   self.assertEqual(self.state,before);self.assertEqual(store.path.read_bytes(),saved)
   store._commit(store.state);self.state=p.install(self.state)
   q=w.evaluate('incoming',self.profile,self.state,c);self.assertTrue(q.duplicate);self.assertFalse(q.modifiers)
 def test_scene_reset_sameflow_and_dead_cannot_resurrect(self):
  self.apply('cast',w.CORE,flow=42);self.powers[9]=(0,100)
  self.apply('cast',w.CORE,flow=42,scope=(A,10001,'newscene',0));self.assertEqual(self.powers[9],(50,100))
  self.powers[0]=(0,1000);p=self.apply('hit',w.GUAN,killed=True,target_is_elite=True)
  self.assertFalse(p.power_changes());self.apply('tick',0);self.assertFalse(self.state[NAMESPACE]['13']['statuses'])
 def test_party_mark_replaced_by_other_caster_cannot_keep_old_extra_heal(self):
  self.apply('cast',w.DIANTAI,native_healing_stance=True)
  p=self.apply('cast',w.RANQING,qinran_claim=dict(source_actor=A+99,party_id='party-proof',target=ALLY,target_generation=1,claim_serial=2))
  self.assertNotIn('diantai.extra',p.handled);self.assertFalse(any(a.get('amount')==50 for a in p.actions))

ACTION_EXPECT={
 'stance.toggle':('stance',dict(native_buff=150011,operation='set')),
 'basic.area':('attack_shape',dict(no_extra_damage=True)),
 'guard.counter':('counter_attack',dict(maximum_range_cm=2500)),
 'guard.strong':('counter_attack',dict(multiplier=1.5,determination_multiplier=1.5)),
 'guard.mobility':('cooldown',dict(skill=w.GUAN,reset=True)),
 'guard.guizhen':('entry_branch',dict(stage='guizhen',reuse_root_cd=True)),
 'guard.fourpoints':('entry_branch',dict(stage='guizhen',reuse_root_cd=False)),
 'pojun.area':('attack_shape',dict(replace_target_set=True)),
 'zong.rush':('movement',dict(distance_cm=1800)),
 'zong.healing':('set_cooldown',dict(total_ms=10000)),
 'qian.area':('attack_shape',dict(no_extra_damage=True)),
 'yong.control':('control',dict(control='suppress')),
 'yong.reset':('cooldown',dict(skill=w.GUAN,reset=True)),
 'liuyun.tick':('periodic_area_damage',dict(interval_seconds=.25,source_root=w.LIUYUN)),
 'liuyun.second':('entry_branch',dict(original_child=11160604,charge_again=False)),
 'nijun.cleanse':('cleanse',dict(broken_determination=True,usable_while_suppressed=True)),
 'nijun.launch':('control',dict(control='launch')),
 'guan.rush':('movement',dict(mode='behind_trusted_target',face_target_after=True)),
 'guan.second':('entry_branch',dict(original_child=11160903,charge_again=False)),
 'core.control':('control_area',dict(control='launch')),
 'diantai.mark':('party_mark_replace',dict(duration=1800,require_atomic_party_unique_claim=True)),
 'diantai.extra':('heal_target',dict(source_root=w.RANQING,amount=50)),
 'diantai.enhanced':('party_mark_replace',dict(healing_received_multiplier=1.3)),
 'ranqing.hot':('heal_target',dict(amount=10)),
 'ranqing.enhanced':('heal_target',dict(amount=300)),
 'biluo.channel':('heal_target',dict(amount=20)),
 'biluo.special':('heal_target',dict(amount=200)),
 'ward.initial':('shield_visual',dict(amount=200,duration=5)),
 'ward.four':('shield_visual',dict(amount=50,duration=30)),
 'ward.enhanced':('shield_visual',dict(amount=75,duration=30)),
 'moyun.retreat':('movement',dict(distance_cm=300)),
 'moyun.speed':('stat_lease',dict(duration=10,speed_multiplier=1.5)),
 'dash.rush':('movement',dict(distance_cm=1500))}
MOD_EXPECT={'guan.execute':('force_crit',1),'liuyun.core':('damage_multiplier',1.2),
 'qian.consume':('damage_multiplier',1.2),'qian.core':('damage_multiplier',1.4),
 'dun.retreat':('incoming_damage_multiplier',0),'biluo.defense':('incoming_damage_multiplier',.5),
 'ward.defense':('incoming_damage_multiplier',.5),'ward.absorb':('incoming_damage_override',150)}
def _test_feature(feature):
 def test(self):
  self.feature(feature);self.assertTrue(any(feature in p.handled for p in self.plans),feature)
  if feature in ACTION_EXPECT:
   k,fields=ACTION_EXPECT[feature];self.assertTrue(any(all(a.get(k)==v for k,v in fields.items())for a in self.actions(k)),(feature,self.actions()))
  if feature in MOD_EXPECT:
   k,v=MOD_EXPECT[feature];self.assertTrue(any(k in p.modifiers and abs(p.modifiers[k]-v)<1e-9 for p in self.plans),feature)
  if feature=='basic.wenmo':self.assertEqual(self.powers[9],(60,100))
  if feature=='guard.start':self.assertEqual(self.state[NAMESPACE]['13']['statuses']['guard']['stage'],1)
  if feature=='guard.shenyun':self.assertEqual(self.powers[10],(1,4))
  if feature=='pojun.wenmo':self.assertEqual(self.powers[9],(75,100))
  if feature=='zong.consume':self.assertEqual(self.powers[9],(0,100));self.assertEqual(self.powers[10],(1,4))
  if feature=='huidingli.restore':self.assertEqual(self.powers[3],(25,100))
  if feature=='guan.elite':self.assertEqual(self.powers[0],(800,1000));self.assertEqual(self.powers[9],(80,100));self.assertEqual(self.powers[4],(550,1000))
  if feature=='core.resource':self.assertEqual(self.powers[9],(100,100));self.assertEqual(self.powers[10],(1,4))
  if feature=='diantai.cost':self.assertEqual(self.powers[9],(35,100))
  if feature=='diantai.fuxin':self.assertAlmostEqual(self.state[NAMESPACE]['13']['statuses']['qinran']['bonus'],.2)
  if feature=='ranqing.cost':self.assertEqual(self.powers[9],(40,100))
  if feature=='ranqing.rank':self.assertEqual(self.state[NAMESPACE]['13']['statuses']['ranqing:'+str(ALLY)]['ticks_left'],21)
  if feature=='ranqing.fuxin':self.assertTrue(any(a.get('amount')==300 for a in self.actions('heal_target')))
  if feature=='biluo.cost':self.assertEqual(self.powers[9],(30,100))
  if feature=='ward.cost':self.assertEqual(self.powers[9],(20,100))
  if feature=='xumo.convert':self.assertEqual(self.powers[9],(70,100));self.assertEqual(self.powers[1],(500,600))
  if feature=='fuxin.consume':self.assertEqual(self.powers[10],(0,4));self.assertTrue(self.state[NAMESPACE]['13']['statuses']['fuxin']['enhanced'])
 return test
for f,root,description,owner in w.FEATURES:
 if owner=='new':setattr(WanxiangTests,'test_feature_'+f.replace('.','_'),_test_feature(f))
if __name__=='__main__':unittest.main(verbosity=2)
