"""核对聚合父任务顺序门槛及已恢复的27040原子桥段。"""
import copy
import json
from math import prod
from pathlib import Path
import struct
import unittest

import quest_protocol as quest
import story_opening as main
from native_purchase_store import PurchaseStore
from static import test_story_opening as opening
from static.test_career_session_integration import op


HERE = Path(__file__).resolve().parent


def original_groups():
    tangmen = json.loads((HERE / 'story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))
    wudu = json.loads((HERE / 'story_wudu_shendao_route_source_audit.json').read_text('utf8'))
    groups = [(4, parent, tangmen['source']['quests'][str(parent)]['children'])
              for parent in tangmen['handoff_to_parent']['parents_to_restore'] if parent not in (27040,27055,27060,27070,27075,27085,27100,27125,27140)]
    groups.extend((finding['career'], parent, wudu['source']['quests'][str(parent)]['children'])
                  for finding in wudu['shared_findings'] for parent in finding['parents'] if parent not in (36011,36013,36014,36015,36019,36020,36022,36024,39615,39616,39619,39620,39622,39625))
    return groups


class SchoolObjectiveOrderTests(unittest.TestCase):
    def test_each_original_bridge_blocks_until_all_previous_bridges_complete(self):
        for career, parent, children in original_groups():
            targets = main.SCHOOL_TARGETS[parent]
            positions = {target['index']: i for i, target in enumerate(targets)}
            earlier = []
            for child in children:
                for index in child['request_indices']:
                    target = targets[positions[index]]
                    with self.subTest(career=career, parent=parent, child=child['quest'], index=index):
                        bits = sum((main.SCHOOL_RADICES[parent][positions[i]] - 1) *
                                   prod(main.SCHOOL_RADICES[parent][:positions[i]]) for i in earlier)
                        self.assertTrue(main.objective_ready(parent, bits, target))
                        for missing in earlier:
                            incomplete = bits - prod(main.SCHOOL_RADICES[parent][:positions[missing]])
                            self.assertFalse(main.objective_ready(parent, incomplete, target),
                                             f'{parent}/{index} bypasses earlier original request{missing}')
                earlier.extend(child['request_indices'])

    def test_wudu_later_kills_neither_spawn_nor_credit_before_original_talk(self):
        map_id = main.SCHOOL_MAPS[36526]
        target = main.SCHOOL_TARGETS[36527][0]
        point = next(point for point, value in main.STORY_MOBS[map_id].items() if value[0] == target['target'])
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[36526]], [2])
        for bits in (0, 1):
            row = dict(quest=36526, bits=bits)
            self.assertEqual(main.active_story_groups(row, map_id), set())
            main.credit_school_kill(row, map_id, point, target['target'])
            self.assertEqual(row['bits'], bits)
        row = dict(quest=36527, bits=0)
        self.assertIn(point, main.active_story_groups(row, map_id))
        main.credit_school_kill(row, map_id, point, target['target'])
        self.assertEqual(main.school_counts(36527, row['bits']), [1, 0])


