"""长生破军：实际 Entry、双方 socket owner、受方 Store 和唯一 ACK。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_changsheng_pojun import BASIC, CORE, KEY, WUJIN_KEY
from static.skill_semantics import test_player_combat_changsheng_high as high_fixture
from static.world_mobs.test_world_mob_runtime import request


class ChangshengCorePojunTests(unittest.TestCase):
    setup_combat = high_fixture.ChangshengHighPlayerTests.setup_combat
    declare_second_enemy = high_fixture.ChangshengHighPlayerTests.declare_second_enemy

    def jobs(self, x, prefix):
        service = x.a.call(lambda: x.a.c.player_combat)
        return [service.manager.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                if key.startswith(prefix)]

    def cast_core(self, x, flow=1981, extra=()):
        x.a.call(lambda: x.a.effect.powers.update({9: (80, 100)}))
        raw = request(CORE, flow, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.e.last_result.get('accepted'), (x.a.e.last_result, x.a.events[-12:]))
        for _ in range(40):
            x.advance(.1, extra=extra)
            jobs = self.jobs(x, f'{KEY}{flow}:')
            if jobs and all(job.status == 'settled' for job in jobs) and x.a.c.player_combat.changsheng_pojun is None:
                break
        return raw, self.jobs(x, f'{KEY}{flow}:')

    def test_core_real_charge_applies_native_knockup_without_damage(self):
        x = self.setup_combat(group=11316100)
        x.duel()
        before = x.b.state()['hp']
        raw, jobs = self.cast_core(x)
        self.assertEqual(len(jobs), 1, (x.a.events[-15:], x.b.events[-15:], x.a.state()['entry']))
        self.assertEqual(jobs[0].status, 'settled')
        self.assertTrue(jobs[0].ack.accepted)
        self.assertTrue(jobs[0].ack.value['applied'])
        self.assertNotIn('plan', jobs[0].ack.value)
        self.assertEqual(x.b.state()['hp'], before)
        row = x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((row['source'], row['control']), (CORE, 'knockup'))
        self.assertGreater(row['until'], x.now)
        self.assertEqual(x.a.state()['powers'][9][0], 0)
        before_history = len(x.a.c.player_combat.tx.history)
        x.a.dispatch(raw); x.flush(3)
        self.assertEqual(len(x.a.c.player_combat.tx.history), before_history)
        self.assertEqual(x.b.state()['hp'], before)

    def test_core_clears_actual_player_suppression_only_after_source_store_and_replay_once(self):
        import math
        from knack_state import catalog
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_player_combat_control import controlled

        x = self.setup_combat(group=11316100)
        knack = next(option['iKnackID'] for row in catalog().slots(12)
                     for option in catalog().options(12, row['iKnackPointPos'])
                     if option['iSkillDecoID'] == 11312300)
        select_knack(x, knack, 11312300, owner=x.b)
        def enable_attacker():
            x.b.e.profile['_description_semantics_enabled'] = True
            x.b.effect.powers[9] = (0, 100)
            x.b.c.fashion_youyu.publish_current()
        x.b.call(enable_attacker)
        x.duel()
        x.b.dispatch(request(11150401, 1990, x.a.e.actor, actor=x.b.e.actor, direction=math.pi))
        self.assertTrue(x.b.e.last_result.get('accepted'), x.b.events[-12:])
        for _ in range(30):
            x.advance(.1)
            if x.a.call(lambda: controlled(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)):
                break
        row = copy.deepcopy(x.a.state()['entry']['status']['career_controls'][str(x.a.e.actor)])
        self.assertEqual((row['control'], row['source'], row['source_actor']),
                         ('suppression', 11150401, x.b.e.actor))
        generation = x.a.e.generation
        x.a.dispatch(request(BASIC, 1991, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertEqual(x.a.e.generation, generation)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(x.a.e.actor)], row)
        x.a.call(lambda: x.a.effect.powers.update({9: (80, 100)}))
        failed = request(CORE, 1992, 0, actor=x.a.e.actor, direction=0.)
        with patch.object(x.a.store, '_commit', side_effect=OSError('suppressed core source Store')):
            x.a.dispatch(failed)
        self.assertEqual(x.a.e.generation, generation)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(x.a.e.actor)], row)
        self.assertEqual(x.a.state()['powers'][9], (80, 100))
        raw = request(CORE, 1993, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.e.last_result.get('accepted'), (x.a.e.last_result, x.a.events[-15:]))
        self.assertEqual(x.a.e.generation, generation + 1)
        self.assertFalse(x.a.call(lambda: controlled(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))
        self.assertNotIn(str(x.a.e.actor), x.a.state()['entry']['status']['career_controls'])
        pending = copy.deepcopy(x.a.e.state['career_semantics']['12']['statuses']['core_pending'])
        self.assertGreater(pending['until'], x.now)
        self.assertEqual(x.a.state()['powers'][9], (80, 100))
        x.a.dispatch(raw)
        self.assertEqual(x.a.e.generation, generation + 1)
        self.assertEqual(x.a.e.state['career_semantics']['12']['statuses']['core_pending'], pending)

    def test_core_multiplayer_and_wujin_award_only_distinct_successful_acks(self):
        x = self.setup_combat(group=11316100)
        second = self.declare_second_enemy(x)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, second)}
        raw, jobs = self.cast_core(x, 1982, extra=(second,))
        self.assertEqual(len(jobs), 2, ([(j.request.key, j.status) for j in jobs], x.a.events[-12:]))
        self.assertTrue(all(j.status == 'settled' and j.ack.accepted and j.ack.value['applied'] for j in jobs))
        meta = x.a.e.state['career_semantics']['12']['statuses'][
            f'cast:{CORE}:1982:{jobs[0].request.payload["source"]["facts"]["generation"]}']
        self.assertEqual(meta['core_pojun_bonus'], 5)
        for owner in (x.b, second):
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
        x.advance(1.05, extra=(second,))
        wujin = request(BASIC, 1983, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(wujin)
        self.assertTrue(x.a.e.last_result.get('accepted'), (x.a.e.last_result, x.a.events[-15:]))
        for _ in range(30):
            x.advance(.1, extra=(second,))
            wujin_jobs = self.jobs(x, f'{WUJIN_KEY}1983:')
            if wujin_jobs and x.a.c.player_combat.changsheng_pojun is None:
                break
        contacts = [j for j in wujin_jobs if j.request.payload.get('pojun_probe') is True]
        applied = [j for j in wujin_jobs if j.request.payload.get('pojun_apply') is not None]
        self.assertEqual((len(contacts), len(applied)), (2, 2))
        self.assertTrue(all(j.status == 'settled' and j.ack.accepted and j.contact_verified
                            and j.ack.value['hit'] and not j.target_committed for j in contacts))
        self.assertTrue(all(j.status == 'settled' and j.ack.accepted and j.target_committed for j in applied))
        self.assertTrue(all(j.request.payload['source']['facts']['phase'] == 11150004 for j in applied))
        self.assertTrue(all(j.request.payload['source']['career']['damage_factor'] == 2 for j in contacts))
        self.assertTrue(all(j.request.payload['source']['facts']['target_player_count'] == 2 for j in applied))
        self.assertTrue(all(j.ack.value['source_modifiers']['damage_factor'] == 2.2 for j in applied))
        generation = applied[0].request.payload['source']['facts']['generation']
        meta = x.a.e.state['career_semantics']['12']['statuses'][f'cast:{BASIC}:1983:{generation}']
        self.assertEqual(meta['core_pojun_bonus'], 5)
        for owner in (x.b, second):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor][0])
        history = len(x.a.c.player_combat.tx.history)
        hp = [owner.state()['hp'] for owner in (x.b, second)]
        x.a.dispatch(raw); x.a.dispatch(wujin); x.flush(3, extra=(second,))
        self.assertEqual(len(x.a.c.player_combat.tx.history), history)
        self.assertEqual([owner.state()['hp'] for owner in (x.b, second)], hp)

    def test_second_target_failures_preserve_first_ack_and_award_bonus_once(self):
        for root, prefix, flow in ((CORE, KEY, 1991), (BASIC, WUJIN_KEY, 1993)):
            with self.subTest(root=root):
                x = self.setup_combat(group=11316100)
                second = self.declare_second_enemy(x)
                if root == BASIC:
                    self.cast_core(x, flow - 1, extra=(second,))
                    x.advance(1.05, extra=(second,))
                else:
                    x.a.call(lambda: x.a.effect.powers.update({9: (80, 100)}))
                before_second = second.state()
                raw = request(root, flow, x.b.e.actor if root == BASIC else 0,
                              actor=x.a.e.actor, direction=0.)
                commit = second.store._commit
                failed = []

                def fail_second(proposed):
                    active = [job for job in x.service.transfers.jobs.values()
                              if job.request.key.startswith(f'{prefix}{flow}:')
                              and job.request.target.actor == second.e.actor
                              and job.status == 'target_committing']
                    if active:
                        failed.extend(active)
                        raise OSError('temporary second target commit failure')
                    return commit(proposed)

                with patch.object(second.store, '_commit', side_effect=fail_second):
                    x.a.dispatch(raw)
                    self.assertTrue(x.a.e.last_result.get('accepted'), x.a.events[-15:])
                    for _ in range(50):
                        x.advance(.1, extra=(second,))
                        if failed:
                            break
                    self.assertEqual(len(failed), 1, x.a.events[-20:])
                    job = failed[0]
                    jobs = self.jobs(x, f'{prefix}{flow}:')
                    self.assertEqual(len(jobs), 4 if root == BASIC else 2)
                    first = next(item for item in jobs if item.request.target.actor == x.b.e.actor
                                 and not item.request.payload.get('pojun_probe'))
                    self.assertEqual(first.status, 'settled')
                    self.assertTrue(first.ack.accepted)
                    if root == BASIC:
                        self.assertIn(job.request.payload['pojun_apply'], [item.request.token for item in jobs
                            if item.contact_verified and item.request.target.actor == second.e.actor])
                    self.assertEqual(job.status, 'pending')
                    service = x.a.c.player_combat
                    wave = service.changsheng_pojun
                    self.assertEqual(wave.hits, (x.b.e.actor,))
                    generation = job.request.payload['source']['facts']['generation']
                    identity = f'cast:{root}:{flow}:{generation}'
                    meta = x.a.state()['entry']['career_semantics']['12']['statuses'][identity]
                    self.assertNotIn('core_pojun_bonus', meta)
                retry_before = second.state()
                self.assertEqual(retry_before['hp'], before_second['hp'])
                self.assertEqual(retry_before['entry'], before_second['entry'])
                source_before = x.a.state()
                first_after = x.b.state()
                x.now += .3
                for owner in (x.a, x.b, second):
                    owner.call(owner.sample)
                target_packets = second.call(second.c.player_combat.poll)
                for packet in target_packets:
                    second.send(packet)
                self.assertEqual(job.status, 'acknowledged')
                self.assertTrue(job.target_committed and job.ack.accepted)
                self.assertTrue(job.ack.value['applied'] if root == CORE else job.ack.value['hit'])
                target_after = second.state()
                ack = copy.deepcopy(job.ack)
                with patch.object(service.tx, 'prepare_source',
                                  side_effect=OSError('temporary second ACK source prepare failure')):
                    for _ in range(2):
                        with self.assertRaisesRegex(OSError, 'second ACK source prepare failure'):
                            x.a.call(service.tx.poll)
                        self.assertEqual(job.status, 'acknowledged')
                        self.assertEqual(job.ack, ack)
                        self.assertIs(service.changsheng_pojun, wave)
                        self.assertEqual(x.a.state(), source_before)
                        self.assertEqual(second.state(), target_after)
                for packet in x.a.call(service.tx.poll):
                    x.a.send(packet)
                self.assertEqual(job.status, 'settled')
                self.assertIsNone(service.changsheng_pojun)
                after = x.a.state()
                meta = after['entry']['career_semantics']['12']['statuses'][identity]
                self.assertEqual(meta['core_pojun_bonus'], 5)
                self.assertEqual(after['powers'][9][0], source_before['powers'][9][0] + 5)
                self.assertEqual(second.state(), target_after)
                self.assertEqual(x.b.state(), first_after)
                if root == BASIC:
                    self.assertLess(target_after['hp'][0], before_second['hp'][0])
                else:
                    self.assertEqual(target_after['hp'], before_second['hp'])
                history = dict(service.tx.history)
                x.a.dispatch(raw)
                x.flush(3, extra=(second,))
                self.assertEqual(service.tx.history, history)
                self.assertEqual(x.a.state()['powers'][9], after['powers'][9])
                self.assertEqual(second.state()['hp'], target_after['hp'])
                self.assertEqual(second.state()['entry']['status'].get('career_controls'),
                                 target_after['entry']['status'].get('career_controls'))
                self.assertEqual(x.b.state()['hp'], first_after['hp'])

    def test_core_and_wujin_seven_players_hit_real_bonus_caps(self):
        from static.skill_semantics import test_player_combat_session as fixture

        x = self.setup_combat(group=11316100)
        wall, guilds = x.declare_public_war()
        enemies = []
        roles = [x.a.role, x.b.role]
        for index in range(1, 7):
            role = dict(x.b.role, actor_id=x.b.e.actor + index, name=f'沐火归灵敌对目标{index}')
            roles.append(role)
            fixture.save_roles(x.f.root / 'offline_roles.json', roles)
            enemy = fixture.ConnectionOwner(x, role, x.a.x + 200 + index * 30)
            self.addCleanup(enemy.close)
            enemy.call(lambda: setattr(enemy.store, 'wall_clock', lambda: wall[0]))
            enemy.call(lambda enemy=enemy: enemy.c.social.join_alliance(enemy.e.actor, 5))
            x.b.call(lambda enemy=enemy, index=index: x.b.c.social.invite_to_family(
                enemy.e.actor, f'{index:064x}'))
            enemy.call(lambda index=index: enemy.c.social.answer_family_invitation(
                x.b.e.actor, guilds[1], True, f'{index:064x}'))
            enemies.append(enemy)
        x.flush(3, extra=tuple(enemies))

        _, jobs = self.cast_core(x, 1989, extra=tuple(enemies))
        for _ in range(30):
            if x.a.call(lambda: x.a.c.player_combat.changsheng_pojun is None):
                break
            x.advance(.1, extra=tuple(enemies))
        jobs = self.jobs(x, f'{KEY}1989:')
        self.assertEqual(len(jobs), 7, ([(job.request.target.actor, job.status) for job in jobs], x.a.events[-15:]))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted and job.ack.value['applied']
                            for job in jobs))
        generation = jobs[0].request.payload['source']['facts']['generation']
        meta = x.a.e.state['career_semantics']['12']['statuses'][f'cast:{CORE}:1989:{generation}']
        self.assertEqual(meta['core_pojun_bonus'], 25)
        x.advance(1.05, extra=tuple(enemies))
        raw = request(BASIC, 1990, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.e.last_result.get('accepted'), (x.a.e.last_result, x.a.events[-15:]))
        for _ in range(60):
            x.advance(.1, extra=tuple(enemies))
            wujin_jobs = self.jobs(x, f'{WUJIN_KEY}1990:')
            if wujin_jobs and x.a.call(lambda: x.a.c.player_combat.changsheng_pojun is None):
                break
        contacts = [job for job in wujin_jobs if job.request.payload.get('pojun_probe') is True]
        applies = [job for job in wujin_jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual((len(contacts), len(applies)), (7, 7),
                         ([(job.request.key, job.status) for job in wujin_jobs], x.a.events[-15:]))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted and job.ack.value['hit']
                            for job in contacts))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted and job.target_committed
                            for job in applies))
        self.assertTrue(all(job.request.payload['source']['facts']['target_player_count'] == 7
                            for job in applies))
        self.assertTrue(all(job.ack.value['source_modifiers']['damage_factor'] == 3
                            for job in applies))
        generation = applies[0].request.payload['source']['facts']['generation']
        meta = x.a.e.state['career_semantics']['12']['statuses'][f'cast:{BASIC}:1990:{generation}']
        self.assertEqual(meta['core_pojun_bonus'], 25)

    def test_core_control_immunity_is_not_counted_for_pojun_bonus(self):
        x = self.setup_combat(group=11316100)
        x.duel()
        second = self.declare_second_enemy(x)

        def make_immune():
            entry = x.b.e
            scope = x.b.c.fashion_youyu.tx.context()['scope']
            state = entry.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['test:core-control-immunity'] = dict(
                kind='superarmor', target=entry.actor, scope=scope, until=entry.clock()+30,
                modifiers={'immune_control': True})
            entry.scope, entry.state = scope, state

        x.b.call(make_immune)
        _, jobs = self.cast_core(x, 1984, extra=(second,))
        self.assertEqual(len(jobs), 2)
        immune = next(job for job in jobs if job.request.target.actor == x.b.e.actor)
        landed = next(job for job in jobs if job.request.target.actor == second.e.actor)
        self.assertTrue(immune.ack.accepted)
        self.assertFalse(immune.ack.value['applied'])
        self.assertTrue(landed.ack.accepted and landed.ack.value['applied'])
        meta = x.a.e.state['career_semantics']['12']['statuses'][
            f'cast:{CORE}:1984:{landed.request.payload["source"]["facts"]["generation"]}']
        self.assertNotIn('core_pojun_bonus', meta)

    def test_core_out_of_range_player_is_not_enqueued_or_counted(self):
        x = self.setup_combat(group=11316100)
        x.duel()
        x.b.x = x.a.x + 501
        x.b.call(x.b.sample)
        x.flush(2)
        _, jobs = self.cast_core(x, 1988)
        self.assertEqual(jobs, [])
        generation = x.a.e.generation
        meta = x.a.e.state['career_semantics']['12']['statuses'][f'cast:{CORE}:1988:{generation}']
        self.assertNotIn('core_pojun_bonus', meta)

    def test_core_receiver_store_failure_retries_knockup_and_replay_once(self):
        x = self.setup_combat(group=11316100)
        x.duel()
        x.a.call(lambda: x.a.effect.powers.update({9: (80, 100)}))
        before = x.b.state()
        raw = request(CORE, 1985, 0, actor=x.a.e.actor, direction=0.)
        commit = x.b.store._commit
        failed_jobs = []

        def fail_core_commit(proposed):
            active = [job for job in x.service.transfers.jobs.values()
                      if job.request.key.startswith(f'{KEY}1985:') and job.status == 'target_committing']
            if active:
                failed_jobs.extend(active)
                raise OSError('temporary core receiver write failure')
            return commit(proposed)

        with patch.object(x.b.store, '_commit', side_effect=fail_core_commit):
            x.a.dispatch(raw)
            self.assertTrue(x.a.e.last_result.get('accepted'), x.a.events[-12:])
            for _ in range(40):
                x.advance(.1)
                if failed_jobs:
                    break
            self.assertEqual(len(failed_jobs), 1)
            token = x.a.call(lambda: x.a.c.player_combat.tx.active)
            self.assertIsNotNone(token, x.a.events[-15:])
            job = x.service.transfers.jobs[token]
            self.assertIs(job, failed_jobs[0])
            self.assertEqual(job.status, 'pending')
        self.assertEqual(job.status, 'pending')
        failed = x.b.state()
        self.assertEqual(failed['hp'], before['hp'])
        failed_entry = failed['entry'] or {}
        before_entry = before['entry'] or {}
        self.assertEqual((failed_entry.get('status') or {}).get('career_controls'),
                         (before_entry.get('status') or {}).get('career_controls'))
        self.assertTrue(any(event == 'player_combat_store_retry' for event, _ in x.b.events))

        x.advance(.26)
        x.flush(3)
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.ack.accepted and job.ack.value['applied'])
        self.assertEqual(x.b.state()['hp'], before['hp'])
        control = x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((control['source'], control['control']), (CORE, 'knockup'))
        source_before = x.a.state()
        core_meta_before = copy.deepcopy(source_before['entry']['career_semantics']['12']['statuses'][
            f'cast:{CORE}:1985:{job.request.payload["source"]["facts"]["generation"]}'])
        history = dict(x.a.c.player_combat.tx.history)
        x.a.dispatch(raw)
        x.flush(3)
        source_after = x.a.state()
        self.assertEqual(source_after['powers'][9], source_before['powers'][9])
        self.assertEqual(source_after['entry']['career_semantics']['12']['statuses'][
            f'cast:{CORE}:1985:{job.request.payload["source"]["facts"]["generation"]}'], core_meta_before)
        self.assertEqual(x.a.c.player_combat.tx.history, history)
        self.assertEqual(x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)], control)
        self.assertEqual(job.status, 'settled')

    def test_wujin_committed_ack_survives_source_prepare_failure_and_replay_once(self):
        x = self.setup_combat(group=11316100)
        x.duel()
        self.cast_core(x, 1986)
        x.advance(1.05)
        before_target = x.b.state()['hp']
        raw = request(BASIC, 1987, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.e.last_result.get('accepted'), x.a.events[-12:])
        service = x.a.c.player_combat
        job = None
        for _ in range(60):
            token = x.a.call(lambda: service.tx.active)
            if token is not None:
                candidate = x.service.transfers.jobs[token]
                if candidate.request.payload.get('pojun_apply') is not None:
                    job = candidate
                    break
            x.advance(.1)
        self.assertIsNotNone(job, x.a.events[-15:])
        self.assertTrue(job.request.key.startswith(f'{WUJIN_KEY}1987:'))
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 1)
        for packet in x.b.call(x.b.c.player_combat.poll):
            x.b.send(packet)
        self.assertEqual(job.status, 'acknowledged')
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2)
        target = x.b.state()
        self.assertLess(target['hp'][0], before_target[0])
        source_before = x.a.state()
        wave = service.changsheng_pojun
        ack = copy.deepcopy(job.ack)
        with patch.object(service.tx, 'prepare_source', side_effect=OSError('temporary WUJIN source prepare failure')):
            for _ in range(2):
                with self.assertRaisesRegex(OSError, 'WUJIN source prepare failure'):
                    x.a.call(service.tx.poll)
                self.assertEqual(job.status, 'acknowledged')
                self.assertEqual(job.ack, ack)
                self.assertIs(service.changsheng_pojun, wave)
                self.assertEqual(x.a.state(), source_before)
                self.assertEqual(x.b.state(), target)
        for packet in x.a.call(service.tx.poll):
            x.a.send(packet)
        self.assertEqual(job.status, 'settled')
        self.assertIsNone(service.changsheng_pojun)
        self.assertEqual(x.b.state(), target)
        generation = job.request.payload['source']['facts']['generation']
        meta = x.a.e.state['career_semantics']['12']['statuses'][f'cast:{BASIC}:1987:{generation}']
        self.assertNotIn('core_pojun_bonus', meta)
        history = dict(service.tx.history)
        with patch.object(service.tx, 'prepare_source', wraps=service.tx.prepare_source) as prepare:
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual(prepare.call_count, 0)
        self.assertEqual(service.tx.history, history)
        self.assertEqual(x.b.state()['hp'], target['hp'])


if __name__ == '__main__':
    unittest.main()
