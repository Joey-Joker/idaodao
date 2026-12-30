"""实际敌对双方同时维持破军阵时，阵伤须逐波结清。"""
import struct
import unittest

from native_zhenwu_fusion import FIELD, POJUN
from static.skill_semantics import test_player_combat_zhenwu_fusion as fusion
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request


class PojunBidirectionalSettlementTests(unittest.TestCase):
    def test_simultaneous_enemy_fields_settle_damage_before_next_pulse(self):
        f = fusion.ZhenwuFusionPlayerTests()
        self.addCleanup(f.doCleanups)
        x = f.merge(14, duel=False)
        reply = x.a.request(0x1b3b, struct.pack('>ii', 14, 0))
        merged, = [packet for packet in reply if int.from_bytes(packet[4:8], 'big') == 0x1b3c]
        self.assertEqual(struct.unpack_from('>i', merged, 20)[0], 0)
        x.flush(4)
        x.duel()
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.a, x.b)}
        for owner, flow in ((x.a, 1860), (x.b, 1861)):
            owner.dispatch(request(POJUN, flow, 0, actor=owner.e.actor, direction=0.))
            self.assertTrue(owner.call(lambda: owner.e.last_result['accepted']), owner.events[-8:])
        x.advance(.31)
        x.flush(6)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        diagnostic = dict(jobs=[(job.request.source.actor,job.request.target.actor,job.status) for job in jobs],
            owners={owner.e.actor: owner.call(lambda: dict(blocked=owner.c.player_combat.blocked,
                tx=owner.c.player_combat.tx.blocked, wave=repr(owner.c.player_combat.zhenwu_area)))
                for owner in (x.a,x.b)})
        self.assertEqual(len(jobs), 2, diagnostic)
        self.assertTrue(all(job.status == 'settled' and job.target_committed for job in jobs), diagnostic)
        for owner in (x.a,x.b):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])
            self.assertFalse(owner.call(lambda: owner.c.player_combat.blocked), diagnostic)
            self.assertIn(FIELD, owner.state()['entry']['career_semantics']['0']['statuses'])

    def test_three_fields_finish_and_bidirectional_pulses_settle_before_deadline(self):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        x = f.x = session.PlayerCombatSessionTests()
        f.addCleanup(x.doCleanups)
        x.setUp(role_level=200)
        second = f.xiaoye_with_second_enemy()
        extra = (second,)
        for owner in (x.a, x.b, second):
            reply = owner.request(0x1b3b, struct.pack('>ii', 14, 0))
            merged, = [packet for packet in reply if int.from_bytes(packet[4:8], 'big') == 0x1b3c]
            self.assertEqual(struct.unpack_from('>i', merged, 20)[0], 0)
        x.flush(5, extra=extra)
        x.b.dispatch(request(POJUN, 1862, 0, actor=x.b.e.actor, direction=0.))
        x.advance(.31, extra=extra)
        x.flush(5, extra=extra)
        end = x.b.state()['entry']['career_semantics']['0']['statuses'][FIELD]['until']
        x.advance(.7, extra=extra)
        second.dispatch(request(POJUN, 1863, 0, actor=second.e.actor, direction=0.))
        x.advance(end - x.now - .1, extra=extra)
        x.flush(5, extra=extra)
        x.a.dispatch(request(POJUN, 1864, 0, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        other = second.state()['entry']['career_semantics']['0']['statuses'][FIELD]
        x.now = max(end + .06, other['next_tick'] + .01)
        self.assertLess(x.now, other['until'])
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.a,x.b,second)}
        for owner in (x.a,x.b,second):
            owner.call(owner.sample)
        for owner in (x.b,second):
            for _ in range(4):
                owner.pump()
        x.flush(12, extra=extra)
        own = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:1864:')]
        self.assertEqual(len(own), 2)
        self.assertTrue(all(job.status == 'settled' and job.target_committed for job in own))
        for owner in (x.a,x.b,second):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])
            self.assertFalse(owner.call(lambda: owner.c.player_combat.blocked))
        self.assertFalse(x.service.relations.pojun_controls.get(x.a.c.player_combat.lease.token))


if __name__ == '__main__':
    unittest.main()
