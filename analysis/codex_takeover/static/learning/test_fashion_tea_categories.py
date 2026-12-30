"""恢复的原+10类别参与真实姿态回调，固定槽保持独立。"""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_tea_lifecycle as fixture
from literal_skill_books import material,buff_material
from native_common_skills import _event_predicate
from native_shared_buff_resources import definition
from native_shenbing_advanced import entry_categories


class TeaCategoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.TeaLifecycleTests.setUpClass()

    def setUp(self):
        self.case=fixture.TeaLifecycleTests();self.case.setUp();self.addCleanup(self.case.doCleanups)

    def test_recovered_tea_vectors_override_old_wrong_append_without_changing_fixed_slots(self):
        for sid,extra in((20201813,(59,49)),(20201814,(59,9)),(20201815,(59,9)),(20201826,(49,59,175))):
            row=self.case.e.row(sid)
            self.assertEqual(entry_categories(row,fixed=True),(0,0,0,0))
            self.assertEqual(entry_categories(row),(0,)+extra)
            row['additional_categories']=[999]
            self.assertEqual(entry_categories(row),(0,)+extra)

    def test_original_id_and_fixed_slot_predicates_work_without_unrelated_category_payload(self):
        e=self.case.e;state=self.case.state;context=dict(scope=self.case.scope)
        tea=buff_material()[402240]['functions']['SkillOutFunc']['frames'][0]['conditions']
        self.assertFalse(_event_predicate(e,tea,material()['rows'][20201814],state,context))
        self.assertTrue(_event_predicate(e,tea,material()['rows'][20201826],state,context))
        meditation=definition(1102)['functions']['SkillOutFunc']['frames'][0]['conditions']
        self.assertTrue(_event_predicate(e,meditation,material()['rows'][20201813],state,context))

    def test_original_yishang_broad_predicate_uses_restored_tea_fact(self):
        conditions=buff_material()[400966]['functions']['SkillOutFunc']['frames'][0]['conditions']
        self.assertTrue(_event_predicate(self.case.e,conditions,material()['rows'][20201813],self.case.state,dict(scope=self.case.scope)))

    def test_original_yishang_retirement_callback_removes_exact_old_pose_in_draft(self):
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_remove
        e=self.case.e;before=self.case.state
        e.add_buff(before,e.actor,400966,0,[],lifetime='cosmetic-scene',literal_book=True)
        old=before['buffs'][str(e.actor)]['400966'];old['literal_book_source']=20200841
        old['literal_book_anchor']=20200841
        draft=copy.deepcopy(before);packets=[]
        outgoing(e,material()['rows'][20201813],draft,dict(scope=self.case.scope),packets,before)
        self.assertNotIn('400966',draft['buffs'][str(e.actor)])
        self.assertIn('400966',before['buffs'][str(e.actor)])
        self.assertEqual(packets,[build_buff_remove(e.actor,400966,old['serial'])])

    def test_all_767_verified_runtime_rows_receive_their_source_vector(self):
        from fashion_source_categories import material as categories
        rows=material()['rows'];source=categories();self.assertEqual(len(source),767)
        for sid,record in source.items():
            row=rows[int(sid)]
            self.assertEqual(entry_categories(row),tuple(dict.fromkeys(record['fixed']+record['additional'])))


if __name__=='__main__':unittest.main()
