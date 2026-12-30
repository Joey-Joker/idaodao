"""Actual source proofs and fail-closed normalization; no process access."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music_resources as resources
import identity_performance as performance
class Tests(unittest.TestCase):
 def test_actual_fields_are_corrected_without_modifying_capture(self):
  data=resources.catalog();raw_path=resources.ROOT/data['source']['file'];raw=raw_path.read_bytes()
  captured=json.loads(raw)['snapshot']['music']['music_rows'][0]
  self.assertEqual(captured['qin_num'],0) # Previous reader's mislabeled+58.
  self.assertEqual(captured['xiao_num'],1) # Previous reader's mislabeled+5C.
  song=resources.verify_song(1,performance.original_song(1))
  self.assertEqual(song['fields']['Qin_num'],1);self.assertEqual(song['fields']['Xiao_num'],0)
  self.assertEqual(song['fields']['Rhythm_partner_buff'],0);self.assertEqual(song['fields']['Rhythm_time'],10.)
  self.assertEqual(raw_path.read_bytes(),raw)
 def test_driver_only_is_not_a_stat_source_and_same_number_skill_is_distinct(self):
  d=resources.catalog();self.assertFalse(d['status']['original_gain_formula_recovered'])
  self.assertEqual(len(d['drivers']),15)
  for row in d['drivers'].values():
   self.assertIsNone(row['benefit_stat_source']);self.assertIsNone(row['server_lifetime_ms'])
   self.assertEqual(row['classification'],'driver_skill_event_filter_only')
   self.assertEqual(row['skill_out'][0]['operations'],[{'name':'BlockEvent','arguments':['All']}])
  wrong=next(r for r in d['same_number_skilldata']['rows']if r['id']==340001)
  self.assertEqual(wrong['group_id'],287000)
  self.assertEqual(d['same_number_skilldata']['missing'],list(range(340005,340011)))
  missing=d['effect_chain']['not_captured'];self.assertEqual(missing['buff_groups'],[340016,340022,340023])
  self.assertEqual(missing['buff_ids'],[340088,340089])
 def test_editing_derived_values_cannot_bless_a_changed_meaning(self):
  data=resources.catalog();data['songs']['1']['fields']['Qin_num']=0
  with tempfile.TemporaryDirectory()as folder:
   path=Path(folder)/'audit.json';path.write_text(json.dumps(data),encoding='utf8')
   try:
    with patch.object(resources,'PATH',path):
     resources._load.cache_clear()
     with self.assertRaisesRegex(ValueError,'derived fields'):resources.catalog()
   finally:resources._load.cache_clear()
if __name__=='__main__':unittest.main()
