import unittest,sys,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import jingwei_items as items
from native_jingwei import normalize_numeric
class Tests(unittest.TestCase):
 def test_import_is_pure_exact_guid_and_uses_original_piece_identity(self):
  role={'level':130,'inventory':[{'template_id':45000101,'guid':123,'container':2,'position':23,'count':2,'flags':0,'subtype':0}]}
  rules={'45000101':{'min_level':1,'max_level':0,'piece_id':101,'max_batch':9999}}
  state={'bag':{'101':1}};before=copy.deepcopy(state)
  with patch.object(items,'item_rules',return_value=rules):
   plan=items.quote_import_item(role,state,45000101,guid=123)
   self.assertEqual(plan['progress']['bag'],{'101':2});self.assertEqual(plan['consumes'],[{'guid':123,'count':1}]);self.assertEqual(plan['materials'],[])
   self.assertEqual(state,before)
   for context,kwargs in (({**role,'level':129},{'guid':123}),(role,{'guid':124}),(role,{'guid':123,'count':3}),(role,{'guid':123,'flags':2})):
    with self.assertRaises(ValueError):items.quote_import_item(context,state,45000101,**kwargs)
  self.assertEqual(state,before)
 def test_bound_clicked_stack_consumes_its_guid_only(self):
  role={'level':130,'inventory':[{'template_id':45000101,'guid':123,'container':2,'position':23,'count':2,'flags':1,'subtype':0},{'template_id':45000101,'guid':124,'container':2,'position':24,'count':3,'flags':0,'subtype':0}]}
  before=copy.deepcopy(role)
  plan=items.quote_import_item(role,{},45000101,flags=1,guid=123)
  self.assertEqual(plan['consumes'],[{'guid':123,'count':1}]);self.assertEqual(plan['materials'],[])
  self.assertEqual(plan['progress']['bag'],{'101':1});self.assertEqual(role,before)
  with self.assertRaises(ValueError):items.quote_import_item(role,{},45000101,flags=0,guid=123)
 def test_numeric_sender_fields_keep_source_gate(self):
  self.assertEqual(normalize_numeric({'mid':0x19ff,'values':[1,1,0,0,101,0,0,0]}),{'mid':0x19ff,'action':'mount','board':1,'col':1,'row':0,'piece':101,'bag_index':0})
  self.assertEqual(normalize_numeric({'mid':0x1a01,'values':[1,1,0]})['action'],'unmount')
  with self.assertRaises(ValueError):normalize_numeric({'mid':0x19ff,'values':[1,1,0,0,101,1,1,0]})
 def test_original_upgrade_request_bagpos_current_piece_and_current_cost(self):
  import native_jingwei,struct
  raw=struct.pack('>IIQQIii',36,0x19fd,0,123,0x19fd,0,102)
  command=native_jingwei.decode_request(raw,123)
  self.assertEqual(command,{'mid':0x19fd,'action':'upgrade_current','current_id':102,'bag_index':0})
  plan=native_jingwei.quote({'level':130},{'bag':{'102':1}},command,0)
  self.assertEqual(plan['progress']['bag'],{'103':1})
  self.assertEqual(plan['costs'],{'bound_silver':50000});self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}])
  with self.assertRaises(ValueError):native_jingwei.decode_request(raw,124)
 def test_current_420_original_item_rules_and_clicked_card(self):
  from static.ling_jingwei.build_item_rules import audit
  import json
  source=Path(__file__).parent/'item_rows.json'
  rows=json.loads(source.read_text(encoding='utf8'));self.assertEqual(len(rows),420)
  rules=items.item_rules();self.assertEqual(len(rules),420)
  for row in rows:self.assertEqual(audit(row),rules[str(row['id'])])
  plan=items.quote_import_item({'level':130},{},45000101)
  self.assertEqual(plan['progress']['bag'],{'101':1})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}]);self.assertEqual(plan['costs'],{})
  bad=copy.deepcopy(rows[0]);bad['other_effect']+=' ExtraUnverifiedEffect()'
  with self.assertRaises(ValueError):audit(bad)
  bad=copy.deepcopy(rows[0]);bad['cost_item_id']=1
  with self.assertRaises(ValueError):audit(bad)
if __name__=='__main__'                      :unittest.main()
