"""万象真人格反生产链：真实 Coordinator、socket 线程和临时 Store。"""
import copy
import math
import random
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request as skill_request
import native_player_combat_wanxiang_counter as counter

ROOT = counter.ROOT


class WanxiangPlayerCounterTests(unittest.TestCase):
    flush = session.PlayerCombatSessionTests.flush
    advance = session.PlayerCombatSessionTests.advance
    duel = session.PlayerCombatSessionTests.duel
    cast = session.PlayerCombatSessionTests.cast
    prepare_league = session.PlayerCombatSessionTests.prepare_league
    create_league_guild = session.PlayerCombatSessionTests.create_league_guild

    def setUp(self):
        session.PlayerCombatSessionTests.setUp(self, careers=(0, 13))
        self.b.call(lambda: self.b.effect.powers.update({10: (0, 4)}))
        original_sample = self.b.terrain.player_sample
        def facing_sample(*args):
            value = original_sample(*args)
            if value is not None:
                value = copy.deepcopy(value)
                value['native_facing'].update(vector=[-1., 0.], physical_vector=[-1., 0.], unit=[-1., 0.])
            return value
        self.b.terrain.player_sample = facing_sample
        self.duel()

    def guard(self, direction=math.pi):
        self.b.dispatch(skill_request(ROOT, 9411, self.a.e.actor, actor=self.b.e.actor, direction=direction))
        self.flush(2)
        self.assertTrue(self.b.call(lambda: (ROOT, 9411) in self.b.c.world_mobs.casts), self.b.events[-24:])
        self.assertTrue(self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9411)]['charged']),
                        self.b.events[-12:])
        self.assertIn(counter.STAMP, self.b.state()['entry']['career_semantics']['13']['statuses']['guard'])

    def jobs(self):
        return [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith(counter.KEY)]

    def test_pojun_real_contact_scales_only_the_confirmed_player(self):
        from native_knack_effects import expand_groups
        def select_pojun():
            from native_shenbing_entry import profile_decorators
            p = self.b.e.profile
            prior = p.pop('_shenbing_entry')
            p['_knack_deco_groups'] = [counter.PJ]
            p['deco_ids'] = sorted(set(prior['base']) | set(expand_groups([counter.PJ])))
            p.update(profile_decorators(p, self.b.store.state.shenbing))
        self.b.call(select_pojun)
        self.guard()
        before = self.a.state()['hp']
        self.cast(9417)
        self.flush(14)
        self.assertLess(self.a.state()['hp'][0], before[0])
        apply, = [job for job in self.jobs() if job.target_committed]
        facts = apply.request.payload['source']['facts']
        self.assertEqual(facts['wanxiang_player_hit_actors'], [self.a.e.actor])
        self.assertEqual(facts['target_player_count'], 1)
        self.assertEqual(facts['wanxiang_pojun_multiplier'], 1)
        self.assertEqual(self.b.state()['powers'][10], (1, 4))

    def test_pojun_real_battlefield_counter_scales_from_two_settled_player_contacts(self):
        from native_knack_effects import expand_groups

        import family_league as league
        third, week, wall, _, _, _ = self.prepare_league()
        wall[0] = week + league.FIRST_START
        self.flush(3, extra=(third,))

        def select_pojun():
            from native_shenbing_entry import profile_decorators
            p = self.b.e.profile
            prior = p.pop('_shenbing_entry')
            p['_knack_deco_groups'] = [counter.PJ]
            p['deco_ids'] = sorted(set(prior['base']) | set(expand_groups([counter.PJ])))
            p.update(profile_decorators(p, self.b.store.state.shenbing))
        self.b.call(select_pojun)

        opposing_players = self.b.call(lambda: self.service.relations.combat_opponents(self.b.c.team.lease))
        expected_actors = {self.a.e.actor, third.e.actor}
        self.assertEqual({row[0].actor for row in opposing_players}, expected_actors)
        self.guard()
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (self.a, third)}
        self.cast(9420)
        self.flush(18, extra=(third,))

        self.assertTrue(all(owner.state()['hp'][0] < before[owner.e.actor]
                            for owner in (self.a, third)))
        jobs = self.jobs()
        contact_jobs = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'contact']
        apply_jobs = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'apply']
        self.assertEqual(len(contact_jobs), 2)
        self.assertEqual(len(apply_jobs), 2)
        self.assertTrue(all(job.status == 'settled' and job.contact_verified and job.ack.accepted
                            and job.ack.value['hit'] for job in contact_jobs))
        self.assertTrue(all(job.status == 'settled' and job.target_committed and job.ack.accepted
                            and job.ack.value['hit'] for job in apply_jobs))
        for job in apply_jobs:
            facts = job.request.payload['source']['facts']
            self.assertEqual(facts['wanxiang_player_hit_actors'], sorted(expected_actors))
            self.assertEqual(facts['target_player_count'], 2)
            self.assertEqual(facts['wanxiang_pojun_multiplier'], 1.1)
        self.assertEqual(self.b.call(lambda: self.b.c.player_combat.wanxiang_last_hits),
                         frozenset(expected_actors))

    def test_rear_attack_does_not_trigger_guard_counter(self):
        self.a.x = 10200
        self.a.call(self.a.sample)
        self.guard()
        before = self.b.state()['hp']
        self.cast(9418)
        self.flush(8)
        self.assertLess(self.b.state()['hp'][0], before[0])
        self.assertFalse(self.jobs())
        self.assertEqual(self.b.state()['powers'][10], (0, 4))

    def test_expired_guard_does_not_trigger_counter(self):
        self.guard()
        self.advance(3.01)
        before = self.b.state()['hp']
        self.cast(9419)
        self.flush(8)
        self.assertLess(self.b.state()['hp'][0], before[0])
        self.assertFalse(self.jobs())
        self.assertEqual(self.b.state()['powers'][10], (0, 4))

    def test_paid_successful_block_counter_applies_once_and_counts_settled_player(self):
        self.guard()
        before_a, before_b = self.a.state(), self.b.state()
        raw, _ = self.cast(9412)
        self.flush(14)
        self.assertEqual(self.b.state()['hp'], before_b['hp'])
        self.assertLess(self.a.state()['hp'][0], before_a['hp'][0])
        self.assertEqual(self.b.call(lambda: self.b.c.player_combat.wanxiang_last_hits), frozenset((self.a.e.actor,)))
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        apply = next(job for job in jobs if job.target_committed)
        self.assertEqual(apply.ack.value['plan']['skill_id'], counter.LEAF)
        self.assertEqual(self.b.state()['powers'][10][0], before_b['powers'][10][0] + 1)
        after_a, after_b = self.a.state(), self.b.state()
        self.a.dispatch(raw)
        self.flush(4)
        self.assertEqual(self.a.state()['hp'], after_a['hp'])
        self.assertEqual(self.b.state()['powers'][10], after_b['powers'][10])
        self.assertEqual(len(self.jobs()), 2)

    def test_fourth_guard_success_routes_auto_guizhen_through_settled_player_contact(self):
        self.b.call(lambda: self.b.effect.powers.update({10: (3, 4)}))
        self.guard()
        guard_status = self.b.state()['entry']['career_semantics']['13']['statuses']['guard']
        self.assertEqual(guard_status['stage'], 4)
        self.assertEqual(self.b.state()['powers'][10][0], 3)

        before_a, before_b = self.a.state(), self.b.state()
        with patch.object(counter, 'split_actions', wraps=counter.split_actions) as split:
            self.cast(9420)
            self.flush(14)

        self.assertLess(self.a.state()['hp'][0], before_a['hp'][0])
        self.assertEqual(self.b.state()['hp'], before_b['hp'])
        self.assertEqual(self.b.state()['powers'][10][0], 4)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 4)
        contact_jobs = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'contact']
        apply_jobs = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'apply']
        self.assertEqual(len(contact_jobs), 2)
        self.assertEqual(len(apply_jobs), 2)
        self.assertTrue(all(job.status == 'settled' and job.contact_verified and job.ack.accepted
                            and job.ack.value['hit'] for job in contact_jobs))
        self.assertTrue(all(job.status == 'settled' and job.target_committed and job.ack.accepted
                            and job.ack.value['hit'] for job in apply_jobs))
        by_phase = {job.request.payload['source']['facts']['phase']: job for job in apply_jobs}
        self.assertEqual(set(by_phase), {counter.LEAF, counter.POJUN})
        self.assertEqual(by_phase[counter.LEAF].ack.value['plan']['skill_id'], counter.LEAF)
        fifth = by_phase[counter.POJUN]
        self.assertEqual(fifth.ack.value['plan']['skill_id'], counter.POJUN)
        self.assertGreater(fifth.ack.value['plan']['damage'], 0)
        self.assertEqual(fifth.request.payload['source']['facts']['wanxiang_damage'], 2)
        self.assertTrue(fifth.request.payload['source']['facts']['guard_fifth_stage'])
        self.assertTrue(fifth.request.payload['wanxiang_wave_id'].endswith(':guizhen'))
        self.assertEqual(fifth.request.payload['wanxiang_guard_receipt'],
                         by_phase[counter.LEAF].request.payload['wanxiang_guard_receipt'] + ':guizhen')
        self.assertIn('guizhen_manual', self.b.state()['entry']['career_semantics']['13']['statuses'])

        fourth_stage_calls = [call for call in split.call_args_list
            if call.args[2].get('block_success') is True]
        self.assertEqual(len(fourth_stage_calls), 1)
        calc, actions, facts = fourth_stage_calls[0].args
        self.assertEqual(calc.wanxiang_counter[0].lease['stage'], 4)
        self.assertTrue(any(a['kind'] == 'followup_damage' and a.get('source_root') == ROOT
            for a in actions))
        self.assertEqual(len(calc.wanxiang_counter), 2)

    def test_original_receiver_store_failure_has_no_counter_until_retry(self):
        self.guard()
        before = self.b.state()
        self.cast(9413)
        self.a.pump()
        with patch.object(self.b.store, '_commit', side_effect=OSError('Wanxiang original receiver Store failure')):
            self.b.pump()
        self.assertEqual(self.b.state()['file'], before['file'])
        self.assertEqual(self.b.state()['entry'], before['entry'])
        self.assertFalse(self.b.call(lambda: self.b.c.player_combat.wanxiang_counters))
        self.assertFalse(self.jobs())
        self.advance(.26)
        self.flush(14)
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual(self.b.call(lambda: self.b.c.player_combat.wanxiang_last_hits), frozenset((self.a.e.actor,)))

    def test_counter_target_store_failure_retries_same_request_once(self):
        self.guard()
        before = self.a.state()
        self.cast(9414)
        for _ in range(9):
            self.a.pump()
            self.b.pump()
            if any(job.request.payload.get('pojun_apply') is not None for job in self.jobs()):
                break
        apply = next(job for job in self.jobs() if job.request.payload.get('pojun_apply') is not None)
        with patch.object(self.a.store, '_commit', side_effect=OSError('Wanxiang counter target Store failure')):
            self.a.pump()
        self.assertFalse(apply.target_committed)
        self.assertIsNone(apply.ack)
        self.assertEqual(self.a.state()['hp'], before['hp'])
        self.assertFalse(self.b.call(lambda: self.b.c.player_combat.wanxiang_last_hits))
        self.advance(.26)
        self.flush(12)
        self.assertEqual(apply.status, 'settled')
        self.assertTrue(apply.target_committed)
        self.assertLess(self.a.state()['hp'][0], before['hp'][0])
        self.assertEqual(self.b.call(lambda: self.b.c.player_combat.wanxiang_last_hits), frozenset((self.a.e.actor,)))

    def test_unpaid_guard_cannot_produce_free_counter(self):
        self.guard()
        self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9411)].update(charged=False))
        self.cast(9415)
        with self.assertRaisesRegex(ValueError, 'paid Wanxiang'):
            self.flush(3)
        self.assertFalse(self.jobs())

    def test_actual_miss_does_not_counter_or_grant_shenyun(self):
        self.a.call(lambda: self.a.e.profile['fight'].__setitem__(37, 1000))
        self.guard()
        seed = next(seed for seed in range(1000) if random.Random(seed).random() > .99)
        self.a.call(lambda: self.a.c.world_mobs.rng.seed(seed))
        before_a, before_b = self.a.state(), self.b.state()
        self.cast(9416)
        self.flush(8)
        self.assertEqual(self.a.state()['hp'], before_a['hp'])
        self.assertEqual(self.b.state()['powers'][10], before_b['powers'][10])
        self.assertFalse(self.jobs())


