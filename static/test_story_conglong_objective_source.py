"""从龙目标定点边界；临时角色/Store检查点，不回放九华或原事件成功。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static import probe_story_conglong_objective_source as probe
from static import test_story_opening as opening
from static.test_career_session_integration import op
from native_purchase_store import PurchaseStore
from native_travel_catalog import tables, transfer_location
import quest_protocol as quest
import story_opening as story


class ConglongObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = probe.build_audit()
        cls.observations = []

    def temporary_flow(self):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.start(10)
        self.assertIn(flow.fixture.root.resolve(), flow.store.path.resolve().parents)
        self.assertEqual(flow.session.active[0].skillbar.root.resolve(), flow.fixture.root.resolve())
        return flow

    def checkpoint(self, flow, stage):
        """只预置隔离检查点及原路径回执；不作为fresh连续流程证据。"""
        path = story.SCHOOL_PATHS[10]
        mid = story.SCHOOL_MAPS[stage]

        def reset():
            state = deepcopy(flow.store.state)
            state.story_opening = dict(quest=stage, since=int(flow.session.calendar.force_quick.clock()), bits=0,
                receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in story.PAID])
            flow.store._commit(state)

        reset()
        if flow.session.travel.location['map_id'] != mid:
            transfer = {10038: 1038, 10034: 1034}[mid]
            flow.session.travel.story_transfer(transfer, transfer_location(tables()[1][transfer]))
            flow.send(0xd47, struct.pack('>III', mid, 0, 0))
        # D47可能在原默认落点自然完成进区；测边界前只重置本隔离检查点。
        reset()
        self.assertEqual(flow.session.npcs.map_id, mid)
        self.assertIsNone(flow.store.state.travel['instance'])
        self.assertIsNone(flow.store.state.travel['pending'])
        return flow.session.calendar.force_quick.story

    def test_exact_source_rows_targets_and_normal_acceptance_path(self):
        report = self.report
        self.assertEqual(report['summary']['differences'], [])
        self.assertEqual(report['summary']['goal_counts'], dict(
            QRT_ENTER_AREA=4, QRT_NPC_TALK=4, QRT_COMPLETE_EVENT=1, QRT_WAIT=1))
        self.assertEqual(report['source']['exact_row_reads'], 3)
        self.assertEqual(report['summary']['kill_objectives'], 0)
        self.assertEqual([r['acceptance']['prerequisites'][probe.FORWARD[0]]
                          for r in report['rows'].values()], [[10], [27], [2601]])
        self.assertEqual(report['scope']['stages'],
            [26000, 27, 26001, 26002, 26003, 26004, 26005, 2601, 25331, 25332, 25333, 25334, 25109])
        self.assertEqual(report['event_boundary']['event'], 18586)
        self.observations.append(dict(test=self._testMethodName, differences=0,
            parent_rows=3, targets=10, kill_objectives=0,
            acceptance='三个已完成前置、25109的13项未完成/5项未接取条件在正式路径入口均满足'))

    def test_original_area_edges_layers_and_duplicate_credit(self):
        flow = self.temporary_flow()
        for stage in (26000, 26001, 26002, 25332):
            with self.subTest(stage=stage):
                runtime = self.checkpoint(flow, stage)
                target, = story.SCHOOL_TARGETS[stage]
                record = next(t for t in self.report['targets'] if t['stage'] == stage)
                area = record['original_area']
                self.assertEqual(area['shape'], 'AREA_SHAPE_CIRCLE')
                for dx, layer in ((area['radius'] + 1, target['layer']),
                                  (area['radius'], target['layer']), (0, target['layer'] + 1)):
                    saved = flow.store.path.read_bytes()
                    with flow.area_sample(area['x'] + dx, area['y'], z=area['z'], layer=layer):
                        self.assertNotIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
                    self.assertEqual(flow.store.state.story_opening['bits'], 0)
                    self.assertEqual(flow.store.path.read_bytes(), saved)
                with flow.area_sample(area['x'] + area['radius'] - 1, area['y'],
                                      z=area['z'], layer=target['layer']):
                    self.assertIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
                    once = deepcopy(flow.store.state.story_opening)
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
                    self.assertEqual(flow.store.state.story_opening, once)
                restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
                self.assertEqual(restored.story_opening, once)
                self.observations.append(dict(test=self._testMethodName, stage=stage,
                    map_id=target['target'], area=target['second'], instance=target['instance'],
                    outside_rejected=True, exact_circle_edge_rejected=True, wrong_layer_rejected=True,
                    inner_edge_credited_once=True, isolated_store_reload_preserved=True))

    def test_npc_template_instance_index_and_original_child_order(self):
        flow = self.temporary_flow()
        for stage, wrong_instance in ((26003, None), (26004, None), (25333, 4), (25334, 122)):
            with self.subTest(stage=stage):
                self.checkpoint(flow, stage)
                target, = story.SCHOOL_TARGETS[stage]
                saved = flow.store.path.read_bytes()
                self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(stage, target['index'] + 1, target['instance'])))
                self.assertEqual(flow.store.path.read_bytes(), saved)
                if wrong_instance is not None:
                    # 另一原NPC在本阶段隐藏，不能使用要求成功打开它的meet夹具。
                    wrong_actor = flow.session.npcs.points[str(wrong_instance)]['actor']
                    rejected = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', stage, wrong_actor, target['index']))
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, rejected))
                    self.assertEqual(flow.store.path.read_bytes(), saved)
                else:
                    actor = flow.meet(target['instance'])
                    point = flow.session.npcs.interaction_point(actor)
                    for field in ('template_id', 'instance_id'):
                        changed = dict(point, **{field: point[field] + 1})
                        with patch.object(flow.session.npcs, 'interaction_point', return_value=changed):
                            rejected = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', stage, actor, target['index']))
                        self.assertNotIn(quest.EVENT_NOTIFY, map(op, rejected))
                        self.assertEqual(flow.store.path.read_bytes(), saved)
                if stage == 26003:
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(26004, 3, target['instance'])))
                    self.assertEqual(flow.store.path.read_bytes(), saved)
                self.assertIn(quest.EVENT_NOTIFY, map(op, flow.talk(stage, target['index'], target['instance'])))
                once = deepcopy(flow.store.state.story_opening)
                self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(stage, target['index'], target['instance'])))
                self.assertEqual(flow.store.state.story_opening, once)
                if stage == 26003:
                    flow.submit(stage)
                    self.assertEqual(flow.store.state.story_opening['quest'], 26004)
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, flow.talk(26003, 2, target['instance'])))
                self.observations.append(dict(test=self._testMethodName, stage=stage,
                    template=target['target'], instance=target['instance'], index=target['index'],
                    wrong_identity_and_index_rejected=True, duplicate_unchanged=True,
                    identity_probe='26003/26004仅替换交互点返回值逐字段反证；25333/25334使用本图另一原NPC'))

    def test_wait_fifteen_seconds_and_isolated_store_reload(self):
        flow = self.temporary_flow()
        runtime = self.checkpoint(flow, 25331)
        quick = flow.session.calendar.force_quick
        since = flow.store.state.story_opening['since']
        saved = flow.store.path.read_bytes()
        flow.submit(25331, -1)
        for elapsed in (0, 14, 14.999):
            with patch.object(quick, 'clock', return_value=since + elapsed):
                self.assertNotIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
            self.assertEqual(flow.store.path.read_bytes(), saved)
        with patch.object(quick, 'clock', return_value=since + 15):
            self.assertIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
        once = deepcopy(flow.store.state.story_opening)
        with patch.object(quick, 'clock', return_value=since + 16):
            self.assertNotIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening, once)
        self.observations.append(dict(test=self._testMethodName, stage=25331, seconds=15,
            elapsed_is_relative_to='正式持久化since字段', below_threshold_rejected=[0, 14, 14.999],
            threshold_credited_once=True, isolated_store_reload_preserved=True,
            clock_probe='仅定点调用school_poll替换quick.clock；创角/login/select/D47使用当前正式时钟'))

    def test_future_accept_cancel_and_event_commit_remain_locked(self):
        flow = self.temporary_flow()
        saved = flow.store.path.read_bytes()
        for parent in (27, 2601, 25109):
            for mid, rsp in ((quest.ACCEPT_REQ, quest.ACCEPT_RSP), (quest.CANCEL_REQ, quest.CANCEL_RSP)):
                packets = flow.send(mid, struct.pack('>IBI', parent, 0, 0))
                self.assertIn(quest.build_result(rsp, parent, -1), packets)
                self.assertEqual(flow.store.path.read_bytes(), saved)
        runtime = self.checkpoint(flow, 26005)
        saved = flow.store.path.read_bytes()
        flow.submit(26005, -1)
        with flow.area_sample(81392, 321831), patch.object(
                flow.session.calendar.force_quick, 'clock', return_value=flow.store.state.story_opening['since'] + 3600):
            self.assertNotIn(quest.EVENT_NOTIFY, map(op, runtime.school_poll(flow.store.state.story_opening)))
        flow.submit(26005, -1)
        self.assertEqual(flow.store.state.story_opening['bits'], 0)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        self.observations.append(dict(test=self._testMethodName, future_parents=[27, 2601, 25109],
            future_accept_and_cancel_rejected=True, event_stage=26005,
            event_commit_without_original_success_rejected=True,
            location_and_elapsed_time_did_not_complete_event=True))


if __name__ == '__main__':
    write = sys.argv[1:2] == ['--write-audit']
    if write:
        methods = sys.argv[2:] or unittest.defaultTestLoader.getTestCaseNames(ConglongObjectiveSourceTests)
        suite = unittest.TestSuite(ConglongObjectiveSourceTests(name) for name in methods)
        started = time.monotonic()
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        report = ConglongObjectiveSourceTests.report
        run = dict(
            command='E:/Python315/python.exe -B static/test_story_conglong_objective_source.py --write-audit'
                    + ((' ' + ' '.join(methods)) if sys.argv[2:] else ''),
            test_case='ConglongObjectiveSourceTests', tests_run=result.testsRun,
            methods=methods, test_source_sha256=probe.digest(Path(__file__).read_bytes()),
            failures=len(result.failures), errors=len(result.errors), successful=result.wasSuccessful(),
            duration_seconds=round(time.monotonic() - started, 3),
            observations=ConglongObjectiveSourceTests.observations,
            failures_detail=[dict(test=test.id(), traceback=text) for test, text in result.failures],
            errors_detail=[dict(test=test.id(), traceback=text) for test, text in result.errors],
            fixture='临时目录/临时角色/正式Session/PurchaseStore；只预置指定目标检查点和路径回执；不回放前缀或战斗',
            full_opening_test_suite_run=False, imported_test_classes_collected=False)
        history = json.loads(probe.OUTPUT.read_bytes())['validation']['focused_test_runs'] if probe.OUTPUT.exists() else []
        report['validation']['focused_test_runs'] = [*history, run]
        report['validation']['focused_tests'] = run
        status = {}
        for attempt in (*history, run):
            failed = [entry['test'] for entry in (*attempt['failures_detail'], *attempt['errors_detail'])]
            for name in attempt['methods']:
                status[name] = not any(name in identity for identity in failed)
        report['validation']['method_status_from_preserved_runs'] = status
        report['validation']['all_five_methods_passed_after_targeted_fixture_recheck'] = (
            len(status) == 5 and all(status.values()))
        assert all(probe.digest((ROOT / name).read_bytes()) == snap['sha256']
                   for name, snap in report['input_snapshots'].items()), '输入并发更新，尚未写入审计'
        with probe.OUTPUT.open('w' if history else 'x', encoding='utf8', newline='\n') as output:
            output.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
        print('audit:', probe.OUTPUT)
        raise SystemExit(not result.wasSuccessful())
    unittest.main()
