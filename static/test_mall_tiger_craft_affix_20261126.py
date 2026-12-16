"""原词缀资源恢复专项；通过表示证据可重现，不表示普通制造消费者接通。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.mall import decode_tiger_craft_affix_20261126 as original

REPORT = ROOT/'static/mall/tiger_craft_affix_20261126.json'


class TigerCraftAffixEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_bytes())
        cls.recovered = original.recover()
        cls.groups = {row['iID']: row for row in cls.recovered['rows']}
        snapshot = ROOT/cls.report['candidate_table']['source']
        cls.pools = {row['id']: row for row in json.loads(snapshot.read_bytes())['rows']}

    def test_original_sfc_recovery_matches_retained_full_rows_and_tail(self):
        self.assertEqual(self.recovered, self.report['affix_gen'])
        self.assertEqual(self.recovered['row_count'], 349)
        self.assertTrue(self.recovered['read_to_eof'])
        self.assertEqual(self.recovered['schema_hash'], 844596301)
        self.assertEqual(self.recovered['plaintext_size'], 44953)
        self.assertFalse(self.recovered['signature_verified'])

    def test_version_is_exact_encrypted_stream_and_prior_header_count(self):
        retained = self.report['tablebin_version_check']
        with Path(retained['source']).open('rb') as stream:
            stream.seek(retained['offset'])
            encoded = stream.read(self.recovered['encoded_size'])
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), self.recovered['encoded_sha256'])
        source = ROOT/self.report['candidate_table']['header_source']
        header = json.loads(source.read_bytes())['table_headers']['AffixGenTable']
        raw = bytes.fromhex(header['raw_hex'])
        start, end = struct.unpack_from('<QQ', raw, 0x78)
        self.assertEqual((end-start) % 0x40, 0)
        self.assertEqual((end-start)//0x40, len(self.groups))

    def test_all_original_group_references_resolve_without_refine_filtering(self):
        first = {v for row in self.groups.values() for v in row['iAffix1IDArray']}
        second = {v for row in self.groups.values() for v in row['iAffix2IDArray']}
        self.assertEqual((len(first), len(second), len(first | second)), (1623, 834, 2456))
        self.assertFalse((first | second)-self.pools.keys())
        for key in first | second:
            row = self.pools[key]
            self.assertEqual(len(row['iEquipAdditionIDArray']), len(row['fEquipAdditionWeightArray']))
        kinds = Counter(struct.unpack_from('<i', bytes.fromhex(self.pools[v]['raw_hex']), 0x5c)[0]
                        for v in second)
        self.assertEqual(kinds, {0: 1, 1: 217, 3: 412, 5: 204})
        self.assertEqual(sum(kinds[v] for v in (1, 3, 5)), 833)

    def test_probabilities_preserve_nonexclusive_and_zero_second_values(self):
        pairs = Counter((row['iAffix1Prob'], row['iAffix2Prob']) for row in self.groups.values())
        self.assertEqual(pairs, {(985, 15): 12, (1000, 0): 90, (500, 0): 24,
                                 (1000, 150): 72, (1000, 1): 12, (1000, 1000): 139})
        self.assertEqual((self.groups[201]['iAffix1Prob'], self.groups[201]['iAffix2Prob']), (1000, 1000))
        self.assertTrue(self.groups[65]['iAffix2IDArray'])
        self.assertEqual(self.groups[65]['iAffix2Prob'], 0)

    def test_generation_prefix_weights_differ_from_refine_weights(self):
        refs = {v for row in self.groups.values()
                for key in ('iAffix1IDArray', 'iAffix2IDArray') for v in row[key]}
        differences = 0
        for key in refs:
            raw = bytes.fromhex(self.pools[key]['raw_hex'])
            differences += raw[0x74:0x78] != raw[0x78:0x7c]
        self.assertEqual(differences, 405)
        raw = bytes.fromhex(self.pools[5]['raw_hex'])
        self.assertEqual(raw[0x74:0x78].hex(), self.report['candidate_table']['different_weight_example']['fProb_bits'])
        self.assertEqual(raw[0x78:0x7c].hex(), self.report['candidate_table']['different_weight_example']['fResetProb_bits'])

    def test_native_layout_and_preview_are_preserved_with_original_bytes(self):
        dump = Path(self.report['native_dump']['path'])
        with dump.open('rb') as stream:
            for row in self.report['native_evidence']:
                stream.seek(int(row['start'], 16)-0x401000)
                self.assertEqual(stream.read(row['size']).hex(), row['raw_hex'], row['meaning'])
        path = ROOT/'static/identity/craft_extra/FyBattleCraftCfgTable_458049584.xml'
        xml = re.sub(r'\s+\[[^\]]+\]="[^"]*"', '', path.read_text(encoding='utf8'))
        row = next(row.attrib for row in ET.fromstring(xml).iter('mItems') if row.get('craft_id') == '1')
        self.assertEqual((row['reward_id'], row['affix_group_id']), ('9201000', '866'))
        self.assertIn(int(row['affix_group_id']), self.groups)
        recipe = json.loads((ROOT/'static/identity/craft_catalog.json').read_bytes())['recipes']['7007']['raw']
        self.assertEqual((recipe['bAffix'], recipe['nProductId']), ('TRUE', '6106003'))
        self.assertNotIn('affix_group_id', recipe)
        self.assertFalse(self.report['production_connected'])


if __name__ == '__main__':
    unittest.main()
