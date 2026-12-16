"""长生fresh与17/21检查点续链至首个职业父任务；仅使用临时Store。"""
from collections import Counter
import copy
import json
from pathlib import Path
import struct
import unittest

from career_session import create_career_handlers
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_talk_response
from npc_terrain import TerrainBridge
import quest_protocol as quest
from static import test_career_session_integration as fixture
from static import test_story_opening as opening
from static.world_mobs.test_world_mob_runtime import Clock


class ChangshengFreshChainTests(unittest.TestCase):
    def clear_dungeon(self, flow, clock, terrain, sample_player, acknowledge_heights,
                      expected_count, expected_batches, completed_bits):
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request

        dungeon = flow.session.dungeon
        dungeon.clock = flow.session.npcs.clock = clock
        skills = flow.session.active[0]
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        killed, batches, player_deaths = [], [], []
        casts = 0
        before = copy.deepcopy(flow.store.state)
        self.assertEqual(len(targets), expected_count)

        def record(packets):
            for packet in packets:
                if fixture.op(packet) != 0x533:
                    continue
                actor = int.from_bytes(packet[16:24], 'big')
                if actor == flow.role['actor_id']:
                    player_deaths.append(clock())
                    continue
                self.assertIn(actor, targets)
                self.assertNotIn(actor, killed)
                self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                self.assertEqual(dungeon.context['hp'][str(actor)][0], 0)
                killed.append(actor)
            self.assertEqual(set(dungeon.context['dead']), set(killed))
            self.assertEqual(flow.store.state.story_opening['bits'],
                completed_bits if len(killed) == expected_count else before.story_opening['bits'])
            return packets

        def poll():
            packets = record(dungeon.poll_replies())
            query = dungeon.jiuhua_wave.wave.ground_query
            if query is not None:
                batches.append(len(terrain.waiting[query[0]][1]['points']))
            acknowledge_heights()
            if query is not None:
                packets += record(dungeon.poll_replies())
                acknowledge_heights()
            return packets

        with (patch.object(skills, 'clock', clock),
              patch.object(skills.entry_skills, 'clock', clock),
              patch.object(flow.session.fashion_summons, 'clock', clock)):
            # 等待本身不能完成目标或领取奖励。
            clock.now += 120
            poll()
            self.assertEqual(flow.store.state.story_opening, before.story_opening)
            flow.submit(before.story_opening['quest'], -1)
            for index, row in enumerate(dungeon.rows):
                actor = actor_id(dungeon.instance, row['boss_id'])
                if actor in killed:
                    self.assertEqual(dungeon.context['hp'][str(actor)][0], 0)
                    continue
                point = row['position']
                clock.now += 4
                sample_player(point['x'] - 40, point['y'], layer=point['layer'])
                poll()
                if dungeon.boss is None and any(n['visible'] for n in dungeon.dungeon_units.values()):
                    clock.now = max(n['story_dead_until'] for n in dungeon.dungeon_units.values()
                                    if n['visible'])
                    sample_player(point['x'] - 40, point['y'], layer=point['layer'])
                    poll()
                self.assertIn(actor, dungeon.dungeon_units, (index, batches))
                node = dungeon.dungeon_units[actor]
                self.assertEqual(node['row']['boss_id'], row['boss_id'])
                self.assertEqual(node['hp'][1], row['max_hp'])
                for hit in range(128):
                    physical, _ = position(node, clock())
                    sample_player(physical[0] - 40, *physical[1:])
                    poll()
                    if flow.store.state.powers[0][0] == 0:
                        health = copy.deepcopy(dungeon.context['hp'])
                        dead = list(dungeon.context['dead'])
                        progress = copy.deepcopy(flow.store.state.story_opening)
                        self.assertGreater(dungeon.dead_at, clock())
                        clock.now = dungeon.dead_at
                        revived = poll()
                        self.assertIn(0x53d, map(fixture.op, revived))
                        self.assertEqual(flow.store.state.powers[0][0], flow.store.state.powers[0][1])
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(dungeon.context['hp'], health)
                        self.assertEqual(flow.store.state.story_opening, progress)
                        physical, _ = position(node, clock())
                        sample_player(physical[0] - 40, *physical[1:])
                    casts += 1
                    record(flow.session.handle_request(0x172, request(ROOTS[12],
                        1000 + casts, actor, actor=flow.role['actor_id'])))
                    self.assertTrue(skills.entry_skills.last_result['accepted'],
                                    (index, hit, skills.entry_skills.last_result))
                    for _ in range(60):
                        clock.now += .1
                        physical, _ = position(node, clock())
                        sample_player(physical[0] - 40, *physical[1:])
                        record(dungeon.accepted(skills.poll_replies()))
                        poll()
                        if not skills.entry_skills.pending:
                            break
                    if node['hp'][0] == 0:
                        break
                    clock.now += 1
                self.assertEqual(node['hp'][0], 0, (index, casts, node['hp']))
                self.assertIn(actor, killed)
        self.assertEqual(set(killed), targets)
        self.assertEqual(batches, expected_batches)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertEqual(flow.store.state.wallets, before.wallets)
        self.assertEqual(flow.store.state.actor_experience, before.actor_experience)
        self.assertEqual(flow.store.state.equipped, before.equipped)
        persisted = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(persisted.travel['instance']['dead'], dungeon.context['dead'])
        self.assertEqual(persisted.travel['instance']['hp'], dungeon.context['hp'])
        return dict(defeated=len(killed), casts=casts, player_deaths=len(player_deaths),
                    batches=batches)


    def test_fresh_creation_first_talk_delivery_and_relogin(self):
        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.session.close()
        from native_all_dungeon_content import supported_maps
        from native_dungeon_runtime import POLICY
        rules = dict(version=2, enabled=True, policy=POLICY,
                     content='all65', maps=sorted(supported_maps()))
        (flow.fixture.root / 'offline_dungeon_rules.json').write_text(
            json.dumps(rules), encoding='utf-8')
        clock = Clock()
        messages = []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))
        session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        flow.session = flow.fixture.session = session
        flow.fixture.login(session)
        self.assertEqual(flow.start(12), 10001)
        world = session.npcs
        world.clock = clock
        self.assertTrue(flow.store.path.is_relative_to(flow.fixture.root))
        self.assertEqual((session.role['career'], session.role['level']), (12, 1))
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (31, 0))
        initial_powers = copy.deepcopy(flow.store.state.powers)
        initial_experience = copy.deepcopy(flow.store.state.actor_experience)
        flow.submit(31, -1)
        flow.submit(32, -1)
        point = world.points['927']
        self.assertEqual(point['template_id'], 10101010)
        before = copy.deepcopy(flow.store.state.story_opening)
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 31, point['actor'], 0))))
        self.assertEqual(flow.store.state.story_opening, before)

        # 高度1000是隔离桥回复夹具；交谈成功仍要求指定NPC的真实协议。
        height_replies = 0
        player_samples = 0

        def arrive(point):
            nonlocal height_replies, player_samples
            world = flow.session.npcs
            world.clock = clock
            clock.now += 3  # 仅推进NPC高度查询节流，不触发剧情完成。
            sample = dict(terrain.context, kind='npc_player_sample',
                position=[point['x'], point['y'], 500, point['layer']],
                physical_position=[point['x'], point['y'], 1000], z_factor=2)
            self.assertTrue(terrain.receive(sample))
            player_samples += 1
            for _ in range(3):
                world.poll_replies()
                pending = messages[:]
                messages.clear()
                for message in pending:
                    if message['type'] != 'npc_height_query':
                        continue
                    reply = copy.deepcopy(message['payload'])
                    reply['kind'] = 'npc_height_result'
                    for row in reply['points']:
                        row.update(ok=True, physical_z=1000, wire_z=500, z_factor=2)
                    self.assertTrue(terrain.receive(reply))
                    height_replies += 1
            self.assertIn(point['actor'], world.visible)
            return sample

        sample = arrive(point)
        self.assertGreater(height_replies, 0)
        self.assertIn(point['actor'], world.visible)
        self.assertEqual(flow.store.state.story_opening, before)
        self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 31, point['actor'], 0))))
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        saved = flow.store.path.read_bytes()
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 31, point['actor'], 0))))
        self.assertEqual(flow.store.path.read_bytes(), saved)
        flow.submit(31)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (32, 0))
        saved = flow.store.path.read_bytes()
        flow.submit(31, -1)
        flow.submit(1, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        expected = copy.deepcopy(flow.store.state.story_opening)
        restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(restored.story_opening, expected)
        self.assertEqual(restored.actor_experience, initial_experience)
        self.assertEqual(restored.powers, initial_powers)

        session.close()
        resumed = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        flow.session = flow.fixture.session = resumed
        flow.fixture.login(resumed)
        selected = flow.fixture.select(resumed, flow.role)
        self.assertIn(0x3fd, map(fixture.op, selected))
        loaded = flow.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIn(quest.SNAPSHOT, map(fixture.op, loaded))
        flow.store = resumed.active[2].store
        self.assertEqual(resumed.role['actor_id'], flow.role['actor_id'])
        self.assertEqual((resumed.role['career'], resumed.role['level']), (12, 1))
        self.assertEqual(flow.store.state.story_opening, expected)
        self.assertEqual(flow.store.state.powers, initial_powers)
        self.assertEqual(flow.store.state.actor_experience, initial_experience)
        self.assertFalse(terrain.receive(sample))
        from story_opening import rows
        _, completed = rows(expected, resumed.role['level'], 0)
        self.assertIn(31, completed)
        self.assertNotIn(32, completed)
        self.assertNotIn(1, completed)
        for index, instance, template in ((1, 136, 10101003), (2, 143, 10101025)):
            point = resumed.npcs.points[str(instance)]
            self.assertEqual(point['template_id'], template)
            before = copy.deepcopy(flow.store.state.story_opening)
            arrive(point)
            self.assertEqual(flow.store.state.story_opening, before)
            self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
                struct.pack('>IQi', 32, point['actor'], index))))
            self.assertEqual(flow.store.state.story_opening['bits'], (1 << index) - 1)
            if index == 1:
                saved = flow.store.path.read_bytes()
                flow.submit(32, -1)
                flow.submit(1, -1)
                self.assertEqual(flow.store.path.read_bytes(), saved)
        flow.submit(32)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (1, 0))
        before_parent = copy.deepcopy(flow.store.state)
        flow.submit(1)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (2, 0))
        self.assertEqual(before_parent.actor_experience, initial_experience)
        self.assertEqual(flow.store.state.actor_experience['current'], 15)
        self.assertEqual(flow.store.state.wallets['bound_silver'],
                         before_parent.wallets.get('bound_silver', 0) + 20)
        self.assertEqual(sum(i.template_id == 6006001 for i in flow.store.state.items),
                         sum(i.template_id == 6006001 for i in before_parent.items) + 1)
        saved = flow.store.path.read_bytes()
        flow.submit(32, -1)
        flow.submit(1, -1)
        flow.submit(2, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        guide = resumed.npcs.points['117']
        self.assertEqual(guide['template_id'], 10101007)
        old_sample = arrive(guide)
        self.assertIn(build_npc_talk_response(guide['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', guide['actor'])))
        entering = flow.send(0x151a, struct.pack('>QiI', guide['actor'], 1010100701, 0))
        self.assertIn(0x3fd, map(fixture.op, entering))
        loaded = flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.assertTrue({0x138b, 0x1391} <= set(map(fixture.op, loaded)))
        dungeon = resumed.dungeon
        self.assertTrue(dungeon.active())
        self.assertEqual(len(dungeon.rows), 39)
        self.assertEqual(Counter(row['template_id'] for row in dungeon.rows),
                         {20101001: 8, 20101002: 14, 20101003: 14,
                          20101005: 2, 20101012: 1})
        self.assertEqual([row['boss_id'] for row in dungeon.rows], list(range(1, 40)))
        self.assertEqual(dungeon.rows[-1]['template_id'], 20101012)
        definitions = json.loads((Path(__file__).parent / 'jiuhua_story_npcs.json').read_bytes())
        for row in dungeon.rows:
            original = definitions[str(row['template_id'])]
            self.assertEqual((row['level'], row['max_hp']),
                             (int(original['nLevel']), int(original['nMAX_HP'])))
        self.assertEqual((dungeon.context['plane_id'], dungeon.context['map_id'],
                          dungeon.context['phase'], dungeon.context['dead']),
                         (10101, 10042, 'active', []))
        self.assertEqual(dungeon.index, 0)
        expected_rows = copy.deepcopy(dungeon.rows)
        expected_context = copy.deepcopy(dungeon.context)
        expected = copy.deepcopy(flow.store.state)
        saved = flow.store.path.read_bytes()
        flow.submit(2, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (2, 0))
        self.assertFalse(terrain.receive(old_sample))

        resumed.close()
        cold = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        flow.session = flow.fixture.session = cold
        flow.fixture.login(cold)
        selected = flow.fixture.select(cold, flow.role)
        from build_scene_probe import decode_scene
        self.assertEqual(decode_scene(next(p for p in selected if fixture.op(p) == 0x3fd))['map_id'], 10042)
        flow.store = cold.active[2].store
        self.assertEqual(cold.travel.disconnected_instance, expected_context)
        self.assertEqual(cold.travel.restored_instance_id, expected_context['id'])
        for field in ('id', 'map_id', 'plane_id', 'phase', 'hp', 'dead'):
            self.assertEqual(flow.store.state.travel['instance'][field], expected_context[field])
        self.assertIsNone(flow.store.state.travel['pending'])
        resumed_load = flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.assertIn(quest.SNAPSHOT, map(fixture.op, resumed_load))
        self.assertTrue(cold.dungeon.active())
        self.assertEqual(cold.dungeon.rows, expected_rows)
        flow.submit(2, -1)
        leaving = flow.send(0x4e2f, struct.pack('>i', 0))
        self.assertEqual(decode_scene(next(p for p in leaving if fixture.op(p) == 0x3fd))['map_id'], 10001)
        pending = copy.deepcopy(flow.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(flow.send(0xd47, struct.pack('>III', 10042, 0, 0)), [])
        self.assertEqual(flow.store.state.travel['pending'], pending)
        loaded = flow.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertIn(quest.SNAPSHOT, map(fixture.op, loaded))
        flow.store = cold.active[2].store
        self.assertEqual((cold.role['actor_id'], cold.role['career'], cold.role['level']),
                         (flow.role['actor_id'], 12, 1))
        self.assertIsNone(cold.dungeon.context)
        self.assertFalse(cold.dungeon.active())
        self.assertEqual(flow.store.state.story_opening, expected.story_opening)
        self.assertEqual(flow.store.state.actor_experience, expected.actor_experience)
        self.assertEqual(flow.store.state.powers, expected.powers)
        self.assertEqual(flow.store.state.equipped, expected.equipped)
        self.assertEqual(flow.store.state.items, expected.items)
        self.assertEqual(flow.store.state.wallets, expected.wallets)
        saved = flow.store.path.read_bytes()
        flow.submit(2, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        _, completed = rows(flow.store.state.story_opening, cold.role['level'], 0)
        self.assertTrue({31, 32, 1} <= set(completed))
        self.assertNotIn(2, completed)
        guide = cold.npcs.points['117']
        arrive(guide)
        self.assertIn(build_npc_talk_response(guide['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', guide['actor'])))
        entering = flow.send(0x151a, struct.pack('>QiI', guide['actor'], 1010100701, 0))
        self.assertIn(0x3fd, map(fixture.op, entering))
        loaded = flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.assertTrue({0x138b, 0x1391} <= set(map(fixture.op, loaded)))
        self.assertTrue(cold.dungeon.active())
        self.assertEqual(cold.dungeon.rows, expected_rows)
        self.assertEqual((cold.dungeon.context['plane_id'], cold.dungeon.context['map_id'],
                          cold.dungeon.context['phase'], cold.dungeon.context['dead']),
                         (10101, 10042, 'active', []))
        self.assertNotEqual(cold.dungeon.context['id'], expected_context['id'])
        self.assertEqual(cold.dungeon.index, 0)
        self.assertEqual(flow.store.state.story_opening, expected.story_opening)
        self.assertEqual(flow.store.state.actor_experience, expected.actor_experience)
        self.assertEqual(flow.store.state.powers, expected.powers)
        saved = flow.store.path.read_bytes()
        flow.submit(2, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request

        def sample_player(x, y, z=1000, layer=0):
            nonlocal player_samples
            sample = dict(terrain.context, kind='npc_player_sample',
                position=[round(x), round(y), round(z / 2), layer],
                physical_position=[round(x), round(y), round(z)], z_factor=2)
            self.assertTrue(terrain.receive(sample))
            player_samples += 1
            return sample

        def acknowledge_heights():
            nonlocal height_replies
            pending = messages[:]
            messages.clear()
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=1000, wire_z=500, z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        bamboo = self.clear_dungeon(flow, clock, terrain, sample_player, acknowledge_heights,
                                    39, [24, 1, 12, 1, 1], 1)
        dungeon = cold.dungeon
        flow.submit(2, -1)
        clock.now += 4
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        clock.now = dungeon.return_at
        leaving = dungeon.poll_replies()
        self.assertIn(0x3fd, map(fixture.op, leaving))
        pending = copy.deepcopy(flow.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(pending['previous_instance']['phase'], 'complete')
        self.assertEqual(flow.send(0xd47, struct.pack('>III', 10042, 0, 0)), [])
        self.assertEqual(flow.store.state.travel['pending'], pending)
        self.assertIn(quest.SNAPSHOT, map(fixture.op,
            flow.send(0xd47, struct.pack('>III', 10001, 0, 0))))
        self.assertIsNone(flow.store.state.travel['instance'])
        self.assertIsNone(flow.store.state.travel['pending'])
        before_reward = copy.deepcopy(flow.store.state)
        flow.submit(2)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (3, 0))
        self.assertEqual(flow.store.state.wallets['bound_silver'],
                         before_reward.wallets['bound_silver'] + 45)
        self.assertEqual(flow.store.state.actor_experience['current'],
                         before_reward.actor_experience['current'] + 35)
        self.assertEqual(sum(i.count for i in flow.store.state.items if i.template_id == 2002009),
                         sum(i.count for i in before_reward.items if i.template_id == 2002009) + 5)
        saved = flow.store.path.read_bytes()
        flow.submit(2, -1)
        flow.submit(3, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)

        point = cold.npcs.points['146']
        self.assertEqual(point['template_id'], 10101027)
        arrive(point)
        self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 3, point['actor'], 0))))
        before_reward = copy.deepcopy(flow.store.state)
        awarded = flow.submit(3)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (4, 0))
        self.assertEqual(flow.store.state.wallets['bound_silver'],
                         before_reward.wallets['bound_silver'] + 65)
        self.assertEqual(flow.store.state.actor_experience['current'],
                         before_reward.actor_experience['current'] + 50)
        weapons = [i for i in flow.store.state.items if i.template_id == 7401002]
        self.assertEqual(len(weapons), 1)
        self.assertEqual(weapons[0].flags, 0)
        self.assertIn(cold.active[0].learn_packet, awarded)
        saved = flow.store.path.read_bytes()
        flow.submit(3, -1)
        flow.submit(4, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)

        quick = cold.calendar.force_quick
        sample_player(270300, 329300)
        entering = quick.story.poll()
        self.assertIn(0x3fd, map(fixture.op, entering))
        self.assertEqual(decode_scene(next(p for p in entering if fixture.op(p) == 0x3fd))['map_id'], 10041)
        water_intro = flow.send(0xd47, struct.pack('>III', 10041, 0, 0))
        self.assertIn(0x138d, map(fixture.op, water_intro))
        self.assertEqual((cold.dungeon.context['map_id'], cold.dungeon.context['plane_id']),
                         (10041, 10100))
        self.assertEqual(len(cold.dungeon.rows), 26)
        for row in cold.dungeon.rows:
            original = definitions[str(row['template_id'])]
            self.assertEqual((row['level'], row['max_hp']),
                             (int(original['nLevel']), int(original['nMAX_HP'])))
        self.assertEqual(cold.dungeon.context['dead'], [])
        point = cold.npcs.points['238']
        self.assertEqual(point['template_id'], 10101031)
        arrive(point)
        self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        cold.dungeon.poll_replies()
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        water = self.clear_dungeon(flow, clock, terrain, sample_player, acknowledge_heights,
                                   26, [10, 8, 1, 6, 1], 2)
        flow.submit(4, -1)
        point = cold.npcs.points['237']
        self.assertEqual(point['template_id'], 10101018)
        arrive(point)
        self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
            flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        cold.dungeon.poll_replies()
        self.assertEqual(flow.store.state.story_opening['bits'], 3)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            sample_player(x, y, 10802, layer)
            self.assertEqual(cold.dungeon.water_poll(), [])
            self.assertEqual(flow.store.state.story_opening['bits'], 3)
        sample_player(289904, 311970, 10802)
        self.assertTrue(cold.dungeon.water_poll())
        self.assertEqual(flow.store.state.story_opening['bits'], 4)
        leaving = cold.dungeon.water_poll()
        self.assertIn(0x3fd, map(fixture.op, leaving))
        pending = copy.deepcopy(flow.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(flow.send(0xd47, struct.pack('>III', 10041, 0, 0)), [])
        self.assertEqual(flow.store.state.travel['pending'], pending)
        flow.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertIsNone(flow.store.state.travel['instance'])
        before_reward = copy.deepcopy(flow.store.state)
        flow.submit(4)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (17, 0))
        self.assertEqual(flow.store.state.wallets['bound_silver'],
                         before_reward.wallets['bound_silver'] + 90)
        self.assertEqual(flow.store.state.actor_experience['current'],
                         before_reward.actor_experience['current'] + 70)
        self.assertEqual(sum(i.template_id == 6005001 for i in flow.store.state.items),
                         sum(i.template_id == 6005001 for i in before_reward.items) + 1)
        self.assertEqual(sum(i.count for i in flow.store.state.items if i.template_id == 2002013),
                         sum(i.count for i in before_reward.items if i.template_id == 2002013) + 5)
        saved = flow.store.path.read_bytes()
        for qid in (2, 3, 4, 17):
            flow.submit(qid, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        expected = copy.deepcopy(flow.store.state)
        stale_sample = sample_player(289904, 311970, 10802)
        cold.close()
        final = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        flow.session = flow.fixture.session = final
        flow.fixture.login(final)
        selected = flow.fixture.select(final, flow.role)
        self.assertEqual(decode_scene(next(p for p in selected if fixture.op(p) == 0x3fd))['map_id'], 10001)
        self.assertIn(quest.SNAPSHOT, map(fixture.op,
            flow.send(0xd47, struct.pack('>III', 10001, 0, 0))))
        flow.store = final.active[2].store
        self.assertEqual((final.role['actor_id'], final.role['career'], final.role['level']),
                         (flow.role['actor_id'], 12, 1))
        for field in ('story_opening', 'actor_experience', 'powers', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(flow.store.state, field), getattr(expected, field))
        self.assertFalse(terrain.receive(stale_sample))
        saved = flow.store.path.read_bytes()
        for qid in (2, 3, 4, 17):
            flow.submit(qid, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        persisted = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(persisted, flow.store.state)
        _, completed = rows(persisted.story_opening, final.role['level'], 0)
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertNotIn(17, completed)
        print(json.dumps(dict(career=12, initial_level=1, final_level=final.role['level'],
            delivered=[31, 32, 1, 2, 3, 4], next_quest=17, next_bits=0, isolated_store=True,
            terrain_player_samples=player_samples, terrain_height_replies=height_replies,
            bamboo=bamboo, water=water,
            duplicate_commit_unchanged=True, cold_relogin_assets_unchanged=True,
            bamboo_cold_resume_map=10042, explicit_exit_map=10001, formal_reentry=True,
            original_enemy_hp_preserved=True, original_rewards_once=True,
            original_server_success_verified=False, client_terrain_verified=False), ensure_ascii=False))


    def test_checkpoint17_public_chain_through_task7_and_relogin(self):
        from unittest.mock import patch
        import shutil
        from build_scene_probe import decode_scene
        from gm_online_level import xp_thresholds
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import JIUHUA, REWARDS, rows

        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        flow.fixture.root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages = Clock(), []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))

        def connect():
            session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = session
            flow.fixture.login(session)
            return session

        session = connect()
        self.assertEqual(flow.start(12), 10001)
        store = flow.store
        self.assertTrue(store.path.is_relative_to(flow.fixture.root))
        # 重建已验17的剧情/原奖励检查点；本方法不计为fresh前缀或此前战斗。
        initial_silver = store.state.wallets['bound_silver']
        for qid, bits in ((1, 0), (2, 1), (3, 1), (4, 4)):
            state = copy.deepcopy(store.state)
            state.story_opening.update(quest=qid, bits=bits)
            store._commit(state)
            flow.submit(qid)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (17, 0))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 170))
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 220)
        dungeon, story = session.dungeon, session.calendar.force_quick.story
        career, height = 12, 1000
        thresholds, completed, encounters = xp_thresholds(), list(JIUHUA[:6]), []
        samples = height_replies = 0

        def sample_player(x, y, z=1000, layer=0):
            nonlocal height, samples
            height = round(z)
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[round(x), round(y), round(z / 2), layer],
                physical_position=[round(x), round(y), round(z)], z_factor=2)))
            samples += 1

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=round(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def sample(x, y, layer=0):
            sample_player(x, y, layer=layer)

        def meet(slot, z=1000):
            world = session.npcs
            world.clock = clock
            point = world.points[str(slot)]
            clock.now += 3
            sample_player(point['x'], point['y'], z, point['layer'])
            for _ in range(3):
                world.poll_replies()
                acknowledge_heights()
            self.assertIn(point['actor'], world.visible, (slot, world.pending))
            self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                          flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        def fight(count, prior, finished, batches):
            self.assertEqual(store.state.story_opening['bits'], prior)
            result = self.clear_dungeon(flow, clock, terrain, sample_player,
                                       acknowledge_heights, count, batches, finished)
            result['map_id'] = dungeon.context['map_id']
            encounters.append(result)
            print(json.dumps(dict(checkpoint=17, encounter=result)), flush=True)

        def cold():
            nonlocal session, store, dungeon, story
            expected = copy.deepcopy(store.state)
            session.close()
            session = connect()
            selected = flow.fixture.select(session, flow.role)
            mid = decode_scene(next(p for p in selected if fixture.op(p) == 0x3fd))['map_id']
            flow.send(0xd47, struct.pack('>III', mid, 0, 0))
            store = flow.store = session.active[2].store
            dungeon, story = session.dungeon, session.calendar.force_quick.story
            session.npcs.clock = dungeon.clock = clock
            self.assertEqual(session.role['actor_id'], flow.role['actor_id'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items',
                         'equipped', 'world_experience', 'powers'):
                self.assertEqual(getattr(store.state, name), getattr(expected, name), name)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

        def reject(qid):
            saved = store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            reward = REWARDS.get(qid)
            previous = copy.deepcopy(store.state)
            flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            self.assertEqual(store.state.wallets['bound_silver'],
                             previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
            before, after = previous.actor_experience, store.state.actor_experience
            earned = lambda value: value['current'] + sum(
                thresholds[career, level] for level in range(1, value['level']))
            self.assertEqual(earned(after) - earned(before), reward['experience'] if reward else 0)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, career) or good['kind'] == 'skill':
                        continue
                    old = [item for item in previous.items if item.template_id == good['id']]
                    new = [item for item in store.state.items if item.template_id == good['id']]
                    count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                    self.assertEqual(count(new) - count(old), good['count'])
                    self.assertTrue(all(bool(item.flags & 1) == bool(good['bound']) for item in new))
            completed.append(qid)
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            print(json.dumps(dict(career=career, completed=qid, next_quest=following,
                level=session.role['level'], silver=store.state.wallets['bound_silver'],
                experience=store.state.actor_experience), ensure_ascii=False), flush=True)

        def talk(qid, index, slot):
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
                struct.pack('>IQi', qid, meet(slot), index))))

        def load(map_id):
            packets = flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
            self.assertEqual(session.npcs.map_id, map_id)
            self.assertTrue(session.scene_ready)
            return packets

        def return_home():
            clock.now += 4
            packets = dungeon.poll_replies()
            if store.state.travel['pending'] is None:
                self.assertIsNotNone(dungeon.return_at)
                clock.now = max(clock.now, dungeon.return_at)
                packets += dungeon.poll_replies()
            self.assertIn(0x3fd, map(fixture.op, packets))
            self.assertEqual(store.state.travel['pending']['scope'], 'instance_exit')
            load(10001)
            self.assertIsNone(store.state.travel['instance'])

        reject(17)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            sample(x, y, layer)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(287904, 309970)
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17, 18)
        reject(18)
        talk(18, 1, 133)
        commit(18, 19)
        reject(19)

        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        mobs.terrain, mobs.clock = terrain, clock
        public_deaths, public_counts, public_casts = set(), {20101023: 0, 20101024: 0}, 0

        def record_public_deaths():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in public_counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                if token in public_deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                public_deaths.add(token)
                public_counts[mob['template_id']] += 1
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, public_counts[20101023]) * 9 + min(8, public_counts[20101024]))

        sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
            acknowledge_heights()
        initial_batch = {actor for actor in mobs.visible
                         if mobs.state['mobs'][actor]['template_id'] in public_counts}
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(sum(mobs.state['mobs'][actor]['template_id'] == template
                                        for actor in initial_batch), required)
        skills = session.active[0]
        with (patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock),
              patch.object(session.fashion_summons, 'clock', clock)):
            for template, required in ((20101023, 2), (20101024, 8)):
                while public_counts[template] < required:
                    reject(19)
                    candidates = [mob for actor, mob in mobs.state['mobs'].items()
                                  if actor in initial_batch and mob['alive'] and mob['template_id'] == template]
                    self.assertTrue(candidates, (career, template, public_counts))
                    mob = min(candidates, key=lambda item: item['point_id'])
                    actor = mob['actor']
                    token = f"{mobs.scene}:{actor}:{mob['generation']}"
                    x, y, z, layer = mob['physical_position']
                    sample_player(x - 40, y, z, layer)
                    for _ in range(3):
                        mobs.poll_replies()
                        acknowledge_heights()
                    for _ in range(360):
                        sample_player(x - 40, y, z, layer)
                        public_casts += 1
                        session.handle_request(0x172, request(ROOTS[career], 30000 + public_casts,
                                                             actor, actor=flow.role['actor_id']))
                        record_public_deaths()
                        for _ in range(14):
                            clock.now += .1
                            sample_player(x - 40, y, z, layer)
                            mobs.accepted(skills.poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            acknowledge_heights()
                            record_public_deaths()
                        if token in public_deaths:
                            break
                    self.assertIn(token, public_deaths,
                                  (career, mob['point_id'], skills.entry_skills.last_result))
                    saved = copy.deepcopy(store.state.story_opening)
                    mobs.accepted([])
                    mobs.poll_replies()
                    acknowledge_heights()
                    self.assertEqual(store.state.story_opening, saved)
                    session.world_experience.settle()
        self.assertGreaterEqual(len(public_deaths), 10)
        self.assertEqual(store.state.story_opening['bits'], 26)
        self.assertEqual(session.world_experience.settle(), [])
        commit(19, 20)
        reject(20)
        talk(20, 4, 134)
        commit(20, 6)
        commit(6, 7)

        reject(7)
        sample(303400, 298700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10043)
        sample(303788, 298754, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303788, 298754)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        fight(9, 1, 2, [8, 1])
        reject(7)
        return_home()
        commit(7, 21)
        cold()
        reject(21)
        _, finished = rows(store.state.story_opening, session.role['level'], clock())
        self.assertEqual(set(finished), set(completed))
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (21, 0))
        print(json.dumps(dict(career=12, checkpoint=17, fresh=False,
            completed_after_checkpoint=completed[6:],
            next_quest=21, next_bits=0, level=session.role['level'],
            experience=store.state.actor_experience, encounters=encounters,
            public_deaths=len(public_deaths), public_casts=public_casts,
            samples=samples, height_replies=height_replies,
            cold_session_assets=True, original_rewards_once=True,
            client_terrain_verified=False), ensure_ascii=False), flush=True)


    def test_checkpoint21_public_to_changsheng_first_parent_and_relogin(self):
        import shutil
        from build_scene_probe import decode_scene
        from gm_online_level import xp_thresholds
        from story_opening import JIUHUA, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, rows

        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        flow.fixture.root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages = Clock(), []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))

        def connect():
            session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = session
            flow.fixture.login(session)
            return session

        session = connect()
        self.assertEqual(flow.start(12), 10001)
        store = flow.store
        self.assertTrue(store.path.is_relative_to(flow.fixture.root))
        # 重建21剧情/原奖励/已验公共128经验；不是fresh或上轮原Store。
        initial_silver = store.state.wallets['bound_silver']
        for qid, bits in ((1, 0), (2, 1), (3, 1), (4, 4), (17, 1),
                          (18, 1), (19, 26), (20, 1), (6, 0), (7, 2)):
            state = copy.deepcopy(store.state)
            state.story_opening.update(quest=qid, bits=bits)
            store._commit(state)
            flow.submit(qid)
        import actor_experience_state
        state = copy.deepcopy(store.state)
        actor_experience_state.credit(state, session.role, 128)
        store._commit(state)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (21, 0))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 488))
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 470)
        dungeon, story = session.dungeon, session.calendar.force_quick.story
        career, height = 12, 1000
        thresholds, completed, encounters = xp_thresholds(), list(JIUHUA[:JIUHUA.index(21)]), []
        samples = height_replies = 0

        def sample_player(x, y, z=1000, layer=0):
            nonlocal height, samples
            height = round(z)
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[round(x), round(y), int(height / 2), layer],
                physical_position=[round(x), round(y), round(z)], z_factor=2)))
            samples += 1

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def sample(x, y, layer=0):
            sample_player(x, y, layer=layer)

        def meet(slot, z=1000, *, talk=True):
            world = session.npcs
            world.clock = clock
            point = world.points[str(slot)]
            clock.now += 3
            sample_player(point['x'], point['y'], z, point['layer'])
            for _ in range(3):
                world.poll_replies()
                acknowledge_heights()
            self.assertIn(point['actor'], world.visible, (slot, world.pending))
            if talk:
                self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                              flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        def fight(count, prior, finished, batches):
            self.assertEqual(store.state.story_opening['bits'], prior)
            result = self.clear_dungeon(flow, clock, terrain, sample_player,
                                       acknowledge_heights, count, batches, finished)
            result['map_id'] = dungeon.context['map_id']
            encounters.append(result)
            print(json.dumps(dict(checkpoint=21, encounter=result)), flush=True)

        def cold():
            nonlocal session, store, dungeon, story
            expected = copy.deepcopy(store.state)
            session.close()
            session = connect()
            selected = flow.fixture.select(session, flow.role)
            mid = decode_scene(next(p for p in selected if fixture.op(p) == 0x3fd))['map_id']
            flow.send(0xd47, struct.pack('>III', mid, 0, 0))
            store = flow.store = session.active[2].store
            dungeon, story = session.dungeon, session.calendar.force_quick.story
            session.npcs.clock = dungeon.clock = clock
            self.assertEqual(session.role['actor_id'], flow.role['actor_id'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items',
                         'equipped', 'world_experience', 'powers'):
                self.assertEqual(getattr(store.state, name), getattr(expected, name), name)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

        def reject(qid):
            saved = store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            reward = REWARDS.get(qid)
            previous = copy.deepcopy(store.state)
            flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            self.assertEqual(store.state.wallets['bound_silver'],
                             previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
            before, after = previous.actor_experience, store.state.actor_experience
            earned = lambda value: value['current'] + sum(
                thresholds[career, level] for level in range(1, value['level']))
            self.assertEqual(earned(after) - earned(before), reward['experience'] if reward else 0)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, career) or good['kind'] == 'skill':
                        continue
                    old = [item for item in previous.items if item.template_id == good['id']]
                    new = [item for item in store.state.items if item.template_id == good['id']]
                    count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                    self.assertEqual(count(new) - count(old), good['count'])
                    self.assertTrue(all(bool(item.flags & 1) == bool(good['bound']) for item in new))
            completed.append(qid)
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            print(json.dumps(dict(career=career, completed=qid, next_quest=following,
                level=session.role['level'], silver=store.state.wallets['bound_silver'],
                experience=store.state.actor_experience), ensure_ascii=False), flush=True)

        def talk(qid, index, slot):
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, flow.send(quest.NPC_TALK_REQ,
                struct.pack('>IQi', qid, meet(slot), index))))

        def load(map_id):
            packets = flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
            self.assertEqual(session.npcs.map_id, map_id)
            self.assertTrue(session.scene_ready)
            return packets

        def return_home():
            clock.now += 4
            packets = dungeon.poll_replies()
            if store.state.travel['pending'] is None:
                self.assertIsNotNone(dungeon.return_at)
                clock.now = max(clock.now, dungeon.return_at)
                packets += dungeon.poll_replies()
            self.assertIn(0x3fd, map(fixture.op, packets))
            self.assertEqual(store.state.travel['pending']['scope'], 'instance_exit')
            load(10001)
            self.assertIsNone(store.state.travel['instance'])

        sample(303768, 292887, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(21)
        sample(303768, 292887)
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(21, 22)
        reject(22)
        talk(22, 0, 212)
        commit(22, 8)
        commit(8, 9)

        reject(9)
        sample(295200, 275700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10044)
        fight(37, 0, 1, [26, 3, 7, 1])
        reject(9)
        sample(292121, 266786, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        sample(292121, 266786)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10001)
        commit(9, 10)
        reject(10)
        meet(137)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10045)
        self.assertEqual(dungeon.rows, [])
        meet(211)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        return_home()
        following = SCHOOL_PATHS[career][len(JIUHUA)]
        commit(10, following)
        self.assertEqual(completed, list(JIUHUA))
        _, committed = rows(store.state.story_opening, session.role['level'], clock())
        self.assertEqual(set(committed), set(JIUHUA))
        cold()
        reject(17953)
        import entity_protocol as wire
        from identity_fishing_waters import catalog

        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.assertEqual(store.state.travel['pending']['teleport_id'], 1094)
        load(10091)
        target, = SCHOOL_TARGETS[17953]
        sample_player(target['x'], target['y'], 81513, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(target['x'], target['y'], 81513, target['layer'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17953, 28)
        commit(28, 17954)
        reject(17954)
        origin, = catalog().regions(10091, 80006)
        sample_player(origin['x'], origin['y'], origin['z'], 0)
        self.assertFalse(story.poll())
        sample_player(origin['x'], origin['y'], origin['z'], 1)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        flow.assert_stage_panel(load(13959), 1, (0, 0, 0, 0, 0),
                                slots=(4, 5, 6, 7, 8), join=True)
        dungeon.clock = session.npcs.clock = clock

        def listen(expected):
            event = dungeon.school_event
            packets = dungeon.poll_replies()
            self.assertIn(0x138d, map(fixture.op, packets))
            while event.lines:
                self.assertEqual(store.state.story_opening['bits'], expected)
                clock.now = event.next_line
                point = session.npcs.position
                sample_player(point[0], point[1], point[2] * 2, point[3])
                packets += dungeon.poll_replies()
            clock.now = event.next_line
            point = session.npcs.position
            sample_player(point[0], point[1], point[2] * 2, point[3])
            packets += dungeon.poll_replies()
            return packets

        meet(5, 81513, talk=False)
        sample_player(143081, 261418, 81513, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(143081, 261418, 81513, 1)
        flow.assert_stage_panel(listen(0), 2, (1, 0, 0, 0, 0), slots=(4, 5, 6, 7, 8))
        meet(6, 82616, talk=False)
        sample_player(136591, 268097, 82616, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        sample_player(136591, 268097, 82616, 0)
        flow.assert_stage_panel(dungeon.poll_replies(), 3, (1, 1, 0, 0, 0), slots=(4, 5, 6, 7, 8))
        flow.assert_stage_panel(listen(2), 4, (1, 1, 1, 0, 0), slots=(4, 5, 6, 7, 8))
        dungeon.poll_replies()
        entity = dungeon.school_event.entity
        self.assertEqual((entity.template, entity.instance), (12000099, 40004))
        body = struct.pack('>iQQ', 1, entity.actor, flow.role['actor_id'])
        sample_player(135750, 268626, 82751, 0)
        self.assertIn(0x15f, map(fixture.op, flow.send(wire.ACTIVATE_REQ, body)))
        clock.now += 1.999
        sample_player(135750, 268626, 82751, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        sample_player(135750 + 701, 268626, 82751, 0)
        self.assertIn(0x15f, map(fixture.op, dungeon.poll_replies()))
        clock.now += 2
        sample_player(135750, 268626, 82751, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        flow.send(wire.ACTIVATE_REQ, body)
        clock.now += 2
        sample_player(135750, 268626, 82751, 0)
        collected = dungeon.poll_replies()
        self.assertIn(wire.ACTIVATE_NOTIFY, map(fixture.op, collected))
        flow.assert_stage_panel(collected, 5, (1, 1, 1, 1, 0), slots=(4, 5, 6, 7, 8))
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10091)
        cold()
        sample_player(origin['x'], origin['y'], origin['z'], 1)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        flow.assert_stage_panel(load(13959), 5, (1, 1, 1, 1, 0),
                                slots=(4, 5, 6, 7, 8), join=True)
        dungeon.clock = clock
        self.assertEqual(dungeon.school_event.step, 4)
        meet(6, 82616, talk=False)
        farewell = listen(4)
        flow.assert_stage_panel(farewell, None, (1, 1, 1, 1, 1), slots=(4, 5, 6, 7, 8))
        self.assertIn(0x3fd, map(fixture.op, farewell))
        load(10091)
        commit(17954, 3420)
        self.assertNotIn(3420, REWARDS)
        commit(3420, 17955)
        cold()
        reject(17955)
        _, finished = rows(store.state.story_opening, session.role['level'], clock())
        self.assertEqual(set(finished), set(completed))
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (17955, 0))
        self.assertEqual(session.npcs.map_id, 10091)
        print(json.dumps(dict(career=12, checkpoint=21, fresh=False,
            completed_after_checkpoint=completed[JIUHUA.index(21):],
            next_quest=17955, next_bits=0, map_id=session.npcs.map_id,
            level=session.role['level'], experience=store.state.actor_experience,
            silver=store.state.wallets['bound_silver'], encounters=encounters,
            samples=samples, height_replies=height_replies,
            cold_session_assets=True, original_rewards_once=True,
            client_terrain_verified=False), ensure_ascii=False), flush=True)


    def test_checkpoint17955_completes_flight_parent3421_and_relogin(self):
        import actor_experience_state
        import story_lingyun
        from unittest.mock import patch
        from build_scene_probe import decode_scene
        from identity_fishing_waters import catalog
        from jingmai_protocol import build_xiuwei_sync
        from native_items import EquipmentItem
        from native_purchase_store import PurchaseError
        from story_opening import EVENT_REWARDS, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, SCHOOLS

        flow = opening.OpeningTests()
        flow.setUp()
        temporary_root = flow.fixture.root
        self.addCleanup(lambda: self.assertFalse(temporary_root.exists()))
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages = Clock(), []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))

        def connect():
            session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = session
            flow.fixture.login(session)
            return session

        session = connect()
        self.assertEqual(flow.start(12), 10001)
        store = flow.store
        self.assertTrue(store.path.is_relative_to(temporary_root))
        # 重建已验17955/0及原奖励、技能、公共128经验；不是fresh或上轮原Store。
        initial_silver = store.state.wallets['bound_silver']
        for qid, bits in ((1, 0), (2, 1), (3, 1), (4, 4), (17, 1), (18, 1),
                          (19, 26), (20, 1), (6, 0), (7, 2), (21, 1), (22, 1),
                          (8, 0), (9, 2), (10, 1), (17953, 1), (28, 0), (17954, 5), (3420, 0)):
            state = copy.deepcopy(store.state)
            state.story_opening.update(quest=qid, bits=bits)
            store._commit(state)
            if qid == 17953:
                school = SCHOOLS[12]
                self.assertIn(0x3fd, map(fixture.op, session.travel.story_transfer(school['transfer'], school['destination'])))
                flow.send(0xd47, struct.pack('>III', 10091, 0, 0))
                self.assertEqual(session.npcs.map_id, 10091)
            flow.submit(qid)
        state = copy.deepcopy(store.state)
        actor_experience_state.credit(state, session.role, 128)
        store._commit(state)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (17955, 0))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 828))
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 940)
        self.assertEqual(SCHOOL_PATHS[12][SCHOOL_PATHS[12].index(17955):
                                      SCHOOL_PATHS[12].index(17955) + 4], (17955, 17956, 3421, 25339))
        dungeon, story = session.dungeon, session.calendar.force_quick.story
        height, samples, height_replies, cold_logins = 81513, 0, 0, 0
        completed, flight_credits = [], []

        def sample_player(x, y, z, layer=0):
            nonlocal height, samples
            physical = [round(x), round(y), round(z)]
            height = physical[2]
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[*physical[:2], int(height / 2), layer],
                physical_position=physical, z_factor=2)))
            samples += 1

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def load(mid):
            session.npcs.clock = dungeon.clock = session.travel.clock = clock
            packets = flow.send(0xd47, struct.pack('>III', mid, 0, 0))
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.npcs.map_id, mid)
            return packets

        def cold():
            nonlocal session, store, dungeon, story, cold_logins
            expected = copy.deepcopy(store.state)
            profile_skills = copy.deepcopy(session.profile['skills'])
            session.close()
            session = connect()
            packets = flow.fixture.select(session, flow.role)
            mid = decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))['map_id']
            store = flow.store = session.active[2].store
            dungeon, story = session.dungeon, session.calendar.force_quick.story
            load(mid)
            self.assertEqual(mid, 10091)
            self.assertEqual(session.role['actor_id'], flow.role['actor_id'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped',
                         'world_experience', 'powers', 'skill_books'):
                self.assertEqual(getattr(store.state, name), getattr(expected, name), name)
            self.assertEqual(session.profile['skills'], profile_skills)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            cold_logins += 1

        def reject(qid):
            saved = store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            packets = flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            completed.append(qid)
            return packets

        def meet(slot, *, talk=False):
            world = session.npcs
            point = world.points[str(slot)]
            clock.now += 3
            sample_player(point['x'], point['y'], 70369, point['layer'])
            for _ in range(3):
                world.poll_replies()
                acknowledge_heights()
            self.assertIn(point['actor'], world.visible, (slot, world.pending))
            if talk:
                self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                              flow.send(0xcdc, struct.pack('>Q', point['actor'])))
                self.assertEqual(world.talking, point['actor'])
            return point['actor']

        load(10091)
        cold()
        reject(17955)
        target, = SCHOOL_TARGETS[17955]
        sample_player(target['x'], target['y'], 82616, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(target['x'], target['y'], 82616, target['layer'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17955, 17956)
        reject(17956)
        origin, = catalog().regions(10091, 80008)

        def enter(section, counts):
            sample_player(origin['x'], origin['y'], origin['z'], 0)
            self.assertFalse(story.poll())
            sample_player(origin['x'], origin['y'], origin['z'], 1)
            self.assertIn(0x3fd, map(fixture.op, story.poll()))
            flow.assert_stage_panel(load(13960), section, counts, join=True)
            return dungeon.school_event

        def listen(step):
            event = dungeon.school_event
            packets = dungeon.poll_replies()
            self.assertTrue(event.speaking)
            self.assertIn(0x138d, map(fixture.op, packets))
            while event.lines:
                self.assertEqual(event.step, step)
                clock.now = event.next_line
                point = session.npcs.physical_position
                sample_player(*point, session.npcs.position[3])
                packets += dungeon.poll_replies()
            clock.now = event.next_line
            point = session.npcs.physical_position
            sample_player(*point, session.npcs.position[3])
            return packets + dungeon.poll_replies()

        event = enter(1, (0, 0, 0, 0))
        teacher = meet(5)
        for x, layer in ((164420, 0), (164120, 1)):
            sample_player(x, 273809, 70369, layer)
            dungeon.poll_replies()
            self.assertEqual(event.step, 0)
        sample_player(164419, 273809, 70369)
        flow.assert_stage_panel(dungeon.poll_replies(), 2, (1, 0, 0, 0))
        began = clock()
        taught = listen(1)
        self.assertAlmostEqual(clock() - began, 70)
        for cue in (693834, 785027, 784950, 784977, 785005):
            self.assertIn(event.cue(cue, teacher), taught)
        self.assertIn(1109520, session.profile['skills'])
        flow.assert_stage_panel(taught, 3, (1, 1, 0, 0))
        reject(17956)
        maximum = store.state.powers[1][1]
        original_credit = story_lingyun.credit_flight

        def credit(proposed, status, stage, changes):
            before = proposed.powers[1]
            result = original_credit(proposed, status, stage, changes)
            flight_credits.append(dict(stage=stage, before=before, after=proposed.powers[1]))
            return result

        with (patch.object(story_lingyun, 'credit_flight', side_effect=credit),
              patch.object(session.fashion_summons, 'clock', clock)):
            flow.fly_lesson(12, 164120, 273809, 70369)
        self.assertEqual([row['stage'] for row in flight_credits], [1, 2, 3, 4])
        self.assertEqual([row['before'][0] for row in flight_credits],
                         [maximum - 60, maximum - 160, maximum - 360, max(0, maximum - 580)])
        self.assertEqual(event.step, 3)
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10091)
        cold()
        reject(17956)
        event = enter(4, (1, 1, 1, 0))
        self.assertEqual(event.step, 3)
        teacher = meet(6, talk=True)
        point = session.npcs.physical_position
        sample_player(*point, 0)
        self.assertFalse(dungeon.poll_replies())
        self.assertEqual(event.step, 3)
        sample_player(*point, session.npcs.points['6']['layer'])
        began = clock()
        farewell = listen(3)
        self.assertAlmostEqual(clock() - began, 26)
        for cue, speaker in ((769459, 0), (693973, teacher), (693977, 0),
                             (693980, teacher), (693988, 0), (793005, 0)):
            self.assertIn(event.cue(cue, speaker), farewell)
        flow.assert_stage_panel(farewell, None, (1, 1, 1, 1))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        load(10091)
        before = copy.deepcopy(store.state)
        saved, profile_skills = store.path.read_bytes(), copy.deepcopy(session.profile['skills'])
        deliver = store._deliver

        def short_bag(state, offer, count):
            if offer.template_id == 10517320:
                raise PurchaseError('背包空位不足')
            return deliver(state, offer, count)

        with patch.object(store, '_deliver', short_bag):
            reject(17956)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(session.profile['skills'], profile_skills)
        packets = commit(17956, 3421)
        _, silver, xiuwei, items = EVENT_REWARDS[17956]
        self.assertEqual(store.state.wallets['bound_silver'], before.wallets['bound_silver'] + silver)
        self.assertEqual(store.state.wallets.get('xiuwei', 0), before.wallets.get('xiuwei', 0) + xiuwei)
        self.assertIn(build_xiuwei_sync(before.wallets.get('xiuwei', 0) + xiuwei), packets)
        count = lambda rows: sum(1 if type(item) is EquipmentItem else item.count for item in rows)
        for tid in items:
            old = [item for item in before.items if item.template_id == tid]
            new = [item for item in store.state.items if item.template_id == tid]
            self.assertEqual(count(new) - count(old), 1)
            self.assertTrue(all(item.flags == 1 for item in new))
        before = copy.deepcopy(store.state)
        expected_items = Counter(item.template_id for item in before.items)
        for good in REWARDS[3421]['goods']:
            if good['kind'] == 'equip':
                expected_items[good['id']] += good['count']
        self.assertIn(quest.build_result(quest.ACCEPT_RSP, 25339, 0), commit(3421, 25339))
        self.assertEqual(Counter(item.template_id for item in store.state.items), expected_items)
        for good in REWARDS[3421]['goods']:
            if good['kind'] == 'equip':
                self.assertTrue(any(item.template_id == good['id'] and item.flags == 1
                                    for item in store.state.items), good)
            else:
                self.assertTrue(good['id'] in session.profile['skills'] or good['id'] in session.active[0].groups, good)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 828))
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 8740)
        cold()
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25339, 0))
        print(json.dumps(dict(career=12, checkpoint=17955, fresh=False, next_quest=25339, next_bits=0,
            completed=completed, map_id=session.npcs.map_id, level=session.role['level'],
            experience=store.state.actor_experience, silver=store.state.wallets['bound_silver'],
            xiuwei=store.state.wallets['xiuwei'], powers=store.state.powers,
            flight_credits=flight_credits, original_dialogue_seconds=[70, 26],
            samples=samples, height_replies=height_replies, cold_logins=cold_logins,
            original_rewards_once=True, reward_failure_unchanged=True, combat_targets=0,
            client_terrain_verified=False), ensure_ascii=False), flush=True)



    def test_checkpoint25339_completes_shaolin_parent25111_and_relogin(self):
        import actor_experience_state
        from build_scene_probe import decode_scene
        from identity_fishing_waters import catalog
        from jingmai_protocol import build_xiuwei_sync
        from skill_protocol import decode_learn_all
        from story_opening import REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, SCHOOLS, rows

        flow = opening.OpeningTests()
        flow.setUp()
        temporary_root = flow.fixture.root
        self.addCleanup(lambda: self.assertFalse(temporary_root.exists()))
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages = Clock(), []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))

        def connect():
            session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = session
            flow.fixture.login(session)
            return session

        session = connect()
        self.assertEqual(flow.start(12), 10001)
        store = flow.store
        self.assertTrue(store.path.is_relative_to(temporary_root))
        # 重建第四批已验25339/0、原奖励及技能；不重播旧战斗/轻功，不是fresh或原Store。
        for qid, bits in ((1, 0), (2, 1), (3, 1), (4, 4), (17, 1), (18, 1),
                          (19, 26), (20, 1), (6, 0), (7, 2), (21, 1), (22, 1),
                          (8, 0), (9, 2), (10, 1), (17953, 1), (28, 0), (17954, 5),
                          (3420, 0), (17955, 1), (17956, 4), (3421, 0)):
            state = copy.deepcopy(store.state)
            state.story_opening.update(quest=qid, bits=bits)
            store._commit(state)
            if qid == 17953:
                school = SCHOOLS[12]
                self.assertIn(0x3fd, map(fixture.op,
                    session.travel.story_transfer(school['transfer'], school['destination'])))
                flow.send(0xd47, struct.pack('>III', 10091, 0, 0))
            flow.submit(qid)
        state = copy.deepcopy(store.state)
        actor_experience_state.credit(state, session.role, 128)
        state.powers[1] = (0, state.powers[1][1])
        store._commit(state)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25339, 0))
        self.assertEqual(store.state.wallets['bound_silver'], 1008740)
        self.assertEqual(store.state.wallets['xiuwei'], 1500)
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 828))
        self.assertEqual({kind: tuple(value) for kind, value in store.state.powers.items()},
                         {0: (332, 332), 1: (0, 500), 4: (0, 1000)})
        self.assertEqual(SCHOOL_PATHS[12][SCHOOL_PATHS[12].index(25339):
                                      SCHOOL_PATHS[12].index(25339) + 6],
                         (25339, 25340, 25341, 25342, 25111, 25093))
        quick = session.calendar.force_quick
        epoch = store.state.story_opening['since'] - clock()
        height, samples, height_replies, cold_logins = 49382, 0, 0, 0
        completed = []

        def load(mid):
            session.npcs.clock = session.dungeon.clock = session.travel.clock = clock
            session.calendar.force_quick.clock = lambda: epoch + clock()
            packets = flow.send(0xd47, struct.pack('>III', mid, 0, 0))
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.npcs.map_id, mid)
            return packets

        def sample_player(x, y, z, layer=0):
            nonlocal height, samples
            physical = [round(x), round(y), round(z)]
            height = physical[2]
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[*physical[:2], int(height / 2), layer],
                physical_position=physical, z_factor=2)))
            samples += 1

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def cold(mid):
            nonlocal session, store, quick, cold_logins
            expected = copy.deepcopy(store.state)
            profile_skills = copy.deepcopy(session.profile['skills'])
            learned = decode_learn_all(session.active[0].learn_packet)
            session.close()
            session = connect()
            packets = flow.fixture.select(session, flow.role)
            selected_map = decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))['map_id']
            self.assertEqual(selected_map, mid)
            store = flow.store = session.active[2].store
            quick = session.calendar.force_quick
            load(mid)
            self.assertEqual(session.role['actor_id'], flow.role['actor_id'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped',
                         'world_experience', 'powers', 'skill_books'):
                self.assertEqual(getattr(store.state, name), getattr(expected, name), name)
            self.assertEqual(session.profile['skills'], profile_skills)
            self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            cold_logins += 1

        def reject(qid):
            saved = store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            packets = flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            reject(qid)
            completed.append(qid)
            return packets

        def meet(target):
            world = session.npcs
            point = world.points[str(target['instance'])]
            self.assertEqual((point['template_id'], point['instance_id']),
                             (target['target'], target['instance']))
            clock.now += 3
            sample_player(target['x'], target['y'], height, target['layer'])
            for _ in range(3):
                world.poll_replies()
                acknowledge_heights()
            self.assertIn(point['actor'], world.visible, world.pending)
            self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                          flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        load(10091)
        cold(10091)
        self.assertIn(1109520, session.profile['skills'])
        learned = decode_learn_all(session.active[0].learn_packet)
        baseline = copy.deepcopy(store.state)
        reject(25111)
        self.assertEqual(SCHOOL_TARGETS[25339],
                         [dict(index=0, kind='QRT_WAIT', target=15, second=0)])
        since = store.state.story_opening['since']
        clock.now = since - epoch + 14.999
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(25339)
        clock.now = since - epoch + 15
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        commit(25339, 25340)
        reject(25340)
        self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
        self.assertEqual(store.state.travel['pending']['teleport_id'], 1034)
        self.assertFalse(session.scene_ready)
        reject(25340)
        load(10034)
        reject(25340)
        gate, = catalog().regions(10034, 80037)
        sample_player(gate['x'], gate['y'], gate['z'], 1)
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(25340)
        sample_player(gate['x'] + gate['radius'], gate['y'], gate['z'])
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(gate['x'], gate['y'], gate['z'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        commit(25340, 25341)
        for qid, following in ((25341, 25342), (25342, 25111)):
            reject(qid)
            target, = SCHOOL_TARGETS[qid]
            self.assertEqual(target['kind'], 'QRT_NPC_TALK')
            npc = meet(target)
            reject(qid)
            packets = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.assertEqual(store.state.story_opening['bits'], 1)
            saved = store.path.read_bytes()
            duplicate = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, duplicate))
            self.assertEqual(store.path.read_bytes(), saved)
            commit(qid, following)
        cold(10034)
        self.assertEqual(SCHOOL_TARGETS[25111], [])
        self.assertEqual(REWARDS[25111],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        self.assertEqual(store.state.wallets, baseline.wallets)
        packets = commit(25111, 25093)
        wallets = copy.deepcopy(baseline.wallets)
        wallets['bound_silver'] += 1600000
        wallets['xiuwei'] += 130000
        self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
        self.assertEqual(store.state.wallets, wallets)
        self.assertEqual(store.state.story_opening['route'], 12)
        held, done = rows(store.state.story_opening, session.role['level'], quick.clock())
        self.assertIn(25111, done)
        self.assertNotIn(25109, done)
        self.assertIn(25093, {row.quest_id for row in held})
        for name in ('actor_experience', 'items', 'equipped', 'world_experience', 'powers', 'skill_books'):
            self.assertEqual(getattr(store.state, name), getattr(baseline, name), name)
        self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
        cold(10034)
        self.assertEqual(completed, [25339, 25340, 25341, 25342, 25111])
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25093, 0))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 828))
        print(json.dumps(dict(career=12, checkpoint=25339, fresh=False, next_quest=25093, next_bits=0,
            completed=completed, map_id=session.npcs.map_id, level=session.role['level'],
            experience=store.state.actor_experience, silver=store.state.wallets['bound_silver'],
            xiuwei=store.state.wallets['xiuwei'], powers=store.state.powers,
            original_wait_seconds=15, samples=samples, height_replies=height_replies,
            cold_logins=cold_logins, original_rewards_once=True, combat_targets=0,
            skill_inputs=0, player_deaths=0, client_terrain_verified=False), ensure_ascii=False), flush=True)



    def test_checkpoint25093_completes_shaolin_parents_to_level100_gate_and_relogin(self):
        from build_scene_probe import decode_scene
        from jingmai_protocol import build_xiuwei_sync
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from skill_protocol import decode_learn_all
        from story_opening import EVENT_REWARDS, PAID, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, rows
        from story_places import SNOWBOUND_TEMPLE
        from story_skill_rewards import grant
        from story_snowbound_temple import SnowboundTemple

        flow = opening.OpeningTests()
        flow.setUp()
        temporary_root = flow.fixture.root
        self.addCleanup(lambda: self.assertFalse(temporary_root.exists()))
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages, requests = Clock(), [], Counter()
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))
        raw_send = flow.send

        def send(mid, body):
            requests[mid] += 1
            return raw_send(mid, body)

        flow.send = send

        def connect():
            session = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = session
            flow.fixture.login(session)
            return session

        session = connect()
        self.assertEqual(flow.start(12), 10001)
        store = flow.store
        self.assertTrue(store.path.is_relative_to(temporary_root))
        # 按已验来源直接重建25093/0；不重播入少林前缀，不是fresh或上轮原Store。
        prior = SCHOOL_PATHS[12][:SCHOOL_PATHS[12].index(25093)]
        state = copy.deepcopy(store.state)
        state.story_opening = dict(quest=25093, bits=0, route=12,
            since=int(session.calendar.force_quick.clock()),
            receipt=['a' * 32 + '.' + format(qid, '064x') for qid in prior if qid in PAID])
        state.actor_experience = dict(level=1, current=828, extra=0, extra_ratio=0)
        for qid in prior:
            if qid in REWARDS:
                reward = REWARDS[qid]
                state.wallets['bound_silver'] += reward['silver']
                if reward.get('xiuwei'):
                    state.wallets['xiuwei'] = state.wallets.get('xiuwei', 0) + reward['xiuwei']
                grant(state, qid, 12, 1)
                for good in reward['goods']:
                    if good['career'] not in (None, 12) or good['kind'] == 'skill':
                        continue
                    offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                    store._offer(offer)
                    store._deliver(state, offer, 1)
            if qid in EVENT_REWARDS:
                event, silver, xiuwei, items = EVENT_REWARDS[qid]
                state.wallets['bound_silver'] += silver
                state.wallets['xiuwei'] = state.wallets.get('xiuwei', 0) + xiuwei
                for tid in items:
                    offer = Offer(f'story.{event}', tid, 1, 'points', 0, 1)
                    store._offer(offer)
                    store._deliver(state, offer, 1)
        state.powers = {0: (332, 332), 1: (0, 500), 4: (0, 1000)}
        store._commit(state)
        quick = session.calendar.force_quick
        epoch = state.story_opening['since'] - clock()
        samples, height_replies, cold_logins, height = 0, 0, 0, 49382
        completed, dialogue_seconds = [], []
        assets = ('actor_experience', 'items', 'equipped', 'world_experience', 'powers', 'skill_books')

        def load(mid):
            session.npcs.clock = session.dungeon.clock = session.travel.clock = clock
            session.calendar.force_quick.clock = lambda: epoch + clock()
            messages[:] = []
            packets = send(0xd47, struct.pack('>III', mid, 0, 0))
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.npcs.map_id, mid)
            return packets

        def sample_player(x, y, z=None, layer=0):
            nonlocal height, samples
            physical = [round(x), round(y), height if z is None else round(z)]
            height = physical[2]
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[*physical[:2], int(height / 2), layer],
                physical_position=physical, z_factor=2)))
            samples += 1

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def visible():
            for _ in range(3):
                session.npcs.poll_replies()
                acknowledge_heights()

        def meet(slot, functions=()):
            world = session.npcs
            point = world.points[str(slot)]
            clock.now += 3
            sample_player(point['x'], point['y'], point['position'].get('z', height), point['layer'])
            visible()
            self.assertIn(point['actor'], world.visible, (slot, world.pending))
            self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                          send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        def cold(mid):
            nonlocal session, store, quick, cold_logins
            expected = copy.deepcopy(store.state)
            profile = copy.deepcopy(session.profile)
            learned = decode_learn_all(session.active[0].learn_packet)
            session.close()
            session = connect()
            packets = flow.fixture.select(session, flow.role)
            selected_map = decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))['map_id']
            self.assertEqual(selected_map, mid)
            store = flow.store = session.active[2].store
            quick = session.calendar.force_quick
            load(mid)
            self.assertEqual(session.role['actor_id'], flow.role['actor_id'])
            self.assertEqual(session.role['level'], 1)
            for name in ('story_opening', 'wallets', *assets):
                self.assertEqual(getattr(store.state, name), getattr(expected, name), name)
            self.assertEqual(session.profile['skills'], profile['skills'])
            self.assertEqual(session.profile['fight'], profile['fight'])
            self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            cold_logins += 1

        def reject(qid):
            before, saved = copy.deepcopy(store.state), store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.state, before)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            before = copy.deepcopy(store.state)
            packets = flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            wallets = copy.deepcopy(before.wallets)
            if qid in (25093, 25094, 25095, 25096):
                self.assertEqual(REWARDS[qid],
                    dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
                wallets['bound_silver'] += 1600000
                wallets['xiuwei'] += 130000
                self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
            self.assertEqual(store.state.wallets, wallets)
            for name in assets:
                self.assertEqual(getattr(store.state, name), getattr(before, name), name)
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            completed.append(qid)
            return packets

        def talk(qid):
            reject(qid)
            target, = SCHOOL_TARGETS[qid]
            self.assertEqual(target['kind'], 'QRT_NPC_TALK')
            npc = meet(target['instance'])
            point = session.npcs.points[str(target['instance'])]
            self.assertEqual(point['template_id'], target['target'])
            reject(qid)
            packets = send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.assertEqual(store.state.story_opening['bits'], 1)
            saved = store.path.read_bytes()
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op,
                send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))))
            self.assertEqual(store.path.read_bytes(), saved)

        self.assertIn(0x3fd, map(fixture.op,
            session.travel.story_transfer(1034, transfer_location(tables()[1][1034]))))
        load(10034)
        # 首次冷加载安装重建来源对应的完整技能投影，再建立在线比较基线。
        session.close()
        session = connect()
        packets = flow.fixture.select(session, flow.role)
        self.assertEqual(decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))['map_id'], 10034)
        store = flow.store = session.active[2].store
        quick = session.calendar.force_quick
        load(10034)
        cold_logins += 1
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25093, 0))
        self.assertEqual((store.state.wallets['bound_silver'], store.state.wallets['xiuwei']), (2608740, 131500))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 828))
        self.assertEqual(store.state.powers, {0: (332, 332), 1: (0, 500), 4: (0, 1000)})
        self.assertIn(1109520, session.profile['skills'])
        baseline = copy.deepcopy(store.state)
        learned = decode_learn_all(session.active[0].learn_packet)
        held, done = rows(store.state.story_opening, 1, quick.clock())
        self.assertIn(25111, done)
        self.assertNotIn(25109, done)
        self.assertIn(25093, {row.quest_id for row in held})
        for qid, following in ((25093, 25094), (25094, 25260)):
            talk(qid)
            commit(qid, following)
            cold(10034)
        reject(25095)
        for qid, following in ((25260, 25261), (25261, 25262), (25262, 25095)):
            if qid == 25261:
                target, = SCHOOL_TARGETS[qid]
                token = quick.story.transfer_token(store.state.story_opening)
                npc = meet(target['instance'])
                before = copy.deepcopy(store.state)
                self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op,
                    send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))))
                self.assertEqual(store.state, before)
                reject(qid)
                self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
                pending = copy.deepcopy(store.state.travel['pending'])
                self.assertEqual((pending['teleport_id'], pending['token']), (2013004, token))
                self.assertEqual(pending['costs'], {})
                self.assertEqual(send(0xd47, struct.pack('>III', 10091, 0, 0)), [])
                self.assertEqual(store.state.travel['pending'], pending)
                reject(qid)
                load(10034)
                self.assertEqual(store.state.travel['history'][token], 'complete')
                cold(10034)
                self.assertEqual(store.state.travel['history'][token], 'complete')
            talk(qid)
            commit(qid, following)
        commit(25095, 25265)
        cold(10034)
        reject(25096)
        talk(25265)
        commit(25265, 25266)
        self.assertEqual(SCHOOL_TARGETS[25266],
                         [dict(index=1, kind='QRT_COMPLETE_EVENT', target=18527, second=0)])
        self.assertEqual((SNOWBOUND_TEMPLE.quest, SNOWBOUND_TEMPLE.plane,
                          SNOWBOUND_TEMPLE.event, SNOWBOUND_TEMPLE.done), (25266, 517227, 18527, 2))
        reject(25266)
        for step, center, lines, duration in (
                (0, (105009, 118641), SnowboundTemple.approach, 17),
                (1, (63007, 94081), SnowboundTemple.assembly, 166)):
            guide = meet(121, (2013019000,))
            self.assertNotIn(0x3fd, map(fixture.op, quick.story.poll()))
            self.assertIn(0x3fd, map(fixture.op,
                send(0x151a, struct.pack('>QiI', guide, 2013019004, 0))))
            packets = load(13827)
            dungeon, event = session.dungeon, session.dungeon.school_event
            self.assertIsInstance(event, SnowboundTemple)
            self.assertEqual((event.step, dungeon.rows), (step, []))
            self.assertIn(event.cue(651435), packets)
            clock.now = event.intro_until - .001
            sample_player(*center)
            visible()
            dungeon.poll_replies()
            self.assertFalse(event.lines)
            clock.now = event.intro_until
            sample_player(center[0] + 300, center[1])
            dungeon.poll_replies()
            self.assertFalse(event.lines)
            self.assertEqual(event.step, step)
            sample_player(*center)
            visible()
            started = clock()
            packets = dungeon.poll_replies()
            expected = [event.cue(cue, session.npcs.points[str(slot)]['actor'] if slot else 0)
                        for _, cue, slot in lines]
            self.assertIn(expected[0], packets)
            while event.lines:
                clock.now = event.next_line
                sample_player(*center)
                packets += dungeon.poll_replies()
            self.assertEqual([packet for packet in packets if packet in expected], expected)
            self.assertEqual(event.next_line - started, duration)
            clock.now = event.next_line - .001
            sample_player(*center)
            dungeon.poll_replies()
            self.assertEqual(event.step, step)
            clock.now = event.next_line
            sample_player(*center)
            dungeon.poll_replies()
            self.assertEqual(event.step, step + 1)
            self.assertEqual(store.state.travel['instance']['phase'], 'complete' if step else 'active')
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            dialogue_seconds.append(duration)
            if step == 0:
                packets = send(0x4e2f, struct.pack('>i', 0))
                self.assertIn(event.cue(648909), packets)
                self.assertIn(0x3fd, map(fixture.op, packets))
                load(10034)
                cold(10034)
                self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25266, 1))
                reject(25266)
            else:
                self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
                load(10034)
        commit(25266, 25096)
        commit(25096, 25098)
        cold(10034)
        self.assertEqual(SCHOOL_TARGETS[25098],
                         [dict(index=0, kind='QRT_LEVEL_UP', target=100, second=0)])
        self.assertEqual((session.role['level'], store.state.story_opening['quest'],
                          store.state.story_opening['bits']), (1, 25098, 0))
        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        for qid in completed + [25098]:
            reject(qid)
        clock.now += 86400
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        reject(25098)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        cold(10034)
        reject(25098)
        self.assertEqual((store.state.wallets['bound_silver'], store.state.wallets['xiuwei']), (9008740, 651500))
        for name in assets:
            self.assertEqual(getattr(store.state, name), getattr(baseline, name), name)
        self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
        self.assertEqual(store.state.story_opening['route'], 12)
        held, done = rows(store.state.story_opening, 1, quick.clock())
        self.assertTrue({25111, 25093, 25094, 25260, 25261, 25262, 25095, 25265, 25266, 25096} <= set(done))
        self.assertNotIn(25109, done)
        self.assertNotIn(25098, done)
        self.assertIn(25098, {row.quest_id for row in held})
        self.assertEqual(completed, [25093, 25094, 25260, 25261, 25262, 25095, 25265, 25266, 25096])
        self.assertEqual(requests[0x172], 0)
        print(json.dumps(dict(career=12, checkpoint=25093, fresh=False, next_quest=25098, next_bits=0,
            completed=completed, map_id=session.npcs.map_id, level=session.role['level'],
            experience=store.state.actor_experience, silver=store.state.wallets['bound_silver'],
            xiuwei=store.state.wallets['xiuwei'], powers=store.state.powers,
            original_intro_seconds=6, original_dialogue_seconds=dialogue_seconds,
            samples=samples, height_replies=height_replies, cold_logins=cold_logins,
            original_rewards_once=True, combat_targets=0, skill_inputs=requests[0x172], player_deaths=0,
            original_level_gate=100, level_gate_rejected=True, client_terrain_verified=False), ensure_ascii=False), flush=True)


    def test_fresh_character_continuous_offline_implementation_to_level100_gate_and_relogin(self):
        """同新角色同Store连续验证既有离线实现；不证明10200原服务端成功图恢复。"""
        import shutil
        import time
        from unittest.mock import patch
        from build_scene_probe import decode_scene
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from jingmai_protocol import build_xiuwei_sync
        from native_basic_attacks import ROOTS
        from native_items import EquipmentItem
        from native_purchase_store import PurchaseError
        from skill_protocol import decode_learn_all
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import EVENT_REWARDS, JIUHUA, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, rows
        from story_places import SNOWBOUND_TEMPLE
        from story_snowbound_temple import SnowboundTemple
        import story_lingyun
        import actor_experience_state
        import entity_protocol as wire
        from intro_protocol import build_generic_event

        flow = opening.OpeningTests()
        flow.setUp()
        temporary_root = flow.fixture.root
        self.addCleanup(lambda: self.assertFalse(temporary_root.exists()))
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        temporary_root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        flow.session.close()
        clock, messages, requests = Clock(), [], Counter()
        epoch = int(time.time()) - clock()
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        emit = lambda *args, **kwargs: flow.fixture.events.append((args, kwargs))
        execution_started = time.perf_counter()
        raw_send = flow.send

        def send(mid, body):
            requests[mid] += 1
            return raw_send(mid, body)

        flow.send = send

        def connect():
            connected = create_career_handlers(fixture.CANDIDATE, emit, terrain=terrain,
                partner_record_projection=fixture.partner_record_projection)[0]
            flow.session = flow.fixture.session = connected
            flow.fixture.login(connected)
            return connected

        session = connect()
        baseline_actors = {role['actor_id'] for role in session.roles.roles}
        self.assertEqual(flow.start(12), 10001)
        new_actor = flow.role['actor_id']
        self.assertNotIn(new_actor, baseline_actors)
        self.assertEqual({role['actor_id'] for role in session.roles.roles}, baseline_actors | {new_actor})
        store = flow.store
        original_path = store.path
        self.assertTrue(original_path.is_relative_to(temporary_root))
        self.assertEqual((session.role['career'], session.role['level']), (12, 1))
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (31, 0))
        initial_silver = store.state.wallets['bound_silver']
        career, height = 12, 1000
        samples = height_replies = cold_logins = 0
        completed, encounters, flight_credits, dialogue_seconds = [], [], [], []
        bamboo_returns = []
        thresholds = xp_thresholds()
        assets = ('actor_experience', 'items', 'equipped', 'world_experience', 'powers', 'skill_books')
        dungeon = session.dungeon
        quick = session.calendar.force_quick
        story = quick.story

        def bind():
            nonlocal dungeon, quick, story
            dungeon = session.dungeon
            quick = session.calendar.force_quick
            story = quick.story
            session.npcs.clock = dungeon.clock = session.travel.clock = clock
            skills = session.active[0]
            skills.clock = skills.entry_skills.clock = session.fashion_summons.clock = clock
            session.world_mobs.clock = clock
            session.calendar.force.clock = quick.clock = lambda: epoch + clock()

        def load(mid):
            bind()
            messages.clear()
            packets = send(0xd47, struct.pack('>III', mid, 0, 0))
            bind()
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.npcs.map_id, mid)
            return packets

        def sample_player(x, y, z=None, layer=0):
            nonlocal height, samples
            height = height if z is None else round(z)
            physical = [round(x), round(y), height]
            self.assertTrue(terrain.receive(dict(terrain.context, kind='npc_player_sample',
                position=[*physical[:2], int(height / 2), layer],
                physical_position=physical, z_factor=2)))
            samples += 1

        def sample(x, y, layer=0):
            sample_player(x, y, layer=layer)

        def acknowledge_heights():
            nonlocal height_replies
            pending, messages[:] = messages[:], []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                reply = copy.deepcopy(message['payload'])
                self.assertEqual(reply['scene'], terrain.context['scene'])
                reply['kind'] = 'npc_height_result'
                for point in reply['points']:
                    point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                self.assertTrue(terrain.receive(reply))
                height_replies += 1

        def visible():
            for _ in range(3):
                session.npcs.poll_replies()
                acknowledge_heights()

        def meet(slot, z=None, *, talk=True, functions=()):
            point = session.npcs.points[str(slot)]
            clock.now += 3
            physical_z = point['position'].get('z', height) if point.get('fixed_height') else height
            sample_player(point['x'], point['y'], physical_z if z is None else z, point['layer'])
            visible()
            self.assertIn(point['actor'], session.npcs.visible, (slot, session.npcs.pending))
            if talk:
                self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                              send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        def talk(qid, index=None, slot=None):
            target = None if slot is not None else SCHOOL_TARGETS[qid][0]
            if target is not None:
                index, slot = target['index'], target['instance']
                self.assertEqual(target['kind'], 'QRT_NPC_TALK')
            npc = meet(slot)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op,
                send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, index))))

        def reject(qid):
            before, saved = copy.deepcopy(store.state), store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.state, before)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            self.assertEqual(store.state.story_opening['quest'], qid)
            before = copy.deepcopy(store.state)
            before_experience = actor_experience_state.view(before, session.role)
            reward = REWARDS.get(qid)
            packets = flow.submit(qid)
            bind()
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            wallets = copy.deepcopy(before.wallets)
            if reward:
                wallets['bound_silver'] += reward['silver']
                if reward.get('xiuwei'):
                    wallets['xiuwei'] = wallets.get('xiuwei', 0) + reward['xiuwei']
                earned = lambda value: value['current'] + sum(
                    thresholds[career, level] for level in range(1, value['level']))
                self.assertEqual(earned(actor_experience_state.view(store.state, session.role)) - earned(before_experience),
                                 reward['experience'])
                for good in reward['goods']:
                    if good['career'] not in (None, career):
                        continue
                    if good['kind'] == 'skill':
                        self.assertTrue(good['id'] in session.profile['skills'] or
                                        good['id'] in session.active[0].groups, good)
                        continue
                    count = lambda items: sum(1 if type(item) is EquipmentItem else item.count
                                              for item in items if item.template_id == good['id'])
                    self.assertEqual(count(store.state.items) - count(before.items), good['count'])
            if qid in EVENT_REWARDS:
                _, silver, xiuwei, _ = EVENT_REWARDS[qid]
                wallets['bound_silver'] += silver
                wallets['xiuwei'] = wallets.get('xiuwei', 0) + xiuwei
            self.assertEqual(store.state.wallets, wallets)
            completed.append(qid)
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, new_actor, store.policies).state, store.state)
            print(json.dumps(dict(continuous_offline_implementation=True, completed=qid,
                next_quest=following, level=session.role['level'], powers=store.state.powers,
                silver=store.state.wallets['bound_silver'], experience=store.state.actor_experience,
                elapsed=round(time.perf_counter() - execution_started, 3)), ensure_ascii=False), flush=True)
            return packets

        def cold(mid=None):
            nonlocal session, store, cold_logins
            expected = copy.deepcopy(store.state)
            profile = copy.deepcopy(session.profile)
            expected_level = session.role['level']
            learned = decode_learn_all(session.active[0].learn_packet)
            expected_map = session.npcs.map_id if mid is None else mid
            session.close()
            session = connect()
            selected = flow.fixture.select(session, flow.role)
            selected_map = decode_scene(next(p for p in selected if fixture.op(p) == 0x3fd))['map_id']
            self.assertEqual(selected_map, expected_map)
            store = flow.store = session.active[2].store
            self.assertEqual(store.path, original_path)
            load(selected_map)
            self.assertEqual(session.role['actor_id'], new_actor)
            self.assertEqual(session.role['level'], expected_level)
            self.assertEqual({role['actor_id'] for role in session.roles.roles}, baseline_actors | {new_actor})
            for field in ('story_opening', 'wallets', *assets):
                self.assertEqual(getattr(store.state, field), getattr(expected, field), field)
            self.assertEqual(session.profile['skills'], profile['skills'])
            self.assertEqual(session.profile['fight'], profile['fight'])
            self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
            self.assertEqual(PurchaseStore(store.path, new_actor, store.policies).state, store.state)
            cold_logins += 1

        def fight(count, prior, finished, batches):
            self.assertEqual(store.state.story_opening['bits'], prior)
            bind()
            original_poll = dungeon.poll_replies

            def observe_poll():
                packets = original_poll()
                if build_generic_event(0, 10200, 187101) in packets:
                    self.assertEqual(dungeon.return_at - clock(), 6)
                    bamboo_returns.append((clock(), dungeon.return_at))
                return packets

            with patch.object(dungeon, 'poll_replies', side_effect=observe_poll):
                result = self.clear_dungeon(flow, clock, terrain, sample_player,
                                           acknowledge_heights, count, batches, finished)
            result['map_id'] = dungeon.context['map_id']
            encounters.append(result)
            print(json.dumps(dict(continuous_offline_implementation=True, encounter=result,
                elapsed=round(time.perf_counter() - execution_started, 3)), ensure_ascii=False), flush=True)

        def return_home():
            clock.now += 4
            packets = dungeon.poll_replies()
            if store.state.travel['pending'] is None:
                self.assertIsNotNone(dungeon.return_at)
                clock.now = max(clock.now, dungeon.return_at)
                packets += dungeon.poll_replies()
            self.assertIn(0x3fd, map(fixture.op, packets))
            self.assertEqual(store.state.travel['pending']['scope'], 'instance_exit')
            load(10001)
            self.assertIsNone(store.state.travel['instance'])

        bind()
        reject(31)
        reject(32)
        talk(31, 0, 927)
        commit(31, 32)
        cold(10001)
        talk(32, 1, 136)
        reject(32)
        talk(32, 2, 143)
        commit(32, 1)
        commit(1, 2)
        self.assertEqual(store.state.actor_experience['current'], 15)
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 20)
        reject(2)
        guide = meet(117)
        self.assertIn(0x3fd, map(fixture.op,
            send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
        load(10042)
        self.assertEqual((dungeon.context['plane_id'], dungeon.context['map_id']), (10101, 10042))
        # 39敌死亡事务、187101与六秒返程是既有离线实现，不是原服务端成功图证据。
        fight(39, 0, 1, [24, 1, 12, 1, 1])
        self.assertEqual(len(bamboo_returns), 1)
        began, deadline = bamboo_returns[0]
        self.assertEqual(deadline - began, 6)
        self.assertEqual(dungeon.return_at, deadline)
        self.assertLess(clock(), deadline)
        clock.now = deadline - 0.001
        self.assertNotIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        clock.now = dungeon.return_at
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        load(10001)
        commit(2, 3)
        talk(3, 0, 146)
        commit(3, 4)
        sample_player(270300, 329300, 1000)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10041)
        meet(238)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        fight(26, 1, 2, [10, 8, 1, 6, 1])
        meet(237)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        sample_player(289904, 311970, 10802)
        self.assertTrue(dungeon.water_poll())
        self.assertEqual(store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(fixture.op, dungeon.water_poll()))
        load(10001)
        commit(4, 17)

        reject(17)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            sample(x, y, layer)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(287904, 309970)
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17, 18)
        reject(18)
        talk(18, 1, 133)
        commit(18, 19)
        reject(19)

        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        mobs.terrain, mobs.clock = terrain, clock
        public_deaths, public_counts, public_casts = set(), {20101023: 0, 20101024: 0}, 0

        def record_public_deaths():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in public_counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                if token in public_deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                public_deaths.add(token)
                public_counts[mob['template_id']] += 1
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, public_counts[20101023]) * 9 + min(8, public_counts[20101024]))

        sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
            acknowledge_heights()
        initial_batch = {actor for actor in mobs.visible
                         if mobs.state['mobs'][actor]['template_id'] in public_counts}
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(sum(mobs.state['mobs'][actor]['template_id'] == template
                                        for actor in initial_batch), required)
        skills = session.active[0]
        with (patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock),
              patch.object(session.fashion_summons, 'clock', clock)):
            for template, required in ((20101023, 2), (20101024, 8)):
                while public_counts[template] < required:
                    reject(19)
                    candidates = [mob for actor, mob in mobs.state['mobs'].items()
                                  if actor in initial_batch and mob['alive'] and mob['template_id'] == template]
                    self.assertTrue(candidates, (career, template, public_counts))
                    mob = min(candidates, key=lambda item: item['point_id'])
                    actor = mob['actor']
                    token = f"{mobs.scene}:{actor}:{mob['generation']}"
                    x, y, z, layer = mob['physical_position']
                    sample_player(x - 40, y, z, layer)
                    for _ in range(3):
                        mobs.poll_replies()
                        acknowledge_heights()
                    for _ in range(360):
                        sample_player(x - 40, y, z, layer)
                        public_casts += 1
                        session.handle_request(0x172, request(ROOTS[career], 30000 + public_casts,
                                                             actor, actor=flow.role['actor_id']))
                        record_public_deaths()
                        for _ in range(14):
                            clock.now += .1
                            sample_player(x - 40, y, z, layer)
                            mobs.accepted(skills.poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            acknowledge_heights()
                            record_public_deaths()
                        if token in public_deaths or public_counts[template] >= required:
                            break
                    self.assertTrue(token in public_deaths or public_counts[template] >= required,
                                    (career, mob['point_id'], public_counts, skills.entry_skills.last_result))
                    saved = copy.deepcopy(store.state.story_opening)
                    mobs.accepted([])
                    mobs.poll_replies()
                    acknowledge_heights()
                    self.assertEqual(store.state.story_opening, saved)
                    session.world_experience.settle()
        self.assertGreaterEqual(len(public_deaths), 10)
        self.assertEqual(store.state.story_opening['bits'], 26)
        self.assertEqual(session.world_experience.settle(), [])
        commit(19, 20)
        reject(20)
        talk(20, 4, 134)
        commit(20, 6)
        commit(6, 7)

        reject(7)
        sample(303400, 298700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10043)
        sample(303788, 298754, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303788, 298754)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        fight(9, 1, 2, [8, 1])
        reject(7)
        return_home()
        commit(7, 21)
        cold()
        reject(21)

        sample(303768, 292887, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(21)
        sample(303768, 292887)
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(21, 22)
        reject(22)
        talk(22, 0, 212)
        commit(22, 8)
        commit(8, 9)

        reject(9)
        sample(295200, 275700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10044)
        fight(37, 0, 1, [26, 3, 7, 1])
        reject(9)
        sample(292121, 266786, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        sample(292121, 266786)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10001)
        commit(9, 10)
        reject(10)
        meet(137)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        load(10045)
        self.assertEqual(dungeon.rows, [])
        meet(211)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        return_home()
        following = SCHOOL_PATHS[career][len(JIUHUA)]
        commit(10, following)
        self.assertEqual(completed, list(JIUHUA))
        _, committed = rows(store.state.story_opening, session.role['level'], quick.clock())
        self.assertEqual(set(committed), set(JIUHUA))
        cold()
        reject(17953)

        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.assertEqual(store.state.travel['pending']['teleport_id'], 1094)
        load(10091)
        target, = SCHOOL_TARGETS[17953]
        sample_player(target['x'], target['y'], 81513, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(target['x'], target['y'], 81513, target['layer'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17953, 28)
        commit(28, 17954)
        reject(17954)
        origin, = catalog().regions(10091, 80006)
        sample_player(origin['x'], origin['y'], origin['z'], 0)
        self.assertFalse(story.poll())
        sample_player(origin['x'], origin['y'], origin['z'], 1)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        flow.assert_stage_panel(load(13959), 1, (0, 0, 0, 0, 0),
                                slots=(4, 5, 6, 7, 8), join=True)
        dungeon.clock = session.npcs.clock = clock

        def listen(expected):
            event = dungeon.school_event
            packets = dungeon.poll_replies()
            self.assertIn(0x138d, map(fixture.op, packets))
            while event.lines:
                self.assertEqual(store.state.story_opening['bits'], expected)
                clock.now = event.next_line
                point = session.npcs.position
                sample_player(point[0], point[1], point[2] * 2, point[3])
                packets += dungeon.poll_replies()
            clock.now = event.next_line
            point = session.npcs.position
            sample_player(point[0], point[1], point[2] * 2, point[3])
            packets += dungeon.poll_replies()
            return packets

        meet(5, 81513, talk=False)
        sample_player(143081, 261418, 81513, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(143081, 261418, 81513, 1)
        flow.assert_stage_panel(listen(0), 2, (1, 0, 0, 0, 0), slots=(4, 5, 6, 7, 8))
        meet(6, 82616, talk=False)
        sample_player(136591, 268097, 82616, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        sample_player(136591, 268097, 82616, 0)
        flow.assert_stage_panel(dungeon.poll_replies(), 3, (1, 1, 0, 0, 0), slots=(4, 5, 6, 7, 8))
        flow.assert_stage_panel(listen(2), 4, (1, 1, 1, 0, 0), slots=(4, 5, 6, 7, 8))
        dungeon.poll_replies()
        entity = dungeon.school_event.entity
        self.assertEqual((entity.template, entity.instance), (12000099, 40004))
        body = struct.pack('>iQQ', 1, entity.actor, flow.role['actor_id'])
        sample_player(135750, 268626, 82751, 0)
        self.assertIn(0x15f, map(fixture.op, flow.send(wire.ACTIVATE_REQ, body)))
        clock.now += 1.999
        sample_player(135750, 268626, 82751, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        sample_player(135750 + 701, 268626, 82751, 0)
        self.assertIn(0x15f, map(fixture.op, dungeon.poll_replies()))
        clock.now += 2
        sample_player(135750, 268626, 82751, 0)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        flow.send(wire.ACTIVATE_REQ, body)
        clock.now += 2
        sample_player(135750, 268626, 82751, 0)
        collected = dungeon.poll_replies()
        self.assertIn(wire.ACTIVATE_NOTIFY, map(fixture.op, collected))
        flow.assert_stage_panel(collected, 5, (1, 1, 1, 1, 0), slots=(4, 5, 6, 7, 8))
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10091)
        cold()
        sample_player(origin['x'], origin['y'], origin['z'], 1)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        flow.assert_stage_panel(load(13959), 5, (1, 1, 1, 1, 0),
                                slots=(4, 5, 6, 7, 8), join=True)
        dungeon.clock = clock
        self.assertEqual(dungeon.school_event.step, 4)
        meet(6, 82616, talk=False)
        farewell = listen(4)
        flow.assert_stage_panel(farewell, None, (1, 1, 1, 1, 1), slots=(4, 5, 6, 7, 8))
        self.assertIn(0x3fd, map(fixture.op, farewell))
        load(10091)
        commit(17954, 3420)
        self.assertNotIn(3420, REWARDS)
        commit(3420, 17955)
        cold()
        reject(17955)
        target, = SCHOOL_TARGETS[17955]
        sample_player(target['x'], target['y'], 82616, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(target['x'], target['y'], 82616, target['layer'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(17955, 17956)
        reject(17956)
        origin, = catalog().regions(10091, 80008)

        def enter(section, counts):
            sample_player(origin['x'], origin['y'], origin['z'], 0)
            self.assertFalse(story.poll())
            sample_player(origin['x'], origin['y'], origin['z'], 1)
            self.assertIn(0x3fd, map(fixture.op, story.poll()))
            flow.assert_stage_panel(load(13960), section, counts, join=True)
            return dungeon.school_event

        def listen(step):
            event = dungeon.school_event
            packets = dungeon.poll_replies()
            self.assertTrue(event.speaking)
            self.assertIn(0x138d, map(fixture.op, packets))
            while event.lines:
                self.assertEqual(event.step, step)
                clock.now = event.next_line
                point = session.npcs.physical_position
                sample_player(*point, session.npcs.position[3])
                packets += dungeon.poll_replies()
            clock.now = event.next_line
            point = session.npcs.physical_position
            sample_player(*point, session.npcs.position[3])
            return packets + dungeon.poll_replies()

        event = enter(1, (0, 0, 0, 0))
        teacher = meet(5, 70369)
        for x, layer in ((164420, 0), (164120, 1)):
            sample_player(x, 273809, 70369, layer)
            dungeon.poll_replies()
            self.assertEqual(event.step, 0)
        sample_player(164419, 273809, 70369)
        flow.assert_stage_panel(dungeon.poll_replies(), 2, (1, 0, 0, 0))
        began = clock()
        taught = listen(1)
        self.assertAlmostEqual(clock() - began, 70)
        for cue in (693834, 785027, 784950, 784977, 785005):
            self.assertIn(event.cue(cue, teacher), taught)
        self.assertIn(1109520, session.profile['skills'])
        flow.assert_stage_panel(taught, 3, (1, 1, 0, 0))
        reject(17956)
        maximum = store.state.powers[1][1]
        original_credit = story_lingyun.credit_flight

        def credit(proposed, status, stage, changes):
            before = proposed.powers[1]
            result = original_credit(proposed, status, stage, changes)
            flight_credits.append(dict(stage=stage, before=before, after=proposed.powers[1]))
            return result

        with (patch.object(story_lingyun, 'credit_flight', side_effect=credit),
              patch.object(session.fashion_summons, 'clock', clock)):
            flow.fly_lesson(12, 164120, 273809, 70369)
        self.assertEqual([row['stage'] for row in flight_credits], [1, 2, 3, 4])
        self.assertEqual([row['before'][0] for row in flight_credits],
                         [maximum - 60, maximum - 160, maximum - 360, max(0, maximum - 580)])
        self.assertEqual(event.step, 3)
        self.assertIn(0x3fd, map(fixture.op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10091)
        cold()
        reject(17956)
        event = enter(4, (1, 1, 1, 0))
        self.assertEqual(event.step, 3)
        teacher = meet(6, 70369, talk=True)
        point = session.npcs.physical_position
        sample_player(*point, 0)
        self.assertFalse(dungeon.poll_replies())
        self.assertEqual(event.step, 3)
        sample_player(*point, session.npcs.points['6']['layer'])
        began = clock()
        farewell = listen(3)
        self.assertAlmostEqual(clock() - began, 26)
        for cue, speaker in ((769459, 0), (693973, teacher), (693977, 0),
                             (693980, teacher), (693988, 0), (793005, 0)):
            self.assertIn(event.cue(cue, speaker), farewell)
        flow.assert_stage_panel(farewell, None, (1, 1, 1, 1))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        load(10091)
        before = copy.deepcopy(store.state)
        saved, profile_skills = store.path.read_bytes(), copy.deepcopy(session.profile['skills'])
        deliver = store._deliver

        def short_bag(state, offer, count):
            if offer.template_id == 10517320:
                raise PurchaseError('背包空位不足')
            return deliver(state, offer, count)

        with patch.object(store, '_deliver', short_bag):
            reject(17956)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(session.profile['skills'], profile_skills)
        packets = commit(17956, 3421)
        _, silver, xiuwei, items = EVENT_REWARDS[17956]
        self.assertEqual(store.state.wallets['bound_silver'], before.wallets['bound_silver'] + silver)
        self.assertEqual(store.state.wallets.get('xiuwei', 0), before.wallets.get('xiuwei', 0) + xiuwei)
        self.assertIn(build_xiuwei_sync(before.wallets.get('xiuwei', 0) + xiuwei), packets)
        count = lambda rows: sum(1 if type(item) is EquipmentItem else item.count for item in rows)
        for tid in items:
            old = [item for item in before.items if item.template_id == tid]
            new = [item for item in store.state.items if item.template_id == tid]
            self.assertEqual(count(new) - count(old), 1)
            self.assertTrue(all(item.flags == 1 for item in new))
        before = copy.deepcopy(store.state)
        expected_items = Counter(item.template_id for item in before.items)
        for good in REWARDS[3421]['goods']:
            if good['kind'] == 'equip':
                expected_items[good['id']] += good['count']
        self.assertIn(quest.build_result(quest.ACCEPT_RSP, 25339, 0), commit(3421, 25339))
        self.assertEqual(Counter(item.template_id for item in store.state.items), expected_items)
        for good in REWARDS[3421]['goods']:
            if good['kind'] == 'equip':
                self.assertTrue(any(item.template_id == good['id'] and item.flags == 1
                                    for item in store.state.items), good)
            else:
                self.assertTrue(good['id'] in session.profile['skills'] or good['id'] in session.active[0].groups, good)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 8740)
        cold()
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25339, 0))

        baseline = copy.deepcopy(store.state)
        learned = decode_learn_all(session.active[0].learn_packet)
        reject(25111)
        self.assertEqual(SCHOOL_TARGETS[25339],
                         [dict(index=0, kind='QRT_WAIT', target=15, second=0)])
        since = store.state.story_opening['since']
        self.assertLessEqual(clock(), since - epoch + 14.999)
        clock.now = since - epoch + 14.999
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(25339)
        clock.now = since - epoch + 15
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        commit(25339, 25340)
        reject(25340)
        self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
        self.assertEqual(store.state.travel['pending']['teleport_id'], 1034)
        self.assertFalse(session.scene_ready)
        reject(25340)
        load(10034)
        reject(25340)
        gate, = catalog().regions(10034, 80037)
        sample_player(gate['x'], gate['y'], gate['z'], 1)
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(25340)
        sample_player(gate['x'] + gate['radius'], gate['y'], gate['z'])
        quick.story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample_player(gate['x'], gate['y'], gate['z'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        commit(25340, 25341)
        for qid, following in ((25341, 25342), (25342, 25111)):
            reject(qid)
            target, = SCHOOL_TARGETS[qid]
            self.assertEqual(target['kind'], 'QRT_NPC_TALK')
            npc = meet(target['instance'])
            reject(qid)
            packets = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.assertEqual(store.state.story_opening['bits'], 1)
            saved = store.path.read_bytes()
            duplicate = flow.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, duplicate))
            self.assertEqual(store.path.read_bytes(), saved)
            commit(qid, following)
        cold(10034)
        self.assertEqual(SCHOOL_TARGETS[25111], [])
        self.assertEqual(REWARDS[25111],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        self.assertEqual(store.state.wallets, baseline.wallets)
        packets = commit(25111, 25093)
        wallets = copy.deepcopy(baseline.wallets)
        wallets['bound_silver'] += 1600000
        wallets['xiuwei'] += 130000
        self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
        self.assertEqual(store.state.wallets, wallets)
        self.assertEqual(store.state.story_opening['route'], 12)
        held, done = rows(store.state.story_opening, session.role['level'], quick.clock())
        self.assertIn(25111, done)
        self.assertNotIn(25109, done)
        self.assertIn(25093, {row.quest_id for row in held})
        for name in ('actor_experience', 'items', 'equipped', 'world_experience', 'powers', 'skill_books'):
            self.assertEqual(getattr(store.state, name), getattr(baseline, name), name)
        self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
        cold(10034)
        self.assertEqual(completed[-5:], [25339, 25340, 25341, 25342, 25111])
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25093, 0))
        self.assertEqual(store.state.actor_experience, baseline.actor_experience)

        baseline = copy.deepcopy(store.state)
        learned = decode_learn_all(session.active[0].learn_packet)
        for qid, following in ((25093, 25094), (25094, 25260)):
            talk(qid)
            commit(qid, following)
            cold(10034)
        reject(25095)
        for qid, following in ((25260, 25261), (25261, 25262), (25262, 25095)):
            if qid == 25261:
                target, = SCHOOL_TARGETS[qid]
                token = quick.story.transfer_token(store.state.story_opening)
                npc = meet(target['instance'])
                before = copy.deepcopy(store.state)
                self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op,
                    send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))))
                self.assertEqual(store.state, before)
                reject(qid)
                self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
                pending = copy.deepcopy(store.state.travel['pending'])
                self.assertEqual((pending['teleport_id'], pending['token']), (2013004, token))
                self.assertEqual(pending['costs'], {})
                self.assertEqual(send(0xd47, struct.pack('>III', 10091, 0, 0)), [])
                self.assertEqual(store.state.travel['pending'], pending)
                reject(qid)
                load(10034)
                self.assertEqual(store.state.travel['history'][token], 'complete')
                cold(10034)
                self.assertEqual(store.state.travel['history'][token], 'complete')
            talk(qid)
            commit(qid, following)
        commit(25095, 25265)
        cold(10034)
        reject(25096)
        talk(25265)
        commit(25265, 25266)
        self.assertEqual(SCHOOL_TARGETS[25266],
                         [dict(index=1, kind='QRT_COMPLETE_EVENT', target=18527, second=0)])
        self.assertEqual((SNOWBOUND_TEMPLE.quest, SNOWBOUND_TEMPLE.plane,
                          SNOWBOUND_TEMPLE.event, SNOWBOUND_TEMPLE.done), (25266, 517227, 18527, 2))
        reject(25266)
        for step, center, lines, duration in (
                (0, (105009, 118641), SnowboundTemple.approach, 17),
                (1, (63007, 94081), SnowboundTemple.assembly, 166)):
            guide = meet(121, functions=(2013019000,))
            self.assertNotIn(0x3fd, map(fixture.op, quick.story.poll()))
            self.assertIn(0x3fd, map(fixture.op,
                send(0x151a, struct.pack('>QiI', guide, 2013019004, 0))))
            packets = load(13827)
            dungeon, event = session.dungeon, session.dungeon.school_event
            self.assertIsInstance(event, SnowboundTemple)
            self.assertEqual((event.step, dungeon.rows), (step, []))
            self.assertIn(event.cue(651435), packets)
            self.assertLessEqual(clock(), event.intro_until - .001)
            clock.now = event.intro_until - .001
            sample_player(*center)
            visible()
            dungeon.poll_replies()
            self.assertFalse(event.lines)
            clock.now = event.intro_until
            sample_player(center[0] + 300, center[1])
            dungeon.poll_replies()
            self.assertFalse(event.lines)
            self.assertEqual(event.step, step)
            sample_player(*center)
            visible()
            started = clock()
            packets = dungeon.poll_replies()
            expected = [event.cue(cue, session.npcs.points[str(slot)]['actor'] if slot else 0)
                        for _, cue, slot in lines]
            self.assertIn(expected[0], packets)
            while event.lines:
                clock.now = event.next_line
                sample_player(*center)
                packets += dungeon.poll_replies()
            self.assertEqual([packet for packet in packets if packet in expected], expected)
            self.assertEqual(event.next_line - started, duration)
            clock.now = event.next_line - .001
            sample_player(*center)
            dungeon.poll_replies()
            self.assertEqual(event.step, step)
            clock.now = event.next_line
            sample_player(*center)
            dungeon.poll_replies()
            self.assertEqual(event.step, step + 1)
            self.assertEqual(store.state.travel['instance']['phase'], 'complete' if step else 'active')
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            dialogue_seconds.append(duration)
            if step == 0:
                packets = send(0x4e2f, struct.pack('>i', 0))
                self.assertIn(event.cue(648909), packets)
                self.assertIn(0x3fd, map(fixture.op, packets))
                load(10034)
                cold(10034)
                self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (25266, 1))
                reject(25266)
            else:
                self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
                load(10034)
        commit(25266, 25096)
        commit(25096, 25098)
        cold(10034)
        self.assertEqual(SCHOOL_TARGETS[25098],
                         [dict(index=0, kind='QRT_LEVEL_UP', target=100, second=0)])
        self.assertEqual((session.role['level'], store.state.story_opening['quest'],
                          store.state.story_opening['bits']), (1, 25098, 0))
        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        for qid in completed + [25098]:
            reject(qid)
        clock.now += 86400
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        reject(25098)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        cold(10034)
        reject(25098)
        self.assertEqual((store.state.wallets['bound_silver'], store.state.wallets['xiuwei']), (9008740, 651500))
        for name in assets:
            self.assertEqual(getattr(store.state, name), getattr(baseline, name), name)
        self.assertEqual(decode_learn_all(session.active[0].learn_packet), learned)
        self.assertEqual(store.state.story_opening['route'], 12)
        held, done = rows(store.state.story_opening, 1, quick.clock())
        self.assertTrue({25111, 25093, 25094, 25260, 25261, 25262, 25095, 25265, 25266, 25096} <= set(done))
        self.assertNotIn(25109, done)
        self.assertNotIn(25098, done)
        self.assertIn(25098, {row.quest_id for row in held})
        self.assertEqual(completed, list(SCHOOL_PATHS[12][:SCHOOL_PATHS[12].index(25098)]))
        self.assertEqual({role['actor_id'] for role in session.roles.roles}, baseline_actors | {new_actor})
        self.assertEqual(store.path, original_path)
        self.assertLess(session.role['level'], 100)
        self.assertEqual(PurchaseStore(store.path, new_actor, store.policies).state, store.state)
        print(json.dumps(dict(career=12, same_new_actor=True, same_store=True, checkpoint=False,
            continuous_offline_implementation=True, original_server_success_verified=False,
            bamboo_completion='existing offline death transaction / 187101 / six-second return',
            next_quest=25098, next_bits=0, original_level_gate=100, level_gate_rejected=True,
            completed=completed, map_id=session.npcs.map_id, level=session.role['level'],
            experience=store.state.actor_experience, powers=store.state.powers,
            silver=store.state.wallets['bound_silver'], xiuwei=store.state.wallets['xiuwei'],
            encounters=encounters, public_deaths=len(public_deaths), public_casts=public_casts,
            dungeon_inputs=sum(row['casts'] for row in encounters),
            player_deaths=sum(row['player_deaths'] for row in encounters),
            flight_credits=flight_credits, original_dialogue_seconds=dialogue_seconds,
            samples=samples, height_replies=height_replies, cold_logins=cold_logins,
            original_rewards_once=True, cold_session_assets=True, client_terrain_verified=False,
            elapsed=round(time.perf_counter() - execution_started, 3)), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    unittest.main()
