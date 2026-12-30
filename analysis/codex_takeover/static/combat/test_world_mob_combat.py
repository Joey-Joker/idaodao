from pathlib import Path
import sys,copy,unittest
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from world_mob_combat import *
from native_dungeon_damage import CombatStats
P=(1<<48)|100;M=(2<<48)|200;N=M+1
CTX={'map_id':10001,'scene':'test-scene','owner':P}
def mob(actor=M,**kw):
 row=dict(actor=actor,template_id=77,map_id=10001,scene='test-scene',generation=1,
          service=False,enemy=True,visible=True,alive=True,physical_position=(25,0,0,0),
          hp=(100,100),dingli=(10,10),original_definition={'attributes':{'dwNpcID':'77','nMAX_HP':'100','nMAX_DINGLI':'10','nLevel':'1'}})
 row.update(kw);return row
def player():return Combatant(P,'player',100,100,position=(0,0,0,0),learned_skills=(100,300),stats=CombatStats())
def data():
 node=dict(fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=60,m_fLifeDamageFactor=0,m_fGongLiDamageFactor=0),
           selection=dict(distanceMin=0,distanceMax=100,range=0),functions={},declared_subskills=[],cooldown={})
 return {'nodes':{'100':dict(node,id=100),'101':dict(node,id=101),'300':dict(node,id=300,fields=dict(m_eLifeDamageType=0),declared_subskills=[100,101])}}
def request(**kw):
 row=dict(spell_id=100,request_flow=7,selected_target_id=M,target_type=1,target_raw=f'{M:016x}')
 row.update(kw);return row
def state(**kw):
 out=dict(CTX,mobs={M:mob(),N:mob(N)},receipts=[],deaths=[]);out.update(kw);return out
def quote(s=None,**kw):
 s=state() if s is None else s
 args=dict(accepted_spell=100,cast_serial=1,target_generation=1,receipts=s['receipts'],rng=lambda:.5,catalog_data=data())
 args.update(kw)
 return quote_selected_cast(CTX,player(),request(),s['mobs'],**args)
