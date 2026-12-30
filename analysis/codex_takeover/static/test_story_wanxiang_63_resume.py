"""第63回场景内中断边界；仅使用正式Session和临时角色Store。"""
import copy
from math import ceil
import unittest

import entity_protocol as wire
import story_wanxiang_cloudsea as cloudsea
import story_wanxiang_debate as debate
import story_wanxiang_union as union


class Chapter63InterruptionTests(unittest.TestCase):
    def union_flow(self):
        from static import test_story_wanxiang_union as fixtures

        flow = fixtures.WanxiangUnionTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.assertTrue(flow.game.store.path.is_relative_to(flow.game.fixture.root))
        return flow

    def debate_flow(self):
        from static import test_story_wanxiang_debate as fixtures

        flow = fixtures._DebateFixture()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.assertTrue(flow.game.store.path.is_relative_to(flow.game.fixture.root))
        return flow

    def cloudsea_flow(self):
        from static import test_story_wanxiang_cloudsea as fixtures

        flow = fixtures.WanxiangCloudseaTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.assertTrue(flow.game.store.path.is_relative_to(flow.game.fixture.root))
        flow.clock.now = ceil(flow.game.session.calendar.force_quick.clock())
        flow.game.session.calendar.force_quick.clock = flow.clock
        return flow

    def relog(self, flow, public_map):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op

        before = copy.deepcopy(flow.saved())
        game = flow.game
        actor, path = game.role['actor_id'], game.store.path
        game.session.close(release_connection=False)
        game.session = game.fixture.session = game.fixture.fresh()
        game.fixture.login(game.session)
        packets = game.fixture.select(game.session, game.role)
        location = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual((location['map_id'], location['actor']), (public_map, actor))
        game.store = game.session.active[2].store
        game.role = game.session.role
        flow.world, flow.dungeon = game.session.npcs, game.session.dungeon
        flow.world.terrain = flow.dungeon.terrain = flow.terrain
        flow.world.clock = flow.dungeon.clock = flow.clock
        game.session.calendar.force_quick.clock = flow.clock
        flow.terrain.pos = tuple(location[k] for k in ('x', 'y', 'z', 'layer'))
        game.late_story_load(public_map)
        after = flow.saved()
        self.assertEqual(game.store.path, path)
        self.assertEqual(after.story_opening, before.story_opening)
        self.assertEqual(after.wallets, before.wallets)
        self.assertEqual(after.items, before.items)
        self.assertIsNone(after.travel['instance'])
        self.assertIsNone(after.travel['pending'])

    def await_cue(self, flow, cue):
        for _ in range(240):
            packets = flow.poll()
            if cue in packets:
                return
            flow.clock.now += 1
        self.fail('场景未到达指定原演出回调')

    def die_and_revive(self, flow, cleanup):
        before = copy.deepcopy(flow.saved())
        event, instance = flow.event, flow.dungeon.context['id']
        state = copy.deepcopy(flow.game.store.state)
        state.powers[0] = (0, state.powers[0][1])
        flow.game.store._commit(state)
        packets = flow.poll()
        self.assertTrue(all(packet in packets for packet in cleanup),
                        '死亡中断没有释放当前演出的原电影/镜头/输入回调')
        self.assertEqual(event.lines, [], '死亡后仍保留未播放演出队列')
        self.assertEqual(event.next_line, 0, '死亡后仍保留原对白等待期限')
        self.assertEqual(event.walks, {})
        self.assertEqual(flow.saved().story_opening, before.story_opening)
        self.assertEqual(flow.dungeon.context['phase'], 'active')
        packets = flow.poll()
        self.assertTrue(all(packet not in packets for packet in cleanup),
                        '同一次死亡重复发送演出清理')
        flow.clock.now = flow.dungeon.dead_at
        flow.poll()
        self.assertGreater(flow.game.store.state.powers[0][0], 0)
        self.assertIs(flow.event, event)
        self.assertEqual(flow.dungeon.context['id'], instance)
        after = flow.saved()
        self.assertEqual(after.story_opening, before.story_opening)
        self.assertEqual(after.wallets, before.wallets)
        self.assertEqual(after.items, before.items)
        self.assertIsNone(after.travel['pending'])

    def test_union_movie_death_cleans_and_replays_same_checkpoint(self):
        flow = self.union_flow()
        flow.enter()
        flow.follow()
        prepare, play, finish = flow.event.cinematic_callbacks()
        self.await_cue(flow, flow.event.cue(play))
        self.assertGreater(flow.event.next_line, flow.clock.now)
        cleanup = [flow.event.cue(c) for c in (finish, 847140, 847177, 847186, 847250, 789308)]
        self.die_and_revive(flow, cleanup)
        packets = [packet for _ in range(4) for packet in flow.poll()]
        self.assertTrue(all(flow.event.cue(c) in packets for c in (847119, prepare, 847140, play)),
                        '同图复起后没有从电影检查点重放')
        self.assertEqual(flow.event.step, union.CINEMATIC)
        self.assertEqual(flow.event.next_line - flow.clock.now, union.DATA['cinematic']['duration'])
        flow.clock.now = flow.event.next_line - .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], union.CINEMATIC)
        flow.advance_to(union.AFTERMATH)
        flow.game.submit(union.QUEST, -1)

    def test_debate_final_speech_death_restarts_full_dialogue(self):
        flow = self.debate_flow()
        flow.to_debate()
        self.await_cue(flow, flow.event.cue(847050))
        self.assertEqual(flow.event.next_line - flow.clock.now, 5)
        cleanup = [flow.event.cue(c) for c in (847012, 847001, 847032, 847054, 789308)]
        self.die_and_revive(flow, cleanup)
        self.assertTrue(flow.event.cue(debate.DEBATE_LINES[0][1]) in flow.poll(),
                        '复起后沿用死亡前的末句期限，没有重放当前论道检查点')
        self.assertEqual(flow.event.step, debate.DEBATE)
        self.await_cue(flow, flow.event.cue(847050))
        flow.clock.now = flow.event.next_line - .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], debate.DEBATE)
        flow.game.submit(debate.QUEST, -1)
        flow.clock.now += .001
        flow.advance_to(debate.DONE)

    def test_union_follow_death_restarts_original_track_wait(self):
        flow = self.union_flow()
        flow.enter()
        flow.choose(flow.talk(4), union.CONTINUE, 0)
        flow.stand(union.STAGE['areas']['300004'])
        duration = flow.event.follow.times['4'][-1]
        flow.clock.now += duration / 2
        flow.poll()
        self.assertEqual(flow.event.step, union.FOLLOW)
        cleanup = [flow.event.cue(c) for c in (847140, 847177, 847186, 847250, 789308)]
        self.die_and_revive(flow, cleanup)
        self.assertIsNone(flow.event.follow)
        self.assertIsNone(flow.event.follow_started)
        flow.stand(union.STAGE['areas']['300004'])
        self.assertEqual(flow.event.follow_started, flow.clock.now)
        deadline = flow.event.follow_started + duration
        flow.clock.now = deadline - .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], union.FOLLOW)
        flow.clock.now = deadline + .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], union.CINEMATIC)
        flow.game.submit(union.QUEST, -1)

    def test_cloudsea_collecting_and_pending_temple_transfer_relog(self):
        flow = self.cloudsea_flow()
        flow.enter()
        flow.stand(cloudsea.STAGE['areas']['300004'])
        flow.advance_to(cloudsea.HEAL)
        entity, obj = flow.spawn_object()
        flow.terrain.pos = (*obj.position, obj.layer)
        flow.poll()
        self.assertTrue(wire.build_collect_phase(obj.skill, flow.game.store.actor, entity.actor,
                                               2, obj.duration_ms) in flow.activate(entity.actor))
        flow.clock.now += obj.duration_ms / 2000
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.HEAL)
        self.relog(flow, 10007)
        flow.enter(cloudsea.HEAL)
        self.assertIsNone(flow.event.finish_at)
        flow.clock.now += 3600
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.HEAL)
        flow.collect_object()
        flow.advance_to(cloudsea.TEMPLE)
        pending = flow.saved().travel['pending']
        self.assertIsNotNone(pending, '尚未加载山海楼的新场景应保留转移事务')
        self.assertEqual(pending['target'], cloudsea.entry_location(cloudsea.TEMPLE))
        self.relog(flow, 10007)
        flow.enter(cloudsea.TEMPLE)
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.TEMPLE)
        flow.game.submit(cloudsea.QUEST, -1)

    def test_cloudsea_open_video_relog_requires_replay_and_explicit_continue(self):
        flow = self.cloudsea_flow()
        flow.reach_temple()
        flow.stand(cloudsea.STAGE['areas']['300005'])
        flow.advance_to(cloudsea.PLATFORM)
        flow.stand(cloudsea.STAGE['areas']['300006'])
        flow.advance_to(cloudsea.CERTIFY)
        flow.choose(flow.talk(), expected=0)
        flow.collect_object()
        flow.open_video()
        self.relog(flow, 10007)
        flow.enter(cloudsea.VISION)
        self.assertFalse(flow.event.video_opened)
        actor = flow.talk()
        flow.choose(actor)
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.VISION)
        flow.open_video()
        flow.clock.now += 3600
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.VISION)
        flow.game.submit(cloudsea.QUEST, -1)
        flow.choose(flow.talk(), expected=0)
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], cloudsea.FAREWELL)


if __name__ == '__main__':
    unittest.main()
