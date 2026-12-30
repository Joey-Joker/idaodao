"""27080后唐门原路线：忘忧谷实战恢复对照、议事对白落盘重试；入口夹具非fresh。"""
import copy
import json
from pathlib import Path
import random
import struct
import tempfile
import unittest
from unittest.mock import patch

import native_purchase_store
import story_opening as main
from npc_protocol import build_npc_talk_response
from static import test_story_opening as opening_support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_post27080_recovery_20261126'


class TangmenPost27080RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        self.observed = []
        self.flow = opening_support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.addCleanup(self.record)
        self.flow.use_expanded_dungeon_rules()
        self.clock = Clock()
        self.clock.now = 100.

    def record(self):
        (OUT/(self._testMethodName+'.json')).write_text(json.dumps(dict(
            fixture_root=str(self.flow.fixture.root), observations=self.observed,
            boundary='本段bits=0及前章receipt入口夹具；本段只用原交互/对白/真实技能推进；非fresh chain。'),
            ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def start(self, qid):
        self.flow.start(4)
        path = main.story_path(qid)
        self.assertLess(path.index(27080), path.index(qid))
        state = copy.deepcopy(self.flow.store.state)
        # 与已有唐门原路线测试相同的入口夹具；不注入本段完成位。
        state.story_opening.update(quest=qid, bits=0, receipt=[
            f"{'a'*32}.{prior:064x}" for prior in path[:path.index(qid)] if prior in main.PAID])
        self.flow.store._commit(state)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10005)
        self.bind()
        self.initial_assets = self.assets()

    def load(self, mid):
        return self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.skills = self.flow.session.active[0]
        self.story = self.flow.session.calendar.force_quick.story
        self.d.clock = self.world.clock = self.clock
        self.skills.clock = self.skills.entry_skills.clock = self.clock
        self.flow.session.travel.clock = self.clock
        self.d.rng = random.Random(0)
        self.d.terrain = Terrain()
        self.world.terrain = self.terrain = Terrain()

    def assets(self):
        state = self.flow.store.state
        return copy.deepcopy({name: getattr(state, name) for name in
            ('items', 'equipped', 'wallets', 'actor_experience')}) | dict(
                receipt=copy.deepcopy(state.story_opening['receipt']))

    def visible_at(self, pos):
        self.terrain.pos = pos
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def meet(self, slot, menu=()):
        point = self.world.points[str(slot)]
        self.visible_at((point['x'], point['y'], 1000, point['layer']))
        self.assertIn(point['actor'], self.world.visible)
        packets = self.flow.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertIn(build_npc_talk_response(point['actor'], menu, npc_type=1), packets)
        return point['actor']

    def enter_wangyou(self):
        self.terrain.pos = (71526,72892,36835,0)
        self.assertIn(0x3fd, map(op, self.story.poll()))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'], 12304)
        packets = self.load(12304)
        self.assertEqual(self.d.context['plane_id'], 515304)
        return self.d.school_event, packets

    def enter_judgment(self):
        actor = self.meet(25, (1011603400,))
        packets = self.flow.send(0x151a, struct.pack('>QiI', actor, 1011603400, 0))
        self.assertIn(0x3fd, map(op, packets))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'], 12306)
        packets += self.load(12306)
        self.assertEqual(self.d.context['plane_id'], 515306)
        return self.d.school_event, packets

    def begin(self, pos):
        event = self.d.school_event
        packets = []
        for _ in range(40):
            self.visible_at(pos)
            packets += self.d.poll_replies()
            if event.next_line:
                return packets
            self.clock.now += 1
        self.fail('原对白未开始')

    def fail_and_retry_dialogue(self, first_cue):
        event = self.d.school_event
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            self.d.poll_replies()
        self.clock.now = max(self.clock.now, event.next_line)
        if event.spec.quest == 27065:
            self.clock.now = max(self.clock.now, event.ambush_at+max(t[-1] for t in event.ambush.times.values()))
        before, live, raw = copy.deepcopy(self.flow.store.state), self.flow.store.state, self.flow.store.path.read_bytes()
        deadline, step = event.next_line, event.step
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('唐门本段对白落盘失败')) as write:
            with self.assertRaisesRegex(OSError, '唐门本段对白落盘失败'):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(self.flow.store.state, live)
        self.assertEqual(self.flow.store.state, before)
        self.assertEqual(self.flow.store.path.read_bytes(), raw)
        retained = event.next_line
        packets = self.d.poll_replies()
        observed = dict(kind='dialogue_write_retry', quest=event.spec.quest, before=step,
            after_retry=event.step, deadline_before=deadline, deadline_after_failure=retained,
            first_cue_replayed=event.cue(first_cue) in packets, state_and_disk_rolled_back=True)
        self.observed.append(observed)
        self.assertEqual(event.step, step+1, observed)
        self.assertEqual(retained, deadline)
        self.assertNotIn(event.cue(first_cue), packets)
        return packets

    def cold_reload(self):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session, self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.load(scene['map_id'])
        self.assertEqual(scene['map_id'], 10005)
        self.assertIsNone(self.flow.store.state.travel['instance'])

    def test_wangyou_real_combat_write_failure_and_cold_checkpoint(self):
        self.start(27065)
        event, _ = self.enter_wangyou()
        self.meet(30)
        self.begin(self.terrain.pos)
        self.fail_and_retry_dialogue(75)
        self.assertEqual(event.step, 1)
        failures = []
        replace = native_purchase_store._replace_purchase_bytes

        def fail_real_death(path, data):
            doc = json.loads(data)
            if Path(path) == self.flow.store.path and not failures and doc['story_opening']['bits'] == 2:
                failures.append(dict(proposed_bits=2, dead=doc['travel']['instance']['dead']))
                self.assertEqual(event.step, 1)
                self.assertEqual(self.d.context['dead'], [])
                self.assertGreater(self.d.boss['hp'][0], 0)
                raise OSError('忘忧谷实际击败落盘失败')
            return replace(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_real_death):
            self.flow.defeat_hangzhou_opponent(event, 0)
        self.assertEqual(len(failures), 1)
        self.assertEqual(event.step, 2)
        self.assertEqual(len(self.d.context['dead']), 1)
        self.assertEqual(self.assets(), self.initial_assets)
        self.observed.append(dict(kind='real_combat_retry', failed_proposals=failures,
            committed_bits=2, dead_count=1, reward_unchanged=True))
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'], 2)
        event, packets = self.enter_wangyou()
        self.assertEqual((event.step, self.d.index), (2,1))
        self.assertEqual(self.d.rows[self.d.index]['boss_id'], 39)
        self.assertNotIn(event.cue(75), packets)
        self.flow.defeat_hangzhou_opponent(event, 1)
        self.assertEqual(event.step, 3)
        self.assertEqual(self.assets(), self.initial_assets)
        self.flow.submit(27065, -1)
        self.observed.append(dict(kind='cold_checkpoint', restored_bits=2, next_original_boss=39,
            actual_next_defeat_bits=3, rewards_unchanged=True))

    def test_judgment_dialogue_write_retry_cold_movie_and_reward_once(self):
        self.start(27145)
        event, _ = self.enter_judgment()
        self.begin((47338,80618,51158,0))
        packets = self.fail_and_retry_dialogue(1144)
        self.assertIn(event.cue(328), packets)
        self.assertTrue(event.movie_sent)
        self.assertFalse(self.d.poll_replies())
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.assets(), self.initial_assets)
        self.flow.submit(27145, -1)
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.assertEqual(self.assets(), self.initial_assets)
        event, packets = self.enter_judgment()
        packets += self.d.poll_replies()
        self.assertIn(event.cue(328), packets)
        self.assertNotIn(event.cue(1144), packets)
        self.assertEqual(event.step, 1)
        self.assertFalse(self.d.poll_replies())
        self.observed.append(dict(kind='cold_movie_checkpoint', restored_bits=1,
            movie_cue_328=True, opening_replayed=False, rewards_unchanged=True))
        packets = self.flow.send(0x4e2f, struct.pack('>i', 0))
        self.assertIn(0x3fd, map(op, packets))
        self.assertIn(event.cue(459), packets)
        self.assertEqual(self.flow.store.state.story_opening['bits'], 2)
        self.load(10005)
        self.assertEqual(self.assets(), self.initial_assets)
        silver = self.flow.store.state.wallets.get('bound_silver', 0)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('议事领奖落盘失败')) as write:
            self.flow.submit(27145, -1)
        write.assert_called_once()
        self.assertEqual(self.assets(), self.initial_assets)
        self.flow.submit(27145)
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], silver+90)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 27150)
        awarded = self.assets()
        self.assertEqual(len(awarded['receipt']), len(self.initial_assets['receipt'])+1)
        self.cold_reload()
        self.assertEqual(self.assets(), awarded)
        self.flow.submit(27145, -1)
        self.assertEqual(self.assets(), awarded)
        self.observed.append(dict(kind='reward_once', bound_silver_delta=90,
            receipt_added=1, failed_claim_retried=True, cold_duplicate_unchanged=True))


if __name__ == '__main__':
    unittest.main()