class WorldMobCombatTests(unittest.TestCase):
 def test_one_selected_target_with_other_visible_mobs_untouched(self):
  s=state();before=copy.deepcopy(s);q=quote(s);after,deaths=apply_quote(s,q)
  self.assertEqual(s,before);self.assertEqual(after['mobs'][M]['hp'],(40,100));self.assertEqual(after['mobs'][N],s['mobs'][N]);self.assertEqual(deaths,[])
  self.assertFalse(q['damage_plan']['original_server_formula']);self.assertFalse(q['resources_consumed']);self.assertIsNone(q['rewards'])
 def test_service_registry_and_explicit_flags_protect_friends(self):
  with self.assertRaisesRegex(WorldCombatRejected,'service'):quote(service_actor_ids={M})
  for change,reason in [({'service':True},'service'),({'service':None},'service'),({'enemy':False},'hostile'),({'visible':False},'visible'),({'alive':False},'dead'),({'hp':(0,100)},'dead')]:
   with self.subTest(change=change):
    with self.assertRaisesRegex(WorldCombatRejected,reason):quote(state(mobs={M:mob(**change)}))
 def test_stale_scene_map_generation_and_unresolved_height_reject(self):
  for change,reason in [({'map_id':2},'scene'),({'scene':'other'},'scene'),({'generation':2},'generation')]:
   with self.assertRaisesRegex(WorldCombatRejected,reason):quote(state(mobs={M:mob(**change)}))
  row=mob();del row['physical_position']
  with self.assertRaisesRegex(WorldCombatRejected,'physical'):quote(state(mobs={M:row}))
 def test_original_definition_identity_and_hp_cannot_be_invented(self):
  for change,reason in [({'template_id':78},'identity'),({'hp':(50,999)},'pool'),({'original_definition':{}},'properties')]:
   with self.assertRaisesRegex(WorldCombatRejected,reason):quote(state(mobs={M:mob(**change)}))
  row=mob();row['original_definition']['attributes']['nTmplID']='123'
  with self.assertRaisesRegex(WorldCombatRejected,'attribute_template'):quote(state(mobs={M:row}))
 def test_scalar_physical_range_and_layer_are_checked(self):
  quote(state(mobs={M:mob(physical_position=(100,0,0,0))}))
  for pos in [(100.01,0,0,0),(0,0,101,0),(25,0,0,1)]:
   with self.assertRaisesRegex(DamageRejected,'range'):quote(state(mobs={M:mob(physical_position=pos)}))
 def test_no_nearest_mob_autoattack_and_native_rid_union(self):
  self.assertEqual(request_target(request(selected_target_id=0)),M)
  for req in [request(selected_target_id=0,target_type=3,target_raw=''),request(selected_target_id=0,target_raw='0000000000000000')]:
   with self.assertRaisesRegex(WorldCombatRejected,'explicit'):request_target(req)
  with self.assertRaisesRegex(WorldCombatRejected,'current_world'):quote_selected_cast(CTX,player(),request(selected_target_id=M+999),state()['mobs'],accepted_spell=100,cast_serial=1,target_generation=1,catalog_data=data())
 def test_retransmission_and_second_animation_never_repeat_damage(self):
  s=state();q=quote(s);after,_=apply_quote(s,q)
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate'):apply_quote(after,q)
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate'):quote(after)
  self.assertEqual(after['mobs'][M]['hp'],(40,100))
 def test_atomic_stale_pools_reject_and_death_token_once(self):
  s=state();q=quote(s);stale=copy.deepcopy(s);stale['mobs'][M]['dingli']=(9,10)
  with self.assertRaisesRegex(WorldCombatRejected,'stale_target'):apply_quote(stale,q)
  moved=copy.deepcopy(s);moved['mobs'][M]['physical_position']=(1000,0,0,0)
  with self.assertRaisesRegex(WorldCombatRejected,'stale_target_snapshot'):apply_quote(moved,q)
  after,_=apply_quote(s,q);second=quote(after,cast_serial=2);dead,tokens=apply_quote(after,second)
  self.assertEqual(dead['mobs'][M]['hp'],(0,100));self.assertFalse(dead['mobs'][M]['alive']);self.assertEqual(len(tokens),1)
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate'):apply_quote(dead,second)
  with self.assertRaisesRegex(WorldCombatRejected,'dead'):quote(dead,cast_serial=3)
 def test_cast_serial_is_target_independent(self):
  s=state();q=quote(s);after,_=apply_quote(s,q)
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate'):
   quote_selected_cast(CTX,player(),request(selected_target_id=N),after['mobs'],accepted_spell=100,cast_serial=1,target_generation=1,receipts=after['receipts'],catalog_data=data())
 def test_combo_variants_do_not_aggregate_from_vector_order(self):
  s=state();q=quote_selected_cast(CTX,player(),request(spell_id=300),s['mobs'],accepted_spell=300,cast_serial=1,target_generation=1,rng=lambda:.5,catalog_data=data())
  self.assertEqual(q['damage_plan']['hits'],[])
  q=quote_selected_cast(CTX,player(),request(spell_id=300),s['mobs'],accepted_spell=100,cast_serial=1,target_generation=1,rng=lambda:.5,catalog_data=data())
  self.assertEqual(len(q['damage_plan']['hits']),1)
 def test_respawn_requires_deadline_new_identity_and_rejects_old_quote(self):
  s=state(mobs={M:mob(hp=(1,100))});q=quote(s);dead,_=apply_quote(s,q)
  with self.assertRaisesRegex(WorldCombatRejected,'not_due'):respawn_snapshot(dead['mobs'][M],new_actor=M+5,new_generation=2,now=9,respawn_at=10)
  fresh=respawn_snapshot(dead['mobs'][M],new_actor=M+5,new_generation=2,now=10,respawn_at=10)
  self.assertEqual((fresh['hp'],fresh['dingli'],fresh['generation']),((100,100),(10,10),2))
  newstate=copy.deepcopy(dead);newstate['mobs']={M+5:fresh};newstate['receipts']=[]
  with self.assertRaisesRegex(WorldCombatRejected,'current_world'):apply_quote(newstate,q)
  # Even a mistakenly reused RID cannot receive an old generation's quote.
  reused=copy.deepcopy(s);reused['mobs'][M]['generation']=2
  with self.assertRaisesRegex(WorldCombatRejected,'generation'):apply_quote(reused,q)
 def test_context_owner_and_duplicate_registry_keys_reject(self):
  with self.assertRaisesRegex(WorldCombatRejected,'caster_context'):
   quote_selected_cast(dict(CTX,owner=P+1),player(),request(),state()['mobs'],accepted_spell=100,cast_serial=1,target_generation=1)
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate_mob_key'):quote(state(mobs={M:mob(),str(M):mob()}))
if __name__=='__main__':unittest.main()
