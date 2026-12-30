"""少匠入口与原生 NPC 进图；所有持久化检查使用临时存档。"""
import copy
import math
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(HERE), str(HERE / 'static')]

from native_instances import Instances
from native_travel import Travel
from native_world_npcs import WorldNpcs, npc_actor_id
from native_yanwu import Yanwu
from npc_terrain import TerrainBridge
from test_native_shenbing import ACTOR, ROLE, TestMall

ENTRY = npc_actor_id(10012, 4998)
ORIGIN = dict(map_id=10012, x=294306, y=170479, z=123, layer=0, direction=0.25)


def request(mid, body, tick=1, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def populate_npc(world, terrain, sent, actor, *, map_id=10012, instance_id=4998):
    """用测试地形响应走完整的可见性流程。"""
    point = world.points[str(instance_id)]
    sample = dict(kind='npc_player_sample', scene=world.scene, actor=str(actor), map_id=map_id,
                  position=[point['x'], point['y'], 123, 0],
                  physical_position=[point['x'], point['y'], 246], z_factor=2)
    if not terrain.receive(sample):
        raise AssertionError('入口角色位置样本未被接受')
    world.poll_replies()
    query = next(message for message in reversed(sent) if message['type'] == 'npc_height_query')
    result = copy.deepcopy(query['payload'])
    result['kind'] = 'npc_height_result'
    for row in result['points']:
        row.update(ok=True, physical_z=246, wire_z=123, z_factor=2)
    if not terrain.receive(result):
        raise AssertionError('入口测试地形结果未被接受')
    return world.poll_replies()


class YanwuEntryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'role.json'
        self.mall = TestMall(self.path)
        self.now = 100
        self.sent = []
        self.events = []
        self.calls = []
        self.role = dict(ROLE, level=70)
        self.emit = lambda *args, **kwargs: self.events.append((args, kwargs))
        self.terrain = TerrainBridge(lambda: self.now)
        self.terrain.bind(self.sent.append)
        self.npcs = WorldNpcs(self.role, self.terrain, self.emit, clock=lambda: self.now)
        self.npcs.scene_ready(10012)
        self.spawned = populate_npc(self.npcs, self.terrain, self.sent, ACTOR)

        def begin(location, *, prepare, instance_id=0):
            self.calls.append((copy.deepcopy(location), prepare, instance_id))
            if not prepare:
                self.coordinator.scene_ready = False
            return [b'scene'] if prepare else []

        self.travel = Travel(self.mall, self.role, 'yanwu-test', self.emit, begin, ORIGIN,
                             clock=lambda: self.now)
        self.instances = Instances(self.mall, self.role, self.travel, self.npcs,
                                   'yanwu-test', self.emit)
        self.coordinator = SimpleNamespace(role=self.role, active=(None, None, self.mall),
            travel=self.travel, npcs=self.npcs, scene_ready=True, session_nonce='yanwu-test',
            instances=self.instances)
        self.yanwu = Yanwu(self.coordinator, self.emit, wall_clock=lambda: 1794000000)

    def action(self, *, npc=ENTRY, tick=1, actor=ACTOR):
        return request(0x151a, struct.pack('>QiI', npc, 1011231800, 0), tick, actor)

    def enter(self, tick=2, actor=ACTOR):
        return self.yanwu.handle_request(0x3f4, request(0x3f4, struct.pack('>i', 410220), tick, actor))

    def assert_error(self, packets, mid):
        self.assertEqual(opcode(packets[0]), mid)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], -1)

    def test_original_shaojiang_is_visible_and_offers_original_entry(self):
        point = self.npcs.points['4998']
        self.assertEqual((point['template_id'], point['x'], point['y']), (10112318, 294306, 170479))
        self.assertEqual(point['definition']['name'], '少匠')
        self.assertIn(ENTRY, self.npcs.visible)
        spawned = [p for p in self.spawned if opcode(p) == 0x58d and
                   int.from_bytes(p[12 + 0x2e:12 + 0x36], 'big') == ENTRY]
        self.assertEqual(len(spawned), 1)
        self.assertIs(self.npcs.interaction_point(ENTRY), point)
        packets = self.npcs.handle_request(0xcdc, request(0xcdc, struct.pack('>Q', ENTRY)))
        self.assertEqual([opcode(p) for p in packets], [0xb, 0xce5])
        self.assertEqual(struct.unpack_from('>QiB', packets[-1], 12), (ENTRY, 0, 0))
        self.assertEqual(self.npcs.functions['npcs']['10112318']['root_ids'], [1011231800, 1011231801])

    def test_npc_function_directly_enters_and_duplicate_requests_do_not_transfer_again(self):
        before = copy.deepcopy(self.mall.store.state)
        packets = self.yanwu.handle_request(0x151a, self.action())
        self.assertEqual([opcode(p) for p in packets[:-1]], [0x1519, 0xcef])
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(packets[-1], b'scene')
        context = self.instances.context
        self.assertEqual((context['plane_id'], context['map_id'], context['phase']), (410220, 11610, 'loading'))
        self.assertEqual(context['origin'], ORIGIN)
        self.assertGreater(context['id'], 0)
        self.assertEqual((self.travel.location['x'], self.travel.location['y']), (295223, 166671))
        self.assertAlmostEqual(self.travel.location['direction'], math.radians(270))
        self.assertEqual(self.yanwu.handle_request(0x151a, self.action()), [])
        self.assert_error(self.enter(), 0x3f5)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.travel.loaded(10012, 'stale-load'))
        self.assertEqual(self.instances.context['phase'], 'loading')
        self.assertTrue(self.travel.loaded(11610, 'yanwu-loaded'))
        self.assertEqual(self.instances.context['phase'], 'active')
        self.assertIsNone(self.mall.store.state.travel['pending'])
        self.assertEqual(self.yanwu.handle_request(0x151a, self.action()), [])
        self.assertEqual(self.mall.store.state.travel.get('entries', {}), {})
        self.assertEqual((self.mall.store.state.items, self.mall.store.state.wallets), (before.items, before.wallets))

    def test_exact_original_plane_compatibility_entry_remains_idempotent(self):
        packets = self.enter()
        self.assertEqual(opcode(packets[0]), 0x3f5)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(self.instances.context['map_id'], 11610)
        self.assertEqual(self.enter(), [])
        self.assertTrue(self.travel.loaded(11610, 'yanwu-loaded'))
        self.assertEqual(self.enter(), [])
        self.assertEqual(len(self.calls), 2)

    def test_original_level_gate_accepts_70_and_rejects_69(self):
        self.role['level'] = 69
        before = copy.deepcopy(self.mall.store.state)
        self.assert_error(self.yanwu.handle_request(0x151a, self.action()), 0x1519)
        self.assert_error(self.enter(), 0x3f5)
        self.assertEqual(self.mall.store.state, before)
        self.role['level'] = 70
        self.assertEqual(struct.unpack_from('>i', self.enter(tick=3)[0], 12)[0], 0)

    def test_entry_requires_original_npc_and_own_actor(self):
        before = copy.deepcopy(self.mall.store.state)
        wrong = npc_actor_id(10012, 4999)
        self.assert_error(self.yanwu.handle_request(0x151a, self.action(npc=wrong)), 0x1519)
        with self.assertRaises(ValueError):
            self.yanwu.handle_request(0x151a, self.action(actor=ACTOR + 1))
        with self.assertRaises(ValueError):
            self.enter(actor=ACTOR + 1)
        self.assertEqual(self.mall.store.state, before)

    def test_not_loaded_wrong_map_or_absent_entry_cannot_enter(self):
        before = copy.deepcopy(self.mall.store.state)
        self.coordinator.scene_ready = False
        self.assert_error(self.enter(), 0x3f5)
        self.coordinator.scene_ready = True
        self.travel.location['map_id'] = 10011
        self.assert_error(self.enter(), 0x3f5)
        self.travel.location['map_id'] = 10012
        self.npcs.visible.remove(ENTRY)
        self.assert_error(self.enter(), 0x3f5)
        self.assertEqual(self.mall.store.state, before)

    def test_distance_and_living_state_are_required_for_both_steps(self):
        before = copy.deepcopy(self.mall.store.state)
        point = self.npcs.points['4998']
        self.terrain.receive(dict(kind='npc_player_sample', scene=self.npcs.scene, actor=str(ACTOR), map_id=10012,
            position=[point['x'] + 301, point['y'], 123, 0],
            physical_position=[point['x'] + 301, point['y'], 246], z_factor=2))
        self.assert_error(self.yanwu.handle_request(0x151a, self.action()), 0x1519)
        self.assert_error(self.enter(), 0x3f5)
        self.assertEqual(self.mall.store.state, before)
        self.terrain.receive(dict(kind='npc_player_sample', scene=self.npcs.scene, actor=str(ACTOR), map_id=10012,
            position=[point['x'], point['y'], 123, 0],
            physical_position=[point['x'], point['y'], 246], z_factor=2))
        self.mall.store.state.powers[0] = (0, self.mall.store.state.powers[0][1])
        self.assert_error(self.yanwu.handle_request(0x151a, self.action()), 0x1519)
        self.assert_error(self.enter(), 0x3f5)
        self.assertIsNone(self.instances.context)

    def test_loading_timeout_returns_to_exact_public_origin(self):
        self.enter()
        self.now += 61
        self.assertEqual(self.travel.poll_replies(), [b'scene'])
        self.assertEqual(self.travel.location, ORIGIN)
        self.assertIsNone(self.instances.context)
        self.assertIsNone(self.mall.store.state.travel['pending'])
        self.assertEqual(self.calls[-1], (ORIGIN, False, 0))

    def test_native_exit_restores_public_origin_without_rewards(self):
        before = copy.deepcopy(self.mall.store.state)
        self.enter()
        self.travel.loaded(11610, 'yanwu-loaded')
        raw = request(0x4e2f, struct.pack('>i', 0), tick=3)
        packets = self.instances.handle_request(0x4e2f, raw)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(self.instances.handle_request(0x4e2f, raw), [])
        self.assertTrue(self.travel.loaded(10012, 'public-loaded'))
        self.assertEqual(self.travel.location, ORIGIN)
        self.assertIsNone(self.instances.context)
        self.assertEqual((self.mall.store.state.items, self.mall.store.state.wallets), (before.items, before.wallets))

    def test_original_inside_shaojiang_function_returns_to_public_origin(self):
        self.yanwu.handle_request(0x151a, self.action())
        self.travel.loaded(11610, 'yanwu-loaded')
        self.npcs.scene_ready(11610)
        self.coordinator.scene_ready = True
        populate_npc(self.npcs, self.terrain, self.sent, ACTOR, map_id=11610, instance_id=2)
        inside = npc_actor_id(11610, 2)
        self.assertIn(inside, self.npcs.visible)
        self.assertEqual(self.npcs.points['2']['template_id'], 10112319)
        talk = self.npcs.handle_request(0xcdc, request(0xcdc, struct.pack('>Q', inside), tick=3))
        self.assertEqual([opcode(p) for p in talk], [0xb, 0xce5])
        self.assertEqual(struct.unpack_from('>QiB', talk[-1], 12), (inside, 0, 0))
        self.assertEqual(self.npcs.functions['npcs']['10112319']['root_ids'],
                         [1011231900, 1011231901, 1011231902, 1011231903])
        wrong = request(0x151a, struct.pack('>QiI', ENTRY, 1011231903, 0), tick=3)
        self.assert_error(self.yanwu.handle_request(0x151a, wrong), 0x1519)
        raw = request(0x151a, struct.pack('>QiI', inside, 1011231903, 0), tick=4)
        packets = self.yanwu.handle_request(0x151a, raw)
        self.assertEqual([opcode(p) for p in packets[:-1]], [0x1519, 0xcef])
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(self.yanwu.handle_request(0x151a, raw), [])
        self.assertTrue(self.travel.loaded(10012, 'public-loaded'))
        self.assertEqual(self.travel.location, ORIGIN)
        self.assertIsNone(self.instances.context)

    def test_reconnect_recovers_pending_private_scene(self):
        self.enter()
        restored = TestMall(self.path)
        recovered = Travel(restored, self.role, 'reconnect-pending', self.emit,
                           lambda *args, **kwargs: [], ORIGIN)
        self.assertEqual(recovered.location, ORIGIN)
        self.assertIsNone(restored.store.state.travel['instance'])
        self.assertIsNone(restored.store.state.travel['pending'])

    def test_reconnect_recovers_active_private_scene(self):
        self.enter()
        self.travel.loaded(11610, 'yanwu-loaded')
        restored = TestMall(self.path)
        recovered = Travel(restored, self.role, 'reconnect-active', self.emit,
                           lambda *args, **kwargs: [], ORIGIN)
        self.assertEqual(recovered.location, ORIGIN)
        self.assertIsNone(restored.store.state.travel['instance'])

    def test_persistence_failure_keeps_memory_and_file_and_never_activates_scene(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        before = self.mall.store.state
        saved = self.path.read_bytes()
        with patch.object(self.mall.store, '_commit', side_effect=OSError('test disk failure')):
            with self.assertRaises(OSError):
                self.yanwu.handle_request(0x151a, self.action())
        self.assertIs(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.travel.location, ORIGIN)
        self.assertIsNone(self.travel.deadline)
        self.assertFalse(any(not prepare for _, prepare, _ in self.calls))


class YanwuSceneFlowTests(unittest.TestCase):
    def test_real_coordinator_npc_entry_d47_and_native_exit(self):
        import test_career_session_integration as fixtures
        from build_scene_probe import decode_scene
        from career_session import create_career_handlers
        from native_role_store import save_roles

        fixture = fixtures.CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], level=70, map_id=10012, map_x=294306, map_y=170479)
        save_roles(fixture.root / 'offline_roles.json', [role])
        terrain = TerrainBridge()
        sent = []
        terrain.bind(sent.append)
        session = create_career_handlers(fixtures.CANDIDATE, lambda *args, **kwargs: None, terrain=terrain)[0]
        fixture.login(session)
        fixture.select(session, role)
        actor = role['actor_id']
        session.handle_request(0xd47, request(0xd47, struct.pack('>III', 10012, 0, 0), 1, actor))
        populate_npc(session.npcs, terrain, sent, actor)
        session.travel.location.update(ORIGIN)
        before = copy.deepcopy(session.active[2].store.state)
        entered = session.handle_request(0x151a,
            request(0x151a, struct.pack('>QiI', ENTRY, 1011231800, 0), 2, actor))
        self.assertEqual([opcode(p) for p in entered[:2]], [0x1519, 0xcef])
        scene = decode_scene(next(p for p in entered if opcode(p) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['actor'], scene['level']), (11610, actor, 70))
        self.assertGreater(scene['instance'], 0)
        session.handle_request(0xd47, request(0xd47, struct.pack('>III', 10012, 0, 0), 4, actor))
        self.assertEqual(session.instances.context['phase'], 'loading')
        session.handle_request(0xd47, request(0xd47, struct.pack('>III', 11610, 0, 0), 5, actor))
        self.assertEqual(session.instances.context['phase'], 'active')
        self.assertTrue(session.scene_ready)
        returned = session.handle_request(0x4e2f, request(0x4e2f, struct.pack('>i', 0), 6, actor))
        scene = decode_scene(next(p for p in returned if opcode(p) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['instance'], scene['x'], scene['y']), (10012, 0, 294306, 170479))
        session.handle_request(0xd47, request(0xd47, struct.pack('>III', 10012, 0, 0), 7, actor))
        self.assertIsNone(session.instances.context)
        state = session.active[2].store.state
        self.assertEqual((state.items, state.wallets, state.cultivation), (before.items, before.wallets, before.cultivation))
        self.assertEqual(state.travel.get('entries', {}), {})


if __name__ == '__main__':
    unittest.main()
