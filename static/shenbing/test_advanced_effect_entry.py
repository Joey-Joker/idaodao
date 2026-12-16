from pathlib import Path
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_advanced import (decorate_entry_row,entry_behavior_override,
    entry_categories,capability_report,AdvancedRejected)
from native_entry_skills import EntrySkills,args,duration

ROOT=Path(__file__).resolve().parents[2]
def original():
    data=json.loads((ROOT/'static/learning/common_conditions.json').read_bytes())
    return next(r for r in data['rows']if r['id']==2101001)

def choices(row,ids,*,driver=False,mounted=False):
    e=EntrySkills.__new__(EntrySkills);e.actor=0x1000000000001;e.clock=lambda:100
    e.profile=dict(id=0,deco_ids=ids)
    active={}
    # Controlled source-qualified ledger fixtures for the shared evaluator;
    # these are not production Buff definitions or native spawn instructions.
    qualified=dict(until=200,source=e.actor,layers=1,definition_captured=True,categories_complete=True)
    if driver:active['1199100']=dict(qualified,id=1199100,categories=[])
    if mounted:active['test-owned-mount']=dict(qualified,id=999,categories=[48])
    state=dict(buffs={str(e.actor):active})
    matches=[]
    for frame in row['functions']['PreCastFunc']['frames']:
        if e.condition(frame['conditions'],state,{}):
            matches.extend(int(args(op)[0])for op in frame['operations']if op['operation_name']=='ChangeSkillBehavior')
    return matches

class EntryDecoratorTests(unittest.TestCase):
    def test_first_three_chapter_behavior_uses_existing_original_predicates(self):
        source=original();before=copy.deepcopy(source)
        first=decorate_entry_row(source,[251021111])
        self.assertEqual(choices(first,[251021111]),[2101101])
        self.assertEqual(choices(first,[251021111],driver=True),[])
        ids=[251021111,251021120,251021121]
        fourth=decorate_entry_row(source,ids)
        self.assertEqual(choices(fourth,ids),[2101201])
        self.assertEqual(choices(fourth,ids,driver=True),[2101301])
        self.assertEqual(source,before)
        self.assertEqual(fourth['raw_hex'],source['raw_hex'])

    def test_original_two_hundred_ms_cast_reduction_reaches_entry_duration(self):
        source=original();derived=decorate_entry_row(source,[251021120])
        a=struct.unpack('<f',struct.pack('<I',source['words'][23]))[0]
        b=struct.unpack('<f',struct.pack('<I',derived['words'][23]))[0]
        self.assertEqual(b,max(0,a-200))
        # The existing Entry duration adapter consumes this same word.
        self.assertLessEqual(duration(derived)[1],duration(source)[1])

    def test_mounted_rank32_uses_last_original_appended_behavior_without_weakening_guard(self):
        ids=[251021111,251021120,251021121,251021123,251021124]
        row=decorate_entry_row(original(),ids)
        self.assertEqual(entry_behavior_override(row,choices(row,ids)),2101201)
        self.assertEqual(entry_behavior_override(row,choices(row,ids,mounted=True)),2101313)
        self.assertEqual(entry_behavior_override(row,choices(row,ids,mounted=True,driver=True)),2101314)
        with self.assertRaisesRegex(AdvancedRejected,'mutually active'):
            entry_behavior_override(original(),[2101201,2101313])
        with self.assertRaisesRegex(AdvancedRejected,'unreviewed'):
            entry_behavior_override(row,[1,2])

    def test_appended_categories_never_overwrite_original_four_slots(self):
        source=original();row=decorate_entry_row(source,[251021124])
        self.assertEqual(entry_categories(row,fixed=True),tuple(source['words'][11:15]))
        self.assertEqual(row['additional_categories'],[22,25])
        self.assertTrue({22,25}<=set(entry_categories(row)))

    def test_scalar_flat_uses_original_integer_truncation_and_no_double_decoration(self):
        row=original();row['group_at8']=2500600;row['words'][25]=7
        row['words'][26]=struct.unpack('<I',struct.pack('<f',.4))[0]
        row['words'][27]=row['words'][26]
        derived=decorate_entry_row(row,[251021137])
        self.assertEqual(derived['words'][25],7) # 7*1.1f -> trunc7
        self.assertAlmostEqual(struct.unpack('<f',struct.pack('<I',derived['words'][26]))[0],.44,places=6)
        with self.assertRaisesRegex(AdvancedRejected,'fresh_entry'):
            decorate_entry_row(derived,[251021137])

    def test_missing_server_penetration_is_never_accepted_as_original_zero(self):
        report=capability_report([251021110,251021120,251021141])
        self.assertFalse(report[251021110]['supported'])
        self.assertTrue(report[251021120]['supported'])
        self.assertFalse(report[251021141]['supported'])
        self.assertTrue(capability_report([251021141],allow_original_empty=True)[251021141]['supported'])
        with self.assertRaisesRegex(AdvancedRejected,'unimplemented'):
            decorate_entry_row(original(),[251021110])

if __name__=='__main__':unittest.main()
