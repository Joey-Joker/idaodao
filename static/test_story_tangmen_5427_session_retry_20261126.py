"""5427 bits=0入口的真实Store/Session同会话恢复；由父级顺序运行。"""
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_5427_session_retry_20261126'
CHECKPOINTS = (0, 5, 16, 25, 40, 42, 43)


class Tangmen5427SessionRetryTests(unittest.TestCase):
    def setUp(self):
        # 延迟导入，静态审查不载入角色资源或构造Session。
        import native_purchase_store
        import story_opening
        from static import test_story_opening
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain

        self.purchase = native_purchase_store
        self.main = story_opening
        self.op = op
        self.clock = Clock()
        self.npc_terrain, self.combat_terrain = Terrain(), Terrain()
        self.run_dir = Path(os.environ.get('STORY_5427_SESSION_RUN_DIR',
            str(OUT/'runs'/f'direct-{time.time_ns()}'))).resolve()
        self.assertTrue(self.run_dir.is_relative_to((OUT/'runs').resolve()))
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.observed = []
        self.flow = test_story_opening.OpeningTests()
        self.addCleanup(self.flow.doCleanups)
        with patch.object(tempfile, 'tempdir', str(self.run_dir)):
            self.flow.setUp()
        self.fixture_root = self.flow.fixture.root
        self.assertTrue(self.fixture_root.is_relative_to(self.run_dir))
        self.addCleanup(self.record)
        self.flow.use_expanded_dungeon_rules()
        self.addCleanup(lambda: self.flow.session.close())

    def record(self):
        report = dict(test=self.id(), observations=self.observed,
            fixture_root=str(self.fixture_root),
            boundary='唐门5427 bits=0/route=4及前章receipt为唯一入口夹具；'
                     '后续无bits/HP/等级/伤害注入。此报告不证明fresh全链或原服成功回调。')
        with (self.run_dir/'observations.json').open('x', encoding='utf8', newline='\n') as stream:
            stream.write(json.dumps(report, ensure_ascii=False, indent=2)+'\n')

    def load(self, map_id):
        return self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))

    def sample_position(self, x, y, layer):
        self.npc_terrain.pos = self.combat_terrain.pos = (x, y, 1000, layer)
        self.clock.now = max(self.clock.now, self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.npc_terrain.complete()
            self.world.poll_replies()
        sample = self.world._refresh_native_position()
        self.assertEqual(sample, dict(physical_position=(x, y, 1000),
            position=(x, y, 500, layer), z_factor=2))
        self.assertEqual(self.world.position, sample['position'])
        self.assertEqual(self.world.physical_position, sample['physical_position'])

    def start_at_zero(self):
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_talk_response

        self.flow.start(4)
        self.session = self.flow.session
        self.store = self.flow.store
        self.assertIsInstance(self.store, self.purchase.PurchaseStore)
        self.assertIs(self.store, self.session.active[2].store)
        self.d = self.session.dungeon
        self.world = self.session.npcs
        self.d.clock = self.world.clock = self.clock
        self.d.terrain, self.world.terrain = self.combat_terrain, self.npc_terrain
        self.d.rng = random.Random(0)
        skills = self.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.session.travel.clock = self.clock
        route = self.main.story_path(5427, 4)
        self.assertEqual(route[route.index(5428):route.index(5427)+1],
            (5428, 5605, 5606, 5623, 5624, 5625, 5422, 5626, 5627, 5426, 5427))
        state = copy.deepcopy(self.store.state)
        receipts = [f"{'a'*32}.{prior:064x}"
            for prior in route[:route.index(5427)] if prior in self.main.PAID]
        state.story_opening.update(quest=5427, bits=0, route=4, receipt=receipts)
        self.store._commit(state)
        self.entry_receipts = copy.deepcopy(self.store.state.story_opening['receipt'])
        self.observed.append(dict(kind='entry_fixture', quest=5427, bits=0, route=4,
            prior_receipt_count=len(receipts), prior_receipts_are_fixture=True, fresh_chain=False))
        self.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        self.load(10010)
        guide = self.main.SHARED_STAGES['5427']['guide']
        self.assertEqual((guide['instance'], guide['target']), (91, 10104020))
        self.sample_position(guide['x'], guide['y'], guide['layer'])
        actor = self.world.points[str(guide['instance'])]['actor']
        self.assertIn(actor, self.world.visible)
        self.assertIsNotNone(self.world.interaction_point(actor))
        self.assertIn(build_npc_talk_response(actor, [1010402000], npc_type=1),
            self.flow.send(0xcdc, struct.pack('>Q', actor)))
        packets = self.flow.send(0x151a, struct.pack('>QiI', actor, 1010402000, 0))
        self.assertIn(0x3fd, map(self.op, packets))
        self.assertEqual(self.store.state.travel['pending']['target']['map_id'], 10704)
        self.load(10704)
        self.event = self.d.hangzhou_battle
        self.assertEqual((self.event.spec.quest, self.event.spec.event, self.event.step), (5427, 14002, 0))
        self.assertEqual(self.d.context['phase'], 'active')
        self.assertEqual(self.d.context['dead'], [])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertEqual(tuple(sorted(self.event.speeches)), CHECKPOINTS)
        self.assertEqual(len(self.d.rows), 37)
        self.assertIs(self.d.terrain, self.combat_terrain)
        self.assertIs(self.world.terrain, self.npc_terrain)
        self.assertTrue(self.store.path.resolve().is_relative_to(self.fixture_root.resolve()))
        self.observed.append(dict(kind='original_entry_requests', talk=0xcdc, function=1010402000,
            scene=10704, event=14002, bits=0, dead=0, source_sampling='Terrain.player_sample -> WorldNpcs'))

    def dialogue_failure_and_retry(self):
        event, store = self.event, self.store
        step = event.step
        self.assertIn(step, CHECKPOINTS)
        packets = self.d.poll_replies()
        self.assertGreater(event.next_line, 0)
        while event.lines:
            self.clock.now = event.next_line
            packets += self.d.poll_replies()
        self.clock.now = event.next_line
        expected = [event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0)
                    for _, cue, slot in event.speeches[step]]
        self.assertEqual([packet for packet in packets if packet in expected], expected)
        before = copy.deepcopy(store.state)
        live, raw, digest = store.state, store.path.read_bytes(), store.persisted_sha256
        cache = copy.deepcopy((event.next_line, event.last_panel, event.lines))
        talking, scene, instance = self.world.talking, self.world.scene, self.d.instance
        marker = f'5427-step-{step}-real-store-replace-failed'
        proposals = []
        replace = self.purchase._replace_purchase_bytes

        def fail_replace(path, data):
            self.assertEqual(Path(path), store.path)
            proposed = json.loads(data)
            self.assertEqual(proposed['story_opening']['bits'], step+1)
            self.assertEqual(proposed['story_opening']['receipt'], self.entry_receipts)
            self.assertEqual(proposed['travel']['instance']['phase'], 'complete' if step==43 else 'active')
            self.assertEqual(store.path.read_bytes(), raw)
            self.assertIs(store.state, live)
            proposals.append(dict(proposed_bits=step+1, sha256=hashlib.sha256(data).hexdigest()))
            raise OSError(marker)

        with patch.object(self.purchase, '_replace_purchase_bytes', side_effect=fail_replace) as write:
            with self.assertRaisesRegex(OSError, marker):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(store.persisted_sha256, digest)
        retained = copy.deepcopy((event.next_line, event.last_panel, event.lines))
        self.assertEqual(self.world.talking, talking)
        with patch.object(self.purchase, '_replace_purchase_bytes', wraps=replace) as retry_write:
            retry = self.d.poll_replies()
        retry_write.assert_called_once()
        persisted = json.loads(store.path.read_bytes())
        observation = dict(kind='same_session_dialogue_retry', before=step, after=event.step,
            proposals=proposals, cache_before=cache, cache_after_failure=retained,
            failure_kept_live_and_disk=True, persisted_bits=persisted['story_opening']['bits'],
            phase=persisted['travel']['instance']['phase'], retry_packets=len(retry),
            same_session=self.flow.session is self.session, same_controller=self.d.hangzhou_battle is event,
            first_cue_replayed=expected[0] in retry)
        self.observed.append(observation)
        self.assertEqual(retained, cache, observation)
        self.assertEqual(retry, [], observation)
        self.assertEqual((event.step, persisted['story_opening']['bits']), (step+1, step+1))
        self.assertEqual(event.next_line, 0)
        self.assertEqual(event.last_panel, event.speeches[step][-1][1])
        self.assertEqual(event.lines, [])
        self.assertIsNone(self.world.talking)
        self.assertIs(self.flow.session, self.session)
        self.assertIs(self.flow.store, store)
        self.assertIs(self.d.hangzhou_battle, event)
        self.assertEqual((self.world.scene, self.d.instance), (scene, instance))
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(self.d.context['dead'], before.travel['instance']['dead'])
        self.assertEqual(store.state.story_opening['receipt'], self.entry_receipts)
        for key in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(store.state, key), getattr(before, key))
        self.assertEqual(store.persisted_sha256, hashlib.sha256(store.path.read_bytes()).hexdigest())

    def enter_dialogue_area(self, slot):
        step = self.event.step
        x, y, layer, radius = self.event.stage['areas'][str(slot)]
        before = self.store.path.read_bytes()
        for px, py, p_layer in ((x+radius+1, y, layer), (x, y, layer+1)):
            self.sample_position(px, py, p_layer)
            packets = self.d.poll_replies()
            self.assertNotIn(0x3fd, map(self.op, packets))
            self.assertEqual((self.event.step, self.event.next_line, self.event.lines), (step, 0, []))
            self.assertEqual(self.store.path.read_bytes(), before)
        self.sample_position(x, y, layer)
        if step==43:
            self.assertTrue(all(self.world.points[str(actor_slot)]['actor'] in self.world.visible
                for _, _, actor_slot in self.event.speeches[step] if actor_slot))
        self.observed.append(dict(kind='original_area_gate', step=step, area=slot,
            outside_and_wrong_layer_blocked=True, physical_sample=(x, y, 1000, layer)))

    def test_bits0_original_route_same_session_store_failure_retry_all_seven_dialogues(self):
        self.start_at_zero()
        for index, row in enumerate(self.d.rows):
            if self.event.step in CHECKPOINTS:
                if self.event.step==40:
                    self.enter_dialogue_area(300074)
                self.dialogue_failure_and_retry()
            self.assertEqual(self.event.step, self.event.combat_steps[index])
            position = row['position']
            self.sample_position(position['x']-40, position['y'], position['layer'])
            self.flow.defeat_hangzhou_opponent(self.event, index)
            self.assertEqual(len(self.d.context['dead']), index+1)
        self.assertEqual(self.event.step, 42)
        self.dialogue_failure_and_retry()
        self.enter_dialogue_area(300075)
        self.dialogue_failure_and_retry()
        self.assertEqual(self.event.step, 44)
        self.assertEqual(self.d.context['phase'], 'complete')
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertEqual([row['before'] for row in self.observed if row['kind']=='same_session_dialogue_retry'],
            list(CHECKPOINTS))
        self.assertEqual(self.store.state.story_opening['quest'], 5427)
        self.assertEqual(self.store.state.story_opening['receipt'], self.entry_receipts)
        self.observed.append(dict(kind='local_test_endpoint', bits=44, defeated_original_enemies=37,
            same_session=True, exit_not_polled=True, reward_not_submitted=True,
            original_server_success_callback='NOT_ESTABLISHED'))


if __name__ == '__main__':
    unittest.main()
