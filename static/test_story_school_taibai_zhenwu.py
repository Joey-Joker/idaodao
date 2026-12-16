"""太白、真武开场的位面转场边界回归，使用内存状态与临时角色存档。"""
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from native_travel import Travel
from story_places import CLOUD_LANDING, ZHENWU_CLOUDS
from story_zhenwu import ZhenwuClouds


class CloudDungeon:
    def __init__(self):
        self.now = 100.0
        self.clock = lambda: self.now
        self.boss = None
        self.dungeon_units = {}
        from native_travel_catalog import tables, transfer_location
        self.source = source = transfer_location(tables()[1][ZHENWU_CLOUDS.entrance])
        origin = dict(source, map_id=10007)
        context = dict(id=1, map_id=13701, plane_id=ZHENWU_CLOUDS.plane,
                       origin=origin, location=source, created=1, phase='active',
                       session='test', hp={}, dead=[], casts=[])
        state = SimpleNamespace(story_opening=dict(quest=30609, bits=1),
                                travel=dict(instance=context, location=origin,
                                            pending=None, history={}),
                                powers={0: (100, 100)}, wallets={}, gm_history={})
        self.store = SimpleNamespace(state=state)
        self.store._commit = lambda proposed: setattr(self.store, 'state', proposed)
        travel = Travel.__new__(Travel)
        travel.mall = SimpleNamespace(store=self.store, actor=1)
        travel.actor = 1
        travel.clock = self.clock
        travel.location = copy.deepcopy(source)
        travel.deadline = None
        travel.terrain = None
        travel.begin_scene = lambda target, **kw: [b'load'] if kw.get('prepare') else []
        travel.emit = Mock()
        travel._commit = lambda proposed, label: self.store._commit(proposed)
        slots = (*ZhenwuClouds.disciples, 433, 442)
        world = SimpleNamespace(points={str(s): dict(actor=s) for s in slots}, visible={433})
        self.c = SimpleNamespace(travel=travel, npcs=world, profile={'_role_gender': 0},
                                 instances=SimpleNamespace(_leave=Mock(return_value=[b'exit'])))

    @property
    def context(self):
        return self.store.state.travel['instance']

    @property
    def instance(self):
        return self.context['id']


class SchoolTerrain:
    def __init__(self):
        from static.world_mobs.test_world_mob_runtime import Terrain
        self.base = Terrain()
        self.calls = self.base.calls
        self.results = self.base.results
        self.waiting = {}
        self.pos = self.base.pos

    def activate(self, *args):
        self.base.activate(*args)

    def player_sample(self, *args):
        x, y, z, layer = self.pos
        return dict(position=(x, y, round(z/2), layer),
                    physical_position=(x, y, z), z_factor=2)

    def request(self, scene, owner, mid, points, z, *, reply_deadline=None):
        key = self.base.request(scene, owner, mid, points, z)
        self.waiting[key] = scene, points, z
        return key

    def take(self, key):
        answer = self.base.take(key)
        if answer is not None:
            self.waiting.pop(key)
        return answer

    def cancel_height(self, key):
        self.waiting.pop(key, None)
        self.results.pop(key, None)

    def complete(self):
        for key, (scene, points, z) in self.waiting.items():
            self.results[key] = dict(scene=scene, points=[dict(point, ok=True,
                physical_z=round(z*2), wire_z=z, z_factor=2) for point in points])


class SchoolDialogueCommitTests(unittest.TestCase):
    def make_event(self, event_type, spec, bits):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import PurchaseStore
        from story_dialogue import SceneDialogue
        from story_opening import PAID, story_path
        from story_places import BY_QUEST

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = PurchaseStore(Path(temporary.name)/'school.json', 1001, {},
                              initial_powers={0: (100, 100), 1: (500, 500), 4: (0, 1000)})
        state = copy.deepcopy(store.state)
        path = story_path(spec.quest)
        state.story_opening = dict(quest=spec.quest, since=1000, bits=bits,
            receipt=[f"{'a'*32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in PAID])
        mid = BY_QUEST[spec.quest][0]
        origin = dict(map_id=10009 if spec.quest in (3606, 3612) else 10007,
                      x=0, y=0, z=0, layer=0, direction=0.0)
        state.travel['instance'] = dict(id=1, map_id=mid, plane_id=spec.plane,
            origin=origin, location=dict(origin, map_id=mid), created=1, phase='active',
            session='test', hp={}, dead=[], casts=[])
        store._commit(state)
        world = SimpleNamespace(talking=84)
        dungeon = SimpleNamespace(store=store, now=100.0, index=0, instance=1,
            rows=[dict(position=dict(x=0, y=0)) for _ in range(54)],
            effect=SimpleNamespace(powers=copy.deepcopy(state.powers)),
            c=SimpleNamespace(npcs=world, active=[SimpleNamespace(learn_packet=b'learn')],
                              instances=SimpleNamespace(_leave=Mock(return_value=[b'exit']))))
        dungeon.clock = lambda: dungeon.now
        event = event_type.__new__(event_type)
        SceneDialogue.__init__(event, dungeon, spec)
        event.wave = SimpleNamespace(cleanup=lambda: [])
        event.announced = bits
        event.hint_step = None
        self.assertEqual(event.dialogue([(2, [b'final-cue'])]), [b'final-cue'])
        return dungeon, event

    def check_failed_commit(self, dungeon, event):
        from native_purchase_store import PurchaseStore

        store = dungeon.store
        deadline = event.next_line
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            dungeon.now = deadline-.01
            self.assertEqual(event.poll(lambda: []), [])
        commit.assert_not_called()
        dungeon.now = deadline
        saved = store.path.read_bytes()
        state = copy.deepcopy(store.state)
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('school story save failed')) as write:
            with self.assertRaisesRegex(OSError, 'school story save failed'):
                event.poll(lambda: [])
        write.assert_called_once()
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state, state)
        self.assertEqual(dungeon.c.npcs.talking, 84)
        self.assertFalse(event.lines)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state.story_opening,
                         state.story_opening)
        self.assertEqual(event.next_line, deadline)

    def test_dialogue_save_failure_retries_without_replay(self):
        from native_purchase_store import PurchaseStore
        from story_places import (TAIBAI_TRIAL, SWORD_POND, ZHENWU_DOJO, SHANHAI_LIBRARY,
                                  CHANGSHENG_DUEL, LIU_CHASE, SWORD_ASSEMBLY, TIANDI_LESSON)
        from story_taibai import SwordTrial
        from story_taibai_pond import SwordPond
        from story_zhenwu import (ZhenwuDojo, ShanhaiLibrary, ChangshengDuel,
                                  LiuChase, SwordAssembly)
        from story_zhenwu_lesson import TiandiLesson

        cases = ((SwordTrial, TAIBAI_TRIAL, (0, 23)), (SwordPond, SWORD_POND, (0, 55)),
                 (ShanhaiLibrary, SHANHAI_LIBRARY, (2, 4)),
                 (ChangshengDuel, CHANGSHENG_DUEL, (0, 3)), (LiuChase, LIU_CHASE, (0, 5)),
                 (SwordAssembly, SWORD_ASSEMBLY, (0, 4)),
                 (TiandiLesson, TIANDI_LESSON, (0, 63, 88)),
                 (ZhenwuDojo, ZHENWU_DOJO, (25,)))
        for event_type, spec, steps in cases:
            for bits in steps:
                with self.subTest(event=event_type.__name__, bits=bits):
                    dungeon, event = self.make_event(event_type, spec, bits)
                    self.check_failed_commit(dungeon, event)
                    with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                        event.poll(lambda: [])
                    replay.assert_not_called()
                    self.assertEqual((event.step, event.next_line), (bits+1, 0))
                    self.assertIsNone(dungeon.c.npcs.talking)
                    cold = PurchaseStore(dungeon.store.path, dungeon.store.actor, dungeon.store.policies)
                    self.assertEqual(cold.state.story_opening['bits'], bits+1)
                    self.assertEqual(cold.state.travel['instance']['phase'],
                                     'complete' if bits+1 == spec.done else 'active')
                    if bits+1 == spec.done:
                        self.assertEqual(event.poll(lambda: []), [b'exit'])
                        dungeon.c.instances._leave.assert_called_once()

    def test_training_save_failure_retries_before_learning_packet(self):
        from native_purchase_store import PurchaseStore
        from story_places import SWORD_POND, TIANDI_LESSON
        from story_taibai_pond import SwordPond
        from story_zhenwu_lesson import TiandiLesson

        for event_type, spec, bits in ((SwordPond, SWORD_POND, 23),
                                       (TiandiLesson, TIANDI_LESSON, 1)):
            with self.subTest(event=event_type.__name__):
                dungeon, event = self.make_event(event_type, spec, bits)
                self.check_failed_commit(dungeon, event)
                self.assertEqual(dungeon.effect.powers[4], (0, 1000))
                with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                    packets = event.poll(lambda: [])
                replay.assert_not_called()
                self.assertEqual((event.step, event.next_line), (bits+1, 0))
                self.assertEqual(packets.count(b'learn'), 1)
                self.assertEqual(dungeon.effect.powers[4], (500, 1000))
                cold = PurchaseStore(dungeon.store.path, dungeon.store.actor, dungeon.store.policies)
                self.assertEqual(cold.state.story_opening['bits'], bits+1)
                self.assertEqual(cold.state.powers[4], dungeon.effect.powers[4])
                with patch.object(dungeon.store, '_commit', wraps=dungeon.store._commit) as commit:
                    self.assertNotIn(b'learn', event.poll(lambda: []))
                commit.assert_not_called()


class CloudTransitionTests(unittest.TestCase):
    def setUp(self):
        self.d = CloudDungeon()
        self.event = ZhenwuClouds(self.d, ZHENWU_CLOUDS)

    def fly(self):
        packets = self.event.poll()
        while self.event.next_line:
            self.d.now = self.event.next_line
            packets += self.event.poll()
        self.assertEqual(self.event.step, 2)
        self.assertEqual(packets.count(b'load'), 1)
        return self.d.c.travel

    def test_landing_reservation_saves_destination(self):
        travel = self.fly()
        self.assertEqual(self.d.context['location'], CLOUD_LANDING)
        self.assertEqual(self.d.store.state.travel['pending']['previous_instance']['location'], self.d.source)
        self.assertEqual(travel.location, CLOUD_LANDING)
        self.assertEqual(self.event.poll(), [])

    def test_landing_timeout_retries_before_disciple_dialogue(self):
        travel = self.fly()
        first = self.d.store.state.travel['pending']['token']
        self.d.now = travel.deadline + 1
        self.assertEqual(travel.poll_replies(), [b'load'])
        self.assertEqual(self.d.store.state.travel['history'][first], 'refunded')
        self.assertEqual(self.d.context['location'], self.d.source)
        self.assertEqual(self.event.step, 2)
        travel.loaded(13701, 'source-reloaded')
        self.event = ZhenwuClouds(self.d, ZHENWU_CLOUDS)
        self.assertEqual(self.event.poll(), [b'load'])
        retry = self.d.store.state.travel['pending']['token']
        self.assertNotEqual(retry, first)
        self.assertEqual(self.d.context['location'], CLOUD_LANDING)
        self.assertEqual(self.event.poll(), [])
        travel.loaded(13701, 'landing-loaded')
        self.d.context['location'].update(x=CLOUD_LANDING['x']+50, y=CLOUD_LANDING['y']-50,
                                          z=48000, direction=1.25)
        self.event = ZhenwuClouds(self.d, ZHENWU_CLOUDS)
        self.d.c.npcs.visible = {*ZhenwuClouds.disciples, 442}
        self.assertIn(self.event.cue(3059), self.event.poll())
        while self.event.next_line:
            self.d.now = self.event.next_line
            self.event.poll()
        self.assertEqual((self.event.step, self.d.context['phase']), (3, 'complete'))
        self.assertEqual(self.event.poll(), [b'exit'])
        self.assertEqual(self.d.store.state.travel['history'][retry], 'complete')


class AltarLandingTests(unittest.TestCase):
    def setUp(self):
        from story_places import ALTAR_BATTLE, ALTAR_SUMMIT
        from story_taibai_pavilion import AltarBattle
        self.d = CloudDungeon()
        self.d.store.state.story_opening.update(quest=3624, bits=7)
        self.d.context.update(map_id=10504, plane_id=ALTAR_BATTLE.plane,
                              location=dict(ALTAR_SUMMIT, x=ALTAR_SUMMIT['x']+50,
                                            y=ALTAR_SUMMIT['y']-50, z=48000, direction=1.25))
        self.d.c.npcs.points = {str(s): dict(actor=s) for s in (373, 374)}
        self.d.c.npcs.visible = {373, 374}
        self.event = AltarBattle(self.d, ALTAR_BATTLE)

    def test_terrain_height_and_facing_do_not_restart_summit_transfer(self):
        packets = self.event.poll(lambda: self.fail('祭坛对白阶段不应进入战斗'))
        self.assertIn(self.event.cue(81129), packets)
        self.assertNotIn(b'load', packets)
        self.assertIsNone(self.d.store.state.travel['pending'])
        while self.event.next_line:
            self.d.now = self.event.next_line
            self.event.poll(lambda: self.fail('祭坛对白阶段不应进入战斗'))
        self.assertEqual(self.event.step, 8)

    def test_source_and_wrong_layer_still_transfer(self):
        from story_places import ALTAR_SUMMIT
        for location in (dict(map_id=10504, x=315777, y=291522, z=48000, layer=0, direction=0.0),
                         dict(ALTAR_SUMMIT, layer=1)):
            with self.subTest(location=location):
                self.setUp()
                self.d.context['location'] = location
                self.d.c.travel.location = copy.deepcopy(location)
                self.assertEqual(self.event.poll(lambda: []), [b'load'])
                self.assertEqual(self.d.context['location'], ALTAR_SUMMIT)
                self.assertEqual(self.event.poll(lambda: []), [])


class SchoolTransitionProtocolTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.case = opening.OpeningTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_cloud_timeout_resumes_and_commits_next_quest(self):
        import json
        import struct
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock
        from native_dungeon_runtime import MAPS, POLICY
        from native_travel_catalog import tables, transfer_location
        from story_opening import PAID, story_path
        c = self.case
        (c.fixture.root/'offline_dungeon_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))))
        c.start(0)
        path = story_path(30609)
        state = copy.deepcopy(c.store.state)
        state.story_opening.update(quest=30609, bits=0,
            receipt=[f"{'a'*32}.{i:064x}" for i in path[:path.index(30609)] if i in PAID])
        c.store._commit(state)
        travel = c.session.travel
        travel.story_transfer(16050, transfer_location(tables()[1][16050]))
        load = lambda mid: c.send(0xd47, struct.pack('>III', mid, 0, 0))
        load(10007)
        d = c.session.dungeon
        d.clock = clock = Clock()
        guide = c.meet(7, [1011800500])
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1011800501, 0))))
        load(13701)
        guide = c.meet(433, [1011806500])
        c.send(0x151a, struct.pack('>QiI', guide, 1011806501, 0))
        event = d.school_event
        packets = d.poll_replies()
        while event.next_line:
            clock.now = event.next_line
            packets += d.poll_replies()
        self.assertIn(0x3fd, map(op, packets))
        first = c.store.state.travel['pending']['token']
        with patch.object(travel, 'clock', return_value=travel.deadline+1):
            self.assertIn(0x3fd, map(op, travel.poll_replies()))
        self.assertEqual(c.store.state.travel['history'][first], 'refunded')
        load(13701)
        self.assertEqual(d.school_event.step, 2)
        self.assertIn(0x3fd, map(op, d.poll_replies()))
        self.assertEqual(c.store.state.travel['instance']['location'], CLOUD_LANDING)
        load(13701)
        world = c.session.npcs
        world.position = CLOUD_LANDING['x'], CLOUD_LANDING['y'], 500, 0
        world.visible.update(p['actor'] for _, p in world._nearby())
        event = d.school_event
        self.assertIn(event.cue(3059), d.poll_replies())
        while event.next_line:
            clock.now = event.next_line
            d.poll_replies()
        self.assertEqual(event.step, ZHENWU_CLOUDS.done)
        self.assertIn(0x3fd, map(op, d.poll_replies()))
        load(10007)
        c.submit(30609)
        self.assertEqual(c.store.state.story_opening['quest'], 30610)

    def test_altar_ground_save_keeps_summit_dialogue(self):
        import struct
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock
        from story_places import ALTAR_SUMMIT
        c = self.case
        c.prepare_taibai_story(3624)
        state = copy.deepcopy(c.store.state)
        state.story_opening['bits'] = 7
        c.store._commit(state)
        world = c.session.npcs
        world.position = 315991, 290856, 500, 0
        with patch.object(world, '_refresh_native_position',
                          return_value=dict(physical_position=(315991, 290856, 34743))):
            self.assertIn(0x3fd, map(op, c.session.calendar.force_quick.story.poll()))
        c.send(0xd47, struct.pack('>III', 10504, 0, 0))
        d = c.session.dungeon
        d.clock = clock = Clock()
        travel = c.session.travel
        pos = ALTAR_SUMMIT['x']+50, ALTAR_SUMMIT['y']-50, 24000, 0
        sample = dict(position=pos, physical_position=(*pos[:2], 48000))
        terrain = SimpleNamespace(player_sample=lambda *_: sample)
        travel.ground_pending = True
        travel.height_request = None
        travel.ground = dict(x=pos[0], y=pos[1], physical_z=48000)
        with patch.object(travel, 'terrain', terrain):
            travel.poll_replies()
        self.assertEqual(tuple(c.store.state.travel['instance']['location'][k]
                               for k in ('x', 'y', 'z', 'layer')), pos)
        world.position = pos
        world.visible.update(p['actor'] for _, p in world._nearby())
        event = d.school_event
        self.assertIn(event.cue(81129), d.poll_replies())
        self.assertIsNone(c.store.state.travel['pending'])
        while event.next_line:
            clock.now = event.next_line
            d.poll_replies()
        self.assertEqual(event.step, 8)


class SchoolTailPrerequisiteTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.case = OpeningTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def check_qinchuan_exit(self, career):
        from story_opening import EVENT_END, rows
        c = self.case
        c.late_story_fixture(18028, career, 5010)
        c.late_story_load(10009)
        state = copy.deepcopy(c.store.state)
        state.story_opening['bits'] = EVENT_END[18028]
        c.store._commit(state)
        c.submit(18028)
        # 原任务前置：18028 → 18399（80级）→ 18355（封印6）→ 18029。
        self.assertEqual(c.store.state.story_opening['quest'], 18399)
        self.assertEqual(c.store.state.story_opening['route'], career)
        accepted, done = rows(c.store.state.story_opening, c.session.role['level'],
                              c.session.calendar.force_quick.clock())
        self.assertIn(18399, {row.quest_id for row in accepted})
        self.assertNotIn(18355, done)
        self.assertNotIn(18029, done)

    def test_taibai_qinchuan_exit_keeps_original_level_prerequisites(self):
        self.check_qinchuan_exit(1)

    def test_zhenwu_qinchuan_exit_keeps_original_level_prerequisites(self):
        self.check_qinchuan_exit(0)


class FreshOpeningSourceTests(unittest.TestCase):
    def test_original_creation_school_prerequisites_and_convergence(self):
        import hashlib
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        audit = json.loads((root/'static/story_taibai_zhenwu_fresh_chain_audit.json').read_text('utf8'))
        quests = audit['source']['quests']
        with Path(audit['source']['table']).open('rb') as stream:
            for row in quests.values():
                stream.seek(row['offset'])
                self.assertEqual(hashlib.sha256(stream.read(row['end_offset']-row['offset'])).hexdigest(),
                                 row['sha256'], row['quest'])
        self.assertEqual(quests['65534']['prerequisites'], [])
        for previous, following in ((65534, 65533), (65533, 1), (1, 2), (2, 3), (10, 11), (10, 15)):
            self.assertIn(dict(field='dwForwardQuestsIdArray', quest=previous),
                          quests[str(following)]['prerequisites'])
        self.assertEqual([child['quest'] for child in quests['1']['children']], [31, 32])
        target, = quests['2']['requests']
        self.assertEqual((target['attributes']['enumGoal'], target['attributes']['dwGoalParam1']),
                         ('QRT_COMPLETE_EVENT', '10200'))
        schools = json.loads((root/'static/story_school_openings.json').read_text('utf8'))
        for career, last in (('1', 3628), ('0', 30630)):
            school = schools[career]
            parents = (school['quest'], school['first'], *school['following'])
            for previous, following in zip(parents, parents[1:]):
                self.assertIn(dict(field='dwForwardQuestsIdArray', quest=previous),
                              quests[str(following)]['prerequisites'])
            self.assertEqual(parents[-1], last)
            self.assertIn(dict(field='dwAnyForwardQuestsIdArray', quest=last),
                          quests['5414']['prerequisites'])


