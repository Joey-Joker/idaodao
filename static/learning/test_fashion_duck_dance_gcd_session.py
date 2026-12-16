"""临时存档、单连接真实 socket 验证鸭鸭舞的学习、组0和临时动作。"""
from pathlib import Path
import copy
import hashlib
import json
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from static.learning import test_fashion_youyu_auto_session as sessions
import test_fashion_panda_summons as casting
import test_skill_books as books
import fashion_duck_dance as duck
import fashion_red_bean_rest as red_bean
from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add
from native_items import NormalItem


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class DuckDanceGcdSessionTests(unittest.TestCase):
    setUp = sessions.YouyuAutoSessionTests.setUp
    fresh = sessions.YouyuAutoSessionTests.fresh
    owned = sessions.YouyuAutoSessionTests.owned
    ready = sessions.YouyuAutoSessionTests.ready
    sample = sessions.YouyuAutoSessionTests.sample
    pump = sessions.YouyuAutoSessionTests.pump

    def received(self, player, stage, packets=None):
        packets = self.pump(player, packets)
        print('SOCKET_STAGE ' + json.dumps(dict(stage=stage, count=len(packets)), sort_keys=True), flush=True)
        for index, packet in enumerate(packets):
            mid = opcode(packet)
            row = dict(stage=stage, index=index, opcode=hex(mid), length=len(packet),
                       sha256=hashlib.sha256(packet).hexdigest())
            if mid == 0x4269:
                row['cooldowns'] = [vars(item) for item in decode_cooldown(packet)[1]]
            elif mid == 0x58d:
                body = packet[12:]
                delta = struct.unpack_from('>I', body, 0x36)[0] - 7
                row['npc'] = struct.unpack_from('>Q', body, 0x2e)[0]
                row['template'] = struct.unpack_from('>i', body, 0x41 + delta)[0]
                row['position'] = struct.unpack_from('>iiiB', body, 0x19)
            elif mid == 0x161:
                target, count = struct.unpack_from('>Qi', packet, 12)
                row.update(target=target, count=count)
                if count == 1:
                    buff, source, serial, forever, left, layers, parameters = struct.unpack_from('>IQIBIHB', packet, 24)
                    row.update(buff=buff, source=source, serial=serial, forever=forever,
                               left_ms=left, layers=layers, parameters=parameters)
            if mid in (0x4269, 0x58d, 0x161, 0x10cf, 0x17d):
                row['raw_hex'] = packet.hex()
            print('SOCKET_PACKET ' + json.dumps(row, sort_keys=True), flush=True)
        return packets

    def learned_session(self):
        player = self.fresh()
        role = player.c.roles.roles[0]
        role['model'] = '00000000' + role['model'][8:]
        self.ready(player, role)
        player.c.active[0].entry_skills.clock = lambda: self.now
        player.c.fashion_summons.clock = lambda: self.now
        self.sample(player)
        self.received(player, 'ready')
        mall = player.c.world_mobs.mall
        self.assertTrue(mall.store.path.is_relative_to(self.f.root))
        draft = copy.deepcopy(mall.store.state)
        draft.items = [NormalItem(book, 88 + index, 1, index, flags=1)
                       for index, book in enumerate((2020295, 2020057))]
        mall.store._commit(draft)
        mall._restore()
        actor = player.c.role['actor_id']
        for index in range(2):
            replies = player.c.handle_request(0x3e80, books.use(index, flow=index + 1, actor=actor))
            self.assertIn(0x187, map(opcode, self.received(player, 'learn_book_' + str(index), replies)))
        self.assertIn(duck.ROOT, player.c.profile['_literal_book_skills'])
        self.assertIn(red_bean.ROOT, player.c.profile['_literal_book_skills'])
        self.assertFalse(player.c.active[0].entry_skills.handles(duck.ACTION))
        self.received(player, 'after_learning')
        return player, actor

    def cast_request(self, actor, spell, flow):
        raw = casting.selected_cast(spell, flow=flow)
        return raw[:16] + struct.pack('>Q', actor) + raw[24:]

    def place(self, player, actor, spell, flow, stage):
        self.assertEqual(player.c.handle_request(0x172, self.cast_request(actor, spell, flow)), [])
        query = player.sent[-1]
        self.assertEqual(query['type'], 'fashion_placement_query')
        payload = query['payload']
        self.assertEqual((payload['skill_id'], payload['position']), (spell, [10000., 20000., 3000.]))
        self.sample(player)
        self.assertTrue(player.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
                                                    cylinder_ok=True, summon_ok=None,
                                                    sample_sequence=player.sequence)))
        return self.received(player, stage)

    def check_spawn(self, packets, actor, template, birth):
        spawn, = [packet[12:] for packet in packets if opcode(packet) == 0x58d]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        npc, = struct.unpack_from('>Q', spawn, 0x2e)
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], template)
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], actor)
        self.assertEqual(packets.count(build_buff_add(npc, birth, npc, 1, 0, run_forever=True)), 1)
        return npc

    def test_natural_group_zero_blocks_duck_then_socket_success_preserves_300_second_cooldown(self):
        player, actor = self.learned_session()
        coordinator = player.c
        manager = coordinator.fashion_summons
        entry = coordinator.active[0].entry_skills
        common_row = CooldownRow(0, 0, 1000, 1000)
        started = self.received(player, 'red_bean_starts_group0', coordinator.handle_request(
            0x172, self.cast_request(actor, red_bean.ROOT, 1)))
        rows = [row for packet in started if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows.count(common_row), 1)
        self.assertIn(red_bean.ROOT, manager.groups)
        initial_until = manager.cooldowns[(actor, 0)]
        self.assertEqual(initial_until, self.now + 1)

        request = self.cast_request(actor, duck.ROOT, 2)
        cooldowns = dict(manager.cooldowns)
        query_count = len(player.sent)
        denied = self.received(player, 'duck_denied_by_group0', coordinator.handle_request(0x172, request))
        self.assertIn(0x17d, map(opcode, denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x10cf, 0x4269}.isdisjoint(map(opcode, denied)))
        self.assertEqual(len(player.sent), query_count, '组0拒绝必须在空间查询之前')
        self.assertIsNone(manager.pending)
        self.assertNotIn(duck.ROOT, manager.groups)
        self.assertFalse(entry.handles(duck.ACTION))
        self.assertEqual(manager.cooldowns, cooldowns)

        self.now = initial_until
        self.sample(player)
        accepted = self.place(player, actor, duck.ROOT, 2, 'duck_root_after_group0_expires')
        self.assertNotIn(0x17d, map(opcode, accepted))
        box = self.check_spawn(accepted, actor, 20186123, 401976)
        serial = entry.state['buffs'][str(actor)][str(duck.OWNER_BUFF)]['serial']
        self.assertEqual(accepted.count(build_buff_add(actor, duck.OWNER_BUFF, actor, serial, 300000)), 1)
        self.assertEqual(accepted.count(build_skill_change(duck.ACTION, forget=False, source_type=1)), 1)
        self.assertTrue(entry.handles(duck.ACTION))
        rows = [row for packet in accepted if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertCountEqual(rows, [common_row, CooldownRow(1, duck.ROOT, 300000, 300000)])
        self.assertEqual(manager.cooldowns[(actor, 0)], self.now + 1)
        self.assertEqual(manager.performance_gcd, (actor, self.now + 1, 1000))
        own_until = self.now + 300
        self.assertEqual(manager.cooldowns[(actor, duck.ROOT)], own_until)
        group = manager.groups[duck.ROOT]
        self.assertEqual((group['actors'], group['until']), ((box,), own_until))
        self.assertEqual(coordinator.handle_request(0x172, request), [])
        duplicate = self.received(player, 'duplicate_root_flow')
        self.assertTrue({0x15f, 0x58d, 0x161, 0x10cf, 0x4269}.isdisjoint(map(opcode, duplicate)))

        action_packets = self.place(player, actor, duck.ACTION, 3, 'temporary_duck_action')
        self.assertNotIn(0x17d, map(opcode, action_packets))
        duck_actor = self.check_spawn(action_packets, actor, 20186124, 401977)
        self.assertNotEqual(box, duck_actor)
        action_rows = [row for packet in action_packets if opcode(packet) == 0x4269
                       for row in decode_cooldown(packet)[1]]
        self.assertEqual(action_rows, [CooldownRow(1, duck.ACTION, 45000, 45000)])
        self.assertEqual(manager.cooldowns[(actor, duck.ROOT)], own_until)
        self.assertEqual(manager.cooldowns[(actor, duck.ACTION)], self.now + 45)
        self.assertEqual(manager.cooldowns[(actor, 0)], initial_until + 1)
        self.assertIs(manager.groups[duck.ROOT], group)

        self.now += 1.01
        self.sample(player)
        blocked = self.received(player, 'duck_denied_by_own_300s', coordinator.handle_request(
            0x172, self.cast_request(actor, duck.ROOT, 4)))
        self.assertGreater(self.now, manager.cooldowns[(actor, 0)])
        self.assertIn(0x17d, map(opcode, blocked))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x10cf, 0x4269}.isdisjoint(map(opcode, blocked)))
        self.assertIsNone(manager.pending)
        self.assertEqual(manager.cooldowns[(actor, duck.ROOT)], own_until)
        self.assertIs(manager.groups[duck.ROOT], group)
        print('SOCKET_VERIFIED ' + json.dumps(dict(actor=actor, music_box=box, duck=duck_actor,
              owner_buff=duck.OWNER_BUFF, owner_buff_serial=serial, root_until=own_until,
              root_cooldown_ms=300000, group0_ms=1000, action_cooldown_ms=45000), sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
