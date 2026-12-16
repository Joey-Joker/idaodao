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
from fashion_pendant_resources import FUZHAO
from literal_skill_books import material as book_material
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons, summon_resources
from native_skill_cooldowns import binding
from npc_protocol import build_npc_leave


class FuzhaoGcdTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.actor = (1 << 48) | 70004
        self.scope = (self.actor, 10004, 'fuzhao-gcd-memory', 0)
        profile = dict(id=10, career=5, _role_gender=0,
                       _literal_book_skills=[FUZHAO], skill_entries=[])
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
        body = struct.pack('>IIHBffQB', FUZHAO, FUZHAO, flow, 3, 0.0, 0.0, 0, 0)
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
        self.assertIsNone(self.manager.performance_gcd)
        self.assertIsNone(self.entry.state)
        self.assertIsNone(self.entry.scope)
        self.assertIsNone(self.entry.pending)
        self.assertEqual(self.entry.serial, self.entry_serial)
        self.assertEqual(self.entry.cancellation_serial, 0)
        self.assertEqual(self.store.state, self.saved_state)
        self.assertEqual(self.commits, [])
        self.assert_no_space_query()

    def test_original_single_group0_and_authored_lifetime(self):
        data = summon_resources(FUZHAO)
        row = book_material()['rows'][FUZHAO]
        self.assertEqual(data['root'], row)
        self.assertEqual([row[key]['values'] for key in
                          ('gcdGroups', 'gcdLengths', 'gcdFactors')],
                         [[0], [1000.0], [1.0]])
        cd = binding(FUZHAO)
        self.assertEqual(cd, book_material()['cooldowns'][FUZHAO])
        self.assertEqual(cd['groups'], [dict(id=0, duration_ms=1000.0, factor=1.0)])
        self.assertEqual((cd['cd_id'], cd['native_cd_ms'], row['cdLength']),
                         (FUZHAO, 45000, 45000.0))
        self.assertEqual((data['parents'], data['lease_ms']), ((20161051,), 35000))

    def test_existing_group0_blocks_real_handle_before_immediate_cast(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.0
        self.now = math.nextafter(101.0, -math.inf)
        packets = self.manager.handle(0x172, self.request(1))
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.0})
        self.assert_uncommitted()

    def test_success_emits_45s_own_and_1s_shared_cooldown_immediately(self):
        packets = self.manager.handle(0x172, self.request(1))
        self.assertEqual(self.cooldown_rows(packets),
                         [CooldownRow(1, FUZHAO, 45000, 45000),
                          CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, FUZHAO): 145.0, (self.actor, 0): 101.0})
        self.assertEqual(self.manager.performance_gcd, (self.actor, 101.0, 1000))
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58D for p in packets), 1)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_group0_allows_real_handle_at_exact_deadline(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.0
        self.now = 101.0
        packets = self.manager.handle(0x172, self.request(1))
        self.assertEqual(self.cooldown_rows(packets),
                         [CooldownRow(1, FUZHAO, 45000, 45000),
                          CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, FUZHAO): 146.0, (self.actor, 0): 102.0})
        self.assertEqual(self.manager.groups[FUZHAO]['created_at'], 101.0)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_own_cooldown_blocks_just_before_and_allows_at_exact_deadline(self):
        self.manager.handle(0x172, self.request(1))
        self.now = math.nextafter(145.0, -math.inf)
        before = dict(self.manager.cooldowns)
        packets = self.manager.handle(0x172, self.request(2))
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, before)
        self.assertEqual(len(self.commits), 1)
        self.now = 145.0
        packets = self.manager.handle(0x172, self.request(3))
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58D for p in packets), 1)
        self.assertEqual(self.manager.cooldowns[(self.actor, FUZHAO)], 190.0)
        self.assertEqual(self.manager.groups[FUZHAO]['created_at'], 145.0)
        self.assertEqual(len(self.commits), 2)
        self.assert_no_space_query()

    def test_store_failure_leaves_no_state_or_cooldown(self):
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')) as commit:
            packets = self.manager.handle(0x172, self.request(1))
        commit.assert_called_once()
        opcodes = [int.from_bytes(packet[4:8], 'big') for packet in packets]
        self.assertIn(0x17D, opcodes)
        self.assertNotIn(0x58D, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertEqual(self.manager.cooldowns, {})
        self.assert_uncommitted()

    def test_entity_expires_at_35s_without_spatial_query_or_shortening_own_cd(self):
        self.manager.handle(0x172, self.request(1))
        group = self.manager.groups[FUZHAO]
        self.assertEqual(group['templates'], (20161051,))
        self.assertEqual((group['created_at'], group['until']), (100.0, 135.0))
        self.now = math.nextafter(135.0, -math.inf)
        self.assertEqual(self.manager.poll(), [])
        self.assertIs(self.manager.groups[FUZHAO], group)
        self.now = 135.0
        self.assertEqual(self.manager.poll(),
                         [*group['birth_removals'], build_npc_leave(group['actors'][0])])
        self.assertEqual(self.manager.groups, {})
        self.assertEqual(self.manager.cooldowns[(self.actor, FUZHAO)], 145.0)
        self.assertEqual(len(self.commits), 1)
        self.assert_no_space_query()

    def test_sync_cooldown_reports_remaining_shared_and_preserves_own_cd(self):
        self.manager.handle(0x172, self.request(1))
        self.now = 100.5
        self.assertEqual(self.cooldown_rows(self.manager.sync_cooldown()),
                         [CooldownRow(1, FUZHAO, 44500, 45000),
                          CooldownRow(0, 0, 500, 1000)])
        self.now = 101.0
        self.assertEqual(self.cooldown_rows(self.manager.sync_cooldown()),
                         [CooldownRow(1, FUZHAO, 44000, 45000)])
        self.now = 145.0
        self.assertEqual(self.manager.sync_cooldown(), [])
        self.assert_no_space_query()


if __name__ == '__main__':
    unittest.main()