class FreshOpeningChainTests(unittest.TestCase):
    """新角色连续回放；仅模拟桥接物理输入，不写任务或养成检查点。"""

    def setUp(self):
        import gc
        import shutil
        from pathlib import Path
        from npc_terrain import TerrainBridge
        from static import test_career_session_integration as fixture
        from static.world_mobs.test_world_mob_runtime import Clock

        self.fixture = fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.addCleanup(gc.collect)
        for filename in ('offline_dungeon_rules.json', 'offline_world_mob_rules.json'):
            shutil.copyfile(Path(__file__).resolve().parents[1]/filename,
                            self.fixture.root/filename)
        self.clock = Clock()
        self.terrain = TerrainBridge(clock=self.clock)
        self.terrain.bind(self.bridge_reply)
        self.flow = 0
        self.fresh_session()

    def bridge_reply(self, message):
        if message['type'] == 'npc_height_query':
            query = message['payload']
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result',
                points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for point in query['points']])))

    def fresh_session(self):
        from career_session import create_career_handlers
        from static.test_career_session_integration import CANDIDATE, partner_record_projection

        self.session = self.fixture.session = create_career_handlers(
            CANDIDATE, lambda *a, **kw: self.fixture.events.append((a, kw)),
            terrain=self.terrain, partner_record_projection=partner_record_projection)[0]
        self.fixture.login(self.session)
        self.addCleanup(self.session.close)

    @property
    def store(self):
        return self.session.active[2].store

    def send(self, mid, body):
        from static.test_career_session_integration import partner_request
        return self.session.handle_request(mid, partner_request(mid, self.role['actor_id'], body))

    def load(self, mid):
        import struct
        import time
        self.clock.now = max(self.clock.now, time.monotonic())
        skills = self.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.session.dungeon.clock = self.session.npcs.clock = self.session.travel.clock = self.clock
        self.session.world_mobs.clock = self.clock
        packets = self.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.assertEqual(self.session.npcs.map_id, mid)
        self.assertTrue(self.session.scene_ready)
        return packets

    def sample(self, x, y, z=1000, layer=0):
        self.assertTrue(self.terrain.receive(dict(self.terrain.context,
            kind='npc_player_sample', position=[x, y, int(z/2), layer],
            physical_position=[x, y, z], z_factor=2)))

    def meet(self, slot):
        import struct
        from static.test_career_session_integration import op
        world = self.session.npcs
        point = world.points[str(slot)]
        self.clock.now = max(self.clock.now + 1, world.retry_at)
        self.sample(point['x'], point['y'], layer=point['layer'])
        for _ in range(3):
            world.poll_replies()
        self.assertIn(point['actor'], world.visible)
        packets = self.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertIn(0xce5, map(op, packets))
        self.assertEqual(world.talking, point['actor'])
        return point['actor']

    def talk(self, qid, index, slot):
        import struct
        import quest_protocol as q
        return self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, self.meet(slot), index))

    def submit(self, qid, expected=0):
        import struct
        import quest_protocol as q
        from static.test_career_session_integration import op
        packets = self.send(q.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))
        reply, = [packet for packet in packets if op(packet) == q.COMMIT_RSP]
        self.assertEqual(struct.unpack_from('>Ii', reply, 12), (qid, expected))
        return packets

    def reload(self, mid):
        from native_purchase_store import PurchaseStore
        before = copy.deepcopy(self.store.state)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                       self.store.policies).state, before)
        self.session.close()
        self.fresh_session()
        self.fixture.select(self.session, self.role)
        self.role = self.session.role
        self.load(mid)
        self.assertEqual(self.store.state.story_opening, before.story_opening)
        self.assertEqual(self.store.state.actor_experience, before.actor_experience)
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertEqual(self.store.state.items, before.items)
        self.assertEqual(self.store.state.equipped, before.equipped)

    def fight_story_enemies(self, career, count, prior, finished, *, max_casts=120):
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import position, target
        from static.world_mobs.test_world_mob_runtime import request

        dungeon = self.session.dungeon
        self.assertEqual(len(dungeon.rows), count)
        while len(dungeon.context['dead']) < count:
            index = next(i for i, row in enumerate(dungeon.rows)
                         if actor_id(dungeon.instance, row['boss_id']) not in dungeon.context['dead'])
            row = dungeon.rows[index]
            actor = actor_id(dungeon.instance, row['boss_id'])
            before = len(dungeon.context['dead'])
            self.clock.now += 4
            self.sample(row['position']['x']-40, row['position']['y'], layer=row['position']['layer'])
            for _ in range(3):
                dungeon.poll_replies()
            enemy = target(dungeon, actor)
            self.assertIsNotNone(enemy, (index, dungeon.index, dungeon.pending_height))
            self.assertEqual(enemy['row']['boss_id'], row['boss_id'])
            self.assertEqual(enemy['hp'][1], row['max_hp'])
            self.assertGreater(enemy['hp'][0], 0)
            for _ in range(max_casts):
                physical, _ = position(enemy, self.clock())
                self.sample(round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3])
                self.flow += 1
                self.session.handle_request(0x172, request(ROOTS[career], self.flow,
                    enemy['actor'], actor=self.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    self.sample(round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3])
                    dungeon.accepted(self.session.active[0].poll_replies())
                    dungeon.poll_replies()
                if actor in dungeon.context['dead']:
                    break
            self.assertIn(actor, dungeon.context['dead'],
                          (index, self.session.active[0].entry_skills.last_result))
            self.assertEqual(dungeon.context['hp'][str(actor)][0], 0)
            self.assertGreater(len(dungeon.context['dead']), before)
            self.assertEqual(self.store.state.story_opening['bits'],
                             finished if len(dungeon.context['dead']) == count else prior)
            if index in (0, 9, 18, count-1):
                print(f'opening career={career} map={dungeon.context["map_id"]} defeated={index+1}/{count} casts={self.flow} '
                      f'level={self.session.role["level"]} hp={self.store.state.powers[0][0]}', flush=True)

    def check_fresh_bamboo(self, career, *, reconnect=True):
        import struct
        from static.test_career_session_integration import op
        from story_opening import rows

        self.role = self.fixture.create(career)
        self.assertEqual((self.role['level'], self.role['map_id']), (1, 10001))
        self.fixture.select(self.session, self.role)
        self.load(10001)
        self.assertEqual(self.store.state.story_opening['quest'], 31)
        accepted, committed = rows(self.store.state.story_opening, 1,
                                   self.session.calendar.force_quick.clock())
        self.assertEqual({row.quest_id for row in accepted}, {1, 31})
        self.assertFalse(committed)
        self.assertFalse(self.store.state.story_opening['receipt'])
        self.submit(31, -1)
        self.submit(32, -1)
        self.submit(2, -1)
        self.talk(31, 0, 927)
        self.submit(31)
        self.talk(32, 1, 136)
        self.submit(32, -1)
        self.talk(32, 2, 143)
        self.submit(32)
        silver = self.store.state.wallets.get('bound_silver', 0)
        self.submit(1)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 20)
        self.assertEqual(self.store.state.actor_experience['current'], 15)
        self.assertEqual(self.store.state.story_opening['quest'], 2)
        print(f'fresh career={career} completed=31,32,1 level={self.session.role["level"]}', flush=True)
        if reconnect:
            self.reload(10001)
        self.submit(1, -1)
        self.submit(2, -1)
        guide = self.meet(117)
        self.assertIn(0x3fd, map(op, self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
        self.load(10042)
        dungeon = self.session.dungeon
        self.assertEqual(len(dungeon.rows), 39)
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.fight_story_enemies(career, 39, 0, 1)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.clock.now += 4
        self.sample(267459, 338129)
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = dungeon.return_at
        self.sample(267459, 338129)
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        self.load(10001)
        self.submit(2)
        self.submit(2, -1)
        self.assertEqual(self.store.state.story_opening['quest'], 3)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 65)
        self.assertEqual(self.store.state.actor_experience['current'], 50)
        if reconnect:
            self.reload(10001)
        self.submit(2, -1)

    def check_fresh_water_pavilion(self, *, reconnect=True):
        self.check_fresh_bamboo(1, reconnect=reconnect)
        self.continue_water_pavilion(1, reconnect=reconnect)

    def continue_water_pavilion(self, career, *, reconnect=True):
        import quest_protocol as q
        from intro_protocol import build_generic_event
        from static.test_career_session_integration import op

        self.submit(3, -1)
        self.submit(4, -1)
        self.assertEqual(self.session.npcs.points['146']['template_id'], 10101027)
        self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(3, 0, 146)))
        silver = self.store.state.wallets['bound_silver']
        self.submit(3)
        self.submit(3, -1)
        self.assertEqual(self.store.state.story_opening['quest'], 4)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 65)
        self.assertEqual(self.store.state.actor_experience['current'], 100)
        weapon, = [item for item in self.store.state.items if item.template_id == {1:6101002, 0:6501002}[career]]
        self.assertEqual(weapon.flags, 1)
        print(f'opening career={career} completed=3 next=4 level={self.session.role["level"]}', flush=True)
        self.submit(4, -1)
        self.sample(270300, 329300)
        self.assertIn(0x3fd, map(op, self.session.calendar.force_quick.story.poll()))
        self.assertEqual(self.store.state.travel['instance']['map_id'], 10041)
        intro = build_generic_event(0, 10210, 547534)
        self.assertIn(intro, self.load(10041))
        dungeon = self.session.dungeon
        self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10100, 26))
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.assertIsNone(dungeon.boss)
        self.assertIsNone(self.store.state.travel['pending'])
        self.meet(237)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.assertEqual(self.session.npcs.points['238']['template_id'], 10101031)
        self.meet(238)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.submit(4, -1)
        self.fight_story_enemies(career, 26, 1, 2)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.submit(4, -1)
        self.sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.assertEqual(self.session.npcs.points['237']['template_id'], 10101018)
        self.meet(237)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.submit(4, -1)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            self.sample(x, y, layer=layer)
            dungeon.poll_replies()
            self.assertEqual(self.store.state.story_opening['bits'], 3)
            self.assertIsNone(self.store.state.travel['pending'])
        self.sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        pending = self.store.state.travel['pending']
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(len(pending['previous_instance']['dead']), 26)
        self.load(10001)
        self.submit(4)
        self.submit(4, -1)
        self.assertEqual(self.store.state.story_opening['quest'], 17)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 65 + 90)
        self.assertEqual(self.store.state.actor_experience['current'], 170)
        armor, = [item for item in self.store.state.items if item.template_id == 6005001]
        self.assertEqual(armor.flags, 1)
        medicine, = [item for item in self.store.state.items if item.template_id == 2002013]
        self.assertEqual((medicine.count, medicine.flags), (5, 1))
        if reconnect:
            self.reload(10001)
        self.submit(3, -1)
        self.submit(4, -1)
        print(f'opening career={career} completed=4 next=17 casts={self.flow} '
              f'level={self.session.role["level"]} silver={self.store.state.wallets["bound_silver"]} '
              f'experience={self.store.state.actor_experience["current"]}', flush=True)

    def test_taibai_created_role_through_water_pavilion(self):
        self.check_fresh_water_pavilion()

    def test_taibai_created_role_through_jiuhua_quest10(self):
        session = self.session
        self.check_fresh_water_pavilion(reconnect=False)
        self.assertIs(self.session, session)
        self.continue_jiuhua_to10(1)

    def continue_jiuhua_to10(self, career):
        import struct
        import quest_protocol as q
        from native_basic_attacks import ROOTS
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import JIUHUA, STORY_MOBS, rows, reward_tokens

        session = self.session
        store, actor = self.store, self.role['actor_id']
        story = session.calendar.force_quick.story
        print(f'opening career={career} continuous_session actor={actor} store={store.path}', flush=True)
        self.submit(17, -1)
        for x, y, layer in ((291800, 307900, 0), (288704, 309469, 1)):
            self.sample(x, y, layer=layer)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
        self.sample(288704, 309469)
        self.assertIn(q.EVENT_NOTIFY, map(op, story.poll()))
        self.submit(17)
        self.submit(18, -1)
        self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(18, 1, 133)))
        self.submit(18)
        self.assertEqual(store.state.story_opening['quest'], 19)
        self.submit(19, -1)
        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        public_deaths = {}
        public_counts = {20101023: 0, 20101024: 0}

        def record_public_deaths():
            for target, defeated in mobs.state['mobs'].items():
                slot = defeated['point_id']
                source = mobs.points[slot].get('source_point', int(slot))
                original = STORY_MOBS[10001].get(source)
                if original is None or original[0] not in public_counts or defeated['alive']:
                    continue
                template = original[0]
                generation = defeated['generation']
                token = f'{mobs.scene}:{target}:{generation}'
                if token in public_deaths:
                    continue
                self.assertEqual(defeated['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                self.assertEqual(defeated['template_id'], template)
                self.assertEqual(store.state.world_experience['seen'][slot], generation)
                public_deaths[token] = (slot, source, target, generation)
                public_counts[template] += 1
                print(f'opening career={career} quest=19 point={source} slot={slot} template={template} '
                      f'defeated={public_counts[template]} generation={generation} '
                      f'public_deaths={len(public_deaths)} casts={self.flow} '
                      f'level={session.role["level"]} hp={store.state.powers[0][0]}', flush=True)
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, public_counts[20101023])*9 + min(8, public_counts[20101024]))

        # 初始可见成员足够2高手/8弟子；主动目标限于这批RID，计数包含范围附带击杀。
        self.sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
        initial_batch = {target for target in mobs.visible
                         if mobs.state['mobs'][target]['template_id'] in public_counts}
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(sum(mobs.state['mobs'][target]['template_id'] == template
                                        for target in initial_batch), required)
        for template, required in ((20101023, 2), (20101024, 8)):
            while public_counts[template] < required:
                self.submit(19, -1)
                candidates = [mob for target, mob in mobs.state['mobs'].items()
                              if target in initial_batch and mob['alive'] and mob['template_id'] == template]
                self.assertTrue(candidates, (template, public_counts, public_deaths))
                mob = min(candidates, key=lambda item: item['point_id'])
                slot, target, generation = mob['point_id'], mob['actor'], mob['generation']
                x, y, z, layer = mob['physical_position']
                self.sample(x-40, y, z, layer)
                for _ in range(3):
                    mobs.poll_replies()
                self.assertIn(target, mobs.visible)
                self.assertGreater(mob['hp'][0], 0)
                token = f'{mobs.scene}:{target}:{generation}'
                for _ in range(120):
                    self.sample(x-40, y, z, layer)
                    self.flow += 1
                    session.handle_request(0x172, request(ROOTS[career], self.flow, target, actor=actor))
                    record_public_deaths()
                    for _ in range(14):
                        self.clock.now += .1
                        self.sample(x-40, y, z, layer)
                        mobs.accepted(session.active[0].poll_replies())
                        record_public_deaths()
                        mobs.poll_replies()
                        record_public_deaths()
                    if token in public_deaths:
                        break
                self.assertIn(token, public_deaths,
                              (slot, public_counts, session.active[0].entry_skills.last_result,
                               self.fixture.events[-8:]))
                saved = copy.deepcopy(store.state.story_opening)
                mobs.accepted([])
                mobs.poll_replies()
                self.assertEqual(store.state.story_opening, saved)
                session.world_experience.settle()
        # 普攻范围附带击杀须保留真实账本，任务目标只按上限编码。
        self.assertGreaterEqual(public_counts[20101023], 2)
        self.assertGreaterEqual(public_counts[20101024], 8)
        self.assertGreaterEqual(len(public_deaths), 10)
        self.assertEqual(store.state.story_opening['bits'], 26)
        self.assertFalse(session.world_experience.pending)
        saved = store.path.read_bytes()
        self.assertEqual(session.world_experience.settle(), [])
        self.assertEqual(store.path.read_bytes(), saved)
        cold = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(cold.state.story_opening, store.state.story_opening)
        self.assertEqual(cold.state.world_experience, store.state.world_experience)
        self.submit(19)
        self.submit(20, -1)
        self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(20, 4, 134)))
        self.submit(20)
        silver = store.state.wallets['bound_silver']
        self.submit(6)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 120)
        self.assertEqual(store.state.story_opening['quest'], 7)
        weapon, = [item for item in store.state.items if item.template_id == {1:6102002, 0:6502002}[career]]
        self.assertEqual(weapon.flags, 1)
        print(f'opening career={career} completed=17,18,19,20,6 next=7 casts={self.flow} '
              f'level={session.role["level"]}', flush=True)

        self.submit(7, -1)
        self.sample(303400, 298700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.load(10043)
        dungeon = session.dungeon
        self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10102, 9))
        for x, y, layer in ((303788, 298754, 1), (304147, 298754, 0)):
            self.sample(x, y, layer=layer)
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 0)
        self.sample(303788, 298754)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        self.submit(7, -1)
        self.fight_story_enemies(career, 9, 1, 2, max_casts=360)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = max(self.clock.now, dungeon.return_at)
        self.sample(301469, 298420)
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        self.assertEqual(len(store.state.travel['pending']['previous_instance']['dead']), 9)
        self.load(10001)
        silver = store.state.wallets['bound_silver']
        self.submit(7)
        self.submit(7, -1)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 130)
        self.assertEqual(store.state.story_opening['quest'], 21)
        self.sample(303768, 292887, layer=1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        self.submit(21, -1)
        self.sample(303768, 292887)
        self.assertIn(q.EVENT_NOTIFY, map(op, story.poll()))
        self.submit(21)
        self.submit(22, -1)
        self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(22, 0, 212)))
        self.submit(22)
        self.submit(8)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 130 + 120)
        self.assertEqual(store.state.story_opening['quest'], 9)
        print(f'opening career={career} completed=7,21,22,8 next=9 casts={self.flow} '
              f'level={session.role["level"]}', flush=True)

        self.submit(9, -1)
        self.sample(295200, 275700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.load(10044)
        self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10103, 37))
        self.fight_story_enemies(career, 37, 0, 1, max_casts=360)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.submit(9, -1)
        for x, y, layer in ((292000, 264500, 0), (292121, 266786, 1), (292321, 266786, 0)):
            self.sample(x, y, layer=layer)
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 1)
        self.sample(292121, 266786)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(op, self.send(0x4e2f, struct.pack('>i', 0))))
        self.assertEqual(len(store.state.travel['pending']['previous_instance']['dead']), 37)
        self.load(10001)
        silver = store.state.wallets['bound_silver']
        self.submit(9)
        self.submit(9, -1)
        self.submit(10, -1)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 200)
        held, committed = rows(store.state.story_opening, session.role['level'],
                               session.calendar.force_quick.clock())
        self.assertEqual({row.quest_id for row in held}, {10})
        self.assertEqual(committed, set(JIUHUA[:JIUHUA.index(10)]))
        self.assertEqual(len(reward_tokens(store.state.story_opening)), 8)
        self.assertIs(self.session, session)
        self.assertIs(self.store, store)
        self.assertEqual(session.role['actor_id'], actor)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
        print(f'opening career={career} completed=9 next=10 casts={self.flow} level={session.role["level"]} '
              f'public_deaths={len(public_deaths)} silver={store.state.wallets["bound_silver"]} '
              f'experience={store.state.actor_experience["current"]} same_session_store=True', flush=True)

    def test_zhenwu_created_role_through_bamboo(self):
        self.check_fresh_bamboo(0)


