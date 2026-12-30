import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_cooking_protocol as p
import identity_cooking as c
from copy import deepcopy

class CodecTests(unittest.TestCase):
 def test_info_golden_and_absolute_prof(self):
  wire=p.info_response([(2,1),(8,300)])
  self.assertEqual(wire.hex(),'000000020000000200000001000000080000012c')
  self.assertEqual(p.parse_info_response(wire)['recipes'],[(2,1),(8,300)])
  self.assertEqual(p.info_response([]),b'\0'*4)
 def test_info_request_and_sync(self):
  self.assertEqual(p.parse_info_request(p.info_request()),{'reserved':0})
  self.assertEqual(p.parse_proficiency_sync(p.proficiency_sync(2,9)),{'recipe_id':2,'proficiency':9})
 def test_request_golden(self):
  wire=p.cook_request(0,[(2,32,1),(2,33,2)],not_bound=1,fire_rid=0x0102030405060708)
  self.assertEqual(wire.hex(),'0000000000000001000000020000000200000020000000010000000200000021000000020102030405060708')
  out=p.parse_cook_request(wire)
  self.assertEqual(out['materials'][1],{'container':2,'slot':33,'amount':2})
  self.assertEqual(out['fire_rid'],0x0102030405060708)
 def test_response_golden(self):
  wire=p.cook_response(0,2,7,products=[(2220002,1)])
  self.assertEqual(wire,struct.pack('>iiiBi',0,2,7,0,1)+struct.pack('>ii',2220002,1))
  self.assertEqual(p.parse_cook_response(wire)['recipe_exp'],7)
  self.assertEqual(len(p.cook_response(-1)),17)
 def test_box_roundtrip(self):
  q=p.parse_open_box_request(p.open_box_request(2220157,35,2,[2210001,2210005]))
  self.assertEqual(q['select_items'],[2210001,2210005])
  self.assertEqual(p.parse_open_box_response(p.open_box_response(0,2220157,35,2)),{'ret':0,'box_id':2220157,'box_pos':35,'count':2})
 def test_counts_and_caps(self):
  for n in (-1,201):
   with self.assertRaises(p.CookingProtocolError):p.parse_info_response(struct.pack('>i',n))
  with self.assertRaises(p.CookingProtocolError):p.info_response([(1,0)]*201)
  with self.assertRaises(p.CookingProtocolError):p.cook_request(0,[(2,0,1)]*11)
  with self.assertRaises(p.CookingProtocolError):p.cook_response(0,products=[(1,1)]*6)
  with self.assertRaises(p.CookingProtocolError):p.open_box_request(1,0,1,[1]*129)
 def test_all_truncation_and_trailing(self):
  pairs=[(p.info_request(),p.parse_info_request),(p.info_response([(2,1)]),p.parse_info_response),
    (p.cook_request(2,[(2,0,1)]),p.parse_cook_request),(p.cook_response(0,2,1,products=[(2220002,1)]),p.parse_cook_response),
    (p.proficiency_sync(2,1),p.parse_proficiency_sync),(p.open_box_request(2220157,0,1,[2210001]),p.parse_open_box_request),
    (p.open_box_response(0),p.parse_open_box_response)]
  for wire,parse in pairs:
   for n in range(len(wire)):
    with self.assertRaises(p.CookingProtocolError):parse(wire[:n])
   with self.assertRaises(p.CookingProtocolError):parse(wire+b'\0')

