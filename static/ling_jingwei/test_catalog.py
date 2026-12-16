from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_lingshi_catalog import tables,original_pool,weighted_index,draw,RandomStream,forge_plan,enum_quality,enum_slot,validate_template_item
class Tests(unittest.TestCase):
 def test_original_weights_and_boundaries(self):
  self.assertEqual(original_pool(5011),((4020501,850),(4020502,150)))
  self.assertEqual(weighted_index([850,150],849),0);self.assertEqual(weighted_index([850,150],850),1)
  self.assertEqual(weighted_index([0,20,10,0,0],0),1)
 def test_deterministic_and_all_forge_targets_exist(self):
  self.assertEqual([draw(5011,RandomStream(b'test')) for _ in range(4)],[draw(5011,RandomStream(b'test')) for _ in range(4)])
  available={int(r['iItemId']) for r in tables()['LingshiTable']}
  for row in tables()['LingshiForgeTable']:
   self.assertTrue({v for v,w in original_pool(int(row['iForgeRandomPoolId'])) if w}.issubset(available))
 def test_costs_and_level_gates(self):
  with self.assertRaises(ValueError):forge_plan({'level':110},111,b'x')
  plan=forge_plan({'level':120},111,b'x',power_for_skills=lambda ids:len(ids)*10);self.assertEqual(plan['materials'],[{'template_id':3333001,'count':3}]);self.assertEqual(plan['costs'],{'silver_total':250000})
 def test_native_enum_domains_and_template_extension_validation(self):
  from lingshi_protocol import validate_item
  self.assertEqual(enum_quality('E_LINGSHI_QUALITY_TYPE_GREEN'),1)
  self.assertEqual(enum_quality('E_LINGSHI_QUALITY_ENTRY_TYPE_ORANGE',True),5)
  self.assertEqual(enum_slot('E_LINGSHI_SLOT_TYPE_SUNSET_1'),4)
  self.assertEqual(enum_slot('E_LINGSHI_SLOT_TYPE_NIGHT_4'),11)
  row={'main_attr':8102012,'refine':0,'identified':1,'lingli':15,'refining':0,'entries':[{'id':1012,'refine':0},{'id':1022,'refine':0}]}
  self.assertEqual(validate_template_item(4020501,row),row)
  for patch in ({'identified':True},{'refining':2},{'refine':65536},{'lingli':-1}):
   with self.assertRaises(ValueError):validate_item({**row,**patch})
  with self.assertRaises(ValueError):validate_template_item(4020501,{**row,'main_attr':8102013})
  with self.assertRaises(ValueError):validate_template_item(4020501,{**row,'entries':[{'id':12,'refine':0}]})
 def test_offline_forge_batch_ext_validity_atomic_failures_and_replay(self):
  from native_lingshi_catalog import quote
  role={'level':120,'actor_id':123,'lingshi_seed':b'fixed-server-seed','lingshi_power_for_skills':lambda ids:len(ids)*10}
  original={};request={'action':'forge','forge_id':111,'count':30}
  plan=quote(role,original,request,12.5);self.assertEqual(original,{})
  self.assertEqual(plan,quote(role,original,request,12.5))
  items=[r for r in plan['grants'] if 'lingshi' in r];self.assertEqual(len(items),30)
  for item in items:
   ext=item['lingshi'];validate_template_item(item['template_id'],ext)
   self.assertEqual(ext['lingli'],10*(len(ext['entries'])+1))
   groups=[next(r['iEntryGroupId'] for r in tables()['LingshiEntryTable'] if int(r['iEntryId'])==sub['id']) for sub in ext['entries']]
   self.assertEqual(len(groups),len(set(groups)))
  self.assertEqual(plan['costs'],{'silver_total':7500000})
  self.assertEqual(plan['materials'],[{'template_id':3333001,'count':90}])
  self.assertEqual(plan['progress']['forge_serial'],1)
  self.assertEqual(plan['response_after_grants']['equipment_count'],30)
  for invalid in ({'action':'forge','forge_id':140},{'action':'forge','forge_id':111,'count':31}):
   with self.assertRaises(ValueError):quote(role,original,invalid,12.5)
  with self.assertRaises(ValueError):quote({'level':120},original,request,12.5)
  self.assertEqual(original,{})
if __name__=='__main__'  :unittest.main()
