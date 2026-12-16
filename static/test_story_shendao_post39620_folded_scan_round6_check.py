"""Round6只读注册与证据核对；不替代父级生产Store/Session回归。"""
import hashlib
import json
from pathlib import Path
import unittest

import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'tmp/story_shendao_post39620_folded_scan_round6_check'
PRIOR = ROOT/'tmp/story_shendao_post39620_folded_scan'
ROUND6 = 'de913daecca02e87bb7b1055fa5aa028e210d15c222e15b48bacbd78346e2f83'


class ShendaoPost39620Round6CheckTests(unittest.TestCase):
    def test_exact_round6_story_opening_sha_and_39620_registered(self):
        self.assertEqual(hashlib.sha256((ROOT/'story_opening.py').read_bytes()).hexdigest(),ROUND6)
        self.assertEqual(main.STAGES[39620],(39721,39722))
        self.assertEqual(main.SCHOOL_TARGETS[39620],[])

    def test_all_38_parents_match_original_children_without_exclusions(self):
        matrix = json.loads((PRIOR/'scan_matrix.json').read_text('utf8'))
        self.assertEqual(len(matrix),38)
        self.assertEqual(sum(bool(r['source_children']) for r in matrix),18)
        for row in matrix:
            expected = tuple(c['quest'] for c in row['source_children'])
            with self.subTest(parent=row['parent']):
                self.assertEqual(main.STAGES.get(row['parent']),expected or None)
                if expected:self.assertEqual(main.SCHOOL_TARGETS[row['parent']],[])

    def test_reused_raw_ranges_match_original_source_audit_sha(self):
        previous = json.loads((ROOT/'static/story_shendao_post39620_folded_scan_audit.json').read_text('utf8'))
        original = ROOT/previous['source']['audit']
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),previous['source']['audit_sha256'])
        for group,span in previous['source']['groups'].items():
            raw = (PRIOR/f'source_group_{group}.bin').read_bytes()
            self.assertEqual(len(raw),span['end_offset']-span['offset'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])

    def test_all_previous_frozen_materials_unchanged(self):
        guard = json.loads((WORK/'protected_inputs_sha256.json').read_text('utf8'))
        self.assertGreaterEqual(len(guard),104)
        for name,sha in guard.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),sha)

    def test_completed_selection_has_no_production_delta(self):
        audit = json.loads((ROOT/'static/story_shendao_post39620_folded_scan_round6_check_audit.json').read_text('utf8'))
        self.assertIsNone(audit['selected_parent'])
        self.assertEqual(audit['eligible_new_parents'],[])
        self.assertEqual(audit['mismatched_parents'],[])
        self.assertIsNone(audit['production_patch'])
        self.assertEqual(audit['candidate_changes'],[])
        self.assertFalse(audit['store_session_run'])
        self.assertTrue(audit['parent_production_tests_pending'])


if __name__=='__main__':
    unittest.main()