class CookingTests(unittest.TestCase):
 def fixture(self,rid=2):
  inv=[{'container':2,'slot':32+i,'template_id':v['template_id'],'amount':5,'uid':100+i} for i,v in enumerate(c.recommended_materials(rid))]
  req={'recipe_id':0,'not_bound':0,'fire_rid':0,'materials':[{'container':2,'slot':32+i,'amount':v['amount']} for i,v in enumerate(c.recommended_materials(rid))]}
  return req,inv
 def test_original_counts(self):
  d=c.catalog().data
  self.assertEqual([len(d[k]) for k in ('recipes','materials','practice_decos','practice_levels','boxes')],[168,75,20,22,4])
 def test_new_book_empty_locked(self):
  self.assertEqual(c.validate_cooking({}),{'recipes':{}})
  self.assertFalse(c.is_unlocked({},2));self.assertTrue(c.is_unlocked({'recipes':{'2':1}},2))
  self.assertEqual(c.info_rows({}),[])
 def test_discovery_quote_exact_original_no_fabricated_progress(self):
  req,inv=self.fixture();before=deepcopy((req,inv));q=c.quote_cook({},req,inv,practice_level=1)
  self.assertEqual(q['recipe_id'],2);self.assertTrue(q['first_discovery'])
  self.assertEqual(q['vitality_cost'],120);self.assertEqual(q['money_cost'],10000)
  self.assertEqual(q['grants'],[{'template_id':2220002,'amount':1}])
  self.assertFalse(q['committable']);self.assertNotIn('recipe_prof_after',q)
  self.assertIn('original_recipe_proficiency_award',q['gaps'])
  self.assertEqual(before,(req,inv))
 def test_locked_nonzero_and_exact_combo_only(self):
  req,inv=self.fixture();req['recipe_id']=2
  with self.assertRaisesRegex(c.CookingRuleError,'recipe_not_unlocked'):c.quote_cook({},req,inv,practice_level=1)
  q=c.quote_cook({'recipes':{'2':1}},req,inv,practice_level=1)
  self.assertFalse(q['first_discovery'])
  inv[0]['template_id']=2210004
  with self.assertRaises(c.CookingRuleError):c.quote_cook({},req,inv,practice_level=1)
 def test_material_practice_and_talent_gate(self):
  req,inv=self.fixture(1)
  with self.assertRaisesRegex(c.CookingRuleError,'material_practice_level'):c.quote_cook({},req,inv,practice_level=1)
  self.assertEqual(c.quote_cook({},req,inv,practice_level=2)['recipe_id'],1)
  d=deepcopy(c.catalog().data);d['materials'][str(inv[0]['template_id'])]['iUnlockTalent']='12';d['materials'][str(inv[0]['template_id'])]['iUnlockTalentLevel']='2';cat=c.CookingCatalog(d)
  with self.assertRaisesRegex(c.CookingRuleError,'material_talent'):c.quote_cook({},req,inv,practice_level=2,catalog_data=cat)
  self.assertEqual(c.quote_cook({},req,inv,practice_level=2,talents={'12':2},catalog_data=cat)['recipe_id'],1)
 def test_duplicate_slot_and_template(self):
  req,inv=self.fixture();req['materials'][1]=deepcopy(req['materials'][0])
  with self.assertRaisesRegex(c.CookingRuleError,'duplicate_material_slot'):c.quote_cook({},req,inv,practice_level=1)
  req,inv=self.fixture();inv[1]['template_id']=inv[0]['template_id']
  with self.assertRaisesRegex(c.CookingRuleError,'duplicate_material_template'):c.quote_cook({},req,inv,practice_level=1)
 def test_shortage_no_mutation(self):
  req,inv=self.fixture();before=deepcopy(inv)
  for kwargs in [{'vitality_current':119},{'money_current':9999}]:
   with self.assertRaises(c.CookingRuleError):c.quote_cook({},req,inv,practice_level=1,**kwargs)
  inv[0]['amount']=0
  with self.assertRaises(c.CookingRuleError):c.quote_cook({},req,inv,practice_level=1)
  inv[0]['amount']=5;self.assertEqual(inv,before)
 def test_validate_canonical_keys_no_float(self):
  for st in [{'recipes':{2:1}},{'recipes':{'02':1}},{'recipes':{'2':1.0}},{'recipes':{'2':-1}},{'recipes':{'999999':1}},{'recipes':[]},{'all_unlocked':True}]:
   with self.assertRaises(c.CookingRuleError):c.validate_cooking(st)
 def test_unknown_recipe_no_guess_and_no_default_progress(self):
  req,inv=self.fixture();req['recipe_id']=999999
  with self.assertRaises(c.CookingRuleError):c.quote_cook({},req,inv,practice_level=1)
  q=c.quote_cook({},dict(req,recipe_id=0),inv,practice_level=1)
  with self.assertRaises(c.CookingRuleError):c.resolve_award(q,recipe_prof_after=1,practice_gain=100,critical=False,policy_id='')
 def test_trusted_award_detached_absolute_no_replay_engine(self):
  req,inv=self.fixture();q=c.quote_cook({},req,inv,practice_level=1)
  z=c.resolve_award(q,recipe_prof_after=3,practice_gain=7,critical=False,policy_id='test-fixture-external-authority')
  self.assertTrue(z['committable']);self.assertEqual(z['cooking_after'],{'recipes':{'2':3}})
  self.assertFalse(q['committable']);self.assertEqual(q['cooking_before'],{'recipes':{}})
  with self.assertRaises(c.CookingRuleError):c.resolve_award(z,recipe_prof_after=4,practice_gain=1,critical=False,policy_id='x')
 def test_critical_and_bonfire_not_invented(self):
  req,inv=self.fixture();q=c.quote_cook({},req,inv,practice_level=1)
  with self.assertRaisesRegex(c.CookingRuleError,'critical_output_unknown'):c.resolve_award(q,recipe_prof_after=1,practice_gain=1,critical=True,policy_id='fixture')
  req['fire_rid']=99;q=c.quote_cook({},req,inv,practice_level=1)
  with self.assertRaisesRegex(c.CookingRuleError,'bonfire_not_verified'):c.resolve_award(q,recipe_prof_after=1,practice_gain=1,critical=False,policy_id='fixture')
 def test_deco_source_no_guess_missing_gap(self):
  self.assertIsNone(c.practice_deco(1,2)['row'])
  rid=2;gap1=c.practice_deco(int(c.catalog().recipe(rid)['iRecipeLevel'])+1,rid)
  self.assertEqual(gap1['row']['rewardPracticePercentage'],'1')
 def test_offline_first_discovery_then_known_recipe(self):
  req,inv=self.fixture();state={'recipes':{}}
  candidate=c.quote_cook(state,req,inv,practice_level=1)
  self.assertFalse(candidate['committable']);self.assertEqual(state,{'recipes':{}})
  q=c.offline_award(candidate,state)
  self.assertTrue(q['committable']);self.assertEqual(q['cooking_after'],{'recipes':{'2':1}})
  self.assertEqual(q['practice_gain'],120);self.assertEqual(q['vitality_cost'],120)
  self.assertEqual(q['grants'],[{'template_id':2220002,'amount':1}])
  self.assertEqual(q['award_policy'],'offline-original-cost-cook-progress-v1')
  req['recipe_id']=2
  nextq=c.offline_award(c.quote_cook(q['cooking_after'],req,inv,practice_level=1),q['cooking_after'])
  self.assertEqual(nextq['recipe_prof_after'],2);self.assertFalse(nextq['first_discovery'])
  with self.assertRaisesRegex(c.CookingRuleError,'stale_cooking_quote'):c.offline_award(candidate,q['cooking_after'])
 def test_offline_does_not_award_unperformed_batch(self):
  req,inv=self.fixture();q=c.quote_cook({},req,inv,practice_level=1)
  for count in (0,2):
   with self.assertRaises(c.CookingRuleError):c.offline_award(q,{},completed_count=count)
  with self.assertRaises(c.CookingRuleError):c.offline_award(q,{'recipes':{'2':100}})

if __name__=='__main__':unittest.main()
