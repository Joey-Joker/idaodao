"""雪衣独立开场的当前存档重连、交谈和过图回归，仅使用临时角色。"""
import copy
import struct
import unittest

from native_purchase_store import PurchaseStore
import quest_protocol as quest
from static import test_story_opening as opening
from static.test_career_session_integration import op
from static.dungeons.designer_event_protocol import actor_membership, notify_section
from story_opening import PAID, active_story_groups, quest_status, story_path


class XueyiOpeningTests(unittest.TestCase):
    def setUp(self):
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertEqual(self.flow.start(11), 13950)

    @property
    def quick(self):
        return self.flow.session.calendar.force_quick

    def reconnect(self, map_id=13950):
        flow = self.flow
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        packets = flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
        flow.store = flow.session.active[2].store
        return packets

    def checkpoint(self, quest_id, bits):
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        path = story_path(quest_id)
        state.story_opening = dict(quest=quest_id, since=100000, bits=bits, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(quest_id)] if qid in PAID])
        flow.store._commit(state)

    def test_current_save_resumes_each_dream_phase_and_talk_order(self):
        flow = self.flow
        since = flow.store.state.story_opening['since']
        self.quick.clock = lambda: since + 1
        flow.submit(2700)
        flow.submit(31, -1)
        with flow.area_sample(137237, 273083, 68854):
            self.quick.story.poll()
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        self.reconnect()
        with flow.area_sample(137237, 273083, 68854):
            resumed = self.quick.story.poll()
            self.assertEqual(self.quick.story.poll(), [])
        self.assertIn(actor_membership(flow.store.actor, 18912), resumed)
        self.assertIn(notify_section(1, flow.store.state.story_opening['since']), resumed)
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        with flow.area_sample(138010, 273243, 69019):
            self.quick.story.poll()
        self.assertEqual(flow.store.state.story_opening['bits'], 2)
        self.reconnect()
        with flow.area_sample(138010, 273243, 69019):
            self.assertIn(actor_membership(flow.store.actor, 18912), self.quick.story.poll())
        flow.meet(45)
        self.quick.story.poll()
        self.assertEqual(flow.store.state.story_opening['bits'], 2)
        flow.submit(16822, -1)
        flow.meet(29)
        self.assertIn(quest.EVENT_NOTIFY, map(op, self.quick.story.poll()))
        self.assertEqual(flow.store.state.story_opening['bits'], 3)
        self.reconnect()
        complete = self.quick.story.poll()
        self.assertNotIn(0x138d, map(op, complete))
        self.assertEqual(self.quick.story.poll(), [])
        self.assertIn(actor_membership(flow.store.actor, 18912, leave=True), flow.submit(16822))
        flow.submit(2661)
        flow.talk(2662, 0, 45)
        flow.submit(2662)
        since = flow.store.state.story_opening['since']
        self.quick.clock = lambda: since + 10
        flow.submit(16816)
        flow.talk(16817, 0, 45)
        self.assertEqual(flow.store.state.story_opening['bits'], 0)
        flow.submit(16817, -1)
        flow.talk(16817, 1, 45)
        flow.submit(16817)
        flow.submit(2663)
        self.assertEqual(flow.store.state.story_opening['quest'], 16818)
        self.assertNotIn(31, quest_status(flow.store.state.story_opening, 1, since)['committed'])

    def test_master_current_save_restores_each_phase_and_single_reward(self):
        flow = self.flow
        sections = (1, 2, 3, 4, 10, 11, 6, 7, 8, 8, 8)
        for step, section in enumerate(sections):
            with self.subTest(step=step):
                self.checkpoint(16819, step)
                self.reconnect()
                packets = self.quick.story.poll()
                self.assertIn(actor_membership(flow.store.actor, 18913), packets)
                self.assertIn(notify_section(section, 100000), packets)
                self.assertEqual(flow.store.state.story_opening['bits'], step)
                self.assertEqual(self.quick.story.poll(), [])
                self.assertEqual(active_story_groups(flow.store.state.story_opening, 13950),
                                 {4: {23}, 5: {22}}.get(step, set()))
                if step < 10:
                    flow.submit(16819, -1)
        self.assertIn(actor_membership(flow.store.actor, 18913, leave=True), flow.submit(16819))
        flow.submit(2664)
        self.assertEqual(flow.store.state.story_opening['quest'], 3302)
        state = copy.deepcopy(flow.store.state)
        flow.submit(2664, -1)
        self.assertEqual(flow.store.state, state)
        self.assertEqual(sum(item.template_id == 8104001 for item in state.items), 1)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
        self.assertEqual(restored.state.story_opening, state.story_opening)
        self.assertNotIn(31, quest_status(state.story_opening, 1, 100000)['committed'])

    def test_16502_wrong_map_cannot_complete(self):
        from entity_protocol import ACTIVATE_REQ

        flow = self.flow
        self.checkpoint(16502, 0)
        self.assertEqual(self.quick.c.npcs.map_id, 13950)
        expected = copy.deepcopy(flow.store.state.story_opening)
        with flow.area_sample(241808, 148466, 37269):
            self.quick.story.poll()
            for _ in range(2):
                flow.send(ACTIVATE_REQ, struct.pack('>iQQ', 1, 1753, flow.store.actor))
                self.quick.story.poll()
                self.assertEqual(flow.store.state.story_opening, expected)
            flow.submit(16502, -1)
        self.reconnect()
        self.assertEqual(flow.store.state.story_opening, expected)
        saved = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
        self.assertEqual(saved.state.story_opening, expected)

    def test_16502_trace_area_and_unregistered_activation_do_not_complete(self):
        from entity_protocol import ACTIVATE_REQ
        from native_travel_catalog import tables, transfer_location

        flow = self.flow
        self.checkpoint(16502, 0)
        flow.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        flow.send(0xd47, struct.pack('>III', 10046, 0, 0))
        for reconnect in (False, True):
            if reconnect:
                self.reconnect(10046)
            expected = copy.deepcopy(flow.store.state.story_opening)
            for x, y, z, layer in ((241808,148466,37269,0),
                                    (241808,148466,37269,1),
                                    (243808,148466,37269,0)):
                with self.subTest(reconnect=reconnect, position=(x,y,z,layer)):
                    with flow.area_sample(x, y, z, layer):
                        self.quick.story.poll()
                        flow.send(ACTIVATE_REQ, struct.pack('>iQQ', 1, 1753, flow.store.actor))
                        self.quick.story.poll()
                    self.assertEqual(flow.store.state.story_opening, expected)
                    flow.submit(16502, -1)
                    self.assertEqual(flow.store.state.story_opening, expected)
            saved = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
            self.assertEqual(saved.state.story_opening, expected)

    def test_xinniang_handoff_waits_for_map_confirmation(self):
        flow = self.flow
        self.checkpoint(2665, 0)
        packets = self.quick.story.poll()
        self.assertIn(0x3fd, map(op, packets))
        flow.submit(2665, -1)
        self.assertEqual(flow.store.state.story_opening['quest'], 2665)
        flow.send(0xd47, struct.pack('>III', 10038, 0, 0))
        flow.submit(2665, -1)
        flow.talk(2665, 0, 249)
        flow.submit(2665)
        self.assertEqual(flow.store.state.story_opening['quest'], 2666)
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertNotIn(31, quest_status(flow.store.state.story_opening, 1, 100000)['committed'])


class XueyiCommitRecoveryTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from story_cloud_village import CloudVillage

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = PurchaseStore(Path(temporary.name) / 'xueyi.json', 1001, {})
        state = copy.deepcopy(self.store.state)
        path = story_path(2802)
        state.story_opening = dict(quest=2802, since=1000, bits=48, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(2802)] if qid in PAID])
        state.travel['location'] = dict(map_id=10046, x=0, y=0, z=0, layer=0, direction=0.0)
        self.store._commit(state)
        self.clock = SimpleNamespace(now=10)
        self.world = SimpleNamespace(scene=1, map_id=10046, _refresh_native_position=lambda: None)
        self.quick = SimpleNamespace(mall=SimpleNamespace(store=self.store, actor=self.store.actor),
            clock=lambda: self.clock.now, c=SimpleNamespace(npcs=self.world, scene_ready=True,
                travel=SimpleNamespace(location=self.store.state.travel['location']),
                movement=SimpleNamespace(moving=False), profile={'_role_gender': 0}))
        self.event = CloudVillage(self.quick)

    def test_letter_collection_retries_failed_save_without_recollecting(self):
        from unittest.mock import patch
        from story_cloud_village import LETTER, READ

        event = self.event
        event.poll(self.store.state.story_opening)
        letter = event.letter
        self.world._refresh_native_position = lambda: dict(
            position=(letter.x, letter.y, letter.z, letter.layer),
            physical_position=(letter.x, letter.y, letter.z))
        event.collecting = self.clock.now
        saved = self.store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('letter save failed')) as write:
            with self.assertRaisesRegex(OSError, 'letter save failed'):
                event.poll(self.store.state.story_opening)
        write.assert_called_once()
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.story_opening['bits'], LETTER)
        self.assertEqual(event.collecting, self.clock.now)
        self.assertTrue(event.poll(self.store.state.story_opening))
        self.assertIsNone(event.collecting)
        self.assertEqual(self.store.state.story_opening['bits'], READ)
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(cold, self.store.state)

    def test_finished_schedule_keeps_commit_marker_after_failed_save(self):
        from unittest.mock import patch
        from story_cloud_village import READ, RIBBON

        state = copy.deepcopy(self.store.state)
        state.story_opening['bits'] = READ
        self.store._commit(state)
        event = self.event
        event.schedule(((1, (762445,)),), RIBBON)
        self.clock.now = event.next_at
        marker = list(event.lines)
        saved = self.store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('village save failed')):
            with self.assertRaisesRegex(OSError, 'village save failed'):
                event.play()
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(event.lines, marker)
        self.assertEqual(event.play(), [])
        self.assertFalse(event.lines)
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(cold.story_opening['bits'], RIBBON)

    def test_modern_finished_countdown_retries_save_and_preserves_success_lock(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from story_dialogue import SceneDialogue
        import story_modern_entry as modern
        from story_modern_shuangyue import AWAIT_SOURCE, COUNTDOWN, MAP, PLANE, QUEST, ModernShuangyue

        state = copy.deepcopy(self.store.state)
        path = story_path(2201, 9)
        state.story_opening = dict(quest=2201, since=1000, bits=0, route=9, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(2201)] if qid in PAID])
        state.story_opening['modern'] = dict(quest=QUEST, since=1000, bits=COUNTDOWN, receipt=[
            f"{'b' * 32}.{qid:064x}" for qid in modern.PATH[:modern.PATH.index(QUEST)] if qid in modern.PAID])
        self.store._commit(state)
        self.world.map_id = MAP
        self.world.points, self.world.visible = {}, set()
        dungeon = SimpleNamespace(store=self.store, clock=self.quick.clock, c=self.quick.c,
            context=dict(map_id=MAP, plane_id=PLANE), active=lambda: True)
        event = ModernShuangyue.__new__(ModernShuangyue)
        SceneDialogue.__init__(event, dungeon, SimpleNamespace(event=12011))
        event.walks = {}
        event.panel_packets, event.hint = Mock(return_value=[]), Mock(return_value=[])
        event.begin_lines(((4, 187163, 0),), {})
        deadline = self.clock.now = event.next_line
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('modern save failed')):
            with self.assertRaisesRegex(OSError, 'modern save failed'):
                event.poll()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(event.next_line, deadline)
        self.assertEqual(event.poll(), [])
        self.assertEqual(event.step, AWAIT_SOURCE)
        self.assertEqual(event.next_line, 0)
        self.assertEqual(event.poll(), [])
        locked = self.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '禁止写入完成进度'):
            event.advance()
        self.assertEqual(self.store.path.read_bytes(), locked)
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(cold, self.store.state)
        self.assertEqual(cold.wallets, before.wallets)
        self.assertEqual(cold.story_opening['modern']['receipt'], before.story_opening['modern']['receipt'])


if __name__ == '__main__':
    unittest.main()
