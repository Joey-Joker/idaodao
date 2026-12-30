"""织绮云真人四波的离线规则、范围与原付款ACK结算。"""
import unittest
from unittest.mock import patch

from native_player_combat_changsheng_high import (
    KEY, ROOT, POLICY, allowed, contains, damage_factor,
)


class ChangshengHighContractTests(unittest.TestCase):
    def test_front_half_sphere_uses_physical_layer_and_fengling_radius(self):
        origin = (10000, 0, 3000, 0)
        self.assertTrue(contains(origin, (10500, 0, 3000, 0), 0., 500))
        self.assertFalse(contains(origin, (10501, 0, 3000, 0), 0., 500))
        self.assertTrue(contains(origin, (11000, 0, 3000, 0), 0., 1000))
        self.assertFalse(contains(origin, (11001, 0, 3000, 0), 0., 1000))
        self.assertFalse(contains(origin, (9999, 0, 3000, 0), 0., 1000))
        self.assertFalse(contains(origin, (10400, 0, 3917, 0), 0., 1000))
        self.assertTrue(contains(origin, (10400, 1, 3001, 0), 0., 1000))
        self.assertFalse(contains(origin, (10400, 0, 3000, 1), 0., 1000))

    def test_pojun_multiplier_is_per_distinct_player_and_capped(self):
        self.assertEqual([damage_factor(count) for count in (1, 2, 3, 6, 9)],
                         [1., 1.1, 1.2, 1.5, 1.5])
        for count in (0, -1, 1.5):
            with self.subTest(count=count), self.assertRaises(ValueError):
                damage_factor(count)

    def test_final_channel_immunity_ends_only_for_its_exact_final_action(self):
        facts = dict(scope=(123, 1, 1, 0))
        action = dict(kind='end_sequence_control_immunity', cause_skill=ROOT,
                      reason='actual_final_even_miss', source_root=ROOT)
        self.assertTrue(allowed(action, cast=False, facts=facts))
        self.assertFalse(allowed(action, cast=True, facts=facts))
        self.assertFalse(allowed(dict(action, cause_skill=11150401), cast=False, facts=facts))
        expired = dict(kind='end_sequence_control_immunity',
                       reason='expired_high_channel', source_root=ROOT)
        self.assertTrue(allowed(expired, cast=False, facts=facts))
        self.assertFalse(allowed(expired, cast=True, facts=facts))
        self.assertFalse(allowed(dict(expired, source_root=11150401), cast=False, facts=facts))


