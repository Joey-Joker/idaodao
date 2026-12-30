"""原 AffixTable 条件恢复专项；只验证资源与证据，不执行制造 roll。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

from Crypto.Cipher import AES

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.mall import recover_tiger_affix_conditions_20261126 as original

HERE = ROOT/'static/mall/tiger_affix_resources_20261126'


class TigerAffixConditionEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.proof, cls.blobs = original.recover()
        cls.by_id = {row['iID']: row for row in cls.rows}
        cls.report = json.loads((ROOT/'static/mall/tiger_craft_affix_20261126.json').read_bytes())
        cls.retained = json.loads((HERE/'AffixTable_Retail.provenance.json').read_bytes())

    def test_current_sfc_matches_all_retained_raw_resources_and_full_decode(self):
        for name, data in self.blobs.items():
            self.assertEqual(data, (HERE/name).read_bytes(), name)
            self.assertEqual(hashlib.sha256(data).hexdigest(), self.retained['raw_resources'][name]['sha256'])
        self.assertEqual(self.rows, json.loads((HERE/'AffixTable_Retail.decoded.json').read_bytes()))
        self.assertEqual(self.proof['schema_hash'], 459516928)
        self.assertEqual(self.proof['iv_hex'], b'459516928AffixTa'.hex())
        self.assertTrue(self.proof['known_qnames_iv_equal'])
        self.assertFalse(self.proof['signature_verified'])
        plain = self.blobs['AffixTable_Retail.plain.bin']
        padding = 16-len(plain) % 16
        ciphertext = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'),
                             AES.MODE_CBC, iv=original.IV).encrypt(plain+bytes([padding])*padding)
        self.assertEqual(ciphertext, self.blobs['AffixTable_Retail.encoded.bin'][395:])

    def test_all_3971_rows_match_retained_scalar_bits_vectors_and_string_storage(self):
        counts = original.compare_snapshot(self.rows)
        self.assertEqual(counts, self.retained['snapshot_comparison'])
        self.assertEqual(counts, dict(rows=3971, scalar_bits_equal=83391, vector_lengths_equal=19855,
                                     vector_values_equal=11913, inline_strings_equal=11967,
                                     long_string_lengths_equal=3917, mismatch_count=0,
                                     long_string_content_compared=False))
        proof = {key: value for key, value in self.retained.items() if key != 'snapshot_comparison'}
        self.assertEqual(self.proof, proof)
        self.assertEqual(self.proof['object_flags'], 23070720)
        with self.assertRaises(ValueError):
            original.parse(self.blobs['AffixTable_Retail.plain.bin'][:-1])
        with self.assertRaises(ValueError):
            original.parse(self.blobs['AffixTable_Retail.plain.bin']+b'X')

    def test_condition_strings_are_originally_empty_without_dropping_names_or_descriptions(self):
        self.assertEqual(Counter(row['szCondition'] for row in self.rows), {'': 3971})
        self.assertEqual(Counter(row['szIcon2D'] for row in self.rows), {'': 3971})
        self.assertEqual(len({row['szName'] for row in self.rows}), 32)
        self.assertEqual(len({row['szDescription'] for row in self.rows}), 74)
        self.assertTrue(all(row['szName'] and row['szDescription'] for row in self.rows))
        self.assertEqual(self.by_id[1]['szName'], '淬力')
        # 保留原 CRLF 和结尾空格，不能把条件表恢复变成修剪后的展示文本。
        self.assertTrue(self.by_id[205]['szDescription'].endswith(chr(13)+chr(10)+'  '+chr(13)+chr(10)))

    def test_all_349_groups_preserve_candidate_conditions_without_filtering_or_roll(self):
        groups = self.report['affix_gen']['rows']
        linked = original.associate(self.rows, groups)
        self.assertEqual(linked, json.loads((HERE/'AffixGen_candidate_conditions.json').read_bytes()))
        self.assertEqual((linked['group_count'], linked['referenced_row_count']), (349, 2456))
        self.assertFalse(linked['filtering_applied'])
        self.assertFalse(linked['roll_implemented'])
        for group in linked['groups']:
            ids = group['iAffix1IDArray']+group['iAffix2IDArray']
            self.assertEqual(group['raw_field_values']['szCondition'], [''])
            for field in original.CONDITION_FIELDS:
                self.assertEqual(group['raw_field_values'][field],
                                 sorted({self.by_id[key][field] for key in ids}))

    def test_ordinary_7007_remains_unmapped_despite_complete_waist_conditions(self):
        linked = json.loads((HERE/'AffixGen_candidate_conditions.json').read_bytes())
        waist = [row for row in self.rows if row['enSkillType'] == 7 and not row['FybattleOnly']]
        self.assertEqual(len(waist), 247)
        self.assertEqual(linked['normal_waist_raw_ids'], [row['iID'] for row in waist])
        self.assertEqual(len(linked['normal_waist_referenced_ids']), 118)
        self.assertEqual(Counter(row['bNeedLearn'] for row in waist), {True: 168, False: 79})
        self.assertEqual(Counter(row['bRevise'] for row in waist), {False: 237, True: 10})
        self.assertTrue(all(row['szCondition'] == '' for row in waist))
        self.assertFalse(linked['ordinary_recipe_7007_group_verified'])
        self.assertFalse(linked['pet_500_consumer_verified'])
        followup = self.report['condition_recovery_followup']
        self.assertFalse(followup['ordinary_7007']['final_candidate_set_verified'])
        self.assertFalse(followup['tiger_500']['bonus_formula_verified'])
        self.assertFalse(self.report['production_connected'])

    def test_retained_native_float_marker_matches_original_bytes_and_vtable(self):
        native = json.loads((HERE/'AffixTable_native_schema_evidence.json').read_bytes())
        with Path(native['dump']).open('rb') as stream:
            for record in native['records']:
                start = int(record['start'], 16)
                stream.seek(start-0x401000)
                raw = bytes.fromhex(record['raw_hex'])
                self.assertEqual(stream.read(len(raw)), raw, record['meaning'])
        with Path('D:/天涯明月刀/XVersion/WuXia_Client_dx12.exe').open('rb') as stream:
            for entry in native['float_vtable']:
                stream.seek(entry['file_offset'])
                raw = stream.read(8)
                self.assertEqual(raw.hex(), entry['raw_hex'])
                self.assertEqual(hex(struct.unpack('<Q', raw)[0]), entry['target'])
        self.assertEqual(native['float_marker'], original.MARKERS['f32'])
        self.assertEqual(original.MARKERS['fvector'], 11)
        self.assertEqual(native['schema_hash'], original.SCHEMA_HASH)

    def test_current_table_is_exact_retained_historical_encrypted_object(self):
        version = self.report['condition_recovery_followup']['historical_version_check']
        with Path(version['source']).open('rb') as stream:
            stream.seek(version['offset'])
            encoded = stream.read(version['length'])
        self.assertEqual(encoded, self.blobs['AffixTable_Retail.encoded.bin'])
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), version['encoded_sha256'])


if __name__ == '__main__':
    unittest.main()
