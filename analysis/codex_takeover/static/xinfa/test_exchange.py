import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from xinfa_exchange import quote

class ExchangeTests(unittest.TestCase):
 def test_original_book_cost_uses_selected_guid(self):
  progress={'bag':{'0':{'id':501,'level':0,'exp':0,'cycle':0}}}
  role={'level':130,'inventory':[{'template_id':6304,'guid':77,'position':3,'container':2,'count':2,'subtype':0,'flags':1}]}
  req={'position':0,'item_id':6304,'items':[{'position':3,'count':2}],'sheet_id':0,'sheets':[],'materials':[]}
  old=copy.deepcopy(progress);q=quote(role,progress,req,0)
  self.assertEqual(q['progress']['bag']['0']['peiyang_value'],200)
  self.assertEqual(q['consumes'],[{'guid':77,'count':2}])
  self.assertEqual(q['materials'],[]);self.assertEqual(progress,old)
  for change in ({'items':[{'position':3,'count':3}]},{'item_id':6333},{'sheet_id':150261},{'items':[{'position':3,'count':1},{'position':3,'count':1}]}):
   with self.assertRaises(ValueError):quote(role,progress,dict(req,**change),0)
  self.assertEqual(progress,old)
if __name__=='__main__':unittest.main()
