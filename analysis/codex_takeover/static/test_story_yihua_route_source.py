"""移花原父子任务、vecRequestIndex及当前路由的定点source测试。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unittest

from static.audit_story_career_modern_bridge import (
    CHILD, FORWARD, HEADER, REQUEST_HEADER, ROW, TAG_END, attrs,
)
from static.audit_story_yihua_route import ROOT, OUTPUT


VALUES = re.compile(rb"""\bv=["']([0-9]+)["']""")
INDICES = re.compile(rb"""<vecRequestIndex v=["']([0-9]+)["']""")


class YihuaRouteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(OUTPUT.read_text('utf8'))
        cls.quests = cls.audit['source']['quests']
        cls.raw, cls.groups = {}, {}
        with Path(cls.audit['source']['table']).open('rb') as stream:
            for category, destination in (('quests', cls.raw), ('groups', cls.groups)):
                for identity, row in cls.audit['source'][category].items():
                    stream.seek(row['offset'])
                    destination[identity] = stream.read(row['end_offset'] - row['offset'])

    def source_children(self, parent):
        return [(int(attrs(re.match(rb'<vecQiaoduan\s+' + TAG_END, c[0])[0])['nID']),
                 [int(v[1]) for v in INDICES.finditer(c[0])])
                for c in CHILD.finditer(self.raw[str(parent)])]

    def test_exact_source_bytes_and_all_three_chapters(self):
        for category, contents in (('quests', self.raw), ('groups', self.groups)):
            for identity, raw in contents.items():
                with self.subTest(category=category, identity=identity):
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),
                                     self.audit['source'][category][identity]['sha256'])
        parents = {int(attrs(HEADER.match(m[0])[0])['dwQuestID'])
                   for chapter in (1501, 1502, 1503)
                   for m in ROW.finditer(self.groups[str(chapter)])}
        import story_opening as main
        school = main.SCHOOLS[9]
        self.assertEqual(parents, {school['first'], *school['following']})
        self.assertEqual(parents, set(self.audit['route']['source_parent_order'][2:-4]))
        self.assertEqual(len(parents), 29)
        self.assertEqual(sum(len(self.source_children(q)) for q in parents), 41)
        with Path(self.audit['source']['table']).open('rb') as stream:
            for parent in parents:
                for child in self.quests[str(parent)]['children']:
                    stream.seek(child['offset'])
                    raw = stream.read(child['end_offset'] - child['offset'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), child['sha256'])

    def test_parent_prerequisites_and_yihua_hangzhou_handoffs(self):
        import story_opening as main
        order = self.audit['route']['source_parent_order']
        self.assertEqual(order[:3], [10, 25, 35001])
        self.assertEqual(order[-5:], [35029, 5414, 5415, 5471, 5402])
        for previous, following in zip(order, order[1:]):
            forward = [(f[1].decode(), int(v[1])) for f in FORWARD.finditer(self.raw[str(following)])
                       for v in VALUES.finditer(f[2]) if int(v[1])]
            field = 'dwAnyForwardQuestsIdArray' if following in (5414, 5402) else 'dwForwardQuestsIdArray'
            if following in (5414, 5402):
                self.assertIn((field, previous), forward, following)
            else:
                self.assertEqual(forward, [(field, previous)], following)
        handoff = attrs(HEADER.match(self.raw['25'])[0])
        self.assertEqual(handoff['enCareer'], 'YIHUA')
        self.assertEqual(handoff['acceptEvent'], f"TranferActor({main.SCHOOLS[9]['transfer']})")
        self.assertEqual(attrs(HEADER.match(self.raw['5471'])[0])['enCareer'], 'YIHUA')
        self.assertEqual(main.SCHOOLS[9]['hangzhou'][:4], [5414, 5415, 5471, 5402])

    def test_all_child_request_partitions_and_runtime_targets(self):
        import story_opening as main
        for parent in self.audit['route']['source_parent_order'][1:]:
            with self.subTest(parent=parent):
                row = self.quests[str(parent)]
                children = self.source_children(parent)
                self.assertEqual(children, [(c['quest'], c['request_indices']) for c in row['children']])
                self.assertEqual(list(main.STAGES.get(parent, ())), [q for q, _ in children])
                requests = {int(a['requestIndex']): a for r in REQUEST_HEADER.finditer(self.raw[str(parent)])
                            for a in (attrs(r[0]),)}
                if children:
                    self.assertEqual(Counter(i for _, indices in children for i in indices), Counter(requests.keys()))
                segments = [*children, (parent, [] if children else list(requests))]
                for stage, indices in segments:
                    expected = [(i, requests[i]['enumGoal'], int(requests[i]['dwGoalParam1']),
                                 int(requests[i]['nGoalParam2'])) for i in indices]
                    actual = [(t['index'], t['kind'], t['target'], t['second']) for t in main.SCHOOL_TARGETS[stage]]
                    self.assertEqual(actual, expected, stage)
                    group = row['group_id'] if stage == parent else 900000 + row['group_id']
                    self.assertEqual(main.GROUPS[stage], group, stage)

    def test_non_natural_indices_and_non_numeric_child_ids(self):
        expected = {
            35006: [(35056, [0]), (35057, [1]), (35058, [2]), (35055, [3])],
            35014: [(35064, [0]), (35098, [2]), (35099, [3]), (35065, [1])],
            35018: [(35072, [0]), (35090, [1]), (35073, [2])],
            35025: [(35085, [2]), (35086, [0]), (35091, [1])],
        }
        import story_opening as main
        for parent, children in expected.items():
            with self.subTest(parent=parent):
                self.assertEqual(self.source_children(parent), children)
                self.assertEqual(list(main.STAGES[parent]), [q for q, _ in children])
                self.assertEqual([t['index'] for q, _ in children for t in main.SCHOOL_TARGETS[q]],
                                 [i for _, indices in children for i in indices])
        self.assertEqual({r['parent'] for r in self.audit['route']['non_natural_request_order']}, {35014, 35025})

    def test_school_path_preserves_every_original_child_before_parent(self):
        import story_opening as main
        parents = self.audit['route']['source_parent_order']
        expected = [stage for parent in parents for stage in (*[q for q, _ in self.source_children(parent)], parent)]
        path = main.SCHOOL_PATHS[9]
        actual = list(path[path.index(10):path.index(5402) + 1])
        self.assertEqual(len(expected), 78)
        self.assertEqual(len(set(expected)), 78)
        self.assertEqual(actual, expected)
        self.assertEqual(actual, self.audit['route']['source_expanded_order'])
        self.assertEqual(actual, self.audit['route']['runtime_expanded_order'])
        self.assertEqual(actual[-3:], [5661, 5662, 5402])
        self.assertFalse({5419, 5470, 5472}.intersection(actual))
        self.assertTrue(self.audit['route']['complete_source_match'])
        self.assertEqual(self.audit['shared_findings'], [])


if __name__ == '__main__':
    unittest.main()
