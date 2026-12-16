"""枭野实际NPC来袭：上善安装后发包、独立期限及失败重试。"""
import copy
import random
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_family_npc_combat import strike


class PublicCounterPacketTests(unittest.TestCase):
    def setUp(self):
        import family_xiaoye

        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        route_x, route_y = next(row[1:] for row in family_xiaoye.routes(family_xiaoye.FINAL)[1].values()
                               if row[0] == 402002)
        scene = family_xiaoye.scene

        def clustered(map_id):
            resource = scene(map_id)
            if map_id != 402002:
                return resource
            return dict(resource, points=[dict(point, x=route_x + 200 + index * 100, y=route_y)
                        for index, point in enumerate(resource['points'])])

        with patch.object(family_xiaoye, 'scene', side_effect=clustered):
            fixture.start_xiaoye(self.x)
        for owner in (self.x.a, self.x.b):
            def ground(owner=owner):
                world = owner.c.world_mobs
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                    for point in query['points']])))
            owner.call(ground)
        self.x.flush(2)
        self.owner = self.x.a

        def ready():
            world, entry = self.owner.c.world_mobs, self.owner.e
            actor = min(world.visible)
            sample = world._sample()
            physical = sample['physical_position']
            wire = sample['position']
            world.state['mobs'][actor].update(
                physical_position=(physical[0] + 100, physical[1], physical[2], wire[3]),
                wire_position=(wire[0] + 100, wire[1], wire[2], wire[3]))
            world.rng.seed(1)
            world.xiaoye_attack_rng = random.Random(1)
            world.c.shenbing_combat = None
            return world, entry, actor

        self.world, self.entry, self.actor = self.owner.call(ready)
        self.owner.dispatch(request(18110001, 6730, 0, actor=self.entry.actor))
        self.assertTrue(self.entry.last_result['accepted'], self.entry.last_result)

    def incoming(self, delay):
        def run():
            w = self.world
            commit = self.owner.store._commit

            def slow(draft):
                self.x.now += delay
                self.owner.sample()
                commit(draft)

            with patch.object(self.owner.store, '_commit', side_effect=slow) as save:
                result = strike(w, w._sample(), self.actor, 62105, self.entry.clock(),
                                w.xiaoye_attack_flow + 1, copy.deepcopy(w.xiaoye_attack_rng),
                                event='family_xiaoye', encounter=w.xiaoye_scope, confirm=lambda: True)
            self.assertEqual(save.call_count, 1)
            return result
        return self.owner.call(run)

    def check(self, delay, expected):
        before = self.owner.call(lambda: (self.world.state['mobs'][self.actor]['hp'],
                                         self.owner.store.state.powers[0]))
        result = self.incoming(delay)
        self.assertIsNotNone(result)
        packets = result[0]
        self.assertTrue(packets)
        self.assertLess(self.world.state['mobs'][self.actor]['hp'][0], before[0][0])
        self.assertEqual(self.owner.store.state.powers[0], before[1])
        additions = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                     and int.from_bytes(p[12:20], 'big') == self.actor]
        self.assertEqual(len(additions), len(expected))
        self.assertEqual({int.from_bytes(p[24:28], 'big'): int.from_bytes(p[41:45], 'big')
                          for p in additions}, expected)
        stops = [p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                 and int.from_bytes(p[12:20], 'big') == self.actor]
        self.assertEqual(len(stops), int(bool(expected)))

    def test_live_counter_publishes_each_remaining_duration_once(self):
        self.check(.8, {1001: 700, 1049: 700, 1006: 1200})

    def test_expired_counter_keeps_damage_without_control_packets(self):
        self.check(2.5, {})

    def test_failed_counter_store_keeps_guard_then_retries_once(self):
        before = self.owner.call(lambda: copy.deepcopy((self.entry.state, self.world.state,
                                                       self.owner.store.state, self.world.rng.getstate())))
        def fail(draft):
            raise OSError('上善活动反击保存失败')

        with patch.object(self.owner.store, '_commit', side_effect=fail):
            result = self.incoming(0)
        self.assertEqual(result[0], [])
        self.assertEqual(self.owner.call(lambda: (self.entry.state, self.world.state,
                         self.owner.store.state, self.world.rng.getstate())), before)
        self.check(.8, {1001: 700, 1049: 700, 1006: 1200})


if __name__ == '__main__':
    unittest.main(verbosity=2)
