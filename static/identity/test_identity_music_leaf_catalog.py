from pathlib import Path
import sys,copy,json,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music_leaf_catalog as catalog
from static.identity import test_identity_performance_adapter as old
class Tests(unittest.TestCase):
 def test_actual29_rank_id_maps_never_numeric_rank_construction(self):
  d=catalog.catalog();self.assertEqual(len(d['rows']),29)
  self.assertEqual(catalog.group_rank(3000023,4)['id'],3001006)
  self.assertEqual(catalog.group_rank(3000023,6)['id'],3001008)
  self.assertEqual(catalog.group_rank(3000011,8)['id'],3001032)
  self.assertEqual(catalog.actual_skill(3000073)['group'],3000011)
  with self.assertRaises(ValueError):catalog.actual_skill(3000026)
  with self.assertRaises(ValueError):catalog.group_rank(3000043,6)
 def test_null_execution_empty_onehop_is_not_restored_gain_or_ttl(self):
  d=catalog.catalog()
  for row in d['rows'].values():
   self.assertEqual(set(row['functions'].values()),{'0x0'});self.assertIsNone(row['buff_ttl_ms'])
   self.assertEqual(row['effect_add_buff_ids'],[]);self.assertFalse(row['healing_formula_recovered'])
  row=catalog.actual_skill(3000023)
  self.assertEqual(row['fields']['m_nCategory1'],59)
  self.assertEqual(row['fields']['m_fSelectRange'],9000.)
  self.assertEqual(row['fields']['m_fCDLength'],1000.)
  self.assertIsNone(row['buff_ttl_ms'])
 def test_negative_damage_metadata_does_not_authorize_heal(self):
  row=catalog.actual_skill(3000011)
  self.assertEqual(row['fields']['m_nLifeDamageValue'],-2000)
  self.assertEqual(row['fields']['m_fLifeDamageFactor'],-1.)
  self.assertEqual(row['life_damage_type_name'],'HTT_OTHER1')
  self.assertFalse(row['healing_formula_recovered'])
 def test_actual_owned_score_can_be_planned_but_not_fake_issued(self):
  context,_=old.FreePerformanceAdapterTests().context(2)
  q=catalog.gain_plan(context['core'],7)
  self.assertFalse(q['committable']);self.assertEqual(q['candidate_main_group'],3000043)
  self.assertEqual(q['sources'],[]);self.assertEqual(q['grants'],[]);self.assertIsNone(q['original_buff_ttl_ms'])
  self.assertEqual(len(q['actual_main_ranks']),5)
  with self.assertRaises(ValueError):catalog.gain_plan(context['core'],1)
 def test_normalized_ttl_or_reflected_field_tamper_cannot_claim_proof(self):
  d=catalog.catalog();d['rows']['3000023']['buff_ttl_ms']=1000
  with tempfile.TemporaryDirectory()as folder:
   path=Path(folder)/'catalog.json';path.write_text(json.dumps(d),encoding='utf8')
   try:
    with patch.object(catalog,'PATH',path):
     catalog._load.cache_clear()
     with self.assertRaisesRegex(ValueError,'cannot be claimed'):catalog.catalog()
   finally:catalog._load.cache_clear()
if __name__=='__main__':unittest.main()
