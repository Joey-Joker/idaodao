"""原动作扩展解析：完整字节回验、旧记录兼容和损坏字段拒绝。"""
import base64
import copy
import json
import struct
import unittest

import extract_child_combined_behavior_extended_20261125 as extended
import verify_child_combined_behavior_extended_20261125 as verifier


class ExtendedBehaviorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(extended.OUTPUT.read_bytes())
        _, cls.nested = extended.original.configure()
        extended.configure_extended()

    def test_independent_byte_reencoding_and_archive_reread(self):
        result = verifier.verify()
        self.assertEqual(result['result'], 'PASS')
        self.assertEqual(result['checks']['target_records'], 68)
        self.assertEqual(result['checks']['next_record_boundaries'], 68)
        self.assertEqual(result['checks']['independently_reencoded_rows'], 83)

    def test_previous_seven_records_match_old_evidence(self):
        original = extended.original
        old = json.loads((extended.HERE / 'child_combined_behavior_20261123.json').read_bytes())
        with original.ARCHIVE.open('rb') as stream:
            stream.read(12)
            index = dict(struct.iter_unpack('<QI', stream.read(11011*12)))
            tables = {source['table']: extended.fetch_table(stream, index, source['table'])[0]
                      for source in old['behavior_sources']}
        self.assertEqual(len(old['behaviors']), 7)
        for bid, saved in old['behaviors'].items():
            with self.subTest(behavior_id=bid):
                raw = tables[saved['table']]
                parsed = extended.parse_row(raw, saved['consumed']['_serialized_offset'], self.nested)
                self.assertTrue(parsed['complete'])
                row = parsed['record']
                self.assertEqual(row['mID'], int(bid))
                self.assertEqual(original.stamp(raw, row['_serialized_offset'],
                    parsed['consumed']['end_offset_exclusive']), saved['consumed'])
                self.assertEqual(original.branches(row), saved['branches'])

    def test_wrong_dash_field_count_stops_at_exact_field(self):
        entry = self.evidence['behaviors']['133214']
        raw = bytearray(base64.b64decode(entry['consumed']['read_bytes_base64']))
        start = entry['consumed']['_serialized_offset']
        dash = entry['record']['mBehaviorElements'][0]['mAttackerInfos'][0][
            'mBehaviorCases'][0]['mBehaviorAtom']['m_vecDashBehaviorSet'][0]
        offset = dash['_serialized_offset']-start
        self.assertEqual(struct.unpack_from('<H', raw, offset)[0], 18)
        struct.pack_into('<H', raw, offset, 17)
        result = extended.parse_row(bytes(raw), 0, self.nested)
        self.assertFalse(result['complete'])
        failure = result['first_failure']
        self.assertEqual(failure['type'], 'AssertionError')
        self.assertEqual(failure['cursor_offset'], offset+2)
        self.assertEqual(failure['field_stack'][-1]['kind'], 'dash')

    def test_truncated_record_cannot_be_complete(self):
        entry = self.evidence['behaviors']['133214']
        raw = base64.b64decode(entry['consumed']['read_bytes_base64'])
        result = extended.parse_row(raw[:-1], 0, self.nested)
        self.assertFalse(result['complete'])
        self.assertEqual(result['first_failure']['type'], 'error')
        self.assertLessEqual(result['consumed']['end_offset_exclusive'], len(raw)-1)

    def test_declared_event_count_mismatch_is_rejected(self):
        entry = copy.deepcopy(self.evidence['behaviors']['133214'])
        row = entry['record']
        atom = row['mBehaviorElements'][0]['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        self.assertEqual(atom['_declared_counts']['m_vecDashBehaviorSet'], 1)
        atom['_declared_counts']['m_vecDashBehaviorSet'] = 2
        raw = base64.b64decode(entry['consumed']['read_bytes_base64'])
        prefix = bytes(entry['consumed']['_serialized_offset'])
        with self.assertRaisesRegex(AssertionError, 'm_vecDashBehaviorSet'):
            verifier.check_nested(row, prefix+raw, len(prefix), len(prefix)+len(raw),
                                  verifier.Counter())


if __name__ == '__main__':
    unittest.main(verbosity=2)
