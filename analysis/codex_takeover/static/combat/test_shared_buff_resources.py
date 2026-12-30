import copy,hashlib,json,struct,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_shared_buff_resources as b
import native_career_enhancements as e
from static.combat.build_shared_buff_resources import build

class SharedBuffTests(unittest.TestCase):
    def test_exact_sources_and_reproducible215_actual_definitions(self):
        self.assertTrue(b.source_check());d=b.resources();self.assertEqual(215,len(d['definitions']));self.assertEqual(23697,len(d['membership_index']))
        self.assertEqual(d,build())
        for row in d['definitions'].values():
            raw=bytes.fromhex(row['raw_hex']);self.assertEqual(0xC0,len(raw));self.assertEqual(hashlib.sha256(raw).hexdigest(),row['raw_sha256'])
            self.assertEqual(struct.unpack_from('<i',raw,0x70)[0],row['group']);self.assertEqual(list(struct.unpack_from('<4i',raw,0x7C)),row['categories'])
            self.assertEqual(9,len(row['functions']))
    def test_real_marker_actual_group_and_category_not_invented(self):
        for sid in(131212,121111,150123,150155):
            self.assertEqual([sid],b.members(sid));self.assertEqual(sid,b.definition(sid)['group']);self.assertEqual([0]*4,b.definition(sid)['categories'])
        self.assertEqual([0]*4,b.definition(121180)['categories'])
        self.assertEqual(0,b.definition(150123)['level'])
    def test_unknown_definition_is_not_native_null_or_group_equals_id(self):
        self.assertIsNone(b.definition(2147483647));self.assertEqual([],b.members(2147483647))
        self.assertFalse(b.material(2147483647)['native_id_present']);self.assertFalse(b.material(2147483647)['definition_captured'])
        source=b.resources();candidate=next(r for r in source['membership_index']if str(r['id'])not in source['definitions'])
        m=b.material(candidate['id']);self.assertTrue(m['native_id_present']);self.assertIsNone(m['definition']);self.assertEqual(candidate['group'],m['actual_group'])
    def test_material_preserves_original_qs_and_no_five_second_default(self):
        for sid in(1102,3000,11017,19014,18089,131212):
            d=b.material(sid);self.assertTrue(d['definition_captured']);self.assertIsNone(d['lifetime_seconds']);self.assertFalse(d['lifetime_unit_proved'])
            self.assertIsNone(d['duration']['default_whole_time']);self.assertFalse(d['duration']['default_whole_time_proved'])
        original=b.definition(131212);d=b.definition(131212);d['functions'].clear();self.assertEqual(original,b.definition(131212))
        self.assertTrue(b.definition(131212)['functions']['PersistFunc']['null'])
        self.assertFalse(b.definition(131212)['functions']['SkillOutFunc']['null'])
    def test_enhancement_adapter_prefers_new_actual_definition(self):
        row=e.buff_material(121180);self.assertEqual(b.definition(121180),row['definition']);self.assertEqual([0]*4,row['definition']['categories'])
        self.assertEqual('shared_complete_original_capture',row['definition_source_kind']);self.assertIsNone(row['lifetime_seconds'])

if __name__=='__main__':unittest.main()
