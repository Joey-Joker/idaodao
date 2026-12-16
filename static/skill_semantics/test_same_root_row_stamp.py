"""同根阶段封印只重建一次当前行；所有后续来源校验保持。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from static.skill_semantics import test_career_driver_parent as fixture
import native_career_sequence as sequence


def independent_stamp(e,root,sid,stage=None):
    raw=e.row(sid);value=dict(original_root=e.row(root),original_leaf=raw)
    if raw.get('selection')is None:value['captured_selection']=e.rows.get(sid,{}).get('selection')
    fallback=(stage or{}).get('row',{}).get('_local_career_damage_source')
    if root==19030510 and e.profile['id']==8 and(stage or{}).get('row',{}).get('_tianya_spin'):
        value['fallback']=[e.row(s)for s in(19130001,19130201,19120001)]
    elif fallback:value['fallback']=[e.row(fallback['root']),e.row(fallback['skill'])]
    return sequence._sha(value)


class SameRootRowStampTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass();cls.profile=fixture.DriverParentTests.profile;cls.profiles=load_profiles(130)

    def ready(self):return fixture.DriverParentTests.ready(self)

    def test_same_id_hash_matches_independent_rows_for_fourteen_careers(self):
        for career,profile in sorted(self.profiles.items()):
            with self.subTest(career=career):
                p=copy.deepcopy(profile);p['_description_semantics_enabled']=True;e=EntrySkills(99,p)
                sid=next(s for s in sorted(e.entries)if s in p['skills']and s in e.rows)
                before=copy.deepcopy((e.rows,e.profile));expected=independent_stamp(e,sid,sid)
                with patch.object(e,'row',wraps=e.row)as read:
                    self.assertEqual(sequence._row_stamp(e,sid,sid),expected);self.assertEqual(read.call_count,1)
                self.assertEqual((e.rows,e.profile),before)

    def test_different_root_and_leaf_remain_separately_rebuilt(self):
        f,r,e=self.ready();expected=independent_stamp(e,18103001,18103101)
        with patch.object(e,'row',wraps=e.row)as read:
            self.assertEqual(sequence._row_stamp(e,18103001,18103101),expected)
            self.assertEqual([c.args for c in read.call_args_list],[(18103101,),(18103001,)])

    def test_in_place_profile_and_original_row_changes_are_observed_each_call(self):
        f,r,e=self.ready();sid=18105001;before=sequence._row_stamp(e,sid,sid)
        current=next(row for row in e.profile['resources']['rows']if row['id']==sid)
        current['costMP']+=7;after=sequence._row_stamp(e,sid,sid)
        self.assertNotEqual(before,after);self.assertEqual(after,independent_stamp(e,sid,sid))
        e.rows=copy.deepcopy(e.rows);e.rows[sid]['subSkills']['values'].append(18103101)
        latest=sequence._row_stamp(e,sid,sid)
        self.assertNotEqual(latest,after);self.assertEqual(latest,independent_stamp(e,sid,sid))

    def test_captured_selection_and_fallback_hashes_keep_original_structure(self):
        p=copy.deepcopy(self.profiles[1]);p['_description_semantics_enabled']=True;e=EntrySkills(99,p)
        next(row for row in p['resources']['rows']if row['id']==16108001)['selection']=None
        self.assertEqual(sequence._row_stamp(e,16108001,16108001),independent_stamp(e,16108001,16108001))
        f,r,e=self.ready();stage=dict(row=dict(_local_career_damage_source=dict(root=18103001,skill=18103101)))
        self.assertEqual(sequence._row_stamp(e,18105001,18105001,stage),independent_stamp(e,18105001,18105001,stage))

    def test_single_stamp_reuses_normalized_rows_shared_with_fallback(self):
        f,r,e=self.ready();root,sid=18103001,18103101
        for fallback in ((root,sid),(sid,sid)):
            with self.subTest(fallback=fallback):
                stage=dict(row=dict(_local_career_damage_source=dict(root=fallback[0],skill=fallback[1])))
                expected=independent_stamp(e,root,sid,stage);row=e.row;canonical=sequence._canonical
                rebuilt=[];normalized=[]
                def read(value):
                    result=row(value);rebuilt.append((value,result));return result
                def normalize(value):
                    normalized.append(value);return canonical(value)
                with patch.object(e,'row',side_effect=read),patch.object(sequence,'_canonical',side_effect=normalize):
                    self.assertEqual(sequence._row_stamp(e,root,sid,stage),expected)
                self.assertEqual([value for value,result in rebuilt],[sid,root])
                self.assertEqual([sum(value is result for value in normalized)for key,result in rebuilt],[1,1])

    def test_source_change_after_issue_still_rejects_at_actual_phase_resolution(self):
        f,r,e=self.ready();f.route(18105001,333);packets=f.skills.poll_replies()
        phase=next(e.authorize(raw)for raw in packets if e.authorize(raw)and e.authorize(raw)['kind']=='default')
        context=dict(scope=e.scope);sequence.resolve_phase_row(e,phase,context)
        current=next(row for row in e.profile['resources']['rows']if row['id']==18105001);current['costMP']+=7
        with self.assertRaisesRegex(ValueError,'Actual original career row changed'):sequence.resolve_phase_row(e,phase,context)
        current['costMP']-=7;sequence.resolve_phase_row(e,phase,context)
        e.rows=copy.deepcopy(e.rows);e.rows[18105001]['subSkills']['values'].append(18103101)
        with self.assertRaisesRegex(ValueError,'Actual original career row changed'):sequence.resolve_phase_row(e,phase,context)


if __name__=='__main__':unittest.main()
