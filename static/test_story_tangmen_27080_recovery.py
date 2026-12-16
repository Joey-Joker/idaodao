"""27080零计数入口的原对白/实战、落盘重试与冷重登；非fresh chain。"""
import copy
import json
from pathlib import Path
import random
import struct
import tempfile
import unittest
from unittest.mock import patch

import native_purchase_store
import quest_protocol as quest
import story_opening as main
from npc_protocol import build_npc_talk_response
from static import test_story_opening as opening_support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain, request
from story_tangmen import AFTERMATH, DUEL, PUPPET_XP, TRAINING_DONE, TRAINING_START

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_27080_recovery_20261126'


class Tangmen27080RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        self.flow = opening_support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(4)
        path = main.story_path(27080)
        state = copy.deepcopy(self.flow.store.state)
        # 复用既有入口夹具，仅前章receipt；本段不注入完成计数。
        state.story_opening.update(quest=27080, bits=0, receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(27080)] if qid in main.PAID])
        self.flow.store._commit(state)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10005)
        self.clock = Clock()
        self.clock.now = 100.
        self.bind()
        self.initial_assets = self.assets()
        self.observed = []
        self.addCleanup(self.record)

    def record(self):
        (OUT/(self._testMethodName+'.json')).write_text(json.dumps(dict(
            fixture_root=str(self.flow.fixture.root), observations=self.observed,
            boundary='27080零计数入口夹具；本段只由原区域、原对白、实际技能推进；非fresh chain。'),
            ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def assets(self):
        state = self.flow.store.state
        return copy.deepcopy({name: getattr(state, name) for name in
            ('items', 'equipped', 'wallets', 'actor_experience')}) | dict(
                receipt=copy.deepcopy(state.story_opening['receipt']))

    def load(self, mid):
        return self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.skills = self.flow.session.active[0]
        self.d.clock = self.world.clock = self.clock
        self.skills.clock = self.skills.entry_skills.clock = self.clock
        self.flow.session.travel.clock = self.clock
        self.d.terrain = Terrain()
        self.world.terrain = self.npc_terrain = Terrain()
        self.d.rng = random.Random(0)

    def visible(self):
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.npc_terrain.complete()
            self.world.poll_replies()

    def enter(self):
        point = self.world.points['28']
        self.npc_terrain.pos = point['x'], point['y'], 1000, point['layer']
        self.visible()
        self.assertIn(point['actor'], self.world.visible)
        self.assertIn(build_npc_talk_response(point['actor'], (1011602800,), npc_type=1),
                      self.flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        packets = self.flow.send(0x151a, struct.pack('>QiI', point['actor'], 1011602800, 0))
        self.assertIn(0x3fd, map(op, packets))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'], 12303)
        packets += self.load(12303)
        self.assertEqual(self.flow.store.state.travel['instance']['plane_id'], 515303)
        return self.d.school_event, packets

    def room(self):
        self.d.terrain.pos = (47747, 82256, 51158, 1)
        self.d.poll_replies()
        self.assertEqual(self.d.school_event.step, 0)
        self.d.terrain.pos = (47747, 82256, 51158, 0)
        self.d.poll_replies()
        self.assertEqual(self.d.school_event.step, 1)

    def begin(self):
        event = self.d.school_event
        step = event.step
        self.npc_terrain.pos = (48130, 81000, 1000, 0)
        packets = []
        for _ in range(40):
            self.visible()
            packets += self.d.poll_replies()
            self.assertEqual(event.step, step)
            if event.next_line:
                return packets
            self.clock.now += 1
        self.fail(f'傀儡房原对白未开始：{step}')

    def finish_lines(self, fail=False):
        event = self.d.school_event
        if not event.next_line:
            self.begin()
        packets = []
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            packets += self.d.poll_replies()
        self.clock.now = max(self.clock.now, event.next_line)
        if fail:
            step, deadline = event.step, event.next_line
            live, state, raw = self.flow.store.state, copy.deepcopy(self.flow.store.state), self.flow.store.path.read_bytes()
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('27080对白落盘失败')) as write:
                with self.assertRaisesRegex(OSError, '27080对白落盘失败'):
                    self.d.poll_replies()
            write.assert_called_once()
            self.assertIs(self.flow.store.state, live)
            self.assertEqual(self.flow.store.state, state)
            self.assertEqual(self.flow.store.path.read_bytes(), raw)
            retained = event.next_line
            retry = self.d.poll_replies()
            observed = dict(kind='dialogue_commit_retry', step_before=step, step_after_retry=event.step,
                            deadline_before=deadline, deadline_after_failure=retained,
                            replayed_opening=event.cue(5299) in retry,
                            state_and_disk_rolled_back=True)
            self.observed.append(observed)
            self.assertEqual(event.step, step+1, observed)
            self.assertEqual(retained, deadline)
            cues = event.opening if step == 1 else ((3,4722,380),(0,3360,0)) if step == TRAINING_DONE else event.ending
            for _, cue, slot in cues:
                actor = self.world.points[str(slot)]['actor'] if slot else 0
                self.assertNotIn(event.cue(cue, actor), retry)
            packets += retry
        else:
            packets += self.d.poll_replies()
        return packets

    def spawn(self):
        event = self.d.school_event
        self.d.poll_replies()
        self.d.terrain.complete()
        self.d.poll_replies()
        self.assertTrue(event.wave_ready)
        return {node['row']['boss_id'] for node in self.d.dungeon_units.values()}

    def cast(self, flow):
        raw = request(PUPPET_XP, flow, 0, actor=self.flow.role['actor_id'])
        self.flow.session.handle_request(0x172, raw)
        self.assertTrue(self.skills.entry_skills.last_result['accepted'], self.skills.entry_skills.last_result)
        for _ in range(150):
            self.clock.now += .1
            self.d.accepted(self.skills.poll_replies())
            if not self.skills.entry_skills.pending:
                return raw
        self.fail('原万点繁星技能段未结束')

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

    def test_opening_commit_failure_retries_without_restarting_dialogue(self):
        event, _ = self.enter()
        self.room()
        self.begin()
        self.finish_lines(fail=True)
        self.assertEqual(event.step, TRAINING_START)
        self.assertEqual(self.d.context['dead'], [])
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.assets(), self.initial_assets)
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'], TRAINING_START)
        event, packets = self.enter()
        self.assertEqual(event.step, TRAINING_START)
        self.assertNotIn(event.cue(5299), packets)
        self.assertEqual(self.spawn(), set(range(368,380)))
        self.assertEqual(self.assets(), self.initial_assets)
        self.flow.submit(27080, -1)

    def test_real_training_retry_cold_survivors_dialogue_checkpoints_and_reward_once(self):
        event, _ = self.enter()
        self.room()
        self.finish_lines()
        self.assertEqual(event.step, TRAINING_START)
        self.spawn()
        first = next(n for n in self.d.dungeon_units.values() if n['row']['boss_id'] == 368)
        x, y, z, layer = first['physical']
        self.d.terrain.pos = (x-40, y, z, layer)
        failures = []
        replace = native_purchase_store._replace_purchase_bytes

        def fail_first_real_death(path, data):
            doc = json.loads(data)
            if Path(path) == self.flow.store.path and not failures and doc['story_opening']['bits'] > TRAINING_START:
                failures.append(dict(bits=doc['story_opening']['bits'],
                                     dead=doc['travel']['instance']['dead']))
                self.assertEqual(event.step, TRAINING_START)
                self.assertEqual(self.d.context['dead'], [])
                self.assertTrue(all(n['hp'][0] > 0 for n in self.d.dungeon_units.values()))
                raise OSError('27080实际击败落盘失败')
            return replace(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_first_real_death):
            raw = self.cast(701)
        self.assertEqual(len(failures), 1)
        cleared = event.step-TRAINING_START
        self.assertGreater(cleared, 0)
        self.assertLess(event.step, TRAINING_DONE)
        self.assertEqual(len(self.d.context['dead']), cleared.bit_count())
        self.observed.append(dict(kind='real_cast_write_failure', failed_proposals=failures,
                                  committed_bits=event.step, actual_dead=list(self.d.context['dead'])))
        self.flow.session.handle_request(0x172, raw)
        self.assertEqual(event.step, TRAINING_START+cleared)
        self.assertEqual(self.assets(), self.initial_assets)
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'], TRAINING_START+cleared)
        self.assertEqual(self.assets(), self.initial_assets)
        event, _ = self.enter()
        survivors = {slot for slot in range(368,380) if not cleared & (1 << (slot-368))}
        self.assertEqual(self.spawn(), survivors)
        self.observed.append(dict(kind='cold_relogin_survivors', bits=event.step, survivors=sorted(survivors)))
        for flow in range(702,742):
            if event.step == TRAINING_DONE:
                break
            first = next(n for n in self.d.dungeon_units.values() if n['hp'][0] > 0)
            x, y, z, layer = first['physical']
            self.d.terrain.pos = (x-40, y, z, layer)
            self.clock.now += 21
            self.d.poll_replies()
            self.cast(flow)
        self.assertEqual(event.step, TRAINING_DONE)
        self.d.poll_replies()
        self.finish_lines(fail=True)
        self.assertEqual(event.step, DUEL)
        self.flow.defeat_hangzhou_opponent(event, self.d.index, expected=AFTERMATH)
        self.finish_lines(fail=True)
        self.assertEqual(event.step, 4100)
        self.assertEqual(self.d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10005)
        before = self.assets()
        live, state, raw_save = self.flow.store.state, copy.deepcopy(self.flow.store.state), self.flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('27080领奖落盘失败')) as write:
            self.flow.submit(27080, -1)
        write.assert_called_once()
        self.assertIs(self.flow.store.state, live)
        self.assertEqual(self.flow.store.state, state)
        self.assertEqual(self.flow.store.path.read_bytes(), raw_save)
        self.flow.submit(27080)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 27101)
        self.assertTrue(any(i.template_id == 6402003 and i.flags & 1 for i in self.flow.store.state.items))
        after = self.assets()
        self.assertNotEqual(before, after)
        self.assertEqual(len(after['receipt']), len(before['receipt'])+1)
        self.cold_reload()
        self.assertEqual(self.assets(), after)
        self.flow.submit(27080, -1)
        self.assertEqual(self.assets(), after)
        self.observed.append(dict(kind='reward_retry_and_cold_relogin', quest=27101,
                                  receipt_added=1, reward_unchanged_after_cold_and_duplicate=True))


if __name__ == '__main__':
    unittest.main()
