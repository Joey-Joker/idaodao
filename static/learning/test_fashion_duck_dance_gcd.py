from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_duck_dance as duck
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons


class DuckDanceGcdTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.actor = (1 << 48) | 70002
        self.scope = (self.actor, 10004, 'duck-gcd-memory', 0)
        profile = dict(id=8, career=5, _role_gender=0,
                       _literal_book_skills=[duck.ROOT], skill_entries=[])
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        self.sample = dict(position=(1000, 2000, 100, 0),
                           physical_position=(1000., 2000., 100.),
                           native_status=dict(battle=dict(known=True, value=False)))
        self.commits = []
        self.store = SimpleNamespace(
            state=SimpleNamespace(powers=[(100, 100), (100, 100)],
                                  travel=dict(pending=None)),
            _commit=self.commits.append)
        coordinator = SimpleNamespace(
            profile=profile,
            active=[SimpleNamespace(entry_skills=self.entry), None,
                    SimpleNamespace(store=self.store)],
            session_nonce='duck-gcd-memory', scene_ready=True,
            role=dict(actor_id=self.actor),
            npcs=SimpleNamespace(map_id=self.scope[1], scene=self.scope[2]),
            instance_id=0, team=None)
        sender = object()
        self.manager = FashionSummons(
            coordinator, SimpleNamespace(sender=sender,
                player_sample=lambda *args: self.sample),
            lambda *args, **kwargs: None, clock=lambda: self.now)
        self.data = duck.material(duck.ROOT)
        self.job = dict(
            data=self.data, spell=duck.ROOT, scope=self.scope, flow=1,
            request=dict(caster_direction=0.), gender=0, point=None,
            places=[dict(x=1000, y=2000, layer=0, direction=0.)],
            heights=[dict(wire_z=100, physical_z=100.)],
            position=[1000., 2000., 100.], layer=0,
            entry=self.entry, store=self.store, profile=profile, sender=sender,
            cancel_serial=self.entry.cancellation_serial, key=(self.scope, duck.ROOT, 1))

    def assert_uncommitted(self):
        self.assertFalse(self.manager.groups)
        self.assertFalse(self.manager.seen)
        self.assertEqual(self.manager.serial, 0)
        self.assertIsNone(self.manager.performance_gcd)
        self.assertIsNone(self.entry.state)
        self.assertFalse(self.entry.handles(duck.ACTION))
        self.assertEqual(self.commits, [])

    def test_active_group0_rejects_without_committing(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 100.999
        with self.assertRaisesRegex(ValueError, '^鸭鸭舞动作尚在公共冷却$'):
            self.manager._check(self.scope, None, self.data)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
        self.assert_uncommitted()

    def test_success_emits_group0_and_preserves_own_cooldown(self):
        packets = self.manager._cast(self.job)
        cooldowns = [row for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x4269
                     for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns, [CooldownRow(1, duck.ROOT, 300000, 300000),
                                     CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, 0): 101., (self.actor, duck.ROOT): 400.})
        self.assertEqual(self.manager.performance_gcd, (self.actor, 101., 1000))
        self.assertIn(duck.ROOT, self.manager.groups)
        self.assertTrue(self.entry.handles(duck.ACTION))
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58d
                             for p in packets), 1)
        self.assertEqual(len(self.commits), 1)
        self.now = 101.
        with self.assertRaisesRegex(ValueError, '^鸭鸭舞尚在冷却$'):
            self.manager._check(self.scope, None, self.data)

    def test_group0_allows_at_exact_deadline(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 101.
        self.assertIs(self.manager._check(self.scope, None, self.data), self.sample)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
        self.assert_uncommitted()

    def test_store_failure_does_not_consume_cooldowns(self):
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')) as commit:
            with self.assertRaisesRegex(OSError, '^write failure$'):
                self.manager._cast(self.job)
        commit.assert_called_once()
        self.assertEqual(self.manager.cooldowns, {})
        self.assert_uncommitted()

    def test_cancelled_job_does_not_consume_cooldowns(self):
        self.entry.cancel('cancelled')
        self.assertEqual(self.entry.cancellation_serial, self.job['cancel_serial'] + 1)
        with self.assertRaisesRegex(ValueError, '^角色技能状态已改变$'):
            self.manager._cast(self.job)
        self.assertEqual(self.manager.cooldowns, {})
        self.assert_uncommitted()


if __name__ == '__main__':
    unittest.main()
