import unittest
from static.skill_semantics import audit_native_debuff_semantics as source


class OriginalDebuffSemanticsTests(unittest.TestCase):
    def test_original_metadata_and_actual_consumers_match_saved_bytes(self):
        p=source.audit()
        self.assertEqual(len(p['guard_bytes']),22)
        self.assertFalse(p['producer_recovered'])
        self.assertFalse(p['cleansing_implemented'])

    def test_native_bDebuff_flag_does_not_imply_removable_or_permission(self):
        for sid in(1004,1071,11014):
            f=source.captured_flag_facts(sid)
            self.assertTrue(f['native_bDebuff_class'])
            self.assertTrue(f['manual_remove_blocked_by_negative_flag'])
            self.assertEqual(f['bRemovable'],0)
            self.assertIsNone(f['generic_server_dispel_permission'])
            self.assertFalse(f['live_record_owned'])

    def test_source_version_is_bound_and_foreign_raw_never_classifies(self):
        f=source.captured_flag_facts(1004)
        with self.assertRaises(ValueError):source.captured_flag_facts(1004,raw_sha256='0'*64)
        with self.assertRaises(ValueError):source.captured_flag_facts(1004,raw_hex='00'*192)
        good=source._source()['definitions']['1004']
        self.assertEqual(source.captured_flag_facts(1004,raw_hex=good['raw_hex'],raw_sha256=f['definition_sha256']),f)

    def test_uncaptured_and_malformed_ids_remain_unknown_or_rejected(self):
        self.assertIsNone(source.captured_flag_facts(2147483646))
        for sid in(True,'1004',0,-1,2**31):
            with self.assertRaises(ValueError):source.captured_flag_facts(sid)

    def test_all215_original_classifications_preserve_permission_unknown(self):
        rows=[source.captured_flag_facts(int(k))for k in source._source()['definitions']]
        self.assertEqual(sum(f['native_bDebuff_class']for f in rows),41)
        self.assertEqual(sum(bool(f['bRemovable'])for f in rows),20)
        self.assertFalse(any(f['native_bDebuff_class']and f['bRemovable']for f in rows))
        self.assertTrue(all(f['generic_server_dispel_permission']is None for f in rows))

    def test_protection_and_environment_counterexamples_forbid_blanket_cleanse(self):
        p=source.audit()
        self.assertEqual(set(p['counterexamples']),{'160030','1012','20003032','140003','11030'})
        for sid in p['counterexamples']:
            f=source.captured_flag_facts(int(sid))
            self.assertTrue(f['native_bDebuff_class'])
            self.assertIsNone(f['gameplay_negative_effects_complete'])
            self.assertIsNone(f['generic_server_dispel_permission'])


if __name__=='__main__':unittest.main()