class SchoolObjectiveSessionTests(unittest.TestCase):
    def check_talk_order(self, career, parent, first_index, second_index):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        flow.start(career)
        path = main.SCHOOL_PATHS[career]
        children = main.STAGES.get(parent, ())
        first_stage, second_stage = children if children else (parent, parent)
        draft = copy.deepcopy(flow.store.state)
        draft.story_opening.update(quest=first_stage, bits=0, receipt=[f"{'a' * 32}.{qid:064x}"
            for qid in path[:path.index(first_stage)] if qid in main.PAID])
        flow.store._commit(draft)
        school = main.SCHOOLS[career]
        flow.session.travel.story_transfer(school['transfer'], school['destination'])
        flow.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        if first_stage==36522:
            flow.session.calendar.story.poll()
            flow.send(0xd47, struct.pack('>III',10006,0,0))
        targets = {target['index']: target for stage in (*children,parent) for target in main.SCHOOL_TARGETS[stage]}
        before = copy.deepcopy(flow.store.state)
        saved = flow.store.path.read_bytes()
        if children:
            actor = flow.session.npcs.points[str(targets[second_index]['instance'])]['actor']
            rejected = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi',second_stage,actor,second_index))
        else:
            rejected = flow.talk(second_stage, second_index, targets[second_index]['instance'])
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, rejected))
        self.assertEqual(flow.store.state, before)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        self.assertIn(quest.EVENT_NOTIFY, map(op, flow.talk(first_stage, first_index, targets[first_index]['instance'])))
        first = copy.deepcopy(flow.store.state.story_opening)
        duplicate = flow.talk(first_stage, first_index, targets[first_index]['instance'])
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, duplicate))
        self.assertEqual(flow.store.state.story_opening, first)
        if children:
            flow.submit(first_stage)
        self.assertIn(quest.EVENT_NOTIFY, map(op, flow.talk(second_stage, second_index, targets[second_index]['instance'])))
        if children:
            flow.submit(second_stage)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening, flow.store.state.story_opening)
        self.assertEqual(main.school_counts(parent, restored.story_opening['bits']), [] if children else [1, 1])
        if children:
            self.assertTrue(restored.story_opening[main.CHAPTER_REPORT_FIELDS[parent]])
        self.assertEqual(restored.wallets, before.wallets)
        self.assertEqual(restored.actor_experience, before.actor_experience)

    def test_tangmen_27040_rejects_reverse_talk_and_preserves_receipts(self):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        flow.start(4)
        path = main.SCHOOL_PATHS[4]
        draft = copy.deepcopy(flow.store.state)
        draft.story_opening.update(quest=27041, bits=0, receipt=[f"{'a' * 32}.{qid:064x}"
            for qid in path[:path.index(27041)] if qid in main.PAID])
        flow.store._commit(draft)
        school = main.SCHOOLS[4]
        flow.session.travel.story_transfer(school['transfer'], school['destination'])
        flow.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        before = copy.deepcopy(flow.store.state)
        saved = flow.store.path.read_bytes()
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(27041, 0, 264)))
        flow.submit(27042, -1)
        flow.submit(27040, -1)
        self.assertEqual(flow.store.state, before)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        for child,index,slot in ((27041,1,264),(27042,0,352)):
            self.assertEqual(flow.store.state.story_opening['quest'], child)
            self.assertIn(quest.EVENT_NOTIFY, map(op, flow.talk(child,index,slot)))
            row = copy.deepcopy(flow.store.state.story_opening)
            self.assertEqual(row['bits'],1)
            self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(child,index,slot)))
            self.assertEqual(flow.store.state.story_opening,row)
            flow.submit(child)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening,flow.store.state.story_opening)
        self.assertEqual(restored.story_opening['quest'],27040)
        self.assertEqual(restored.story_opening['bits'],0)
        self.assertIs(restored.story_opening['tangmen_reported'],True)
        self.assertEqual(restored.story_opening['receipt'],before.story_opening['receipt'])
        self.assertEqual(restored.wallets,before.wallets)
        self.assertEqual(restored.actor_experience,before.actor_experience)

    def test_wudu_36022_rejects_reverse_talk_and_preserves_receipts(self):
        self.check_talk_order(5, 36022, 1, 0)

    def test_shendao_39615_rejects_reverse_talk_and_preserves_receipts(self):
        self.check_talk_order(8, 39615, 0, 1)

    def test_legacy_partial_kills_survive_reload_and_unlock_after_original_talk(self):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        flow.start(5)
        school = main.SCHOOLS[5]
        flow.session.travel.story_transfer(school['transfer'], school['destination'])
        flow.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        path = main.SCHOOL_PATHS[5]
        doc = json.loads(flow.store.path.read_bytes())
        doc['story_opening'].update(quest=36011, bits=6, receipt=[f"{'a' * 32}.{qid:064x}"
            for qid in path[:path.index(36526)] if qid in main.PAID])
        flow.store.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        cold = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual((cold.story_opening['quest'], cold.story_opening['bits'],
                          cold.story_opening['wudu_36011_carry']), (36526, 0, 6))
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        flow.send(0xd47, struct.pack('>III', 10006, 0, 0))
        self.assertEqual(flow.store.state.story_opening, cold.story_opening)
        self.assertEqual(main.active_story_groups(cold.story_opening, 10006), set())
        before = copy.deepcopy(flow.store.state)
        self.assertIn(quest.EVENT_NOTIFY, map(op, flow.talk(36526, 2, 1167)))
        row = copy.deepcopy(flow.store.state.story_opening)
        self.assertEqual(main.school_counts(36526, row['bits']), [1])
        self.assertEqual(row['wudu_36011_carry'], 6)
        self.assertEqual(row['receipt'], before.story_opening['receipt'])
        self.assertEqual(main.active_story_groups(row, 10006), set())
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(36526, 2, 1167)))
        flow.submit(36011, -1)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening, row)
        replies = flow.submit(36526)
        self.assertEqual(replies.count(quest.build_result(quest.ACCEPT_RSP, 36527, 0)), 1)
        row = flow.store.state.story_opening
        self.assertEqual((row['quest'], row['bits']), (36527, 6))
        self.assertEqual(main.school_counts(36527, row['bits']), [1, 1])
        self.assertNotIn('wudu_36011_carry', row)
        self.assertTrue(main.active_story_groups(row, 10006))
        flow.submit(36526, -1)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening, row)
        self.assertEqual(restored.wallets, before.wallets)
        self.assertEqual(restored.actor_experience, before.actor_experience)


if __name__ == '__main__':
    unittest.main()
