"""User one-percent recovery preserves cap, due ticks and a depleted old save."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_vitality_policy import configure
from vitality_state import initialize,advance,consume,UINT32_MAX

class RecoveryPolicyTests(unittest.TestCase):
 def test_enable_preserves_depleted_old_balance_without_retroactive_gift(self):
  old=initialize(5,130,1000,current=60000,restore_sec=0,restore_count=0)
  new=configure(old,2000,[])
  self.assertEqual(new['current'],60000);self.assertEqual(new['maximum'],64000)
  self.assertEqual((new['restore_sec'],new['restore_count'],new['next_restore']),(60,640,2060))
 def test_subminute_reentry_keeps_deadline_offline_ticks_and_original_cap(self):
  start=configure(initialize(5,130,1000,current=0,restore_sec=0,restore_count=0),1000,[])
  entered=configure(start,1059,[]);self.assertEqual(entered['next_restore'],1060)
  self.assertEqual(advance(entered,1060,[])['current'],640)
  full=advance(start,7000,[]);self.assertEqual(full['current'],64000);self.assertEqual(full['next_restore'],UINT32_MAX)
  spent=consume(full,1000,7000,[]);self.assertEqual((spent['current'],spent['next_restore']),(63000,7060))
  self.assertEqual(advance(spent,7060,[])['current'],63640)
 def test_low_level_has_no_unearned_capacity_and_clock_rollback_refuses(self):
  zero=configure(initialize(5,1,1000,current=0,restore_sec=0,restore_count=0),1000,[])
  self.assertEqual((zero['current'],zero['maximum'],zero['restore_count']),(0,0,0))
  with self.assertRaises(ValueError):configure(zero,999,[])

if __name__=='__main__':unittest.main()
