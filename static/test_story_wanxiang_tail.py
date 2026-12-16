"""第61回章末等级、封印开放与第62回原前置接取。"""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from gm_online_level import OnlineLevel
from native_purchase_store import PurchaseStore
import quest_protocol as q
from static.calendar import test_quest_protocol as original_protocol
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_opening as main
import story_wanxiang_main as branch


class WanxiangTailTests(unittest.TestCase):
    def reload(self, h, terrain):
        saved = copy.deepcopy(h.store.state.story_opening)
        h.session = h.fixture.fresh()
        h.fixture.login(h.session)
        packets = h.fixture.select(h.session, h.role)
        h.store = h.session.active[2].store
        h.session.npcs.terrain = h.session.dungeon.terrain = terrain
        packets.extend(h.late_story_load(h.session.travel.location['map_id']))
        self.assertEqual(h.store.state.story_opening, saved)
        self.assert_snapshot(h, packets)
        return h.session.calendar.force_quick.story

    def assert_snapshot(self, h, packets):
        snapshot = [packet for packet in packets if op(packet) == q.SNAPSHOT][-1]
        cpu = original_protocol.QuestProtocol().decode(snapshot, 0x3ace3a0)
        base = original_protocol.OUTPUT + 12
        accepted = {}
        for index in range(cpu.read(base, 4)):
            start = base + 4 + index * 0x128
            accepted[cpu.read(start, 4)] = tuple(cpu.read(start + 18 + 4*i, 4) for i in range(8))
        expected, done = branch.snapshot(h.store.state.story_opening['wanxiang'], h.session.role['level'])
        self.assertEqual(set(accepted) & branch.TASKS.keys(), {row.quest_id for row in expected})
        for row in expected:
            self.assertEqual(accepted[row.quest_id], row.counters)
        committed = {qid for qid in branch.TASKS
                     if cpu.read(base + 0x73a4 + qid//8, 1) & (1 << (qid % 8))}
        self.assertEqual(committed, done)

    def replay(self, career):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        world, dungeon, _, _ = h.late_story_fixture(17959, career, 1152)
        h.late_story_load(10097)
        story = h.session.calendar.force_quick.story
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=3499, bits=0)
        h.store._commit(state)
        primary = {k:v for k,v in state.story_opening.items() if k != 'wanxiang'}
        wallets = copy.deepcopy(state.wallets)
        level = OnlineLevel(h.session)
        level(h.session.active[2], h.session.role, dict(action='set_level', level=154), '61'*16)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
        held, done = branch.snapshot(h.store.state.story_opening['wanxiang'], 154)
        self.assertEqual([(row.quest_id, row.counters[0]) for row in held], [(3499, 0)])
        self.assertNotIn(3499, done)
        h.submit(3499, -1)
        level(h.session.active[2], h.session.role, dict(action='set_level', level=155), '62'*16)
        self.assertIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
        held, done = branch.snapshot(h.store.state.story_opening['wanxiang'], 155)
        self.assertEqual([row.quest_id for row in held], [3499])
        self.assertEqual(held[0].counters[0], 1)
        self.assertNotIn(3499, done)
        self.assert_snapshot(h, [story.quick.snapshot(h.store.state)])
        h.submit(3499)
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'], 3500)
        h.submit(3499, -1)
        release = main.LEVEL_SEAL_RELEASES[5]
        with patch.object(story.quick, 'clock', return_value=release-.001):
            self.assertNotIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
            held, done = branch.snapshot(h.store.state.story_opening['wanxiang'], 155)
            self.assertEqual([(row.quest_id, row.counters[0]) for row in held], [(3500, 0)])
            self.assertIn(3499, done)
            self.assertNotIn(3500, done)
            h.submit(3500, -1)
        with patch.object(story.quick, 'clock', return_value=release):
            self.assertIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
            held, done = branch.snapshot(h.store.state.story_opening['wanxiang'], 155)
            self.assertEqual([row.quest_id for row in held], [3500])
            self.assertEqual(held[0].counters[0], 1)
            self.assertNotIn(3500, done)
            self.assert_snapshot(h, h.submit(3500))
        h.submit(3500, -1)
        row = h.store.state.story_opening['wanxiang']
        self.assertEqual((row['quest'], row['bits']), (17205, 0))
        held, done = branch.snapshot(row, 155)
        self.assertEqual({r.quest_id for r in held}, {9200, 17205})
        self.assertTrue({3497, 3498, 3499, 3500} <= done)
        self.assertNotIn(9200, done)
        self.assertEqual({k:v for k,v in h.store.state.story_opening.items() if k != 'wanxiang'}, primary)
        self.assertEqual(h.store.state.wallets, wallets)
        saved = PurchaseStore(h.store.path, h.store.actor, h.store.policies).state
        self.assertEqual(saved.story_opening, h.store.state.story_opening)
        self.assertEqual(saved.wallets, wallets)
        main.validate(saved.story_opening)

    def test_ready_tail_gates_stay_accepted_across_relogin_until_delivery(self):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        _, _, terrain, _ = h.late_story_fixture(17959, 10, 1152)
        h.late_story_load(10097)
        OnlineLevel(h.session)(h.session.active[2], h.session.role,
                               dict(action='set_level', level=155), '63'*16)
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=3499, bits=1)
        h.store._commit(state)
        primary = {k: v for k, v in state.story_opening.items() if k != 'wanxiang'}
        for quest_id, following in ((3499, 3500), (3500, 17205)):
            with self.subTest(quest=quest_id):
                story = self.reload(h, terrain)
                status = main.quest_status(h.store.state.story_opening, 155, story.quick.clock())
                self.assertIn(quest_id, status['accepted'])
                self.assertNotIn(quest_id, status['committed'])
                self.assertEqual(h.store.state.story_opening['wanxiang']['bits'], 1)
                self.assert_snapshot(h, h.submit(quest_id))
                self.assertEqual(h.store.state.story_opening['wanxiang']['quest'], following)
                h.submit(quest_id, -1)
                story.wanxiang.poll()
        self.reload(h, terrain)
        self.assertEqual({k: v for k, v in h.store.state.story_opening.items() if k != 'wanxiang'}, primary)

    def test_danqing_parent_reward_can_be_claimed_once_after_child_delivery_and_relogin(self):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        _, _, terrain, _ = h.late_story_fixture(17959, 12, 1152)
        h.late_story_load(10097)
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=17205, bits=branch.completion_bits(branch.TASKS[17205]))
        h.store._commit(state)
        before = copy.deepcopy(h.store.state)
        self.assert_snapshot(h, h.submit(17205))
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'], 9200)
        self.assertEqual(h.store.state.wallets, before.wallets)
        self.reload(h, terrain)
        self.assert_snapshot(h, h.submit(9200))
        reward = branch.TASKS[9200]['reward']
        self.assertEqual(h.store.state.wallets['bound_silver'], before.wallets.get('bound_silver', 0) + reward['silver'])
        self.assertEqual(h.store.state.wallets['xiuwei'], before.wallets.get('xiuwei', 0) + reward['xiuwei'])
        status = main.quest_status(h.store.state.story_opening, h.session.role['level'],
                                   h.session.calendar.force_quick.clock())
        self.assertNotIn(9200, status['accepted'])
        self.assertIn(9200, status['committed'])
        self.assertEqual({k: v for k, v in h.store.state.story_opening.items() if k != 'wanxiang'},
                         {k: v for k, v in before.story_opening.items() if k != 'wanxiang'})
        saved = copy.deepcopy(h.store.state)
        h.submit(9200, -1)
        self.reload(h, terrain)
        h.submit(9200, -1)
        self.assertEqual(h.store.state.story_opening, saved.story_opening)
        self.assertEqual(h.store.state.wallets, saved.wallets)

    def test_shaolin(self):
        self.replay(6)

    def test_conglong(self):
        self.replay(10)

    def test_changsheng(self):
        self.replay(12)

    def test_tail_targets_match_original_table(self):
        source = json.loads((Path(__file__).parent/'wanxiang_61/quest_tail_sources.json').read_text('utf8'))
        rows = {r['quest']:r for r in source['quests']}
        self.assertEqual(rows[3499]['prerequisites'], [{'v':'3498'}])
        self.assertEqual(rows[3500]['prerequisites'], [{'v':'3499'}])
        self.assertEqual((branch.TASKS[3499]['targets'][0]['kind'], branch.TASKS[3499]['targets'][0]['target']),
                         ('QRT_LEVEL_UP', 155))
        self.assertEqual((branch.TASKS[3500]['targets'][0]['kind'], branch.TASKS[3500]['targets'][0]['target']),
                         ('QRT_LIFT_LEVEL_SEAL', 5))
        self.assertEqual(branch.PATH[branch.PATH.index(3500)+1], 17205)
