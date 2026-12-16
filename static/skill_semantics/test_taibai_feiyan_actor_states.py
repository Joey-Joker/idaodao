"""飞燕逐月原施法者状态，真实双连接与双方临时 Store。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_skills import DAOSHENG, GUIXUAN
from native_taibai_mechanics import FEIYAN
from skill_support import build_cast_failure
from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
from static.world_mobs.test_world_mob_runtime import request


class FeiyanActorStatesTests(unittest.TestCase):
    def ready(self, sword):
        duel = PlayerDaoshengTests()
        duel.setUp(careers=(0, 1))
        self.addCleanup(duel.doCleanups)
        duel.target_hp(1000000, 1000000)
        duel.b.call(lambda: duel.b.effect.powers.update({9: (sword, 5)}))
        duel.duel()
        return duel

    def buffs(self, owner):
        state = owner.state()['entry']
        return state['buffs'].get(str(owner.e.actor), {})

    def test_paid_first_phase_blocks_new_single_target_and_last_phase_refreshes(self):
        duel = self.ready(1)
        attacker, caster = duel.a, duel.b
        self.assertNotIn('161060', self.buffs(caster))
        paid_at = duel.now
        cast = request(FEIYAN, 6893, attacker.e.actor, actor=caster.e.actor, direction=0.)
        caster.dispatch(cast)
        first = self.buffs(caster)
        for buff in ('1002', '1024', '161060'):
            self.assertAlmostEqual(first[buff]['until'], paid_at + .5)
            self.assertEqual(first[buff]['source'], caster.e.actor)
        self.assertTrue(first['161060']['native'])
        before = attacker.state()
        opposite = request(DAOSHENG, 6894, caster.e.actor, actor=attacker.e.actor, direction=0.)
        self.assertIn(build_cast_failure(DAOSHENG, 6894), attacker.dispatch(opposite))
        self.assertEqual(attacker.state()['file'], before['file'])
        self.assertEqual(attacker.state()['cooldowns'], before['cooldowns'])
        self.assertTrue(any(name == 'player_combat_preflight_rejected' and '无法选为单体目标' in data['reason']
                            for name, data in attacker.events))
        duel.advance(.17)
        duel.flush(6)
        last = self.buffs(caster)
        for buff in ('1002', '1024', '161060'):
            self.assertNotEqual(first[buff]['serial'], last[buff]['serial'])
            self.assertAlmostEqual(last[buff]['until'], duel.now + .5)
        caster.dispatch(cast)
        self.assertEqual(self.buffs(caster)['161060'], last['161060'])
        duel.advance(.5)
        duel.flush(2)
        self.assertNotIn('161060', self.buffs(caster))
        duel.cast(6895)
        accepted = duel.settle(6895)
        self.assertTrue(accepted.target_committed)
        self.assertGreater(accepted.ack.value['plan']['damage'], 0)

    def test_prepaid_single_target_rechecks_defender_on_receipt(self):
        duel = self.ready(2)
        attacker, caster = duel.a, duel.b
        caster.dispatch(request(FEIYAN, 6899, attacker.e.actor, actor=caster.e.actor, direction=0.))
        self.assertTrue(caster.call(lambda: caster.e.last_result['accepted']))
        self.assertNotIn('161060', self.buffs(caster))
        duel.cast(6898)
        for _ in range(30):
            duel.ground()
            attacker.pump()
            jobs = [job for job in duel.service.transfers.jobs.values() if job.request.key.startswith('player:18105001:6898:')]
            if jobs:
                break
            duel.now += .04
            for owner in (attacker, caster):
                owner.call(owner.sample)
        job, = jobs
        self.assertEqual(job.status, 'pending')
        hp = caster.state()['hp']
        duel.now = max(duel.now, caster.call(lambda: caster.e.pending['next_at']))
        for owner in (attacker, caster):
            owner.call(owner.sample)
        # Drive the paid cast's own reply before the receiver drains its mailbox.
        caster.call(lambda: caster.c.world_mobs.accepted(caster.c.active[0].poll_replies()))
        self.assertIn('161060', self.buffs(caster), caster.events[-12:])
        duel.flush(5)
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertIn('无法选为单体目标', str(job.ack))
        self.assertEqual(caster.state()['hp'], hp)

    def test_guixuan_range_hit_can_land_while_original_block_rate_is_reduced(self):
        duel = self.ready(5)
        attacker, caster = duel.a, duel.b

        def set_rate(owner, wire_index, rate):
            profile = copy.deepcopy(owner.c.profile)
            profile['fight'][wire_index] = rate
            return owner.c.sync_shenbing_profile(profile)

        for owner, field, value in ((attacker, 37, 1400), (caster, 38, 1500)):
            for packet in owner.call(lambda: set_rate(owner, field, value)):
                owner.send(packet)
        duel.flush(2)
        started = duel.now
        before_hp = caster.state()['hp'][0]
        attacker.dispatch(request(GUIXUAN, 6896, 0, actor=attacker.e.actor, direction=0.))
        self.assertTrue(attacker.call(lambda: attacker.e.last_result['accepted']))
        caster.dispatch(request(FEIYAN, 6897, attacker.e.actor, actor=caster.e.actor, direction=0.))
        self.assertTrue(caster.call(lambda: caster.e.last_result['accepted']))
        duel.advance(1.61)
        duel.flush(6)
        protected = self.buffs(caster)['161060']
        self.assertGreater(protected['until'], started + 2.)
        for _ in range(44):
            duel.advance(.05)
            duel.flush(3)
            jobs = [job for job in duel.service.transfers.jobs.values() if job.request.key.startswith('guixuan:6896:')]
            if jobs and jobs[0].target_committed:
                break
        self.assertTrue(jobs and jobs[0].target_committed, (attacker.events[-8:], caster.events[-8:]))
        quote = jobs[0].ack.value['plan']
        self.assertGreaterEqual(quote['quoted_at'], protected['until'] - .5)
        self.assertEqual(quote['hits'][0]['block_chance'], 0.)
        self.assertLess(caster.state()['hp'][0], before_hp)


class FeiyanActorNpcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_taibai_feiyan_timing import FeiyanTimingTests
        FeiyanTimingTests.setUpClass()

    def ready(self, sword):
        from static.skill_semantics.test_taibai_feiyan_timing import FeiyanTimingTests
        timing = FeiyanTimingTests()
        self.addCleanup(timing.doCleanups)
        return timing, timing.ready(sword, group=False, empowered=False)

    def test_original_npc_single_target_resumes_after_protection_expires(self):
        from native_dungeon_runtime import quote_npc_attack

        _, (trial, game, entry) = self.ready(1)
        # 让首领保有出招资格，独立观察施方保护期间的原选区。
        game.r.boss['control_immune'] = True
        trial.cast(game, entry, FEIYAN)
        protected = entry.state['buffs'][str(entry.actor)]['161060']
        direct = 78959
        self.assertIn(direct, game.r.boss['row']['skills'])
        game.r.recommendations = [dict(map_id=game.r.context['map_id'],
            boss_id=game.r.boss['row']['boss_id'], basic=dict(skill_id=direct))]
        quoted = []

        def actual_quote(skill, source, target, **kwargs):
            selection = kwargs['catalog_data']['nodes'][str(skill)]['selection']
            quoted.append((skill, selection['method'], selection['modelType']))
            return quote_npc_attack(skill, source, target, **kwargs)

        game.r.rng.seed(1)
        before_hp = game.store.state.powers[0][0]
        with patch('native_dungeon_runtime.quote_npc_attack', side_effect=actual_quote):
            game.r._attack(game.f.terrain.point)
            self.assertTrue(quoted)
            self.assertTrue(all((method, model) != (0, 1) for _, method, model in quoted), quoted)
            self.assertLess(game.store.state.powers[0][0], before_hp)
            quoted.clear()
            game.clock.now = max(protected['until'], game.r.boss['next_attack'])
            game.r.boss['skill_index'] = 0
            game.r.rng.seed(1)
            game.r._attack(game.f.terrain.point)
            self.assertIn((direct, 0, 1), quoted)

    def test_first_failed_phase_does_not_grant_and_slow_retry_starts_full_duration(self):
        from native_buff_protocol import build_buff_add

        timing, (trial, game, entry) = self.ready(2)
        trial.cast(game, entry, FEIYAN)
        first = timing.next(game, entry, accept=False)
        file_before = game.store.path.read_bytes()
        with patch.object(game.store, '_commit', side_effect=OSError('飞燕首击写盘暂缓')):
            self.assertEqual(game.r.accepted(first), [])
        self.assertNotIn('161060', entry.state['buffs'].get(str(entry.actor), {}))
        self.assertEqual(game.store.path.read_bytes(), file_before)
        game.clock.advance(.31)
        save = game.store._commit

        def slow(draft):
            save(draft)
            game.clock.advance(.6)

        with patch.object(game.store, '_commit', side_effect=slow):
            result = game.r.accepted(game.skills.poll_replies())
        row = entry.state['buffs'][str(entry.actor)]['161060']
        self.assertAlmostEqual(row['until'], game.clock() + .5)
        self.assertEqual(result.count(build_buff_add(entry.actor, 161060, entry.actor, row['serial'], 500)), 1)
        self.assertFalse(game.r.accepted(first))


if __name__ == '__main__':
    unittest.main()

