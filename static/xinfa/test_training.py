"""Training-slot changes grant no unexplained XP, currency, or attributes."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_xinfa

class TrainingTests(unittest.TestCase):
    def test_select_take_and_restore(self):
        state={'bag':{'2':{'id':501,'level':0,'exp':0,'cycle':0}}}
        before=copy.deepcopy(state);role={'level':130}
        result=native_xinfa.quote(role,state,{'mid':0x45a3,'position':2},0)
        self.assertEqual(state,before)
        self.assertEqual(result['progress']['training_position'],2)
        self.assertEqual(result['progress']['bag'],state['bag'])
        self.assertEqual(result['costs'],{})
        self.assertEqual(len(native_xinfa.initial(123,result['progress'])),2)
        taken=native_xinfa.quote(role,result['progress'],{'mid':0x45a3,'position':65535},0)
        self.assertNotIn('training_position',taken['progress'])
        self.assertEqual(len(native_xinfa.initial(123,taken['progress'])),1)
    def test_invalid_or_capped(self):
        for state,pos in [({'bag':{}},2),({'bag':{'2':{'id':501,'level':30,'exp':0,'cycle':0}}},2)]:
            with self.assertRaises(ValueError):native_xinfa.quote({'level':130},state,{'mid':0x45a3,'position':pos},0)

if __name__=='__main__':unittest.main()
