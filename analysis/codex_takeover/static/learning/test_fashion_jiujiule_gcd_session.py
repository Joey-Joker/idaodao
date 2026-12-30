"""临时存档、单连接真实Coordinator验证啾啾乐的公共和自身冷却。"""
from pathlib import Path
import copy
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.learning import test_fashion_youyu_auto_session as sessions
import test_fashion_panda_summons as casting
import test_skill_books as books
import fashion_jiujiule as cat
import fashion_red_bean_rest as red_bean
from cooldown_protocol import CooldownRow, decode_cooldown
from native_buff_protocol import build_buff_add
from native_items import NormalItem


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class JiujiuleGcdSessionTests(unittest.TestCase):
    setUp = sessions.YouyuAutoSessionTests.setUp
    fresh = sessions.YouyuAutoSessionTests.fresh
    owned = sessions.YouyuAutoSessionTests.owned
    ready = sessions.YouyuAutoSessionTests.ready
    sample = sessions.YouyuAutoSessionTests.sample
    pump = sessions.YouyuAutoSessionTests.pump

    def learned_session(self):
        player = self.fresh()
        role = player.c.roles.roles[0]
        role['model'] = '00000000' + role['model'][8:]
        self.ready(player, role)
        player.c.active[0].entry_skills.clock = lambda: self.now
        player.c.fashion_summons.clock = lambda: self.now
        self.sample(player)
        self.pump(player)
        mall = player.c.world_mobs.mall
        draft = copy.deepcopy(mall.store.state)
        draft.items = [NormalItem(book, 88 + index, 1, index, flags=1)
                       for index, book in enumerate((2020345, 2020057))]
        mall.store._commit(draft)
        mall._restore()
        actor = player.c.role['actor_id']
        for index in range(2):
            replies = player.c.handle_request(0x3e80, books.use(index, flow=index + 1, actor=actor))
            self.assertIn(0x187, [opcode(packet) for packet in self.pump(player, replies)])
        self.assertIn(cat.ROOT, player.c.profile['_literal_book_skills'])
        self.assertIn(red_bean.ROOT, player.c.profile['_literal_book_skills'])
        self.pump(player)
        return player, actor

    def cast_request(self, actor, spell, flow):
        raw = casting.selected_cast(spell, flow=flow)
        return raw[:16] + struct.pack('>Q', actor) + raw[24:]

    def test_natural_group_zero_blocks_cat_then_success_preserves_its_300_second_cooldown(self):
        player, actor = self.learned_session()
        coordinator = player.c
        manager = coordinator.fashion_summons
        common_row = CooldownRow(0, 0, 1000, 1000)
        started = self.pump(player, coordinator.handle_request(
            0x172, self.cast_request(actor, red_bean.ROOT, 1)))
        initial_rows = [row for packet in started if opcode(packet) == 0x4269
                        for row in decode_cooldown(packet)[1]]
        self.assertIn(common_row, initial_rows, '用真实红豆相思施放建立1000ms组0冷却')
        self.assertIn(red_bean.ROOT, manager.groups)
        initial_until = manager.cooldowns[(actor, 0)]
        self.assertEqual(initial_until, self.now + 1)

        request = self.cast_request(actor, cat.ROOT, 2)
        cooldowns = dict(manager.cooldowns)
        denied = self.pump(player, coordinator.handle_request(0x172, request))
        self.assertIn(0x17d, [opcode(packet) for packet in denied], '尚有组0冷却时自然路由必须拒绝啾啾乐')
        self.assertTrue({0x15f, 0x58d, 0x4269}.isdisjoint(map(opcode, denied)))
        self.assertIsNone(manager.pending, '公共冷却拒绝必须发生在地形/空间查询之前')
        self.assertNotIn(cat.ROOT, manager.groups)
        self.assertEqual(manager.cooldowns, cooldowns)

        self.now = initial_until
        self.sample(player)
        self.assertEqual(coordinator.handle_request(0x172, request), [], '冷却到期后同一被拒请求可重试')
        ticket = manager.pending['ticket']
        height = next(job['payload'] for job in reversed(player.sent)
                      if job['type'] == 'npc_height_query' and job['payload']['request_id'] == ticket)
        self.assertEqual(height['points'], [dict(key='cat-ghost', x=9900, y=20000, layer=0)])
        points = [dict(point, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
                  for point in height['points']]
        self.assertTrue(player.terrain.receive(dict(height, kind='npc_height_result', points=points)))
        waiting = self.pump(player)
        self.assertTrue({0x58d, 0x4269}.isdisjoint(map(opcode, waiting)))
        query = next(job['payload'] for job in reversed(player.sent)
                     if job['type'] == 'fashion_placement_query')
        self.assertEqual(query['skill_id'], cat.ROOT)
        self.sample(player)
        self.assertTrue(player.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
                                                    cylinder_ok=True, summon_ok=None,
                                                    sample_sequence=player.sequence)))
        accepted = self.pump(player)
        self.assertNotIn(0x17d, map(opcode, accepted))
        spawn, = [packet[12:] for packet in accepted if opcode(packet) == 0x58d]
        npc, = struct.unpack_from('>Q', spawn, 0x2e)
        name_delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + name_delta)[0], cat.NPC)
        self.assertIn(build_buff_add(npc, cat.EFFECT, npc, 1, 0, run_forever=True), accepted)
        rows = [row for packet in accepted if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows.count(common_row), 1, '真实socket必须收到原1000ms组0回执且不重复')
        self.assertEqual(rows.count(CooldownRow(1, cat.ROOT, 300000, 300000)), 1)
        self.assertEqual(manager.cooldowns[(actor, 0)], self.now + 1)
        self.assertEqual(manager.performance_gcd, (actor, self.now + 1, 1000))
        own_until = self.now + 300
        self.assertEqual(manager.cooldowns[(actor, cat.ROOT)], own_until)
        group = manager.groups[cat.ROOT]
        self.assertEqual((group['actors'], group['until']), ((npc,), own_until))
        self.assertEqual(coordinator.handle_request(0x172, request), [])
        self.assertTrue({0x15f, 0x58d, 0x4269}.isdisjoint(map(opcode, self.pump(player))))

        self.now += 1.01
        self.sample(player)
        blocked_by_self_cd = self.pump(player, coordinator.handle_request(
            0x172, self.cast_request(actor, cat.ROOT, 3)))
        self.assertGreater(self.now, manager.cooldowns[(actor, 0)])
        self.assertIn(0x17d, map(opcode, blocked_by_self_cd))
        self.assertTrue({0x15f, 0x58d, 0x4269}.isdisjoint(map(opcode, blocked_by_self_cd)))
        self.assertIsNone(manager.pending)
        self.assertIs(manager.groups[cat.ROOT], group)
        self.assertEqual(manager.cooldowns[(actor, cat.ROOT)], own_until)


if __name__ == '__main__':
    unittest.main()
