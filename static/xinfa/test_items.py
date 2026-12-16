from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from xinfa_items import book_rules,quote_learn_item

class BookTests(unittest.TestCase):
    def test_actual_book_condition_and_cost(self):
        rules=book_rules();self.assertEqual(rules[6304]['xinfa_id'],501)
        self.assertEqual(len(rules),42)
        self.assertEqual(rules[6333]['xinfa_id'],516)
        progress={};before=copy.deepcopy(progress)
        result=quote_learn_item({'level':130},progress,6304)
        self.assertEqual(progress,before)
        self.assertEqual(result['materials'],[{'template_id':6304,'count':1}])
        self.assertEqual(result['progress']['bag']['0']['id'],501)
        self.assertEqual(result['progress']['bag']['0']['level'],0)
        self.assertEqual(result['progress']['bag']['0']['primary'],[0]*8)
        self.assertEqual(int.from_bytes(result['response'][-4:],'big'),1)
        self.assertTrue(result['effect_ids'])
    def test_duplicate_underlevel_unknown_and_full_reject_without_change(self):
        state=quote_learn_item({'level':130},{},6304)['progress']
        for level,progress,tid in [(72,{},6304),(130,state,6304),(130,{},150261),(130,{'bag':{str(i):{'id':i+10000} for i in range(100)}},6304)]:
            old=copy.deepcopy(progress)
            with self.assertRaises(ValueError):quote_learn_item({'level':level},progress,tid)
            self.assertEqual(progress,old)

if __name__=='__main__':unittest.main()
