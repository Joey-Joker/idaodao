"""移花78节点非奖励目标的定点source/消费者测试，不创建或改写剧情存档。"""
import json
from types import SimpleNamespace
import unittest

from static.audit_story_yihua_objective_source import build_audit, ROOT, ROUTE


class YihuaObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = build_audit()

    def test_exact_original_scope_covers_78_nodes_and_64_requests(self):
        audit = self.audit
        route = json.loads(ROUTE.read_text('utf8'))
        self.assertEqual((audit['summary']['node_count'], audit['summary']['parent_count'],
                          audit['summary']['request_count']), (78, 35, 64))
        self.assertEqual(audit['summary']['source_order'], route['route']['source_expanded_order'])
        self.assertEqual(audit['summary']['runtime_order'], audit['summary']['source_order'])
        self.assertEqual({r['quest'] for r in audit['source']['spans']},
                         set(route['route']['source_parent_order']))
        for row in audit['source']['spans']:
            expected = route['source']['quests'][str(row['quest'])]
            for key in ('offset', 'end_offset', 'sha256'):
                self.assertEqual(row[key], expected[key])
        self.assertNotIn(10200, audit['summary']['source_order'])
        self.assertEqual(audit['summary']['difference_count'], 0)
        self.assertEqual(audit['differences'], [])

    def test_npc_templates_navigation_instances_and_explicit_layers(self):
        import story_opening as main
        bindings = [(n['stage'], t) for n in self.audit['nodes'] for t in n['targets']
                    if t['source']['kind'] == 'QRT_NPC_TALK']
        self.assertEqual(len(bindings), 35)
        for stage, row in bindings:
            with self.subTest(stage=stage):
                self.assertTrue(row['matches'])
                self.assertTrue(row['npc_navigation']['matches'])
                self.assertEqual(main.TALKS[stage][row['source']['index']],
                                 (row['source']['target'], row['npc_navigation']['runtime']['instance']))
        for stage in (35087, 35088):
            target = next(t for qid, t in bindings if qid == stage)
            self.assertEqual(target['npc_navigation']['source'][-1]['layer'], 1)
            self.assertEqual(target['npc_navigation']['runtime']['layer'], 1)
        target = next(t for qid, t in bindings if qid == 5661)
        self.assertEqual([n['instance'] for n in target['npc_navigation']['source']], [14343, 14344])
        self.assertEqual(target['npc_navigation']['runtime']['instance'], 14344)

    def test_collection_item_targets_counts_and_real_npc_entries(self):
        import story_opening as main
        targets = [t for n in self.audit['nodes'] for t in n['targets']]
        gathering = [t for t in targets if t['source']['kind'] == 'QRT_TRIG_ENTITY']
        self.assertEqual([t['source']['second'] for t in gathering], [4, 3, 3, 1, 3, 1, 1, 1])
        self.assertEqual(main.SCHOOL_RADICES[35055], (5,))
        self.assertEqual(main.SCHOOL_RADICES[35062], (4, 4))
        for target in gathering:
            self.assertTrue(target['entity_navigation']['matches'])
        item_entries = [t for t in targets if 'item_entry_navigation' in t]
        self.assertEqual(len(item_entries), 5)
        for target in item_entries:
            self.assertEqual(target['source']['second'], 1)
            self.assertTrue(target['item_entry_navigation']['matches'])
        self.assertTrue(all(t['matches'] and t['unused_tail_zero'] for t in targets))

    def test_source_wait_values_are_five_ten_and_three_seconds(self):
        import story_opening as main
        waits = {n['stage']: t['source']['target'] for n in self.audit['nodes']
                 for t in n['targets'] if t['source']['kind'] == 'QRT_WAIT'}
        self.assertEqual(waits, {35010: 5, 35090: 10, 35085: 3})
        self.assertEqual(main.WAIT[35090], waits[35090])
        self.assertIn(35010, main.MEDITATION_STAGES)
        self.assertNotIn(35010, main.WAIT)
        self.assertNotIn(35085, main.WAIT)

    def test_meditation_consumer_requires_continuous_five_seconds(self):
        # 仅调用真实消费者谓词；没有角色、Store或事件完成写入。
        from identity_fishing_waters import catalog
        from story_opening import SCHOOL_TARGETS, StoryOpening
        area, = catalog().regions(10031, 80020)
        clock = SimpleNamespace(now=0.0)
        sample = dict(position=(area['x'], area['y'], 0, 0),
                      physical_position=(area['x'], area['y'], area['z']))
        buff = dict(until=100.0, serial=1)
        entry = SimpleNamespace(actor=1, clock=lambda: clock.now, scope=(1, 10031, 0, 0),
                                state={'buffs': {'1': {'1102': buff}}})
        npcs = SimpleNamespace(map_id=10031, scene=0, _refresh_native_position=lambda: sample)
        c = SimpleNamespace(active=[SimpleNamespace(entry_skills=entry)], npcs=npcs,
                            movement=SimpleNamespace(moving=False))
        store = SimpleNamespace(state=SimpleNamespace(powers=[(1, 1)]))
        story = StoryOpening.__new__(StoryOpening)
        story.quick = SimpleNamespace(c=c, mall=SimpleNamespace(actor=1, store=store))
        story.meditation = None
        row, target = {'quest': 35010}, SCHOOL_TARGETS[35010][0]
        self.assertFalse(story.meditated(row, target))
        clock.now = 4.999
        self.assertFalse(story.meditated(row, target))
        clock.now = 5.0
        self.assertTrue(story.meditated(row, target))
        sample['position'] = (area['x'], area['y'], 0, 1)
        self.assertFalse(story.meditated(row, target))
        sample['position'] = (area['x'], area['y'], 0, 0)
        self.assertFalse(story.meditated(row, target))
        clock.now = 10.0
        self.assertTrue(story.meditated(row, target))
        c.movement.moving = True
        self.assertFalse(story.meditated(row, target))
        c.movement.moving = False
        self.assertFalse(story.meditated(row, target))
        store.state.powers = [(0, 1)]
        self.assertFalse(story.meditated(row, target))
        store.state.powers = [(1, 1)]
        sample['physical_position'] = (0, 0, 0)
        self.assertFalse(story.meditated(row, target))
        sample['physical_position'] = (area['x'], area['y'], area['z'])
        buff['until'] = clock.now
        self.assertFalse(story.meditated(row, target))

    def test_enter_area_uses_original_map_area_and_catalog_layer(self):
        from identity_fishing_waters import catalog
        import story_opening as main
        node = next(n for n in self.audit['nodes'] if n['stage'] == 35029)
        self.assertEqual(node['targets'][0]['source'],
                         dict(index=0, kind='QRT_ENTER_AREA', target=10010, second=80122))
        self.assertEqual(main.SCHOOL_TARGETS[35029][0]['layer'], 0)
        area, = catalog().regions(10010, 80122)
        self.assertEqual(int(area['raw']['AlignedLayer']), 0)
        center = (area['x'], area['y'], area['z'])
        self.assertTrue(catalog().contains(10010, 80122, center, layer=0))
        self.assertFalse(catalog().contains(10010, 80122, center, layer=1))
        self.assertFalse(catalog().contains(10031, 80122, center, layer=0))
        self.assertFalse(catalog().contains(10010, 80122, (0, 0, 0), layer=0))

    def test_acceptance_predecessors_career_and_no_hidden_requirements(self):
        import story_opening as main
        self.assertEqual(len(self.audit['acceptance']), 35)
        self.assertEqual(len(self.audit['source']['groups']), 5)
        self.assertTrue(all(c['matches'] for c in self.audit['acceptance']))
        self.assertTrue(all(g['matches'] for g in self.audit['source']['groups']))
        for stage in self.audit['summary']['source_order']:
            self.assertIn(stage, main.story_path(stage, 9))
        for route in (None, 1, 11):
            with self.subTest(route=route), self.assertRaises(ValueError):
                main.story_path(5471, route)
        self.assertEqual(main.SCHOOL_PATHS[9][main.SCHOOL_PATHS[9].index(10) + 1], 25)
        first = self.audit['acceptance'][0]
        self.assertEqual(first['route_predecessor'], 9)
        self.assertEqual(first['source']['otherCondition'], 'return (GetActorCareer()~=11)')

    def test_event_ids_keep_existing_completion_locks_without_faking_kills(self):
        import story_opening as main
        events = self.audit['event_id_and_existing_locks']
        self.assertEqual(len(events), 12)
        self.assertEqual(self.audit['summary']['direct_kill_request_count'], 0)
        self.assertEqual([e['source_event'] for e in events], [26004, *range(18350, 18361)])
        for event in events:
            self.assertTrue(event['matches'])
            self.assertEqual(main.EVENT_END[event['stage']], event['completion_lock'])
        self.assertEqual({e['stage']: e['completion_lock'] for e in events if e['stage'] in (35016, 35076, 35024)},
                         {35016: 35848, 35076: 1042, 35024: 32772})
        self.assertEqual(self.audit['written_production_files'], [])


if __name__ == '__main__':
    unittest.main()
