"""珑铸两秒从原受方实际命中报价计时，迟到ACK不重新开始两秒。"""
import unittest
from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests


class WeimingHitTimingTests(unittest.TestCase):
    def setUp(self):
        self.x=PlayerWeimingTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def poll(self,owner):
        for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)

    def test_delayed_receiver_quote_starts_bonus_at_actual_hit(self):
        x=self.x;x.duel();x.submitted(950);source_at=x.now
        x.now+=.4
        for owner in(x.a,x.b):owner.call(owner.sample)
        self.poll(x.b);job=next(iter(x.service.transfers.jobs.values()))
        self.assertTrue(job.ack.value['hit']);hit_at=job.ack.value['plan']['quoted_at']
        self.assertGreater(hit_at,source_at);self.poll(x.a)
        leases=x.a.state()['entry']['status']['career_effect_leases']
        bonus=next(v for v in leases.values()if v.get('modifiers')=={'hit_rate_add':.09})
        self.assertEqual(bonus['until'],hit_at+2)
        def hit_rate():
            from native_dungeon_damage import player_from_profile
            base=player_from_profile(x.a.e.profile,x.a.e.actor,hp=x.a.store.state.powers[0],
                                     dingli=x.a.effect.powers[3],position=(10000,20000,3000,0))
            return x.a.e.modify_combatant(base).stats.hit_rate
        x.now=hit_at+1.9;active=x.a.call(hit_rate)
        x.now=hit_at+2.1;expired=x.a.call(hit_rate)
        self.assertAlmostEqual(active-expired,.09)

    def test_late_source_ack_does_not_restart_bonus_duration(self):
        x=self.x;x.duel();x.submitted(960);self.poll(x.b)
        job=next(iter(x.service.transfers.jobs.values()));hit_at=job.ack.value['plan']['quoted_at']
        x.now+=1.2;self.poll(x.a)
        bonus=next(v for v in x.a.state()['entry']['status']['career_effect_leases'].values()
                   if v.get('modifiers')=={'hit_rate_add':.09})
        self.assertEqual(bonus['until'],hit_at+2);self.assertLess(bonus['until'],x.now+2)


if __name__=='__main__':unittest.main()