class ChangshengHighPlayerTests(unittest.TestCase):
    def setup_combat(self, group=None):
        from static.skill_semantics import test_player_combat_session as fixture

        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(12, 12))
        if group is not None:
            from knack_state import catalog
            from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack

            knack = next(option['iKnackID'] for row in catalog().slots(12)
                         for option in catalog().options(12, row['iKnackPointPos'])
                         if option['iSkillDecoID'] == group)
            select_knack(x, knack, group, owner=x.a)

        def enable():
            x.a.e.profile['_description_semantics_enabled'] = True
            x.a.effect.powers[9] = (0, 100)
            x.a.c.fashion_youyu.publish_current()

        x.a.call(enable)
        return x

    def cast_high(self, x, flow, extra=()):
        from static.world_mobs.test_world_mob_runtime import request

        raw = request(ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(result.get('accepted'), (result, x.a.events[-12:], x.b.events[-12:]))

        for _ in range(160):
            x.advance(.2, extra=extra)
            if x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, flow)].get('hit')):
                break

        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, flow)].get('hit')),
                        (x.a.events[-20:], x.b.events[-20:]))
        service = x.a.call(lambda: x.a.c.player_combat)
        jobs = [service.manager.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                if key.startswith(f'{KEY}{flow}:')]
        return raw, jobs

    def test_four_paid_phases_probe_and_apply_on_single_duel_target(self):
        x = self.setup_combat(group=11314100)
        x.duel()
        before = x.b.state()['hp'][0]
        import native_player_combat_phase as phases
        finish = phases.finish_source
        gains = []

        def record_gain(source, plan, **kwargs):
            result = finish(source, plan, **kwargs)
            if source.facts['root'] == ROOT:
                gains.append((source.facts['ordinal'],
                              result.changes[9][0] - source.facts['powers'][9][0]))
            return result

        with patch.object(phases, 'finish_source', side_effect=record_gain):
            raw, jobs = self.cast_high(x, 1951)

        self.assertEqual(len(jobs), 8, ([(job.request.key, job.status) for job in jobs], x.a.events[-20:]))
        probes = [job for job in jobs if job.request.payload.get('pojun_probe') is True]
        applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual(len(probes), 4)
        self.assertEqual(len(applies), 4)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        self.assertEqual([job.request.payload['source']['facts']['ordinal'] for job in probes], [1, 2, 3, 4])
        self.assertEqual([job.request.payload['source']['facts']['target_player_count'] for job in applies], [1] * 4)
        self.assertLess(x.b.state()['hp'][0], before)
        # 初始姿态采样为脱战；每次正伤害ACK续接10秒战斗租约，凤仪不会按脱战衰减。
        self.assertEqual(gains, [(1, 2), (2, 2), (3, 2), (4, 2)])
        impacts = [job.ack.value['plan']['quoted_at'] for job in applies
                   if job.ack.value['plan']['damage'] > 0]
        lease = x.a.state()['entry']['status']['career_public_combat']
        self.assertGreaterEqual(lease['until'], max(impacts) + 10)
        self.assertEqual(lease['source_root'], ROOT)
        after = x.a.state()['powers'][9]
        self.assertGreaterEqual(after[0], 8)
        x.advance(1.05)
        ticked = x.a.state()
        self.assertGreaterEqual(ticked['powers'][9][0], after[0] + 1)
        self.assertIs(ticked['entry']['career_semantics']['12']['counters']['fengyi_clock']['combat'], True)
        after = ticked['powers'][9]
        lease_before_replay = x.a.state()['entry']['status']['career_public_combat']
        with patch.object(phases, 'finish_source', wraps=finish) as duplicate:
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual(duplicate.call_count, 0)
        self.assertEqual(x.a.state()['powers'][9], after)
        self.assertEqual(x.a.state()['entry']['status']['career_public_combat'], lease_before_replay)

    def declare_second_enemy(self, x):
        from static.skill_semantics import test_player_combat_session as fixture

        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='织绮云第二敌对玩家')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        second = fixture.ConnectionOwner(x, role, 10200)
        self.addCleanup(second.close)
        wall, guilds = x.declare_public_war()
        second.call(lambda: setattr(second.store, 'wall_clock', lambda: wall[0]))
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'f' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(x.b.e.actor, guilds[1], True, 'a' * 64))
        x.flush(3, extra=(second,))
        return second

    def test_pojun_uses_distinct_hits_for_each_wave_damage_and_cooldown(self):
        x = self.setup_combat(group=11314100)
        second = self.declare_second_enemy(x)
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, second)}
        import native_player_combat_phase as phases
        finish = phases.finish_source
        cooldowns = []

        def record_cooldown(source, plan, **kwargs):
            result = finish(source, plan, **kwargs)
            if source.facts['root'] == ROOT:
                cooldowns.extend(action['delta_ms'] for action in result.batch.actions
                                 if action['kind'] == 'cooldown' and action['skill'] == ROOT)
            return result

        with patch.object(phases, 'finish_source', side_effect=record_cooldown):
            _, jobs = self.cast_high(x, 1953, extra=(second,))

        probes = {(job.request.payload['source']['facts']['ordinal'], job.request.target.actor): job
                  for job in jobs if job.request.payload.get('pojun_probe') is True}
        applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual(len(probes), 8)
        self.assertEqual(len(applies), 8)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        self.assertTrue(all(job.request.payload['source']['facts']['target_player_count'] == 2
                            for job in applies))
        for job in applies:
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.1)
            self.assertGreater(job.ack.value['plan']['damage'], 0)
        for owner in (x.b, second):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])
        self.assertEqual(cooldowns, [-1000])
        high = x.a.e.state['career_semantics']['12']['statuses'][
            f'cast:{ROOT}:1953:{x.a.c.world_mobs.casts[(ROOT, 1953)]["entry_generation"]}']
        self.assertEqual(high['high_cd_ms'], 1000)

    def test_fengling_last_wave_installs_knockup_and_closes_channel_immunity(self):
        x = self.setup_combat()
        x.duel()

        def activate_fengling():
            entry = x.a.e
            scope = x.a.c.fashion_youyu.tx.context()['scope']
            state = entry.fresh_state(scope)
            own = state.setdefault('career_semantics', {}).setdefault(
                '12', dict(statuses={}, once=[], counters={}))
            from native_career_mechanic_state import profile_fingerprint
            own.update(scope=list(scope), profile=profile_fingerprint(entry.profile))
            own['statuses']['fengling'] = dict(until=entry.clock() + 30,
                                               started=entry.clock(), source=11151101)
            entry.scope, entry.state = scope, state
            x.a.c.fashion_youyu.publish_current()

        x.a.call(activate_fengling)
        import native_player_combat_control as controls
        install = controls.installed
        installed = []

        def record_install(proposal, **kwargs):
            result = install(proposal, **kwargs)
            if (proposal is not None and proposal.relation.root == ROOT
                    and 'knockup' in proposal.slots):
                row = proposal.entry.state['status']['career_controls'][str(proposal.entry.actor)]
                installed.append((proposal.entry.clock(), row['until']))
            return result

        with patch.object(controls, 'installed', side_effect=record_install):
            _, jobs = self.cast_high(x, 1952)
        final = [job for job in jobs if job.request.payload.get('pojun_apply') is not None
                 and job.request.payload['source']['facts']['ordinal'] == 4]
        self.assertEqual(len(final), 1)
        target = x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((target['control'], target['source']), ('knockup', ROOT))
        self.assertGreater(target['until'], x.now)
        self.assertLessEqual(target['until'] - x.now, 1)
        self.assertEqual(len(installed), 1)
        self.assertAlmostEqual(installed[0][1] - installed[0][0], 1, places=8)
        self.assertTrue(x.b.call(lambda: controls.controlled(
            x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=target['until'] - .001)))
        x.advance(target['until'] - x.now + .001)
        self.assertFalse(x.b.call(lambda: controls.controlled(
            x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=x.now)))
        source_status = x.a.e.state['career_semantics']['12']['statuses']
        self.assertNotIn('high_channel', source_status)
        cast_key = f'{ROOT}:1952:{x.a.c.world_mobs.casts[(ROOT, 1952)]["entry_generation"]}'
        leases = x.a.e.state['status'].get('career_effect_leases', {})
        self.assertFalse(any(row.get('cast_key') == cast_key for row in leases.values()))

    def test_receiver_store_failure_retries_without_consuming_contact_or_reward(self):
        from static.world_mobs.test_world_mob_runtime import request

        x = self.setup_combat(group=11314100)
        x.duel()
        before_target = x.b.state()
        raw = request(ROOT, 1954, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        write_failed = False
        for _ in range(160):
            with patch.object(x.b.store, '_commit', side_effect=OSError('temporary HIGH receiver write failure')) as writer:
                x.advance(.2)
                if writer.call_count:
                    write_failed = True
                    break
        self.assertTrue(write_failed, x.a.events[-20:])
        token = x.a.call(lambda: x.a.c.player_combat.tx.active)
        self.assertIsNotNone(token)
        job = x.a.call(lambda: x.a.c.player_combat.manager.transfers.jobs[token])
        self.assertIsNotNone(job.request.payload.get('pojun_apply'))
        self.assertEqual(job.status, 'pending')
        self.assertEqual(x.a.state()['powers'][9][0], 0)
        failed_lease = x.a.state()['entry']['status']['career_public_combat']
        self.assertEqual(failed_lease['until'], 0)
        self.assertNotIn('source_root', failed_lease)
        failed_target = x.b.state()
        self.assertEqual((failed_target['file'], failed_target['hp'], failed_target['entry']),
                         (before_target['file'], before_target['hp'], before_target['entry']))

        for _ in range(160):
            x.advance(.2)
            if x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, 1954)].get('hit')):
                break
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, 1954)].get('hit')),
                        (x.a.events[-20:], x.b.events[-20:]))
        jobs = [x.a.c.player_combat.manager.transfers.jobs[token]
                for key, (_, token) in x.a.c.player_combat.tx.history.items()
                if key.startswith(f'{KEY}1954:')]
        self.assertEqual(len(jobs), 8)
        self.assertTrue(all(item.status == 'settled' and item.ack.accepted for item in jobs))
        self.assertEqual(job.status, 'settled')
        self.assertGreaterEqual(x.a.state()['powers'][9][0], 8)
        self.assertLess(x.b.state()['hp'][0], before_target['hp'][0])
        after = x.b.state()
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual((x.b.state()['file'], x.b.state()['hp']), (after['file'], after['hp']))


if __name__ == '__main__':
    unittest.main()
