"""临时存档、单连接真实 socket 验证浮照即时施放和原冷却。"""
from pathlib import Path
import copy
import json
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from static.learning import test_fashion_bonfire_gcd_session as session_helpers
import test_skill_books as books
import literal_skill_books as book_source
import fashion_red_bean_rest as red_bean
from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_pendant_resources import FUZHAO
from native_buff_protocol import build_buff_add
from native_items import NormalItem
from skill_protocol import decode_learn_all

opcode = session_helpers.opcode


class FuzhaoGcdSessionTests(unittest.TestCase):
    setUp = session_helpers.BonfireGcdSessionTests.setUp
    fresh = session_helpers.BonfireGcdSessionTests.fresh
    owned = session_helpers.BonfireGcdSessionTests.owned
    ready = session_helpers.BonfireGcdSessionTests.ready
    sample = session_helpers.BonfireGcdSessionTests.sample
    pump = session_helpers.BonfireGcdSessionTests.pump
    received = session_helpers.BonfireGcdSessionTests.received
    cast_request = session_helpers.BonfireGcdSessionTests.cast_request

    def learned_session(self):
        player = self.fresh()
        role = player.c.roles.roles[0]
        role['model'] = '00000000' + role['model'][8:]
        self.ready(player, role)
        player.c.active[0].entry_skills.clock = lambda: self.now
        player.c.fashion_summons.clock = lambda: self.now
        self.sample(player, battle=False)
        self.received(player, 'ready')
        mall = player.c.world_mobs.mall
        self.assertTrue(mall.store.path.is_relative_to(self.f.root))
        roots = (FUZHAO, red_bean.ROOT)
        original_books = book_source.material()['books']
        learned_books = []
        for root in roots:
            book, = [item for item, row in original_books.items() if root in row['learns']]
            learned_books.append(book)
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

    def test_natural_group_zero_blocks_fuzhao_then_immediate_deadline_cast_preserves_original_cooldowns(self):
        player, actor = self.learned_session()
        coordinator = player.c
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

        request = self.cast_request(actor, FUZHAO, 2)
        cooldowns = dict(manager.cooldowns)
        queries = len(player.sent)
        denied = self.received(player, 'fuzhao_denied_by_group0', coordinator.handle_request(0x172, request))
        self.assertIn(0x17d, map(opcode, denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, denied)))
        self.assertEqual(len(player.sent), queries)
        self.assertIsNone(manager.pending)
        self.assertNotIn(FUZHAO, manager.groups)
        self.assertEqual(manager.cooldowns, cooldowns)

        self.now = initial_until
        self.sample(player, battle=False)
        replies = coordinator.handle_request(0x172, request)
        self.assertIn(0x58d, map(opcode, replies), '浮照应在 handle 内立即提交，不等待空间查询或 poll')
        self.assertIsNone(manager.pending)
        self.assertEqual(len(player.sent), queries, '浮照不得发送落点、地高或空间许可查询')
        accepted = self.received(player, 'fuzhao_at_group0_deadline', replies)
        self.assertNotIn(0x17d, map(opcode, accepted))
        spawn, = [packet[12:] for packet in accepted if opcode(packet) == 0x58d]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        npc, = struct.unpack_from('>Q', spawn, 0x2e)
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], 20161051)
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xdd + delta)[0], actor)
        self.assertEqual(accepted.count(build_buff_add(npc, 300099, npc, 1, 35000)), 1)
        rows = [row for packet in accepted if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows, [CooldownRow(1, FUZHAO, 45000, 45000), common_row])
        self.assertEqual(manager.cooldowns[(actor, 0)], self.now + 1)
        self.assertEqual(manager.performance_gcd, (actor, self.now + 1, 1000))
        own_until = self.now + 45
        self.assertEqual(manager.cooldowns[(actor, FUZHAO)], own_until)
        group = manager.groups[FUZHAO]
        self.assertEqual((group['actors'], group['created_at'], group['until']),
                         ((npc,), self.now, self.now + 35))

        self.assertEqual(coordinator.handle_request(0x172, request), [])
        duplicate = self.received(player, 'duplicate_fuzhao_flow')
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, duplicate)))
        self.assertEqual(manager.cooldowns[(actor, FUZHAO)], own_until)
        self.assertIs(manager.groups[FUZHAO], group)
        self.now += 1.01
        self.sample(player, battle=False)
        blocked = self.received(player, 'fuzhao_denied_by_own_45s', coordinator.handle_request(
            0x172, self.cast_request(actor, FUZHAO, 3)))
        self.assertGreater(self.now, manager.cooldowns[(actor, 0)])
        self.assertIn(0x17d, map(opcode, blocked))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, blocked)))
        self.assertIsNone(manager.pending)
        self.assertEqual(len(player.sent), queries)
        self.assertIs(manager.groups[FUZHAO], group)
        self.assertEqual(manager.cooldowns[(actor, FUZHAO)], own_until)
        print('SOCKET_VERIFIED ' + json.dumps(dict(actor=actor, npc=npc, template=20161051,
              birth_buff=300099, entity_lifetime_ms=35000, root_cooldown_ms=45000,
              group0_ms=1000, root_until=own_until, group0_deadline=initial_until,
              spatial_queries_added=len(player.sent) - queries, blocked_at=self.now),
              sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
