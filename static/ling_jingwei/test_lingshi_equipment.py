import unittest,copy,sys
from pathlib import Path
from dataclasses import asdict
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_items import EquipmentItem,NormalItem
from lingshi_equipment import quote_equip,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources,attribute_sources

def item(guid,position,container=2):
 return asdict(EquipmentItem(4020501,guid,position,0,container,1,{'main_attr':8102012,'refine':0,'identified':1,'lingli':10,'refining':0,'entries':[{'id':1012,'refine':0},{'id':1022,'refine':0}]}))
def request(src,slot,dst,dslot):return {'action':1,'source':src,'source_slot':slot,'destination':dst,'destination_slot':dslot,'count':0,'callback':7}
class Tests(unittest.TestCase):
 def test_expanded_slot49_wear_unwear_and_current_capacity_gate(self):
  role={'actor_id':123,'level':130,'bag_slots':50,'inventory':[item(11,49)],'equipped':[]}
  plan=quote_equip(role,{},request(2,49,52,0),0)
  self.assertEqual(plan['equipment_transfer']['equipped'],[item(11,0,52)])
  role={**role,**plan['equipment_transfer']}
  unmounted=quote_equip(role,{},request(52,0,2,49),0)
  self.assertEqual(unmounted['equipment_transfer']['inventory'],[item(11,49)])
  with self.assertRaises(ValueError):quote_equip({**role,'bag_slots':32},{},request(52,0,2,49),0)
 def test_equip_replace_and_unmount_keep_same_guids_and_ext(self):
  role={'actor_id':123,'level':130,'inventory':[item(11,23)],'equipped':[]};before=copy.deepcopy(role)
  plan=quote_equip(role,{},request(2,23,52,0),0);self.assertEqual(role,before)
  transfer=plan['equipment_transfer'];self.assertEqual(transfer['inventory'],[]);self.assertEqual(transfer['equipped'][0],item(11,0,52))
  role={**role,**transfer};role['inventory']=[item(12,23)]
  swapped=quote_equip(role,{},request(2,23,52,0),0)['equipment_transfer']
  self.assertEqual(swapped['inventory'],[item(11,23)]);self.assertEqual(swapped['equipped'],[item(12,0,52)])
  role={**role,**swapped}
  unmounted=quote_equip(role,{},request(52,0,2,24),0)['equipment_transfer']
  self.assertEqual(sorted(i['guid'] for i in unmounted['inventory']),[11,12]);self.assertEqual(unmounted['equipped'],[])
  self.assertEqual(next(i for i in unmounted['inventory'] if i['guid']==12),item(12,24))
 def test_wrong_slot_level_unbound_and_occupied_destination_reject_purely(self):
  role={'actor_id':123,'level':130,'inventory':[item(11,23)],'equipped':[]};before=copy.deepcopy(role)
  for context,move in ((role,request(2,23,52,1)),({**role,'level':119},request(2,23,52,0)),({**role,'inventory':[{**item(11,23),'flags':0}]},request(2,23,52,0))):
   with self.assertRaises(ValueError):quote_equip(context,{},move,0)
  self.assertEqual(role,before)
  role['equipped']=[item(12,0,52)]
  with self.assertRaises(ValueError):quote_equip(role,{},request(52,0,2,23),0)
 def test_equipped_attributes_are_native_ids_with_original_refine_multiplier(self):
  row=item(11,0,52);row['lingshi']['refine']=200;row['lingshi']['entries'][0]['refine']=100
  sources=attribute_sources([row])
  self.assertEqual([(r['attribute_id'],r['scale_numerator'],r['scale_denominator']) for r in sources],[(8102012,1200,1000),(8101012,1100,1000),(8101022,1000,1000)])
  self.assertEqual(attribute_sources([item(11,23)]),[])
 def test_original_refine_divisor_from_shipped_constant(self):
  import struct
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
  from inspect_native import m
  divisor=struct.unpack('<f',m.rd(0x582fd98,4))[0]
  self.assertEqual(divisor,1000.0)
  row=item(11,0,52);row['lingshi']['refine']=200
  main=attribute_sources([row])[0]
  self.assertEqual(main['scale_numerator']/main['scale_denominator'],1+200/divisor)
if __name__=='__main__'            :unittest.main()
