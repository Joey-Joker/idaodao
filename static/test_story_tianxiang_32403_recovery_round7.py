"""天香32403隔离Store/Session检查点回放；不代表fresh chain或原服成功回调。"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import story_opening as opening
import story_tianxiang
from native_purchase_store import PurchaseStore
from static import test_story_opening as support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tianxiang_32403_recovery_round7_20261126'
MODE = os.environ.get('TIANXIANG_32403_IMPL', 'candidate')


class Tianxiang32403SourceTests(unittest.TestCase):
    def test_raw_parent_order_children_and_event_binding(self):
        import re
        from static.audit_story_career_modern_bridge import CHILD, FORWARD, HEADER, attrs
        audit = json.loads((ROOT/'static/story_tianxiang_route_source_audit.json').read_text('utf8'))
        parents = audit['source_parent_order']
        self.assertEqual(parents[:6], [10, 16, 32401, 32402, 32403, 32405])
        children = 0
        with Path(audit['source']['table']).open('rb') as stream:
            for i, parent in enumerate(parents):
                source = audit['source']['quests'][str(parent)]
                stream.seek(source['offset'])
                raw = stream.read(source['end_offset']-source['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'], parent)
                if i:
                    forward = [int(v[1]) for m in FORWARD.finditer(raw)
                               for v in re.finditer(rb'\bv=["\']([0-9]+)["\']', m[2])]
                    self.assertIn(parents[i-1], forward, parent)
                if parent not in (10, 5414):
                    ids = [int(re.search(rb'\bnID=["\']([0-9]+)["\']', m[0])[1])
                           for m in CHILD.finditer(raw)]
                    self.assertEqual(list(opening.STAGES.get(parent, ())), ids, parent)
                    children += len(ids)
                if parent == 32403:
                    self.assertEqual(attrs(HEADER.match(raw)[0])['dwGroupID'], '1121')
                    self.assertIn(b'enumGoal="QRT_COMPLETE_EVENT" dwGoalParam1="18020"', raw)
        self.assertEqual(children, 33)
        binding = ROOT/'static/dungeons/event_chain/EventConfigTable_3942475.xml'
        raw = binding.read_bytes()
        row = re.search(rb'<m_Items EventID="18020".*?</m_Items>', raw, re.S)[0]
        self.assertIn(b'MapID="13900" PlayID="29"', row)
        with Path(audit['source']['table']).open('rb') as stream:
            stream.seek(3942475)
            self.assertIn(row, stream.read(len(raw)+32))


class Tianxiang32403RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        if MODE == 'candidate':
            path = OUT/'candidate/story_tianxiang.py'
            spec = importlib.util.spec_from_file_location('tianxiang_32403_candidate', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.enterContext(patch.object(story_tianxiang, 'TianxiangValley', module.TianxiangValley))
        elif MODE != 'production':
            raise ValueError('TIANXIANG_32403_IMPL must be candidate or production')
        self.flow = support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        # 复用楔子末尾合法checkpoint；实际提交10/16/32401/32402。
        self.flow.return_from_jiuhua(7)
        self.flow.talk(32401, 0, 2374)
        self.flow.submit(32401)
        with self.flow.area_sample(61540, 132833):
            self.flow.session.calendar.force_quick.story.poll()
        self.flow.submit(32402)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 32403)
        self.clock = Clock()
        self.clock.now = 100.
        self.bind()
        self.assets = copy.deepcopy(self.flow.store.state)

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.terrain = Terrain()
        self.d.clock = self.world.clock = self.flow.session.travel.clock = self.clock
        self.d.terrain = self.world.terrain = self.terrain

    def checkpoint(self, step):
        # 显式种入旧版合法事件计数，未实玩两场战斗；不发事件成功请求。
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening['bits'] = step
        self.flow.store._commit(state)

    def enter(self, step=0):
        self.checkpoint(step)
        # 真正入口使用原AreaCfg 300691 / AreaID 80162 / 第0层。
        from identity_fishing_waters import catalog
        region, = catalog().regions(10002, 80162)
        with self.flow.area_sample(region['x'], region['y']):
            packets = self.flow.session.calendar.force_quick.story.poll()
        self.assertIn(0x3fd, map(op, packets))
        self.flow.send(0xd47, struct.pack('>III', 13900, 0, 0))
        self.assertEqual(self.d.school_event.step, step)
        return self.d.school_event

    def visible(self, position):
        self.terrain.pos = position
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def center(self, step):
        return {0: (61700, 126420, 2600, 0), 3: (62064, 126019, 2600, 0),
                4: (69546, 117588, 2500, 0), 5: (86691, 115780, 2500, 0)}[step]

    def begin(self):
        event = self.d.school_event
        step = event.step
        packets = []
        for _ in range(100):
            self.visible(self.center(step))
            packets += self.d.poll_replies()
            self.assertEqual(event.step, step)
            if event.next_line:
                return packets
            self.clock.now += 30
        self.fail(f'原对白未开始：step={step}')

    def drain(self):
        event = self.d.school_event
        packets = []
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            packets += self.d.poll_replies()
        return packets

    def disk(self):
        store = self.flow.store
        return PurchaseStore(store.path, store.actor, store.policies).state

    def cold(self):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session, self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.flow.send(0xd47, struct.pack('>III', scene['map_id'], 0, 0))
        self.assertEqual(scene['map_id'], 10002)
        self.assertIsNone(self.flow.store.state.travel['instance'])

    def unchanged_assets(self):
        for name in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.flow.store.state, name), getattr(self.assets, name), name)
        self.assertEqual(self.flow.store.state.story_opening['receipt'], self.assets.story_opening['receipt'])

    def test_opening_dialogue_save_failure_retries_without_cue_replay(self):
        event = self.enter()
        self.begin()
        self.drain()
        self.clock.now = event.next_line
        live, before, raw = self.flow.store.state, copy.deepcopy(self.flow.store.state), self.flow.store.path.read_bytes()
        deadline = event.next_line
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('天香对白落盘失败')) as write:
            with self.assertRaises(OSError):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(self.flow.store.state, live)
        self.assertEqual(self.flow.store.state, before)
        self.assertEqual(self.flow.store.path.read_bytes(), raw)
        self.assertEqual(self.disk(), before)
        after_failure = event.next_line
        packets = self.d.poll_replies()
        observed = dict(before_step=0, retry_step=event.step, deadline_before=deadline,
                        deadline_after_failure=after_failure, cue_replayed=event.cue(856) in packets)
        print('opening_retry', MODE, json.dumps(observed))
        self.assertEqual(event.step, 1, observed)
        self.assertEqual(after_failure, deadline)
        self.assertFalse(observed['cue_replayed'])
        self.assertEqual(event.walkers, {})
        self.assertEqual(self.disk().story_opening, self.flow.store.state.story_opening)
        self.unchanged_assets()
        self.flow.submit(32403, -1)

    def test_all_legal_old_counters_cold_read_without_migration(self):
        for step in range(7):
            with self.subTest(step=step):
                self.checkpoint(step)
                before = copy.deepcopy(self.flow.store.state.story_opening)
                raw = self.flow.store.path.read_bytes()
                self.assertEqual(self.disk().story_opening, before)
                self.assertEqual(self.flow.store.path.read_bytes(), raw)
                self.cold()
                self.assertEqual(self.flow.store.state.story_opening, before)
                self.unchanged_assets()

    def test_each_follow_dialogue_save_failure_keeps_arrived_walkers_and_retries_once(self):
        for step in (3, 4, 5):
            with self.subTest(step=step):
                event = self.enter(step)
                self.begin()
                self.drain()
                deadline = event.next_line
                walkers = dict(event.walkers)
                self.assertTrue(walkers)
                self.assertTrue(all(w.arrived for w in walkers.values()))
                if step == 5:
                    self.clock.now = deadline - .001
                    self.assertEqual(self.d.poll_replies(), [])
                    self.assertEqual(event.step, 5)
                    self.assertEqual(self.d.context['phase'], 'active')
                self.clock.now = deadline
                live = self.flow.store.state
                before, raw = copy.deepcopy(live), self.flow.store.path.read_bytes()
                for attempt in range(2):
                    with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('天香跟随对白落盘失败')) as write:
                        with self.assertRaises(OSError):
                            self.d.poll_replies()
                    write.assert_called_once()
                    self.assertIs(self.flow.store.state, live)
                    self.assertEqual(self.flow.store.state, before)
                    self.assertEqual(self.flow.store.path.read_bytes(), raw)
                    self.assertEqual(self.disk(), before)
                    self.assertEqual(event.next_line, deadline, attempt)
                    self.assertEqual(event.walkers, walkers, attempt)
                    self.assertFalse(event.lines)
                packets = self.d.poll_replies()
                self.assertEqual(event.step, step+1)
                self.assertFalse(event.next_line)
                self.assertEqual(event.walkers, {})
                self.assertEqual(self.d.context['phase'], 'complete' if step == 5 else 'active')
                self.assertEqual(self.disk().story_opening, self.flow.store.state.story_opening)
                for _, cue, slot in event.speeches[step]:
                    actor = self.world.points[str(slot)]['actor'] if slot else 0
                    self.assertNotIn(event.cue(cue, actor), packets)
                self.unchanged_assets()
                self.cold()

    def test_follow_requires_arrival_layer_radius_and_final_delay_before_parent_reward_once(self):
        event = self.enter(5)
        for _ in range(20):
            self.visible((86691+501, 115780, 2500, 0))
            self.d.poll_replies()
            self.clock.now += 30
        self.assertTrue(all(w.arrived for w in event.walkers.values()))
        self.assertFalse(event.next_line)
        self.visible((86691, 115780, 2500, 1))
        self.d.poll_replies()
        self.assertFalse(event.next_line)
        self.begin()
        self.drain()
        self.assertEqual(event.step, 5)
        self.flow.submit(32403, -1)
        self.clock.now = event.next_line - .001
        self.assertEqual(self.d.poll_replies(), [])
        self.assertEqual(event.step, 5)
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.assertEqual(event.step, 6)
        self.unchanged_assets()
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.flow.send(0xd47, struct.pack('>III', 10002, 0, 0))
        before = copy.deepcopy(self.flow.store.state)
        self.flow.submit(32403)
        after = copy.deepcopy(self.flow.store.state)
        self.assertEqual(after.story_opening['quest'], 32605)
        self.assertEqual(after.wallets['bound_silver'], before.wallets['bound_silver']+50)
        self.assertEqual(len(after.story_opening['receipt']), len(before.story_opening['receipt'])+1)
        self.flow.submit(32403, -1)
        self.assertEqual(self.flow.store.state, after)
        self.cold()
        self.flow.submit(32403, -1)
        self.assertEqual(self.flow.store.state.story_opening, after.story_opening)
        self.assertEqual(self.flow.store.state.wallets, after.wallets)

    def test_cold_relogin_mid_opening_and_after_committed_dialogue(self):
        event = self.enter()
        self.begin()
        self.assertTrue(event.lines)
        self.cold()
        self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
        event = self.enter()
        self.begin()
        self.drain()
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.assertEqual(event.step, 1)
        self.cold()
        event = self.enter(1)
        self.assertEqual((event.step, self.d.index), (1, 0))
        self.assertEqual(event.lines, [])
        self.assertEqual(event.next_line, 0)
        self.unchanged_assets()


if __name__ == '__main__':
    unittest.main()
