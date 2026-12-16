import sys,json,hashlib,unittest,random
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_craft_catalog as r
import identity_crafting as f
import identity_craft_affixes as affixes

class CraftingTests(unittest.TestCase):
 def test_recipe_scalar_lookup_preserves_validation_and_detached_public_rows(self):
  c=r.CraftCatalog();self.assertEqual(c.recipe_skill_type(16000),c.recipe(16000)['skill_type'])
  detached=c.recipe(16000);detached['raw']['enSkillType']='UNKNOWN';detached['source']='changed'
  self.assertEqual(c.recipe_skill_type(16000),16);self.assertTrue(c.recipe(16000)['source'])
  with self.assertRaisesRegex(ValueError,'unknown_original_recipe'):c.recipe_skill_type(65535)
  st=f.initial_state();st['skills']['2']['recipes']=[16000]
  with self.assertRaisesRegex(ValueError,'learned_recipe_skill_mismatch'):f.validate_crafting(st,catalog_data=c)
  st['skills']['2']['recipes']=[];st['completed']['65535']=1
  with self.assertRaisesRegex(ValueError,'unknown_original_recipe'):f.validate_crafting(st,catalog_data=c)
  c.data['recipes']['16000']['raw']['enSkillType']='UNKNOWN'
  with self.assertRaisesRegex(ValueError,'unknown_original_skill_type'):c.recipe_skill_type(16000)
 def fixture(self,rid=16000,*,state=None):
  c=r.catalog();st=f.initial_state()if state is None else state
  inv=[{'container':2,'slot':i,'template_id':v['template_id'],'amount':v['amount']+3,'uid':i+100,'flags':0}for i,v in enumerate(c.material_requirements(rid))]
  command={'action':'manufacture','mid':0x45CF,'recipe_id':rid,'materials':[{'bag_type':1,'bag_slot':i,'item_num':v['amount']}for i,v in enumerate(c.material_requirements(rid))],'catalyst_type':0,'use_bound':0}
  return st,command,inv
 def test_original_catalog_hashes_and_counts(self):
  c=r.catalog();H=Path(r.CATALOG_PATH).parent
  self.assertEqual(len(c.data['recipes']),2612);self.assertEqual(len(c.supported_recipe_ids()),2367)
  self.assertEqual(sum('nItemID'not in x['raw']for x in c.data['recipes'].values()),237)
  for x in c.data['sources'].values():self.assertEqual(hashlib.sha256((H/x['file']).read_bytes()).hexdigest(),x['sha256'])
  self.assertEqual(c.enums['CRAFT_MEDICINE'],16);self.assertEqual(c.enums['CRAFT_NPC'],19);self.assertEqual(c.enums['CRAFT_COOKING'],18)
 def test_initial_book_separates_legacy_skill_and_modern_proficiency(self):
  st=f.initial_state();self.assertEqual(len(st['skills']),20);self.assertEqual(len(st['proficiency']),18)
  self.assertTrue(all(x['level']==1 and not x['recipes']for x in st['skills'].values()))
  books=f.book_rows(st);med=next(x for x in books if x['skill_type']==16)
  self.assertEqual(len(med['recipes']),19);self.assertNotIn(2007,next(x for x in books if x['skill_type']==2)['recipes'])
  prof=next(x for x in f.proficiency_rows(st)if x['skill_type']==2);self.assertEqual(prof['next_exp'],200)
 def test_medicine_original_cost_weights_and_no_mutation(self):
  st,cmd,inv=self.fixture();before=deepcopy((st,cmd,inv))
  a=f.quote_craft(st,cmd,inv,ticket=69,currencies={'0':100});b=f.quote_craft(st,cmd,inv,ticket=70)
  self.assertEqual(a['grants'],[{'template_id':520051,'amount':1,'bound_required':False}])
  self.assertEqual(b['grants'][0]['template_id'],9002038)
  self.assertEqual(a['money_costs'],[{'money_type':0,'amount':100}]);self.assertEqual(a['weight_total'],100)
  self.assertEqual(a['proficiency_gain'],20);self.assertEqual(a['crafting_after']['proficiency']['16'],{'level':1,'exp':20})
  self.assertEqual(a['consumes'][1]['amount'],2);self.assertEqual(a['consumes'][1]['wire_bag_type'],1)
  self.assertEqual(before,(st,cmd,inv))
 def test_no_free_material_missing_recipe(self):
  st=f.initial_state();cmd={'action':'manufacture','recipe_id':2001,'materials':[]}
  with self.assertRaisesRegex(ValueError,'missing_material_definition'):f.quote_craft(st,cmd,[],ticket=0)
 def test_actual_counts_and_currency_gate(self):
  st,cmd,inv=self.fixture()
  with self.assertRaisesRegex(ValueError,'money_lacking'):f.quote_craft(st,cmd,inv,ticket=0,currencies={'0':99})
  cmd['materials'][1]['item_num']=1
  with self.assertRaisesRegex(ValueError,'requirements_mismatch'):f.quote_craft(st,cmd,inv,ticket=0)
  cmd['materials'][1]['item_num']=99
  with self.assertRaisesRegex(ValueError,'amount_lacking'):f.quote_craft(st,cmd,inv,ticket=0)
 def test_duplicate_slot_rejected_split_stacks_allowed(self):
  st,cmd,inv=self.fixture();cmd['materials'].append(deepcopy(cmd['materials'][0]))
  with self.assertRaisesRegex(ValueError,'duplicate_material_slot'):f.quote_craft(st,cmd,inv,ticket=0)
  st,cmd,inv=self.fixture();cmd['materials'][1]['item_num']=1
  inv.append(dict(inv[1],slot=8,uid=108));cmd['materials'].append({'bag_type':1,'bag_slot':8,'item_num':1})
  self.assertEqual(len(f.quote_craft(st,cmd,inv,ticket=0)['consumes']),3)
 def test_wire_bag_one_is_normal_bag_not_equipment(self):
  st,cmd,inv=self.fixture();inv[0]['container']=1
  with self.assertRaisesRegex(ValueError,'slot_empty'):f.quote_craft(st,cmd,inv,ticket=0)
  st,cmd,inv=self.fixture();cmd['materials'][0]['bag_type']=2
  with self.assertRaisesRegex(ValueError,'unsupported_material_bag_type'):f.quote_craft(st,cmd,inv,ticket=0)
 def test_bound_material_cannot_be_unbound(self):
  st,cmd,inv=self.fixture();inv[0]['flags']=1
  with self.assertRaisesRegex(ValueError,'bound_material_not_authorized'):f.quote_craft(st,cmd,inv,ticket=0)
  cmd['use_bound']=1;self.assertTrue(f.quote_craft(st,cmd,inv,ticket=0)['grants'][0]['bound_required'])
 def test_recipe_level_and_manual_learning_gate(self):
  st,cmd,inv=self.fixture(2007)
  with self.assertRaisesRegex(ValueError,'skill_level_lacking'):f.quote_craft(st,cmd,inv,ticket=0)
  st['skills']['2']['level']=3
  with self.assertRaisesRegex(ValueError,'recipe_not_learned'):f.quote_craft(st,cmd,inv,ticket=0)
  st['skills']['2']['recipes']=[2007];tickets=affixes.random_tickets(2,3,6101039,random.Random(1));q=f.quote_craft(st,cmd,inv,ticket=0,affix_tickets=tickets)
  self.assertEqual(q['grants'][0]['template_id'],6101039)
  self.assertIn('affixes',q['grants'][0]);self.assertEqual(q['affix_generation']['group_id'],41)
 def test_proficiency_upgrade_uses_own_threshold_and_does_not_grant_skill4(self):
  st,cmd,inv=self.fixture(2007);st['skills']['2'].update(level=3,recipes=[2007]);st['proficiency']['2']['exp']=190
  tickets=affixes.random_tickets(2,3,6101039,random.Random(1));q=f.quote_craft(st,cmd,inv,ticket=0,affix_tickets=tickets)
  self.assertEqual(q['crafting_after']['proficiency']['2'],{'level':2,'exp':40})
  self.assertEqual(q['crafting_after']['skills']['2']['level'],3)
 def test_client_display_products_are_never_rewards(self):
  st,cmd,inv=self.fixture(30001);c=r.catalog();total=sum(x['weight']for x in c.products(30001))
  q=f.quote_craft(st,cmd,inv,ticket=total-1)
  self.assertEqual(total,6000);self.assertEqual(q['grants'][0]['template_id'],450023006)
  self.assertNotIn(q['grants'][0]['template_id'],[450051001,450051002,450051003])
 def test_original_furniture_and_yirong(self):
  for rid,tid in [(17003,220901),(15003,10101145)]:
   st,cmd,inv=self.fixture(rid);q=f.quote_craft(st,cmd,inv,ticket=0)
   self.assertEqual(q['grants'][0]['template_id'],tid)
 def test_npc_and_optional_rules_fail_closed(self):
  st,cmd,inv=self.fixture(13700)
  self.assertEqual(f.quote_craft(st,cmd,inv,ticket=0)['grants'][0]['template_id'],6014018)
  self.assertEqual(f.quote_craft(st,cmd,inv,ticket=0,npc_verified=True)['grants'][0]['template_id'],6014018)
  st,cmd,inv=self.fixture();cmd.update(action='craft',npc=99)
  with self.assertRaisesRegex(ValueError,'craft_npc_not_verified'):f.quote_craft(st,cmd,inv,ticket=0)
  self.assertTrue(f.quote_craft(st,cmd,inv,ticket=0,npc_verified=True)['committable'])
  cmd.update(action='manufacture',catalyst_type=1)
  with self.assertRaisesRegex(ValueError,'catalyst_luck_rule'):f.quote_craft(st,cmd,inv,ticket=0)
 def test_unknown_positive_weight_branch_not_silently_renormalized(self):
  d=deepcopy(r.catalog().data);d['item_refs']['9002038']['kind']='unknown';c=r.CraftCatalog(d)
  st,cmd,inv=self.fixture()
  with self.assertRaisesRegex(ValueError,'unsupported_original_product'):f.quote_craft(st,cmd,inv,ticket=0,catalog_data=c)
 def test_canonical_state_and_stale_quote(self):
  for bad in [{'skills':{16:{'level':1,'exp':0}}},{'completed':{'016000':1}},{'skills':{'16':{'level':1,'exp':0.0}}},{'completed':{'16000':True}}]:
   with self.assertRaises(ValueError):f.validate_crafting(bad)
  st,cmd,inv=self.fixture();q=f.quote_craft(st,cmd,inv,ticket=0);after=f.apply_quote(st,q)
  self.assertEqual(after['completed'],{'16000':1})
  with self.assertRaisesRegex(ValueError,'stale_craft_quote'):f.apply_quote(after,q)
  self.assertEqual(json.loads(json.dumps(after)),after)
 def test_disabled_construction_and_invalid_ticket(self):
  st,cmd,inv=self.fixture()
  for ticket in [-1,100,True]:
   with self.assertRaises(ValueError):f.quote_craft(st,cmd,inv,ticket=ticket)
  d=deepcopy(r.catalog().data);d['recipes']['16000']['raw']['bEnable']='FALSE'
  with self.assertRaisesRegex(ValueError,'recipe_disabled'):f.quote_craft(st,cmd,inv,ticket=0,catalog_data=r.CraftCatalog(d))
  d['recipes']['16000']['raw'].update(bEnable='TRUE',enConstructionType='CRAFT_CONSTRUCTION_UNKNOWN')
  with self.assertRaisesRegex(ValueError,'construction_rule'):f.quote_craft(st,cmd,inv,ticket=0,catalog_data=r.CraftCatalog(d))

if __name__=='__main__':unittest.main()
