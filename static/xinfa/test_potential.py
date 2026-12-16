"""Real Peiyang cost table and fixed original per-rank attributes."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_xinfa
import xinfa_catalog as c
from xinfa_potential import primary_per_rank,primary_attributes

class PotentialTests(unittest.TestCase):
    def state(self):
        return {'bag':{'2':{'id':501,'level':10,'exp':0,'cycle':0,'peiyang_value':100,
                           'primary':[9999]*8}},'pages':{'0':{'0':2}}}
    def test_original_fixed_primary_and_two_rank_costs(self):
        state=self.state();before=copy.deepcopy(state);role={'level':130}
        self.assertEqual(primary_per_rank(state['bag']['2']),[3,2,3,3,6,0,0,0])
        plan=native_xinfa.quote(role,state,{'mid':0x45a5,'position':2,'attribute':0},0)
        row=plan['progress']['bag']['2'];self.assertEqual(state,before)
        self.assertEqual(row['peiyang_value'],80)
        self.assertEqual(primary_attributes(row),[3,0,0,0,0,0,0,0])
        plan2=native_xinfa.quote(role,plan['progress'],{'mid':0x45a5,'position':2,'attribute':0},0)
        self.assertEqual(plan2['progress']['bag']['2']['peiyang_value'],20)
        self.assertEqual(c.effect_ids(plan2['progress'])['primary_by_slot']['0'],[6,0,0,0,0,0,0,0])
        with self.assertRaises(ValueError):native_xinfa.quote(role,plan2['progress'],{'mid':0x45a5,'position':2,'attribute':0},0)
        self.assertEqual(plan2['progress']['bag']['2']['peiyang_value'],20)
    def test_caps_new_groups_and_unknown_reject(self):
        for changes,axis in [({'primary_levels':[10,0,0,0,0,0,0,0]},0),
                             ({'primary_exp':[1,0,0,0,0,0,0,0]},0),
                             ({'id':522},0),({'awake_level':1},0),({},7)]:
            state=self.state();state['bag']['2'].update(changes);before=copy.deepcopy(state)
            with self.assertRaises(ValueError):native_xinfa.quote({'level':130},state,{'mid':0x45a5,'position':2,'attribute':axis},0)
            self.assertEqual(state,before)

if __name__=='__main__':unittest.main()
