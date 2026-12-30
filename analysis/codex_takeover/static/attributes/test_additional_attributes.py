from pathlib import Path
import json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import additional_attributes as a

class AdditionalTests(unittest.TestCase):
 def test_explicit_jianxin_is_signed_pve_source_never_final_fight99(self):
  # Actual captured nonzero original row; nJianxin is an i32 at0x88.
  actual=a.normalize(1208)
  self.assertEqual(actual['raw_fields']['nJianxin'],48)
  self.assertEqual(actual['explicit_pve_rating'],48)
  self.assertEqual(actual['fight'][99],0)
  self.assertFalse(any(row['wire_index']==99 for row in actual['field_sources']))
  row=dict(a.rows()[1208]);raw=bytearray.fromhex(row['raw']);struct.pack_into('<i',raw,0x88,-7)
  negative=a.normalize(dict(row,raw=raw.hex()))
  self.assertEqual(negative['explicit_pve_rating'],-7)
  self.assertEqual(negative['_rating_basis']['pve']['offset'],0x88)
  self.assertTrue(negative['_rating_basis']['final_fight99_excluded'])
  nodes=a.normalize_node_attributes({'m_nJianxin':'-11','m_nGongli':'-2'})
  self.assertEqual((nodes['explicit_rating'],nodes['explicit_pve_rating']),(-2,-11))
  self.assertEqual(nodes['fight'][99],0)
  self.assertEqual(nodes['unresolved_nonzero'],[])
 def test_original_node_attributes_normalize_without_derived_duplicates(self):
  source=dict(m_nLidao='2',m_nGengu='3',m_nQijin='5',m_nShenfa='7',m_nDongcha='11',m_nRenjin='13',
              m_nWaigongAtkMin='17',m_nWaigongAtkMax='19',m_fCritPCT='0.03',m_nGongli='-2',m_nPoding='9',
              m_nLevelCond='110',m_nAcupointID='101')
  out=a.normalize_node_attributes(source,source_key='jingmai:1:5')
  self.assertEqual(out['primary'],[2,3,5,7,11,13]);self.assertEqual((out['fight'][7],out['fight'][8]),(17,19))
  self.assertEqual(out['fight'][39],30);self.assertEqual(out['explicit_rating'],-2)
  self.assertEqual([r['field'] for r in out['unresolved_nonzero']],['m_nPoding'])
  self.assertEqual(out['source_key'],'jingmai:1:5')
 def test_unequal_native_row_uses_actual_primary_packet_order(self):
  self.assertEqual(a.rows()[406]['primary'],dict(Lidao=10,Qijin=30,Gengu=39,Dongcha=10,Shenfa=19,Renjin=0))
  self.assertEqual(a.normalize(406)['primary'],[10,39,30,19,10,0])
 def test_actual_level110_selects_original_3210_for_all_careers(self):
  source=[r for r in a.level_rows() if int(r['level'])==110]
  self.assertEqual(len(source),14)
  for row in source:
   out=a.level_primary_source(row)
   self.assertEqual(out['row_id'],3210)
   self.assertEqual(out['primary'],[990]*5+[0])
  self.assertEqual(a.normalize(3220)['primary'],[1240]*5+[0])
 def test_secondary_is_original_flat_without_repeat_primary_derivation(self):
  out=a.normalize(3210)
  self.assertEqual([(i,out['fight'][i]) for i in (0,2,3,5,7,8,10)],[(0,21262),(2,316),(3,316),(5,2042),(7,1381),(8,1381),(10,3122)])
  self.assertEqual(out['explicit_rating'],-4964)
  self.assertEqual(out['_rating_basis']['offset'],0x16c)
  self.assertEqual(out['policy'],a.POLICY)
 def test_percentages_use_definition_id_not_reflection_enum(self):
  out=a.normalize(3210)
  f=next(f for f in out['field_sources'] if f['field']=='fCritPCT')
  self.assertEqual((f['offset'],f['definition_id'],f['wire_index'],f['precision'],f['wire_value']),(0xc0,40,39,'0.001',715))
  self.assertEqual(f['resource_precision'],'0.0001') # original metadata is retained
  self.assertEqual(out['fight'][37],1349)
  for field in out['field_sources']:
   self.assertEqual(field['wire_index'],int(a.definitions()[field['enum']]['Id'])-1)
 def test_unknown_weather_coefficient_is_visible_and_not_faked_flat(self):
  out=a.normalize(3210)
  self.assertEqual({r['field'] for r in out['unresolved_nonzero']},{'fSunshineAtkMult','fThunderAtkMult','fSnowAtkMult'})
  self.assertTrue(all(r['raw']==.25 for r in out['unresolved_nonzero']))
  self.assertEqual(out['fight'][136],0)
 def test_scale_matches_native_per_field_truncation_and_keeps_source(self):
  out=a.normalize(3210,scale=.7)
  self.assertEqual(out['primary'],[693]*5+[0]);self.assertEqual(out['fight'][7],966)
  self.assertEqual(out['raw_fields']['nWaigongATK'],1381)
  self.assertEqual(out['fields']['dwEquipAdditionalID'],3210)
 def test_shape_nonfinite_unknown_level_and_input_immutability(self):
  row=dict(a.rows()[3210]);raw=bytes.fromhex(row['raw'])
  with self.assertRaises(ValueError):a.normalize(dict(row,raw=raw[:-1].hex()))
  damaged=bytearray(raw);struct.pack_into('<f',damaged,0xb8,float('nan'))
  with self.assertRaises(ValueError):a.normalize(dict(row,raw=damaged.hex()))
  with self.assertRaises(ValueError):a.level_primary_source('AC_WUDU',10000)
  a.normalize(row);self.assertEqual(row,a.rows()[3210])

if __name__=='__main__':unittest.main()
