from pathlib import Path
import struct
import sys
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_bonfire_resources as bonfire
from fashion_placement_bridge import FashionPlacementBridge
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons


class BonfireGcdTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.actor = (1 << 48) | 70003
        self.scope = (self.actor, 10004, 'bonfire-gcd-memory', 0)
        profile = dict(id=9, career=5, _role_gender=0,
                       _literal_book_skills=[bonfire.ROOT], skill_entries=[])
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        self.sample = dict(position=(1000, 2000, 100, 0),
                           physical_position=(1000., 2000., 100.), placement_sequence=1,
                           native_status=dict(battle=dict(known=True, value=False)))
        self.commits, self.sent = [], []
        self.store = SimpleNamespace(
            state=SimpleNamespace(powers=[(100, 100), (100, 100)],
                                  travel=dict(pending=None)),
            _commit=self.commits.append)
        coordinator = SimpleNamespace(
            profile=profile,
            active=[SimpleNamespace(entry_skills=self.entry), None,
                    SimpleNamespace(store=self.store)],
            session_nonce='bonfire-gcd-memory', scene_ready=True,
            role=dict(actor_id=self.actor),
            npcs=SimpleNamespace(map_id=self.scope[1], scene=self.scope[2]),
            instance_id=0, team=None, connection=None)
        context = lambda scene, actor, map_id: dict(
            scene=scene, actor_id=str(actor), map_id=map_id)
        terrain = SimpleNamespace(
            player_sample=lambda *args: self.sample, sender=self.sent.append,
            clock=lambda: self.now, lock=RLock(), _context=context,
            context=context(self.scope[2], self.actor, self.scope[1]))
        self.placement = FashionPlacementBridge(terrain)
        terrain.enable_fashion_placement = lambda: self.placement
        self.manager = FashionSummons(
            coordinator, terrain, lambda *args, **kwargs: None, clock=lambda: self.now)

    def request(self, flow):
        body = struct.pack('>IIHBffQB', bonfire.ROOT, bonfire.ROOT, flow, 3, 0., 0., 0, 0)
        return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, self.actor, 0x172) + body

    def cast(self, flow=1, *, cylinder=True, summon=True):
        self.assertEqual(self.manager.handle(0x172, self.request(flow)), [])
        self.assertIsNotNone(self.manager.pending)
        query = self.sent[-1]
        self.assertEqual(query['type'], 'fashion_placement_query')
        self.assertTrue(self.placement.receive(dict(
            query['payload'], kind='fashion_placement_result', known=True,
            cylinder_ok=cylinder, summon_ok=summon, sample_sequence=1)))
        return self.manager.poll()

    def assert_uncommitted(self):
        self.assertFalse(self.manager.groups)
        self.assertFalse(self.manager.seen)
        self.assertEqual(self.manager.serial, 0)
        self.assertIsNone(self.manager.pending)
        self.assertIsNone(self.manager.performance_gcd)
        self.assertIsNone(self.entry.state)
        self.assertEqual(self.commits, [])

    def test_existing_group0_rejects_before_query_or_commit(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 100.999
        with self.assertRaisesRegex(ValueError, '^痛快一醉动作尚在公共冷却$'):
            self.manager._check(self.scope, None, bonfire.material())
        packets = self.manager.handle(0x172, self.request(1))
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
        self.assert_uncommitted()

    def test_success_emits_group0_and_preserves_own_cooldown(self):
        packets = self.cast()
        cooldowns = [row for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x4269
                     for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns, [CooldownRow(1, bonfire.ROOT, 300000, 300000),
                                     CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, 0): 101., (self.actor, bonfire.ROOT): 400.})
        self.assertEqual(self.manager.performance_gcd, (self.actor, 101., 1000))
        self.assertIn(bonfire.ROOT, self.manager.groups)
        self.assertIsNone(self.manager.pending)
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58d for p in packets), 1)
        self.assertEqual(len(self.commits), 1)
        self.now = 101.
        with self.assertRaisesRegex(ValueError, '^痛快一醉尚在冷却$'):
            self.manager._check(self.scope, None, bonfire.material())

    def test_group0_allows_at_exact_deadline(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 101.
        packets = self.cast()
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58d for p in packets), 1)
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, 0): 102., (self.actor, bonfire.ROOT): 401.})
        self.assertEqual(len(self.commits), 1)

    def test_space_rejections_do_not_consume_cooldowns(self):
        for flow, cylinder, summon in ((1, False, True), (2, True, False)):
            with self.subTest(cylinder=cylinder, summon=summon):
                packets = self.cast(flow, cylinder=cylinder, summon=summon)
                opcodes = [int.from_bytes(p[4:8], 'big') for p in packets]
                self.assertIn(0x17d, opcodes)
                self.assertNotIn(0x4269, opcodes)
                self.assertNotIn(0x58d, opcodes)
                self.assertEqual(self.manager.cooldowns, {})
                self.assert_uncommitted()

    def test_store_failure_does_not_consume_cooldowns(self):
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')) as commit:
            packets = self.cast()
        commit.assert_called_once()
        opcodes = [int.from_bytes(p[4:8], 'big') for p in packets]
        self.assertIn(0x17d, opcodes)
        self.assertNotIn(0x4269, opcodes)
        self.assertNotIn(0x58d, opcodes)
        self.assertEqual(self.manager.cooldowns, {})
        self.assert_uncommitted()


if __name__ == '__main__':
    unittest.main()
