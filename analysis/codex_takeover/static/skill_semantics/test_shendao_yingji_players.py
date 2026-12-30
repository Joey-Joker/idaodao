"""鹰击长空的联赛原输入、命中人数和一次刀意结算。"""
import copy
import random
import unittest
from unittest.mock import patch

from static.skill_semantics import test_gaibang_player_counter_area as players
from static.world_mobs.test_world_mob_runtime import request

ROOT = 19170201


class YingjiFixture(unittest.TestCase):
    groups = (19108300,)
    flush = players.GaibangPlayerAreaTests.flush
    advance = players.GaibangPlayerAreaTests.advance
    create_league_guild = players.GaibangPlayerAreaTests.create_league_guild

    def setUp(self):
        players.GaibangPlayerAreaTests.setUp(self, career=8)

    def ready(self, count=3):
        self.cast_at = self.now
        for index, owner in enumerate(self.enemies):
            owner.x, owner.y = self.b.x + (200 + index * 100 if index < count else 1200), self.b.y
        self.far.x = self.b.x + 901
        self.behind.x = self.b.x - 100
        for owner in self.owners:
            owner.call(owner.sample)
        self.flush(3, extra=self.extra)
        def resources():
            self.b.c.world_mobs.cooldowns[19108001] = self.now + 30
            effect = self.b.c.active[1].bag.effect_handler
            effect.powers[9] = (0, effect.powers[9][1])
            self.b.c.fashion_youyu.publish_current()
        self.b.call(resources)
        before = {owner: owner.state() for owner in self.owners}
        raw = request(ROOT, 5751, self.a.e.actor, actor=self.b.e.actor, direction=0.)
        return before, raw

    def finish(self, before, count, factor):
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-20:])
        jobs = [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith('shendao-yingji:') and job.target_committed]
        self.assertEqual(len(jobs), count, self.b.events[-20:])
        for owner in self.enemies[:count]:
            self.assertLess(owner.state()['hp'][0], before[owner]['hp'][0])
        for owner in (self.ally, self.far, self.behind, *self.enemies[count:]):
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])
        self.assertEqual({job.request.payload['source']['career']['damage_factor'] for job in jobs}, {factor})
        self.assertEqual(self.b.state()['powers'][9][0], 20)
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[19108001]), self.cast_at + 30)
        self.assertFalse([event for event in self.b.events if event[0] == 'career_description_phase_exception'])

class YingjiPlayerTests(YingjiFixture):
    def test_pojun_three_enemies_gain_twenty_once_and_replay_is_idempotent(self):
        before, raw = self.ready()
        self.b.dispatch(raw)
        self.flush(1, extra=self.extra)
        self.advance(.2, extra=self.extra)
        self.flush(30, extra=self.extra)
        self.finish(before, 3, 1.2)
        after = {owner: owner.state() for owner in self.owners}
        self.b.dispatch(raw)
        self.flush(4, extra=self.extra)
        for owner in self.owners:
            self.assertEqual(owner.state()['hp'], after[owner]['hp'])
        self.assertEqual(self.b.state()['powers'], after[self.b]['powers'])

    def test_pojun_second_receiver_store_failure_retries_without_duplicate_damage(self):
        before, raw = self.ready(2)
        self.b.dispatch(raw)
        with patch.object(self.c.store, '_commit', side_effect=OSError('鹰击第二受方写盘失败')):
            self.flush(1, extra=self.extra)
            self.advance(.2, extra=self.extra)
            self.flush(25, extra=self.extra)
        self.assertEqual(self.c.state()['file'], before[self.c]['file'])
        self.assertEqual(self.b.state()['powers'][9][0], 0)
        hp = self.a.state()['hp']
        with patch.object(self.b.store, '_commit', side_effect=OSError('鹰击源方刀意写盘失败')):
            self.advance(.26, extra=self.extra)
            self.flush(25, extra=self.extra)
        self.assertLess(self.c.state()['hp'][0], before[self.c]['hp'][0])
        self.assertEqual(self.b.state()['powers'][9][0], 0)
        self.advance(.26, extra=self.extra)
        self.flush(25, extra=self.extra)
        self.assertEqual(self.a.state()['hp'], hp)
        self.assertEqual(self.b.state()['powers'][9][0], 20)
        self.assertLess(self.c.state()['hp'][0], before[self.c]['hp'][0])

    def test_front_range_and_width_edges_and_unselected_cast(self):
        before, _ = self.ready(2)
        self.a.y = self.b.y + 200
        self.c.x = self.b.x + 900
        self.d.x, self.d.y = self.b.x + 200, self.b.y + 201
        for owner in self.enemies:
            owner.call(owner.sample)
        self.flush(3, extra=self.extra)
        raw = request(ROOT, 5751, 0, actor=self.b.e.actor, direction=0.)
        self.b.dispatch(raw)
        self.flush(1, extra=self.extra)
        self.advance(.2, extra=self.extra)
        self.flush(25, extra=self.extra)
        self.finish(before, 2, 1.1)

    def test_empty_front_does_not_grant_daoyi_or_damage(self):
        before, _ = self.ready(0)
        raw = request(ROOT, 5751, 0, actor=self.b.e.actor, direction=0.)
        self.b.dispatch(raw)
        self.flush(1, extra=self.extra)
        self.advance(.2, extra=self.extra)
        self.flush(5, extra=self.extra)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')))
        for owner in self.owners:
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])
        self.assertEqual(self.b.state()['powers'][9][0], 0)
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[19108001]), self.cast_at + 30)


