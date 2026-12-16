"""真人正伤害ACK的公共战斗租约与长生凤仪时钟。"""
import unittest
from unittest.mock import patch

import native_career_public_combat as combat
import native_career_tick_owner as ticks
from native_player_combat_changsheng_high import KEY, ROOT
from static.skill_semantics import test_player_combat_changsheng_high as high_fixture


class PlayerPublicCombatTests(unittest.TestCase):
    setup_combat = high_fixture.ChangshengHighPlayerTests.setup_combat
    cast_high = high_fixture.ChangshengHighPlayerTests.cast_high

    def test_wanxiang_receiver_can_switch_stance_only_after_leaving_combat(self):
        from native_wanxiang_mechanics import STANCE
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        from static.world_mobs.test_world_mob_runtime import request

        x = PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(careers=(0, 13))
        x.duel()
        hp = x.b.state()['hp'][0]
        x.cast()
        x.flush(5)
        hit = x.b.state()
        self.assertLess(hit['hp'][0], hp)
        until = hit['entry']['status'][combat.NS]['until']
        for flow, expected in ((8102, False), (8103, True)):
            if expected:
                x.advance(until - x.now + .1)
            x.b.dispatch(request(STANCE, flow, 0, actor=x.b.e.actor, direction=0.))
            x.flush(3)
            result = x.b.call(lambda: dict(x.b.e.last_result))
            self.assertEqual((result['flow'], result['accepted']), (flow, expected))
            if not expected:
                self.assertIn('out-of-battle', result['reason'])

    def test_both_actors_receive_one_enter_and_exit_even_with_echoed_combat_sample(self):
        import struct
        from battle_state_protocol import build_battle_state_sync
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        x=PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.duel()
        def stance(owner,value):
            return owner.request(0xbf5,struct.pack('>IQi',1,owner.e.actor,value))
        self.assertIn(build_battle_state_sync(x.b.e.actor,1),stance(x.b,1))
        x.cast()
        x.flush(5)
        for owner in (x.a,x.b):
            self.assertEqual(x.sent[owner.e.actor].count(build_battle_state_sync(owner.e.actor,2)),1)
        self.assertIn(build_battle_state_sync(x.a.e.actor,2),stance(x.a,0))
        until=x.b.state()['entry']['status'][combat.NS]['until']
        x.now=until+.01
        for owner in (x.a,x.b):
            owner.call(lambda:owner.sample(battle_state=2))
        x.flush(3)
        for owner,rest in ((x.a,0),(x.b,1)):
            self.assertEqual(x.sent[owner.e.actor].count(build_battle_state_sync(owner.e.actor,rest)),1)
            self.assertIs(owner.call(lambda:owner.e._career_tick_cursor['in_combat']),False)

    def test_receiver_heguang_pojun_yang_switches_to_combat_then_back_to_peace(self):
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack

        x = PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        select_knack(x, 44904, 18108300, owner=x.b)
        x.duel()
        x.b.call(lambda: x.b.effect.powers.update({10: (2, 3)}))
        x.advance(1.05)
        before = x.b.state()
        def decay(state):
            return state['entry']['career_semantics']['0']['statuses']['yang_decay']
        self.assertIs(decay(before)['in_combat'], False)
        x.cast()
        x.flush(5)
        active = x.b.state()
        self.assertLess(active['hp'][0], before['hp'][0])
        self.assertIs(decay(active)['in_combat'], True)
        self.assertAlmostEqual(decay(active)['next_tick'] - x.now, 60)
        lease = active['entry']['status'][combat.NS]
        x.advance(lease['until'] - x.now + 1.05)
        peaceful = x.b.state()
        self.assertIs(decay(peaceful)['in_combat'], False)
        self.assertAlmostEqual(decay(peaceful)['next_tick'] - x.now, 600, delta=1.05)

    def test_positive_player_ack_keeps_fengyi_in_combat_until_lease_expires(self):
        x = self.setup_combat(group=11314100)
        x.duel()
        _, jobs = self.cast_high(x, 1971)
        applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual(len(applies), 4)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted
                            and job.ack.value['plan']['damage'] > 0 for job in applies))
        before = x.a.state()
        lease = before['entry']['status'][combat.NS]
        receiver = x.b.state()['entry']['status'][combat.NS]
        self.assertEqual(receiver['until'], lease['until'])
        self.assertGreaterEqual(lease['until'],
                                max(job.ack.value['plan']['quoted_at'] for job in applies) + combat.SECONDS)
        observed = []
        original_facts = ticks._facts

        def record_facts(owner, entry, context):
            facts, registry = original_facts(owner, entry, context)
            if entry is x.a.e:
                observed.append((facts['now'], facts['in_combat'],
                                 facts['native_status']['battle']))
            return facts, registry

        with patch.object(ticks, '_facts', side_effect=record_facts):
            x.advance(1.05)
            active = x.a.state()
            self.assertGreaterEqual(active['powers'][9][0], before['powers'][9][0] + 1)
            self.assertTrue(observed)
            self.assertTrue(all(value is True for _, value, _ in observed))
            self.assertTrue(all(native['known'] is True and native['value'] is False
                                for _, _, native in observed))
            self.assertIs(active['entry']['career_semantics']['12']['counters']['fengyi_clock']['combat'], True)

            observed.clear()
            x.now = lease['until'] + .05
            for owner in (x.a, x.b):
                owner.call(owner.sample)
            x.flush(2)
            expired = x.a.state()
            self.assertTrue(observed)
            self.assertTrue(all(value is False for _, value, _ in observed))
            self.assertIs(expired['entry']['career_semantics']['12']['counters']['fengyi_clock']['combat'], False)
            self.assertEqual(expired['entry']['status'][combat.NS], lease)

            observed.clear()
            x.advance(1.05)
            peaceful = x.a.state()
            self.assertEqual(peaceful['powers'][9][0], max(0, expired['powers'][9][0] - 10))
            self.assertTrue(observed)
            self.assertTrue(all(value is False for _, value, _ in observed))

    def test_contact_and_failed_receiver_store_do_not_start_combat_lease(self):
        from static.world_mobs.test_world_mob_runtime import request

        x = self.setup_combat(group=11314100)
        x.duel()
        before_target = x.b.state()
        x.a.dispatch(request(ROOT, 1972, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        failed = False
        with patch.object(combat, 'impact', wraps=combat.impact) as impacts:
            with patch.object(x.b.store, '_commit',
                              side_effect=OSError('temporary public-combat receiver write failure')) as writer:
                for _ in range(40):
                    x.advance(.2)
                    if writer.call_count:
                        failed = True
                        break
            self.assertTrue(failed, x.a.events[-20:])
            service = x.a.call(lambda: x.a.c.player_combat)
            jobs = [service.manager.transfers.jobs[token]
                    for key, (_, token) in service.tx.history.items()
                    if key.startswith(f'{KEY}1972:')]
            probes = [job for job in jobs if job.request.payload.get('pojun_probe') is True]
            applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
            self.assertEqual(len(probes), 1)
            self.assertTrue(probes[0].status == 'settled' and probes[0].ack.accepted
                            and probes[0].ack.value['hit'])
            self.assertEqual(len(applies), 1)
            failed_job = applies[0]
            self.assertEqual(failed_job.status, 'pending')
            self.assertFalse(failed_job.target_committed)
            self.assertIsNone(failed_job.ack)
            self.assertEqual(impacts.call_count, 0)
            source_state = x.a.state()
            self.assertEqual(source_state['powers'][9][0], 0)
            self.assertEqual(source_state['entry']['status'].get(combat.NS, {}).get('until', 0), 0)
            failed_target = x.b.state()
            self.assertEqual((failed_target['file'], failed_target['hp'], failed_target['entry']),
                             (before_target['file'], before_target['hp'], before_target['entry']))

            for _ in range(12):
                x.advance(.2)
                if failed_job.status == 'settled':
                    break
            self.assertEqual(failed_job.status, 'settled')
            self.assertTrue(failed_job.ack.accepted)
            self.assertGreater(failed_job.ack.value['plan']['damage'], 0)
            self.assertGreater(impacts.call_count, 0)
            lease = x.a.state()['entry']['status'][combat.NS]
            self.assertGreaterEqual(lease['until'], failed_job.ack.value['plan']['quoted_at'] + combat.SECONDS)
            self.assertEqual(x.b.state()['entry']['status'][combat.NS]['until'], lease['until'])
            self.assertLess(x.b.state()['hp'][0], before_target['hp'][0])


if __name__ == '__main__':
    unittest.main()
