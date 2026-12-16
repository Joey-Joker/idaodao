from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_jiujiule as cat
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons


class JiujiuleCooldownTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.actor = (1 << 48) | 70001
        self.scope = (self.actor, 10004, 'jiujiule-cooldown', 0)
        profile = dict(id=7, career=5, _role_gender=0,
                       _literal_book_skills=[cat.ROOT])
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
            session_nonce='jiujiule-cooldown-memory', scene_ready=True,
            role=dict(actor_id=self.actor),
            npcs=SimpleNamespace(map_id=self.scope[1], scene=self.scope[2]),
            instance_id=0, team=None)
        self.manager = FashionSummons(
            coordinator, SimpleNamespace(player_sample=lambda *args: self.sample),
            lambda *args, **kwargs: None, clock=lambda: self.now)
        self.data = cat.material()

    def test_active_shared_cooldown_rejects_without_committing(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 100.999
        with self.assertRaisesRegex(ValueError, '啾啾乐动作尚在公共冷却'):
            self.manager._check(self.scope, None, self.data)
        self.assertFalse(self.manager.groups)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
        self.assertIsNone(self.entry.state)
        self.assertIsNone(self.entry.pending)
        self.assertEqual(self.commits, [])

    def test_cast_starts_shared_cooldown_and_preserves_own_cooldown(self):
        sample = self.manager._check(self.scope, None, self.data)
        job = dict(data=self.data, spell=cat.ROOT, scope=self.scope, flow=1,
                   request=dict(caster_direction=0.), gender=0,
                   places=[cat.landing(1000, 2000, 0., 0)],
                   heights=[dict(wire_z=100, physical_z=100.)],
                   entry=self.entry, store=self.store, key=(self.scope, cat.ROOT, 1))
        packets = self.manager._cast(job, sample=sample)
        cooldowns = [row for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x4269
                     for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns, [CooldownRow(1, cat.ROOT, 300000, 300000),
                                     CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.manager.cooldowns,
                         {(self.actor, 0): 101., (self.actor, cat.ROOT): 400.})
        self.assertEqual(self.manager.performance_gcd, (self.actor, 101., 1000))
        self.assertIn(cat.ROOT, self.manager.groups)
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x58d
                             for p in packets), 1)
        self.assertEqual(len(self.commits), 1)
        self.now = 101.
        with self.assertRaisesRegex(ValueError, '^啾啾乐尚在冷却$'):
            self.manager._check(self.scope, None, self.data)

    def test_shared_cooldown_allows_at_exact_deadline(self):
        self.manager.cooldowns[(self.actor, 0)] = 101.
        self.now = 101.
        self.assertIs(self.manager._check(self.scope, None, self.data), self.sample)
        self.assertEqual(self.manager.cooldowns, {(self.actor, 0): 101.})
        self.assertIsNone(self.entry.state)
        self.assertEqual(self.commits, [])


if __name__ == '__main__':
    unittest.main()
