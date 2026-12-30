"""雨落珑铸通过真实玩家受击提交降低命中率。"""
import copy
import unittest
from unittest.mock import patch

from native_dungeon_damage import player_from_profile
from native_taibai_mechanics import YULUO
from static.skill_semantics.test_player_combat_taibai_ordinary_area import TaibaiOrdinaryAreaTests
from static.world_mobs.test_world_mob_runtime import request


class RainLongzhuPlayerTests(unittest.TestCase):
    def prepare(self, **kwargs):
        self.f = TaibaiOrdinaryAreaTests()
        x = self.f.prepare(**kwargs)
        self.addCleanup(self.f.doCleanups)
        return x

    def lease(self, owner):
        return owner.state()['entry']['status'].get('career_effect_leases', {}).get(
            f'{owner.e.actor}:{YULUO}:longzhu.hit_rate')

    def settle(self, flow):
        x = self.f.x
        raw = self.f.cast(YULUO, flow)
        for _ in range(6):
            if x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None):
                break
            x.flush(4, extra=self.f.extra)
        self.assertTrue(x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None),
                        x.a.events[-12:])
        return raw

    def test_first_hit_reduces_actual_player_attack_hit_rate_and_expires(self):
        import native_player_combat_damage as damage
        from native_player_combat_skills import HEGUANG

        x = self.prepare()
        base = player_from_profile(x.b.e.profile, x.b.e.actor)
        self.settle(4690)
        job, = self.f.jobs(YULUO, 4690)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        lease = self.lease(x.b)
        self.assertIsNotNone(lease)
        self.assertEqual(lease['modifiers'], {'hit_rate_add': -.15})
        self.assertEqual(lease['until'], job.ack.value['plan']['quoted_at'] + 4)
        seen = []
        original = damage.quote

        def capture(relation, target, skill, caster, defender, **kwargs):
            if relation.source.actor == x.b.e.actor:
                seen.append(caster.stats.hit_rate)
            return original(relation, target, skill, caster, defender, **kwargs)

        with patch.object(damage, 'quote', side_effect=capture):
            x.b.dispatch(request(HEGUANG, 4691, x.a.e.actor, actor=x.b.e.actor, direction=3.14159265))
            x.advance(.9)
            x.flush(6)
        self.assertTrue(seen, x.b.events[-12:])
        for actual in seen:
            self.assertAlmostEqual(actual, base.stats.hit_rate - .15)
        reverse = [j for j in x.service.transfers.jobs.values()
                   if j.request.source.actor == x.b.e.actor]
        self.assertTrue(any(j.target_committed and j.ack.accepted for j in reverse))
        x.advance(lease['until'] - x.now + .01)
        self.assertEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.hit_rate,
                         base.stats.hit_rate)

    def test_second_hit_refreshes_four_seconds_without_stacking_or_replay_extension(self):
        x = self.prepare()
        base = player_from_profile(x.b.e.profile, x.b.e.actor)
        self.settle(4692)
        first = self.lease(x.b)
        self.assertIsNotNone(first)
        raw = self.settle(4693)
        job, = self.f.jobs(YULUO, 4693)
        second = self.lease(x.b)
        self.assertGreater(second['until'], first['until'])
        self.assertEqual(second['until'], job.ack.value['plan']['quoted_at'] + 4)
        self.assertAlmostEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.hit_rate,
                               base.stats.hit_rate - .15)
        x.a.dispatch(raw)
        x.advance(.2)
        x.flush(3)
        self.assertEqual(self.lease(x.b), second)

    def test_receiver_save_failure_defers_hit_rate_reduction_until_success(self):
        x = self.prepare()
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('雨落珑铸受方写盘暂缓')) as saves:
            raw = self.f.cast(YULUO, 4694)
            saves.assert_called()
            self.assertEqual(x.b.state()['hp'], before)
            self.assertIsNone(self.lease(x.b))
        x.advance(.26)
        x.flush(8)
        job, = self.f.jobs(YULUO, 4694)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        lease = self.lease(x.b)
        self.assertIsNotNone(lease)
        self.assertEqual(lease['until'], job.ack.value['plan']['quoted_at'] + 4)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(self.lease(x.b), lease)

    def test_second_contact_does_not_refresh_before_receiver_save_succeeds(self):
        x = self.prepare()
        self.settle(4697)
        first = self.lease(x.b)
        self.assertIsNotNone(first)
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('雨落二式珑铸受方写盘暂缓')) as saves:
            raw = self.f.cast(YULUO, 4698)
            saves.assert_called()
            contacts = [j for j in self.f.jobs(YULUO, 4698, apply=False)
                        if j.request.key.endswith(':contact')]
            self.assertEqual(len(contacts), 1)
            self.assertTrue(contacts[0].contact_verified and contacts[0].ack.value['hit'])
            self.assertEqual(x.b.state()['hp'], before)
            self.assertEqual(self.lease(x.b), first)
        committed=[]
        commit=x.b.store._commit
        def record(draft):
            hit=draft.powers[0][0]<x.b.store.state.powers[0][0]
            commit(draft)
            if hit:committed.append(x.now)
        with patch.object(x.b.store,'_commit',side_effect=record):
            x.advance(.26)
            x.flush(8)
        self.assertEqual(len(committed),1)
        job, = self.f.jobs(YULUO, 4698)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        second = self.lease(x.b)
        self.assertEqual(second['until'], committed[0] + 4)
        self.assertGreater(second['until'], first['until'])
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(self.lease(x.b), second)

    def test_missed_player_receives_no_hit_rate_reduction(self):
        x = self.prepare()

        def inaccurate():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 0
            return x.a.c.sync_shenbing_profile(profile)

        for packet in x.a.call(inaccurate):
            x.a.send(packet)
        x.flush(2)
        self.settle(4695)
        job, = self.f.jobs(YULUO, 4695)
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertFalse(job.ack.value['hit'])
        self.assertIsNone(self.lease(x.b))

    def test_public_players_and_npc_each_receive_one_hit_rate_reduction(self):
        x = self.prepare(public=True, monsters=True)
        raw = self.settle(4696)
        for owner in (x.b, *self.f.extra):
            lease = self.lease(owner)
            self.assertIsNotNone(lease)
            self.assertEqual(lease['target'], owner.e.actor)
            self.assertEqual(lease['modifiers'], {'hit_rate_add': -.15})
        npc_leases = x.a.state()['entry']['status']['career_effect_leases']
        for actor in self.f.mobs:
            self.assertEqual(npc_leases[f'{actor}:{YULUO}:longzhu.hit_rate']['modifiers'],
                             {'hit_rate_add': -.15})
        before = [self.lease(owner) for owner in (x.b, *self.f.extra)]
        x.a.dispatch(raw)
        x.flush(3, extra=self.f.extra)
        self.assertEqual([self.lease(owner) for owner in (x.b, *self.f.extra)], before)


if __name__ == '__main__':
    unittest.main()