class OpeningCheckpointContinuationTests(unittest.TestCase):
    """原奖励表重建的隔离进度检查点；不是上一轮Store快照或fresh全链。"""

    def setUp(self):
        self.case = FreshOpeningChainTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def checkpoint(self, career, quest, experience, *, level=1):
        from native_purchase_store import Offer
        from story_opening import JIUHUA, PAID, REWARDS, SCHOOLS, story_path
        from story_skill_rewards import grant

        c = self.case
        c.role = c.fixture.create(career)
        c.fixture.select(c.session, c.role)
        c.load(10001)
        state = copy.deepcopy(c.store.state)
        path = story_path(quest)
        prior = path[:path.index(quest)]
        state.story_opening.update(quest=quest, bits=0,
            receipt=[f"{'a'*32}.{qid:064x}" for qid in prior if qid in PAID])
        state.actor_experience = dict(level=level, current=experience, extra=0, extra_ratio=0)
        for qid in prior:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            state.wallets['bound_silver'] += reward['silver']
            grant(state, qid, career, 1)
            for good in reward['goods']:
                if good['career'] not in (None, career) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                c.store._offer(offer)
                c.store._deliver(state, offer, 1)
        c.store._commit(state)
        if level != 1:
            from native_role_store import save_roles
            c.role['level'] = level
            save_roles(c.session.roles.store, c.session.roles.roles)
            c.reload(10001)
        mid = 10001
        if quest not in JIUHUA:
            from native_travel_catalog import tables, transfer_location
            transfer = SCHOOLS[career]['transfer']
            c.session.travel.story_transfer(transfer, transfer_location(tables()[1][transfer]))
            mid = SCHOOLS[career]['destination']['map_id']
            c.load(mid)
        c.reload(mid)
        self.assertEqual((c.session.role['level'], c.store.state.story_opening['quest'],
                          c.store.state.story_opening['bits']), (level, quest, 0))
        self.assertTrue(c.store.path.is_relative_to(c.fixture.root))
        print(f'checkpoint career={career} quest={quest} bits=0 level={level} '
              f'experience={experience} reconstructed=True', flush=True)
        return c

    def return_to_school(self):
        from static.test_career_session_integration import op
        from story_opening import REWARDS, SCHOOLS, reward_tokens

        c = self.case
        story = c.session.calendar.force_quick.story
        silver = c.store.state.wallets['bound_silver']
        before_tokens = len(reward_tokens(c.store.state.story_opening))
        experience = c.store.state.actor_experience['current']
        c.submit(10, -1)
        c.meet(137)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(10045)
        self.assertEqual((c.session.dungeon.context['plane_id'], c.store.state.story_opening['bits']),
                         (10104, 0))
        c.meet(211)
        self.assertTrue(c.session.dungeon.poll_replies())
        self.assertEqual(c.store.state.story_opening['bits'], 1)
        c.session.dungeon.poll_replies()
        self.assertIsNotNone(c.session.dungeon.return_at)
        c.clock.now = c.session.dungeon.return_at
        c.sample(292121, 266786)
        self.assertIn(0x3fd, map(op, c.session.dungeon.poll_replies()))
        c.load(10001)
        learned = c.submit(10)
        self.assertIn(c.session.active[0].learn_packet, learned)
        c.submit(10, -1)
        self.assertEqual(c.store.state.story_opening['quest'], {1: 11, 0: 15}[c.role['career']])
        self.assertEqual(c.store.state.wallets['bound_silver'], silver + REWARDS[10]['silver'])
        self.assertEqual(c.store.state.actor_experience['current'], experience + REWARDS[10]['experience'])
        self.assertEqual(len(reward_tokens(c.store.state.story_opening)), before_tokens + 1)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], SCHOOLS[c.role['career']]['transfer'])
        c.load(SCHOOLS[c.role['career']]['destination']['map_id'])

    def test_taibai_checkpoint10_returns_and_delivers_first_school_parent(self):
        import quest_protocol as q
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from story_opening import PAID, REWARDS, SCHOOL_TARGETS, rows, reward_tokens

        c = self.checkpoint(1, 10, 718)
        actor = c.role['actor_id']
        self.return_to_school()
        c.reload(10009)
        session, store = c.session, c.store
        for qid in (11, 3952, 3953, 3954, 3601):
            self.assertEqual(c.store.state.story_opening['quest'], qid)
            for target in SCHOOL_TARGETS[qid]:
                c.submit(qid, -1)
                self.assertEqual(target['kind'], 'QRT_NPC_TALK')
                self.assertIn(q.EVENT_NOTIFY, map(op, c.talk(qid, target['index'], target['instance'])))
            before = c.store.state.wallets['bound_silver']
            tokens = len(reward_tokens(c.store.state.story_opening))
            granted = c.submit(qid)
            if qid in REWARDS:
                self.assertEqual(c.store.state.wallets['bound_silver'], before + REWARDS[qid]['silver'])
            self.assertEqual(len(reward_tokens(c.store.state.story_opening)), tokens + int(qid in PAID))
            c.submit(qid, -1)
            if qid == 11:
                self.assertIn(c.session.active[0].learn_packet, granted)
        self.assertIs(c.session, session)
        self.assertIs(c.store, store)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (3902, 0))
        held, done = rows(store.state.story_opening, session.role['level'], session.calendar.force_quick.clock())
        self.assertIn(3601, done)
        self.assertIn(3902, {r.quest_id for r in held})
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
        c.reload(10009)
        c.submit(3601, -1)
        print(f'checkpoint career=1 completed=10,11,3601 quest=3902 bits=0 '
              f'level={c.session.role["level"]} experience={c.store.state.actor_experience["current"]} '
              f'silver={c.store.state.wallets["bound_silver"]}', flush=True)

    def test_zhenwu_checkpoint3_delivers_water_pavilion(self):
        c = self.checkpoint(0, 3, 50)
        actor = c.role['actor_id']
        c.continue_water_pavilion(0)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (17, 0))
        print(f'checkpoint career=0 completed=3,4 quest=17 bits=0 casts={c.flow}', flush=True)

    def test_zhenwu_checkpoint17_reaches_first_school_parent(self):
        import struct
        import quest_protocol as q
        from intro_protocol import build_generic_event
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from story_opening import REWARDS, SCHOOL_TARGETS, rows
        from story_places import TOURS

        c = self.checkpoint(0, 17, 170)
        actor = c.role['actor_id']
        c.continue_jiuhua_to10(0)
        self.return_to_school()
        c.reload(10007)
        story = c.session.calendar.force_quick.story
        for qid in (15, 31200, 31242, 31237, 31201):
            self.assertEqual(c.store.state.story_opening['quest'], qid)
            for target in SCHOOL_TARGETS[qid]:
                c.submit(qid, -1)
                if target['kind'] == 'QRT_NPC_TALK':
                    packets = c.talk(qid, target['index'], target['instance'])
                else:
                    self.assertEqual(target['kind'], 'QRT_ENTER_AREA')
                    c.sample(target['x'], target['y'], layer=target['layer'] + 1)
                    story.poll()
                    self.assertEqual(c.store.state.story_opening['bits'], 0)
                    c.sample(target['x'], target['y'], layer=target['layer'])
                    packets = story.poll()
                self.assertIn(q.EVENT_NOTIFY, map(op, packets))
            silver = c.store.state.wallets['bound_silver']
            granted = c.submit(qid)
            c.submit(qid, -1)
            if qid == 15:
                self.assertIn(c.session.active[0].learn_packet, granted)
                self.assertEqual(c.store.state.wallets['bound_silver'], silver + REWARDS[qid]['silver'])
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (31250, 0))
        c.submit(30601, -1)
        guide = c.meet(3)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1011801501, 0))))
        tour = TOURS[13708]
        loaded = c.load(13708)
        self.assertEqual([packet for packet in loaded if op(packet) == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in tour.start])
        dungeon = c.session.dungeon
        started = dungeon.reference_run_started
        c.clock.now = started + tour.duration - .01
        c.sample(192117, 316320)
        dungeon.poll_replies()
        self.assertEqual(c.store.state.story_opening['bits'], 0)
        c.submit(31250, -1)
        c.clock.now = started + tour.duration
        c.sample(192117, 316320)
        completed = dungeon.poll_replies()
        self.assertIn(0x3fd, map(op, completed))
        self.assertEqual(c.store.state.story_opening['bits'], 1)
        c.load(10007)
        c.submit(31250)
        c.submit(31250, -1)
        silver = c.store.state.wallets['bound_silver']
        experience = c.store.state.actor_experience['current']
        c.submit(30601)
        c.submit(30601, -1)
        self.assertEqual(c.store.state.wallets['bound_silver'], silver + REWARDS[30601]['silver'])
        self.assertEqual(c.store.state.actor_experience['current'], experience + REWARDS[30601]['experience'])
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (31203, 0))
        held, done = rows(c.store.state.story_opening, c.session.role['level'], c.session.calendar.force_quick.clock())
        self.assertIn(30601, done)
        self.assertIn(31203, {r.quest_id for r in held})
        self.assertEqual(PurchaseStore(c.store.path, actor, c.store.policies).state, c.store.state)
        c.reload(10007)
        print(f'checkpoint career=0 completed=17..10,15,30601 quest=31203 bits=0 '
              f'casts={c.flow} level={c.session.role["level"]} '
              f'experience={c.store.state.actor_experience["current"]} '
              f'silver={c.store.state.wallets["bound_silver"]}', flush=True)

    def school_checkpoint(self, career, quest, experience, silver, *, level=1, hp=None):
        c = self.checkpoint(career, quest, experience, level=level)
        self.assertEqual(c.store.state.wallets['bound_silver'], silver)
        if hp is not None:
            self.assertEqual(c.store.state.powers[0][1], hp[1])
            state = copy.deepcopy(c.store.state)
            state.powers[0] = hp
            c.store._commit(state)
            c.reload(c.session.npcs.map_id)
            self.assertEqual(c.store.state.powers[0], hp)
        quick = c.session.calendar.force_quick
        wall_offset = quick.clock() - c.clock()
        quick.clock = lambda: c.clock() + wall_offset
        c.session.fashion_summons.clock = c.clock
        self.death_packets = set()
        self.revives = 0
        return c

    def record_school_packets(self, packets):
        import struct
        from static.test_career_session_integration import op
        for packet in packets:
            if op(packet) == 0x533:
                self.death_packets.add(struct.unpack_from('>Q', packet, 16)[0])
            if op(packet) == 0x53d:
                self.revives += 1
        return packets

    def school_poll(self, point):
        c = self.case
        c.sample(*point)
        for _ in range(3):
            c.session.npcs.poll_replies()
        return self.record_school_packets(c.session.dungeon.poll_replies())

    def school_claim(self, qid):
        from gm_online_level import xp_thresholds
        from story_opening import PAID, REWARDS, reward_tokens
        c = self.case
        before = copy.deepcopy(c.store.state)
        packets = c.submit(qid)
        reward = REWARDS.get(qid)
        if reward:
            self.assertEqual(c.store.state.wallets['bound_silver'],
                             before.wallets['bound_silver'] + reward['silver'])
            old_exp, new_exp = before.actor_experience, c.store.state.actor_experience
            spent = sum(xp_thresholds()[(c.role['career'], level)]
                        for level in range(old_exp['level'], new_exp['level']))
            self.assertEqual(new_exp['current'] + spent - old_exp['current'], reward['experience'])
            self.assertEqual(c.session.role['level'], new_exp['level'])
            for good in reward['goods']:
                if good['career'] not in (None, c.role['career']):
                    continue
                if good['kind'] == 'skill':
                    self.assertIn(c.session.active[0].learn_packet, packets)
                else:
                    old = sum(1 if good['kind'] == 'equip' else item.count
                              for item in before.items if item.template_id == good['id'])
                    new = sum(1 if good['kind'] == 'equip' else item.count
                              for item in c.store.state.items if item.template_id == good['id'])
                    self.assertEqual(new, old + good['count'])
        self.assertEqual(len(reward_tokens(c.store.state.story_opening)),
                         len(reward_tokens(before.story_opening)) + int(qid in PAID))
        after = copy.deepcopy(c.store.state)
        c.submit(qid, -1)
        self.assertEqual(c.store.state, after)
        return packets

    def school_objectives(self, quests):
        import quest_protocol as q
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS
        c = self.case
        story = c.session.calendar.force_quick.story
        for qid in quests:
            self.assertEqual(c.store.state.story_opening['quest'], qid)
            for target in SCHOOL_TARGETS[qid]:
                c.submit(qid, -1)
                if target['kind'] == 'QRT_NPC_TALK':
                    packets = c.talk(qid, target['index'], target['instance'])
                elif target['kind'] == 'QRT_ENTER_AREA':
                    before = c.store.state.story_opening['bits']
                    c.sample(target['x'], target['y'], layer=target.get('layer', 0) + 1)
                    story.poll()
                    self.assertEqual(c.store.state.story_opening['bits'], before)
                    c.sample(target['x'], target['y'], layer=target.get('layer', 0))
                    packets = story.poll()
                else:
                    self.assertEqual(target['kind'], 'QRT_WAIT')
                    point = (*c.session.npcs.position[:2], 1000, c.session.npcs.position[3])
                    c.clock.now += target['target'] + 1
                    c.sample(*point)
                    story.poll()
                    c.submit(qid, -1)
                    c.flow += 1
                    c.session.handle_request(0x172, request(2104001, c.flow, 0, actor=c.role['actor_id']))
                    self.assertTrue(c.session.active[0].entry_skills.last_result['accepted'])
                    story.poll()
                    began = c.clock.now
                    c.clock.now = began + target['target'] - .01
                    c.sample(*point)
                    story.poll()
                    c.submit(qid, -1)
                    c.clock.now = began + target['target']
                    c.sample(*point)
                    packets = story.poll()
                    c.flow += 1
                    c.session.handle_request(0x172, request(2104001, c.flow, 0, actor=c.role['actor_id']))
                    self.assertTrue(c.session.active[0].entry_skills.last_result['accepted'])
                self.assertIn(q.EVENT_NOTIFY, map(op, packets))
            self.school_claim(qid)
            if qid == 3949:
                story.poll()
            if c.store.state.travel['pending']:
                c.load(c.store.state.travel['pending']['target']['map_id'])

    def school_listen(self, event, point):
        c = self.case
        step = event.step
        packets = self.school_poll(point)
        self.assertTrue(event.next_line, step)
        while event.lines:
            c.clock.now = event.next_line
            packets += self.school_poll(point)
        c.clock.now = event.next_line
        packets += self.school_poll(point)
        self.assertEqual(event.step, step + 1)
        return packets

    def school_fight(self, event, career, start, stop, *, waiting=None, training=None):
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import position, target
        from static.world_mobs.test_world_mob_runtime import request
        c = self.case
        d, skills = c.session.dungeon, c.session.active[0]
        for index in range(start, stop):
            row = d.rows[index]
            actor = actor_id(d.instance, row['boss_id'])
            if actor in d.context['dead']:
                self.assertEqual(d.context['hp'][str(actor)][0], 0)
                continue
            p = row['position']
            if d.context['map_id'] == 10500:
                route = event.stage['approaches'].get(str(row['boss_id']))
                dest = route[-1] if route else event.stage['actor_paths']['189'][-1]
                point = waiting if index == start and waiting else (dest[0] - 40, dest[1], dest[2], p['layer'])
            else:
                point = (p['x'] - 40, p['y'], 1000, p['layer'])
            self.school_poll(point)
            if target(d, actor) is None and d.boss is not None and d.boss['hp'][0] <= 0:
                c.clock.now = max(c.clock.now, d.next_stage)
                self.school_poll(point)
            corpses = [node for node in d.dungeon_units.values()
                       if node['hp'][0] <= 0 and node['visible']]
            if target(d, actor) is None and corpses:
                c.clock.now = max(node['story_dead_until'] for node in corpses)
                self.school_poll(point)
            for _ in range(3):
                if target(d, actor) is not None:
                    break
                self.school_poll(point)
            enemy = target(d, actor)
            self.assertIsNotNone(enemy, (index, event.step, d.index))
            self.assertEqual(enemy['row']['boss_id'], row['boss_id'])
            self.assertEqual(enemy['hp'][1], row['max_hp'])
            if waiting is not None and index == start:
                batch = [target(d, actor_id(d.instance, r['boss_id'])) for r in d.rows[start:stop]]
                for _ in range(64):
                    self.school_poll(point)
                    if all(node['escort_point'] == len(event.stage['approaches'][str(node['row']['boss_id'])])
                           and node['step'] is None for node in batch):
                        break
                    ends = [node['step']['end_at'] for node in batch if node['step'] is not None]
                    c.clock.now = max(ends) if ends else c.clock.now + 1
                for node in batch:
                    route = event.stage['approaches'][str(node['row']['boss_id'])]
                    self.assertEqual(node['escort_point'], len(route))
                    self.assertEqual(node['physical'][:3], tuple(route[-1][:3]))
                    self.assertEqual(node['physical'][3], node['row']['position']['layer'])
            if training is not None and index == training[0]:
                step, power = event.step, c.store.state.powers[4][0]
                c.flow += 1
                raw = request(training[1], c.flow, actor, actor=c.role['actor_id'])
                self.record_school_packets(c.session.handle_request(0x172, raw))
                self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                self.assertEqual(c.store.state.powers[4][0], power - 500)
                self.assertEqual(event.step, step)
                for _ in range(training[2]):
                    c.clock.now += .1
                    c.sample(*point)
                    self.record_school_packets(d.accepted(skills.poll_replies()))
                    self.school_poll(point)
                self.assertEqual(event.step % 2, 1, (enemy['hp'], skills.entry_skills.last_result))
                self.assertLess(enemy['hp'][0], enemy['hp'][1])
                saved = copy.deepcopy(c.store.state.story_opening)
                c.session.handle_request(0x172, raw)
                self.assertEqual(c.store.state.story_opening, saved)
            for _ in range(240):
                if actor in d.context['dead']:
                    break
                enemy = target(d, actor)
                self.assertIsNotNone(enemy, (index, event.step, d.index))
                physical, _ = position(enemy, c.clock())
                point = (round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                self.school_poll(point)
                c.flow += 1
                raw = request(ROOTS[career], c.flow, actor, actor=c.role['actor_id'])
                self.record_school_packets(c.session.handle_request(0x172, raw))
                for _ in range(14):
                    c.clock.now += .1
                    c.sample(*point)
                    self.record_school_packets(d.accepted(skills.poll_replies()))
                    if actor in d.context['dead']:
                        break
                    self.school_poll(point)
                if actor in d.context['dead']:
                    break
            self.assertEqual(d.context['hp'][str(actor)][0], 0, (index, skills.entry_skills.last_result))
            self.assertIn(actor, d.context['dead'])
            self.assertIn(actor, self.death_packets)
            saved = copy.deepcopy(c.store.state.story_opening)
            c.session.handle_request(0x172, raw)
            self.assertEqual(c.store.state.story_opening, saved)
            wave = d.jiuhua_wave
            span = next((span for span in wave.spans if span[1] <= index < span[2]), None) if wave else None
            if span:
                begin, lo, hi = span
                dead = {actor_id(d.instance, r['boss_id']) for r in d.rows[lo:hi]} & set(d.context['dead'])
                self.assertEqual(event.step, begin + event.wave.prefix(span) + len(dead))
        print(f'checkpoint career={career} map={d.context["map_id"]} dead={len(d.context["dead"])} '
              f'step={event.step} casts={c.flow}', flush=True)

    def school_finish(self, parent, following, mid):
        from native_purchase_store import PurchaseStore
        from story_opening import rows
        c = self.case
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']),
                         (following, 0))
        held, done = rows(c.store.state.story_opening, c.session.role['level'], c.clock())
        self.assertIn(parent, done)
        self.assertIn(following, {row.quest_id for row in held})
        self.assertEqual(PurchaseStore(c.store.path, c.role['actor_id'], c.store.policies).state, c.store.state)
        groups = copy.deepcopy(c.session.active[0].groups)
        c.reload(mid)
        self.assertEqual(c.session.active[0].groups, groups)
        c.submit(parent, -1)
        print(f'checkpoint career={c.role["career"]} parent={parent} quest={following} bits=0 '
              f'level={c.session.role["level"]} experience={c.store.state.actor_experience["current"]} '
              f'silver={c.store.state.wallets["bound_silver"]} casts={c.flow} revives={self.revives}', flush=True)

    def test_zhenwu_checkpoint31203_through_dojo_parent30605(self):
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 31203, 958, 1001055)
        actor = c.role['actor_id']
        self.school_objectives((31203, 31248, 31204, 30602, 30603, 30604, 30607, 31243))
        story = c.session.calendar.force_quick.story
        c.sample(247710, 306051, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(247710, 306051)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(13700)
        d = c.session.dungeon
        event = d.school_event
        self.assertEqual([row['template_id'] for row in d.rows],
                         [20118001]*4 + [20118003] + [20118002]*6 + [20118003] + [20118001]*8 + [20118003])
        self.school_poll((248224, 303557, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(2420), self.school_listen(event, (247623, 303557, 1000, 0)))
        self.school_fight(event, 0, 0, 5)
        self.assertEqual(event.step, 6)
        self.school_listen(event, (248018, 303457, 1000, 0))
        self.school_fight(event, 0, 5, 12)
        self.assertEqual(event.step, 14)
        self.school_listen(event, (248018, 303457, 1000, 0))
        self.school_fight(event, 0, 12, 21)
        self.assertEqual(event.step, 24)
        self.assertEqual(len(d.context['dead']), 21)
        self.assertIn(event.cue(9096), self.school_listen(event, (248018, 303457, 1000, 0)))
        self.school_poll((248569, 300406, 1000, 0))
        self.assertFalse(event.next_line)
        c.submit(31241, -1)
        self.assertIn(event.cue(9110), self.school_listen(event, (247968, 300406, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll((247968, 300406, 1000, 0))))
        c.load(10007)
        self.school_claim(31241)
        self.school_claim(30605)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30605, 30606, 10007)

    def school_public_kills(self, qid):
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS, STORY_MOBS, school_counts
        c = self.case
        career = c.role['career']
        mobs = c.session.world_mobs
        required = {row['target']: row['second'] for row in SCHOOL_TARGETS[qid]}
        counts = dict.fromkeys(required, 0)
        deaths = set()

        def record():
            for mob in mobs.state['mobs'].values():
                if mob['template_id'] not in counts or mob['alive']:
                    continue
                token = f'{mobs.scene}:{mob["actor"]}:{mob["generation"]}'
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                deaths.add(token)
                counts[mob['template_id']] += 1
            self.assertEqual(school_counts(qid, c.store.state.story_opening['bits']),
                             [min(required[template], counts[template]) for template in counts])

        for template in counts:
            source = next(row for row in STORY_MOBS[mobs.state['map_id']].values() if row[0] == template)
            c.sample(*source[1:3])
            for _ in range(3):
                mobs.poll_replies()
            while counts[template] < required[template]:
                c.submit(qid, -1)
                candidates = [mob for mob in mobs.state['mobs'].values()
                              if mob['template_id'] == template and mob['alive']]
                if not candidates and c.clock.now < mobs.retry_at:
                    c.clock.now = mobs.retry_at
                    c.sample(*source[1:3])
                    for _ in range(3):
                        mobs.poll_replies()
                    candidates = [mob for mob in mobs.state['mobs'].values()
                                  if mob['template_id'] == template and mob['alive']]
                self.assertTrue(candidates, counts)
                enemy = min(candidates, key=lambda mob: mob['point_id'])
                x, y, z, layer = enemy['physical_position']
                token = f'{mobs.scene}:{enemy["actor"]}:{enemy["generation"]}'
                for _ in range(120):
                    c.sample(x - 40, y, z, layer)
                    for _ in range(3):
                        mobs.poll_replies()
                    c.flow += 1
                    self.record_school_packets(c.session.handle_request(0x172, request(ROOTS[career], c.flow,
                        enemy['actor'], actor=c.role['actor_id'])))
                    record()
                    for _ in range(14):
                        c.clock.now += .1
                        c.sample(x - 40, y, z, layer)
                        self.record_school_packets(mobs.accepted(c.session.active[0].poll_replies()))
                        self.record_school_packets(mobs.poll_replies())
                        record()
                    if token in deaths or counts[template] >= required[template]:
                        break
                self.assertTrue(token in deaths or counts[template] >= required[template],
                                (template, counts, c.session.active[0].entry_skills.last_result))
                c.session.world_experience.settle()
        self.assertGreaterEqual(len(deaths), sum(required.values()))
        self.school_claim(qid)
        print(f'checkpoint career={career} public{qid}={counts} deaths={len(deaths)} casts={c.flow}', flush=True)

    def taibai_walk(self, event, slot, *, route=None):
        c = self.case
        step = event.step
        guide = c.session.npcs.points[slot]
        route = event.stage['actor_paths'][slot] if route is None else route
        for _ in range(80):
            point = (guide['x'] - 40, guide['y'], route[0][2], guide['layer'])
            self.school_poll(point)
            if event.step != step:
                break
            path = event.path
            due = [value for value in (path.ready_at, path.jump_at,
                   path.walk.arrival if path.walk else None) if value is not None and value > c.clock.now]
            c.clock.now = min(due) if due else c.clock.now + .1
        self.assertEqual(event.step, step + 1)
        self.assertEqual((guide['x'], guide['y'], guide['layer']),
                         (route[-1][0], route[-1][1], route[-1][3]))

    def test_taibai_checkpoint3902_through_trial3606(self):
        import struct
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from static.test_career_session_integration import op
        from story_places import TOURS
        c = self.school_checkpoint(1, 3902, 903, 1001015)
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        tour = TOURS[10526]
        area, = catalog().regions(tour.world, tour.area)
        c.sample(area['x'], area['y'])
        c.submit(3902, -1)
        self.assertIn(0x3fd, map(op, story.poll()))
        loaded = c.load(10526)
        self.assertEqual([p for p in loaded if op(p) == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in tour.start])
        d = c.session.dungeon
        began = d.reference_run_started
        c.clock.now = began + tour.duration - .01
        c.sample(area['x'], area['y'])
        self.assertFalse(d.poll_replies())
        c.submit(3902, -1)
        c.clock.now = began + tour.duration
        c.sample(area['x'], area['y'])
        completed = d.poll_replies()
        self.assertIn(0x3fd, map(op, completed))
        self.assertEqual(c.store.state.travel['pending']['previous_instance']['phase'], 'complete')
        self.assertEqual([p for p in completed if op(p) == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in (*tour.finish, *tour.stop)])
        c.load(10009)
        self.school_claim(3902)
        self.school_objectives((3917, 3602, 3603, 3626, 3627))
        self.school_public_kills(3927)
        self.school_claim(3604)
        self.school_objectives((3919, 3946, 3605, 3632, 3949, 3951, 3633))
        self.assertEqual(c.store.state.story_opening['quest'], 3606)
        guide = c.meet(11)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1010300301, 0))))
        def trial_height(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                z = query['seed_z']
                self.assertTrue(c.terrain.receive(dict(query, kind='npc_height_result',
                    points=[dict(point, ok=True, wire_z=z, physical_z=z * 2, z_factor=2)
                            for point in query['points']])))
        c.terrain.bind(trial_height)
        c.load(10500)
        event = d.school_event
        self.assertEqual(len(d.rows), 16)
        c.clock.now += 6
        self.school_poll((271391, 340212, 28740, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(5758), self.school_listen(event, (271391, 340212, 28740, 0)))
        for start, stop, waiting in ((0, 5, (271391, 342100)),
                                     (5, 10, (269500, 340212)),
                                     (10, 15, (271391, 338320))):
            self.school_fight(event, 1, start, stop, waiting=(*waiting, 28740, 0))
            if stop < 15:
                self.school_listen(event, (*waiting, 28740, 0))
        self.assertEqual(event.step, 18)
        self.school_listen(event, (264702, 340532, 29415, 0))
        self.taibai_walk(event, '189')
        self.school_fight(event, 1, 15, 16)
        self.assertEqual(len(d.context['dead']), 16)
        self.assertIn(event.cue(9994, c.session.npcs.owner),
                      self.school_listen(event, (270965, 340561, 28740, 0)))
        self.taibai_walk(event, '15')
        self.assertIn(event.cue(331091), self.school_listen(event, (271000, 340400, 28740, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll((271000, 340400, 28740, 0))))
        c.terrain.bind(c.bridge_reply)
        c.load(10009)
        self.school_claim(3606)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3606, 3939, 10009)

    def test_taibai_checkpoint3939_through_patrol_parent3611(self):
        import quest_protocol as q
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3939, 443, 1001295, level=2)
        actor = c.role['actor_id']
        self.school_objectives((3939,))
        self.assertNotIn(q.EVENT_NOTIFY, map(op, c.talk(3940, 0, 21)))
        story = c.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16227)
        c.submit(3940, -1)
        c.load(10009)
        self.school_objectives((3940, 3947, 3607, 3608, 3905, 3906, 3907,
                                3929, 3609, 3930, 3931, 3941, 3610))
        self.school_public_kills(3909)
        self.school_objectives((3921, 3932, 3611))
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3611, 3612, 10009)

    def test_zhenwu_checkpoint30606_through_clouds_and_library30610(self):
        import struct
        import entity_protocol as wire
        from static.test_career_session_integration import op
        from story_places import CLOUD_LANDING
        c = self.school_checkpoint(0, 30606, 193, 1001210, level=2)
        actor = c.role['actor_id']
        self.school_objectives((30606, 30608))
        guide = c.meet(7)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1011800501, 0))))
        c.load(13701)
        d = c.session.dungeon
        event = d.school_event
        self.assertEqual(event.step, 0)
        guide = c.meet(433)
        point = (*c.session.npcs.position[:2], 1000, 0)
        c.send(0x151a, struct.pack('>QiI', guide, 1011806503, 0))
        self.assertEqual(event.step, 0)
        c.send(0x151a, struct.pack('>QiI', guide, 1011806501, 0))
        self.assertEqual(event.step, 1)
        began = c.clock.now
        self.school_poll(point)
        c.clock.now = event.next_line
        self.school_poll(point)
        deadline = event.next_line
        self.assertAlmostEqual(deadline - began, 60.5)
        c.clock.now = deadline - .01
        self.school_poll(point)
        self.assertEqual(event.step, 1)
        c.submit(30609, -1)
        packets = []
        while event.next_line:
            c.clock.now = event.next_line
            packets += self.school_poll(point)
        self.assertEqual(event.step, 2)
        self.assertIn(event.cue(3244), packets)
        self.assertIn(0x3fd, map(op, packets))
        c.load(13701)
        event = d.school_event
        self.assertEqual(d.context['location'], CLOUD_LANDING)
        landing = (CLOUD_LANDING['x'], CLOUD_LANDING['y'], 1000, CLOUD_LANDING['layer'])
        self.assertIn(event.cue(3364, c.session.npcs.points['442']['actor']),
                      self.school_listen(event, landing))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll(landing)))
        c.load(10007)
        self.school_claim(30609)
        story = c.session.calendar.force_quick.story
        c.sample(174285, 311396, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(174285, 311396)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(13702)
        event = d.school_event
        self.assertIn(event.cue(858), self.school_listen(event, (164972, 315611, 1000, 0)))
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 2)
        self.assertEqual(len(d.context['dead']), 1)
        self.assertIn(event.cue(1500, c.session.npcs.points['186']['actor']),
                      self.school_listen(event, (164972, 315611, 1000, 0)))
        self.school_poll((162341, 317652, 94377, 0))
        selected = event.entity.actor
        def activate():
            return c.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, selected, actor))
        self.assertNotIn(0x15f, map(op, activate()))
        self.school_poll((162290, 317652, 94377, 0))
        self.assertIn(0x15f, map(op, activate()))
        began = c.clock.now
        c.clock.now = began + 1.99
        self.school_poll((162290, 317652, 94377, 0))
        self.assertEqual(event.step, 3)
        c.submit(30610, -1)
        c.clock.now = began + 2
        self.school_poll((162290, 317652, 94377, 0))
        self.assertEqual(event.step, 4)
        self.assertIn(event.cue(243), self.school_listen(event, (164972, 315611, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll((164972, 315611, 1000, 0))))
        c.load(10007)
        self.school_claim(30610)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30610, 30611, 10007)

    def test_taibai_checkpoint3612_completes_sword_pond_training_and_rewards(self):
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3612, 1038, 1001495, level=2)
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        c.submit(3612, -1)
        c.sample(344658, 352497, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(344658, 352497)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(10501)
        d, skills = c.session.dungeon, c.session.active[0]
        event = d.school_event
        self.assertEqual([row['template_id'] for row in d.rows], [20103029] * 20 + [20103002] * 13)
        self.school_poll((343368, 355245, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(3387), self.school_listen(event, (354300, 342400, 1000, 0)))
        self.school_fight(event, 1, 0, 10)
        self.assertEqual(event.step, 11)
        self.assertIn(event.cue(3392), self.school_listen(event, (354300, 342400, 1000, 0)))
        self.school_fight(event, 1, 10, 20)
        self.assertEqual(event.step, 22)
        self.school_listen(event, (358400, 336000, 1000, 0))
        self.school_poll((358400, 336000, 1000, 1))
        self.assertFalse(event.next_line)
        packets = self.school_listen(event, (358400, 336000, 1000, 0))
        self.assertEqual(list(map(op, packets)).count(0x533), 10)
        self.assertIn(event.cue(21960, c.session.npcs.points['50']['actor']), packets)
        self.assertIn(skills.learn_packet, packets)
        self.assertEqual(event.step, 24)
        self.assertGreaterEqual(c.store.state.powers[4][0], 500)
        self.school_fight(event, 1, 20, 33, training=(20, 16400000, 90))
        self.assertEqual((event.step, len(d.context['dead'])), (51, 33))
        c.submit(3612, -1)
        self.school_poll((362281, 335760, 1000, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(341757), self.school_listen(event, (362281, 335760, 1000, 0)))
        self.taibai_walk(event, '269', route=event.paths['269'])
        self.assertIn(event.cue(341871), self.school_listen(event, (362281, 335760, 1000, 0)))
        self.taibai_walk(event, '61', route=event.paths['61'])
        self.assertIn(event.cue(341947, c.session.npcs.points['50']['actor']),
                      self.school_listen(event, (362281, 335760, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll((362281, 335760, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']), (362281, 335760))
        self.school_claim(3612)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3612, 3912, 10009)

    def test_zhenwu_checkpoint30611_completes_tiandi_training_and_rewards(self):
        from collections import Counter
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 30611, 418, 1001370, level=2)
        actor = c.role['actor_id']
        self.school_objectives((30611, 30612))
        story = c.session.calendar.force_quick.story
        c.submit(30613, -1)
        c.sample(202671, 310637, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(202671, 310637)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(13703)
        d, skills = c.session.dungeon, c.session.active[0]
        event = d.school_event
        self.assertEqual(Counter(row['template_id'] for row in d.rows[:30]), {20118004: 6, 20118006: 24})
        self.assertEqual(Counter(row['template_id'] for row in d.rows[30:]), {20118004: 9, 20118006: 9, 20118005: 6})
        self.school_poll((205398, 311596, 1000, 0))
        self.assertFalse(event.next_line)
        packets = self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertEqual(list(map(op, packets)).count(0x533), 15)
        packets = self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertIn(event.cue(1143), packets)
        self.assertIn(skills.learn_packet, packets)
        self.assertEqual(event.step, 2)
        self.assertGreaterEqual(c.store.state.powers[4][0], 500)
        self.school_fight(event, 0, 0, 30, training=(1, 18117001, 75))
        self.assertEqual(event.step, 63)
        self.assertIn(event.cue(195), self.school_listen(event, (204747, 311596, 1000, 0)))
        self.school_fight(event, 0, 30, 54)
        self.assertEqual((event.step, len(d.context['dead'])), (88, 54))
        c.submit(30613, -1)
        self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.school_poll((204747, 311596, 1000, 0))))
        c.load(10007)
        self.school_claim(30613)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30613, 31209, 10007)

    def test_taibai_checkpoint3912_completes_choice_parent3613_and_relogin(self):
        c = self.school_checkpoint(1, 3912, 1148, 1001570, level=2)
        actor, before = c.role['actor_id'], copy.deepcopy(c.store.state)
        c.submit(3613, -1)
        self.school_objectives((3912,))
        c.submit(3613, -1)
        self.school_objectives((3944,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']),
                         (3613, 0))
        self.school_claim(3613)
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001650)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=2, current=1263, extra=0, extra_ratio=0))
        self.assertEqual(c.store.state.items, before.items)
        self.assertEqual(c.store.state.equipped, before.equipped)
        self.assertEqual(c.store.state.powers, before.powers)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3613'],
                         dict(career=1, level=2, skills=[1103200]))
        self.school_finish(3613, 3614, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, before.powers)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3613'],
                         dict(career=1, level=2, skills=[1103200]))
        after = copy.deepcopy(c.store.state)
        for qid in (3912, 3944):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        self.assertEqual((c.flow, self.revives, len(self.death_packets)), (0, 0, 0))
        print(f'checkpoint career=1 parent=3613 hp={c.store.state.powers[0]} '
              f'mp={c.store.state.powers[1]} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint31209_completes_friendship_parent30614_and_relogin(self):
        c = self.school_checkpoint(0, 31209, 598, 1001510, level=2)
        actor, before = c.role['actor_id'], copy.deepcopy(c.store.state)
        c.submit(30614, -1)
        for qid in (31209, 31210):
            self.school_objectives((qid,))
            c.submit(30614, -1)
        self.school_objectives((31211,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']),
                         (30614, 0))
        self.school_claim(30614)
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001540)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=2, current=628, extra=0, extra_ratio=0))
        self.assertEqual(c.store.state.equipped, before.equipped)
        self.assertEqual(c.store.state.powers, before.powers)
        grants = copy.deepcopy(c.store.state.story_opening['skill_grants'])
        self.assertEqual(grants, before.story_opening['skill_grants'])
        self.school_finish(30614, 31235, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, before.powers)
        self.assertEqual(c.store.state.story_opening['skill_grants'], grants)
        after = copy.deepcopy(c.store.state)
        for qid in (31209, 31210, 31211):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        self.assertEqual((c.flow, self.revives, len(self.death_packets)), (0, 0, 0))
        print(f'checkpoint career=0 parent=30614 hp={c.store.state.powers[0]} '
              f'mp={c.store.state.powers[1]} cold_relogin=True', flush=True)

    def test_taibai_checkpoint3614_clears_sword_pavilion_and_delivers_reward(self):
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3614, 1263, 1001650, level=2)
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        c.submit(3614, -1)
        c.sample(342787, 361701, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(342787, 361701)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(10502)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        self.assertEqual(len(d.rows), 66)
        for begin, start, stop in event.batch_spans:
            point = d.rows[start]['position']
            self.school_listen(event, (point['x'] - 40, point['y'], 1000, point['layer']))
            self.assertEqual(event.step, begin)
            self.school_fight(event, 1, start, stop)
            c.submit(3614, -1)
        self.assertEqual((event.step, len(d.context['dead'])), (73, 66))
        self.school_listen(event, (334800, 378000, 1000, 0))
        self.school_poll((334800, 378000, 1000, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(336279, c.session.npcs.points['168']['actor']),
                      self.school_listen(event, (334800, 378000, 1000, 0)))
        self.taibai_walk(event, '168', route=event.stage['arrival'])
        self.assertIn(event.cue(347565, c.session.npcs.points['168']['actor']),
                      self.school_listen(event, (334548, 378457, 1000, 0)))
        self.assertEqual((event.step, d.context['phase']), (77, 'complete'))
        self.assertIn(0x3fd, map(op, self.school_poll((334548, 378457, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']),
                         (334800, 378000))
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(3614)
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001730)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=2, current=1378, extra=0, extra_ratio=0))
        self.assertEqual(c.store.state.powers, powers)
        after = copy.deepcopy(c.store.state)
        self.school_finish(3614, 3938, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, after.equipped)
        print(f'checkpoint career=1 parent=3614 hp={c.store.state.powers[0]} '
              f'mp={c.store.state.powers[1]} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint31235_clears_bandits_and_herbs_parent30615(self):
        import struct
        import entity_protocol as wire
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 31235, 628, 1001540, level=2)
        actor = c.role['actor_id']
        c.submit(30615, -1)
        story = c.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16104)
        c.load(13704)
        self.school_public_kills(31235)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']),
                         (31236, 0))
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16051)
        c.load(10007)
        story.poll()
        gathering = story.gathering
        self.assertEqual(gathering.quest, 31236)
        self.assertEqual(gathering.duration_ms, 2000)
        points = sorted(gathering.points.values(), key=lambda point: point.instance)[:5]
        for count, point in enumerate(points):
            c.submit(31236, -1)
            c.submit(30615, -1)
            c.sample(point.x, point.y, point.z, point.layer + 1)
            story.poll()
            selected = struct.pack('>iQQ', 1, point.actor, actor)
            c.send(wire.ACTIVATE_REQ, selected)
            self.assertIsNone(gathering.collecting)
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertIn(0x15f, map(op, c.send(wire.ACTIVATE_REQ, selected)))
            began = c.session.calendar.force_quick.clock()
            began_sim = c.clock.now
            self.assertAlmostEqual(gathering.collecting[1] - began, 2)
            c.clock.now = began_sim + 1.99
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertEqual(c.store.state.story_opening['bits'], count)
            c.clock.now = began_sim + 2
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertEqual(c.store.state.story_opening['bits'], count + 1)
            self.assertEqual(sum(item.count for item in c.store.state.items
                                 if item.template_id == 10518004), count + 1)
            saved = copy.deepcopy(c.store.state)
            c.send(wire.ACTIVATE_REQ, selected)
            self.assertEqual(c.store.state, saved)
        self.school_claim(31236)
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(30615)
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001615)
        self.assertFalse(any(item.template_id == 10518004 for item in c.store.state.items))
        self.assertEqual(c.store.state.powers, powers)
        after = copy.deepcopy(c.store.state)
        self.school_finish(30615, 31212, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        print(f'checkpoint career=0 parent=30615 hp={c.store.state.powers[0]} '
              f'mp={c.store.state.powers[1]} cold_relogin=True', flush=True)

    def test_taibai_checkpoint3938_completes_three_parents_through_yuan_yunhe3617(self):
        import struct
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3938, 1378, 1001730, level=2, hp=(416, 479))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.assertEqual(before.powers[1], (520, 520))
        c.submit(3615, -1)
        self.school_objectives((3938, 3922, 3615, 3616))
        self.assertEqual(c.store.state.powers, before.powers)
        self.assertEqual(c.store.state.actor_experience['current'], 1498)
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001820)
        c.submit(3617, -1)
        doctor = c.meet(169)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', doctor, 1010303801, 0))))
        c.load(10503)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        self.assertEqual([row['template_id'] for row in d.rows],
                         [20103019] * 13 + [20103031] * 5 + [20103015])
        route = event.stage['actor_paths']['278']
        self.assertIn(event.cue(1515), self.school_listen(event, (*route[0][:3], route[0][3])))
        self.taibai_walk(event, '278')
        self.assertEqual(event.step, 2)
        for start, stop, following in ((0, 6, 9), (6, 13, 17)):
            self.school_fight(event, 1, start, stop)
            c.submit(3617, -1)
            p = d.rows[stop - 1]['position']
            self.school_listen(event, (p['x'] - 40, p['y'], 1000, p['layer']))
            self.assertEqual(event.step, following)
        self.school_fight(event, 1, 13, 19)
        self.assertEqual((event.step, len(d.context['dead'])), (23, 19))
        c.submit(3617, -1)
        self.taibai_walk(event, '126')
        route = event.stage['actor_paths']['126']
        endpoint = (*route[-1][:3], route[-1][3])
        self.assertIn(event.cue(1371), self.school_listen(event, endpoint))
        self.assertEqual((event.step, d.context['phase']), (25, 'complete'))
        self.assertIn(0x3fd, map(op, self.school_poll(endpoint)))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']),
                         (304786, 367097))
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(3617)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=2, current=1618, extra=0, extra_ratio=0))
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001920)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3617'],
                         dict(career=1, level=2, skills=[2101001]))
        after = copy.deepcopy(c.store.state)
        self.school_finish(3617, 3945, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (3615, 3616, 3617):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=1 parents=3615,3616,3617 hp={powers[0]} '
              f'mp={powers[1]} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint31212_completes_three_parents_through_sword30618(self):
        import struct
        import entity_protocol as wire
        from native_items import build_result
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 31212, 1098, 1001615, level=2)
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.assertEqual((before.powers[0], before.powers[1]), ((476, 476), (520, 520)))
        c.submit(30616, -1)
        self.school_objectives((31212,))
        story = c.session.calendar.force_quick.story
        story.poll()
        gathering = story.gathering
        self.assertEqual((gathering.quest, gathering.duration_ms), (31213, 2000))
        point, = (p for p in gathering.points.values() if p.instance == 40097)
        selected = struct.pack('>iQQ', 1, point.actor, actor)
        c.sample(point.x, point.y, point.z, point.layer + 1)
        story.poll()
        c.send(wire.ACTIVATE_REQ, selected)
        self.assertIsNone(gathering.collecting)
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertIn(0x15f, map(op, c.send(wire.ACTIVATE_REQ, selected)))
        began = c.clock.now
        c.clock.now = began + 1.99
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertEqual(c.store.state.story_opening['bits'], 0)
        c.submit(31213, -1)
        c.clock.now = began + 2
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertEqual(c.store.state.story_opening['bits'], 1)
        self.school_claim(31213)
        plant, = (item for item in c.store.state.items if item.template_id == 10518006)
        self.assertEqual(plant.count, 1)
        deer = c.meet(462)
        wrong = struct.pack('>BBHBQHHHi', 3, 2, plant.position, 1,
                            c.session.npcs.points['214']['actor'], 1, 0, 0, 706)
        self.assertIn(build_result(3, -1, 10518006, 706), c.send(0x3e80, wrong))
        feed = struct.pack('>BBHBQHHHi', 3, 2, plant.position, 1, deer, 1, 0, 0, 706)
        self.assertIn(build_result(3, 0, 10518006, 706), c.send(0x3e80, feed))
        self.assertFalse(any(item.template_id == 10518006 for item in c.store.state.items))
        saved = copy.deepcopy(c.store.state)
        c.send(0x3e80, feed)
        self.assertEqual(c.store.state, saved)
        self.school_claim(31244)
        self.school_objectives((31249, 30616))
        self.assertEqual(c.store.state.powers, before.powers)
        self.assertEqual(c.store.state.story_opening['skill_grants']['30616'],
                         dict(career=0, level=2, skills=[1103200]))
        c.submit(30617, -1)
        doctor = c.meet(50)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', doctor, 1011802100, 0))))
        c.load(13705)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        self.assertEqual(len(d.rows), 1)
        self.school_poll((249737, 361493, 1000, 1))
        self.assertFalse(event.next_line)
        point = (249737, 361493, 1000, 0)
        self.assertIn(event.cue(107), self.school_listen(event, point))
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 2)
        c.submit(30617, -1)
        self.assertIn(event.cue(192, c.session.npcs.points['83']['actor']),
                      self.school_listen(event, point))
        self.assertEqual(event.step, 3)
        self.school_poll(point)
        self.assertFalse(event.next_line)
        c.meet(84)
        p = c.session.npcs.points['84']
        self.assertIn(event.cue(204),
                      self.school_listen(event, (p['x'], p['y'], 1000, p['layer'])))
        self.assertEqual((event.step, d.context['phase']), (4, 'complete'))
        self.assertIn(0x3fd, map(op, self.school_poll((p['x'], p['y'], 1000, p['layer']))))
        c.load(10007)
        self.school_claim(30617)
        self.school_objectives((31214, 31215, 31216, 31245, 30618))
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=2, current=1368, extra=0, extra_ratio=0))
        self.assertEqual(c.store.state.wallets['bound_silver'], 1001795)
        self.assertEqual(c.store.state.story_opening['skill_grants']['30618'],
                         dict(career=0, level=2, skills=[2101001]))
        after = copy.deepcopy(c.store.state)
        self.school_finish(30618, 31217, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (30616, 30617, 30618):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=0 parents=30616,30617,30618 hp={after.powers[0]} '
              f'mp={after.powers[1]} cold_relogin=True', flush=True)

    def test_taibai_checkpoint3945_descends_and_clears_rebels_to_altar3624(self):
        import struct
        from native_buff_protocol import build_buff_add
        from npc_protocol import build_npc_function_response
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3945, 1618, 1001920, level=2, hp=(77, 479))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.school_objectives((3945, 3914, 3934, 3935, 3948, 3618))
        c.submit(3936, -1)
        guide = c.session.npcs.points['323']['actor']
        option = struct.pack('>QiI', guide, 1010300701, 0)
        wrong = c.session.npcs.points['90']['actor']
        self.assertIn(build_npc_function_response(wrong, 1010300701, error=-1),
                      c.send(0x151a, struct.pack('>QiI', wrong, 1010300701, 0)))
        c.meet(323)
        packets = c.send(0x151a, option)
        self.assertIn(build_npc_function_response(guide, 1010300701, error=0), packets)
        skills = c.session.active[0]
        buffs = skills.entry_skills.state['buffs'][str(actor)]
        for buff, group, duration in ((11026, 11023, 15000), (11029, 11017, 2000)):
            rec = buffs[str(buff)]
            self.assertEqual((rec['group'], rec['source']), (group, guide))
            self.assertIn(build_buff_add(actor, buff, guide, rec['serial'], duration), packets)
        saved = copy.deepcopy(c.store.state)
        self.assertIn(build_npc_function_response(guide, 1010300701, error=-1),
                      c.send(0x151a, option))
        self.assertEqual(c.store.state, saved)
        self.school_claim(3936)
        c.clock.now += 15
        c.sample(287483, 355547)
        skills.poll_replies()
        buffs = skills.entry_skills.state['buffs'].get(str(actor), {})
        self.assertNotIn('11026', buffs)
        self.assertNotIn('11029', buffs)
        self.school_objectives((3937, 3619, 3915, 3916, 3620))
        self.assertNotIn('descent_at', c.store.state.story_opening)
        self.assertEqual(c.store.state.powers, before.powers)
        for qid in (3621, 3623):
            self.school_public_kills(qid)
        after = copy.deepcopy(c.store.state)
        self.assertEqual(after.wallets['bound_silver'], 1002240)
        self.assertEqual(sum(after.world_experience['history'].values()) + 1618 + 405,
                         after.actor_experience['current'])
        self.assertFalse(after.world_experience['pending'])
        self.assertEqual(after.story_opening['skill_grants']['3621'],
                         dict(career=1, level=c.session.role['level'], skills=[16103001]))
        self.school_finish(3623, 3624, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (3618, 3619, 3620, 3621, 3623):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=1 parents=3618,3619,3620,3621,3623 '
              f'hp={after.powers[0]} mp={after.powers[1]} '
              f'world_experience={sum(after.world_experience["history"].values())} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint31217_follows_clues_and_rescues_school_to_chase30624(self):
        c = self.school_checkpoint(0, 31217, 1368, 1001795, level=2, hp=(254, 476))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.school_objectives((31217,))
        self.school_public_kills(31218)
        self.school_objectives((30619, 31221, 31222, 30621, 31223, 31224, 30622))
        self.school_public_kills(31225)
        self.school_objectives((31226, 30623, 31227, 31238, 31239, 30631))
        after = copy.deepcopy(c.store.state)
        self.assertEqual(after.wallets['bound_silver'], 1002030)
        self.assertEqual(sum(after.world_experience['history'].values()) + 1368 + 300,
                         after.actor_experience['current'])
        self.assertFalse(after.world_experience['pending'])
        self.school_finish(30631, 30624, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (30619, 30621, 30622, 30623, 30631):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=0 parents=30619,30621,30622,30623,30631 '
              f'hp={after.powers[0]} mp={after.powers[1]} '
              f'world_experience={sum(after.world_experience["history"].values())} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint30624_chases_liu_and_duels_murong_to_assembly30628(self):
        import struct
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 30624, 2868, 1002030, level=2, hp=(254, 476))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        story = c.session.calendar.force_quick.story
        c.submit(30624, -1)
        c.sample(278242, 314449, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(278242, 314449)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(13706)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        guide = c.session.npcs.points['90']
        self.assertIn(event.cue(1111),
                      self.school_listen(event, (guide['x'], guide['y'], event.roof[0][2], guide['layer'])))
        for _ in range(16):
            self.school_poll((guide['x'], guide['y'], event.roof[event.landing][2], guide['layer']))
            if event.step != 1:
                break
            c.clock.now = event.land_at + .001 if event.land_at is not None else c.clock.now + .001
        self.assertEqual((event.step, event.landing), (2, len(event.roof) - 1))
        self.assertEqual((guide['x'], guide['y'], guide['layer']), (*event.road[0][:2], 0))
        for _ in range(24):
            if event.walk.waypoint == len(event.road):
                break
            self.school_poll((guide['x'], guide['y'], event.road[event.walk.waypoint - 1][2], 0))
            c.clock.now = max(c.clock.now + .001, event.walk.arrival)
        self.assertEqual(event.walk.waypoint, len(event.road))
        self.school_poll((277047, 293835, event.road[-1][2], 1))
        self.assertEqual(event.step, 2)
        self.school_poll((277047, 293835, event.road[-1][2], 0))
        self.assertEqual(event.step, 3)
        point = (guide['x'], guide['y'], 1000, 0)
        self.assertIn(event.cue(1099), self.school_listen(event, point))
        self.assertEqual(len(d.rows), 1)
        self.assertEqual(d.rows[0]['template_id'], 20118027)
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 5)
        c.submit(30624, -1)
        self.assertIn(event.cue(813), self.school_listen(event, point))
        self.assertEqual((event.step, d.context['phase']), (6, 'complete'))
        self.assertIn(0x3fd, map(op, self.school_poll(point)))
        c.load(10007)
        self.school_claim(30624)
        self.school_objectives((30625,))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30625'],
                         dict(career=0, level=2, skills=[18108001]))
        guide = c.meet(79)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1011804801, 0))))
        c.load(13707)
        self.school_public_kills(31228)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(10007)
        self.school_objectives((30626, 31230, 31231, 30627))
        after = copy.deepcopy(c.store.state)
        self.assertEqual(after.wallets['bound_silver'], 1002240)
        from gm_online_level import xp_thresholds
        spent = sum(xp_thresholds()[(0, level)] for level in range(2, after.actor_experience['level']))
        self.assertEqual(after.actor_experience['current'] + spent,
                         2868 + 260 + sum(after.world_experience['history'].values()))
        self.school_finish(30627, 30628, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (30624, 30625, 30626, 30627):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=0 parents=30624,30625,30626,30627 '
              f'hp={after.powers[0]} mp={after.powers[1]} '
              f'world_experience={sum(after.world_experience["history"].values())} cold_relogin=True', flush=True)

    def test_taibai_checkpoint3624_recovers_swords_and_hands_off_hangzhou5414(self):
        import struct
        import quest_protocol as q
        from story_places import ALTAR_SUMMIT
        from static.test_career_session_integration import op
        c = self.school_checkpoint(1, 3624, 2823, 1002240, level=2, hp=(77, 479))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        story = c.session.calendar.force_quick.story
        c.submit(3624, -1)
        c.sample(315991, 290856, 34743, 1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(315991, 290856, 34743, 0)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(10504)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        self.assertEqual([row['template_id'] for row in d.rows], [20103043] * 4 + [20103049])
        self.school_poll((315777, 291522, 1000, 1))
        self.assertEqual(event.step, 0)
        self.school_poll((315777, 291522, 1000, 0))
        self.assertEqual(event.step, 1)
        self.assertIn(event.cue(68310), self.school_listen(event, (315777, 291522, 1000, 0)))
        self.school_fight(event, 1, 0, 4)
        self.assertEqual(event.step, 6)
        c.submit(3624, -1)
        self.assertIn(event.cue(81513), self.school_listen(event, (317659, 289361, 1000, 1)))
        self.assertIn(0x3fd, map(op, self.school_poll((317659, 289361, 1000, 1))))
        c.load(10504)
        event = d.school_event
        self.assertEqual(event.step, 7)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y'],
                          c.session.travel.location['layer']),
                         (ALTAR_SUMMIT['x'], ALTAR_SUMMIT['y'], ALTAR_SUMMIT['layer']))
        summit = (ALTAR_SUMMIT['x'], ALTAR_SUMMIT['y'], 1000, ALTAR_SUMMIT['layer'])
        self.assertIn(event.cue(53859), self.school_listen(event, summit))
        self.school_fight(event, 1, 4, 5)
        self.assertEqual((event.step, len(d.context['dead'])), (9, 5))
        self.school_listen(event, summit)
        self.assertIn(event.cue(63213), self.school_listen(event, summit))
        self.assertEqual((event.step, d.context['phase']), (11, 'active'))
        self.school_poll(summit)
        self.assertEqual(event.step, 11)
        c.submit(3624, -1)
        guide = c.meet(373)
        self.assertIn(event.cue(80761, guide), self.school_poll((236624, 367322, 1000, 0)))
        self.assertEqual((event.step, d.context['phase']), (12, 'complete'))
        self.assertIn(0x3fd, map(op, self.school_poll((236624, 367322, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']),
                         (236624, 367322))
        self.school_claim(3624)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, c.talk(3943, 0, 21)))
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16227)
        c.load(10009)
        self.school_objectives((3943, 3625))
        self.assertEqual(c.store.state.story_opening['skill_grants']['3625'],
                         dict(career=1, level=2, skills=[2110001]))
        c.submit(3628, -1)
        guide = c.meet(350)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 8000301, 0))))
        c.load(10010)
        self.school_objectives((3628,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits'],
                          c.store.state.story_opening['route']), (5414, 0, 1))
        self.assertEqual(c.store.state.wallets['bound_silver'], 1002400)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=3, current=118, extra=0, extra_ratio=0))
        after = copy.deepcopy(c.store.state)
        self.school_finish(3628, 5414, 10010)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        saved = copy.deepcopy(c.store.state)
        for qid in (3624, 3625, 3628):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, saved)
        print(f'checkpoint career=1 parents=3624,3625,3628 handoff=5414 '
              f'hp={after.powers[0]} mp={after.powers[1]} cold_relogin=True', flush=True)

    def test_zhenwu_checkpoint30628_completes_assembly_and_hands_off_hangzhou5414(self):
        import struct
        from static.test_career_session_integration import op
        c = self.school_checkpoint(0, 30628, 228, 1002240, level=3, hp=(12, 611))
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.assertEqual(before.powers[1], (540, 540))
        story = c.session.calendar.force_quick.story
        c.submit(30628, -1)
        c.sample(254171, 301391, layer=1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        c.sample(254171, 301391)
        self.assertIn(0x3fd, map(op, story.poll()))
        c.load(13709)
        d, event = c.session.dungeon, c.session.dungeon.school_event
        self.school_poll((248043, 304574, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(2158, c.session.npcs.points['99']['actor']),
                      self.school_listen(event, (248043, 304574, 1000, 1)))
        self.assertEqual([row['template_id'] for row in d.rows], [20118026])
        self.school_fight(event, 0, 0, 1)
        self.assertEqual((event.step, len(d.context['dead'])), (2, 1))
        c.submit(30628, -1)
        self.assertIn(event.cue(622, c.session.npcs.points['110']['actor']),
                      self.school_listen(event, (247577, 306625, 1000, 0)))
        self.assertEqual(event.step, 3)
        self.school_poll((248010, 310029, 1000, 1))
        self.assertFalse(event.next_line)
        c.meet(88)
        point = (248010, 310029, 1000, 1)
        packets = self.school_listen(event, point)
        self.assertEqual([int.from_bytes(packet[12:16], 'big') for packet in packets if op(packet) == 0x15f],
                         [66020, 66022])
        powers = copy.deepcopy(c.store.state.powers)
        self.assertIn(event.cue(1338), self.school_listen(event, point))
        self.assertEqual((event.step, d.context['phase']), (5, 'complete'))
        self.assertEqual(c.store.state.powers, powers)
        self.assertIn(0x3fd, map(op, self.school_poll(point)))
        c.load(10007)
        self.school_claim(30628)
        self.school_objectives((31232, 31233, 31234, 30629))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30629'],
                         dict(career=0, level=3, skills=[2110001]))
        c.submit(30630, -1)
        guide = c.meet(82)
        self.assertIn(0x3fd, map(op, c.send(0x151a, struct.pack('>QiI', guide, 1011804902, 0))))
        c.load(10010)
        self.school_objectives((30630,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits'],
                          c.store.state.story_opening['route']), (5414, 0, 0))
        self.assertEqual(c.store.state.wallets['bound_silver'], 1002400)
        self.assertEqual(c.store.state.actor_experience,
                         dict(level=3, current=558, extra=0, extra_ratio=0))
        after = copy.deepcopy(c.store.state)
        self.school_finish(30630, 5414, 10010)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, after.powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, before.equipped)
        for qid in (30628, 30629, 30630):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        print(f'checkpoint career=0 parents=30628,30629,30630 handoff=5414 '
              f'hp={after.powers[0]} mp={after.powers[1]} cold_relogin=True', flush=True)


