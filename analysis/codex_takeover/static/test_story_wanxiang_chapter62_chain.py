"""第62回同一临时角色的真实场景、任务交付、重登与门派隔离。"""
import copy
import gc
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from build_scene_probe import decode_scene
from gm_online_level import OnlineLevel
from native_items import EquipmentItem
import quest_protocol as q
from static import test_story_wanxiang_painting as painting_tests
from static.test_career_session_integration import op
import story_opening as primary
import story_wanxiang_main as main
import story_wanxiang_painting as painting


SEQUENCE = (17205,9200,17206,9201,17207,9202,17208,9203,9204,9205)
REWARDS = {9200:(2000000,200000),9201:(2000000,200000),
           9202:(2000000,200000),9203:(1000000,100000),9204:(0,0),9205:(0,0)}


class Chapter62ChainSourceTests(unittest.TestCase):
    def test_original_predecessors_and_each_parent_reward(self):
        source = json.loads((Path(__file__).parent/'wanxiang_62/quest_continuation_sources.json').read_text('utf8'))
        rows = {row['quest']:ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
                for row in source['quests']}
        start = main.PATH.index(SEQUENCE[0])
        self.assertEqual(main.PATH[start:start+len(SEQUENCE)],SEQUENCE)
        for parent,previous in zip(range(9200,9206),(3500,9200,9201,9202,9203,9204)):
            with self.subTest(quest=parent):
                row = rows[parent]
                self.assertEqual(int(row.find('./dwForwardQuestsIdArray/dwForwardQuestsIdArray').get('v')),previous)
                self.assertEqual(tuple(int(row.get(k)) for k in ('nMoneyReward','nXiuweiReward')),REWARDS[parent])
                self.assertEqual(row.get('enCareer'),'ANY_MARTIALART')
                reward = main.TASKS[parent].get('reward',{})
                self.assertEqual((reward.get('silver',0),reward.get('xiuwei',0)),REWARDS[parent])
                goods = [dict(career=None,kind='equip',id=int(item.get('dwItemReward')),
                              count=int(item.get('nItemRewardCount')),bound=item.get('bBinding')=='true')
                         for item in row.iter('regularItemReward')
                         if item.get('dwItemReward') not in (None,'0')]
                self.assertEqual(reward.get('goods',[]),goods)
        self.assertEqual(tuple(map(sum,zip(*REWARDS.values()))),(7000000,700000))


