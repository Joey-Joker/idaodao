"""排空核对，不重放已冻结父，不启动游戏或读取真实角色。"""
import hashlib
import json
from pathlib import Path
import re
import unittest

import story_opening as main
from static.audit_story_career_modern_bridge import CHILD,HEADER,ROW,TAG_END,attrs

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'tmp/story_shendao_post39620_folded_scan'


class ShendaoPost39620FoldedScanTests(unittest.TestCase):
    def setUp(self):
        self.audit = json.loads((ROOT/'static/story_shendao_post39620_folded_scan_audit.json').read_text('utf8'))
        self.matrix = json.loads((WORK/'scan_matrix.json').read_text('utf8'))

    def test_exact_original_group_bytes_and_child_order(self):
        parsed = {}
        with Path(self.audit['source']['table']).open('rb') as stream:
            for group,span in self.audit['source']['groups'].items():
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                self.assertEqual(raw,(WORK/f'source_group_{group}.bin').read_bytes())
                for match in ROW.finditer(raw):
                    parent = int(attrs(HEADER.match(match[0])[0])['dwQuestID'])
                    if parent not in main.SCHOOL_PATHS[8]:continue
                    children = []
                    for child in CHILD.finditer(match[0]):
                        fields = attrs(re.match(rb'<vecQiaoduan\s+'+TAG_END,child[0])[0])
                        children.append(dict(quest=int(fields['nID']),name=fields['szName'],
                            indices=[int(m[1]) for m in re.finditer(rb'<vecRequestIndex v="(\d+)"',child[0])]))
                    parsed[parent] = children
        self.assertEqual(parsed,{r['parent']:r['source_children'] for r in self.matrix})
        self.assertEqual(len(parsed),38)

    def test_actual_stages_match_all_original_children_except_frozen_parent(self):
        folded = []
        for row in self.matrix:
            parent = row['parent']
            children = tuple(c['quest'] for c in row['source_children'])
            current = main.STAGES.get(parent)
            with self.subTest(parent=parent):
                if children:
                    if parent==39620 and current is None:
                        folded.append(parent)
                    else:self.assertEqual(current,children)
                else:self.assertIsNone(current)
        self.assertTrue(set(folded)<={39620})
        self.assertEqual(sum(bool(r['source_children']) for r in self.matrix),18)

    def test_no_next_parent_after_excluding_frozen_39620(self):
        eligible = [r['parent'] for r in self.matrix if r['source_children'] and
            main.STAGES.get(r['parent']) is None and r['parent'] not in self.audit['excluded_frozen']]
        self.assertEqual(eligible,[])
        self.assertEqual(self.audit['eligible_new_parents'],[])
        self.assertIsNone(self.audit['selected_parent'])
        self.assertIsNone(self.audit['production_patch'])
        self.assertEqual(self.audit['candidate_changes'],[])
        self.assertEqual([r['parent'] for r in self.matrix if 39623<=r['parent']<=39627],
            [39623,39625,39624,39627])

    def test_39610_and_39620_frozen_materials_unchanged(self):
        before = json.loads((WORK/'protected_materials_sha256.json').read_text('utf8'))
        self.assertTrue(before)
        for name,sha in before.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),sha)


if __name__=='__main__':
    unittest.main()
