"""Native 羽林宫 session flow against the temporary real Coordinator fixture."""
from pathlib import Path
from collections import Counter
import copy
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / 'static'))
sys.path.insert(0, str(CORE / 'static' / 'dungeons'))

import test_all_dungeon_session_integration as all65_fixture
import yulingong_protocol as wire
from build_scene_probe import decode_scene
from intro_protocol import build_generic_event
from native_dungeon_runtime import actor_id
from native_yulingong import (battle_rows, prepare_death, random_reward_items, rows_for_wave,
                              wood_reward_open, wood_reward_row)
from dungeon_journal import reward_key
from native_travel import Travel
from npc_protocol import build_npc_leave
from career_session import create_career_handlers
from native_dungeon_portal import Portal
from npc_terrain import TerrainBridge
from test_dungeon_runtime import Clock, request as cast_request
from yulingong_catalog import wood_event


class YulingongSessionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = all65_fixture.AllDungeonSessionIntegrationTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.c = self.fixture.c
        self.terrain = self.fixture.terrain
        self.role = self.fixture.role
        self.actor = self.role['actor_id']
        self.tick = 10000
        self.clock = Clock()
        self.clock.now = self.c.active[0].entry_skills.clock()
        self.wall_clock = Clock()
        self.wall_clock.now = int(self.c.active[2].store.wall_clock())
        self.bind_clocks(self.c, self.terrain)

    def bind_clocks(self, coordinator, terrain):
        coordinator.active[0].entry_skills.clock = self.clock
        coordinator.active[2].store.wall_clock = self.wall_clock
        coordinator.travel.clock = self.clock
        coordinator.instances.wall_clock = self.wall_clock
        coordinator.yulingong.wall_clock = self.wall_clock
        coordinator.dungeon.clock = coordinator.yulingong_dungeon.clock = self.clock
        terrain.clock = self.clock

    def req(self, mid, body):
        self.tick += 1
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, self.tick, self.actor, mid) + body

    def load(self, coordinator, map_id):
        return coordinator.handle_request(0xd47, self.req(0xd47, struct.pack('>III', map_id, 0, 0)))

    def sample(self, coordinator, x, y, map_id):
        self.assertTrue(self.terrain.receive(dict(
            kind='npc_player_sample', scene=coordinator.npcs.scene, actor=str(self.actor),
            map_id=map_id, position=[x, y, 500, 0], physical_position=[x, y, 1000], z_factor=2)))

    def enter(self, coordinator, level=1, camp=1, node=1):
        if not coordinator.scene_ready:
            self.load(coordinator, coordinator.travel.location['map_id'])
        packets = coordinator.handle_request(
            wire.CHALLENGE, self.req(wire.CHALLENGE, struct.pack(
                '>4iB', level, camp - 1, node - 1, 0, 0)))
        self.assertIn(wire.CHALLENGE_REPLY, [all65_fixture.f.op(packet) for packet in packets])
        scene = decode_scene(next(packet for packet in packets if all65_fixture.f.op(packet) == 0x3fd))
        context = coordinator.active[2].store.state.travel['instance']
        self.assertEqual((scene['map_id'], scene['instance']), (context['map_id'], context['id']))
        loaded_packets = self.load(coordinator, context['map_id'])
        self.assertEqual(coordinator.active[2].store.state.travel['instance']['phase'], 'active')
        self.assertIsNone(coordinator.active[2].store.state.travel['pending'])
        return context, loaded_packets

    def spawn_rows(self, coordinator, row, map_id):
        runtime = coordinator._dungeon_runtime()
        runtime.poll_replies()
        self.sample(coordinator, row['position']['x'] + 2000, row['position']['y'], map_id)
        packets = runtime.poll_replies()
        packets.extend(runtime.poll_replies())
        self.assertTrue(runtime.dungeon_units)
        return runtime, packets

    def relog(self, old):
        old.close()
        terrain = TerrainBridge()
        terrain.clock = self.clock
        def send(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                self.assertTrue(terrain.receive(dict(
                    kind='npc_height_result', request_id=query['request_id'], scene=query['scene'],
                    actor=query['actor'], map_id=query['map_id'],
                    points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                            for point in query['points']])))
        terrain.bind(send)
        factory = lambda *args, **kwargs: Portal(*args, **dict(kwargs, start_http=False))
        def travel_factory(mall, *args, **kwargs):
            mall.store.wall_clock = self.wall_clock
            return Travel(mall, *args, **dict(kwargs, clock=self.clock))
        with patch('native_dungeon_portal.Portal', side_effect=factory), \
                patch('native_travel.Travel', side_effect=travel_factory):
            resumed = create_career_handlers(
                all65_fixture.f.CANDIDATE,
                lambda *args, **kwargs: self.fixture.events.append((args, kwargs)),
                terrain=terrain)[0]
            self.fixture.f.login(resumed)
            selected = self.fixture.f.select(resumed, self.role)
        self.terrain = terrain
        self.bind_clocks(resumed, terrain)
        self.addCleanup(resumed.close)
        scene = decode_scene(next(packet for packet in selected if all65_fixture.f.op(packet) == 0x3fd))
        return resumed, scene

    def complete_wood(self):
        context, _ = self.enter(self.c, level=1, camp=5, node=1)
        draft = copy.deepcopy(self.c.active[2].store.state)
        saved = draft.travel['instance']
        saved['yulingong']['wood']['phase'] = 'boss'
        saved['yulingong']['wave'] = 1
        rows = battle_rows(saved)
        boss = next(row for row in rows if row['template_id'] == 2692003)
        prepare_death(draft, rows, actor_id(saved['id'], boss['boss_id']),
                      now=int(self.wall_clock()))
        self.c.active[2].store._commit(draft)
        return self.c.active[2].store.state.travel['instance']

    def test_native_challenge_load_spawn_skill_damage_and_quit(self):
        origin = copy.deepcopy(self.c.travel.location)
        from native_career_motion_bridge import _get as motion_bridge
        from native_career_wudu_tracking import ATTR, _token
        from native_entry_world import snapshot
        from native_world_mob_runtime import WorldMobRuntime
        from native_wudu_dungeon import WuduDungeonTracking
        entry = self.c.active[0].entry_skills
        world = self.c.world_mobs = WorldMobRuntime(self.c, self.terrain, entry.emit)
        self.load(self.c, origin['map_id'])
        self.assertTrue(self.c.expanded)
        self.assertEqual(self.c.dungeon.content_provider.__module__, 'native_all_dungeon_content')
        self.sample(self.c, origin['x'], origin['y'], origin['map_id'])
        self.assertTrue(world.active())
        world_context = snapshot(world, dict(spell=0, flow=0, observe_only=True))
        entry.scope = world_context['scope']
        entry.state = entry.fresh_state(entry.scope)
        tracking = WuduDungeonTracking(world)
        tracking.scene = _token(world_context)
        setattr(world, ATTR, tracking)
        previous_motion = motion_bridge(world, entry)

        context, _ = self.enter(self.c)
        self.assertIsNone(entry._career_motion_bridge)
        runtime = self.c._dungeon_runtime()
        self.assertIs(runtime, self.c.yulingong_dungeon)
        self.assertIs(runtime, self.c.dungeon)
        row = rows_for_wave(runtime.rows, context)[0]
        runtime, _ = self.spawn_rows(self.c, row, context['map_id'])
        actor = actor_id(context['id'], row['boss_id'])
        unit = runtime.dungeon_units[actor]
        before = unit['hp'][0]
        self.sample(self.c, unit['physical'][0] - 100, unit['physical'][1], context['map_id'])
        raw = cast_request(17100001, 91, actor, actor=self.actor)
        damage_request_packets = self.c.handle_request(0x172, raw)
        packets = self.c.poll_replies()
        result = self.c.active[0].entry_skills.last_result
        self.assertTrue(result['accepted'])
        self.assertEqual(result['spell'], 17100001)
        saved_hp = self.c.active[2].store.state.travel['instance']['hp'][str(actor)][0]
        self.assertLess(saved_hp, before, (before, saved_hp,
                                            [all65_fixture.f.op(packet) for packet in damage_request_packets],
                                            [all65_fixture.f.op(packet) for packet in packets],
                                            runtime.casts))
        self.assertIs(entry._career_motion_bridge.owner, runtime)
        self.assertIsNot(entry._career_motion_bridge, previous_motion)

        quit_packets = self.c.handle_request(wire.QUIT, self.req(wire.QUIT, struct.pack('>i', 0)))
        self.assertIn(wire.QUIT_REPLY, [all65_fixture.f.op(packet) for packet in quit_packets])
        return_scene = decode_scene(next(packet for packet in quit_packets if all65_fixture.f.op(packet) == 0x3fd))
        self.assertEqual((return_scene['map_id'], return_scene['instance']), (origin['map_id'], 0))
        self.load(self.c, origin['map_id'])
        self.assertIsNone(self.c.active[2].store.state.travel['instance'])
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])

    def test_gentu_full_wave_spawns_fights_and_resumes_after_513_deaths(self):
        context, _ = self.enter(self.c, level=1, camp=2, node=1)
        self.assertEqual(context['plane_id'], 44001)
        runtime = self.c._dungeon_runtime()
        rows = rows_for_wave(runtime.rows, context)
        self.assertEqual(len(rows), 576)
        point = rows[0]['position']
        self.sample(self.c, point['x'] - 100, point['y'], context['map_id'])
        for _ in range(2 * ((len(rows) + 63) // 64)):
            runtime.poll_replies()
        actors = [actor_id(context['id'], row['boss_id']) for row in rows]
        self.assertEqual(set(runtime.dungeon_units), set(actors))
        self.assertEqual(len(runtime.context['hp']), 576)

        target = runtime.dungeon_units[actors[0]]
        before = target['hp'][0]
        self.c.handle_request(0x172, cast_request(17100001, 91, actors[0], actor=self.actor))
        self.c.poll_replies()
        self.assertTrue(self.c.active[0].entry_skills.last_result['accepted'])
        self.assertLess(runtime.context['hp'][str(actors[0])][0], before)

        draft = copy.deepcopy(runtime.store.state)
        saved = draft.travel['instance']
        for actor in actors[:513]:
            if actor in saved['dead']:
                continue
            saved['hp'][str(actor)][0] = 0
            prepare_death(draft, runtime.rows, actor, now=int(self.wall_clock()))
        runtime.store._commit(draft)
        resumed, _ = self.relog(self.c)
        self.load(resumed, context['map_id'])
        self.sample(resumed, point['x'], point['y'], context['map_id'])
        continued = resumed._dungeon_runtime()
        continued.poll_replies()
        continued.poll_replies()
        self.assertEqual(set(continued.context['dead']), set(actors[:513]))
        self.assertEqual(len(continued.context['hp']), 576)
        self.assertEqual(set(continued.dungeon_units), set(actors[513:]))

    def test_relogin_restores_active_instance_hp_and_dead_units(self):
        context, _ = self.enter(self.c)
        current = self.c.active[2].store.state.travel['instance']
        rows = rows_for_wave(battle_rows(current), current)
        self.assertGreaterEqual(len(rows), 2)
        dead_actor = actor_id(current['id'], rows[0]['boss_id'])
        damaged_actor = actor_id(current['id'], rows[1]['boss_id'])
        remaining_hp = max(1, rows[1]['max_hp'] // 2)
        draft = copy.deepcopy(self.c.active[2].store.state)
        draft_context = draft.travel['instance']
        draft_context['dead'].append(dead_actor)
        draft_context['hp'][str(damaged_actor)] = [remaining_hp, rows[1]['max_hp']]
        self.c.active[2].store._commit(draft)

        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['map_id'], context['id']))
        restored = resumed.active[2].store.state.travel['instance']
        self.assertEqual(restored['dead'], [dead_actor])
        self.assertEqual(restored['hp'][str(damaged_actor)], [remaining_hp, rows[1]['max_hp']])
        load_packets = self.load(resumed, context['map_id'])
        self.assertIs(resumed._dungeon_runtime(), resumed.yulingong_dungeon)
        runtime = resumed._dungeon_runtime()
        self.sample(resumed, rows[1]['position']['x'] + 2000, rows[1]['position']['y'], context['map_id'])
        runtime.poll_replies()
        spawn_packets = runtime.poll_replies()
        spawn_packets.extend(runtime.poll_replies())
        self.assertNotIn(dead_actor, runtime.dungeon_units)
        self.assertIn(damaged_actor, runtime.dungeon_units)
        self.assertEqual(runtime.dungeon_units[damaged_actor]['hp'][0], remaining_hp)
        self.assertEqual(runtime.context['dead'], [dead_actor])
        self.assertTrue(load_packets)

    def test_relogin_restores_wood_boss_phase(self):
        context, _ = self.enter(self.c, level=1, camp=5, node=1)
        self.assertEqual(context['map_id'], 41001)
        draft = copy.deepcopy(self.c.active[2].store.state)
        saved = draft.travel['instance']
        saved['yulingong']['wood']['phase'] = 'boss'
        saved['yulingong']['wave'] = 1
        self.c.active[2].store._commit(draft)

        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (41001, context['id']))
        packets = self.load(resumed, 41001)
        runtime = resumed.yulingong_dungeon
        event = wood_event(41001)
        boss_start = build_generic_event(0, event['logic_id'], event['callbacks']['boss_start'])
        self.assertIn(boss_start, packets)
        self.assertEqual(runtime.yulingong_phase_notice, 'boss')
        self.assertEqual(runtime.context['yulingong']['wood']['phase'], 'boss')
        self.assertEqual(runtime.context['yulingong']['wave'], 1)
        boss = next(row for row in rows_for_wave(runtime.rows, runtime.context)
                    if row['template_id'] == 2692003)
        runtime, _ = self.spawn_rows(resumed, boss, 41001)
        self.assertIn(actor_id(context['id'], boss['boss_id']), runtime.dungeon_units)

    def test_completed_wood_reward_window_resumes_then_expires(self):
        completed = self.complete_wood()
        context = completed
        deadline = completed['yulingong']['wood']['reward_until']
        self.assertEqual(completed['phase'], 'complete')
        self.assertTrue(wood_reward_open(completed, self.c.active[2].store.wall_clock()))
        self.assertEqual(deadline, int(self.wall_clock()) + 600)
        self.wall_clock.advance(30)
        self.clock.advance(30)

        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (41001, context['id']))
        packets = self.load(resumed, 41001)
        runtime = resumed.yulingong_dungeon
        event = wood_event(41001)
        reward_panel = build_generic_event(0, event['logic_id'], event['callbacks']['reward_panel'])
        self.assertIn(reward_panel, packets)
        self.assertEqual(runtime.yulingong_phase_notice, 'complete')
        self.assertEqual(runtime.yulingong_event_status[0], deadline - int(resumed.active[2].store.wall_clock()))
        reward = wood_reward_row(runtime.context)
        reward_actor = actor_id(context['id'], reward['boss_id'])
        runtime.poll_replies()
        self.sample(resumed, reward['position']['x'] + 2000, reward['position']['y'], 41001)
        runtime.poll_replies()
        spawn_packets = runtime.poll_replies()
        self.assertTrue(spawn_packets)
        self.assertIn(reward_actor, runtime.dungeon_units)
        self.assertEqual(runtime.dungeon_units[reward_actor]['row']['template_id'], reward['template_id'])

        self.wall_clock.now = deadline - 1
        packets = resumed.poll_replies()
        self.assertEqual(runtime.yulingong_event_status[0], 1)
        self.assertIn(reward_actor, runtime.dungeon_units)
        self.assertNotIn(build_npc_leave(reward_actor), packets)
        self.wall_clock.advance(1)
        packets = resumed.poll_replies()
        self.assertIn(build_npc_leave(reward_actor), packets)
        self.assertIn(build_generic_event(0, event['logic_id'], event['callbacks']['leave']), packets)
        self.assertNotIn(reward_actor, runtime.dungeon_units)
        self.assertEqual(runtime.yulingong_phase_notice, 'closed')
        self.assertEqual(runtime.context['yulingong']['wood']['reward_until'], deadline)
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in resumed.poll_replies()])
        expired, returned_scene = self.relog(resumed)
        self.assertEqual(returned_scene['map_id'], completed['origin']['map_id'])
        self.assertEqual(returned_scene['instance'], 0)
        self.assertIsNone(expired.active[2].store.state.travel['instance'])


    def test_legacy_last_skill_kill_settles_once_and_persists_after_exit(self):
        origin = copy.deepcopy(self.c.travel.location)
        entry_wallets = copy.deepcopy(self.c.active[2].store.state.wallets)
        context, _ = self.enter(self.c)
        runtime = self.c._dungeon_runtime()
        self.assertEqual(runtime.store.state.wallets.get('native_money_27', 0),
                         entry_wallets.get('native_money_27', 0) + 200)
        rows = battle_rows(context)
        row = rows[0]
        target = actor_id(context['id'], row['boss_id'])
        before = copy.deepcopy(runtime.store.state)
        draft = copy.deepcopy(before)
        del draft.travel['instance']['yulingong']['fire']
        draft.travel['instance']['dead'] = [actor_id(context['id'], other['boss_id'])
                                             for other in rows[1:]]
        draft.travel['instance']['hp'][str(target)] = [1, row['max_hp']]
        runtime.store._commit(draft)
        runtime, _ = self.spawn_rows(self.c, row, context['map_id'])
        unit = runtime.dungeon_units[target]
        self.sample(self.c, unit['physical'][0] - 100, unit['physical'][1], context['map_id'])
        raw = cast_request(17100001, 92, target, actor=self.actor)
        packets = self.c.handle_request(0x172, raw) + self.c.poll_replies()

        self.assertTrue(self.c.active[0].entry_skills.last_result['accepted'])
        finished = wire.finished(1, 1, 1, True, 0, len(rows), 0, False)
        self.assertEqual(packets.count(finished), 1)
        self.clock.advance(2)
        packets = self.c.poll_replies()
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in packets])
        saved = runtime.store.state
        self.assertEqual(saved.travel['instance']['phase'], 'complete')
        self.assertIn(target, saved.travel['instance']['dead'])
        self.assertEqual(saved.travel['instance']['hp'][str(target)][0], 0)
        self.assertEqual(saved.travel['yulingong']['cleared_nodes'], [1])
        self.assertEqual(saved.wallets, before.wallets)
        key = reward_key(f'yulingong:{context["id"]}:1')
        self.assertNotIn(key, saved.travel['dungeons']['pending'])
        self.assertEqual(saved.travel['dungeons']['delivered'].count(key), 1)
        settled_items, settled_wallets = copy.deepcopy((saved.items, saved.wallets))

        replay = self.c.handle_request(0x172, raw) + self.c.poll_replies()
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in replay])
        self.assertEqual((runtime.store.state.items, runtime.store.state.wallets),
                         (settled_items, settled_wallets))
        packets = self.c.handle_request(wire.QUIT, self.req(wire.QUIT, struct.pack('>i', 0)))
        self.assertIn(wire.QUIT_REPLY, [all65_fixture.f.op(packet) for packet in packets])
        self.load(self.c, origin['map_id'])
        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (origin['map_id'], 0))
        restored = resumed.active[2].store.state
        self.assertIsNone(restored.travel['instance'])
        self.assertEqual(restored.travel['yulingong']['cleared_nodes'], [1])
        self.assertEqual((restored.items, restored.wallets), (settled_items, settled_wallets))
        self.assertEqual(restored.travel['dungeons']['delivered'].count(key), 1)

    def test_saved_player_death_finishes_once_after_five_seconds_and_quits(self):
        from native_world_mob_runtime import WorldMobRuntime
        entry = self.c.active[0].entry_skills
        self.c.world_mobs = WorldMobRuntime(self.c, self.terrain, entry.emit)
        self.c.world_mobs.clock = self.clock
        entry_wallets = copy.deepcopy(self.c.active[2].store.state.wallets)
        context, loaded_packets = self.enter(self.c, camp=5)
        runtime = self.c._dungeon_runtime()
        self.assertEqual(runtime.store.state.wallets.get('native_money_27', 0),
                         entry_wallets.get('native_money_27', 0) + 200)
        money = self.c.active[2].money()
        self.assertIn(money, loaded_packets)
        row = rows_for_wave(runtime.rows, context)[0]
        self.spawn_rows(self.c, row, context['map_id'])
        before = copy.deepcopy(runtime.store.state)
        draft = copy.deepcopy(before)
        draft.powers[0] = (0, draft.powers[0][1])
        draft.powers[1] = (0, draft.powers[1][1])
        runtime._commit(draft)
        packets = self.c.poll_replies()
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in packets])
        self.assertEqual(runtime.dead_at, self.clock() + 5)
        self.clock.advance(4)
        self.wall_clock.advance(4)
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in self.c.poll_replies()])
        self.assertEqual(runtime.context['phase'], 'active')
        self.clock.advance(1)
        self.wall_clock.advance(1)
        packets = self.c.poll_replies()
        self.assertEqual(packets.count(wire.finished(1, 5, 1, False, 5, 0, 0, False)), 1)
        saved = runtime.store.state
        self.assertEqual(saved.travel['instance']['phase'], 'complete')
        self.assertEqual(saved.travel['instance']['yulingong']['wood']['phase'], 'failed')
        self.assertNotIn('reward_until', saved.travel['instance']['yulingong']['wood'])
        self.assertNotIn(17, saved.travel['yulingong']['cleared_nodes'])
        self.assertEqual((saved.items, saved.wallets), (before.items, before.wallets))
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in self.c.poll_replies()])
        packets = self.c.handle_request(wire.QUIT, self.req(wire.QUIT, struct.pack('>i', 0)))
        ops = [all65_fixture.f.op(packet) for packet in packets]
        self.assertIn(wire.QUIT_REPLY, ops)
        self.assertIn(0x53D, ops, dict(ops=ops, powers=runtime.store.state.powers))
        self.assertNotIn(0x58D, ops)
        for index in (0, 1):
            self.assertEqual(runtime.store.state.powers[index], (before.powers[index][1],) * 2)
        alive = next(packet for packet in packets if all65_fixture.f.op(packet) == 0x53D)
        self.assertEqual(struct.unpack_from('>Qii', alive, 12),
                         (self.actor, before.powers[0][1], before.powers[1][1]))
        origin = context['origin']
        self.load(self.c, origin['map_id'])
        self.assertIsNone(runtime.store.state.travel['instance'])
        self.assertIsNone(runtime.store.state.travel['pending'])
        for index in (0, 1):
            self.assertEqual(runtime.store.state.powers[index], (self.c.profile['powers'][index],) * 2)
        self.sample(self.c, origin['x'], origin['y'], origin['map_id'])
        self.c.handle_request(0x172, cast_request(17100001, 93, actor=self.actor))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)


    def test_unconfirmed_entry_times_out_and_refunds_stamina_once(self):
        origin = copy.deepcopy(self.c.travel.location)
        self.load(self.c, origin['map_id'])
        self.c.handle_request(wire.QUERY, self.req(wire.QUERY, struct.pack('>i', 1)))
        store = self.c.active[2].store
        before = copy.deepcopy(store.state)
        raw = self.req(wire.CHALLENGE, struct.pack('>4iB', 1, 4, 0, 0, 0))
        packets = self.c.handle_request(wire.CHALLENGE, raw)
        self.assertIn(wire.CHALLENGE_REPLY, [all65_fixture.f.op(packet) for packet in packets])
        pending = copy.deepcopy(store.state.travel['pending'])
        self.assertEqual(store.state.travel['instance']['phase'], 'loading')
        cost = pending['yulingong_stamina']
        self.assertGreater(cost, 0)
        self.assertEqual(store.state.travel['yulingong']['stamina'],
                         before.travel['yulingong']['stamina'] - cost)
        self.clock.advance(59)
        self.assertFalse(any(all65_fixture.f.op(packet) == 0x3fd for packet in self.c.poll_replies()))
        self.assertEqual(store.state.travel['pending']['token'], pending['token'])
        self.clock.advance(1)
        packets = self.c.poll_replies()
        scene = decode_scene(next(packet for packet in packets if all65_fixture.f.op(packet) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['instance']), (origin['map_id'], 0))
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.state.travel['history'][pending['token']], 'refunded')
        self.assertEqual(store.state.travel['yulingong']['stamina'], before.travel['yulingong']['stamina'])
        self.assertEqual((store.state.items, store.state.wallets), (before.items, before.wallets))
        self.load(self.c, origin['map_id'])
        self.assertEqual(self.c.handle_request(wire.CHALLENGE, raw), [])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.state.travel['yulingong']['stamina'], before.travel['yulingong']['stamina'])
        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (origin['map_id'], 0))
        self.assertEqual(resumed.active[2].store.state.travel['yulingong']['stamina'],
                         before.travel['yulingong']['stamina'])

    def test_wood_capture_deadline_finishes_once_and_relogin_returns_to_origin(self):
        context, _ = self.enter(self.c, camp=5)
        runtime = self.c._dungeon_runtime()
        before = copy.deepcopy(runtime.store.state)
        event = wood_event(context['plane_id'])
        self.clock.advance(299)
        self.wall_clock.advance(299)
        packets = self.c.poll_replies()
        self.assertEqual(runtime.context['phase'], 'active')
        self.assertEqual(runtime.yulingong_event_status[0], 1)
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in packets])
        self.clock.advance(1)
        self.wall_clock.advance(1)
        packets = self.c.poll_replies()
        self.assertIn(build_generic_event(0, event['logic_id'], event['callbacks']['time_expired']), packets)
        self.assertEqual(packets.count(wire.finished(1, 5, 1, False, 300, 0, 0, False)), 1)
        self.assertEqual(runtime.context['phase'], 'complete')
        self.assertEqual(runtime.context['yulingong']['wood']['phase'], 'failed')
        self.assertNotIn('reward_until', runtime.context['yulingong']['wood'])
        self.assertNotIn(17, runtime.store.state.travel['yulingong']['cleared_nodes'])
        self.assertEqual((runtime.store.state.items, runtime.store.state.wallets), (before.items, before.wallets))
        self.assertNotIn(wire.FINISH, [all65_fixture.f.op(packet) for packet in self.c.poll_replies()])
        resumed, scene = self.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['origin']['map_id'], 0))
        self.assertIsNone(resumed.active[2].store.state.travel['instance'])

    def test_wood_reward_claim_survives_relogin_without_respawn_or_duplicate_items(self):
        completed = self.complete_wood()
        deadline = completed['yulingong']['wood']['reward_until']
        key = reward_key(f'yulingong:{completed["id"]}:17')
        expected = Counter()
        for item in random_reward_items(completed):
            expected[item['template'], int(item['bound'])] += item['count']
        before = self.c.active[2].store.state
        before_items = Counter()
        for item in before.items:
            before_items[item.template_id, item.flags] += item.count
        resumed, _ = self.relog(self.c)
        self.load(resumed, completed['map_id'])
        runtime = resumed._dungeon_runtime()
        reward = wood_reward_row(runtime.context)
        reward_actor = actor_id(completed['id'], reward['boss_id'])
        self.spawn_rows(resumed, reward, completed['map_id'])
        self.assertIn(reward_actor, runtime.dungeon_units)
        talk = self.req(0xCDC, struct.pack('>Q', reward_actor))
        packets = resumed.handle_request(0xCDC, talk)
        self.assertIn(build_npc_leave(reward_actor), packets)
        store = resumed.active[2].store
        self.assertNotIn(key, store.state.travel['dungeons']['pending'])
        self.assertEqual(store.state.travel['dungeons']['delivered'].count(key), 1)
        actual = Counter()
        for item in store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, before_items + expected)
        settled_items, settled_wallets = copy.deepcopy((store.state.items, store.state.wallets))
        resumed.poll_replies()
        self.assertNotIn(reward_actor, runtime.dungeon_units)
        self.assertEqual(runtime.yulingong_phase_notice, 'closed')
        self.assertEqual(runtime.context['yulingong']['wood']['reward_until'], deadline)

        reconnected, scene = self.relog(resumed)
        self.assertEqual((scene['map_id'], scene['instance']), (completed['map_id'], completed['id']))
        packets = self.load(reconnected, completed['map_id'])
        event = wood_event(completed['plane_id'])
        reward_panel = build_generic_event(0, event['logic_id'], event['callbacks']['reward_panel'])
        self.assertNotIn(reward_panel, packets)
        runtime = reconnected._dungeon_runtime()
        self.sample(reconnected, reward['position']['x'], reward['position']['y'], completed['map_id'])
        packets = reconnected.poll_replies() + reconnected.poll_replies()
        self.assertNotIn(reward_panel, packets)
        self.assertNotIn(reward_actor, runtime.dungeon_units)
        self.assertEqual(runtime.yulingong_phase_notice, 'closed')
        reconnected.handle_request(0xCDC, self.req(0xCDC, struct.pack('>Q', reward_actor)))
        saved = reconnected.active[2].store.state
        self.assertEqual((saved.items, saved.wallets), (settled_items, settled_wallets))
        self.assertEqual(saved.travel['dungeons']['delivered'].count(key), 1)
        self.assertEqual(saved.travel['instance']['yulingong']['wood']['reward_until'], deadline)

if __name__ == '__main__':
    unittest.main()
