"""原200/204类别数据与旧误读隔离，仍走现有原谓词解释器。"""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from literal_skill_books import material,buff_material
from native_shenbing_advanced import entry_categories
from native_common_skills import _event_predicate
from native_entry_skills import EntrySkills
from career_profiles import load_profiles


class YouyuCategoryTests(unittest.TestCase):
    def test_two_actual_exit_rows_use_native49_and_keep_fixed_slots_unchanged(self):
        for skill in(20201200,20201204):
            row=copy.deepcopy(material()['rows'][skill]);before=copy.deepcopy(row)
            self.assertEqual(entry_categories(row,fixed=True),(0,0,0,0))
            self.assertEqual(entry_categories(row),(0,49));self.assertEqual(row,before)

    def test_old_wrong_append_value_does_not_override_verified_native_vector(self):
        for skill in(20201200,20201204):
            row=dict(material()['rows'][skill],additional_categories=[4,69,777])
            self.assertEqual(entry_categories(row),(0,49))
        for skill in(20201198,20201199):self.assertEqual(entry_categories(material()['rows'][skill]),(0,))

    def test_original_leave_destruct_and_block_predicates_consume_native_category(self):
        entry=EntrySkills(1<<48|70100,load_profiles(130)[5],clock=lambda:100.)
        state=entry.fresh_state((entry.actor,10004,'a'*32,0));context=dict(scope=(entry.actor,10004,'a'*32,0),target=entry.actor)
        for bid in(401274,401276):
            destruct,block=buff_material()[bid]['functions']['SkillOutFunc']['frames']
            self.assertTrue(_event_predicate(entry,destruct['conditions'],material()['rows'][20201200],state,context))
            self.assertFalse(_event_predicate(entry,block['conditions'],material()['rows'][20201200],state,context))

    def test_conflicting_fixed_metadata_is_exposed(self):
        row=copy.deepcopy(material()['rows'][20201200]);row['words'][11]=9
        with self.assertRaisesRegex(ValueError,'fixed categories changed'):entry_categories(row)


if __name__=='__main__':unittest.main()
