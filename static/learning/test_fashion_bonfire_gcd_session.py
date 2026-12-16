"""临时存档、单连接真实 socket 验证痛快一醉的原公共冷却和空间提交。"""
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
import fashion_bonfire_resources as fire
import fashion_red_bean_rest as red_bean
from cooldown_protocol import CooldownRow, decode_cooldown
from native_buff_protocol import build_buff_add
from native_items import NormalItem
from skill_protocol import decode_learn_all


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class BonfireGcdSessionTests(unittest.TestCase):
    setUp = sessions.YouyuAutoSessionTests.setUp
    fresh = sessions.YouyuAutoSessionTests.fresh
    owned = sessions.YouyuAutoSessionTests.owned
    ready = sessions.YouyuAutoSessionTests.ready
    sample = sessions.YouyuAutoSessionTests.sample
    pump = sessions.YouyuAutoSessionTests.pump

    def received(self, player, stage, packets=None):
        packets = self.pump(player, packets)
        print('\nSOCKET_STAGE ' + json.dumps(dict(stage=stage, count=len(packets)), sort_keys=True), flush=True)
        for index, packet in enumerate(packets):
            row = dict(stage=stage, index=index, opcode=hex(opcode(packet)), length=len(packet),
                       sha256=hashlib.sha256(packet).hexdigest(), raw_hex=packet.hex())
            if opcode(packet) == 0x4269:
                row['cooldowns'] = [vars(item) for item in decode_cooldown(packet)[1]]
            print('SOCKET_PACKET ' + json.dumps(row, sort_keys=True), flush=True)
        return packets

    def cast_request(self, actor, spell, flow):
        raw = casting.selected_cast(spell, flow=flow)
        return raw[:16] + struct.pack('>Q', actor) + raw[24:]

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
        draft = copy.deepcopy(mall.store.state)
        draft.items = [NormalItem(book, 88 + index, 1, index, flags=1)
                       for index, book in enumerate((2020006, 2020057))]
        mall.store._commit(draft)
        mall._restore()
        actor = player.c.role['actor_id']
        for index, learned in enumerate((fire.ROOT, red_bean.ROOT)):
            replies = player.c.handle_request(0x3e80, books.use(index, flow=index + 1, actor=actor))
            received = self.received(player, 'learn_book_' + str(index), replies)
            learned_packet, = [packet for packet in received if opcode(packet) == 0x187]
            learned_actor, entries = decode_learn_all(learned_packet)
            self.assertEqual(learned_actor, actor)
            self.assertIn(learned, {entry.skill_id for entry in entries})
            self.assertIn(learned, player.c.profile['_literal_book_skills'])
        self.received(player, 'after_learning')
        return player, actor

    def test_natural_group_zero_blocks_bonfire_then_deadline_space_commit_emits_original_cooldowns(self):
        player, actor = self.learned_session()
        coordinator = player.c
        manager = coordinator.fashion_summons
        allowed_maps = {int(argument['value'])
                        for frame in fire.material()['root']['functions']['NeedsStatusFunc']['frames']
                        for condition in frame['conditions'] if condition['operation_name'] == 'IsInMap'
                        for argument in condition['arguments'][1:] if int(argument['value']) != 0}
        self.assertIn(coordinator.npcs.map_id, allowed_maps)
        sample = player.terrain.player_sample(coordinator.npcs.scene, actor, coordinator.npcs.map_id)
        self.assertIs(sample['native_status']['battle']['known'], True)
        self.assertIs(sample['native_status']['battle']['value'], False)
        print('BONFIRE_CONTEXT ' + json.dumps(dict(actor=actor, map_id=coordinator.npcs.map_id,
              battle=sample['native_status']['battle'], allowed_maps=sorted(allowed_maps)), sort_keys=True), flush=True)

        started = self.received(player, 'red_bean_starts_group0', coordinator.handle_request(
            0x172, self.cast_request(actor, red_bean.ROOT, 1)))
        common_row = CooldownRow(0, 0, 1000, 1000)
        rows = [row for packet in started if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows.count(common_row), 1)
        self.assertIn(red_bean.ROOT, manager.groups)
        initial_until = manager.cooldowns[(actor, 0)]
        self.assertEqual(initial_until, self.now + 1)

        request = self.cast_request(actor, fire.ROOT, 2)
        cooldowns = dict(manager.cooldowns)
        queries = len(player.sent)
        denied = self.received(player, 'bonfire_denied_by_group0', coordinator.handle_request(0x172, request))
        self.assertIn(0x17d, map(opcode, denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, denied)))
        self.assertEqual(len(player.sent), queries, '合法地图且非战斗时，组0拒绝仍须先于空间排队')
        self.assertIsNone(manager.pending)
        self.assertNotIn(fire.ROOT, manager.groups)
        self.assertEqual(manager.cooldowns, cooldowns)

        self.now = initial_until
        self.sample(player, battle=False)
        self.assertEqual(coordinator.handle_request(0x172, request), [])
        self.assertIsNotNone(manager.pending)
        query = player.sent[-1]
        self.assertEqual(query['type'], 'fashion_placement_query')
        payload = query['payload']
        self.assertEqual((payload['skill_id'], payload['position']), (fire.ROOT, [10000., 20000., 3000.]))
        self.assertEqual(manager.pending['space'], payload['request_id'])
        self.assertFalse(any(job['type'] == 'npc_height_query' for job in player.sent[queries:]))
        print('SPATIAL_QUERY ' + json.dumps(payload, sort_keys=True), flush=True)
        waiting = self.received(player, 'awaiting_space')
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, waiting)))
        self.assertNotIn(fire.ROOT, manager.groups)
        self.assertNotIn((actor, fire.ROOT), manager.cooldowns)
        self.sample(player, battle=False)
        result = dict(payload, kind='fashion_placement_result', known=True, cylinder_ok=True,
                      summon_ok=True, sample_sequence=player.sequence)
        self.assertTrue(player.terrain.receive(result))
        print('SPATIAL_ACCEPTED ' + json.dumps(result, sort_keys=True), flush=True)
        accepted = self.received(player, 'bonfire_after_group0_deadline')
        self.assertNotIn(0x17d, map(opcode, accepted))
        self.assertIsNone(manager.pending)
        spawn, = [packet[12:] for packet in accepted if opcode(packet) == 0x58d]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        npc, = struct.unpack_from('>Q', spawn, 0x2e)
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], fire.NPC)
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xdd + delta)[0], actor)
        self.assertEqual(accepted.count(build_buff_add(npc, fire.HIDE_NAME, npc, 1, 0, run_forever=True)), 1)
        self.assertEqual(accepted.count(build_buff_add(npc, fire.FIRE, npc, 2, 300000)), 1)
        rows = [row for packet in accepted if opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]
        self.assertCountEqual(rows, [CooldownRow(1, fire.ROOT, 300000, 300000), common_row])
        self.assertEqual(manager.cooldowns[(actor, 0)], self.now + 1)
        self.assertEqual(manager.performance_gcd, (actor, self.now + 1, 1000))
        own_until = self.now + 300
        self.assertEqual(manager.cooldowns[(actor, fire.ROOT)], own_until)
        group = manager.groups[fire.ROOT]
        self.assertEqual((group['actors'], group['until']), ((npc,), own_until))
        self.assertEqual(coordinator.handle_request(0x172, request), [])
        duplicate = self.received(player, 'duplicate_bonfire_flow')
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, duplicate)))
        self.now += 1.01
        self.sample(player, battle=False)
        blocked = self.received(player, 'bonfire_denied_by_own_300s', coordinator.handle_request(
            0x172, self.cast_request(actor, fire.ROOT, 3)))
        self.assertGreater(self.now, manager.cooldowns[(actor, 0)])
        self.assertIn(0x17d, map(opcode, blocked))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, blocked)))
        self.assertIsNone(manager.pending)
        self.assertIs(manager.groups[fire.ROOT], group)
        self.assertEqual(manager.cooldowns[(actor, fire.ROOT)], own_until)
        print('SOCKET_VERIFIED ' + json.dumps(dict(actor=actor, map_id=coordinator.npcs.map_id,
              npc=npc, template=fire.NPC, permanent_birth=fire.HIDE_NAME, timed_fire=fire.FIRE,
              fire_lifetime_ms=300000, root_cooldown_ms=300000, group0_ms=1000,
              root_until=own_until, blocked_at=self.now), sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