class RainUpheavalQingyongCommitTests(unittest.TestCase):
    def scene(self, cls, spec, bits, map_id, career):
        from static.test_story_branch_boundaries import LateMainlinePersistenceTests
        from story_opening import SHARED_STAGES
        from story_shaolin_upheaval import ShaolinUpheaval, CHAMBER

        stage = SHARED_STAGES[str(spec.quest)]
        source = (stage['scene_variants'][str(map_id)] if cls is ShaolinUpheaval
                  else stage['scene_npcs'])
        helper = LateMainlinePersistenceTests()
        self.addCleanup(helper.doCleanups)

        def construct(dungeon, actual_spec):
            dungeon.c.role = dict(career=career)
            if cls is ShaolinUpheaval and bits == CHAMBER:
                state = copy.deepcopy(dungeon.store.state)
                state.travel['instance']['location'].update(stage['memory_room'])
                dungeon.store._commit(state)
                dungeon.context = dungeon.store.state.travel['instance']
            world = dungeon.c.npcs
            for row in source['npcs']:
                slot = str(row['instance_id'])
                actor = world.points[slot]['actor']
                world.points[slot].update(copy.deepcopy(row), actor=actor,
                    x=row['position']['x'], y=row['position']['y'])
                world.heights[slot] = round(row['position']['z']/2)
                world.height_details[slot].update(wire_z=world.heights[slot],
                                                  physical_z=row['position']['z'])
            return cls(dungeon, actual_spec)

        event, store, clock, world = helper.scene(construct, spec, bits, map_id,
            career=career, slots=[str(row['instance_id']) for row in source['npcs']])
        world.interaction_point = lambda actor: next(
            point for point in world.points.values() if point['actor'] == actor)
        return event, store, clock, world

    def check_retry(self, cls, spec, bits, map_id, career, sequence):
        from native_purchase_store import PurchaseStore
        from story_opening import SHARED_STAGES
        import story_shaolin_rain as rain
        import story_shaolin_upheaval as upheaval
        import story_qingyong as qingyong

        event, store, clock, world = self.scene(cls, spec, bits, map_id, career)
        stage = SHARED_STAGES[str(spec.quest)]
        if cls is rain.ShaolinRain:
            area = stage['rainwater' if bits == rain.RAINWATER else 'approach']
            if bits == rain.ASK:
                world.talking = world.points['2']['actor']
            pending = lambda: (event.next_line, event.walk, event.walk_at,
                               dict(event.motion), event.line_index)
        elif cls is upheaval.ShaolinUpheaval:
            area = stage['scene_regions']['300005' if bits == upheaval.RETURN else '300004']
            pending = lambda: (event.next_line, dict(event.motion))
        elif cls is qingyong.QingyongDehua:
            area = qingyong.ROOFTOP if bits == qingyong.LEADER_INTRO else qingyong.DEHUA
            pending = lambda: (event.next_line, event.tracks,
                               event.track_started if bits == qingyong.LEADER_INTRO else None)
        else:
            area = qingyong.TAINING_GATE
            if bits == qingyong.TAINING_MEET:
                world.talking = world.points['645']['actor']
            pending = lambda: (event.next_line, event.walk, event.arrived)
        physical = (area['x'], area['y'], area.get('z', 0), area.get('layer', 0))
        wire = (physical[0], physical[1], round(physical[2]/2), physical[3])
        world._refresh_native_position = lambda: dict(physical_position=physical[:3], position=wire)
        event.d._sample = lambda: (physical, wire)
        poll = (event.poll if cls in (rain.ShaolinRain, upheaval.ShaolinUpheaval)
                else lambda: event.poll(lambda: []))
        before = copy.deepcopy(store.state)
        delivered = list(poll())
        route = cls is rain.ShaolinRain and bits == rain.APPROACH
        if route:
            self.assertIsNotNone(event.walk)
            walk = event.walk
            deadline = event.walk_at + max(times[-1] for times in walk.times.values())
            clock.now = deadline - .000001
            delivered.extend(poll())
            self.assertEqual(store.state, before)
            clock.now = deadline + .000001
        else:
            self.assertGreater(event.next_line, 0)
            while event.lines:
                clock.now = event.next_line
                delivered.extend(poll())
            deadline = event.next_line
            clock.now = deadline - .000001
            delivered.extend(poll())
            self.assertEqual(store.state, before)
            clock.now = deadline
        retained = pending()
        saved = store.path.read_bytes()
        talking = world.talking
        now = clock.now
        for _ in range(2):
            with patch('native_purchase_store.legacy.atomic_replace',
                       side_effect=OSError('original scene save failed')) as write:
                with self.assertRaisesRegex(OSError, 'original scene save failed'):
                    poll()
            write.assert_called_once()
            self.assertEqual(pending(), retained)
            self.assertFalse(event.lines)
            self.assertEqual(clock.now, now)
            self.assertEqual(world.talking, talking)
            self.assertEqual(store.state, before)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            packets = poll()
        commit.assert_called_once()
        self.assertEqual(clock.now, now)
        self.assertEqual(event.next_line, 0)
        self.assertFalse(event.lines)
        self.assertIsNone(world.talking)
        expected = copy.deepcopy(before)
        expected.story_opening['bits'] += 1
        if expected.story_opening['bits'] == spec.done:
            expected.travel['instance']['phase'] = 'complete'
        self.assertEqual(store.state, expected)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
        if route:
            self.assertIsNone(event.walk)
            self.assertIsNone(event.walk_at)
            for slot, path in walk.routes.items():
                point = world.points[slot]
                self.assertEqual((point['x'], point['y'], point['layer']),
                                 (round(path[-1][0]), round(path[-1][1]), path[-1][3]))
        else:
            cues = {event.cue(cue, world.points[str(slot)]['actor'] if slot else 0)
                    for _, cue, slot in sequence}
            self.assertTrue(cues <= set(delivered))
            self.assertTrue(cues.isdisjoint(packets))
            if cls is rain.ShaolinRain:
                self.assertEqual(event.motion, {})
                self.assertIsNone(event.walk)
                self.assertIsNone(event.walk_at)
            elif cls is upheaval.ShaolinUpheaval:
                self.assertEqual(event.motion, {})
            elif cls is qingyong.QingyongDehua:
                self.assertIsNone(event.tracks)
        if event.step == spec.done:
            self.assertEqual(poll(), [b'leave'])
            self.assertEqual(store.state, expected)

    def test_shaolin_rain_original_dialogues_and_route_retry_after_save_failure(self):
        from story_places import SHAOLIN_RAIN
        import story_shaolin_rain as rain

        for career, bits in ((6, rain.APPROACH), (6, rain.COMFORT), (6, rain.WAIT),
                             (6, rain.RAINWATER), (6, rain.ASK), (6, rain.CLEAR),
                             (10, rain.COMFORT), (10, rain.WAIT)):
            with self.subTest(career=career, bits=bits):
                if bits == rain.APPROACH:
                    sequence = ()
                elif bits == rain.COMFORT:
                    greeting = rain.SHAOLIN_GREETING if career == 6 else rain.VISITOR_GREETING
                    sequence = (*greeting, *rain.COMFORT_LINES)
                elif bits == rain.WAIT:
                    waiting = rain.SHAOLIN_WAIT if career == 6 else rain.VISITOR_WAIT
                    sequence = ((3, 652170, None), *waiting, (3, 657438, None),
                                (2, 652221, '2'), (2, 652224, None))
                elif bits == rain.RAINWATER:
                    sequence = ((0, 652235, None),)
                elif bits == rain.ASK:
                    sequence = ((9, 652238, '2'), (4, 652242, None))
                else:
                    sequence = ((5, 657447, None),)
                self.check_retry(rain.ShaolinRain, SHAOLIN_RAIN, bits, 13821, career, sequence)

    def test_shaolin_upheaval_original_dialogues_retry_after_save_failure(self):
        from story_places import SHAOLIN_UPHEAVAL
        import story_shaolin_upheaval as upheaval

        for bits, map_id in enumerate(upheaval.PHASE_MAPS):
            with self.subTest(map_id=map_id, bits=bits):
                self.check_retry(upheaval.ShaolinUpheaval, SHAOLIN_UPHEAVAL[map_id],
                                 bits, map_id, 6, upheaval.LINES[bits])

    def test_qingyong_original_dialogues_retry_after_save_failure(self):
        from story_places import DEHUA, TAINING
        import story_qingyong as qingyong

        for cls, spec, map_id, sequences in (
                (qingyong.QingyongDehua, DEHUA, 11100, qingyong.LINES),
                (qingyong.QingyongTaining, TAINING, 11101, qingyong.TAINING_LINES)):
            for bits, sequence in sequences.items():
                with self.subTest(quest=spec.quest, map_id=map_id, bits=bits):
                    self.check_retry(cls, spec, bits, map_id, 1, sequence)



