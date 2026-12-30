"""五毒、神刀原父子任务的定点证据和共享路由一致性；不创建角色。"""
import hashlib
import json
from pathlib import Path
import re
import unittest

from static.audit_story_career_modern_bridge import (
    CHILD, FORWARD, HEADER, REQUEST_HEADER, ROW, TAG_END, attrs,
)
from static.audit_story_wudu_shendao_routes import CAREERS, INDICES, ROOT, VALUES


class WuduShendaoRouteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((ROOT / 'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
        cls.quests = cls.audit['source']['quests']
        cls.raw = {}
        cls.groups = {}
        with Path(cls.audit['source']['table']).open('rb') as stream:
            for category, destination in (('quests', cls.raw), ('groups', cls.groups)):
                for identity, row in cls.audit['source'][category].items():
                    stream.seek(row['offset'])
                    destination[identity] = stream.read(row['end_offset'] - row['offset'])

    def source_children(self, parent):
        return [(int(attrs(re.match(rb'<vecQiaoduan\s+' + TAG_END, child[0])[0])['nID']),
                 [int(v[1]) for v in INDICES.finditer(child[0])])
                for child in CHILD.finditer(self.raw[str(parent)])]

    def test_source_bytes_and_all_six_chapter_parent_sets(self):
        for category, contents in (('quests', self.raw), ('groups', self.groups)):
            for identity, raw in contents.items():
                with self.subTest(category=category, identity=identity):
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),
                                     self.audit['source'][category][identity]['sha256'])
        for career, (_, _, entry, chapters, _) in CAREERS.items():
            original = {int(attrs(HEADER.match(match[0])[0])['dwQuestID'])
                        for chapter in chapters for match in ROW.finditer(self.groups[str(chapter)])}
            route = self.audit['careers'][str(career)]
            self.assertEqual(original, set(route['source_parent_order'][2:-4]))
            self.assertEqual(len(original), 24 if career == 5 else 26)
            self.assertEqual(sum(len(self.source_children(q)) for q in original), 27)
            import story_opening as main
            school = main.SCHOOLS[career]
            self.assertEqual(original, {school['first'], *school['following']})
            self.assertEqual(route['source_parent_order'][:2], [10, entry])

    def test_original_handoffs_parent_order_and_public_reunion(self):
        import story_opening as main

        for career, (_, enum, entry, _, reunion) in CAREERS.items():
            order = self.audit['careers'][str(career)]['source_parent_order']
            self.assertEqual(order[-4:], [5414, 5415, reunion, 5402])
            for previous, following in zip(order, order[1:]):
                forward = [(f[1].decode(), int(v[1]))
                    for f in FORWARD.finditer(self.raw[str(following)])
                    for v in VALUES.finditer(f[2]) if int(v[1])]
                field = 'dwAnyForwardQuestsIdArray' if following in (5414, 5402) else 'dwForwardQuestsIdArray'
                self.assertIn((field, previous), forward, (career, previous, following))
            path = main.SCHOOL_PATHS[career]
            segment = list(path[path.index(10):path.index(5402) + 1])
            self.assertEqual([qid for qid in segment if qid in order], order)
            self.assertNotIn(5470 if career == 5 else 5419, segment)
            handoff = attrs(HEADER.match(self.raw[str(entry)])[0])
            self.assertEqual(handoff['enCareer'], enum)
            self.assertEqual(handoff['acceptEvent'], f"TranferActor({main.SCHOOLS[career]['transfer']})")
            self.assertEqual(attrs(HEADER.match(self.raw[str(reunion)])[0])['enCareer'], enum)
        wudu = self.audit['careers']['5']['source_parent_order']
        self.assertEqual(wudu[wudu.index(36017):wudu.index(36019) + 1], [36017, 36019])
        shendao = self.audit['careers']['8']['source_parent_order']
        self.assertEqual(shendao[shendao.index(39623):shendao.index(39627) + 1],
                         [39623, 39625, 39624, 39627])

    def test_original_child_order_and_request_partition(self):
        import story_opening as main

        for parent, row in self.quests.items():
            children = self.source_children(int(parent))
            expected = [(c['quest'], c['request_indices']) for c in row['children']]
            self.assertEqual(children, expected, parent)
            requests = {int(a['requestIndex']): a
                        for m in REQUEST_HEADER.finditer(self.raw[parent]) for a in (attrs(m[0]),)}
            if children:
                self.assertEqual(sorted(i for _, indices in children for i in indices),
                                 sorted(requests), parent)
            group = int(attrs(HEADER.match(self.raw[parent])[0])['dwGroupID'])
            for child, indices in children:
                if child in main.SCHOOL_TARGETS:
                    targets = [(i, requests[i]['enumGoal'], int(requests[i]['dwGoalParam1']),
                                int(requests[i]['nGoalParam2'])) for i in indices]
                    self.assertEqual([(t['index'], t['kind'], t['target'], t['second'])
                                      for t in main.SCHOOL_TARGETS[child]], targets, child)
                    self.assertEqual(main.GROUPS[child], 900000 + group, child)
        # 子段顺序来自vecQiaoduan，不能用目标索引或任务编号排序代替。
        self.assertEqual(self.source_children(36011), [(36526, [2]), (36527, [0, 1])])
        self.assertEqual(self.source_children(36022), [(36522, [1]), (36523, [0])])
        self.assertEqual(self.source_children(39610), [(39708, [0]), (39709, [2]), (39728, [1])])
        self.assertEqual(self.source_children(39616), [(39716, [2]), (39717, [0]), (39718, [1])])
        self.assertEqual(self.source_children(5402), [(5661, [0]), (5662, [1])])

    def test_event_bindings_match_original_parent_quests(self):
        from story_places import BY_QUEST

        checked = 0
        for row in self.quests.values():
            if row['group_id'] not in (1241, 1242, 1243, 1361, 1362, 1363):
                continue
            for match in REQUEST_HEADER.finditer(self.raw[str(row['quest'])]):
                request = attrs(match[0])
                if request['enumGoal'] == 'QRT_COMPLETE_EVENT':
                    _, spec = BY_QUEST[row['quest']]
                    self.assertEqual((spec.quest, spec.event),
                                     (row['quest'], int(request['dwGoalParam1'])))
                    checked += 1
        self.assertEqual(checked, 18)

    def check_runtime_route(self, career):
        import story_opening as main

        parents = self.audit['careers'][str(career)]['source_parent_order']
        expected = [stage for parent in parents
                    for stage in (*[qid for qid, _ in self.source_children(parent)], parent)]
        self.assertEqual(expected, self.audit['careers'][str(career)]['source_expanded_order'])
        path = main.SCHOOL_PATHS[career]
        actual = list(path[path.index(10):path.index(5402) + 1])
        missing = [qid for qid in expected if qid not in actual]
        self.assertFalse(missing, f'共享SCHOOL_PATHS[{career}]遗漏原子桥段，交父级修复：{missing}')
        self.assertEqual(actual, expected)

    def test_wudu_runtime_route_preserves_original_children(self):
        self.check_runtime_route(5)

    def test_shendao_runtime_route_preserves_original_children(self):
        self.check_runtime_route(8)


if __name__ == '__main__':
    unittest.main()
