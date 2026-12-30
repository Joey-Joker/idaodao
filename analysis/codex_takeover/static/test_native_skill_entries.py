"""Original group/rank metadata for canonical187 learning entries."""
from pathlib import Path
import copy,importlib.util,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_skill_entries import entry_from_resource,entries_for_skills
from skill_protocol import SkillEntry,build_learn_all,decode_learn_all
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('effect_identity_builder',ROOT/'shenbing/build_effects.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


def row(sid=12,group=10,rank=2):
    raw=bytearray(0x1a8);struct.pack_into('<I',raw,0,sid);struct.pack_into('<I',raw,8,group);struct.pack_into('<I',raw,0x28,rank)
    return dict(id=sid,group_at8=group,byte_at28=rank,raw=raw.hex())


class SkillEntryTests(unittest.TestCase):
    def test_raw_and_canonical_identity_preserve_nontrivial_group_rank(self):
        self.assertEqual(entry_from_resource(row()),SkillEntry(10,2,12))
        self.assertEqual(entry_from_resource(dict(skill_id=12,group_id=10,rank=2)),SkillEntry(10,2,12))
        packet=build_learn_all(0x1000000001234,entries_for_skills([12],effect_skills={'12':dict(skill_id=12,group_id=10,rank=2)}))
        self.assertEqual(decode_learn_all(packet),(0x1000000001234,[SkillEntry(10,2,12)]))

    def test_missing_conflicting_boolean_and_foreign_metadata_never_fallback_to_rank1(self):
        invalid=[dict(id=12),dict(skill_id=12,group_id=12,rank=True),dict(row(),group_at8=11),
                 dict(row(),byte_at28=3),dict(row(),raw='00'),dict(row(),error='partial read')]
        for bad in invalid:
            with self.subTest(row=bad),self.assertRaises(ValueError):entry_from_resource(bad)
        with self.assertRaises(ValueError):entries_for_skills([12],effect_skills={'12':dict(skill_id=13,group_id=10,rank=2)})
        with self.assertRaises(ValueError):entries_for_skills([12])

    def test_merge_picks_highest_requested_rank_and_detects_ambiguous_rank(self):
        metadata={str(s):dict(skill_id=s,group_id=g,rank=r) for s,g,r in [(11,10,1),(12,10,2),(21,20,1)]}
        self.assertEqual(entries_for_skills([21,11,12,11],effect_skills=metadata),[SkillEntry(10,2,12),SkillEntry(20,1,21)])
        metadata['13']=dict(skill_id=13,group_id=10,rank=2)
        with self.assertRaises(ValueError):entries_for_skills([12,13],effect_skills=metadata)
        with self.assertRaises(ValueError):entries_for_skills([12],effect_skills=metadata,career_resources={'rows':[row(rank=3)]})

    def test_normalizer_preserves_identity_even_when_noadd_remains_unsupported(self):
        source=row(sid=122501884,group=122501869,rank=16)
        source['functions']={'Add':{'pointer':'0x0'}}
        normalized=builder.normalize_row(source)
        self.assertEqual((normalized['group_id'],normalized['rank']),(122501869,16))
        self.assertEqual(normalized['unsupported'],['No Add expression; other skill behavior requires separate audit'])

    def test_actual_god_catalog_all3013_metadata_and_noadd_guard_preserved(self):
        catalog=json.loads((ROOT/'shenbing/catalog_effects.json').read_text(encoding='utf-8'))
        self.assertEqual(len(catalog['skills']),3013);self.assertEqual(len(catalog['unsupported_skill_ids']),37)
        for sid,row in catalog['skills'].items():
            entry=entry_from_resource(row);self.assertEqual(entry.skill_id,int(sid));self.assertTrue(1<=entry.level<=32)
        self.assertEqual(entries_for_skills([122501710,77010102,202664011],effect_skills=catalog['skills']),
            [SkillEntry(77010101,2,77010102),SkillEntry(122501709,2,122501710),SkillEntry(202663011,5,202664011)])
        self.assertTrue(catalog['skills']['202664011']['unsupported'])

    def test_actual_career_metadata_crosschecks_raw_word_and_byte_for_all14_careers(self):
        careers=json.loads((ROOT/'careers/career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']
        count=0
        for career in careers.values():
            for source in career['resources']['rows']:
                entry=entry_from_resource(source);self.assertEqual(entry.group_id,source['words'][2])
                self.assertEqual(entry.level,source['words'][10]);self.assertEqual(entry.level,source['byte_at28']);count+=1
            actual=entries_for_skills(career['skills'],career_resources=career['resources'])
            self.assertEqual(len(actual),len({entry.group_id for entry in actual}))
        self.assertEqual(count,8246)


if __name__=='__main__':unittest.main()
