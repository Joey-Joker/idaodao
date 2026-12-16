"""真实周期来源的浮点期限、单次结算及失效目标回归；仅使用临时 Store。"""
import copy
import unittest
from unittest.mock import patch

import native_career_periodic_owner as periodic
import native_career_tick_owner as tick
from static.skill_semantics import test_career_periodic_owner as fixtures


class PeriodicInteractionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.PeriodicOwnerTests.setUpClass()
        cls.profiles = fixtures.PeriodicOwnerTests.profiles

    ready = fixtures.PeriodicOwnerTests.ready
    source = fixtures.PeriodicOwnerTests.source
    public = fixtures.PeriodicOwnerTests.public

    def test_fixed_step_clock_releases_damage_at_the_intended_tick(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        before = owner.boss['hp'][0]
        for _ in range(10):
            f.clock.advance(.1)
        self.assertAlmostEqual(f.clock(), record['next'], places=10)
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        self.assertEqual(len(proposal.action.quotes), 1)
        tick.commit(proposal)
        self.assertEqual(owner.boss['hp'][0], before - record['amount'])
        self.assertIsNone(tick.prepare(entry))

    def test_real_future_deadline_stays_pending_but_rounding_remainder_is_due(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        f.clock.now = record['next'] - 2e-6
        self.assertIsNone(tick.prepare(entry))
        f.clock.now = record['next'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        self.assertEqual(len(proposal.action.quotes), 1)

    def test_rounding_tick_store_failure_preserves_hp_rng_cursor_and_retry(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        f.clock.now = record['next'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        before = copy.deepcopy((entry.state, owner.boss, owner.rng.getstate(), entry._career_tick_cursor))
        disk = owner.store.path.read_bytes()
        with patch.object(owner.store, '_commit', side_effect=OSError('isolated periodic write failure')):
            with self.assertRaises(OSError):
                tick.commit(proposal)
        self.assertEqual((entry.state, owner.boss, owner.rng.getstate(), entry._career_tick_cursor), before)
        self.assertEqual(owner.store.path.read_bytes(), disk)
        tick.commit(proposal)
        self.assertEqual(owner.boss['hp'][0], before[1]['hp'][0] - record['amount'])
        self.assertEqual(owner.rng.getstate(), before[2])
        self.assertIsNone(tick.prepare(entry))

    def test_public_respawn_at_rounding_deadline_cleans_old_source(self):
        f, owner, entry = self.public()
        record = next(iter(entry.state['status'][periodic.KEY].values()))
        node = owner.state['mobs'][record['target']]
        node['generation'] += 1
        hp = node['hp']
        f.f.clock.now = record['next'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal.action.quotes, ())
        tick.commit(proposal)
        self.assertEqual(owner.state['mobs'][record['target']]['hp'], hp)
        self.assertEqual(entry.state['status'][periodic.KEY], {})

    def test_dead_target_at_rounding_deadline_is_removed_without_damage(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        owner.boss['hp'] = (0, owner.boss['hp'][1])
        f.clock.now = record['next'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal.action.quotes, ())
        tick.commit(proposal)
        self.assertEqual(owner.boss['hp'][0], 0)
        self.assertEqual(entry.state['status'][periodic.KEY], {})

    def test_rounding_tolerance_never_extends_source_expiry(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        f.clock.now = record['until'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertEqual(len(proposal.action.quotes), 1)
        before = copy.deepcopy((entry.state, owner.boss, owner.rng.getstate()))
        disk = owner.store.path.read_bytes()
        f.clock.now = record['until']
        with self.assertRaisesRegex(ValueError, 'lifetime changed'):
            tick.commit(proposal)
        self.assertEqual((entry.state, owner.boss, owner.rng.getstate()), before)
        self.assertEqual(owner.store.path.read_bytes(), disk)
        cleanup = tick.prepare(entry)
        self.assertEqual(cleanup.action.quotes, ())
        tick.commit(cleanup)
        self.assertEqual(entry.state['status'][periodic.KEY], {})

    def test_delayed_poll_settles_once_without_replaying_missed_ticks(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        before = owner.boss['hp'][0]
        f.clock.advance(3.2)
        tick.poll(entry)
        self.assertEqual(owner.boss['hp'][0], before - record['amount'])
        self.assertEqual(tick.poll(entry), [])
        current = next(iter(entry.state['status'][periodic.KEY].values()))
        self.assertAlmostEqual(current['next'], f.clock() + record['interval'])

    def test_submicrosecond_backward_clock_still_fails(self):
        f, owner, entry = self.ready()
        record = self.source(f)
        f.clock.now = record['next'] - 5e-13
        proposal = tick.prepare(entry)
        self.assertIsNotNone(proposal)
        tick.commit(proposal)
        f.clock.advance(-5e-7)
        with self.assertRaisesRegex(ValueError, 'backwards'):
            tick.can_poll(entry)


if __name__ == '__main__':
    unittest.main()
