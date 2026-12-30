"""大千画境电影和对白死亡中断；正式Session与临时角色Store。"""
import copy
import unittest

import story_wanxiang_daqian as daqian


class DaqianInterruptionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_wanxiang_daqian as fixtures

        self.flow = fixtures.WanxiangDaqianTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.assertTrue(self.flow.game.store.path.is_relative_to(self.flow.game.fixture.root))

    def await_cue(self, number):
        flow = self.flow
        for _ in range(240):
            packets = flow.poll()
            if flow.event.cue(number) in packets:
                return packets
            flow.clock.now += 1
        self.fail(('未到达原演出回调', number, flow.event.step))

    def die_and_revive(self, codes):
        flow = self.flow
        before = copy.deepcopy(flow.saved())
        event, instance = flow.event, flow.dungeon.context['id']
        state = copy.deepcopy(flow.game.store.state)
        state.powers[0] = (0, state.powers[0][1])
        flow.game.store._commit(state)
        packets = flow.poll()
        self.assertEqual(flow.saved().story_opening, before.story_opening)
        interrupted = dict(cleanup=all(event.cue(c) in packets for c in codes),
                           queued=len(event.lines), deadline=event.next_line,
                           walks=sorted(event.walks))
        packets = flow.poll()
        self.assertTrue(all(event.cue(c) not in packets for c in codes),
                        '同一次死亡重复发送演出清理')
        deadline = flow.dungeon.dead_at
        flow.clock.now = deadline - .001
        flow.poll()
        self.assertEqual(flow.game.store.state.powers[0][0], 0)
        flow.clock.now = deadline
        flow.poll()
        self.assertGreater(flow.game.store.state.powers[0][0], 0)
        self.assertIs(flow.event, event)
        self.assertEqual(flow.dungeon.context['id'], instance)
        self.assertEqual(flow.dungeon.context['phase'], 'active')
        after = flow.saved()
        for field in ('story_opening', 'wallets', 'items', 'actor_experience', 'receipts'):
            self.assertEqual(getattr(after, field), getattr(before, field))
        self.assertIsNone(after.travel['pending'])
        flow.game.submit(daqian.QUEST, -1)
        flow.game.submit(9203, -1)
        self.assertEqual(dict(cleanup=True, queued=0, deadline=0, walks=[]), interrupted,
                         f'死亡中断状态未清理；已原生复起：step={event.step}')
        self.assertEqual((event.lines, event.next_line, event.walks), ([], 0, {}),
                         '同图复起仍保留死亡前演出')

    def test_movie_death_cleans_and_replays_full_offline_window(self):
        flow = self.flow
        flow.enter()
        flow.stand(daqian.STAGE['areas']['300004'])
        flow.advance_to(daqian.CHOICE)
        actor, _ = flow.talk(8)
        flow.choose(actor, daqian.ENTER_WORLD, 0)
        prepare, play, finish = flow.event.cinematic_callbacks()
        self.await_cue(play)
        duration = daqian.DATA['cinematic']['duration']
        self.assertAlmostEqual(flow.event.next_line - flow.clock.now, duration)
        old_deadline = flow.event.next_line
        flow.clock.now += duration / 2
        flow.poll()
        self.die_and_revive((finish, 762640, 762655, 763091, 789308))
        packets = [packet for _ in range(8) for packet in flow.poll()]
        for code in (762687, prepare, 762609, play):
            self.assertIn(flow.event.cue(code), packets)
        self.assertEqual(flow.event.step, daqian.CINEMATIC)
        self.assertAlmostEqual(flow.event.next_line - flow.clock.now, duration)
        self.assertGreater(flow.event.next_line, old_deadline)
        flow.clock.now = old_deadline + .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], daqian.CINEMATIC)
        flow.clock.now = flow.event.next_line - .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], daqian.CINEMATIC)
        flow.clock.now += .001
        packets = flow.advance_to(daqian.AFTERMATH)
        for code in (finish, 762640, 762655, 763091):
            self.assertIn(flow.event.cue(code), packets)

    def test_briefing_death_discards_last_walk_and_restarts_dialogue(self):
        flow = self.flow
        flow.enter()
        flow.stand(daqian.STAGE['areas']['300004'])
        self.await_cue(789349)
        self.assertEqual(flow.event.step, daqian.BRIEFING)
        self.assertTrue(flow.event.walks)
        self.assertGreater(flow.event.next_line, flow.clock.now)
        flow.clock.now = flow.event.next_line - .001
        self.die_and_revive((762640, 762655, 763091, 789308))
        packets = flow.poll()
        self.assertIn(flow.event.cue(daqian.BRIEFING_LINES[0][1]), packets)
        self.assertEqual(flow.event.step, daqian.BRIEFING)
        self.assertEqual(flow.event.walks, {})
        flow.clock.now += 3600
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], daqian.BRIEFING)
        self.await_cue(789349)
        self.assertTrue(flow.event.walks)
        flow.clock.now = flow.event.next_line - .001
        flow.poll()
        self.assertEqual(flow.saved().story_opening['wanxiang']['bits'], daqian.BRIEFING)
        flow.clock.now += .001
        flow.advance_to(daqian.CHOICE)


if __name__ == '__main__':
    unittest.main()
