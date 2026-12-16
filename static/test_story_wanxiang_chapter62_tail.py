"""万象第62回原章末条件、第63回接续及并行主线隔离。"""
import copy
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from gm_online_level import OnlineLevel
from native_purchase_store import PurchaseStore
import quest_protocol as q
from static import test_story_opening as opening
from static.test_career_session_integration import op
from static.test_story_branch_boundaries import main_progress
import story_opening as primary
import story_wanxiang_main as branch


class Chapter62TailTests(unittest.TestCase):
    def test_original_chapter_keeps_both_level_targets(self):
        source = json.loads((Path(__file__).parent/'wanxiang_62/quest_continuation_sources.json').read_text('utf8'))
        rows = {row['quest']:ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
                for row in source['quests']}
        for qid, predecessor in ((9204,9203),(9205,9204)):
            with self.subTest(quest=qid):
                row = rows[qid]
                self.assertEqual(row.find('./dwForwardQuestsIdArray/dwForwardQuestsIdArray').get('v'),str(predecessor))
                goal, = row.findall('./request/request')
                self.assertEqual((goal.get('enumGoal'),goal.get('dwGoalParam1')),('QRT_LEVEL_UP','155'))
                self.assertEqual((branch.TASKS[qid]['targets'][0]['kind'],branch.TASKS[qid]['targets'][0]['target']),
                                 ('QRT_LEVEL_UP',155))
        sequence = (17205,9200,17206,9201,17207,9202,17208,9203,9204,9205)
        start = branch.PATH.index(sequence[0])
        self.assertEqual(branch.PATH[start:start+len(sequence)],sequence)

    def replay(self, career):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        h.late_story_fixture(17959,career,1152)
        h.late_story_load(10097)
        story = h.session.calendar.force_quick.story
        state = copy.deepcopy(h.store.state)
        state.story_opening = main_progress(career,3476,2)
        state.story_opening['wanxiang'] = dict(quest=9204,since=1760000100,bits=0)
        h.store._commit(state)
        main = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        wallets = copy.deepcopy(state.wallets)
        level = OnlineLevel(h.session)
        level(h.session.active[2],h.session.role,dict(action='set_level',level=154),'81'*16)
        self.assertNotIn(q.EVENT_NOTIFY,map(op,story.wanxiang.poll()))
        h.submit(9204,-1)
        h.submit(9205,-1)
        level(h.session.active[2],h.session.role,dict(action='set_level',level=155),'82'*16)
        self.assertIn(q.EVENT_NOTIFY,map(op,story.wanxiang.poll()))
        h.submit(9204)
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'],9205)
        h.submit(9204,-1)
        self.assertIn(q.EVENT_NOTIFY,map(op,story.wanxiang.poll()))
        held, done = branch.snapshot(h.store.state.story_opening['wanxiang'],155)
        self.assertEqual([row.quest_id for row in held],[9205])
        self.assertEqual(held[0].counters[0],1)
        self.assertNotIn(9205,done)
        packets = h.submit(9205)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,9205,0),packets)
        self.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                          h.store.state.story_opening['wanxiang']['bits']),(17255,0))
        self.assertIn(q.build_result(q.ACCEPT_RSP,9901,0),packets)
        self.assertIn(q.build_result(q.ACCEPT_RSP,17255,0),packets)
        h.submit(9205,-1)
        saved = PurchaseStore(h.store.path,h.store.actor,h.store.policies).state
        primary.validate(saved.story_opening)
        held, done = primary.rows(saved.story_opening,155,1760000200)
        self.assertEqual([row.quest_id for row in held],[9901,17255])
        self.assertTrue({3476,9204,9205} <= done)
        self.assertEqual({k:v for k,v in saved.story_opening.items() if k!='wanxiang'},main)
        self.assertEqual(saved.wallets,wallets)

    def test_shaolin_terminal_delivery_and_reload(self):
        self.replay(6)

    def test_conglong_terminal_delivery_and_reload(self):
        self.replay(10)

    def test_changsheng_terminal_delivery_and_reload(self):
        self.replay(12)


if __name__=='__main__':
    unittest.main()
