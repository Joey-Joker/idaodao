"""雨落二式已确认接触、受方尚未保存时的完整减益期限。"""
import unittest
from unittest.mock import patch

from native_taibai_mechanics import YULUO
from static.skill_semantics.test_player_combat_taibai_rain_longzhu import RainLongzhuPlayerTests


class RainDelayedContactTests(unittest.TestCase):
    def test_contact_older_than_four_seconds_before_valid_save_starts_full_debuff(self):
        h = RainLongzhuPlayerTests()
        self.addCleanup(h.doCleanups)
        x = h.prepare()
        h.settle(6697)
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('雨落二式等待受方恢复保存')) as saves:
            raw = h.f.cast(YULUO, 6698)
            saves.assert_called()
            contact, = [j for j in h.f.jobs(YULUO, 6698, apply=False)
                        if j.request.key.endswith(':contact')]
            self.assertTrue(contact.contact_verified and contact.ack.value['hit'])
            self.assertEqual(x.b.state()['hp'], before)
            quoted = x.b.call(lambda: x.b.c.player_combat.pojun_sample[1].at)
            resume = quoted + 4.05
            self.assertLess(resume, contact.request.deadline)
            x.advance(resume - x.now)
            self.assertEqual(x.b.state()['hp'], before)
        committed = []
        commit = x.b.store._commit

        def record(draft):
            hit = draft.powers[0][0] < x.b.store.state.powers[0][0]
            commit(draft)
            if hit:
                committed.append(x.now)

        with patch.object(x.b.store, '_commit', side_effect=record):
            x.advance(.26)
            x.flush(6)
        self.assertEqual(len(committed), 1)
        self.assertGreater(committed[0], quoted + 4)
        job, = h.f.jobs(YULUO, 6698)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        lease = h.lease(x.b)
        self.assertAlmostEqual(lease['until'], committed[0] + 4)
        self.assertEqual(lease['modifiers'], {'hit_rate_add': -.15})
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(h.lease(x.b), lease)

    def test_expired_original_phase_does_not_install_a_late_debuff(self):
        h = RainLongzhuPlayerTests()
        self.addCleanup(h.doCleanups)
        x = h.prepare()
        h.settle(6699)
        from native_dungeon_damage import player_from_profile
        base = player_from_profile(x.b.e.profile, x.b.e.actor)
        first = h.lease(x.b)
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('雨落二式保存等待超出原阶段')):
            raw = h.f.cast(YULUO, 6700)
            contact, = [j for j in h.f.jobs(YULUO, 6700, apply=False)
                        if j.request.key.endswith(':contact')]
            self.assertTrue(contact.contact_verified and contact.ack.value['hit'])
            x.advance(contact.request.deadline - x.now + .05)
        x.flush(6)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(h.lease(x.b), first)
        self.assertLessEqual(first['until'], x.now)
        self.assertEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.hit_rate, base.stats.hit_rate)
        self.assertFalse(any(j.target_committed for j in h.f.jobs(YULUO, 6700)))
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(h.lease(x.b), first)
        self.assertEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.hit_rate, base.stats.hit_rate)


if __name__ == '__main__':
    unittest.main()
