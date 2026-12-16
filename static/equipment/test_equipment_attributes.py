"""Native equipment stat regressions, clean aggregation and rejection boundaries."""
from pathlib import Path
import sys,unittest,struct,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from equipment_attributes import sources,base_source,set_catalog,select_equipment
from native_items import EquipmentItem
from native_equipment_catalog import catalog
class EquipmentAttributeTests(unittest.TestCase):
 def equip(self,tid,guid=10,pos=3,container=1):return EquipmentItem(tid,guid,pos,1000,container)
 def test_real_head_armor_percent_and_pve_adjustment(self):
  r=sources([self.equip(6003084)],5,100)[0]
  self.assertEqual((r['fight'][7],r['fight'][8],r['fight'][10],r['fight'][5]),(17,21,162,131))
  self.assertEqual(r['fight'][41],10) #native cache rate .001, original f32 .01
  self.assertEqual((r['fight'][97],r['fight'][101]),(5,16))
  self.assertEqual(r['explicit_pve_rating'],524)
  self.assertEqual(r['fight'][99],0) #rating adjustment must not feed back as final cache
 def test_primary_is_raw_not_prederived(self):
  r=sources([self.equip(6005040)],5,100)[0]
  self.assertEqual(r['primary'],[11,0,0,0,13,0])
  self.assertEqual((r['fight'][7],r['fight'][8]),(0,0))
  self.assertEqual((r['fight'][10],r['fight'][5]),(52,41))
 def test_starter_weapons_are_each_counted_once(self):
  items=[self.equip(6201001,1,0),self.equip(6202001,2,1)]
  rs=sources(items,2,1)
  self.assertEqual(sum(r['fight'][7] for r in rs),14)
  self.assertEqual(sum(r['fight'][8] for r in rs),24)
  self.assertEqual(sum(r['explicit_pve_rating'] for r in rs),7)
  with self.assertRaisesRegex(ValueError,'Duplicate'):sources([*items,items[0]],2,1)
 def test_bag_and_lingshi52_are_not_double_counted(self):
  self.assertEqual(sources([self.equip(6003084,container=2),self.equip(999999,container=52)],5,100),[])
 def test_real_single_set_item_keeps_fixed_stats_without_bonus(self):
  rs=sources([self.equip(6008102)],5,100)
  self.assertEqual(len(rs),1)
  self.assertEqual((rs[0]['fight'][7],rs[0]['fight'][8],rs[0]['fight'][10],rs[0]['fight'][5]),(27,32,230,177))
  self.assertEqual((rs[0]['fight'][41],rs[0]['fight'][97],rs[0]['fight'][101]),(10,9,22))
  self.assertEqual(rs[0]['explicit_pve_rating'],556)
 def test_two_and_four_piece_original_set_thresholds_once(self):
  items=[self.equip(tid,20+i,pos) for i,(tid,pos) in enumerate([(6003102,3),(6004102,4),(6005102,5),(6008102,8)])]
  for count,expected in [(1,[]),(2,[800201]),(3,[800201]),(4,[800201,800202])]:
   rs=sources(items[:count],5,100);bonus=[r for r in rs if r['source_kind']=='equipment_set']
   self.assertEqual([int(r['source_key'].rsplit(':',1)[1]) for r in bonus],expected)
   self.assertTrue(all(r['set_piece_count']==count for r in bonus))
   if bonus:self.assertEqual((bonus[0]['fight'][41],bonus[0]['fight'][101]),(30,9))
   if len(bonus)==2:self.assertEqual((bonus[1]['fight'][0],bonus[1]['fight'][39],bonus[1]['fight'][101]),(620,20,9))
  # A replacement from the same original part group still counts one instance.
  items[0]=self.equip(6003103,99,3)
  self.assertEqual(len([r for r in sources(items,5,100) if r['source_kind']=='equipment_set']),2)
  self.assertEqual(len([r for r in sources(items[:1],5,100) if r['source_kind']=='equipment_set']),0)
 def test_real_five_bag_equipment_sources(self):
  items=[self.equip(tid,40+i,pos) for i,(tid,pos) in enumerate([(6003084,3),(6005040,5),(6006040,6),(6004040,4),(6008102,8)])]
  rs=sources(items,5,100)
  self.assertEqual(len(rs),5)
  self.assertEqual([sum(r['primary'][i] for r in rs) for i in range(6)],[11,26,13,13,13,0])
  self.assertEqual(sum(r['fight'][10] for r in rs),609)
  self.assertEqual(sum(r['fight'][5] for r in rs),481)
 def test_all_original_set_properties_and_mixed_tier_lower_rank(self):
  from additional_attributes import normalize
  data=set_catalog();self.assertEqual(len(data['sets']),254)
  property_ids=[]
  for row in data['sets'].values():
   for effect in row['effects']:
    self.assertEqual(effect['skill_id'],0)
    if effect['property_id']:
     self.assertFalse(normalize(effect['property_id'])['unresolved_nonzero']);property_ids.append(effect['property_id'])
  self.assertEqual(len(property_ids),410)
  self.assertEqual(len(set(property_ids)),300)
  from equipment_attributes import set_sources
  row=data['sets']['80101'];tid=row['members'][1]['item_ids'][0]
  self.assertEqual(set_sources([(tid,80101)],5),[])
  pair=set_sources([(6501181,80105),(6502182,80205)],0)
  self.assertEqual([(r['set_id'],r['set_piece_count']) for r in pair],[(80105,2)])
 def test_unknown_condition_effect_and_multiplier_reject(self):
  original=catalog().row(6005040)
  class Fake:
   def row(self,tid):return copy.deepcopy(original)
  for offset,fmt,value,pattern in [(0x380,'<f',.1,'Unsupported nonzero'),(0x428+8,'<Q',123,'nDecoIDArray'),(0x3cc,'<i',1,'condition')]:
   with self.subTest(offset=offset):
    raw=bytearray.fromhex(original['raw_hex']);struct.pack_into(fmt,raw,offset,value)
    if offset==0x3cc:struct.pack_into('<i',raw,0x3d4,123)
    bad=dict(original,raw_hex=raw.hex())
    class F:
     def row(self,tid):return copy.deepcopy(bad)
    with self.assertRaisesRegex(ValueError,pattern):sources([self.equip(6005040)],5,100,catalog=F())
 def test_source_composition_is_pure_and_repeatable(self):
  items=[self.equip(6004040)];before=copy.deepcopy(items)
  self.assertEqual(sources(items,5,100),sources(items,5,100));self.assertEqual(items,before)
 def test_all_fourteen_career_starter_pairs_have_supported_sources(self):
  from career_profiles import load_profiles
  profiles=load_profiles();self.assertEqual(set(profiles),set(range(14)))
  for career,p in profiles.items():
   with self.subTest(career=career):
    items=[EquipmentItem(e['template_id'],100+i,e['position'],e['durability'],1) for i,e in enumerate(p['equipment'])]
    result=sources(items,career,1)
    self.assertEqual(len(result),2)
    self.assertTrue(all(r['unresolved_nonzero']==[] for r in result))
 def test_pvp_page_prefers_active_and_falls_back_per_slot(self):
  pve=self.equip(6003084,1,3);pvp=self.equip(6003102,2,3,8)
  wrist=self.equip(6005040,3,5);shoe=self.equip(6008102,4,8,8)
  items=[pve,pvp,wrist,shoe];before=copy.deepcopy(items)
  self.assertEqual([i.guid for i in select_equipment(items,1)],[1,3,4])
  self.assertEqual([i.guid for i in select_equipment(items,8)],[2,3,4])
  self.assertEqual(items,before)
  active=sources(items,5,100,active_container=8)
  self.assertEqual(len(active),4) # three fixed rows plus original2-piece bonus
  self.assertEqual(active[-1]['source_kind'],'equipment_set')
  self.assertEqual(active[-1]['set_piece_count'],2)
  inactive=sources(items,5,100,active_container=1)
  self.assertEqual(len(inactive),3) # head6003084 is not a member
  self.assertEqual(sum(r['fight'][10] for r in inactive),162+52+230)
 def test_pvp_identity_validation_and_career_independence(self):
  pve=self.equip(6003102,1,3);pvp=self.equip(6003103,2,3,8)
  self.assertEqual(len(select_equipment([pve,pvp],8)),1)
  with self.assertRaisesRegex(ValueError,'Duplicate'):select_equipment([pve,self.equip(6003103,1,3,8)],8)
  with self.assertRaisesRegex(ValueError,'Duplicate'):select_equipment([pvp,self.equip(6003103,3,3,8)],8)
  for invalid in (0,2,True,'8'):
   with self.assertRaisesRegex(ValueError,'active'):select_equipment([],invalid)
  # Actor+1238 is active-container8, not career8; no profession restriction.
  for career in range(14):
   self.assertEqual(len(sources([pve],career,100)),1)
   self.assertEqual(len(sources([pvp],career,100,active_container=8)),1)
if __name__=='__main__':unittest.main()