class Chapter62ChainTests(unittest.TestCase):
    def bind(self,case,previous):
        for key in ('game','world','dungeon','terrain','clock','primary','wallets'):
            setattr(case,key,getattr(previous,key))
        case.CAREER = case.game.role['career']
        case.story = case.game.session.calendar.force_quick.story
        return case

    def delivered(self,case,last,next_quest):
        state = case.saved()
        self.assertEqual((state.story_opening['wanxiang']['quest'],state.story_opening['wanxiang']['bits']),
                         (next_quest,0))
        silver,xiuwei = map(sum,zip(*(REWARDS[qid] for qid in range(9200,last+1))))
        expected = self.initial_wallets.copy()
        expected.update(bound_silver=expected.get('bound_silver',0)+silver,
                        xiuwei=expected.get('xiuwei',0)+xiuwei)
        self.assertEqual(state.wallets,expected)
        reward_items = [item for item in state.items if item.template_id==8109784]
        self.assertEqual(len(reward_items),int(last>=9203))
        if reward_items:
            self.assertIsInstance(reward_items[0],EquipmentItem)
            self.assertEqual(reward_items[0].flags,1)
        held,done = main.snapshot(state.story_opening['wanxiang'],case.game.session.role['level'])
        completed = SEQUENCE[:SEQUENCE.index(next_quest)]
        self.assertTrue(set(completed)<=done)
        self.assertNotIn(next_quest,done)
        self.assertIn(next_quest,{row.quest_id for row in held})
        for qid in completed:
            case.game.submit(qid,-1)
        case.saved()

    def relog(self,case,quest,bits):
        before = copy.deepcopy(case.saved())
        game = case.game
        game.session = game.fixture.session = game.fixture.fresh()
        game.fixture.login(game.session)
        packets = game.fixture.select(game.session,game.role)
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],10097)
        self.assertEqual(scene['career'],case.CAREER)
        game.store = game.session.active[2].store
        game.role = game.session.role
        case.world,case.dungeon = game.session.npcs,game.session.dungeon
        case.world.terrain = case.dungeon.terrain = case.terrain
        case.dungeon.clock = case.clock
        skills = game.session.active[0]
        skills.clock = skills.entry_skills.clock = case.clock
        game.session.profile['fight'] = list(game.session.profile['fight'])
        game.session.profile['fight'][2:4] = [1000000]*2
        game.session.profile['fight'][7:9] = [1000000]*2
        game.late_story_load(10097)
        case.story = game.session.calendar.force_quick.story
        loaded = case.saved()
        self.assertEqual(loaded.story_opening,before.story_opening)
        self.assertEqual(loaded.wallets,before.wallets)
        self.assertEqual(loaded.items,before.items)
        self.assertEqual((loaded.story_opening['wanxiang']['quest'],loaded.story_opening['wanxiang']['bits']),
                         (quest,bits))
        self.assertEqual(loaded.story_opening['route'],case.CAREER)
        primary.validate(loaded.story_opening)
        gc.collect()

    def shanhai(self,previous):
        from static import test_story_wanxiang_shanhai as scene_tests
        import story_wanxiang_shanhai as scene
        case = self.bind(scene_tests.WanxiangShanhaiTests(),previous)
        case.flow = 40000
        case.game.submit(scene.QUEST,-1)
        case.game.submit(9201,-1)
        case.enter()
        enemies = case.enemies()
        self.assertEqual(len(enemies),11)
        case.defeat(enemies[0])
        mask,slot = case.event.step,enemies[0]['row']['boss_id']
        self.relog(case,scene.QUEST,mask)
        case.enter(mask)
        self.assertNotIn(slot,{node['row']['boss_id'] for node in case.enemies()})
        case.clear()
        case.game.submit(scene.QUEST,-1)
        actor = case.talk(19)
        case.choose(actor,expected=0)
        case.choose(actor)
        self.assertEqual(case.event.step,scene.DONE)
        case.game.submit(scene.QUEST,-1)
        self.assertIn(0x3fd,map(op,case.poll()))
        case.game.late_story_load(10097)
        case.game.submit(scene.QUEST)
        self.assertEqual(case.saved().story_opening['wanxiang']['quest'],9201)
        case.game.submit(scene.QUEST,-1)
        case.game.submit(9201)
        silver,xiuwei = REWARDS[9201]
        case.wallets.update(bound_silver=case.wallets.get('bound_silver',0)+silver,
                            xiuwei=case.wallets.get('xiuwei',0)+xiuwei)
        self.delivered(case,9201,17207)
        self.relog(case,17207,0)
        self.delivered(case,9201,17207)
        return case

    def yongqing(self,previous):
        from static import test_story_wanxiang_yongqing as scene_tests
        case = self.bind(scene_tests.YongqingIntegrationTests(),previous)
        case.flow = 62000
        case.game.submit(17207,-1)
        case.game.submit(9202,-1)
        case.test_real_eleven_deaths_all_checkpoints_original_menu_and_delivery_once()
        self.delivered(case,9202,17208)
        self.relog(case,17208,0)
        self.delivered(case,9202,17208)
        return case

    def daqian(self,previous):
        from static import test_story_wanxiang_daqian as scene_tests
        import story_wanxiang_daqian as scene
        case = self.bind(scene_tests.WanxiangDaqianTests(),previous)
        case.game.submit(scene.QUEST,-1)
        case.game.submit(9203,-1)
        case.enter()
        case.stand(scene.STAGE['areas']['300004'])
        case.advance_to(scene.CHOICE)
        actor,_ = case.talk(8)
        case.choose(actor,scene.ENTER_WORLD,0)
        case.choose(actor,scene.ENTER_WORLD)
        self.assertEqual(case.event.step,scene.CINEMATIC)
        case.advance_to(scene.AFTERMATH)
        self.relog(case,scene.QUEST,scene.AFTERMATH)
        case.enter(scene.AFTERMATH)
        case.stand(scene.STAGE['areas']['300005'])
        case.advance_to(scene.QUESTION)
        actor,_ = case.talk(7)
        case.choose(actor,scene.CONTINUE,0)
        case.choose(actor,scene.CONTINUE)
        case.advance_to(scene.DONE)
        self.assertEqual(case.dungeon.context['phase'],'complete')
        case.game.submit(scene.QUEST,-1)
        case.game.submit(9203,-1)
        self.assertIn(0x3fd,map(op,case.poll()))
        case.game.late_story_load(10097)
        case.game.submit(scene.QUEST)
        self.assertEqual(case.saved().story_opening['wanxiang']['quest'],9203)
        case.game.submit(scene.QUEST,-1)
        case.game.submit(9203)
        silver,xiuwei = REWARDS[9203]
        case.wallets.update(bound_silver=case.wallets.get('bound_silver',0)+silver,
                            xiuwei=case.wallets.get('xiuwei',0)+xiuwei)
        self.delivered(case,9203,9204)
        self.relog(case,9204,0)
        self.delivered(case,9203,9204)
        return case

    def tail(self,case):
        game = case.game
        level = OnlineLevel(game.session)
        level(game.session.active[2],game.session.role,dict(action='set_level',level=154),'c1'*16)
        self.assertNotIn(q.EVENT_NOTIFY,map(op,case.story.wanxiang.poll()))
        game.submit(9204,-1)
        game.submit(9205,-1)
        self.relog(case,9204,0)
        level = OnlineLevel(game.session)
        level(game.session.active[2],game.session.role,dict(action='set_level',level=155),'c2'*16)
        self.assertIn(q.EVENT_NOTIFY,map(op,case.story.wanxiang.poll()))
        game.submit(9204)
        self.delivered(case,9204,9205)
        self.relog(case,9205,0)
        self.assertIn(q.EVENT_NOTIFY,map(op,case.story.wanxiang.poll()))
        self.assertEqual(case.saved().story_opening['wanxiang']['bits'],1)
        packets = game.submit(9205)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,9205,0),packets)
        self.assertIn(q.build_result(q.ACCEPT_RSP,9901,0),packets)
        self.assertIn(q.build_result(q.ACCEPT_RSP,17255,0),packets)
        self.relog(case,17255,0)
        for qid in SEQUENCE:
            game.submit(qid,-1)
        state = case.saved()
        held,done = main.snapshot(state.story_opening['wanxiang'],155)
        self.assertEqual([row.quest_id for row in held],[9901,17255])
        self.assertTrue(set(SEQUENCE)<=done)
        primary.validate(state.story_opening)

    def replay(self,career):
        case = painting_tests.WanxiangPaintingTests()
        case.CAREER = career
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.initial_wallets = case.wallets.copy()
        self.assertFalse([item for item in case.game.store.state.items if item.template_id==8109784])
        case.flow(painting.BOOK_FUNCTIONS[0 if career!=10 else 1])
        self.delivered(case,9200,17206)
        self.relog(case,17206,0)
        self.delivered(case,9200,17206)
        case = self.shanhai(case)
        case = self.yongqing(case)
        case = self.daqian(case)
        self.tail(case)

    def test_shaolin_same_role_chapter62_chain(self):
        self.replay(6)

    def test_conglong_same_role_chapter62_chain(self):
        self.replay(10)

    def test_changsheng_same_role_chapter62_chain(self):
        self.replay(12)


if __name__=='__main__':
    unittest.main()
