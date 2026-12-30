"""万象阁调查按原人物、酒坛采集及10秒等待接续。"""
import copy
import struct
import unittest
from unittest.mock import patch

import entity_protocol as wire
import quest_protocol as q
from native_purchase_store import PurchaseStore
from static import test_story_opening as opening
from static.test_career_session_integration import op
from story_wanxiang_main import TASKS


class WanxiangInvestigationTests(unittest.TestCase):
    def replay(self,career):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        world,dungeon,terrain,_ = h.late_story_fixture(17959,career,1152)
        h.late_story_load(10097)
        story = h.session.calendar.force_quick.story
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=17198,bits=0)
        h.store._commit(state)

        def stand(p,bias=0):
            terrain.pos = p['x'],p['y'],p['z'],p['layer']+bias
            h.late_story_poll(world,dungeon)

        def talk(qid):
            t, = TASKS[qid]['targets']
            stand(t)
            actor = world.points[str(t['instance'])]['actor']
            self.assertIn(0xce5,map(op,h.send(0xcdc,struct.pack('>Q',actor))))
            self.assertIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,actor,t['index']))))
            h.submit(qid)

        h.submit(3496,-1)
        talk(17198)
        _,x,y,z,_ = TASKS[17199]['targets'][0]['points'][0]
        stand(dict(x=x+201,y=y,z=z,layer=0))
        story.poll()
        rid, = story.wanxiang.gathering.points
        owner = h.role['actor_id']
        raw = struct.pack('>iQQ',1,rid,owner)
        self.assertIn(wire.build_activate_notify(rid,owner,-1),h.send(wire.ACTIVATE_REQ,raw))
        stand(dict(x=x,y=y,z=z,layer=0),1)
        self.assertIn(wire.build_activate_notify(rid,owner,-1),h.send(wire.ACTIVATE_REQ,raw))
        h.submit(17199,-1)
        stand(dict(x=x+200,y=y,z=z,layer=0))
        self.assertIn(wire.build_collect_phase(930251,owner,rid,2,0),h.send(wire.ACTIVATE_REQ,raw))
        self.assertIn(q.build_events([(1,(17199,0,1,None))]),story.poll())
        h.submit(17199)
        h.submit(17199,-1)
        talk(17200)
        since = h.store.state.story_opening['wanxiang']['since']
        with patch.object(story.quick,'clock',return_value=since+9.999):
            self.assertNotIn(q.EVENT_NOTIFY,map(op,story.poll()))
        h.submit(17201,-1)
        with patch.object(story.quick,'clock',return_value=since+10):
            self.assertIn(q.EVENT_NOTIFY,map(op,story.poll()))
        h.submit(17201)
        before = dict(h.store.state.wallets)
        h.submit(3496)
        h.submit(3496,-1)
        self.assertEqual(h.store.state.wallets['bound_silver'],before.get('bound_silver',0)+2000000)
        self.assertEqual(h.store.state.wallets['xiuwei'],before.get('xiuwei',0)+200000)
        self.assertEqual(h.store.state.story_opening['quest'],17959)
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'],17202)
        saved = PurchaseStore(h.store.path,h.store.actor,h.store.policies).state
        self.assertEqual(saved.story_opening,h.store.state.story_opening)
        self.assertEqual(saved.wallets,h.store.state.wallets)

    def test_shaolin(self):
        self.replay(6)

    def test_conglong(self):
        self.replay(10)

    def test_changsheng(self):
        self.replay(12)
