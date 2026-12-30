"""少林目标参数短回归；隔离Store，无创角长链或生产数值改写。"""
import copy
from math import prod
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace as NS
import unittest

import quest_protocol as q
import story_opening as main
from native_purchase_store import PurchaseStore
from native_world_npcs import WorldNpcs
from npc_terrain import TerrainBridge
from static import probe_story_shaolin_objective_source as probe


class ShaolinObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = probe.build_report()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.actor = 0x10000000FE006
        self.role = dict(actor_id=self.actor, career=6, level=1)
        self.now = 1000.
        self.clock = lambda: self.now
        self.store = PurchaseStore(Path(self.tmp.name) / 'shaolin-objective.mall.json', self.actor, {})
        manifest = dict(map_id=10034, npcs=[], definitions={})
        included = set()
        for record in self.report['objectives']:
            stage = record['runtime_stage']
            target = next(t for t in main.SCHOOL_TARGETS[stage] if t['index'] == record['source_index'])
            if target['kind'] != 'QRT_NPC_TALK' or target['instance'] in included:
                continue
            included.add(target['instance'])
            manifest['npcs'].append(dict(instance_id=target['instance'], template_id=target['target'],
                position=dict(x=target['x'], y=target['y']), layer=target.get('layer', 0)))
            manifest['definitions'][str(target['target'])] = dict(id=target['target'], name=target['name'],
                level=target['level'], avatar_id=target['avatar'], type=1, selectable=1)
        self.sent = []
        self.terrain = TerrainBridge(self.clock)
        self.terrain.bind(self.sent.append)
        self.world = WorldNpcs(self.role, self.terrain, lambda *a, **kw: None,
                               manifest=manifest, functions=dict(npcs={}), clock=self.clock)
        self.world.scene_ready(10034)
        coordinator = NS(npcs=self.world, scene_ready=True, travel=NS(location=dict(map_id=10034)),
                         movement=NS(moving=False))
        self.quick = NS(c=coordinator, mall=NS(store=self.store, actor=self.actor),
                        role=self.role, clock=self.clock, snapshot=self.snapshot)
        self.story = main.StoryOpening(self.quick)

    def snapshot(self, state):
        accepted, committed = main.rows(state.story_opening, self.role['level'], int(self.clock()))
        return q.build_snapshot(self.actor, int(self.clock()), accepted=accepted, committed=committed)

    def seed(self, stage, bits=0):
        # 只构造本目标的有效前缀，不当作fresh连续证据。
        path = main.SCHOOL_PATHS[6]
        progress = dict(quest=stage, bits=bits, since=1000,
            receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in main.PAID])
        if str(stage) in main.SHARED_STAGES:
            progress['route'] = 6
        main.validate(progress)
        state = copy.deepcopy(self.store.state)
        state.story_opening = progress
        self.store._commit(state)

    def send(self, mid, body):
        request = struct.pack('>IIQQI', 28 + len(body), mid, 1, self.actor, mid) + body
        return self.story.handle(mid, request)

    def place(self, x, y, layer=0):
        self.now += 3
        payload = dict(self.terrain.context, kind='npc_player_sample',
            position=[x, y, 500, layer], physical_position=[x, y, 1000], z_factor=2)
        self.assertTrue(self.terrain.receive(payload))
        for _ in range(3):
            self.world.poll_replies()
            pending = self.sent[:]
            self.sent.clear()
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                result = copy.deepcopy(message['payload'])
                result['kind'] = 'npc_height_result'
                for point in result['points']:
                    point.update(ok=True, physical_z=1000, wire_z=500, z_factor=2)
                self.assertTrue(self.terrain.receive(result))
        self.assertEqual(self.terrain.player_sample(self.world.scene, self.actor, 10034), payload)

    def meet(self, slot):
        point = self.world.points[str(slot)]
        self.place(point['x'], point['y'], point['layer'])
        self.assertIn(point['actor'], self.world.visible)
        body = struct.pack('>Q', point['actor'])
        request = struct.pack('>IIQQI', 28 + len(body), 0xcdc, 1, self.actor, 0xcdc) + body
        self.world.handle_request(0xcdc, request)
        self.assertEqual(self.world.talking, point['actor'])
        return point['actor']

    def test_exact_original_parameters_npc_ids_regions_and_accept_prefix(self):
        self.assertEqual(self.report['parameter_differences'], [])
        self.assertEqual(self.report['source']['verification']['parent_ranges'], 19)
        self.assertTrue(all(p['runtime_prerequisites_satisfied'] for p in self.report['parents']))
        self.assertEqual([(r['runtime_stage'], r['original'][1]) for r in self.report['objectives']
                          if r['original'][0] == 'QRT_WAIT'],
                         [(25214, 25), (25084, 5), (25089, 15), (25091, 15)])

    def test_25201_exact_two_kill_types_and_20_2_caps(self):
        self.seed(25201)
        row = copy.deepcopy(self.store.state.story_opening)
        for mid, point, template in ((10001, 11, 20130018), (10034, 11, 20130019),
                                     (10034, 0, 20130018), (10034, 11, 20130017)):
            main.credit_school_kill(row, mid, point, template)
            self.assertEqual(row['bits'], 0)
        for number in range(1, 21):
            main.credit_school_kill(row, 10034, 11, 20130018)
            self.assertEqual(main.school_counts(25201, row['bits']), [number, 0])
        main.credit_school_kill(row, 10034, 11, 20130018)
        self.assertEqual(main.school_counts(25201, row['bits']), [20, 0])
        leader = next(point for point, value in main.STORY_MOBS[10034].items() if value[0] == 20130019)
        for number in (1, 2):
            main.credit_school_kill(row, 10034, leader, 20130019)
            self.assertEqual(main.school_counts(25201, row['bits']), [20, number])
        main.credit_school_kill(row, 10034, leader, 20130019)
        self.assertEqual(row['bits'], prod(main.SCHOOL_RADICES[25201]) - 1)
        state = copy.deepcopy(self.store.state)
        state.story_opening = row
        self.store._commit(state)
        self.assertEqual(PurchaseStore(self.store.path, self.actor, {}).state.story_opening, row)

    def test_original_area_boundary_and_layer_through_bridge_receive(self):
        for record in self.report['objectives']:
            if record['region'] is None:
                continue
            stage, region = record['runtime_stage'], record['region']
            original = region['geometry']
            self.assertEqual(original['shape'], 'AREA_SHAPE_CIRCLE')
            x, y, radius = original['x'], original['y'], original['radius']
            for offset, layer in ((radius + 1, region['layer']), (radius, region['layer']), (0, 1)):
                with self.subTest(stage=stage, offset=offset, layer=layer):
                    self.seed(stage)
                    self.place(x + offset, y, layer)
                    saved = self.store.path.read_bytes()
                    self.story.school_poll(self.store.state.story_opening)
                    self.assertEqual(self.store.state.story_opening['bits'], 0)
                    self.assertEqual(self.store.path.read_bytes(), saved)
            self.seed(stage)
            self.place(x + radius - 1, y, region['layer'])
            self.story.school_poll(self.store.state.story_opening)
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            saved = self.store.path.read_bytes()
            self.story.school_poll(self.store.state.story_opening)
            self.assertEqual(self.store.path.read_bytes(), saved)

    def test_all_four_original_waits_and_after_gates(self):
        for stage, initial, duration, expected in ((25214, 0, 25, 1), (25084, 3, 5, 7),
                                                   (25089, 0, 15, 1), (25091, 1, 15, 3)):
            with self.subTest(stage=stage):
                self.seed(stage, initial)
                self.now = 1000 + duration - .001
                saved = self.store.path.read_bytes()
                self.story.school_poll(self.store.state.story_opening)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.now = 1000 + duration
                self.story.school_poll(self.store.state.story_opening)
                self.assertEqual(self.store.state.story_opening['bits'], expected)
                saved = self.store.path.read_bytes()
                self.story.school_poll(self.store.state.story_opening)
                self.assertEqual(self.store.path.read_bytes(), saved)
                if initial:
                    self.seed(stage, 0)
                    self.now = 2000
                    self.story.school_poll(self.store.state.story_opening)
                    self.assertEqual(self.store.state.story_opening['bits'], 0)

    def test_npc_template_instance_index_and_original_wait_before_talk(self):
        self.seed(25200)
        wrong = self.meet(42)
        saved = self.store.path.read_bytes()
        packets = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 25200, wrong, 0))
        self.assertNotIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.store.path.read_bytes(), saved)
        correct = self.meet(8)
        self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 25200, correct, 1))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 25200, correct, 0))
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.seed(25089)
        self.now = 1011.999
        actor = self.meet(98)
        self.now = 1014.999
        saved = self.store.path.read_bytes()
        self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 25089, actor, 1))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.now = 1015
        self.story.school_poll(self.store.state.story_opening)
        # 再经正式桥接接收当前样本；没有改WorldNpcs读取结果。
        self.meet(98)
        self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 25089, actor, 1))
        self.assertEqual(self.store.state.story_opening['bits'], 3)

    def test_accept_cannot_skip_original_current_stage_or_reaccept_auto_task(self):
        self.seed(25200)
        for stage in (26, 25070, 25200, 25071, 25075, 25091):
            with self.subTest(stage=stage):
                saved = self.store.path.read_bytes()
                packets = self.send(q.ACCEPT_REQ, struct.pack('>IB', stage, 0))
                self.assertIn(q.build_result(q.ACCEPT_RSP, stage, -1), packets)
                self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
