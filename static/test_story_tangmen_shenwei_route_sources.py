"""原表路线定点核对；不创建角色，不写存档，不运行战斗。"""
import json
import unittest

import story_opening as main
from static import audit_story_tangmen_shenwei_routes as audit


class TangmenShenweiRouteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = audit.read_source()
        cls.evidence = json.loads(audit.OUTPUT.read_text('utf8'))

    def test_source_evidence_matches_original_byte_ranges(self):
        self.assertEqual(self.evidence['source'], self.source)
        for row in self.source['quests'].values():
            indices = {int(r['attributes']['requestIndex']) for r in row['requests']}
            links = [i for child in row['children'] for i in child['request_indices']]
            self.assertEqual(len(links), len(set(links)), row['quest'])
            self.assertLessEqual(set(links), indices, row['quest'])

    def assert_parent_route(self, career):
        parents = audit.source_parent_order(self.source, career)
        path = main.SCHOOL_PATHS[career]
        self.assertEqual([q for q in path[path.index(10):path.index(5402) + 1] if q in parents], parents)
        route = audit.ROUTES[career]
        quests = self.source['quests']
        self.assertEqual(quests[str(route['entry'])]['attributes']['enCareer'], route['enum'])
        self.assertEqual(quests[str(route['reunion'])]['attributes']['enCareer'], route['enum'])
        self.assertIn(dict(field='dwForwardQuestsIdArray', quest=10),
                      quests[str(route['entry'])]['prerequisites'])
        self.assertIn(dict(field='dwAnyForwardQuestsIdArray', quest=route['departure']),
                      quests['5414']['prerequisites'])
        self.assertEqual(quests['5415']['prerequisites'],
                         [dict(field='dwForwardQuestsIdArray', quest=5414)])
        self.assertEqual(quests[str(route['reunion'])]['prerequisites'],
                         [dict(field='dwForwardQuestsIdArray', quest=5415)])
        self.assertIn(dict(field='dwAnyForwardQuestsIdArray', quest=route['reunion']),
                      quests['5402']['prerequisites'])
        other = 5412 if career == 4 else 5413
        self.assertNotIn(other, path)

    def test_tangmen_parent_chain_and_hangzhou_merge(self):
        self.assert_parent_route(4)

    def test_shenwei_parent_chain_and_hangzhou_merge(self):
        self.assert_parent_route(2)

    def assert_child_route(self, career):
        result = audit.compare_route(self.source, career, main)
        self.assertEqual(result['runtime_order'], result['source_expanded_order'],
                         f"缺失原子桥段: {result['missing_source_stages']}")
        self.assertTrue(all(row['exact'] for row in result['mappings']), result['mappings'])

    def test_tangmen_original_child_order_and_request_mapping(self):
        self.assert_child_route(4)

    def test_shenwei_original_child_order_and_request_mapping(self):
        self.assert_child_route(2)

    def test_parent_aggregate_objectives_are_not_dropped(self):
        for career in audit.ROUTES:
            with self.subTest(career=career):
                result = audit.compare_route(self.source, career, main)
                self.assertEqual(result['objective_differences'], [])

    def test_tangmen_27040_blocks_second_original_bridge_at_zero(self):
        original = self.source['quests']['27040']
        self.assertEqual([c['quest'] for c in original['children']], [27041, 27042])
        self.assertEqual([c['request_indices'] for c in original['children']], [[1], [0]])
        path = main.SCHOOL_PATHS[4]
        segment = path[path.index(27035) + 1:path.index(27040) + 1]
        (stage, second), = [(stage, target) for stage in segment
                           for target in main.SCHOOL_TARGETS[stage]
                           if (target['index'], target['kind'], target['target'])
                           == (0, 'QRT_NPC_TALK', 10116100)]
        self.assertFalse(stage == segment[0] and main.objective_ready(stage, 0, second),
                         '原27041尚未完成，当前27040却已允许27042的唐倪对白')


if __name__ == '__main__':
    unittest.main()