class YingjiWuquPlayerTests(YingjiFixture):
    groups = (19108100,)

    def test_wuqu_multiple_players_use_base_damage(self):
        before, raw = self.ready()
        self.b.dispatch(raw)
        self.flush(1, extra=self.extra)
        self.advance(.2, extra=self.extra)
        self.flush(30, extra=self.extra)
        self.finish(before, 3, 1.)

    def test_wuqu_single_player_receives_twenty_five_percent_bonus(self):
        before, raw = self.ready(1)
        self.b.dispatch(raw)
        self.flush(1, extra=self.extra)
        self.advance(.2, extra=self.extra)
        self.flush(20, extra=self.extra)
        self.finish(before, 1, 1.25)


class YingjiMissTests(unittest.TestCase):
    flush = players.session.PlayerCombatSessionTests.flush
    advance = players.session.PlayerCombatSessionTests.advance
    duel = players.session.PlayerCombatSessionTests.duel

    def test_real_duel_miss_grants_no_daoyi(self):
        players.session.PlayerCombatSessionTests.setUp(self, careers=(0, 8), target_role_level=73)
        self.duel()
        def select():
            from native_career_enhancements import enhance_profile
            from native_knack_effects import expand_groups
            profile = copy.deepcopy(self.b.c.profile)
            profile['_knack_deco_groups'] = [19108300]
            profile['deco_ids'] = sorted(set(profile['deco_ids']) | set(expand_groups([19108300])))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile = enhance_profile(profile)
            self.b.c.profile = profile
            self.b.c.active[0].update_profile(profile)
        self.b.call(select)
        self.a.x, self.a.y = self.b.x + 200, self.b.y
        self.a.call(self.a.sample)
        self.flush(3)
        seed = next(seed for seed in range(1000) if random.Random(seed).random() > .99)
        self.b.call(lambda: self.b.c.world_mobs.rng.seed(seed))
        hp, power = self.a.state()['hp'], self.b.state()['powers'][9]
        self.b.dispatch(request(ROOT, 5752, self.a.e.actor, actor=self.b.e.actor, direction=0.))
        self.flush(1)
        self.advance(.2)
        self.flush(20)
        jobs = [job for job in self.service.transfers.jobs.values() if job.request.key.startswith('shendao-yingji:')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].ack.accepted)
        self.assertFalse(jobs[0].ack.value['hit'])
        self.assertEqual(self.a.state()['hp'], hp)
        self.assertEqual(self.b.state()['powers'][9], power)


if __name__ == '__main__':
    unittest.main()
