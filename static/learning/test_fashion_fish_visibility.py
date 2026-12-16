"""真实三连接验证鱼乐公共birth、本人发送门禁与过期动作失效。"""
from pathlib import Path
import math
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.learning import test_fashion_youyu_auto_session as sessions
import test_fashion_panda_summons as placement
import fashion_fish_skills as fish
from fashion_youyu_peers import VISIBLE_RADIUS
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


class FishVisibilityTests(unittest.TestCase):
    setUp = sessions.YouyuAutoSessionTests.setUp
    fresh = sessions.YouyuAutoSessionTests.fresh
    owned = sessions.YouyuAutoSessionTests.owned
    ready = sessions.YouyuAutoSessionTests.ready
    sample = sessions.YouyuAutoSessionTests.sample
    pump = sessions.YouyuAutoSessionTests.pump
    duet_pair = sessions.YouyuAutoSessionTests.duet_pair

    def fish_connections(self):
        a, b, owner, _ = self.duet_pair(2490635, fish.ROOT, models=(0, 1), invite=False)
        third = self.f.create(1)
        c = self.fresh()
        self.ready(c, third)
        for player in (a, b, c):
            player.c.active[0].entry_skills.clock = lambda: self.now
            player.c.fashion_summons.clock = lambda: self.now
        self.sample(c, x=20000)
        self.pump(c)
        self.sample(a)
        self.sample(b, x=10010)
        self.pump(a)
        self.pump(b)
        self.pump(a, a.c.handle_request(0x172, placement.request(actor=owner, spell=fish.ROOT)))
        manager = a.c.fashion_summons
        ticket = manager.pending['ticket']
        height = next(job['payload'] for job in reversed(a.sent)
                      if job['type'] == 'npc_height_query' and job['payload']['request_id'] == ticket)
        points = [dict(point, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
                  for point in height['points']]
        self.assertTrue(a.terrain.receive(dict(height, kind='npc_height_result', points=points)))
        self.pump(a)
        query = next(job['payload'] for job in reversed(a.sent)
                     if job['type'] == 'fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
                                               cylinder_ok=True, summon_ok=True, sample_sequence=a.sequence)))
        own = self.pump(a)
        group = manager.groups[fish.ROOT]
        actor, = group['actors']
        self.assertEqual(math.ceil((group['until'] - self.now) * 1000), fish.LEASE_MS)
        spawn, = [packet for packet in own if operation(packet) == 0x58d]
        birth = build_buff_add(actor, fish.BUFF, owner, 1, fish.LEASE_MS)
        self.assertEqual(own.count(spawn), 1)
        self.assertEqual(own.count(birth), 1)
        self.assertLess(own.index(spawn), own.index(birth))
        self.assertNotIn(spawn, self.pump(a))
        self.assertNotIn(spawn, self.pump(c))
        return a, b, c, owner, actor, group, spawn

    def request_action(self, player, actor, flow=2):
        raw = placement.selected_cast(fish.VARIANTS[0][2][0], flow=flow, selected=actor)
        return raw[:16] + struct.pack('>Q', player.c.role['actor_id']) + raw[24:]

    def assert_birth(self, packets, spawn, owner, actor, group):
        remaining = math.ceil((group['until'] - self.now) * 1000)
        birth = build_buff_add(actor, fish.BUFF, owner, 1, remaining)
        self.assertEqual((packets.count(spawn), packets.count(birth)), (1, 1),
                         '公共泡泡鱼的spawn与400401当前余时必须各送一次')
        self.assertLess(packets.index(spawn), packets.index(birth))

    def test_birth_late_remaining_and_each_action_waits_for_owner_npc_send(self):
        a, b, c, owner, actor, group, spawn = self.fish_connections()
        self.assert_birth(self.pump(b), spawn, owner, actor, group)
        self.assertNotIn(spawn, self.pump(b))
        request = self.request_action(a, actor)
        pending = a.c.handle_request(0x172, request)
        visuals = [bytes(packet) for packet in pending if operation(packet) == 0x15f]
        self.assertEqual(len(visuals), 2)
        self.assertEqual(struct.unpack_from('>IQ', visuals[0], 12), (fish.VARIANTS[0][2][0], owner))
        self.assertEqual(struct.unpack_from('>IQ', visuals[1], 12), (20182606, actor))
        npc_index = next(index for index, packet in enumerate(pending) if bytes(packet) == visuals[1])
        self.assertTrue(set(visuals).isdisjoint(self.pump(b)))
        self.pump(a, pending[:npc_index])
        self.assertTrue(set(visuals).isdisjoint(self.pump(b)), '本人玩家动作已发、NPC动作未发时不能公开')
        self.assertEqual(self.pump(a, pending[npc_index:npc_index + 1]), [visuals[1]])
        observed = self.pump(b)
        for visual in visuals:
            self.assertEqual(observed.count(visual), 1)
        self.assertLess(observed.index(visuals[0]), observed.index(visuals[1]))
        self.pump(a, pending[npc_index + 1:])
        self.assertEqual(a.c.handle_request(0x172, request), [])
        for player in (a, b, c):
            self.assertTrue(set(visuals).isdisjoint(self.pump(player)))

        self.now += .25
        self.sample(a)
        self.sample(b, x=10010)
        self.sample(c, x=10030)
        self.pump(a)
        late = self.pump(c)
        self.assert_birth(late, spawn, owner, actor, group)
        self.assertTrue(set(visuals).isdisjoint(late))
        self.assertTrue(set(visuals).isdisjoint(self.pump(c)), '晚到观众不补旧动作')

        self.now += 29.75
        for player, x in ((a, 10000), (b, 10010), (c, 10030)):
            self.sample(player, x=x)
            self.pump(player)
        next_request = self.request_action(a, actor, flow=3)
        # 新flow通过真实技能/CD校验，仅固定协议构造输出，证明新轮次不按字节去重。
        with patch.object(fish, 'build_cast_visual_probe', side_effect=visuals) as builder:
            next_pending = a.c.handle_request(0x172, next_request)
        self.assertEqual(builder.call_count, 2)
        self.assertEqual([bytes(p) for p in next_pending if operation(p) == 0x15f], visuals)
        self.pump(a, next_pending)
        for player in (b, c):
            packets = self.pump(player)
            for visual in visuals:
                self.assertEqual(packets.count(visual), 1)
            self.assertTrue(set(visuals).isdisjoint(self.pump(player)))
        self.assertEqual(a.c.handle_request(0x172, next_request), [])
        for player in (a, b, c):
            self.assertTrue(set(visuals).isdisjoint(self.pump(player)))

    def test_queued_actions_retire_outside_fish_view_and_expiry_clears_birth(self):
        a, b, c, owner, actor, group, spawn = self.fish_connections()
        self.assert_birth(self.pump(b), spawn, owner, actor, group)
        self.sample(c, x=10030)
        self.assert_birth(self.pump(c), spawn, owner, actor, group)
        request = self.request_action(a, actor)
        own = self.pump(a, a.c.handle_request(0x172, request))
        visuals = [packet for packet in own if operation(packet) == 0x15f]
        self.assertEqual(len(visuals), 2)
        queued = [packet for packet in b.c.fashion_summons.poll() if bytes(packet) in visuals]
        self.assertEqual([bytes(packet) for packet in queued], visuals)
        away_x = int(group['fish']['position'][0] - VISIBLE_RADIUS - 1)
        self.sample(b, x=away_x)
        self.assertTrue(b.c.fashion_youyu.publish_current())
        source = self.peers._view(a.c.team.lease)
        viewer = self.peers._view(b.c.team.lease)
        self.assertTrue(self.peers._visible(source, viewer))
        self.assertGreater(math.dist(viewer.physical[:3], group['fish']['position']), VISIBLE_RADIUS)
        self.assertIn(source.key(a.c.team.lease), self.peers.shown_entries[b.c.team.lease.token])
        self.assertEqual(self.pump(b, queued), [], '出鱼视野即撤销旧队列，不能依赖角色退场')
        removal = build_buff_remove(actor, fish.BUFF, 1)
        leave = build_npc_leave(actor)
        departed = self.pump(b)
        self.assertEqual(departed.count(removal), 1)
        self.assertEqual(departed.count(leave), 1)
        self.assertLess(departed.index(removal), departed.index(leave))
        self.assertTrue(set(visuals).isdisjoint(departed))
        current = self.pump(c)
        for visual in visuals:
            self.assertEqual(current.count(visual), 1, '另一名仍可见观众不受影响')

        self.now += .25
        self.sample(a)
        self.sample(c, x=10030)
        self.sample(b, x=10010)
        self.pump(a)
        returned = self.pump(b)
        self.assert_birth(returned, spawn, owner, actor, group)
        self.assertTrue(set(visuals).isdisjoint(returned))
        self.assertEqual(self.pump(b, queued), [], '重入不能恢复旧view的排队动作')
        self.assertTrue(set(visuals).isdisjoint(self.pump(b)))

        self.now = group['until']
        for player, x in ((a, 10000), (b, 10010), (c, 10030)):
            self.sample(player, x=x)
        for player in (a, b, c):
            expired = self.pump(player)
            self.assertEqual(expired.count(removal), 1)
            self.assertEqual(expired.count(leave), 1)
            self.assertLess(expired.index(removal), expired.index(leave))
            self.assertTrue(set(visuals).isdisjoint(expired))
            again = self.pump(player)
            self.assertNotIn(removal, again)
            self.assertNotIn(leave, again)
        self.assertNotIn(fish.ROOT, a.c.fashion_summons.groups)
        self.assertEqual(self.pump(b, queued), [])


if __name__ == '__main__':
    unittest.main()
