"""Actual composed growth and Entry planner through next-batch source hunks."""
from pathlib import Path
import copy,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
ACTOR=0x1000000001234

class StagedEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.shenbing.stage_next_runtime import load_for_tests
        load_for_tests(['native_purchase_store.py','native_growth_profile.py','native_common_skills.py','native_entry_skills.py'])
        from career_profiles import load_profiles
        cls.base=load_profiles(155)[0]
    def case(self,level=32):
        from native_purchase_store import PurchaseStore
        from native_growth_profile import compose_profile
        from native_entry_skills import EntrySkills
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        store=PurchaseStore(Path(tmp.name)/'test.json',ACTOR,{},initial_powers={0:(100,100),1:(100,100)},
            initial_wallets=dict(points=0,bound_points=0,score=0))
        store.state.shenbing['rows'][10]=dict(level=level,zhiliao={},zhuhun=int(level>16))
        p=compose_profile(self.base,store.state);e=EntrySkills(ACTOR,p,clock=lambda:100)
        context=dict(scope=(ACTOR,10001,'a'*32,0),powers={0:(100,100),1:(1000,1000),4:(1000,1000)},
            target=(2<<48)|1,target_is_player=False,target_is_boss=False,distance=100,position=(0,0,0,0),
            equipment=dict(kinds=('SecretWeapon',),categories={}),battle=True)
        return store,p,e,context
    def test_actual_growth_preserves_other_union_and_common_root_permission(self):
        store,p,e,ctx=self.case()
        self.assertIn(251021110,p['deco_ids']);self.assertIn(251021124,p['deco_ids'])
        self.assertTrue(e.handles(2101001));self.assertNotIn(2101313,p['skills'])
        plan=e.plan(2101001,1,0,ctx)
        self.assertEqual(plan['stages'][0]['override'],2101201)
        self.assertEqual(plan['stages'][0]['delay'],800)
        self.assertEqual(store.state.shenbing['rows'][10]['level'],32)
    def test_actual_rank32_mounted_plan_uses_audited_last_behavior(self):
        store,p,e,ctx=self.case();e.scope=ctx['scope'];e.state=e.fresh_state(ctx['scope'])
        e.state['buffs'][str(ACTOR)]={'fixture-owned-mount':dict(id=999,until=200,source=ACTOR,layers=1,
            definition_captured=True,categories_complete=True,categories=[48],serial=1,native=False,group=999)}
        plan=e.plan(2101001,1,0,ctx)
        self.assertEqual(plan['stages'][0]['override'],2101313)
    def test_broad_category_sees_added_vector_fixed_slots_do_not_change(self):
        from native_common_skills import _event_predicate
        store,p,e,ctx=self.case();row=e.row(2101001);state=e.fresh_state(ctx['scope'])
        cell=lambda kind,value:dict(operation_name='IsEventSkillAttrib',arguments=[dict(value=kind),dict(value=str(value))])
        self.assertTrue(_event_predicate(e,[cell('Category',22)],row,state,ctx))
        for i,value in enumerate(row['words'][11:15],1):
            self.assertTrue(_event_predicate(e,[cell('Category'+str(i),value)],row,state,ctx))
        self.assertEqual(row['words'][11:15],e.rows[2101001]['words'][11:15])

if __name__=='__main__':unittest.main()
