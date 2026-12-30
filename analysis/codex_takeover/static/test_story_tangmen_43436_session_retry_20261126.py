"""43436真实Store/Session验收代码；本路只编译，由父级逐项运行。"""
import copy
import gc
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_43436_session_retry_20261126'
CHECKPOINTS = (0, 2)


class MeridianTerrain:
    """独立采样队列；物理高度/线协议高度均由本次地形输入生成。"""
    def __init__(self):
        self.pos = (205506, 205924, 10230, 0)
        self.calls, self.results = [], {}

    def activate(self, *args):
        pass

    def player_sample(self, *args):
        x, y, z, layer = self.pos
        return dict(physical_position=(x, y, z), position=(x, y, round(z/2), layer), z_factor=2)

    def request(self, scene, owner, mid, points, z):
        key = str(len(self.calls)+1)
        self.calls.append((key, scene, points))
        return key

    def take(self, key):
        return self.results.pop(key, None)

    def complete(self):
        key, scene, points = self.calls[-1]
        z = self.pos[2]
        self.results[key] = dict(scene=scene, points=[dict(**point, ok=True, wire_z=round(z/2),
            physical_z=z, z_factor=2) for point in points])


class Tangmen43436SessionRetryTests(unittest.TestCase):
    def setUp(self):
        # 全部业务导入延迟到真正验收；静态编译不加载Session资源。
        import native_purchase_store
        import story_opening
        from static import test_story_opening
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock

        self.purchase, self.main, self.op = native_purchase_store, story_opening, op
        self.clock = Clock()
        self.clock.now = 100.
        self.run_dir = Path(os.environ.get('STORY_43436_SESSION_RUN_DIR',
            str(OUT/'runs'/f'direct-{time.time_ns()}'))).resolve()
        self.assertTrue(self.run_dir.is_relative_to((OUT/'runs').resolve()))
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.observed = []
        self.flow = test_story_opening.OpeningTests()
        self.addCleanup(self.flow.doCleanups)
        with patch.object(tempfile, 'tempdir', str(self.run_dir)):
            self.flow.setUp()
        self.fixture_root = self.flow.fixture.root
        self.assertTrue(self.fixture_root.is_relative_to(self.run_dir))
        self.addCleanup(self.record)
        self.flow.use_expanded_dungeon_rules()
        self.addCleanup(self.close_current)

    def close_current(self):
        if self.flow.session is not None:
            self.flow.session.close()

    def record(self):
        with (self.run_dir/'observations.json').open('x', encoding='utf8', newline='\n') as stream:
            stream.write(json.dumps(dict(test=self.id(), observations=self.observed,
                fixture_root=str(self.fixture_root),
                boundary='仅合法未完成bits0/2及前章receipt入口夹具；原区域入口/对白，真实Store/commit/原子写；'
                    '地形为完整采样契约夹具。到bits1/3停止，无完成/离场/奖励或fresh全链。'),
                ensure_ascii=False, indent=2)+'\n')

    def load(self, map_id):
        return self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))

    def bind(self):
        self.session, self.store = self.flow.session, self.flow.store
        self.assertIsInstance(self.store, self.purchase.PurchaseStore)
        self.assertIs(self.store, self.session.active[2].store)
        self.d, self.world = self.session.dungeon, self.session.npcs
        self.npc_terrain, self.scene_terrain = MeridianTerrain(), MeridianTerrain()
        self.world.terrain, self.d.terrain = self.npc_terrain, self.scene_terrain
        self.world.clock = self.d.clock = self.session.travel.clock = self.clock
        self.assertTrue(self.store.path.resolve().is_relative_to(self.fixture_root.resolve()))

    def sample(self, x, y, z, layer=0):
        self.npc_terrain.pos = self.scene_terrain.pos = (x, y, z, layer)
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.npc_terrain.complete()
            self.world.poll_replies()
        native = self.world._refresh_native_position()
        self.assertEqual(native, dict(physical_position=(x, y, z),
            position=(x, y, round(z/2), layer), z_factor=2))
        self.assertEqual(self.world.position, native['position'])
        self.assertEqual(self.world.physical_position, native['physical_position'])

    def start_checkpoint(self, step):
        from native_travel_catalog import tables, transfer_location

        self.assertIn(step, CHECKPOINTS)
        self.flow.start(4)
        self.bind()
        route = self.main.story_path(43436, 4)
        self.assertEqual(route[route.index(5427):route.index(43436)+1], (5427, 43436))
        state = copy.deepcopy(self.store.state)
        receipts = [f"{'a'*32}.{qid:064x}" for qid in route[:route.index(43436)] if qid in self.main.PAID]
        state.story_opening.update(quest=43436, bits=step, route=4, receipt=receipts)
        self.store._commit(state)
        self.entry_receipts = copy.deepcopy(self.store.state.story_opening['receipt'])
        self.observed.append(dict(kind='entry_fixture', bits=step, route=4, quest=43436,
            prior_receipt_count=len(receipts), previous_chapter_receipts_are_fixture=True, fresh_chain=False))
        self.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        self.load(10010)
        self.enter_original_area(step)

    def enter_original_area(self, step):
        self.assertEqual(self.session.travel.location['map_id'], 10010)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        story = self.session.calendar.force_quick.story
        self.sample(0, 0, 10230)
        self.assertNotIn(0x3fd, map(self.op, story.poll()))
        self.sample(205506, 205924, 10230, 1)
        self.assertNotIn(0x3fd, map(self.op, story.poll()))
        self.sample(205506, 205924, 10230, 0)
        self.assertIn(0x3fd, map(self.op, story.poll()))
        self.assertEqual(self.store.state.travel['pending']['target']['map_id'], 10757)
        self.load(10757)
        self.event = self.d.school_event
        self.assertEqual((self.event.spec.quest, self.event.spec.event, self.event.step), (43436, 20023, step))
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.event.next_line, 0)
        self.assertEqual(self.event.lines, [])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertLess(self.event.step, self.event.spec.done)
        self.observed.append(dict(kind='original_area_entry', bits=step, scene=10757,
            outside_and_wrong_layer_blocked=True, physical_sample=[205506, 205924, 10230, 0]))

    def start_dialogue(self):
        step = self.event.step
        self.assertIn(step, CHECKPOINTS)
        point = self.world.points['10499']
        z = 12110 if step == 0 else 10233
        self.sample(point['x'], point['y'], z, point['layer'])
        actor = point['actor']
        self.assertIn(actor, self.world.visible)
        if step == 2:
            from npc_protocol import build_npc_talk_response
            self.assertIsNotNone(self.world.interaction_point(actor))
            replies = self.flow.send(0xcdc, struct.pack('>Q', actor))
            self.assertIn(build_npc_talk_response(actor, npc_type=1), replies)
            self.assertEqual(self.world.talking, actor)
        numbers = [(653107, 0), (279, 0), (172, 0)] if step == 0 else [
            (489, actor), (188, actor), (561, 0), (558, actor), (566, 0)]
        expected = [self.event.cue(cue, who) for cue, who in numbers]
        packets = self.d.poll_replies()
        self.assertGreater(self.event.next_line, 0)
        while self.event.lines:
            self.clock.now = self.event.next_line
            packets += self.d.poll_replies()
        self.clock.now = self.event.next_line
        actual = [p for p in packets if self.op(p) == 0x138d and struct.unpack_from('>i', p, 16)[0] == 20023]
        self.assertEqual(actual, expected)
        self.assertEqual(self.event.step, step)
        return expected

    def fail_commit(self):
        store, event = self.store, self.event
        step = event.step
        live, before = store.state, copy.deepcopy(store.state)
        raw, digest = store.path.read_bytes(), store.persisted_sha256
        cache = copy.deepcopy((event.next_line, event.lines))
        talking = self.world.talking
        marker = f'43436-{step}-real-atomic-replace-failed'
        proposals = []

        def fail(source, target):
            self.assertEqual(Path(target), store.path)
            proposed = json.loads(Path(source).read_bytes())
            self.assertEqual(proposed['story_opening']['bits'], step+1)
            self.assertEqual(proposed['story_opening']['receipt'], self.entry_receipts)
            self.assertEqual(proposed['travel']['instance']['phase'], 'active')
            self.assertEqual(store.path.read_bytes(), raw)
            self.assertIs(store.state, live)
            proposals.append(dict(bits=step+1, sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest()))
            raise OSError(marker)

        with patch.object(store, '_commit', wraps=store._commit) as commit:
            with patch.object(self.purchase, '_replace_purchase_bytes', wraps=self.purchase._replace_purchase_bytes) as writer:
                with patch.object(os, 'fsync', wraps=os.fsync) as sync:
                    with patch.object(self.purchase.legacy, 'atomic_replace', side_effect=fail) as atomic:
                        with self.assertRaisesRegex(OSError, marker):
                            self.d.poll_replies()
        commit.assert_called_once()
        writer.assert_called_once()
        atomic.assert_called_once()
        sync.assert_called_once()
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(store.persisted_sha256, digest)
        self.assertEqual(self.world.talking, talking)
        self.assertEqual(list(store.path.parent.glob(store.path.name+'.*.tmp')), [])
        retained = copy.deepcopy((event.next_line, event.lines))
        self.observed.append(dict(kind='real_atomic_failure', bits=step, proposals=proposals,
            cache_before=cache, cache_after_failure=retained, state_and_disk_unchanged=True,
            fsync_called=True, temporary_cleaned=True))
        return before, cache, retained

    def commit_and_stop(self, step, before, expected_cues):
        store, event = self.store, self.event
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            with patch.object(self.purchase, '_replace_purchase_bytes', wraps=self.purchase._replace_purchase_bytes) as writer:
                with patch.object(self.purchase.legacy, 'atomic_replace', wraps=self.purchase.legacy.atomic_replace) as atomic:
                    packets = self.d.poll_replies()
        commit.assert_called_once()
        writer.assert_called_once()
        atomic.assert_called_once()
        persisted = json.loads(store.path.read_bytes())
        self.assertEqual(event.step, step+1)
        self.assertEqual(persisted['story_opening']['bits'], step+1)
        self.assertEqual([p for p in packets if p in expected_cues], [])
        self.assertEqual([self.op(p) for p in packets], [0x4589, 0x1d79] if step == 2 else [])
        self.assertEqual((event.next_line, event.lines), (0, []))
        self.assertIsNone(self.world.talking)
        self.assertIs(self.d.school_event, event)
        self.assertIs(self.flow.session, self.session)
        self.assertIs(self.session.active[2].store, store)
        self.assertEqual(self.store.state.story_opening['receipt'], self.entry_receipts)
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertIsNone(store.state.travel['pending'])
        nodes = copy.deepcopy(before.cultivation['jingmai']['nodes'])
        if step == 2 and not any((n['channel'], n['position']) == (1, 0) for n in nodes):
            nodes.append(dict(channel=1, position=0, level=1))
            nodes.sort(key=lambda n:(n['channel'], n['position']))
        self.assertEqual(store.state.cultivation['jingmai']['nodes'], nodes)
        self.assertEqual(persisted['cultivation']['jingmai']['nodes'], nodes)
        for name in ('items', 'equipped', 'wallets', 'powers', 'actor_experience'):
            self.assertEqual(getattr(store.state, name), getattr(before, name))
        self.assertEqual(store.persisted_sha256, hashlib.sha256(store.path.read_bytes()).hexdigest())
        self.assertIn(event.step, (1, 3))
        self.observed.append(dict(kind='committed_stop', before=step, after=step+1,
            same_controller=True, retry_replayed_cues=False, disk_replacements=1,
            nodes=nodes, phase='active', completion_exit_reward_not_polled=True))

    def cold_reenter(self, step):
        durable = copy.deepcopy(self.store.state.story_opening)
        nodes = copy.deepcopy(self.store.state.cultivation['jingmai'])
        self.session.close()
        self.flow.session = self.flow.fixture.session = None
        self.session = self.store = self.d = self.world = self.event = None
        gc.collect()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.fixture.select(self.flow.session, self.flow.role)
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.assertEqual(self.store.state.story_opening, durable)
        self.assertEqual(self.store.state.cultivation['jingmai'], nodes)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.session.travel.location['map_id'], 10010)
        self.load(10010)
        self.enter_original_area(step)
        self.observed.append(dict(kind='cold_session_reentry', bits=step,
            original_private_scene_restored=False, world_return_and_original_area_reentry=True,
            pending_checkpoint_persisted=True, cache_new_and_empty=True))

    def same_session_case(self, step):
        self.start_checkpoint(step)
        expected = self.start_dialogue()
        before, cache, retained = self.fail_commit()
        self.commit_and_stop(step, before, expected)
        self.assertEqual(retained, cache)
        self.cold_reenter(step+1)
        self.assertEqual(self.event.step, step+1)
        # 恢复到bits1/3即停，不poll移动、完成或离场。

    def cold_failure_case(self, step):
        self.start_checkpoint(step)
        self.start_dialogue()
        self.fail_commit()
        self.cold_reenter(step)
        expected = self.start_dialogue()
        before = copy.deepcopy(self.store.state)
        self.commit_and_stop(step, before, expected)
        self.cold_reenter(step+1)
        self.assertEqual(self.event.step, step+1)

    def test_bits0_same_session_failure_retry_and_cold_saved_bits1(self):
        self.same_session_case(0)

    def test_bits2_same_session_failure_retry_and_cold_saved_bits3(self):
        self.same_session_case(2)

    def test_bits0_failed_commit_cold_session_replays_pending_dialogue_and_stops_at1(self):
        self.cold_failure_case(0)

    def test_bits2_failed_commit_cold_session_replays_pending_dialogue_and_stops_at3(self):
        self.cold_failure_case(2)


if __name__ == '__main__':
    unittest.main()
