"""五毒原子桥段盘点及隔离尾段检查点；无生产补丁，不代表fresh链。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_wudu_next_child_inventory'
OBSERVED = {}


def progress(qid, bits=0):
    path = main.SCHOOL_PATHS[5]
    row = dict(quest=qid, bits=bits, since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID])
    if qid in (5414, 5415, 5419, 5661, 5662):
        row['route'] = 5
    return row


class WuduNextSourceTests(unittest.TestCase):
    def test_three_original_groups_and_thirty_parent_byte_ranges(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        parents = []
        with Path(evidence['table']).open('rb') as stream:
            for record in [*evidence['groups'], *evidence['parents']]:
                stream.seek(record['offset'])
                raw = stream.read(record['end_offset'] - record['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
                element = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                if record['kind'] == 'group':
                    ids = [int(n.attrib['dwQuestID']) for n in element.iter('mQuests') if 'dwQuestID' in n.attrib]
                    self.assertEqual(ids, record['parents'])
                    parents.extend(ids)
                else:
                    self.assertEqual(int(element.attrib['dwQuestID']), record['id'])
                    children = [dict(id=int(n.attrib['nID']), indices=[int(i.attrib['v'])
                        for i in n.findall('./vecRequestIndex/vecRequestIndex')])
                        for n in element.findall('./vecQiaoduan/vecQiaoduan')]
                    self.assertEqual(children, record['children'])
        self.assertEqual(len(parents), 24)
        self.assertEqual([10, 23, *parents, 5414, 5415, 5419, 5402], evidence['parent_order'])
        self.assertEqual(sum(len(r['children']) for r in evidence['parents'] if r['id'] in parents), 27)
        self.assertEqual(len(evidence['parents']), 30)

    def test_live_stages_source_order_and_no_unassigned_folded_parent(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        expanded, missing = [], []
        for row in evidence['parents']:
            qid = row['id']
            source_children = [c['id'] for c in row['children']]
            current = list(main.STAGES.get(qid, ()))
            if current != source_children:
                missing.append(qid)
                self.assertEqual(qid, 36020, '出现未分配的原始折叠父任务')
                self.assertEqual(current, [])
            else:
                for child in row['children']:
                    self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[child['id']]], child['indices'])
            expanded.extend([*current, qid])
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(list(path[path.index(10):path.index(5402)+1]), expanded)
        self.assertEqual(set(missing) - {36020}, set())
        self.assertEqual(json.loads((WORK / 'exact_edits.json').read_bytes())['edits'], [])
        OBSERVED['source_inventory'] = dict(parents=30, school_parents=24, school_children=27,
            folded=missing, excluded_frozen=[36020], actionable_folded=[],
            runtime_path_through_reunion=expanded, parent_order=evidence['parent_order'])

    def test_tail_nonchild_parents_keep_original_single_objective(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        rows = {row['id']: row for row in evidence['parents']}
        for qid, kind, target, second in ((36021, 'QRT_COMPLETE_EVENT', 18105, 0),
                (36023, 'QRT_COMPLETE_EVENT', 18106, 0), (36025, 'QRT_ENTER_AREA', 10010, 80122)):
            self.assertEqual(rows[qid]['children'], [])
            self.assertNotIn(qid, main.STAGES)
            self.assertEqual(rows[qid]['requests'], [dict(index=0, kind=kind, target=target, second=second)])
            self.assertEqual([(t['index'], t['kind'], t['target'], t['second'])
                for t in main.SCHOOL_TARGETS[qid]], [(0, kind, target, second)])
        self.assertEqual((main.EVENT_END[36021], main.EVENT_END[36023]), (8198, 3))


class WuduNextStoreTests(unittest.TestCase):
    def test_tail_checkpoint_read_commit_reload_is_identity_without_migration(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        with tempfile.TemporaryDirectory(dir=WORK) as folder:
            path = Path(folder) / 'purchase.json'
            self.assertTrue(path.is_relative_to(WORK))
            actor, policies = 0x10000034fa031, {100: ItemPolicy('normal', 10)}
            def open_store(**kwargs):
                return PurchaseStore(path, actor, policies, initial_wallets={'coin': 123, 'bound_silver': 25},
                    wall_clock=lambda: 1700000000., mono_clock=lambda: 100., **kwargs)
            store = open_store(initial_items=[NormalItem(100, 1, 3, 0)])
            state = copy.deepcopy(store.state)
            state.story_opening = progress(36021)
            store._commit(state)
            store = open_store()
            store._commit(copy.deepcopy(store.state))
            template, stable = json.loads(path.read_bytes()), copy.deepcopy(store.state)
            checked = []
            for qid in (36021, 36023, 36025, 5414, 5415, 5419, 5661, 5662):
                for bits in ((0,) if qid in main.EVENT_END else (0, 1)):
                    with self.subTest(qid=qid, bits=bits):
                        row = progress(qid, bits)
                        self.assertEqual(main.restore_saved_story(row), row)
                        document = copy.deepcopy(template)
                        document['story_opening'] = row
                        path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')
                        raw = path.read_bytes()
                        loaded = open_store()
                        self.assertEqual(loaded.state, replace(stable, story_opening=row))
                        self.assertEqual(path.read_bytes(), raw)
                        loaded._commit(copy.deepcopy(loaded.state))
                        saved = path.read_bytes()
                        self.assertEqual(open_store().state, loaded.state)
                        self.assertEqual(path.read_bytes(), saved)
                        checked.append([qid, bits])
            OBSERVED['store'] = dict(checkpoints=checked, count=len(checked),
                read_only_decode=True, unchanged_assets=True, new_migration=False)


class WuduNextSessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))
        self.flow.start(5)
        self.initial_level = self.flow.session.role['level']

    def cold_reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session, flow.role)
        location = decode_scene(next(p for p in selected if int.from_bytes(p[4:8], 'big') == 0x3fd))
        flow.store = flow.session.active[2].store
        return flow.send(0xd47, struct.pack('>III', location['map_id'], 0, 0))

    def checkpoint(self, qid):
        from native_travel_catalog import tables, transfer_location
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(qid)
        flow.store._commit(state)
        if qid in (36021, 36023):
            school = main.SCHOOLS[5]
            flow.session.travel.story_transfer(school['transfer'], school['destination'])
        else:
            flow.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        flow.send(0xd47, struct.pack('>III', main.SCHOOL_MAPS[qid], 0, 0))
        self.assertIn(q.SNAPSHOT, [int.from_bytes(p[4:8], 'big') for p in self.cold_reload()])
        self.assertEqual(flow.store.state.story_opening, progress(qid))

    def unchanged(self, action):
        store = self.flow.store
        before, raw = copy.deepcopy(store.state), store.path.read_bytes()
        packets = action()
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertNotIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in packets])
        return packets

    def test_unfinished_event_36021_and_36023_reject_without_success_callback(self):
        checked = []
        for qid in (36021, 36023):
            with self.subTest(qid=qid):
                self.checkpoint(qid)
                self.unchanged(lambda: self.flow.submit(qid, -1))
                self.cold_reload()
                self.unchanged(lambda: self.flow.submit(qid, -1))
                self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
                checked.append(qid)
        OBSERVED['session_event_locks'] = dict(quests=checked, rejected_commits=4,
            server_success_injected=False, successful_event_completion_tested=False)

    def test_36025_area_and_hangzhou_talks_to_reunion_survive_cold_reload(self):
        from native_purchase_store import PurchaseStore
        flow = self.flow
        self.checkpoint(36025)
        self.unchanged(lambda: flow.submit(36025, -1))
        story = flow.session.calendar.force_quick.story
        with flow.area_sample(137680, 85739, 10082, 1):
            self.unchanged(story.poll)
        with flow.area_sample(137680, 85739, 10082):
            self.assertIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in story.poll()])
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        self.cold_reload()
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        flow.submit(36025)
        completed = [36025]
        for qid, slot in ((5414, 14285), (5415, 10644), (5419, 14164), (5661, 14344), (5662, 11562)):
            self.assertEqual(flow.store.state.story_opening['quest'], qid)
            self.unchanged(lambda: flow.submit(qid, -1))
            index = main.SCHOOL_TARGETS[qid][0]['index']
            self.assertIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in flow.talk(qid, index, slot)])
            flow.submit(qid)
            completed.append(qid)
        self.assertEqual(flow.store.state.story_opening['quest'], 5402)
        flow.submit(5402)
        completed.append(5402)
        self.assertEqual((flow.store.state.story_opening['quest'], flow.store.state.story_opening['route']), (5607, 5))
        self.assertEqual(sum(i.template_id == 10901020 for i in flow.store.state.items), 1)
        saved = copy.deepcopy(flow.store.state)
        self.assertEqual(PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state.story_opening,
            saved.story_opening)
        self.cold_reload()
        for field in ('story_opening', 'items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, field), getattr(saved, field))
        self.unchanged(lambda: flow.submit(5402, -1))
        OBSERVED['session_tail'] = dict(checkpoint=36025, initially_level=self.initial_level,
            completed=completed, current_quest=5607, route=5, cold_reload=True,
            fresh_story_chain=False, position_fixture=True, damage_hp_adjusted=False)


if __name__ == '__main__':
    unittest.main()
