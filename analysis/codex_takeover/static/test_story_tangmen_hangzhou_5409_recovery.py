"""唐门出师及杭州土地庙的Session故障恢复；零计数入口夹具，非fresh chain。"""
import copy
import json
from pathlib import Path
import random
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

import native_purchase_store
import quest_protocol as q
import story_opening as main
from npc_protocol import build_npc_talk_response
from static import test_story_opening as opening_support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_hangzhou_5409_recovery_20261126'


class TangmenHangzhou5409RecoveryTests(unittest.TestCase):
    def setUp(self):
        (OUT/'runs').mkdir(parents=True, exist_ok=True)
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
        path = OUT/'runs'/f'{self._testMethodName}_{time.time_ns()}.json'
        path.write_text(json.dumps(dict(test=self.id(), observations=self.observed,
            fixture_root=str(self.flow.fixture.root),
            boundary='唐门27150或5409零计数与前章receipt入口夹具；其后实际Session请求/技能，非fresh chain。'),
            ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        print('OBSERVATIONS', path)

    def start(self, qid):
        from native_travel_catalog import tables, transfer_location
        self.flow.start(4)
        path = main.story_path(qid, 4)
        self.assertLess(path.index(27145), path.index(qid))
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening.update(quest=qid, bits=0, receipt=[
            f"{'a'*32}.{prior:064x}" for prior in path[:path.index(qid)] if prior in main.PAID])
        if qid == 5409:
            state.story_opening['route'] = 4
        self.flow.store._commit(state)
        if qid == 5409:
            self.flow.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
            self.load(10010)
        else:
            school = main.SCHOOLS[4]
            self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
            self.load(10005)
        self.bind()

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.story = self.flow.session.calendar.force_quick.story
        self.skills = self.flow.session.active[0]
        self.d.clock = self.world.clock = self.clock
        self.skills.clock = self.skills.entry_skills.clock = self.clock
        self.flow.session.travel.clock = self.clock
        self.d.rng = random.Random(0)
        self.d.terrain = Terrain()
        self.world.terrain = self.terrain = Terrain()

    def load(self, mid):
        return self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))

    def stand(self, slot, layer=None):
        point = self.world.points[str(slot)]
        self.terrain.pos = (point['x'], point['y'], 1000, point['layer'] if layer is None else layer)
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def meet(self, slot, menu=()):
        self.stand(slot)
        actor = self.world.points[str(slot)]['actor']
        self.assertIn(actor, self.world.visible)
        self.assertIn(build_npc_talk_response(actor, menu, npc_type=1),
            self.flow.send(0xcdc, struct.pack('>Q', actor)))
        return actor

    def talk(self, qid, slot):
        return self.flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, self.meet(slot), 0))

    def assets(self):
        state = self.flow.store.state
        return copy.deepcopy({key: getattr(state, key) for key in
            ('items', 'equipped', 'wallets', 'actor_experience')}) | dict(
                receipt=copy.deepcopy(state.story_opening['receipt']))

    def failed_write(self, action, marker, raises=False):
        live = self.flow.store.state
        before = copy.deepcopy(live)
        raw = self.flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError(marker)) as write:
            if raises:
                with self.assertRaisesRegex(OSError, marker):
                    action()
            else:
                action()
        write.assert_called_once()
        self.assertIs(self.flow.store.state, live)
        self.assertEqual(self.flow.store.state, before)
        self.assertEqual(self.flow.store.path.read_bytes(), raw)
        self.observed.append(dict(kind='store_failure', marker=marker, state_and_disk_rolled_back=True))

    def cold_reload(self, mid):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session, self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual(scene['map_id'], mid)
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.load(mid)

    def test_departure_dialogue_transfer_reward_retry_and_cold_handoff(self):
        self.start(27150)
        self.meet(25)
        actor = self.world.points['25']['actor']
        talk = lambda: self.flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', 27150, actor, 0))
        self.failed_write(talk, '27150对白失败')
        self.assertIn(q.EVENT_NOTIFY, map(op, talk()))
        self.failed_write(lambda: self.flow.submit(27150, -1), '27150交付失败')
        self.assertIn(self.skills.learn_packet, self.flow.submit(27150))
        self.assertEqual(self.flow.store.state.story_opening['quest'], 27155)
        self.failed_write(self.story.poll, '27155传送提案失败', raises=True)
        self.assertIn(0x3fd, map(op, self.story.poll()))
        self.assertEqual(self.flow.store.state.travel['pending']['teleport_id'], 16231)
        self.load(10005)
        self.cold_reload(10005)
        self.assertNotIn(0x3fd, map(op, self.story.poll()))
        self.meet(5)
        actor = self.world.points['5']['actor']
        talk = lambda: self.flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', 27155, actor, 0))
        self.failed_write(talk, '27155对白失败')
        self.assertIn(q.EVENT_NOTIFY, map(op, talk()))
        self.failed_write(lambda: self.flow.submit(27155, -1), '27155奖励失败')
        before = self.assets()
        self.flow.submit(27155)
        awarded = self.assets()
        self.assertEqual(len(awarded['receipt']), len(before['receipt'])+1)
        self.assertTrue(any(i.template_id == 1000572 and i.flags & 1 for i in self.flow.store.state.items))
        self.cold_reload(10005)
        self.flow.submit(27155, -1)
        self.assertEqual(self.assets(), awarded)
        self.assertEqual(self.flow.store.state.story_opening['meditation']['quest'], 10741)
        actor = self.meet(26, (8002700,))
        self.assertIn(0x3fd, map(op, self.flow.send(0x151a, struct.pack('>QiI', actor, 8002701, 0))))
        self.load(10010)
        from identity_fishing_waters import catalog
        area, = catalog().regions(10010, 80122)
        self.terrain.pos = (area['x'], area['y'], 1000, 0)
        self.failed_write(self.story.poll, '27160区域失败', raises=True)
        self.assertIn(q.EVENT_NOTIFY, map(op, self.story.poll()))
        self.flow.submit(27160)
        for stage, slot in ((5414,14285), (5415,10644), (5413,31)):
            self.assertEqual((self.flow.store.state.story_opening['quest'],
                self.flow.store.state.story_opening['route']), (stage,4))
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(stage, slot)))
            self.flow.submit(stage)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 5661)
        self.observed.append(dict(kind='departure_to_hangzhou', quests=[27150,27155,27160,5414,5415,5413],
            following=5661, meditation_accepted=10741, failed_writes=6, cold_duplicate_reward_unchanged=True))

    def enter_temple(self):
        actor = self.meet(56, (1010401100,))
        self.assertIn(0x3fd, map(op, self.flow.send(0x151a, struct.pack('>QiI', actor, 1010401101, 0))))
        self.load(10700)
        return self.d.hangzhou_battle

    def dialogue(self, event, fault=False):
        before = event.step
        packets = self.d.poll_replies()
        self.assertTrue(event.next_line)
        while event.lines:
            self.clock.now = max(self.clock.now+.01, event.next_line)
            packets += self.d.poll_replies()
        self.clock.now = max(self.clock.now+.01, event.next_line)
        if before == 23:
            self.clock.now = max(self.clock.now, *(walk.arrival for walk in event.merchants))
        if fault:
            deadline, panel = event.next_line, event.last_panel
            self.failed_write(self.d.poll_replies, f'5409对白{before}提交失败', raises=True)
            retained = dict(deadline=event.next_line, last_panel=event.last_panel)
            retried = self.d.poll_replies()
            packets += retried
            self.observed.append(dict(kind='temple_dialogue_retry', before=before, after=event.step,
                deadline_before=deadline, panel_before=panel, cache_after_failure=retained,
                opening_replayed=event.cue(event.speeches[before][0][1]) in retried))
            self.assertEqual(event.step, before+1, self.observed[-1])
            self.assertEqual(retained, dict(deadline=deadline, last_panel=panel))
            self.assertNotIn(event.cue(event.speeches[before][0][1]), retried)
        else:
            for _ in range(40):
                packets += self.d.poll_replies()
                if event.step != before:
                    break
                self.clock.now += 2
            self.assertEqual(event.step, before+1)
        return packets

    def test_temple_dialogue_failure_actual_combat_cold_checkpoint_and_reward_once(self):
        self.start(5409)
        initial = self.assets()
        event = self.enter_temple()
        self.stand(65)
        self.dialogue(event, fault=True)
        self.assertEqual((event.step, self.d.index), (1,0))
        self.assertEqual(self.assets(), initial)
        self.cold_reload(10010)
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        event = self.enter_temple()
        self.assertEqual((event.step, self.d.index), (1,0))
        self.assertNotIn(event.cue(186958), self.d.poll_replies())
        failures = []
        replace = native_purchase_store._replace_purchase_bytes

        def fail_real_death(path, data):
            doc = json.loads(data)
            if Path(path) == self.flow.store.path and not failures and doc['story_opening']['bits'] == 2:
                self.assertEqual(event.step, 1)
                self.assertEqual(self.d.context['dead'], [])
                self.assertGreater(self.d.boss['hp'][0], 0)
                failures.append(dict(proposed_bits=2, dead=doc['travel']['instance']['dead']))
                raise OSError('5409真实首敌击败落盘失败')
            return replace(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_real_death):
            self.flow.defeat_hangzhou_opponent(event, 0)
        self.assertEqual(len(failures), 1)
        self.assertEqual(event.step, 2)
        self.assertEqual(self.assets(), initial)
        self.cold_reload(10010)
        event = self.enter_temple()
        self.assertEqual((event.step, self.d.index), (2,1))
        self.assertEqual(self.d.rows[1]['boss_id'], 1000231)
        self.observed.append(dict(kind='real_combat_cold_retry', failed_proposals=failures,
            restored_bits=2, next_original_boss=1000231, rewards_unchanged=True))
        for index in range(1, len(self.d.rows)):
            if index == 15:
                self.stand(54)
                self.dialogue(event, fault=True)
            if index == 21:
                self.stand(54)
                for walk in event.merchants:
                    self.world.height_details[walk.slot] = dict(z_factor=2)
                self.dialogue(event, fault=True)
                self.assertTrue(all(walk.arrived for walk in event.merchants))
            if index == 30:
                self.dialogue(event, fault=True)
            self.flow.defeat_hangzhou_opponent(event, index)
        self.stand(9916)
        self.dialogue(event, fault=True)
        self.assertEqual(event.step, 36)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10010)
        self.assertEqual(self.assets(), initial)
        self.failed_write(lambda: self.flow.submit(5409, -1), '5409奖励失败')
        silver = self.flow.store.state.wallets.get('bound_silver', 0)
        self.flow.submit(5409)
        self.assertEqual((self.flow.store.state.story_opening['quest'],
            self.flow.store.state.story_opening['route']), (5421,4))
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], silver+480)
        self.assertEqual(sum(i.template_id == 6004003 for i in self.flow.store.state.items), 1)
        awarded = self.assets()
        self.assertEqual(len(awarded['receipt']), len(initial['receipt'])+1)
        self.cold_reload(10010)
        self.flow.submit(5409, -1)
        self.assertEqual(self.assets(), awarded)
        self.observed.append(dict(kind='temple_completed', actual_original_enemies=31, checkpoint_bits=[1,2],
            dialogue_fault_steps=[0,16,23,33,35], following=self.flow.store.state.story_opening['quest'],
            silver_delta=480, item=6004003,
            receipt_added=1, cold_duplicate_reward_unchanged=True))


if __name__ == '__main__':
    unittest.main()
