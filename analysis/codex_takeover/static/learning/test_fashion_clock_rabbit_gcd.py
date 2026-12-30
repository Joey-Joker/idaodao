from pathlib import Path
import copy
import math
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_clock_rabbit as rabbit
from literal_skill_books import material as book_material
from native_buff_protocol import build_buff_add, build_buff_remove
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons, summon_resources
from native_skill_cooldowns import binding
from npc_protocol import build_npc_leave


class ClockRabbitGcdTests(unittest.TestCase):
    def setUp(self):
        self.make_case()

    def make_case(self, gender=0):
        self.now = 100.0
        self.actor = (1 << 48) | (70007 + gender)
        self.scope = (self.actor, 10004, 'clock-rabbit-gcd-memory', 0)
        profile = dict(id=10, career=5, _role_gender=gender,
                       _literal_book_skills=[rabbit.ROOT], skill_entries=[])
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        self.entry_serial = self.entry.serial
        self.sample = dict(position=(1000, 2000, 100, 0),
                           physical_position=(1000.0, 2000.0, 100.0),
                           native_status=dict(battle=dict(known=True, value=False)))
        self.commits, self.sent = [], []
        self.store = SimpleNamespace(
            state=SimpleNamespace(powers=[(100, 100), (100, 100)],
                                  travel=dict(pending=None)),
            _commit=self.commits.append)
        self.saved_state = copy.deepcopy(self.store.state)
        coordinator = SimpleNamespace(
            profile=profile,
            active=[SimpleNamespace(entry_skills=self.entry), None,
                    SimpleNamespace(store=self.store)],
            session_nonce=self.scope[2], scene_ready=True,
            role=dict(actor_id=self.actor),
            npcs=SimpleNamespace(map_id=self.scope[1], scene=self.scope[2]),
            instance_id=0, team=None, connection=None)
        terrain = SimpleNamespace(player_sample=lambda *args: self.sample,
                                  sender=self.sent.append)
        self.manager = FashionSummons(
            coordinator, terrain, lambda *args, **kwargs: None, clock=lambda: self.now)

    def request(self, flow):
        body = struct.pack('>IIHBffQB', rabbit.ROOT, rabbit.ROOT, flow, 3, 0.0, 0.0, 0, 0)
        return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, self.actor, 0x172) + body

    def cooldown_rows(self, packets):
        return [row for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x4269
                for row in decode_cooldown(packet)[1]]

    def assert_no_space_query(self):
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.manager.placement)
        self.assertIsNone(self.manager.pending)

    def assert_uncommitted(self):
        self.assertEqual(self.manager.groups, {})
        self.assertEqual(self.manager.seen, {})
        self.assertEqual(self.manager.serial, 0)
        self.assertIsNone(self.entry.state)
        self.assertIsNone(self.entry.scope)
        self.assertIsNone(self.entry.pending)
        self.assertEqual(self.entry.serial, self.entry_serial)
        self.assertEqual(self.entry.cancellation_serial, 0)
        self.assertEqual(self.store.state, self.saved_state)
        self.assertEqual(self.commits, [])
        self.assert_no_space_query()

    def test_original_single_group0_and_60s_own_binding(self):
        row = book_material()['rows'][rabbit.ROOT]
        self.assertEqual(summon_resources(rabbit.ROOT, 0)['root'], row)
        self.assertEqual([row[key]['values'] for key in
                          ('gcdGroups', 'gcdLengths', 'gcdFactors')],
                         [[0], [1000.0], [1.0]])
        cd = binding(rabbit.ROOT)
        self.assertEqual(cd, book_material()['cooldowns'][rabbit.ROOT])
        self.assertEqual(cd['groups'], [dict(id=0, duration_ms=1000.0, factor=1.0)])
        self.assertEqual((cd['cd_id'], cd['native_cd_ms'], row['cdLength']),
                         (20201696, 60000, 60000.0))

    def test_existing_group0_blocks_real_handle_before_immediate_cast(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.0
        self.now = math.nextafter(101.0, -math.inf)
        packets = self.manager.handle(0x172, self.request(1))
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.0})
        self.assertIsNone(self.manager.performance_gcd)
        self.assert_uncommitted()

    def test_success_emits_60s_own_and_1s_shared_cooldown_immediately(self):
        packets = self.manager.handle(0x172, self.request(1))
        self.assertEqual(self.cooldown_rows(packets),
                         [CooldownRow(1, rabbit.ROOT, 60000, 60000),
                          CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, rabbit.ROOT): 160.0, (self.actor, 0): 101.0})
        self.assertEqual(self.manager.performance_gcd, (self.actor, 101.0, 1000))
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58D for p in packets), 1)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_group0_allows_real_handle_at_exact_deadline(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.0
        self.now = 101.0
        packets = self.manager.handle(0x172, self.request(1))
        self.assertEqual(self.cooldown_rows(packets),
                         [CooldownRow(1, rabbit.ROOT, 60000, 60000),
                          CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, rabbit.ROOT): 161.0, (self.actor, 0): 102.0})
        self.assertEqual(self.manager.groups[rabbit.ROOT]['created_at'], 101.0)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_own_cooldown_blocks_just_before_and_allows_at_exact_deadline(self):
        self.manager.handle(0x172, self.request(1))
        self.now = math.nextafter(160.0, -math.inf)
        before = dict(self.manager.cooldowns)
        packets = self.manager.handle(0x172, self.request(2))
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, before)
        self.assertEqual(len(self.commits), 1)
        self.now = 160.0
        packets = self.manager.handle(0x172, self.request(3))
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58D for p in packets), 1)
        self.assertEqual(self.manager.cooldowns[(self.actor, rabbit.ROOT)], 220.0)
        self.assertEqual(self.manager.groups[rabbit.ROOT]['created_at'], 160.0)
        self.assertEqual(len(self.commits), 2)
        self.assert_no_space_query()

    def test_store_failure_does_not_create_state_or_cooldown(self):
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')) as commit:
            packets = self.manager.handle(0x172, self.request(1))
        commit.assert_called_once()
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, {})
        self.assertIsNone(self.manager.performance_gcd)
        self.assert_uncommitted()

    def test_store_failure_preserves_existing_state_and_expired_shared_cd(self):
        self.manager.handle(0x172, self.request(1))
        self.now = 131.0
        self.manager.poll()
        self.assertEqual(self.manager.groups, {})
        self.now = 160.0
        self.manager.cooldowns[(self.actor, 0)] = 159.0
        self.manager.performance_gcd = (self.actor, 159.0, 1000)
        state = copy.deepcopy(self.entry.state)
        cooldowns = dict(self.manager.cooldowns)
        seen = dict(self.manager.seen)
        serials = (self.manager.serial, self.entry.serial, self.entry.cancellation_serial)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')) as commit:
            packets = self.manager.handle(0x172, self.request(2))
        commit.assert_called_once()
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.entry.state, state)
        self.assertEqual(self.entry.scope, self.scope)
        self.assertEqual(self.manager.cooldowns, cooldowns)
        self.assertEqual(self.manager.performance_gcd, (self.actor, 159.0, 1000))
        self.assertEqual(self.manager.seen, seen)
        self.assertEqual((self.manager.serial, self.entry.serial, self.entry.cancellation_serial), serials)
        self.assertEqual(self.manager.groups, {})
        self.assertEqual(self.store.state, self.saved_state)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_three_models_keep_original_template_buffs_and_lifetimes(self):
        for gender, (owner_ms, npc_ms, effect) in enumerate((
                (31000, 31000, 402101), (29200, 31000, 402101), (20000, 20000, 402109))):
            with self.subTest(gender=gender):
                self.make_case(gender)
                packets = self.manager.handle(0x172, self.request(1))
                group = self.manager.groups[rabbit.ROOT]
                actor, = group['actors']
                self.assertEqual(group['templates'], (20186151,))
                self.assertEqual((group['created_at'], group['until']),
                                 (100.0, 100.0 + npc_ms / 1000))
                spawn, = [packet[12:] for packet in packets
                          if int.from_bytes(packet[4:8], 'big') == 0x58D]
                delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], 20186151)
                self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (1000, 2000, 100, 0))
                owner = self.entry.state['buffs'][str(self.actor)][str(rabbit.OWNER_BUFF)]
                self.assertEqual(owner['until'], 100.0 + owner_ms / 1000)
                self.assertIn(build_buff_add(self.actor, rabbit.OWNER_BUFF, self.actor,
                                             owner['serial'], owner_ms), packets)
                self.assertIn(build_buff_add(actor, effect, actor, 1, 0, run_forever=True), packets)
                self.assertEqual(self.manager.cooldowns[(self.actor, rabbit.ROOT)], 160.0)
                self.now = math.nextafter(group['until'], -math.inf)
                self.assertEqual(self.manager.poll(), [])
                self.assertIs(self.manager.groups[rabbit.ROOT], group)
                self.now = group['until']
                self.assertEqual(self.manager.poll(),
                                 [build_buff_remove(self.actor, rabbit.OWNER_BUFF, owner['serial']),
                                  build_buff_remove(actor, effect, 1), build_npc_leave(actor)])
                self.assertEqual(self.manager.groups, {})
                self.assertNotIn(str(rabbit.OWNER_BUFF), self.entry.state['buffs'][str(self.actor)])
                self.assertEqual(self.manager.cooldowns[(self.actor, rabbit.ROOT)], 160.0)
                self.assertEqual(len(self.commits), 1)
                self.assert_no_space_query()

    def test_sync_cooldown_reports_remaining_shared_and_preserves_own_cd(self):
        self.manager.handle(0x172, self.request(1))
        self.now = 100.5
        self.assertEqual(self.cooldown_rows(self.manager.sync_cooldown()),
                         [CooldownRow(1, rabbit.ROOT, 59500, 60000),
                          CooldownRow(0, 0, 500, 1000)])
        self.now = 101.0
        self.assertEqual(self.cooldown_rows(self.manager.sync_cooldown()),
                         [CooldownRow(1, rabbit.ROOT, 59000, 60000)])
        self.now = 160.0
        self.assertEqual(self.manager.sync_cooldown(), [])
        self.assert_no_space_query()


if __name__ == '__main__':
    unittest.main()
