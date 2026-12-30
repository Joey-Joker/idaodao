"""临时存档、单连接真实 socket 验证时钟与兔即时施放和原冷却。"""
from pathlib import Path
import copy
import json
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from static.learning import test_fashion_fuzhao_gcd_session as session_helpers
import test_skill_books as books
import literal_skill_books as book_source
import fashion_clock_rabbit as rabbit
import fashion_red_bean_rest as red_bean
from cooldown_protocol import CooldownRow, decode_cooldown
from native_buff_protocol import build_buff_add
from native_items import NormalItem
from skill_protocol import build_cast_visual_probe, decode_learn_all

opcode = session_helpers.opcode


class ClockRabbitGcdSessionTests(unittest.TestCase):
    setUp = session_helpers.FuzhaoGcdSessionTests.setUp
    fresh = session_helpers.FuzhaoGcdSessionTests.fresh
    owned = session_helpers.FuzhaoGcdSessionTests.owned
    ready = session_helpers.FuzhaoGcdSessionTests.ready
    sample = session_helpers.FuzhaoGcdSessionTests.sample
    pump = session_helpers.FuzhaoGcdSessionTests.pump
    received = session_helpers.FuzhaoGcdSessionTests.received
    cast_request = session_helpers.FuzhaoGcdSessionTests.cast_request

    def learned_session(self):
        player = self.fresh()
        role = player.c.roles.roles[0]
        role['model'] = '00000000' + role['model'][8:]
        self.ready(player, role)
        self.assertEqual(player.c.profile['_role_gender'], 0)
        player.c.active[0].entry_skills.clock = lambda: self.now
        player.c.fashion_summons.clock = lambda: self.now
        self.sample(player, battle=False)
        self.received(player, 'ready')
        mall = player.c.world_mobs.mall
        self.assertTrue(mall.store.path.is_relative_to(self.f.root))
        roots = (rabbit.ROOT, red_bean.ROOT)
        original = book_source.material()
        learned_books = []
        for root in roots:
            book, = [item for item, row in original['books'].items() if root in row['learns']]
            learned_books.append(book)
        self.assertEqual(roots, (20201696, 20201217))
        self.assertEqual(learned_books, [2020310, 2020057])
        row = original['rows'][rabbit.ROOT]
        self.assertEqual([row[key]['values'] for key in
                          ('gcdGroups', 'gcdLengths', 'gcdFactors')],
                         [[0], [1000.0], [1.0]])
        self.assertEqual(row['cdLength'], 60000.0)
        draft = copy.deepcopy(mall.store.state)
        draft.items = [NormalItem(book, 88 + index, 1, index, flags=1)
                       for index, book in enumerate(learned_books)]
        mall.store._commit(draft)
        mall._restore()
        actor = player.c.role['actor_id']
        for index, learned in enumerate(roots):
            replies = player.c.handle_request(0x3e80, books.use(index, flow=index + 1, actor=actor))
            received = self.received(player, 'learn_book_' + str(index), replies)
            learned_packet, = [packet for packet in received if opcode(packet) == 0x187]
            learned_actor, entries = decode_learn_all(learned_packet)
            self.assertEqual(learned_actor, actor)
            self.assertIn(learned, {entry.skill_id for entry in entries})
            self.assertIn(learned, player.c.profile['_literal_book_skills'])
            print('LEARNED_BOOK ' + json.dumps(dict(book=learned_books[index], root=learned),
                  sort_keys=True), flush=True)
        self.received(player, 'after_learning')
        return player, actor

    def test_natural_group_zero_blocks_clock_rabbit_then_immediate_deadline_cast_preserves_original_cooldowns(self):
        player, actor = self.learned_session()
        coordinator = player.c
        self.assertIs(coordinator.connection, player.server)
        manager = coordinator.fashion_summons
        started = self.received(player, 'red_bean_starts_group0', coordinator.handle_request(
            0x172, self.cast_request(actor, red_bean.ROOT, 1)))
        common_row = CooldownRow(0, 0, 1000, 1000)
        rows = [row for packet in started if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows.count(common_row), 1)
        self.assertIn(red_bean.ROOT, manager.groups)
        initial_until = manager.cooldowns[(actor, 0)]
        self.assertEqual(initial_until, self.now + 1)

        request = self.cast_request(actor, rabbit.ROOT, 2)
        cooldowns = dict(manager.cooldowns)
        queries = len(player.sent)
        denied = self.received(player, 'clock_rabbit_denied_by_group0',
                               coordinator.handle_request(0x172, request))
        self.assertIn(0x17d, map(opcode, denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, denied)))
        self.assertEqual(len(player.sent), queries)
        self.assertIsNone(manager.pending)
        self.assertIsNone(manager.placement)
        self.assertNotIn(rabbit.ROOT, manager.groups)
        self.assertEqual(manager.cooldowns, cooldowns)

        self.now = initial_until
        self.sample(player, battle=False)
        replies = coordinator.handle_request(0x172, request)
        self.assertIn(0x58d, map(opcode, replies), '时钟与兔应在 handle 内立即提交，不等待空间查询或 poll')
        self.assertIsNone(manager.pending)
        self.assertIsNone(manager.placement)
        self.assertEqual(len(player.sent), queries, '时钟与兔不得发送落点、地高或空间许可查询')
        accepted = self.received(player, 'clock_rabbit_at_group0_deadline', replies)
        self.assertNotIn(0x17d, map(opcode, accepted))
        spawn_packet, = [packet for packet in accepted if opcode(packet) == 0x58d]
        spawn = spawn_packet[12:]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        npc, = struct.unpack_from('>Q', spawn, 0x2e)
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], 20186151)
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xdd + delta)[0], actor)
        group = manager.groups[rabbit.ROOT]
        self.assertEqual((group['actors'], group['templates'], group['created_at'], group['until']),
                         ((npc,), (20186151,), self.now, self.now + 31))
        entry = coordinator.active[0].entry_skills
        owner = entry.state['buffs'][str(actor)][str(rabbit.OWNER_BUFF)]
        self.assertEqual(rabbit.OWNER_BUFF, 401858)
        self.assertEqual(owner['until'], self.now + 31)
        self.assertEqual(group['owned_buff'], (entry, 401858, owner['serial']))
        self.assertEqual(accepted.count(build_buff_add(actor, 401858, actor, owner['serial'], 31000)), 1)
        self.assertEqual(accepted.count(build_buff_add(npc, 402101, npc, 1, 0, run_forever=True)), 1)
        default = build_cast_visual_probe(rabbit.ROOT, actor, 2, routine=0x101, caster_direction=0.0)
        self.assertEqual(accepted.count(default), 1)
        self.assertGreater(accepted.index(default), accepted.index(spawn_packet))
        rows = [row for packet in accepted if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows, [CooldownRow(1, rabbit.ROOT, 60000, 60000), common_row])
        self.assertEqual(manager.cooldowns[(actor, 0)], self.now + 1)
        self.assertEqual(manager.performance_gcd, (actor, self.now + 1, 1000))
        own_until = self.now + 60
        self.assertEqual(manager.cooldowns[(actor, rabbit.ROOT)], own_until)
        cooldowns = dict(manager.cooldowns)

        self.assertEqual(coordinator.handle_request(0x172, request), [])
        duplicate = self.received(player, 'duplicate_clock_rabbit_flow')
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, duplicate)))
        self.assertEqual(manager.cooldowns, cooldowns)
        self.assertIs(manager.groups[rabbit.ROOT], group)
        self.now += 1.01
        self.sample(player, battle=False)
        blocked = self.received(player, 'clock_rabbit_denied_by_own_60s', coordinator.handle_request(
            0x172, self.cast_request(actor, rabbit.ROOT, 3)))
        self.assertGreater(self.now, manager.cooldowns[(actor, 0)])
        self.assertLess(self.now, own_until)
        self.assertIn(0x17d, map(opcode, blocked))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, blocked)))
        self.assertIsNone(manager.pending)
        self.assertIsNone(manager.placement)
        self.assertEqual(len(player.sent), queries)
        self.assertIs(manager.groups[rabbit.ROOT], group)
        self.assertEqual(manager.cooldowns, cooldowns)
        self.assertEqual(owner['until'], group['until'])
        print('SOCKET_VERIFIED ' + json.dumps(dict(actor=actor, model_gender=0, npc=npc,
              template=20186151, owner_buff=401858, owner_serial=owner['serial'],
              owner_lifetime_ms=31000, npc_permanent_buff=402101, entity_lifetime_ms=31000,
              default_routine=0x101, root_cooldown_ms=60000, group0_ms=1000,
              root_until=own_until, group0_deadline=initial_until,
              spatial_queries_added=len(player.sent) - queries, blocked_at=self.now),
              sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
