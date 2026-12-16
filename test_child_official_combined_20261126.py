"""师妹合击生命周期与原资源离线调度；仅临时存档及 socketpair。"""

import copy
import json
from pathlib import Path
import struct
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'static' / 'companions'))

import child_combined_combat as combined
import test_child_combined_runtime_20261125 as fixture
from native_world_mob_runtime import CORPSE_SECONDS
from static.world_mobs import test_world_mob_runtime as world


class OfficialCombinedResourceTests(unittest.TestCase):
    def test_cold_career_cast_does_not_read_combined_rank_source(self):
        from native_taibai_mechanics import FENGLEI, HUIFENG

        # 清空旧入口缓存，使测试覆盖首次收到普通技能的分流路径。
        combined.entrances.cache_clear()
        read_bytes = Path.read_bytes
        reads = []

        def counted_read(path):
            if path.name == 'companion_combat_sources_20261123.json':
                reads.append(path)
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', counted_read):
            for skill_id in (FENGLEI, HUIFENG, 18101001):
                self.assertIsNone(combined.cast(None, None, None, world.request(skill_id, 1, 0)))
        self.assertEqual(reads, [])

    def test_combined_lookups_read_the_large_skill_table_once(self):
        loaders = (combined.stage_bindings, combined.cooldown_bindings,
                   combined.reach_bindings, combined.offline_schedules)
        for loader in (combined._combat_skill_fields, *loaders):
            loader.cache_clear()
        read_bytes = Path.read_bytes
        reads = []

        def counted_read(path):
            if path.name == 'companion_skill_lookup_20261123.json':
                reads.append(path)
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', counted_read):
            sizes = [len(load()) for load in loaders]
        self.assertEqual(sizes, [3000, 560, 560, 560])
        self.assertEqual(len(reads), 1)

    def test_schedule_covers_only_declared_skills_and_all_cast_group_stages(self):
        plans = combined.offline_schedules()
        self.assertEqual(set(plans), set(combined.entrances()))
        self.assertEqual(len(plans), 560)
        bindings = combined.stage_bindings()
        candidates = set()
        for root, stages in plans.items():
            for stage, choices in enumerate(stages, 1):
                self.assertTrue(choices)
                for spell, duration in choices:
                    self.assertEqual(bindings[spell], (root, stage, len(stages)))
                    self.assertGreaterEqual(duration, 0)
                    candidates.add(spell)
        self.assertEqual(candidates, set(bindings))
        self.assertEqual(len(candidates), 3000)
        self.assertEqual({spell // combined.COMBINED_ID_BLOCK for spell in plans.keys() | candidates},
                         combined.COMBINED_ID_BLOCKS)

    def test_wudu_duration_comes_from_resource_seconds_not_cast_group_param(self):
        choices = combined.offline_schedules()[17141001]
        self.assertEqual([stage[0][0] for stage in choices],
                         list(range(17141101, 17141801, 100)))
        for stage, expected in zip(choices, (2, 3, 2, 5, 2, .6, 1)):
            self.assertAlmostEqual(stage[0][1], expected, places=5)

    def test_tangmen_keeps_both_stage_one_choices_and_prefers_visual_branch(self):
        choices = combined.offline_schedules()[14131001][0]
        self.assertEqual([spell for spell, _ in choices], [14131101, 14131201])
        self.assertEqual(choices[0][1], 0)
        self.assertAlmostEqual(choices[1][1], .8 + .533, places=5)
        self.assertEqual(max(choices, key=lambda row: row[1] > 0)[0], 14131201)


class OfficialCombinedSessionTests(unittest.TestCase):
    setUp = fixture.ChildCombinedRuntimeTests.setUp
    tearDown = fixture.ChildCombinedRuntimeTests.tearDown
    fresh = fixture.ChildCombinedRuntimeTests.fresh
    login = fixture.ChildCombinedRuntimeTests.login
    select = fixture.ChildCombinedRuntimeTests.select
    enter_world = fixture.ChildCombinedRuntimeTests.enter_world
    combat_clock = fixture.ChildCombinedRuntimeTests.combat_clock
    open_combined = fixture.ChildCombinedRuntimeTests.open_combined
    call = fixture.ChildCombinedRuntimeTests.call
    cast = fixture.ChildCombinedRuntimeTests.cast
    snapshot = fixture.ChildCombinedRuntimeTests.snapshot

    def poll_combined(self):
        return combined.poll(self.session.children, self.runtime, self.delivery)

    def assert_visual(self, packets, spell):
        self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.assertEqual(struct.unpack_from('>I', packets[0], 12)[0], spell)
        self.assertEqual(struct.unpack_from('>Q', packets[0], 33)[0], self.target)

    def iter_combined(self):
        packets = list(self.session._iter_replies())
        stages = [packet for packet in packets if world.op(packet) == 0x15f
                  and int.from_bytes(packet[12:16], 'big') in range(17141101, 17141801, 100)]
        return packets, stages

    def combined_totals(self):
        return (self.runtime.entries['888']['hp'], self.runtime.serial,
                self.session.children.combined_combat_ready_at,
                copy.deepcopy(self.store.state.actor_experience),
                copy.deepcopy(self.runtime.state['receipts']),
                copy.deepcopy(self.runtime.state['deaths']))

    def test_stage_expires_at_next_entrance_cooldown_boundary(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        self.clock.now = self.session.children.combined_combat_ready_at
        before = self.snapshot()
        packets = self.cast(17141101)
        self.assertEqual(list(map(world.op, packets)), [0x17d])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)

    def test_external_save_update_cancels_stage_and_cannot_resume(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        saved = self.store.path.read_bytes()
        document = json.loads(saved)
        document['wallets']['silver'] += 1
        self.store.path.write_text(json.dumps(document), encoding='utf-8')
        changed = self.store.path.read_bytes()
        packets = self.cast(17141101)
        self.assertEqual(list(map(world.op, packets)), [0x17d])
        self.assertEqual(self.store.path.read_bytes(), changed)
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.store.path.write_bytes(saved)
        self.assertEqual(list(map(world.op, self.cast(17141101))), [0x17d])

    def test_out_of_order_request_still_cancels_observed_invalid_layer(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        before = self.snapshot()
        position = self.terrain.pos
        self.terrain.pos = (*position[:3], position[3] + 1)
        self.assertEqual(list(map(world.op, self.cast(17141201))), [0x17d])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.terrain.pos = position
        self.assertEqual(list(map(world.op, self.cast(17141101))), [0x17d])
        self.assertEqual(self.snapshot(), before)

    def test_offline_poll_dispatches_complete_chain_once_without_extra_damage_or_save(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        before = self.snapshot()
        expected_at = self.clock.now
        for stage, choices in enumerate(combined.offline_schedules()[17141001], 1):
            spell, duration = choices[0]
            self.clock.now = expected_at
            self.assert_visual(self.poll_combined(), spell)
            self.assertEqual(self.snapshot()[:5], before[:5])
            if stage < 7:
                expected_at += duration
                self.assertAlmostEqual(self.session.children.combined_combat_stage['next_at'], expected_at)
                self.assertEqual(self.poll_combined(), [])
                self.clock.now = expected_at - .0001
                self.assertEqual(self.poll_combined(), [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.poll_combined(), [])
        self.assertEqual(len(next(reversed(self.session.children.combined_combat_requests.values()))), 7)
        self.assertEqual(len(self.session.children.combined_combat_requests), 1)

    def test_late_poll_emits_one_stage_and_rebases_next_deadline(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        self.assert_visual(self.poll_combined(), 17141101)
        self.clock.now += 20
        before = self.snapshot()
        self.assert_visual(self.poll_combined(), 17141201)
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 3)
        self.assertEqual(self.session.children.combined_combat_stage['next_at'], self.clock.now + 3)
        self.assertEqual(self.poll_combined(), [])
        self.assertEqual(self.snapshot()[:5], before[:5])

    def test_manual_and_automatic_stages_share_order_and_duplicate_receipts(self):
        self.open_combined()
        self.sequence += 1
        root_flow = self.sequence
        root = world.request(17141001, root_flow, self.target, actor=self.actor)
        self.assertIn(0x15f, map(world.op, self.session.handle_request(0x172, root)))
        before = self.snapshot()
        self.assertEqual(list(map(world.op, self.cast(17141201))), [0x17d])
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 1)
        self.assert_visual(self.poll_combined(), 17141101)
        duplicate = world.request(17141101, root_flow, self.target, actor=self.actor)
        self.assertEqual(self.session.handle_request(0x172, duplicate), [])
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 2)
        self.assert_visual(self.cast(17141201), 17141201)
        self.assertEqual(self.poll_combined(), [])
        self.clock.now += 3
        self.assert_visual(self.poll_combined(), 17141301)
        self.assertEqual(self.snapshot()[:5], before[:5])

    def test_tangmen_automatic_branch_does_not_dispatch_same_stage_twice(self):
        self.open_combined(career=4)
        self.assertIn(0x15f, map(world.op, self.cast(14131001)))
        before = self.snapshot()
        self.assert_visual(self.poll_combined(), 14131201)
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 2)
        self.assertEqual(list(map(world.op, self.cast(14131101))), [0x17d])
        self.clock.now = self.session.children.combined_combat_stage['next_at']
        self.assert_visual(self.poll_combined(), 14131301)
        self.clock.now = self.session.children.combined_combat_stage['next_at']
        self.assert_visual(self.poll_combined(), 14131401)
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot()[:5], before[:5])

    def test_poll_cancels_invalid_qualification_even_before_due(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        self.assert_visual(self.poll_combined(), 17141101)
        children = self.session.children
        stage = copy.deepcopy(children.combined_combat_stage)
        child = self.store.state.children['children'][0]
        powers = self.store.state.powers[0]
        travel = self.store.state.travel
        mob = self.runtime.state['mobs'][self.target]
        cases = [
            (travel, 'pending', {'map_id': 10002}),
            (self.store.state.powers, 0, (0, powers[1])),
            (child, 'prime', [0] * len(child['prime'])),
            (mob, 'generation', mob['generation'] + 1),
        ]
        for state, key, value in cases:
            with self.subTest(key=key):
                children.combined_combat_stage = copy.deepcopy(stage)
                previous = state[key]
                state[key] = value
                self.assertEqual(self.poll_combined(), [])
                self.assertIsNone(children.combined_combat_stage)
                state[key] = previous
                self.assertEqual(self.poll_combined(), [])
        children.combined_combat_stage = copy.deepcopy(stage)
        self.runtime.scene += '-changed'
        self.assertEqual(self.poll_combined(), [])
        self.assertIsNone(children.combined_combat_stage)

    def test_poll_save_drift_and_expiry_never_produce_stage_packets(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        stage = copy.deepcopy(self.session.children.combined_combat_stage)
        self.clock.now = self.session.children.combined_combat_ready_at
        before = self.snapshot()
        self.assertEqual(self.poll_combined(), [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)
        self.clock.now -= 1
        self.session.children.combined_combat_stage = stage
        saved = self.store.path.read_bytes()
        document = json.loads(saved)
        document['wallets']['silver'] += 1
        self.store.path.write_text(json.dumps(document), encoding='utf-8')
        changed = self.store.path.read_bytes()
        self.assertEqual(self.poll_combined(), [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.store.path.read_bytes(), changed)

    def test_fresh_round_after_expiry_keeps_entrance_replay_protection(self):
        self.open_combined()
        self.sequence += 1
        root = world.request(17141001, self.sequence, self.target, actor=self.actor)
        self.assertIn(0x15f, map(world.op, self.session.handle_request(0x172, root)))
        self.clock.now = self.session.children.combined_combat_ready_at - .0001
        self.assert_visual(self.cast(17141101), 17141101)
        self.clock.now += .0001
        self.assertEqual(self.poll_combined(), [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.session.handle_request(0x172, root), [])
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        self.assert_visual(self.poll_combined(), 17141101)

    def test_unsolicited_and_malformed_requests_do_not_open_schedule(self):
        self.open_combined()
        before = self.snapshot()
        self.assertEqual(self.poll_combined(), [])
        self.assertEqual(list(map(world.op, self.cast(17141101))), [0x17d])
        malformed = world.request(17141001, 500, self.target, actor=self.actor)[:-1]
        self.assertEqual(combined.cast(self.session.children, self.runtime, self.delivery, malformed), [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)

    def test_iter_replies_idle_session_does_not_load_combined_resources(self):
        self.enter_world()
        loaders = (combined.entrances, combined._combat_skill_fields,
                   combined.stage_bindings, combined.cooldown_bindings,
                   combined.reach_bindings, combined.offline_schedules)
        for loader in loaders:
            loader.cache_clear()
        before = [loader.cache_info() for loader in loaders]
        read_bytes = Path.read_bytes
        forbidden = {'companion_combat_sources_20261123.json',
                     'companion_skill_lookup_20261123.json',
                     'child_combined_schedule_20261126.json'}

        def checked_read(path):
            self.assertNotIn(path.name, forbidden)
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', checked_read), \
                patch.object(combined, 'poll', wraps=combined.poll) as combined_poll:
            for ready in (True, False, True):
                self.session.scene_ready = ready
                list(self.session._iter_replies())
            combined_poll.assert_not_called()
        self.assertEqual([loader.cache_info() for loader in loaders], before)
        self.assertIsNone(self.session.children.combined_combat_stage)

    def test_iter_replies_dispatches_full_automatic_chain_without_repeating_entry(self):
        self.open_combined()
        root = self.cast(17141001)
        self.assertEqual(sum(world.op(packet) == 0x4269 for packet in root), 1)
        before = self.combined_totals()
        for spell in range(17141101, 17141801, 100):
            self.clock.now = self.session.children.combined_combat_stage['next_at']
            packets, stages = self.iter_combined()
            self.assert_visual(stages, spell)
            self.assertNotIn(0x4269, map(world.op, packets))
            self.assertNotIn(0x533, map(world.op, packets))
            self.assertEqual(self.combined_totals(), before)
            packets, stages = self.iter_combined()
            self.assertEqual(stages, [])
            self.assertEqual(self.combined_totals(), before)
        self.assertIsNone(self.session.children.combined_combat_stage)

    def test_iter_replies_lethal_entry_awards_and_cooldown_are_not_repeated(self):
        self.open_combined()
        mob = self.runtime.state['mobs'][self.target]
        mob['hp'] = (112, 112)
        self.runtime.entries[mob['point_id']]['hp'] = mob['hp']
        root = self.cast(17141001)
        self.assertEqual(sum(world.op(packet) == 0x533 for packet in root), 1)
        self.assertEqual(sum(world.op(packet) == 0x4269 for packet in root), 1)
        self.assertGreater(self.store.state.actor_experience['current'], 0)
        before = self.combined_totals()
        death_at = self.clock.now
        for now, spell in ((death_at, 17141101), (death_at + CORPSE_SECONDS, 17141201)):
            self.clock.now = now
            packets, stages = self.iter_combined()
            self.assert_visual(stages, spell)
            self.assertNotIn(0x4269, map(world.op, packets))
            self.assertNotIn(0x533, map(world.op, packets))
            self.assertEqual(self.combined_totals(), before)
        self.assertNotIn(self.target, self.runtime.state['mobs'])
        self.assertEqual(self.iter_combined()[1], [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.combined_totals(), before)

    def test_iter_replies_manual_and_automatic_stages_share_progress(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        root_flow = self.session.children.combined_combat_stage['flow']
        self.assert_visual(self.cast(17141101), 17141101)
        before = self.combined_totals()
        self.assertEqual(self.iter_combined()[1], [])
        self.clock.now = self.session.children.combined_combat_stage['next_at']
        self.assert_visual(self.iter_combined()[1], 17141201)
        duplicate = world.request(17141201, root_flow, self.target, actor=self.actor)
        self.assertEqual(self.session.handle_request(0x172, duplicate), [])
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 3)
        self.assert_visual(self.cast(17141301), 17141301)
        self.assertEqual(self.iter_combined()[1], [])
        self.clock.now = self.session.children.combined_combat_stage['next_at']
        self.assert_visual(self.iter_combined()[1], 17141401)
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 5)
        self.assertEqual(self.combined_totals(), before)

    def test_iter_replies_scene_not_ready_clears_chain_before_pending_return(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        before = self.combined_totals()
        self.session.scene_ready = False
        waiting = SimpleNamespace(poll=lambda: [], pending=True)
        with patch.object(self.session, 'experience', waiting):
            packets, stages = self.iter_combined()
        self.assertEqual(stages, [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.combined_totals(), before)
        self.session.scene_ready = True
        self.assertEqual(self.iter_combined()[1], [])

    def test_iter_replies_changed_scene_clears_old_chain_without_cast(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        self.session.npcs.scene += '-new-scene'
        packets, stages = self.iter_combined()
        self.assertEqual(stages, [])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertNotIn(0x4269, map(world.op, packets))


if __name__ == '__main__':
    unittest.main(verbosity=2)
