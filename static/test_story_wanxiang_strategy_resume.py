"""月下定策：网页视频与90004走位的隔离Session死亡复起。"""
import copy
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from native_purchase_store import PurchaseStore
from static import test_story_wanxiang_strategy as existing
from static.test_career_session_integration import op
import story_wanxiang_strategy as strategy


class StrategyResumeTests(unittest.TestCase):
    def setUp(self):
        self.case = existing.WanxiangStrategyTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.assertTrue(Path(self.case.game.store.path).is_relative_to(self.case.game.fixture.root))
        self.original_fight = copy.deepcopy(self.case.game.session.profile['fight'])

    def saved_unchanged(self,before):
        store = self.case.game.store
        cold = PurchaseStore(store.path,store.actor,store.policies).state
        for name in ('story_opening','wallets','receipts','items','actor_experience'):
            self.assertEqual(getattr(cold,name),getattr(before,name),name)
            self.assertEqual(getattr(cold,name),getattr(store.state,name),name)
        self.assertEqual(cold.travel['instance']['phase'],'active')
        self.assertEqual(self.case.game.session.profile['fight'],self.original_fight)

    def open_video(self):
        case = self.case
        state = copy.deepcopy(case.game.store.state)
        state.story_opening['wanxiang']['bits'] = strategy.VIDEO
        case.game.store._commit(state)
        case.enter(strategy.VIDEO)
        self.assertFalse(case.event.video_opened)
        self.assertIn(case.event.cue(799702),case.poll())
        self.assertTrue(case.event.video_opened)
        return case.event

    def transient(self,event):
        return dict(queued=len(event.lines),deadline=event.next_line,walks=sorted(event.walks),
                    video_opened=event.video_opened)

    def native_revive(self,event,before):
        case = self.case
        instance = case.dungeon.context['id']
        state = copy.deepcopy(case.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        case.game.store._commit(state)
        packets = case.poll()
        dead = self.transient(event)
        deadline = case.dungeon.dead_at
        self.assertEqual(deadline,case.clock()+5)
        repeated = case.poll()
        self.assertFalse(any(event.cue(code) in repeated for code in (847053,789308)))
        case.clock.now = deadline-.001
        case.poll()
        self.assertEqual(case.game.store.state.powers[0][0],0)
        case.clock.now = deadline
        revived = case.poll()
        self.assertIn(0x53d,map(op,revived))
        self.assertGreater(case.game.store.state.powers[0][0],0)
        self.assertIsNone(case.dungeon.dead_at)
        self.assertIs(case.event,event)
        self.assertEqual(case.dungeon.context['id'],instance)
        self.saved_unchanged(before)
        return dict(death=dead,revived=self.transient(event),
                    cleanup=all(event.cue(code) in packets for code in (847053,789308)))

    def test_video_native_revive_reopens_browser_and_still_requires_original_menu(self):
        case = self.case
        event = self.open_video()
        case.talk(4)
        before = copy.deepcopy(case.game.store.state)
        states = self.native_revive(event,before)
        replay = case.poll()
        observed = dict(states,reopened=event.cue(799702) in replay,phase=event.step)
        print('STRATEGY_VIDEO_NATIVE_REVIVE '+json.dumps(observed),flush=True)
        self.assertIn(event.cue(799702),replay,'原生复起后旧video_opened阻止网页视频重新打开')
        self.assertIn(event.cue(793005),replay)
        clear = dict(queued=0,deadline=0,walks=[],video_opened=False)
        self.assertEqual(states['death'],clear)
        self.assertEqual(states['revived'],clear)
        self.assertTrue(states['cleanup'])
        self.assertTrue(event.video_opened)
        self.saved_unchanged(before)
        for _ in range(4):
            case.clock.now += 3600
            self.assertNotIn(event.cue(799702),case.poll())
            self.assertEqual(event.step,strategy.VIDEO)
        case.game.submit(strategy.QUEST,-1)
        case.game.submit(9901,-1)
        self.saved_unchanged(before)
        packets = case.game.send(0x4e2f,struct.pack('>i',0))
        for code in (847053,789308):
            self.assertIn(event.cue(code),packets)
        self.assertIn(0x3fd,map(op,packets))
        self.assertEqual(self.transient(event),clear)
        case.game.late_story_load(10097)
        case.enter(strategy.VIDEO)
        event = case.event
        self.assertFalse(event.video_opened)
        self.assertIn(event.cue(799702),case.poll())
        self.saved_unchanged(before)
        actor = case.talk(4)
        case.choose(actor,strategy.CONTINUE,params=1)
        case.choose(actor,strategy.TANG)
        self.assertEqual(event.step,strategy.VIDEO)
        case.choose(actor,strategy.CONTINUE,0)
        self.assertEqual(event.step,strategy.DISCUSSION_INTRO)
        case.choose(actor,strategy.CONTINUE)
        expected = copy.deepcopy(before)
        expected.story_opening['wanxiang']['bits'] = strategy.DISCUSSION_INTRO
        self.saved_unchanged(expected)
        self.assertNotIn('duration',strategy.DATA['scheduling']['video'])
        print('STRATEGY_VIDEO_POLICY '+json.dumps(dict(waited_seconds=14400,
              only_original_menu_advanced=True,phase=event.step,no_video_duration=True,rewards_unchanged=True)),flush=True)

    def test_discussion_walk_native_revive_restarts_track_and_waits_for_full_route(self):
        case = self.case
        event = self.open_video()
        case.choose(case.talk(4),strategy.CONTINUE,0)
        self.assertEqual(event.step,strategy.DISCUSSION_INTRO)
        self.assertIn(event.cue(799762),case.poll())
        old_track,started = event.walks[4]
        self.assertEqual(old_track.routes,{'4':strategy.STAGE['tracks']['90004']})
        duration = old_track.times['4'][-1]
        case.clock.now = event.next_line-.001
        self.assertNotIn(event.cue(847001),case.poll())
        self.assertLess(case.clock()-started,duration)
        before = copy.deepcopy(case.game.store.state)
        states = self.native_revive(event,before)
        replay = case.poll()
        observed = dict(states,phase=event.step,restarted=event.cue(799762) in replay,
                        old_finish_emitted=event.cue(847001) in replay,original_route_seconds=duration)
        print('STRATEGY_WALK_NATIVE_REVIVE '+json.dumps(observed),flush=True)
        self.assertIn(event.cue(799762),replay,'原生复起继续旧90004队列，没有重播当前检查点')
        self.assertNotIn(event.cue(847001),replay)
        self.assertNotIn(event.cue(799702),replay)
        clear = dict(queued=0,deadline=0,walks=[],video_opened=False)
        self.assertEqual(states['death'],clear)
        self.assertEqual(states['revived'],clear)
        self.assertTrue(states['cleanup'])
        track,restarted_at = event.walks[4]
        self.assertIsNot(track,old_track)
        self.assertEqual(track.routes,old_track.routes)
        self.assertEqual(restarted_at,case.clock())
        self.assertEqual(event.next_line,restarted_at+duration)
        self.saved_unchanged(before)
        case.clock.now = event.next_line-.001
        self.assertNotIn(event.cue(847001),case.poll())
        self.assertEqual(event.step,strategy.DISCUSSION_INTRO)
        case.clock.now = event.next_line
        self.assertIn(event.cue(847001),case.poll())
        case.poll()
        self.assertEqual(event.step,strategy.DISCUSS)
        case.clock.now += 600
        case.poll()
        case.game.submit(strategy.QUEST,-1)
        case.game.submit(9901,-1)
        self.assertEqual(event.step,strategy.DISCUSS)
        expected = copy.deepcopy(before)
        expected.story_opening['wanxiang']['bits'] = strategy.DISCUSS
        self.saved_unchanged(expected)
        print('STRATEGY_WALK_RESTART '+json.dumps(dict(phase=event.step,
              full_original_route_waited=True,rewards_unchanged=True)),flush=True)

    def test_decision_atomic_write_failure_preserves_menu_and_allows_retry(self):
        import native_purchase_store as saves

        case = self.case
        state = copy.deepcopy(case.game.store.state)
        state.story_opening['wanxiang']['bits'] = strategy.DECISION
        case.game.store._commit(state)
        case.enter(strategy.DECISION)
        event = case.event
        actor = case.talk(11)
        store = case.game.store
        before = copy.deepcopy(store.state)
        raw = store.path.read_bytes()
        digest = store.persisted_sha256
        replace = saves.legacy.atomic_replace
        interrupted = []

        def interrupt_decision(source,target):
            if Path(target) == store.path:
                proposed = json.loads(Path(source).read_text(encoding='utf-8'))
                if proposed['story_opening']['wanxiang']['bits'] == strategy.FINALE:
                    interrupted.append(Path(source))
                    raise PermissionError('strategy DECISION atomic replace interrupted')
            return replace(source,target)

        with patch('native_purchase_store.legacy.atomic_replace',side_effect=interrupt_decision):
            with self.assertRaisesRegex(PermissionError,'strategy DECISION atomic replace interrupted'):
                case.choose(actor,strategy.GIVE_COURT,0)
        self.assertEqual(len(interrupted),1)
        self.assertFalse(interrupted[0].exists())
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertEqual(store.persisted_sha256,digest)
        self.assertEqual(store.state,before)
        self.assertEqual(event.step,strategy.DECISION)
        self.assertEqual(case.world.talking,actor)
        self.assertEqual(self.transient(event),dict(queued=0,deadline=0,walks=[],video_opened=False))
        self.saved_unchanged(before)
        print('STRATEGY_DECISION_WRITE_FAILURE '+json.dumps(dict(phase=event.step,
              failed_at_atomic_replace=True,temporary_cleaned=True,save_bytes_unchanged=True,
              menu_retryable=True,rewards_unchanged=True)),flush=True)

        case.choose(actor,strategy.GIVE_COURT,0)
        self.assertIsNone(case.world.talking)
        self.assertEqual(event.step,strategy.FINALE)
        case.choose(actor,strategy.GIVE_COURT)
        expected = copy.deepcopy(before)
        expected.story_opening['wanxiang']['bits'] = strategy.FINALE
        self.saved_unchanged(expected)
        packets = case.poll()
        self.assertIn(event.cue(847027),packets)
        self.assertNotIn(event.cue(847071),packets)
        self.assertTrue(event.next_line)
        case.game.submit(strategy.QUEST,-1)
        case.game.submit(9901,-1)
        self.saved_unchanged(expected)
        print('STRATEGY_DECISION_WRITE_RETRY '+json.dumps(dict(phase=event.step,
              original_menu_succeeded=True,duplicate_rejected=True,finale_started=True,
              early_completion_rejected=True,rewards_unchanged=True)),flush=True)


if __name__ == '__main__':
    unittest.main()
