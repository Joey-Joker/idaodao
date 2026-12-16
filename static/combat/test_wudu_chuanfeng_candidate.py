from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_world as fixture
from static.combat import wudu_chuanfeng_candidate as a

class ChuanfengTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.WorldEntryTests.setUpClass()
    def setUp(self):
        self.f=fixture.WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.e=self.f.skills.entry_skills
        self.state=self.e.fresh_state(('test',))
        self.e.add_buff(self.state,self.e.actor,a.MARKER,3000,[])
    def plan(self,sid):return dict(spell=sid,stages=[dict(skill=sid,override=None,strike_type=0)],costs={},packets=[])
    def test_all_eight_original_ids_map_to_exact_four_default_behaviors(self):
        self.assertEqual(a.original_mapping(),a.BEHAVIORS)
        for sid,behavior in a.BEHAVIORS.items():
            plan=self.plan(sid);old=copy.deepcopy(plan);state=copy.deepcopy(self.state)
            got=a.prepare_fast_roll(self.e,plan,self.state)
            self.assertEqual(got['stages'][0]['override'],behavior)
            self.assertEqual(got['stages'][0]['strike_type'],0)
            self.assertEqual(plan,old);self.assertEqual(self.state,state)
    def test_no_marker_expired_unlearned_and_other_career_do_not_override(self):
        plan=self.plan(1107005)
        self.assertEqual(a.prepare_fast_roll(self.e,plan,{}),plan)
        self.f.f.clock.now+=3
        self.assertEqual(a.prepare_fast_roll(self.e,plan,self.state),plan)
        self.f.f.clock.now-=3
        self.e.profile['skills']=[s for s in self.e.profile['skills']if s!=a.PASSIVE]
        self.assertEqual(a.prepare_fast_roll(self.e,plan,self.state),plan)
        self.e.profile['id']=1
        self.assertEqual(a.prepare_fast_roll(self.e,plan,self.state),plan)
    def test_original_cost_then_clear_consumes_one_marker_before_behavior_projection(self):
        sid=1107005;ctx=dict(scope=('test',),powers={1:(70,1000)},native_status={'water':{'known':True,'value':False}},battle=False)
        row=self.e.row(sid);before=copy.deepcopy(self.state);self.e.check(row,self.state,ctx)
        _,costs=self.e.operations(row,'CostExtraFunc',self.state,ctx,[])
        self.assertNotIn(1,costs)
        self.e.operations(row,'LogicFunc',self.state,ctx,[])
        self.assertNotIn(str(a.MARKER),self.state['buffs'].get(str(self.e.actor),{}))
        self.assertEqual(a.prepare_fast_roll(self.e,self.plan(sid),before)['stages'][0]['override'],171191)
        ctx['powers'][1]=(71,1000)
        _,costs=self.e.operations(row,'CostExtraFunc',self.state,ctx,[])
        self.assertEqual(costs[1],(1,1000))
    def test_unknown_original_mapping_fails_and_other_skill_unchanged(self):
        self.assertEqual(a.prepare_fast_roll(self.e,self.plan(17102001),self.state),self.plan(17102001))
        with patch.object(a,'definition',return_value=None):
            with self.assertRaisesRegex(ValueError,'not captured'):a.prepare_fast_roll(self.e,self.plan(1107005),self.state)

if __name__=='__main__':unittest.main()