class ContinuousOpeningToHangzhouTests(unittest.TestCase):
    """同新角色的既有离线重建全链；10200原服务端成功转换仍属证据缺口。"""

    record_school_packets = OpeningCheckpointContinuationTests.record_school_packets
    school_poll = OpeningCheckpointContinuationTests.school_poll
    school_objectives = OpeningCheckpointContinuationTests.school_objectives
    school_public_kills = OpeningCheckpointContinuationTests.school_public_kills
    taibai_walk = OpeningCheckpointContinuationTests.taibai_walk
    return_to_school = OpeningCheckpointContinuationTests.return_to_school

    def setUp(self):
        class ContinuousCase(FreshOpeningChainTests):
            def setUp(self):
                super().setUp()
                self.actor_baseline = {r['actor_id'] for r in self.session.roles.roles}
                self.last_sample_time = self.clock.now
                self.store_path = None
                self.reward_experience = 0
                self.reward_silver = 0
                self.claimed = []
                self.reward_levels = {}
                self.cold_count = 0
                self.wall_offset = None

            def bind_clocks(self):
                skills = self.session.active[0]
                skills.clock = skills.entry_skills.clock = self.clock
                self.session.fashion_summons.clock = self.clock
                self.session.dungeon.clock = self.session.npcs.clock = self.session.travel.clock = self.clock
                self.session.world_mobs.clock = self.clock
                quick = self.session.calendar.force_quick
                if self.wall_offset is None:
                    self.wall_offset = quick.clock() - self.clock()
                quick.clock = lambda: self.clock() + self.wall_offset

            def load(self, mid):
                self.bind_clocks()
                packets = super().load(mid)
                self.bind_clocks()
                if self.store_path is None:
                    self.store_path = self.store.path
                    self.assertTrue(self.store_path.is_relative_to(self.fixture.root))
                    self.initial_silver = self.store.state.wallets['bound_silver']
                self.assertEqual(self.store.path, self.store_path)
                self.assertEqual({r['actor_id'] for r in self.session.roles.roles},
                                 self.actor_baseline | {self.role['actor_id']})
                return packets

            def sample(self, *args, **kwargs):
                self.assertGreaterEqual(self.clock.now, self.last_sample_time, '跨公共区/副本时钟不得倒退')
                self.last_sample_time = self.clock.now
                return super().sample(*args, **kwargs)

            def cold_store(self):
                from native_purchase_store import PurchaseStore
                self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state,
                                 self.store.state)

            def submit(self, qid, expected=0):
                from actor_experience_state import view
                from gm_online_level import xp_thresholds
                from story_opening import PAID, REWARDS, reward_tokens
                from story_skill_rewards import reward_skills
                # 先结清正式自然死亡，避免把击杀经验错记为原任务奖励。
                self.session.world_experience.settle()
                before = copy.deepcopy(self.store.state)
                groups = copy.deepcopy(self.session.active[0].groups)
                level = self.session.role['level']
                packets = super().submit(qid, expected)
                if expected:
                    self.assertEqual(self.store.state, before, ('重复/未满足提交', qid))
                    self.assertEqual(self.session.active[0].groups, groups)
                else:
                    self.assertNotIn(qid, self.claimed)
                    self.claimed.append(qid)
                    self.reward_levels[str(qid)] = level
                    reward = REWARDS.get(qid)
                    if reward:
                        self.reward_silver += reward['silver']
                        self.assertEqual(self.store.state.wallets['bound_silver'],
                                         before.wallets['bound_silver'] + reward['silver'], qid)
                        old_exp, new_exp = view(before, dict(self.role, level=level)), view(self.store.state, self.role)
                        amount = reward['experience'] if qid in PAID and (
                            not reward['exp_max_level'] or level <= reward['exp_max_level']) else 0
                        self.reward_experience += amount
                        spent = sum(xp_thresholds()[(self.role['career'], lv)]
                                    for lv in range(old_exp['level'], new_exp['level']))
                        self.assertEqual(new_exp['current'] + spent - old_exp['current'], amount, qid)
                        self.assertEqual(self.session.role['level'], new_exp['level'])
                        for good in reward['goods']:
                            if good['career'] not in (None, self.role['career']) or good['kind'] == 'skill':
                                continue
                            old_count = sum(1 if good['kind'] == 'equip' else item.count
                                            for item in before.items if item.template_id == good['id'])
                            new_count = sum(1 if good['kind'] == 'equip' else item.count
                                            for item in self.store.state.items if item.template_id == good['id'])
                            self.assertEqual(new_count, old_count + good['count'], (qid, good))
                        learned = reward_skills(qid, self.role['career'], level)
                        if learned:
                            self.assertIn(self.session.active[0].learn_packet, packets)
                            self.assertEqual(self.store.state.story_opening['skill_grants'][str(qid)],
                                             dict(career=self.role['career'], level=level, skills=learned))
                        if new_exp['level'] == old_exp['level']:
                            self.assertEqual(self.store.state.powers, before.powers, qid)
                        else:
                            for index in (0, 1):
                                current, maximum = before.powers[index]
                                new_max = self.store.state.powers[index][1]
                                scaled = min(new_max, max(1 if current else 0,
                                    (current * new_max + maximum // 2) // maximum))
                                self.assertEqual(self.store.state.powers[index], (scaled, new_max), qid)
                    self.assertEqual(len(reward_tokens(self.store.state.story_opening)),
                                     len(reward_tokens(before.story_opening)) + int(qid in PAID))
                self.cold_store()
                if not expected:
                    saved = copy.deepcopy(self.store.state)
                    learned = copy.deepcopy(self.session.active[0].groups)
                    super().submit(qid, -1)
                    self.assertEqual(self.store.state, saved, ('奖励防重复', qid))
                    self.assertEqual(self.session.active[0].groups, learned)
                    self.cold_store()
                return packets

            def reload(self, mid):
                # 等级日历先按正式初始化同步，再核对完整冷Store及冷Session。
                self.session.calendar.initial()
                before = copy.deepcopy(self.store.state)
                groups = copy.deepcopy(self.session.active[0].groups)
                self.cold_store()
                self.session.close()
                self.fresh_session()
                self.fixture.select(self.session, self.role)
                self.role = self.session.role
                self.load(mid)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.session.active[0].groups, groups)
                self.assertEqual(self.store.state.powers, before.powers)
                self.cold_store()
                self.cold_count += 1

        self.case = ContinuousCase()
        self.case.setUp()
        self.addCleanup(lambda: self.assertFalse(self.case.fixture.root.exists(), 'TemporaryDirectory应已清理'))
        self.addCleanup(self.case.doCleanups)
        self.death_packets = set()
        self.revives = 0

    def school_claim(self, qid):
        return self.case.submit(qid)

    def school_listen(self, event, point):
        c = self.case
        step = event.step
        packets = self.school_poll(point)
        self.assertTrue(event.next_line, step)
        while event.lines:
            c.clock.now = max(c.clock.now, event.next_line)
            packets += self.school_poll(point)
        c.clock.now = max(c.clock.now, event.next_line)
        packets += self.school_poll(point)
        self.assertEqual(event.step, step + 1)
        return packets

    def school_finish(self, parent, following, mid):
        from story_opening import rows
        c = self.case
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']),
                         (following, 0))
        held, done = rows(c.store.state.story_opening, c.session.role['level'],
                          c.session.calendar.force_quick.clock())
        self.assertIn(parent, done)
        self.assertIn(following, {row.quest_id for row in held})
        c.reload(mid)
        c.submit(parent, -1)
        print(f'continuous career={c.role["career"]} parent={parent} map={mid} quest={following}/0 '
              f'level={c.session.role["level"]} exp={c.store.state.actor_experience["current"]} '
              f'casts={c.flow} revives={self.revives}', flush=True)

    def finish_continuous(self):
        from actor_experience_state import view
        from gm_online_level import xp_thresholds
        c = self.case
        c.session.world_experience.settle()
        exp = view(c.store.state, c.session.role)
        world = c.store.state.world_experience
        self.assertFalse(world['pending'])
        total = exp['current'] + sum(xp_thresholds()[(c.role['career'], level)]
                                    for level in range(1, exp['level']))
        self.assertEqual(total, c.reward_experience + sum(world['history'].values()))
        self.assertEqual(c.store.state.wallets['bound_silver'], c.initial_silver + c.reward_silver)
        self.assertEqual((c.session.npcs.map_id, c.store.state.story_opening['quest'],
                          c.store.state.story_opening['bits']), (10010, 5414, 0))
        self.assertEqual(c.store.state.story_opening['route'], c.role['career'])
        c.reload(10010)
        self.assertEqual({r['actor_id'] for r in c.session.roles.roles},
                         c.actor_baseline | {c.role['actor_id']})
        deaths = sum(args[0] == 'dungeon_player_defeated' for args, kwargs in c.fixture.events)
        revived = sum(args[0] == 'dungeon_player_retried' for args, kwargs in c.fixture.events)
        self.assertEqual(deaths, revived)
        print(f'continuous FINAL career={c.role["career"]} actor={c.role["actor_id"]} map=10010 quest=5414/0 '
              f'level={exp["level"]} exp={exp["current"]} story_exp={c.reward_experience} '
              f'world_exp={sum(world["history"].values())} world_settlements={len(world["history"])} '
              f'silver={c.store.state.wallets["bound_silver"]} hp={c.store.state.powers[0]} '
              f'mp={c.store.state.powers[1]} casts={c.flow} deaths={deaths} revives={revived} '
              f'cold={c.cold_count} claims={len(c.claimed)} offline_reconstruction=True', flush=True)

    def school_fight(self, event, career, start, stop, *, waiting=None, training=None):
            from native_basic_attacks import ROOTS
            from native_dungeon_runtime import actor_id
            from native_dungeon_units import position, target
            from static.world_mobs.test_world_mob_runtime import request
            c = self.case
            d, skills = c.session.dungeon, c.session.active[0]
            for index in range(start, stop):
                row = d.rows[index]
                actor = actor_id(d.instance, row['boss_id'])
                if actor in d.context['dead']:
                    self.assertEqual(d.context['hp'][str(actor)][0], 0)
                    continue
                p = row['position']
                if d.context['map_id'] == 10500:
                    route = event.stage['approaches'].get(str(row['boss_id']))
                    dest = route[-1] if route else event.stage['actor_paths']['189'][-1]
                    point = waiting if index == start and waiting else (dest[0] - 40, dest[1], dest[2], p['layer'])
                else:
                    point = (p['x'] - 40, p['y'], 1000, p['layer'])
                self.school_poll(point)
                if target(d, actor) is None and d.boss is not None and d.boss['hp'][0] <= 0:
                    c.clock.now = max(c.clock.now, d.next_stage)
                    self.school_poll(point)
                corpses = [node for node in d.dungeon_units.values()
                           if node['hp'][0] <= 0 and node['visible']]
                if target(d, actor) is None and corpses:
                    c.clock.now = max(c.clock.now, *(node['story_dead_until'] for node in corpses))
                    self.school_poll(point)
                for _ in range(3):
                    if target(d, actor) is not None:
                        break
                    self.school_poll(point)
                enemy = target(d, actor)
                self.assertIsNotNone(enemy, (index, event.step, d.index))
                self.assertEqual(enemy['row']['boss_id'], row['boss_id'])
                self.assertEqual(enemy['hp'][1], row['max_hp'])
                if waiting is not None and index == start:
                    batch = [target(d, actor_id(d.instance, r['boss_id'])) for r in d.rows[start:stop]]
                    for _ in range(64):
                        self.school_poll(point)
                        if all(node['escort_point'] == len(event.stage['approaches'][str(node['row']['boss_id'])])
                               and node['step'] is None for node in batch):
                            break
                        ends = [node['step']['end_at'] for node in batch if node['step'] is not None]
                        c.clock.now = max(c.clock.now, *ends) if ends else c.clock.now + 1
                    for node in batch:
                        route = event.stage['approaches'][str(node['row']['boss_id'])]
                        self.assertEqual(node['escort_point'], len(route))
                        self.assertEqual(node['physical'][:3], tuple(route[-1][:3]))
                        self.assertEqual(node['physical'][3], node['row']['position']['layer'])
                if training is not None and index == training[0]:
                    step, power = event.step, c.store.state.powers[4][0]
                    c.flow += 1
                    raw = request(training[1], c.flow, actor, actor=c.role['actor_id'])
                    self.record_school_packets(c.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                    self.assertEqual(c.store.state.powers[4][0], power - 500)
                    self.assertEqual(event.step, step)
                    for _ in range(training[2]):
                        c.clock.now += .1
                        c.sample(*point)
                        self.record_school_packets(d.accepted(skills.poll_replies()))
                        self.school_poll(point)
                    self.assertEqual(event.step % 2, 1, (enemy['hp'], skills.entry_skills.last_result))
                    self.assertLess(enemy['hp'][0], enemy['hp'][1])
                    saved = copy.deepcopy(c.store.state.story_opening)
                    c.session.handle_request(0x172, raw)
                    self.assertEqual(c.store.state.story_opening, saved)
                for _ in range(240):
                    if actor in d.context['dead']:
                        break
                    enemy = target(d, actor)
                    self.assertIsNotNone(enemy, (index, event.step, d.index))
                    physical, _ = position(enemy, c.clock())
                    point = (round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    self.school_poll(point)
                    c.flow += 1
                    raw = request(ROOTS[career], c.flow, actor, actor=c.role['actor_id'])
                    self.record_school_packets(c.session.handle_request(0x172, raw))
                    for _ in range(14):
                        c.clock.now += .1
                        c.sample(*point)
                        self.record_school_packets(d.accepted(skills.poll_replies()))
                        if actor in d.context['dead']:
                            break
                        self.school_poll(point)
                    if actor in d.context['dead']:
                        break
                self.assertEqual(d.context['hp'][str(actor)][0], 0, (index, skills.entry_skills.last_result))
                self.assertIn(actor, d.context['dead'])
                self.assertIn(actor, self.death_packets)
                saved = copy.deepcopy(c.store.state.story_opening)
                c.session.handle_request(0x172, raw)
                self.assertEqual(c.store.state.story_opening, saved)
                wave = d.jiuhua_wave
                span = next((span for span in wave.spans if span[1] <= index < span[2]), None) if wave else None
                if span:
                    begin, lo, hi = span
                    dead = {actor_id(d.instance, r['boss_id']) for r in d.rows[lo:hi]} & set(d.context['dead'])
                    self.assertEqual(event.step, begin + event.wave.prefix(span) + len(dead))
            print(f'continuous career={career} map={d.context["map_id"]} dead={len(d.context["dead"])} '
                  f'step={event.step} casts={c.flow}', flush=True)

    def continue_jiuhua(self, career):
            import struct
            import quest_protocol as q
            from native_basic_attacks import ROOTS
            from native_purchase_store import PurchaseStore
            from static.test_career_session_integration import op
            from static.world_mobs.test_world_mob_runtime import request
            from story_opening import JIUHUA, STORY_MOBS, rows, reward_tokens

            session = self.session
            store, actor = self.store, self.role['actor_id']
            story = session.calendar.force_quick.story
            print(f'opening career={career} continuous_session actor={actor} store={store.path}', flush=True)
            self.submit(17, -1)
            for x, y, layer in ((291800, 307900, 0), (288704, 309469, 1)):
                self.sample(x, y, layer=layer)
                story.poll()
                self.assertEqual(store.state.story_opening['bits'], 0)
            self.sample(288704, 309469)
            self.assertIn(q.EVENT_NOTIFY, map(op, story.poll()))
            self.submit(17)
            self.submit(18, -1)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(18, 1, 133)))
            self.submit(18)
            self.assertEqual(store.state.story_opening['quest'], 19)
            self.submit(19, -1)
            mobs = session.world_mobs
            self.assertTrue(mobs.active())
            public_deaths = {}
            public_counts = {20101023: 0, 20101024: 0}

            def record_public_deaths():
                # 尸体可被正式可见集移除；按同次自然死亡回执核算，不能漏掉范围击杀。
                for slot, generation in store.state.world_experience['seen'].items():
                    point = mobs.points[slot]
                    source = point.get('source_point', int(slot))
                    original = STORY_MOBS[10001].get(source)
                    if original is None or original[0] not in public_counts:
                        continue
                    template = original[0]
                    self.assertEqual(point['template_id'], template)
                    for gen in range(1, generation + 1):
                        target = mobs._actor_id(slot, gen)
                        token = f'{mobs.scene}:{target}:{gen}'
                        if token in public_deaths:
                            continue
                        self.assertIn(token, mobs.state['deaths'], (slot, generation, mobs.state['deaths']))
                        if target in mobs.state['mobs']:
                            defeated = mobs.state['mobs'][target]
                            self.assertEqual(defeated['hp'][0], 0)
                            self.assertFalse(defeated['alive'])
                        public_deaths[token] = (slot, source, target, gen)
                        public_counts[template] += 1
                        print(f'opening career={career} quest=19 point={source} slot={slot} template={template} '
                              f'defeated={public_counts[template]} generation={gen} '
                              f'public_deaths={len(public_deaths)} casts={self.flow} '
                              f'level={session.role["level"]} hp={store.state.powers[0][0]}', flush=True)
                self.assertEqual(store.state.story_opening['bits'],
                                 min(2, public_counts[20101023])*9 + min(8, public_counts[20101024]))

        # 初始可见成员足够2高手/8弟子；主动目标限于这批RID，计数包含范围附带击杀。
            self.sample(294501, 308985)
            for _ in range(3):
                mobs.poll_replies()
            initial_batch = {target for target in mobs.visible
                             if mobs.state['mobs'][target]['template_id'] in public_counts}
            for template, required in ((20101023, 2), (20101024, 8)):
                self.assertGreaterEqual(sum(mobs.state['mobs'][target]['template_id'] == template
                                            for target in initial_batch), required)
            for template, required in ((20101023, 2), (20101024, 8)):
                while public_counts[template] < required:
                    self.submit(19, -1)
                    candidates = [mob for target, mob in mobs.state['mobs'].items()
                                  if target in initial_batch and mob['alive'] and mob['template_id'] == template]
                    self.assertTrue(candidates, (template, public_counts, public_deaths))
                    mob = min(candidates, key=lambda item: item['point_id'])
                    slot, target, generation = mob['point_id'], mob['actor'], mob['generation']
                    x, y, z, layer = mob['physical_position']
                    self.sample(x-40, y, z, layer)
                    for _ in range(3):
                        mobs.poll_replies()
                    self.assertIn(target, mobs.visible)
                    self.assertGreater(mob['hp'][0], 0)
                    token = f'{mobs.scene}:{target}:{generation}'
                    for _ in range(120):
                        self.sample(x-40, y, z, layer)
                        self.flow += 1
                        session.handle_request(0x172, request(ROOTS[career], self.flow, target, actor=actor))
                        record_public_deaths()
                        for _ in range(14):
                            self.clock.now += .1
                            self.sample(x-40, y, z, layer)
                            mobs.accepted(session.active[0].poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            record_public_deaths()
                        if token in public_deaths or public_counts[template] >= required:
                            break
                    self.assertTrue(token in public_deaths or public_counts[template] >= required,
                                  (slot, public_counts, session.active[0].entry_skills.last_result,
                                   self.fixture.events[-8:]))
                    saved = copy.deepcopy(store.state.story_opening)
                    mobs.accepted([])
                    mobs.poll_replies()
                    self.assertEqual(store.state.story_opening, saved)
                    session.world_experience.settle()
            # 普攻范围附带击杀须保留真实账本，任务目标只按上限编码。
            self.assertGreaterEqual(public_counts[20101023], 2)
            self.assertGreaterEqual(public_counts[20101024], 8)
            self.assertGreaterEqual(len(public_deaths), 10)
            self.assertEqual(store.state.story_opening['bits'], 26)
            self.assertFalse(session.world_experience.pending)
            saved = store.path.read_bytes()
            self.assertEqual(session.world_experience.settle(), [])
            self.assertEqual(store.path.read_bytes(), saved)
            cold = PurchaseStore(store.path, actor, store.policies)
            self.assertEqual(cold.state.story_opening, store.state.story_opening)
            self.assertEqual(cold.state.world_experience, store.state.world_experience)
            self.submit(19)
            self.submit(20, -1)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(20, 4, 134)))
            self.submit(20)
            silver = store.state.wallets['bound_silver']
            self.submit(6)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 120)
            self.assertEqual(store.state.story_opening['quest'], 7)
            weapon, = [item for item in store.state.items if item.template_id == {1:6102002, 0:6502002}[career]]
            self.assertEqual(weapon.flags, 1)
            print(f'opening career={career} completed=17,18,19,20,6 next=7 casts={self.flow} '
                  f'level={session.role["level"]}', flush=True)

            self.submit(7, -1)
            self.sample(303400, 298700)
            self.assertIn(0x3fd, map(op, story.poll()))
            self.load(10043)
            dungeon = session.dungeon
            self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10102, 9))
            for x, y, layer in ((303788, 298754, 1), (304147, 298754, 0)):
                self.sample(x, y, layer=layer)
                dungeon.poll_replies()
                self.assertEqual(store.state.story_opening['bits'], 0)
            self.sample(303788, 298754)
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 1)
            self.submit(7, -1)
            self.fight_story_enemies(career, 9, 1, 2, max_casts=360)
            self.assertEqual(dungeon.context['phase'], 'complete')
            self.assertIsNotNone(dungeon.return_at)
            self.clock.now = max(self.clock.now, dungeon.return_at)
            self.sample(301469, 298420)
            self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
            self.assertEqual(len(store.state.travel['pending']['previous_instance']['dead']), 9)
            self.load(10001)
            silver = store.state.wallets['bound_silver']
            self.submit(7)
            self.submit(7, -1)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 130)
            self.assertEqual(store.state.story_opening['quest'], 21)
            self.sample(303768, 292887, layer=1)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
            self.submit(21, -1)
            self.sample(303768, 292887)
            self.assertIn(q.EVENT_NOTIFY, map(op, story.poll()))
            self.submit(21)
            self.submit(22, -1)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(22, 0, 212)))
            self.submit(22)
            self.submit(8)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 130 + 120)
            self.assertEqual(store.state.story_opening['quest'], 9)
            print(f'opening career={career} completed=7,21,22,8 next=9 casts={self.flow} '
                  f'level={session.role["level"]}', flush=True)

            self.submit(9, -1)
            self.sample(295200, 275700)
            self.assertIn(0x3fd, map(op, story.poll()))
            self.load(10044)
            self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10103, 37))
            self.fight_story_enemies(career, 37, 0, 1, max_casts=360)
            self.assertEqual(dungeon.context['phase'], 'complete')
            self.submit(9, -1)
            for x, y, layer in ((292000, 264500, 0), (292121, 266786, 1), (292321, 266786, 0)):
                self.sample(x, y, layer=layer)
                dungeon.poll_replies()
                self.assertEqual(store.state.story_opening['bits'], 1)
            self.sample(292121, 266786)
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 2)
            self.assertIn(0x3fd, map(op, self.send(0x4e2f, struct.pack('>i', 0))))
            self.assertEqual(len(store.state.travel['pending']['previous_instance']['dead']), 37)
            self.load(10001)
            silver = store.state.wallets['bound_silver']
            self.submit(9)
            self.submit(9, -1)
            self.submit(10, -1)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 200)
            held, committed = rows(store.state.story_opening, session.role['level'],
                                   session.calendar.force_quick.clock())
            self.assertEqual({row.quest_id for row in held}, {10})
            self.assertEqual(committed, set(JIUHUA[:JIUHUA.index(10)]))
            self.assertEqual(len(reward_tokens(store.state.story_opening)), 8)
            self.assertIs(self.session, session)
            self.assertIs(self.store, store)
            self.assertEqual(session.role['actor_id'], actor)
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
            print(f'opening career={career} completed=9 next=10 casts={self.flow} level={session.role["level"]} '
                  f'public_deaths={len(public_deaths)} silver={store.state.wallets["bound_silver"]} '
                  f'experience={store.state.actor_experience["current"]} same_session_store=True', flush=True)

    def test_taibai_new_actor_continuous_offline_chain_to_hangzhou5414(self):
        c = self.case
        c.check_fresh_bamboo(1)
        c.continue_water_pavilion(1)
        # 单角色九华全前缀，不调用checkpoint或写任务/成功状态。
        self.continue_jiuhua.__func__(c, 1)
        self.return_to_school()
        c.reload(10009)
        self.school_objectives((11, 3952, 3953, 3954, 3601))
        import struct
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from static.test_career_session_integration import op
        from story_places import TOURS
        c = self.case
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        tour = TOURS[10526]
        area, = catalog().regions(tour.world, tour.area)
        c.sample(area['x'], area['y'])
        c.submit(3902, -1)
        self.assertIn(1021, map(op, story.poll()))
        loaded = c.load(10526)
        self.assertEqual([p for p in loaded if op(p) == 5005], [build_generic_event(0, tour.event, cue) for cue in tour.start])
        d = c.session.dungeon
        began = d.reference_run_started
        c.clock.now = max(c.clock.now, began + tour.duration - 0.01)
        c.sample(area['x'], area['y'])
        self.assertFalse(d.poll_replies())
        c.submit(3902, -1)
        c.clock.now = max(c.clock.now, began + tour.duration)
        c.sample(area['x'], area['y'])
        completed = d.poll_replies()
        self.assertIn(1021, map(op, completed))
        self.assertEqual(c.store.state.travel['pending']['previous_instance']['phase'], 'complete')
        self.assertEqual([p for p in completed if op(p) == 5005], [build_generic_event(0, tour.event, cue) for cue in (*tour.finish, *tour.stop)])
        c.load(10009)
        self.school_claim(3902)
        self.school_objectives((3917, 3602, 3603, 3626, 3627))
        self.school_public_kills(3927)
        self.school_claim(3604)
        self.school_objectives((3919, 3946, 3605, 3632, 3949, 3951, 3633))
        self.assertEqual(c.store.state.story_opening['quest'], 3606)
        guide = c.meet(11)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 1010300301, 0))))
        def trial_height(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                z = query['seed_z']
                self.assertTrue(c.terrain.receive(dict(query, kind='npc_height_result', points=[dict(point, ok=True, wire_z=z, physical_z=z * 2, z_factor=2) for point in query['points']])))
        c.terrain.bind(trial_height)
        c.load(10500)
        event = d.school_event
        self.assertEqual(len(d.rows), 16)
        c.clock.now += 6
        self.school_poll((271391, 340212, 28740, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(5758), self.school_listen(event, (271391, 340212, 28740, 0)))
        for start, stop, waiting in ((0, 5, (271391, 342100)), (5, 10, (269500, 340212)), (10, 15, (271391, 338320))):
            self.school_fight(event, 1, start, stop, waiting=(*waiting, 28740, 0))
            if stop < 15:
                self.school_listen(event, (*waiting, 28740, 0))
        self.assertEqual(event.step, 18)
        self.school_listen(event, (264702, 340532, 29415, 0))
        self.taibai_walk(event, '189')
        self.school_fight(event, 1, 15, 16)
        self.assertEqual(len(d.context['dead']), 16)
        self.assertIn(event.cue(9994, c.session.npcs.owner), self.school_listen(event, (270965, 340561, 28740, 0)))
        self.taibai_walk(event, '15')
        self.assertIn(event.cue(331091), self.school_listen(event, (271000, 340400, 28740, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll((271000, 340400, 28740, 0))))
        c.terrain.bind(c.bridge_reply)
        c.load(10009)
        self.school_claim(3606)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3606, 3939, 10009)

        import quest_protocol as q
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        self.school_objectives((3939,))
        self.assertNotIn(q.EVENT_NOTIFY, map(op, c.talk(3940, 0, 21)))
        story = c.session.calendar.force_quick.story
        self.assertIn(1021, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16227)
        c.submit(3940, -1)
        c.load(10009)
        self.school_objectives((3940, 3947, 3607, 3608, 3905, 3906, 3907, 3929, 3609, 3930, 3931, 3941, 3610))
        self.school_public_kills(3909)
        self.school_objectives((3921, 3932, 3611))
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3611, 3612, 10009)

        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        c.submit(3612, -1)
        c.sample(344658, 352497, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(344658, 352497)
        self.assertIn(1021, map(op, story.poll()))
        c.load(10501)
        d, skills = (c.session.dungeon, c.session.active[0])
        event = d.school_event
        self.assertEqual([row['template_id'] for row in d.rows], [20103029] * 20 + [20103002] * 13)
        self.school_poll((343368, 355245, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(3387), self.school_listen(event, (354300, 342400, 1000, 0)))
        self.school_fight(event, 1, 0, 10)
        self.assertEqual(event.step, 11)
        self.assertIn(event.cue(3392), self.school_listen(event, (354300, 342400, 1000, 0)))
        self.school_fight(event, 1, 10, 20)
        self.assertEqual(event.step, 22)
        self.school_listen(event, (358400, 336000, 1000, 0))
        self.school_poll((358400, 336000, 1000, 1))
        self.assertFalse(event.next_line)
        packets = self.school_listen(event, (358400, 336000, 1000, 0))
        self.assertEqual(list(map(op, packets)).count(1331), 10)
        self.assertIn(event.cue(21960, c.session.npcs.points['50']['actor']), packets)
        self.assertIn(skills.learn_packet, packets)
        self.assertEqual(event.step, 24)
        self.assertGreaterEqual(c.store.state.powers[4][0], 500)
        self.school_fight(event, 1, 20, 33, training=(20, 16400000, 90))
        self.assertEqual((event.step, len(d.context['dead'])), (51, 33))
        c.submit(3612, -1)
        self.school_poll((362281, 335760, 1000, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(341757), self.school_listen(event, (362281, 335760, 1000, 0)))
        self.taibai_walk(event, '269', route=event.paths['269'])
        self.assertIn(event.cue(341871), self.school_listen(event, (362281, 335760, 1000, 0)))
        self.taibai_walk(event, '61', route=event.paths['61'])
        self.assertIn(event.cue(341947, c.session.npcs.points['50']['actor']), self.school_listen(event, (362281, 335760, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll((362281, 335760, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']), (362281, 335760))
        self.school_claim(3612)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(3612, 3912, 10009)

        c = self.case
        actor, before = (c.role['actor_id'], copy.deepcopy(c.store.state))
        c.submit(3613, -1)
        self.school_objectives((3912,))
        c.submit(3613, -1)
        self.school_objectives((3944,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (3613, 0))
        self.school_claim(3613)
        self.assertEqual(c.store.state.items, before.items)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3613'], dict(career=1, level=c.reward_levels['3613'], skills=[1103200]))
        self.school_finish(3613, 3614, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3613'], dict(career=1, level=c.reward_levels['3613'], skills=[1103200]))
        after = copy.deepcopy(c.store.state)
        for qid in (3912, 3944):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        c.submit(3614, -1)
        c.sample(342787, 361701, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(342787, 361701)
        self.assertIn(1021, map(op, story.poll()))
        c.load(10502)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        self.assertEqual(len(d.rows), 66)
        for begin, start, stop in event.batch_spans:
            point = d.rows[start]['position']
            self.school_listen(event, (point['x'] - 40, point['y'], 1000, point['layer']))
            self.assertEqual(event.step, begin)
            self.school_fight(event, 1, start, stop)
            c.submit(3614, -1)
        self.assertEqual((event.step, len(d.context['dead'])), (73, 66))
        self.school_listen(event, (334800, 378000, 1000, 0))
        self.school_poll((334800, 378000, 1000, 1))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(336279, c.session.npcs.points['168']['actor']), self.school_listen(event, (334800, 378000, 1000, 0)))
        self.taibai_walk(event, '168', route=event.stage['arrival'])
        self.assertIn(event.cue(347565, c.session.npcs.points['168']['actor']), self.school_listen(event, (334548, 378457, 1000, 0)))
        self.assertEqual((event.step, d.context['phase']), (77, 'complete'))
        self.assertIn(1021, map(op, self.school_poll((334548, 378457, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']), (334800, 378000))
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(3614)
        self.assertEqual(c.store.state.powers, powers)
        after = copy.deepcopy(c.store.state)
        self.school_finish(3614, 3938, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        self.assertEqual(c.store.state.equipped, after.equipped)

        import struct
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        c.submit(3615, -1)
        self.school_objectives((3938, 3922, 3615, 3616))
        c.submit(3617, -1)
        doctor = c.meet(169)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', doctor, 1010303801, 0))))
        c.load(10503)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        self.assertEqual([row['template_id'] for row in d.rows], [20103019] * 13 + [20103031] * 5 + [20103015])
        route = event.stage['actor_paths']['278']
        self.assertIn(event.cue(1515), self.school_listen(event, (*route[0][:3], route[0][3])))
        self.taibai_walk(event, '278')
        self.assertEqual(event.step, 2)
        for start, stop, following in ((0, 6, 9), (6, 13, 17)):
            self.school_fight(event, 1, start, stop)
            c.submit(3617, -1)
            p = d.rows[stop - 1]['position']
            self.school_listen(event, (p['x'] - 40, p['y'], 1000, p['layer']))
            self.assertEqual(event.step, following)
        self.school_fight(event, 1, 13, 19)
        self.assertEqual((event.step, len(d.context['dead'])), (23, 19))
        c.submit(3617, -1)
        self.taibai_walk(event, '126')
        route = event.stage['actor_paths']['126']
        endpoint = (*route[-1][:3], route[-1][3])
        self.assertIn(event.cue(1371), self.school_listen(event, endpoint))
        self.assertEqual((event.step, d.context['phase']), (25, 'complete'))
        self.assertIn(1021, map(op, self.school_poll(endpoint)))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']), (304786, 367097))
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(3617)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening['skill_grants']['3617'], dict(career=1, level=c.reward_levels['3617'], skills=[2101001]))
        after = copy.deepcopy(c.store.state)
        self.school_finish(3617, 3945, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (3615, 3616, 3617):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        import struct
        from native_buff_protocol import build_buff_add
        from npc_protocol import build_npc_function_response
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.school_objectives((3945, 3914, 3934, 3935, 3948, 3618))
        c.submit(3936, -1)
        guide = c.session.npcs.points['323']['actor']
        option = struct.pack('>QiI', guide, 1010300701, 0)
        wrong = c.session.npcs.points['90']['actor']
        self.assertIn(build_npc_function_response(wrong, 1010300701, error=-1), c.send(5402, struct.pack('>QiI', wrong, 1010300701, 0)))
        c.meet(323)
        packets = c.send(5402, option)
        self.assertIn(build_npc_function_response(guide, 1010300701, error=0), packets)
        skills = c.session.active[0]
        buffs = skills.entry_skills.state['buffs'][str(actor)]
        for buff, group, duration in ((11026, 11023, 15000), (11029, 11017, 2000)):
            rec = buffs[str(buff)]
            self.assertEqual((rec['group'], rec['source']), (group, guide))
            self.assertIn(build_buff_add(actor, buff, guide, rec['serial'], duration), packets)
        saved = copy.deepcopy(c.store.state)
        self.assertIn(build_npc_function_response(guide, 1010300701, error=-1), c.send(5402, option))
        self.assertEqual(c.store.state, saved)
        self.school_claim(3936)
        c.clock.now += 15
        c.sample(287483, 355547)
        skills.poll_replies()
        buffs = skills.entry_skills.state['buffs'].get(str(actor), {})
        self.assertNotIn('11026', buffs)
        self.assertNotIn('11029', buffs)
        self.school_objectives((3937, 3619, 3915, 3916, 3620))
        self.assertNotIn('descent_at', c.store.state.story_opening)
        for qid in (3621, 3623):
            self.school_public_kills(qid)
        after = copy.deepcopy(c.store.state)
        self.assertFalse(after.world_experience['pending'])
        self.assertEqual(after.story_opening['skill_grants']['3621'], dict(career=1, level=c.reward_levels['3621'], skills=[16103001]))
        self.school_finish(3623, 3624, 10009)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (3618, 3619, 3620, 3621, 3623):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        import struct
        import quest_protocol as q
        from story_places import ALTAR_SUMMIT
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        story = c.session.calendar.force_quick.story
        c.submit(3624, -1)
        c.sample(315991, 290856, 34743, 1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(315991, 290856, 34743, 0)
        self.assertIn(1021, map(op, story.poll()))
        c.load(10504)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        self.assertEqual([row['template_id'] for row in d.rows], [20103043] * 4 + [20103049])
        self.school_poll((315777, 291522, 1000, 1))
        self.assertEqual(event.step, 0)
        self.school_poll((315777, 291522, 1000, 0))
        self.assertEqual(event.step, 1)
        self.assertIn(event.cue(68310), self.school_listen(event, (315777, 291522, 1000, 0)))
        self.school_fight(event, 1, 0, 4)
        self.assertEqual(event.step, 6)
        c.submit(3624, -1)
        self.assertIn(event.cue(81513), self.school_listen(event, (317659, 289361, 1000, 1)))
        self.assertIn(1021, map(op, self.school_poll((317659, 289361, 1000, 1))))
        c.load(10504)
        event = d.school_event
        self.assertEqual(event.step, 7)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y'], c.session.travel.location['layer']), (ALTAR_SUMMIT['x'], ALTAR_SUMMIT['y'], ALTAR_SUMMIT['layer']))
        summit = (ALTAR_SUMMIT['x'], ALTAR_SUMMIT['y'], 1000, ALTAR_SUMMIT['layer'])
        self.assertIn(event.cue(53859), self.school_listen(event, summit))
        self.school_fight(event, 1, 4, 5)
        self.assertEqual((event.step, len(d.context['dead'])), (9, 5))
        self.school_listen(event, summit)
        self.assertIn(event.cue(63213), self.school_listen(event, summit))
        self.assertEqual((event.step, d.context['phase']), (11, 'active'))
        self.school_poll(summit)
        self.assertEqual(event.step, 11)
        c.submit(3624, -1)
        guide = c.meet(373)
        self.assertIn(event.cue(80761, guide), self.school_poll((236624, 367322, 1000, 0)))
        self.assertEqual((event.step, d.context['phase']), (12, 'complete'))
        self.assertIn(1021, map(op, self.school_poll((236624, 367322, 1000, 0))))
        c.load(10009)
        self.assertEqual((c.session.travel.location['x'], c.session.travel.location['y']), (236624, 367322))
        self.school_claim(3624)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, c.talk(3943, 0, 21)))
        self.assertIn(1021, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16227)
        c.load(10009)
        self.school_objectives((3943, 3625))
        self.assertEqual(c.store.state.story_opening['skill_grants']['3625'], dict(career=1, level=c.reward_levels['3625'], skills=[2110001]))
        c.submit(3628, -1)
        guide = c.meet(350)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 8000301, 0))))
        c.load(10010)
        self.school_objectives((3628,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits'], c.store.state.story_opening['route']), (5414, 0, 1))
        after = copy.deepcopy(c.store.state)
        self.school_finish(3628, 5414, 10010)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        saved = copy.deepcopy(c.store.state)
        for qid in (3624, 3625, 3628):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, saved)
        self.finish_continuous()

    def test_zhenwu_new_actor_continuous_offline_chain_to_hangzhou5414(self):
        import struct
        import quest_protocol as q
        from intro_protocol import build_generic_event
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from story_opening import SCHOOL_TARGETS, rows
        from story_places import TOURS
        c = self.case
        c.check_fresh_bamboo(0)
        c.continue_water_pavilion(0)
        # 单角色九华全前缀，不调用checkpoint或写任务/成功状态。
        self.continue_jiuhua.__func__(c, 0)
        self.return_to_school()
        c.reload(10007)
        actor = c.role['actor_id']
        story = c.session.calendar.force_quick.story
        for qid in (15, 31200, 31242, 31237, 31201):
            self.assertEqual(c.store.state.story_opening['quest'], qid)
            for target in SCHOOL_TARGETS[qid]:
                c.submit(qid, -1)
                if target['kind'] == 'QRT_NPC_TALK':
                    packets = c.talk(qid, target['index'], target['instance'])
                else:
                    self.assertEqual(target['kind'], 'QRT_ENTER_AREA')
                    c.sample(target['x'], target['y'], layer=target['layer'] + 1)
                    story.poll()
                    self.assertEqual(c.store.state.story_opening['bits'], 0)
                    c.sample(target['x'], target['y'], layer=target['layer'])
                    packets = story.poll()
                self.assertIn(q.EVENT_NOTIFY, map(op, packets))
            silver = c.store.state.wallets['bound_silver']
            granted = c.submit(qid)
            c.submit(qid, -1)
            if qid == 15:
                self.assertIn(c.session.active[0].learn_packet, granted)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (31250, 0))
        c.submit(30601, -1)
        guide = c.meet(3)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 1011801501, 0))))
        tour = TOURS[13708]
        loaded = c.load(13708)
        self.assertEqual([packet for packet in loaded if op(packet) == 5005], [build_generic_event(0, tour.event, cue) for cue in tour.start])
        dungeon = c.session.dungeon
        started = dungeon.reference_run_started
        c.clock.now = max(c.clock.now, started + tour.duration - 0.01)
        c.sample(192117, 316320)
        dungeon.poll_replies()
        self.assertEqual(c.store.state.story_opening['bits'], 0)
        c.submit(31250, -1)
        c.clock.now = max(c.clock.now, started + tour.duration)
        c.sample(192117, 316320)
        completed = dungeon.poll_replies()
        self.assertIn(1021, map(op, completed))
        self.assertEqual(c.store.state.story_opening['bits'], 1)
        c.load(10007)
        c.submit(31250)
        c.submit(31250, -1)
        silver = c.store.state.wallets['bound_silver']
        experience = c.store.state.actor_experience['current']
        c.submit(30601)
        c.submit(30601, -1)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (31203, 0))
        held, done = rows(c.store.state.story_opening, c.session.role['level'], c.session.calendar.force_quick.clock())
        self.assertIn(30601, done)
        self.assertIn(31203, {r.quest_id for r in held})
        self.assertEqual(PurchaseStore(c.store.path, actor, c.store.policies).state, c.store.state)
        c.reload(10007)
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        self.school_objectives((31203, 31248, 31204, 30602, 30603, 30604, 30607, 31243))
        story = c.session.calendar.force_quick.story
        c.sample(247710, 306051, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(247710, 306051)
        self.assertIn(1021, map(op, story.poll()))
        c.load(13700)
        d = c.session.dungeon
        event = d.school_event
        self.assertEqual([row['template_id'] for row in d.rows], [20118001] * 4 + [20118003] + [20118002] * 6 + [20118003] + [20118001] * 8 + [20118003])
        self.school_poll((248224, 303557, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(2420), self.school_listen(event, (247623, 303557, 1000, 0)))
        self.school_fight(event, 0, 0, 5)
        self.assertEqual(event.step, 6)
        self.school_listen(event, (248018, 303457, 1000, 0))
        self.school_fight(event, 0, 5, 12)
        self.assertEqual(event.step, 14)
        self.school_listen(event, (248018, 303457, 1000, 0))
        self.school_fight(event, 0, 12, 21)
        self.assertEqual(event.step, 24)
        self.assertEqual(len(d.context['dead']), 21)
        self.assertIn(event.cue(9096), self.school_listen(event, (248018, 303457, 1000, 0)))
        self.school_poll((248569, 300406, 1000, 0))
        self.assertFalse(event.next_line)
        c.submit(31241, -1)
        self.assertIn(event.cue(9110), self.school_listen(event, (247968, 300406, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll((247968, 300406, 1000, 0))))
        c.load(10007)
        self.school_claim(31241)
        self.school_claim(30605)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30605, 30606, 10007)

        import struct
        import entity_protocol as wire
        from static.test_career_session_integration import op
        from story_places import CLOUD_LANDING
        c = self.case
        actor = c.role['actor_id']
        self.school_objectives((30606, 30608))
        guide = c.meet(7)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 1011800501, 0))))
        c.load(13701)
        d = c.session.dungeon
        event = d.school_event
        self.assertEqual(event.step, 0)
        guide = c.meet(433)
        point = (*c.session.npcs.position[:2], 1000, 0)
        c.send(5402, struct.pack('>QiI', guide, 1011806503, 0))
        self.assertEqual(event.step, 0)
        c.send(5402, struct.pack('>QiI', guide, 1011806501, 0))
        self.assertEqual(event.step, 1)
        began = c.clock.now
        self.school_poll(point)
        c.clock.now = max(c.clock.now, event.next_line)
        self.school_poll(point)
        deadline = event.next_line
        self.assertAlmostEqual(deadline - began, 60.5)
        c.clock.now = max(c.clock.now, deadline - 0.01)
        self.school_poll(point)
        self.assertEqual(event.step, 1)
        c.submit(30609, -1)
        packets = []
        while event.next_line:
            c.clock.now = max(c.clock.now, event.next_line)
            packets += self.school_poll(point)
        self.assertEqual(event.step, 2)
        self.assertIn(event.cue(3244), packets)
        self.assertIn(1021, map(op, packets))
        c.load(13701)
        event = d.school_event
        self.assertEqual(d.context['location'], CLOUD_LANDING)
        landing = (CLOUD_LANDING['x'], CLOUD_LANDING['y'], 1000, CLOUD_LANDING['layer'])
        self.assertIn(event.cue(3364, c.session.npcs.points['442']['actor']), self.school_listen(event, landing))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll(landing)))
        c.load(10007)
        self.school_claim(30609)
        story = c.session.calendar.force_quick.story
        c.sample(174285, 311396, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(174285, 311396)
        self.assertIn(1021, map(op, story.poll()))
        c.load(13702)
        event = d.school_event
        self.assertIn(event.cue(858), self.school_listen(event, (164972, 315611, 1000, 0)))
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 2)
        self.assertEqual(len(d.context['dead']), 1)
        self.assertIn(event.cue(1500, c.session.npcs.points['186']['actor']), self.school_listen(event, (164972, 315611, 1000, 0)))
        self.school_poll((162341, 317652, 94377, 0))
        selected = event.entity.actor
        def activate():
            return c.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, selected, actor))
        self.assertNotIn(351, map(op, activate()))
        self.school_poll((162290, 317652, 94377, 0))
        self.assertIn(351, map(op, activate()))
        began = c.clock.now
        c.clock.now = max(c.clock.now, began + 1.99)
        self.school_poll((162290, 317652, 94377, 0))
        self.assertEqual(event.step, 3)
        c.submit(30610, -1)
        c.clock.now = max(c.clock.now, began + 2)
        self.school_poll((162290, 317652, 94377, 0))
        self.assertEqual(event.step, 4)
        self.assertIn(event.cue(243), self.school_listen(event, (164972, 315611, 1000, 0)))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll((164972, 315611, 1000, 0))))
        c.load(10007)
        self.school_claim(30610)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30610, 30611, 10007)

        from collections import Counter
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        self.school_objectives((30611, 30612))
        story = c.session.calendar.force_quick.story
        c.submit(30613, -1)
        c.sample(202671, 310637, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(202671, 310637)
        self.assertIn(1021, map(op, story.poll()))
        c.load(13703)
        d, skills = (c.session.dungeon, c.session.active[0])
        event = d.school_event
        self.assertEqual(Counter((row['template_id'] for row in d.rows[:30])), {20118004: 6, 20118006: 24})
        self.assertEqual(Counter((row['template_id'] for row in d.rows[30:])), {20118004: 9, 20118006: 9, 20118005: 6})
        self.school_poll((205398, 311596, 1000, 0))
        self.assertFalse(event.next_line)
        packets = self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertEqual(list(map(op, packets)).count(1331), 15)
        packets = self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertIn(event.cue(1143), packets)
        self.assertIn(skills.learn_packet, packets)
        self.assertEqual(event.step, 2)
        self.assertGreaterEqual(c.store.state.powers[4][0], 500)
        self.school_fight(event, 0, 0, 30, training=(1, 18117001, 75))
        self.assertEqual(event.step, 63)
        self.assertIn(event.cue(195), self.school_listen(event, (204747, 311596, 1000, 0)))
        self.school_fight(event, 0, 30, 54)
        self.assertEqual((event.step, len(d.context['dead'])), (88, 54))
        c.submit(30613, -1)
        self.school_listen(event, (204747, 311596, 1000, 0))
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(1021, map(op, self.school_poll((204747, 311596, 1000, 0))))
        c.load(10007)
        self.school_claim(30613)
        self.assertEqual(c.role['actor_id'], actor)
        self.school_finish(30613, 31209, 10007)

        c = self.case
        actor, before = (c.role['actor_id'], copy.deepcopy(c.store.state))
        c.submit(30614, -1)
        for qid in (31209, 31210):
            self.school_objectives((qid,))
            c.submit(30614, -1)
        self.school_objectives((31211,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (30614, 0))
        self.school_claim(30614)
        grants = copy.deepcopy(c.store.state.story_opening['skill_grants'])
        self.assertEqual(grants, before.story_opening['skill_grants'])
        self.school_finish(30614, 31235, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening['skill_grants'], grants)
        after = copy.deepcopy(c.store.state)
        for qid in (31209, 31210, 31211):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        import struct
        import entity_protocol as wire
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        c.submit(30615, -1)
        story = c.session.calendar.force_quick.story
        self.assertIn(1021, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16104)
        c.load(13704)
        self.school_public_kills(31235)
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits']), (31236, 0))
        self.assertIn(1021, map(op, story.poll()))
        self.assertEqual(c.store.state.travel['pending']['teleport_id'], 16051)
        c.load(10007)
        story.poll()
        gathering = story.gathering
        self.assertEqual(gathering.quest, 31236)
        self.assertEqual(gathering.duration_ms, 2000)
        points = sorted(gathering.points.values(), key=lambda point: point.instance)[:5]
        for count, point in enumerate(points):
            c.submit(31236, -1)
            c.submit(30615, -1)
            c.sample(point.x, point.y, point.z, point.layer + 1)
            story.poll()
            selected = struct.pack('>iQQ', 1, point.actor, actor)
            c.send(wire.ACTIVATE_REQ, selected)
            self.assertIsNone(gathering.collecting)
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertIn(351, map(op, c.send(wire.ACTIVATE_REQ, selected)))
            began = c.session.calendar.force_quick.clock()
            began_sim = c.clock.now
            self.assertAlmostEqual(gathering.collecting[1] - began, 2)
            c.clock.now = max(c.clock.now, began_sim + 1.99)
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertEqual(c.store.state.story_opening['bits'], count)
            c.clock.now = max(c.clock.now, began_sim + 2)
            c.sample(point.x, point.y, point.z, point.layer)
            story.poll()
            self.assertEqual(c.store.state.story_opening['bits'], count + 1)
            self.assertEqual(sum((item.count for item in c.store.state.items if item.template_id == 10518004)), count + 1)
            saved = copy.deepcopy(c.store.state)
            c.send(wire.ACTIVATE_REQ, selected)
            self.assertEqual(c.store.state, saved)
        self.school_claim(31236)
        powers = copy.deepcopy(c.store.state.powers)
        self.school_claim(30615)
        self.assertFalse(any((item.template_id == 10518004 for item in c.store.state.items)))
        self.assertEqual(c.store.state.powers, powers)
        after = copy.deepcopy(c.store.state)
        self.school_finish(30615, 31212, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.powers, powers)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)

        import struct
        import entity_protocol as wire
        from native_items import build_result
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        c.submit(30616, -1)
        self.school_objectives((31212,))
        story = c.session.calendar.force_quick.story
        story.poll()
        gathering = story.gathering
        self.assertEqual((gathering.quest, gathering.duration_ms), (31213, 2000))
        point, = (p for p in gathering.points.values() if p.instance == 40097)
        selected = struct.pack('>iQQ', 1, point.actor, actor)
        c.sample(point.x, point.y, point.z, point.layer + 1)
        story.poll()
        c.send(wire.ACTIVATE_REQ, selected)
        self.assertIsNone(gathering.collecting)
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertIn(351, map(op, c.send(wire.ACTIVATE_REQ, selected)))
        began = c.clock.now
        c.clock.now = max(c.clock.now, began + 1.99)
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertEqual(c.store.state.story_opening['bits'], 0)
        c.submit(31213, -1)
        c.clock.now = max(c.clock.now, began + 2)
        c.sample(point.x, point.y, point.z, point.layer)
        story.poll()
        self.assertEqual(c.store.state.story_opening['bits'], 1)
        self.school_claim(31213)
        plant, = (item for item in c.store.state.items if item.template_id == 10518006)
        self.assertEqual(plant.count, 1)
        deer = c.meet(462)
        wrong = struct.pack('>BBHBQHHHi', 3, 2, plant.position, 1, c.session.npcs.points['214']['actor'], 1, 0, 0, 706)
        self.assertIn(build_result(3, -1, 10518006, 706), c.send(16000, wrong))
        feed = struct.pack('>BBHBQHHHi', 3, 2, plant.position, 1, deer, 1, 0, 0, 706)
        self.assertIn(build_result(3, 0, 10518006, 706), c.send(16000, feed))
        self.assertFalse(any((item.template_id == 10518006 for item in c.store.state.items)))
        saved = copy.deepcopy(c.store.state)
        c.send(16000, feed)
        self.assertEqual(c.store.state, saved)
        self.school_claim(31244)
        self.school_objectives((31249, 30616))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30616'], dict(career=0, level=c.reward_levels['30616'], skills=[1103200]))
        c.submit(30617, -1)
        doctor = c.meet(50)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', doctor, 1011802100, 0))))
        c.load(13705)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        self.assertEqual(len(d.rows), 1)
        self.school_poll((249737, 361493, 1000, 1))
        self.assertFalse(event.next_line)
        point = (249737, 361493, 1000, 0)
        self.assertIn(event.cue(107), self.school_listen(event, point))
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 2)
        c.submit(30617, -1)
        self.assertIn(event.cue(192, c.session.npcs.points['83']['actor']), self.school_listen(event, point))
        self.assertEqual(event.step, 3)
        self.school_poll(point)
        self.assertFalse(event.next_line)
        c.meet(84)
        p = c.session.npcs.points['84']
        self.assertIn(event.cue(204), self.school_listen(event, (p['x'], p['y'], 1000, p['layer'])))
        self.assertEqual((event.step, d.context['phase']), (4, 'complete'))
        self.assertIn(1021, map(op, self.school_poll((p['x'], p['y'], 1000, p['layer']))))
        c.load(10007)
        self.school_claim(30617)
        self.school_objectives((31214, 31215, 31216, 31245, 30618))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30618'], dict(career=0, level=c.reward_levels['30618'], skills=[2101001]))
        after = copy.deepcopy(c.store.state)
        self.school_finish(30618, 31217, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (30616, 30617, 30618):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        self.school_objectives((31217,))
        self.school_public_kills(31218)
        self.school_objectives((30619, 31221, 31222, 30621, 31223, 31224, 30622))
        self.school_public_kills(31225)
        self.school_objectives((31226, 30623, 31227, 31238, 31239, 30631))
        after = copy.deepcopy(c.store.state)
        self.assertFalse(after.world_experience['pending'])
        self.school_finish(30631, 30624, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (30619, 30621, 30622, 30623, 30631):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        import struct
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        story = c.session.calendar.force_quick.story
        c.submit(30624, -1)
        c.sample(278242, 314449, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(278242, 314449)
        self.assertIn(1021, map(op, story.poll()))
        c.load(13706)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        guide = c.session.npcs.points['90']
        self.assertIn(event.cue(1111), self.school_listen(event, (guide['x'], guide['y'], event.roof[0][2], guide['layer'])))
        for _ in range(16):
            self.school_poll((guide['x'], guide['y'], event.roof[event.landing][2], guide['layer']))
            if event.step != 1:
                break
            c.clock.now = max(c.clock.now, event.land_at + 0.001 if event.land_at is not None else c.clock.now + 0.001)
        self.assertEqual((event.step, event.landing), (2, len(event.roof) - 1))
        self.assertEqual((guide['x'], guide['y'], guide['layer']), (*event.road[0][:2], 0))
        for _ in range(24):
            if event.walk.waypoint == len(event.road):
                break
            self.school_poll((guide['x'], guide['y'], event.road[event.walk.waypoint - 1][2], 0))
            c.clock.now = max(c.clock.now, max(c.clock.now + 0.001, event.walk.arrival))
        self.assertEqual(event.walk.waypoint, len(event.road))
        self.school_poll((277047, 293835, event.road[-1][2], 1))
        self.assertEqual(event.step, 2)
        self.school_poll((277047, 293835, event.road[-1][2], 0))
        self.assertEqual(event.step, 3)
        point = (guide['x'], guide['y'], 1000, 0)
        self.assertIn(event.cue(1099), self.school_listen(event, point))
        self.assertEqual(len(d.rows), 1)
        self.assertEqual(d.rows[0]['template_id'], 20118027)
        self.school_fight(event, 0, 0, 1)
        self.assertEqual(event.step, 5)
        c.submit(30624, -1)
        self.assertIn(event.cue(813), self.school_listen(event, point))
        self.assertEqual((event.step, d.context['phase']), (6, 'complete'))
        self.assertIn(1021, map(op, self.school_poll(point)))
        c.load(10007)
        self.school_claim(30624)
        self.school_objectives((30625,))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30625'], dict(career=0, level=c.reward_levels['30625'], skills=[18108001]))
        guide = c.meet(79)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 1011804801, 0))))
        c.load(13707)
        self.school_public_kills(31228)
        self.assertIn(1021, map(op, story.poll()))
        c.load(10007)
        self.school_objectives((30626, 31230, 31231, 30627))
        after = copy.deepcopy(c.store.state)
        from gm_online_level import xp_thresholds
        self.school_finish(30627, 30628, 10007)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (30624, 30625, 30626, 30627):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)

        import struct
        from static.test_career_session_integration import op
        c = self.case
        actor = c.role['actor_id']
        before = copy.deepcopy(c.store.state)
        story = c.session.calendar.force_quick.story
        c.submit(30628, -1)
        c.sample(254171, 301391, layer=1)
        self.assertNotIn(1021, map(op, story.poll()))
        c.sample(254171, 301391)
        self.assertIn(1021, map(op, story.poll()))
        c.load(13709)
        d, event = (c.session.dungeon, c.session.dungeon.school_event)
        self.school_poll((248043, 304574, 1000, 0))
        self.assertFalse(event.next_line)
        self.assertIn(event.cue(2158, c.session.npcs.points['99']['actor']), self.school_listen(event, (248043, 304574, 1000, 1)))
        self.assertEqual([row['template_id'] for row in d.rows], [20118026])
        self.school_fight(event, 0, 0, 1)
        self.assertEqual((event.step, len(d.context['dead'])), (2, 1))
        c.submit(30628, -1)
        self.assertIn(event.cue(622, c.session.npcs.points['110']['actor']), self.school_listen(event, (247577, 306625, 1000, 0)))
        self.assertEqual(event.step, 3)
        self.school_poll((248010, 310029, 1000, 1))
        self.assertFalse(event.next_line)
        c.meet(88)
        point = (248010, 310029, 1000, 1)
        packets = self.school_listen(event, point)
        self.assertEqual([int.from_bytes(packet[12:16], 'big') for packet in packets if op(packet) == 351], [66020, 66022])
        powers = copy.deepcopy(c.store.state.powers)
        self.assertIn(event.cue(1338), self.school_listen(event, point))
        self.assertEqual((event.step, d.context['phase']), (5, 'complete'))
        self.assertEqual(c.store.state.powers, powers)
        self.assertIn(1021, map(op, self.school_poll(point)))
        c.load(10007)
        self.school_claim(30628)
        self.school_objectives((31232, 31233, 31234, 30629))
        self.assertEqual(c.store.state.story_opening['skill_grants']['30629'], dict(career=0, level=c.reward_levels['30629'], skills=[2110001]))
        c.submit(30630, -1)
        guide = c.meet(82)
        self.assertIn(1021, map(op, c.send(5402, struct.pack('>QiI', guide, 1011804902, 0))))
        c.load(10010)
        self.school_objectives((30630,))
        self.assertEqual((c.store.state.story_opening['quest'], c.store.state.story_opening['bits'], c.store.state.story_opening['route']), (5414, 0, 0))
        after = copy.deepcopy(c.store.state)
        self.school_finish(30630, 5414, 10010)
        self.assertEqual(c.role['actor_id'], actor)
        self.assertEqual(c.store.state.story_opening, after.story_opening)
        self.assertEqual(c.store.state.world_experience, after.world_experience)
        for qid in (30628, 30629, 30630):
            c.submit(qid, -1)
            self.assertEqual(c.store.state, after)
        self.finish_continuous()
