import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from xinfa_items import quote_learn_item
from xinfa_skills import quote,cost_rows,metadata
from xinfa_catalog import rows

class SkillTests(unittest.TestCase):
 def test_all_original_skill_costs_and_identity_present(self):
  ids={int(r['m_nSkillID']) for r in rows('XinFaSkillTable')}
  self.assertEqual(len(ids),348)
  self.assertFalse(ids-set(cost_rows()));self.assertFalse(ids-set(metadata()))
 def test_exact_paid_first_rank_and_original_reset_credit(self):
  p=quote_learn_item({'level':130},{},6304)['progress'];old=copy.deepcopy(p)
  q=quote({'level':130},p,{'position':0,'skill_id':19000031},0)
  self.assertEqual(q['costs'],{'xiuwei':30000})
  self.assertEqual(q['skills'],[19000031]);self.assertEqual(p,old)
  p['reset_xiuwei']=10000
  q=quote({'level':130},p,{'position':0,'skill_id':19000031},0)
  self.assertEqual(q['costs'],{'xiuwei':20000})
  self.assertEqual(q['progress']['reset_xiuwei'],0)
  self.assertEqual(p['reset_xiuwei'],10000)
  with self.assertRaises(ValueError):quote({'level':130},q['progress'],{'position':0,'skill_id':19000031},0)
  with self.assertRaises(ValueError):quote({'level':130},q['progress'],{'position':0,'skill_id':19000032},0)
  q['progress']['bag']['0']['cycle']=1
  r=quote({'level':130},q['progress'],{'position':0,'skill_id':19000032},0)
  self.assertEqual(r['costs'],{'xiuwei':90000})
  self.assertEqual(r['progress']['bag']['0']['skills'],[19000032])
 def test_unknown_wrong_book_level_and_rank_rejected(self):
  p=quote_learn_item({'level':130},{},6304)['progress'];old=copy.deepcopy(p)
  for level,sid in [(30,19000031),(130,19000011),(130,19000033),(130,1)]:
   with self.assertRaises(ValueError):quote({'level':level},p,{'position':0,'skill_id':sid},0)
  self.assertEqual(p,old)
if __name__=='__main__':unittest.main()
