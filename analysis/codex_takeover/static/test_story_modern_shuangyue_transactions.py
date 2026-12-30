"""双月逢燕事务回归；模拟原生层号经正式TerrainBridge接收，非实机验证。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from native_purchase_store import PurchaseError, PurchaseStore
from npc_protocol import build_npc_leave
from static import test_story_modern_shuangyue as support
from static.test_career_session_integration import op
from static.travel.travel_protocol import return_response
import story_modern_shuangyue as scene
from story_modern_entry import snapshot


class ShuangyueTransactionTests(unittest.TestCase):
    def setUp(self):
        # 组合复用正式 CareerSession，避免收集原测试类或重复实现存档支架。
        self.h = support.ShuangyueCareerSessionTests()
        self.addCleanup(self.h.doCleanups)
        # 临时存档未带 dungeon 配置；启用正式会话的 before_leave 接线。
        gameplay = patch('native_dungeon_runtime.enabled', return_value=True)
        gameplay.start()
        self.addCleanup(gameplay.stop)
        self.h.setUp()
        self.assertTrue(self.h.session.instances.gameplay)

    def poll_guide(self):
        h = self.h
        point = h.session.npcs.points[str(scene.SLOT)]
        x, y, z, layer = point['x'], point['y'], point['position']['z'], point['layer']
        h.sample(x, y, z, layer)
        packets = h.session.npcs.poll_replies()
        packets += h.session.dungeon.poll_replies()
        return packets

    def assert_progress(self, step):
        h = self.h
        loaded = PurchaseStore(h.store.path, h.store.actor, h.store.policies).state
        self.assertEqual(loaded.story_opening, h.store.state.story_opening)
        self.assertEqual(loaded.travel, h.store.state.travel)
        self.assertEqual(loaded.story_opening['modern']['bits'], step)
        self.assertEqual(h.unchanged_progress(), h.baseline)
        held, done = snapshot(loaded.story_opening['modern'], h.role['level'])
        self.assertEqual([row.quest_id for row in held], [scene.QUEST])
        self.assertEqual(held[0].counters, (0,)*8)
        self.assertNotIn(scene.QUEST, done)

    def test_failed_native_leave_preserves_every_escort_line_and_allows_retry(self):
        h = self.h
        event = h.enter(scene.ESCORT)
        world = h.session.npcs
        actor = world.points[str(scene.SLOT)]['actor']
        expected = [event.cue(code, actor if slot else 0) for _, code, slot in scene.ESCORT_LINES]
        dialogue = [packet for packet in self.poll_guide() if packet in expected]
        self.assertEqual(dialogue, expected[:1])
        self.assertEqual(len(event.lines), len(expected)-1)
        self.assertTrue(event.escort_started)
        self.assertFalse(event.escort_spoken)
        before = h.store.path.read_bytes()
        saved = deepcopy(h.store.state.travel)
        lines, next_line = deepcopy(event.lines), event.next_line
        segment, track, started = event.segment, event.track, event.track_started
        with patch.object(event, 'leave', wraps=event.leave) as leave, \
                patch.object(h.store, '_commit', side_effect=PurchaseError('离场保存失败')) as commit:
            failed = h.send(0x4e2f, struct.pack('>i', 0))
        leave.assert_called_once_with()
        commit.assert_called_once()
        self.assertEqual(failed, [return_response(-1)])
        self.assertEqual(h.store.path.read_bytes(), before)
        self.assertEqual(h.store.state.travel, saved)
        self.assertIs(h.session.dungeon.school_event, event)
        self.assertTrue(h.session.scene_ready)
        self.assertIsNone(h.session.instances.exited_tour_area)
        self.assertEqual((event.lines, event.next_line), (lines, next_line))
        self.assertEqual((event.segment, event.track_started), (segment, started))
        self.assertIs(event.track, track)
        self.assertFalse(event.route_done)
        self.assertFalse(event.escort_spoken)
        self.assertIn(actor, world.visible)
        self.assertIn(str(scene.SLOT), world.points)
        self.assertIn(actor, world.by_actor)
        self.assert_progress(scene.ESCORT)

        # 同一事件继续全部原对白和路线；失败不能把空队列误当已说完。
        for _ in range(2000):
            h.clock.now += 1
            dialogue.extend(packet for packet in self.poll_guide() if packet in expected)
            if event.step == scene.FAREWELL:
                break
            self.assertEqual(event.step, scene.ESCORT)
        else:
            self.fail(('同行未完成', event.step, event.segment, len(event.lines)))
        self.assertEqual(dialogue, expected)
        self.assert_progress(scene.FAREWELL)
        # 成功提交后的统一转图 reset 释放对象，不要求 leave() 自行清状态。
        retry = h.send(0x4e2f, struct.pack('>i', 0))
        self.assertIn(return_response(0), retry)
        self.assertIn(event.cue(13123), retry)
        self.assertIn(0x3fd, map(op, retry))
        self.assertIsNone(h.session.dungeon.school_event)
        self.assertEqual(h.session.instances.exited_tour_area, scene.QUEST)
        h.load(10005)
        self.assertIsNone(h.store.state.travel['instance'])
        self.assert_progress(scene.FAREWELL)

    def test_depart_save_failure_keeps_npc_until_successful_checkpoint_retry(self):
        h = self.h
        event = h.enter(scene.DEPART)
        world = h.session.npcs
        actor = world.points[str(scene.SLOT)]['actor']
        self.poll_guide()
        self.assertIn(actor, world.visible)
        before = h.store.path.read_bytes()
        with patch.object(event, '_hide', wraps=event._hide) as hide, \
                patch.object(h.store, '_commit', side_effect=PurchaseError('暂别保存失败')) as commit:
            with self.assertRaisesRegex(PurchaseError, '暂别保存失败'):
                for _ in range(30):
                    h.clock.now += 1
                    self.poll_guide()
                self.fail('原离去路线未尝试提交检查点')
        commit.assert_called_once()
        hide.assert_not_called()
        self.assertTrue(event.route_done)
        self.assertEqual(h.store.path.read_bytes(), before)
        self.assertIn(str(scene.SLOT), world.points)
        self.assertIn(actor, world.by_actor)
        # 原90004跳点可临时移出可见集；对象仍在，正式NPC轮询应能重新显示。
        world.poll_replies()
        self.assertIn(actor, world.visible)
        self.assertIs(h.session.dungeon.school_event, event)
        self.assert_progress(scene.DEPART)

        # 相同完成路线重试，成功保存7后才能隐藏，不应再次 pop 已删除的NPC。
        retried = self.poll_guide()
        self.assertEqual(retried.count(build_npc_leave(actor)), 1)
        self.assertNotIn(str(scene.SLOT), world.points)
        self.assertNotIn(actor, world.by_actor)
        self.assertNotIn(actor, world.visible)
        self.assert_progress(scene.COUNTDOWN)
        packets = h.session.dungeon.poll_replies()
        self.assertIn(event.cue(187163), packets)
        h.clock.now += 5
        h.session.dungeon.poll_replies()
        self.assert_progress(scene.AWAIT_SOURCE)
        self.assertEqual(h.store.state.travel['instance']['phase'], 'active')
        self.assertEqual(h.session.dungeon.poll_replies(), [])

    def test_login_return_latches_original_entry_until_outside_or_wrong_layer(self):
        h = self.h
        area = scene.STAGE['entry_region']
        self.assertEqual(scene.SOURCE['resources']['plane']['attributes']['bLoginDoNotEnterNew'], 'TRUE')
        for reset in ('outside', 'wrong_layer'):
            with self.subTest(reset=reset):
                h.enter(scene.ESCORT)
                previous = deepcopy(h.store.state.travel['instance'])
                saved_story = deepcopy(h.store.state.story_opening)
                h.session.close()
                h.session = h.fixture.session = h.fresh_session()
                h.fixture.login(h.session)
                h.fixture.select(h.session, h.role)
                self.assertEqual(h.session.travel.disconnected_instance, previous)
                self.assertEqual(h.session.travel.location['map_id'], 10005)
                self.assertIsNone(h.store.state.travel['instance'])
                self.assertEqual(h.session.instances.exited_tour_area, scene.QUEST)
                h.load(10005)
                self.assertEqual(h.store.state.story_opening, saved_story)
                before = h.store.path.read_bytes()
                for _ in range(3):
                    h.sample(area['x'], area['y'], area['z'])
                    self.assertEqual(h.story.modern.poll(), [])
                    self.assertEqual(h.session.instances.exited_tour_area, scene.QUEST)
                    self.assertEqual(h.store.path.read_bytes(), before)
                    h.clock.now += 5
                if reset == 'outside':
                    h.sample(area['x']+area['half_x']+1, area['y'], area['z'])
                    self.assertEqual(h.story.modern.poll(), [])
                else:
                    h.sample(area['x'], area['y'], area['z'], 1)
                    self.assertEqual(h.story.modern.poll(), [])
                self.assertIsNone(h.session.instances.exited_tour_area)
                self.assertEqual(h.store.path.read_bytes(), before)
                h.sample(area['x'], area['y'], area['z'])
                packets = h.story.poll()
                self.assertIn(0x3fd, map(op, packets))
                self.assertEqual(h.store.state.travel['instance']['plane_id'], scene.PLANE)
                h.load(scene.MAP)
                self.assertEqual(h.session.dungeon.school_event.step, scene.ESCORT)
                self.assert_progress(scene.ESCORT)
                h.leave()
                h.sample(area['x']+area['half_x']+1, area['y'], area['z'])
                self.assertEqual(h.story.modern.poll(), [])
                self.assertIsNone(h.session.instances.exited_tour_area)


if __name__ == '__main__':
    unittest.main()