class WanxiangPaidManualFifthTests(unittest.TestCase):
    setUp = WanxiangPlayerCounterTests.setUp
    flush = WanxiangPlayerCounterTests.flush
    advance = WanxiangPlayerCounterTests.advance
    duel = WanxiangPlayerCounterTests.duel
    cast = WanxiangPlayerCounterTests.cast
    guard = WanxiangPlayerCounterTests.guard
    jobs = WanxiangPlayerCounterTests.jobs

    def test_fourth_guard_then_paid_manual_fifth_uses_new_cast_and_settles_once(self):
        self.b.call(lambda: self.b.effect.powers.update({10: (3, 4)}))
        self.guard()
        guard_cast = self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9411)])
        self.cast(9420)
        self.flush(14)
        before = self.a.state()
        auto_control = before['entry']['status']['career_controls'][str(self.a.e.actor)]
        self.assertEqual(auto_control['source_flow'], 9411)
        previous_jobs = {job.request.key for job in self.jobs()}
        statuses = self.b.state()['entry']['career_semantics']['13']['statuses']
        self.assertIn('guizhen_manual', statuses)
        self.assertEqual(self.b.state()['powers'][10][0], 4)

        raw = skill_request(ROOT, 9421, self.a.e.actor, actor=self.b.e.actor, direction=math.pi)
        with patch.object(counter, '_new_wave', wraps=counter._new_wave) as create_wave:
            self.b.dispatch(raw)
            self.flush(14)

        paid_cast = self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9421)])
        self.assertIsNot(paid_cast, guard_cast)
        self.assertTrue(paid_cast['charged'])
        self.assertTrue(paid_cast['hit'])
        self.assertEqual(paid_cast['request']['request_flow'], 9421)
        self.assertEqual(paid_cast['request']['spell_id'], ROOT)
        self.assertEqual(create_wave.call_count, 1)
        player, reaction, source_cast = create_wave.call_args.args
        self.assertIs(source_cast, paid_cast)
        self.assertIs(player, self.b.c.player_combat)
        self.assertEqual(reaction['origin_kind'], 'paid_fifth')
        self.assertEqual(reaction['flow'], 9421)
        self.assertEqual(reaction['leaf'], counter.POJUN)
        self.assertGreater(reaction['generation'], guard_cast['entry_generation'])
        proof = self.b.state()['entry']['career_semantics']['13']['statuses']['owned_wanxiang_fifth']
        self.assertTrue(all(proof[key] == value for key, value in reaction['stamp'].items()))
        self.assertEqual(proof['generation'], paid_cast['entry_generation'])
        self.assertEqual(proof['actor'], self.b.e.actor)
        self.assertNotIn('guizhen_manual', self.b.state()['entry']['career_semantics']['13']['statuses'])

        jobs = [job for job in self.jobs() if job.request.key not in previous_jobs]
        self.assertEqual(len(jobs), 2)
        contact, = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'contact']
        apply, = [job for job in jobs if job.request.payload['wanxiang_player_stage'] == 'apply']
        self.assertTrue(contact.contact_verified)
        self.assertTrue(apply.target_committed)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted and job.ack.value['hit']
                            for job in jobs))
        self.assertIs(contact.request.source, apply.request.source)
        self.assertEqual(apply.request.payload['pojun_apply'], contact.request.token)
        self.assertEqual(apply.request.payload['wanxiang_wave_id'], reaction['event'])
        self.assertEqual(apply.request.source.actor, self.b.e.actor)
        self.assertEqual(apply.request.target.actor, self.a.e.actor)
        facts = apply.request.payload['source']['facts']
        self.assertEqual(facts['flow'], 9421)
        self.assertEqual(facts['generation'], paid_cast['entry_generation'])
        self.assertEqual(facts['phase'], counter.POJUN)
        plan = apply.ack.value['plan']
        self.assertEqual(plan['skill_id'], counter.POJUN)
        self.assertGreater(plan['damage'], 0)
        self.assertEqual(self.a.state()['hp'][0], before['hp'][0] - plan['damage'])
        control = self.a.state()['entry']['status']['career_controls'][str(self.a.e.actor)]
        self.assertEqual(control['control'], 'suppression')
        self.assertEqual(control['source'], ROOT)
        self.assertEqual(control['source_actor'], self.b.e.actor)
        self.assertEqual(control['source_flow'], 9421)
        self.assertNotEqual(control['source_event'], auto_control['source_event'])
        self.assertGreater(control['until'], self.now)

        after_a, after_b = self.a.state(), self.b.state()
        self.b.dispatch(raw)
        self.flush(4)
        self.assertEqual(self.a.state()['hp'], after_a['hp'])
        self.assertEqual(self.b.state()['powers'][10], after_b['powers'][10])
        self.assertEqual(self.a.state()['entry']['status']['career_controls'],
                         after_a['entry']['status']['career_controls'])
        self.assertEqual(len(self.jobs()), len(previous_jobs) + 2)




if __name__ == '__main__':
    unittest.main(verbosity=2)
