"""5453真实Store/Session验收；只提供代码，本路不执行。"""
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

from static.test_story_tangmen_43436_session_retry_20261126 import MeridianTerrain as SampleTerrain

from static.test_story_tangmen_5453_swordforge_retry_20261126 import SCHEDULES

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_5453_swordforge_retry_20261126'


class Tangmen5453SwordForgeSessionRetryTests(unittest.TestCase):
    def setUp(self):
        # 业务导入仅在父级真正运行本方法时发生。
        import native_purchase_store
        import story_opening
        from static import test_story_opening
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock

        self.purchase, self.main, self.op = native_purchase_store, story_opening, op
        self.clock = Clock()
        self.clock.now = 100.
        self.run_dir = Path(os.environ.get('STORY_5453_SESSION_RUN_DIR',
            str(OUT/'session_runs'/f'direct-{time.time_ns()}'))).resolve()
        self.assertTrue(self.run_dir.is_relative_to((OUT/'session_runs').resolve()))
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
                boundary='合法5453 bits0/route4及前章receipt为入口夹具；原区域、自然对白、真实Store写入。'
                    '完整地形队列夹具；冷登录按Travel契约回10010再入。bits1即停，未走战斗、完成、离场、奖励或fresh全链。'),
                ensure_ascii=False, indent=2)+'\n')

    def load(self, map_id):
        return self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))

    def bind(self):
        self.session, self.store = self.flow.session, self.flow.store
        self.assertIsInstance(self.store, self.purchase.PurchaseStore)
        self.assertIs(self.store, self.session.active[2].store)
        self.d, self.world = self.session.dungeon, self.session.npcs
        self.npc_terrain, self.scene_terrain = SampleTerrain(), SampleTerrain()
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
        self.assertEqual(native, dict(physical_position=(x,y,z), position=(x,y,round(z/2),layer), z_factor=2))
        self.assertEqual(self.world.position, native['position'])
        self.assertEqual(self.world.physical_position, native['physical_position'])

    def start_checkpoint(self):
        from native_travel_catalog import tables, transfer_location

        self.flow.start(4)
        self.bind()
        route = self.main.story_path(5453, 4)
        self.assertEqual(route[route.index(5443):route.index(5453)+1],
            (5443,5450,5644,5645,5451,5656,5657,5658,5452,5453))
        state = copy.deepcopy(self.store.state)
        receipts = [f"{'a'*32}.{qid:064x}" for qid in route[:route.index(5453)] if qid in self.main.PAID]
        state.story_opening.update(quest=5453, bits=0, route=4, receipt=receipts)
        self.store._commit(state)
        self.entry_receipts = copy.deepcopy(self.store.state.story_opening['receipt'])
        self.observed.append(dict(kind='entry_fixture', quest=5453, bits=0, route=4,
            prior_receipt_count=len(receipts), previous_chapter_receipts_are_fixture=True, fresh_chain=False))
        self.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        self.load(10010)
        self.enter_original_area(0)

    def enter_original_area(self, step):
        self.assertIn(step, (0,1))
        self.assertEqual(self.session.travel.location['map_id'], 10010)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        story = self.session.calendar.force_quick.story
        self.sample(0, 0, 10591)
        self.assertNotIn(0x3fd, map(self.op, story.poll()))
        self.sample(303989, 185893, 10591, 1)
        self.assertNotIn(0x3fd, map(self.op, story.poll()))
        self.sample(303989, 185893, 10591, 0)
        self.assertIn(0x3fd, map(self.op, story.poll()))
        self.assertEqual(self.store.state.travel['pending']['target']['map_id'], 10705)
        packets = self.load(10705)
        self.event = self.d.hangzhou_battle
        self.assertEqual((self.event.spec.quest,self.event.spec.event,self.event.step), (5453,14006,step))
        self.assertNotIn(self.event.cue(9869), packets)
        self.assertEqual(len(self.d.rows), 46)
        self.assertEqual(self.d.index, 0)
        self.assertEqual(self.d.context['dead'], [])
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual((self.event.next_line,self.event.lines,self.event.last_panel), (0,[],None))
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertLess(self.event.step, self.event.spec.done)
        self.observed.append(dict(kind='original_area_entry', bits=step, scene=10705,
            outside_and_wrong_layer_blocked=True, physical_sample=[303989,185893,10591,0]))

    def start_dialogue(self):
        self.assertEqual(self.event.step, 0)
        # 完整采样队列自然建立可见NPC；错层先提示并阻挡，不手填visible。
        self.sample(314146, 178579, 1000, 1)
        self.d.poll_replies()
        self.assertEqual(self.event.next_line, 0)
        self.assertEqual(self.d.poll_replies(), [])
        self.sample(314146, 178579, 1000, 0)
        self.assertIn(self.world.points['10004']['actor'], self.world.visible)
        self.assertIn(self.world.points['10005']['actor'], self.world.visible)
        expected = [self.event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0)
            for _, group in SCHEDULES[0] for cue, slot in group]
        packets = self.d.poll_replies()
        self.assertGreater(self.event.next_line, 0)
        while self.event.lines:
            self.clock.now = self.event.next_line
            packets += self.d.poll_replies()
        self.clock.now = self.event.next_line
        actual = [p for p in packets if self.op(p) == 0x138d and struct.unpack_from('>i', p, 16)[0] == 14006]
        self.assertEqual(actual, expected)
        self.assertEqual(self.event.step, 0)
        self.assertEqual(self.d.context['dead'], [])
        return expected

    def fail_commit(self):
        store, event = self.store, self.event
        live, before = store.state, copy.deepcopy(store.state)
        raw, digest = store.path.read_bytes(), store.persisted_sha256
        cache = copy.deepcopy((event.next_line,event.lines,event.last_panel))
        talking = self.world.talking
        marker = '5453-0-real-atomic-replace-failed'
        proposals = []

        def fail(source, target):
            self.assertEqual(Path(target), store.path)
            proposed = json.loads(Path(source).read_bytes())
            self.assertEqual(proposed['story_opening']['bits'], 1)
            self.assertEqual(proposed['story_opening']['receipt'], self.entry_receipts)
            self.assertEqual(proposed['travel']['instance']['phase'], 'active')
            self.assertEqual(proposed['travel']['instance']['dead'], [])
            self.assertEqual(store.path.read_bytes(), raw)
            self.assertIs(store.state, live)
            self.assertEqual(event.step, 0)
            proposals.append(dict(bits=1,sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest()))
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
        retained = copy.deepcopy((event.next_line,event.lines,event.last_panel))
        self.observed.append(dict(kind='real_atomic_failure', bits=0, proposals=proposals,
            cache_before=cache,cache_after_failure=retained,state_and_disk_unchanged=True,
            fsync_called=True,temporary_cleaned=True))
        return before, cache, retained

    def commit_and_stop(self, before, expected_cues):
        store, event = self.store, self.event
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            with patch.object(self.purchase, '_replace_purchase_bytes', wraps=self.purchase._replace_purchase_bytes) as writer:
                with patch.object(self.purchase.legacy, 'atomic_replace', wraps=self.purchase.legacy.atomic_replace) as atomic:
                    packets = self.d.poll_replies()
        commit.assert_called_once()
        writer.assert_called_once()
        atomic.assert_called_once()
        persisted = json.loads(store.path.read_bytes())
        self.assertEqual(event.step, 1)
        expected_story = copy.deepcopy(before.story_opening)
        expected_story.update(bits=1)
        self.assertEqual(store.state.story_opening, expected_story)
        self.assertEqual(persisted['story_opening'], expected_story)
        self.assertEqual(store.state.story_opening['receipt'], self.entry_receipts)
        self.assertEqual([p for p in packets if p in expected_cues], [])
        self.assertEqual(packets, [])
        self.assertEqual((event.next_line,event.lines,event.last_panel), (0,[],None))
        self.assertIsNone(self.world.talking)
        self.assertIs(self.d.hangzhou_battle, event)
        self.assertIs(self.flow.session, self.session)
        self.assertIs(self.session.active[2].store, store)
        self.assertEqual(store.state.travel, before.travel)
        for name in ('items','equipped','wallets','powers','actor_experience','cultivation'):
            self.assertEqual(getattr(store.state,name), getattr(before,name))
        self.assertEqual(persisted['cultivation'], before.cultivation)
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.d.context['dead'], [])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.persisted_sha256, hashlib.sha256(store.path.read_bytes()).hexdigest())
        self.observed.append(dict(kind='committed_stop',before=0,after=1,same_controller=True,
            retry_replayed_cues=False,disk_replacements=1,phase='active',combat_completion_exit_reward_not_polled=True))

    def cold_reenter(self, step):
        durable = copy.deepcopy(self.store.state.story_opening)
        cultivation = copy.deepcopy(self.store.state.cultivation)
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
        self.assertEqual(self.store.state.cultivation, cultivation)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.session.travel.location['map_id'], 10010)
        self.load(10010)
        self.enter_original_area(step)
        self.observed.append(dict(kind='cold_session_reentry',bits=step,
            original_private_scene_restored=False,world_return_and_original_area_reentry=True,
            pending_checkpoint_persisted=True,cache_new_and_empty=True))

    def test_bits0_same_session_failure_retry_then_cold_saved_bits1(self):
        self.start_checkpoint()
        expected = self.start_dialogue()
        before, cache, retained = self.fail_commit()
        self.commit_and_stop(before, expected)
        self.assertEqual(retained, cache)
        self.cold_reenter(1)
        # bits1即停；不触发下一次孔雀交谈、战斗、完成或离场。

    def test_bits0_failure_then_cold_pending_dialogue_and_saved_bits1(self):
        self.start_checkpoint()
        self.start_dialogue()
        self.fail_commit()
        self.cold_reenter(0)
        expected = self.start_dialogue()
        self.commit_and_stop(copy.deepcopy(self.store.state), expected)
        self.cold_reenter(1)


if __name__ == '__main__':
    unittest.main()
