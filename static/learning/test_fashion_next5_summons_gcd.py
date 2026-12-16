from pathlib import Path
from types import SimpleNamespace
import copy
import math
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from cooldown_protocol import CooldownRow, decode_cooldown
from native_entry_skills import EntrySkills
import native_fashion_summons as summons
from native_skill_cooldowns import binding
from npc_terrain import TerrainBridge
from fashion_placement_bridge import SUMMON_PREDICATE_SKILLS


REMAINING_ROOTS = (
    20162040, 20162610, 20162720, 20164130, 20164140, 20182601,
    20182667, 20182822, 20182846, 20182863, 20200716, 20200822,
    20201310, 20201311,
)
ORIGINAL_NONZERO_GROUPS = {20182846: (9, 700), 20200716: (67, 1000)}


class RemainingSummonGcdTests(unittest.TestCase):
    def start(self, spell):
        self.now = 100.
        self.actor = (1 << 48) | 70315
        self.scope = (self.actor, 10001, 'e' * 32, 0)
        self.spell = spell
        self.commits, self.sent, self.events = [], [], []
        profile = dict(id=15, career=5, _role_gender=0,
                       _literal_book_skills=[spell], skill_entries=[])
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        self.store = SimpleNamespace(
            state=SimpleNamespace(powers=[(100, 100), (100, 100)],
                                  travel=dict(pending=None)),
            _commit=self.commits.append, wall_clock=lambda: 1800000000)
        self.coordinator = SimpleNamespace(
            profile=profile, session_nonce='next5-summons', scene_ready=True,
            role=dict(actor_id=self.actor, name='召唤专项角色'), instance_id=0, team=None,
            connection=None, fashion_youyu=None,
            npcs=SimpleNamespace(map_id=self.scope[1], scene=self.scope[2]),
            active=[SimpleNamespace(entry_skills=self.entry), None,
                    SimpleNamespace(store=self.store)])
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.sent.append)
        self.terrain.activate(self.scope[2], self.actor, self.scope[1])
        self.manager = summons.FashionSummons(
            self.coordinator, self.terrain,
            lambda kind, **values: self.events.append((kind, values)),
            clock=lambda: self.now)
        self.sample()
        self.sent.clear()

    def sample(self):
        self.assertTrue(self.terrain.receive(dict(
            kind='npc_player_sample', scene=self.scope[2], actor=str(self.actor),
            map_id=self.scope[1], position=[10000, 20000, 1500, 0],
            physical_position=[10000, 20000, 3000], z_factor=2,
            placement_sequence=1,
            native_status=dict(
                water=dict(known=True, value=False, status_enum=24,
                           reason='explicit dry test', nodes=0, bytes=10),
                battle=dict(known=True, value=False, actor_state=0,
                            reason='explicit scoped test', bytes=298)))))

    def request(self, flow=1):
        spell = self.spell
        if spell in summons.IMMEDIATE_SELF_SUMMONS | summons.SELF_SUMMON_SKILLS:
            body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., 0, 0)
        else:
            body = struct.pack('>IIHB4iffQB', spell, spell, flow, 2,
                               0, 10020, 20000, 2100000000, 0., 0., 0, 0)
        return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172,
                           self.actor, 0x172) + body

    def begin(self):
        self.assertEqual(self.manager.handle(0x172, self.request()), [])
        self.assertIsNotNone(self.manager.pending, self.events)

    def settle(self, *, known=True, cylinder=True):
        job = self.manager.pending
        if 'ticket' in job:
            query = next(message['payload'] for message in reversed(self.sent)
                         if message['type'] == 'npc_height_query')
            points = [dict(point, ok=True, wire_z=1500, physical_z=3000,
                           z_factor=2) for point in query['points']]
            self.assertTrue(self.terrain.receive(dict(
                query, kind='npc_height_result', points=points)))
            self.assertEqual(self.manager.poll(), [], self.events)
        query = next(message['payload'] for message in reversed(self.sent)
                     if message['type'] == 'fashion_placement_query')
        result = dict(query, kind='fashion_placement_result', known=known,
                      cylinder_ok=cylinder if known else None,
                      summon_ok=True if known and self.spell in SUMMON_PREDICATE_SKILLS else None)
        if known:
            result['sample_sequence'] = 1
        else:
            result['reason'] = 'explicit unavailable observation'
        self.assertTrue(self.terrain.receive(result))
        return self.manager.poll()

    def rows(self, packets):
        return [row for packet in packets
                if int.from_bytes(packet[4:8], 'big') == 0x4269
                for row in decode_cooldown(packet)[1]]

    def expected_gcd(self):
        return int(binding(self.spell)['groups'][0]['duration_ms'])

    def expected_nonzero_groups(self):
        if self.spell not in ORIGINAL_NONZERO_GROUPS:
            return []
        group, total = ORIGINAL_NONZERO_GROUPS[self.spell]
        until = 100. + total / 1000
        remaining = min(total, max(0, math.ceil((until - self.now) * 1000)))
        return [CooldownRow(0, group, remaining, total)] if remaining else []

    def assert_uncommitted(self):
        self.assertEqual(self.commits, [])
        self.assertEqual(self.manager.groups, {})
        self.assertEqual(self.manager.seen, {})
        self.assertEqual(self.manager.serial, 0)
        self.assertIsNone(self.manager.performance_gcd)
        self.assertIsNone(self.manager.pending)
        self.assertIsNone(self.entry.state)
        self.assertEqual(self.entry.cancellation_serial, 0)

    def test_original_group0_durations(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                row = binding(spell)
                self.assertEqual(row['groups'][0]['id'], 0)
                self.assertEqual(row['groups'][0]['duration_ms'],
                                 600 if spell == 20182846 else 1000)

    def test_active_group0_blocks_before_query_and_commit(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.manager.cooldowns[(self.actor, 0)] = 101.
                packets = self.manager.handle(0x172, self.request())
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
                self.assertEqual(self.sent, [])
                self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
                self.assert_uncommitted()

    def test_success_commits_original_own_and_group0_cooldowns(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                packets = self.settle()
                duration = self.expected_gcd()
                own = int(summons.summon_resources(spell)['root']['cdLength'])
                self.assertEqual(self.rows(packets), [
                    CooldownRow(1, binding(spell)['cd_id'], own, own),
                    CooldownRow(0, 0, duration, duration), *self.expected_nonzero_groups()])
                expected_cooldowns = {
                    (self.actor, spell): 100. + own / 1000,
                    (self.actor, 0): 100. + duration / 1000}
                if spell in ORIGINAL_NONZERO_GROUPS:
                    group, total = ORIGINAL_NONZERO_GROUPS[spell]
                    expected_cooldowns[self.actor, group] = 100. + total / 1000
                self.assertEqual(self.manager.cooldowns, expected_cooldowns)
                self.assertEqual(self.manager.performance_gcd,
                                 (self.actor, 100. + duration / 1000, duration))
                self.assertEqual(len(self.commits), 1)
                self.assertIn(spell, self.manager.groups)
                self.assertIsNotNone(self.entry.state)
                self.assertIsNone(self.manager.pending)
                committed = [event for event in self.events if event[0] in
                             ('fashion_summon_committed', 'fashion_aircraft_committed')]
                self.assertEqual(len(committed), 1)
                self.assertEqual(committed[0][1]['spell'], spell)

    def test_group0_allows_at_exact_deadline(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.manager.cooldowns[(self.actor, 0)] = 100.
                self.begin()
                packets = self.settle()
                duration = self.expected_gcd()
                self.assertIn(CooldownRow(0, 0, duration, duration), self.rows(packets))
                self.assertEqual(len(self.commits), 1)

    def test_store_failure_does_not_publish_or_consume_cooldowns(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                with patch.object(self.store, '_commit',
                                  side_effect=OSError('next5 commit refused')) as writer:
                    packets = self.settle()
                writer.assert_called_once()
                opcodes = [int.from_bytes(p[4:8], 'big') for p in packets]
                self.assertIn(0x17d, opcodes)
                self.assertFalse({0x58d, 0x77ed, 0x4269, 0x15f}.intersection(opcodes))
                self.assertEqual(self.manager.cooldowns, {})
                self.assert_uncommitted()

    def test_unavailable_space_does_not_consume_cooldowns(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                packets = self.settle(known=False)
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
                self.assertEqual(self.manager.cooldowns, {})
                self.assert_uncommitted()

    def test_poll_rechecks_group0_installed_after_queue(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                self.manager.cooldowns[(self.actor, 0)] = 101.
                packets = self.manager.poll()
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
                self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
                self.assert_uncommitted()

    def test_sync_and_duplicate_preserve_committed_group0(self):
        for spell in REMAINING_ROOTS:
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                self.settle()
                before = copy.deepcopy(self.manager.cooldowns)
                self.assertEqual(self.manager.handle(0x172, self.request()), [])
                self.assertEqual(len(self.commits), 1)
                self.assertEqual(self.manager.cooldowns, before)
                self.now += .125
                duration = self.expected_gcd()
                remaining = min(duration, math.ceil((before[(self.actor, 0)] - self.now) * 1000))
                rows = self.rows(self.manager.sync_cooldown())
                self.assertEqual([row for row in rows if row.type == 0],
                                 [CooldownRow(0, 0, remaining, duration), *self.expected_nonzero_groups()])

    def test_zero_group0_roots_keep_their_original_exemption(self):
        for spell in (20162010, 20162501):
            with self.subTest(spell=spell):
                self.start(spell)
                self.assertEqual(binding(spell)['groups'][0]['duration_ms'], 0)
                self.manager.cooldowns[(self.actor, 0)] = 101.
                self.begin()
                packets = self.settle()
                self.assertEqual([row for row in self.rows(packets) if row.type == 0], [])
                self.assertEqual(self.manager.cooldowns[(self.actor, 0)], 101.)
                self.assertEqual(len(self.commits), 1)

    def test_mixed_sheyue_profile_preserves_yulun_600ms_sync(self):
        self.start(20182846)
        self.coordinator.profile['_literal_book_skills'].append(20162610)
        self.begin()
        self.settle()
        self.now += .125
        shared = [row for row in self.rows(self.manager.sync_cooldown()) if row.type == 0]
        self.assertEqual(shared, [CooldownRow(0, 0, 475, 600), *self.expected_nonzero_groups()])

    def test_sheyue_action_group0_sync_keeps_its_own_deadline(self):
        self.start(20162610)
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now += .125
        for record in (None, (self.actor, 100.6, 600)):
            with self.subTest(summon_gcd=record):
                self.manager.performance_gcd = record
                shared = [row for row in self.rows(self.manager.sync_cooldown()) if row.type == 0]
                self.assertEqual(shared, [CooldownRow(0, 0, 875, 1000)])


if __name__ == '__main__':
    unittest.main()
