"""第61回原入口、审问、重入与奖励事务的真实协议回放。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static import test_story_opening as opening
from static.test_career_session_integration import op
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_function_response, build_npc_talk_response
import quest_protocol as q
from story_wanxiang_main import TASKS
import story_wanxiang_inquiry as inquiry


class WanxiangInquiryTests(unittest.TestCase):
    def replay(self,career,expanded):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        if expanded:
            flow.use_expanded_dungeon_rules()
        world,dungeon,terrain,clock = flow.late_story_fixture(17959,career,1152)
        flow.late_story_load(10097)
        story = flow.session.calendar.force_quick.story
        state = copy.deepcopy(flow.store.state)
        state.story_opening['wanxiang'].update(quest=17190,bits=0)
        flow.store._commit(state)

        def stand(point,bias=0):
            terrain.pos = point['x'],point['y'],point['z'],point['layer']+bias
            return flow.late_story_poll(world,dungeon)

        def talk(slot,bias=0):
            point = world.points[str(slot)]
            pos = dict(point['position'],layer=point['layer'])
            stand(pos,bias)
            packets = flow.send(0xcdc,struct.pack('>Q',point['actor']))
            self.assertIn(build_npc_talk_response(point['actor'],npc_type=1),packets)
            return point['actor'],packets

        def choose(actor,function,expected):
            packets = flow.send(0x151a,struct.pack('>QiI',actor,function,0))
            self.assertIn(build_npc_function_response(actor,function,error=expected),packets)
            return packets

        def enter():
            stand(TASKS[17194]['entry_region'])
            self.assertIn(0x3fd,map(op,story.poll()))
            return flow.late_story_load(inquiry.MAP)

        stand(TASKS[17190]['targets'][0]['region'],1)
        self.assertNotIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17190,-1)
        stand(TASKS[17190]['targets'][0]['region'])
        self.assertIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17190)
        actor,_ = talk(30)
        self.assertIn(q.EVENT_NOTIFY,map(op,flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',17191,actor,1))))
        flow.submit(17191)
        stand(TASKS[17192]['targets'][0]['region'])
        self.assertIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17192)
        row = flow.store.state.story_opening['wanxiang']
        with patch.object(story.quick,'clock',return_value=row['since']+14.999):
            self.assertNotIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17193,-1)
        with patch.object(story.quick,'clock',return_value=row['since']+15):
            self.assertIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17193)
        flow.submit(17194,-1)
        stand(TASKS[17194]['entry_region'],1)
        self.assertNotIn(0x3fd,map(op,story.poll()))
        entered = enter()
        event = dungeon.school_event
        self.assertIsInstance(event,inquiry.WanxiangInquiry)
        self.assertIn(event.cue(797688),entered)
        self.assertEqual(dungeon.context['plane_id'],521723)
        self.assertEqual(event.step,inquiry.QUESTION)
        actor,_ = talk(7)
        choose(actor,1014040005,-1)
        interrupted = flow.late_story_poll(world,dungeon)
        self.assertIn(event.cue(798108,actor),interrupted)
        self.assertFalse(event.question_heard)
        self.assertIn(0x3fd,map(op,flow.session.instances._leave(b'inquiry-question-resume',voluntary=True)))
        flow.late_story_load(10097)
        enter()
        event = dungeon.school_event
        self.assertEqual(event.step,inquiry.QUESTION)
        self.assertFalse(event.question_heard)
        actor,_ = talk(7)
        choose(actor,1014040005,-1)
        for _ in range(10):
            flow.late_story_poll(world,dungeon)
            if event.question_heard:
                break
            clock.now += 6
        self.assertTrue(event.question_heard)
        self.assertEqual(event.step,inquiry.QUESTION)
        flow.submit(17194,-1)
        actor,_ = talk(7)
        point = world.points['7']
        for axis in ('x','y','z'):
            far = dict(point['position'],layer=point['layer'])
            far[axis] += 300
            stand(far)
            choose(actor,1014040005,-1)
        actor,_ = talk(7)
        choose(actor,1014040005,0)
        choose(actor,1014040005,-1)
        self.assertEqual(event.step,inquiry.NEWS)
        flow.late_story_poll(world,dungeon)
        self.assertIn(0x3fd,map(op,flow.session.instances._leave(b'inquiry-news-resume',voluntary=True)))
        flow.late_story_load(10097)
        enter()
        event = dungeon.school_event
        self.assertEqual(event.step,inquiry.NEWS)
        news = flow.late_story_advance(world,dungeon,clock,inquiry.REQUEST,maximum=60)
        self.assertIn(event.cue(798139,world.points['4']['actor']),news)
        self.assertIn(0x3fd,map(op,flow.session.instances._leave(b'inquiry-request-resume',voluntary=True)))
        flow.late_story_load(10097)
        enter()
        event = dungeon.school_event
        self.assertEqual(event.step,inquiry.REQUEST)
        actor = world.points['6']['actor']
        choose(actor,1014040204,-1)
        actor,_ = talk(6)
        stand(dict(world.points['6']['position'],layer=0),1)
        choose(actor,1014040204,-1)
        actor,_ = talk(6)
        choose(actor,1014040204,0)
        self.assertEqual(event.step,inquiry.DONE)
        flow.submit(17194,-1)
        self.assertIn(0x3fd,map(op,flow.late_story_poll(world,dungeon)))
        returned = flow.late_story_load(10097)
        notice = q.build_events([(1,(17194,0,1,None))])
        self.assertIn(notice,[*returned,*story.poll()])
        self.assertNotIn(notice,story.poll())
        flow.submit(17194)
        old = copy.deepcopy(flow.store.state.wallets)
        flow.submit(3494)
        flow.submit(3494,-1)
        self.assertEqual(flow.store.state.wallets['bound_silver'],old.get('bound_silver',0)+1000000)
        self.assertEqual(flow.store.state.wallets['xiuwei'],old.get('xiuwei',0)+100000)
        self.assertEqual(flow.store.state.story_opening['quest'],17959)
        self.assertEqual(flow.store.state.story_opening['wanxiang']['quest'],17195)
        loaded = PurchaseStore(flow.store.path,flow.store.actor,flow.store.policies).state
        self.assertEqual(loaded.story_opening,flow.store.state.story_opening)
        self.assertEqual(loaded.wallets,flow.store.state.wallets)
        stand(TASKS[17195]['targets'][0]['region'])
        self.assertIn(q.EVENT_NOTIFY,map(op,story.poll()))
        flow.submit(17195)
        actor,_ = talk(31)
        self.assertIn(q.EVENT_NOTIFY,map(op,flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',17196,actor,1))))
        flow.submit(17196)
        self.assertEqual(flow.store.state.story_opening['wanxiang']['quest'],17197)

    def test_shaolin(self):
        self.replay(6,False)

    def test_conglong(self):
        self.replay(10,False)

    def test_changsheng(self):
        self.replay(12,False)

    def test_shaolin_expanded(self):
        self.replay(6,True)

    def test_conglong_expanded(self):
        self.replay(10,True)

    def test_changsheng_expanded(self):
        self.replay(12,True)
