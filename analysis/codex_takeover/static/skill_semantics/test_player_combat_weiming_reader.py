"""完整资料资源缓存的等价性与每次原条件读取隔离。"""
import copy,unittest
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_entry_skills import EntrySkills
from native_player_combat_weiming import reader,_reader
from native_player_combat_skills import WEIMING,LEAVES


class WeimingReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile=enhance_profile(dict(copy.deepcopy(load_profiles(130)[0]),_description_semantics_enabled=True))

    def test_effective_rows_equal_uncached_and_full_profile_changes_rebuild(self):
        profile=copy.deepcopy(self.profile);_reader.cache_clear()
        cold=EntrySkills(101,profile,lambda:10);a=reader(profile,101,lambda:10)
        for leaf in LEAVES[WEIMING]:self.assertEqual(a.stage_row(WEIMING,leaf),cold.stage_row(WEIMING,leaf))
        b=reader(profile,202,lambda:20)
        self.assertEqual(_reader.cache_info().misses,1);self.assertIsNot(a,b)
        profile['fight'][7]+=1;c=reader(profile,303,lambda:30)
        self.assertEqual(_reader.cache_info().misses,2);self.assertNotEqual(c.profile['fight'][7],a.profile['fight'][7])
        self.assertEqual((a.actor,a.clock(),b.actor,b.clock()),(101,10,202,20))

    def test_original_target_condition_uses_each_current_state_and_clock(self):
        a=reader(self.profile,101,lambda:10);b=reader(self.profile,202,lambda:20)
        row=a.stage_row(WEIMING,18103201);state=a.fresh_state((101,1,'a'*32,0));packets=[]
        a.add_buff(state,303,161140,5000,packets,source=303)
        with self.assertRaisesRegex(ValueError,'NeedsStatusFunc'):
            a.check(row,state,dict(target=303))
        b.check(row,state,dict(target=303))
        state['buffs']['303'].clear();a.check(row,state,dict(target=303))
        self.assertNotEqual(a.serial,b.serial)


if __name__=='__main__':unittest.main()
