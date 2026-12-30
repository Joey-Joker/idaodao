"""Resource expansion invariants and original Wudu variant regressions."""
from pathlib import Path
import unittest,json
HERE=Path(__file__).resolve().parent
class DecoGroupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.d=json.loads((HERE/'deco_groups.json').read_text(encoding='utf-8'));cls.cat=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
 def test_complete_knack_options_have_exact_unique_expansions(self):
  wanted={str(r['iSkillDecoID']) for r in self.cat['tables']['KnackCfgTable'] if r['iSkillDecoID']}
  self.assertEqual(set(self.d['groups']),wanted);self.assertEqual(len(wanted),252)
  ids=[i for xs in self.d['groups'].values() for i in xs]
  self.assertEqual(len(ids),369);self.assertEqual(len(set(ids)),369)
  for gid,xs in self.d['groups'].items():
   self.assertEqual(xs,sorted(set(xs)))
   for i in xs:self.assertEqual(self.d['definitions'][str(i)]['group_id'],int(gid))
 def test_wudu_variants_preserve_companion_rows(self):
  self.assertEqual(self.d['groups']['19001100'],[19001100])
  self.assertEqual(self.d['groups']['19001200'],[19001200,19001201,19001202])
  self.assertEqual(self.d['groups']['19001300'],[19001300,19001301,19001302])
  self.assertEqual(self.d['definitions']['19001201']['fields'],[36,39])
  self.assertEqual(self.d['definitions']['19001301']['fields'],[68])
 def test_motion_overrides_do_not_claim_unobserved_curve_or_delay(self):
  for gid,bid,st in [('19001200',171120,'ST_DEFAULT'),('19001300',171051,'ST_TYPE_1')]:
   r=self.d['server_meta'][gid]['behavior_override']
   self.assertEqual((r['behavior_id'],r['strike_type_symbol']),(bid,st))
   self.assertFalse(r['motion_verified']);self.assertTrue(r['do_not_reuse_base_630_path'])
   self.assertEqual(self.d['server_meta'][gid]['cast_length_rows'],[])
 def test_two_original_copies_exist_without_assuming_full_byte_identity(self):
  for r in self.d['definitions'].values():
   self.assertEqual(len(r['sources']),2)
   self.assertTrue(any(s['source_resource'].endswith('Retail') for s in r['sources']))
if __name__=='__main__':unittest.main()
