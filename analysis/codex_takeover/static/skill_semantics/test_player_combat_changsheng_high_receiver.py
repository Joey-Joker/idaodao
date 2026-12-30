"""织绮云受方控制：已付款四波及独立LOCAL击飞、压制。"""
import copy
import unittest
from dataclasses import replace
from unittest.mock import patch

from static.skill_semantics import test_player_combat_changsheng_high as high_fixture
from static.skill_semantics import test_player_combat_changsheng_right as right_fixture
from native_player_combat_changsheng_high import ROOT


class ChangshengHighReceiverTests(unittest.TestCase):
    setup_combat = high_fixture.ChangshengHighPlayerTests.setup_combat
    cast_high = high_fixture.ChangshengHighPlayerTests.cast_high
    enable_fengling = right_fixture.ChangshengRightPlayerTests.enable_fengling
    declare_second_enemy = high_fixture.ChangshengHighPlayerTests.declare_second_enemy

    def receive_high(self, x, flow):
        import native_player_combat_control as control
        prepare = control.prepare
        received = []

        def record(*args, **kwargs):
            result = prepare(*args, **kwargs)
            facts = args[8]
            if args[2].root == ROOT and facts['changsheng_high_stage'] == 'apply':
                received.append((copy.deepcopy(facts), copy.deepcopy(args[6]),
                                 None if result is None else result.slots))
            return result

        with patch.object(control, 'prepare', side_effect=record):
            raw, jobs = self.cast_high(x, flow)
        applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual(len(applies), 4, x.a.events[-20:])
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        self.assertEqual([facts['ordinal'] for facts, _, _ in received], [1, 2, 3, 4])
        return raw, jobs, received

    def test_normal_wuqu_installs_suppression_on_each_actual_hit(self):
        x = self.setup_combat(group=11314300)
        x.duel()
        _, _, received = self.receive_high(x, 1961)
        self.assertEqual([slots for _, _, slots in received], [('suppression',)] * 4)

    def test_fengling_unbroken_wuqu_only_installs_final_knockup(self):
        x = self.setup_combat(group=11314300)
        x.duel()
        self.enable_fengling(x)

        def fortify():
            x.b.effect.powers[3] = (100000, 100000)
            x.b.c.fashion_youyu.publish_current()

        x.b.call(fortify)
        _, _, received = self.receive_high(x, 1962)
        self.assertTrue(all(plan['new_dingli'][0] > 0 for _, plan, _ in received))
        self.assertEqual([slots for _, _, slots in received], [(), (), (), ('knockup',)])

    def test_fengling_broken_final_keeps_independent_knockup_and_suppression(self):
        x = self.setup_combat(group=11314300)
        x.duel()
        self.enable_fengling(x)

        def vulnerable():
            x.b.effect.powers[3] = (1, 100000)
            x.b.c.fashion_youyu.publish_current()

        x.b.call(vulnerable)
        _, _, received = self.receive_high(x, 1963)
        self.assertEqual(received[-1][2], ('knockup', 'suppression'))
        status = x.b.state()['entry']['status']
        self.assertEqual(set(status['player_control_layers']), {'knockup', 'suppression'})
        self.assertEqual(status['career_controls'][str(x.b.e.actor)]['control'], 'suppression')

    def test_receiver_control_immunity_resists_every_high_effect(self):
        x = self.setup_combat(group=11314300)
        x.duel()
        self.enable_fengling(x)

        def immune():
            e = x.b.e
            scope = x.b.c.fashion_youyu.tx.context()['scope']
            state = e.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['test:high-immune'] = dict(
                kind='superarmor', target=e.actor, scope=scope, until=e.clock()+30,
                modifiers={'immune_control': True})
            e.scope, e.state = scope, state

        x.b.call(immune)
        _, _, received = self.receive_high(x, 1964)
        self.assertEqual([slots for _, _, slots in received], [()] * 4)

    def test_final_wave_waits_for_every_receiver_ack_before_ending_immunity(self):
        import native_player_combat_changsheng_high as high
        from native_career_sequence_immunity import active

        x = self.setup_combat()
        second = self.declare_second_enemy(x)
        self.enable_fengling(x)
        settle, end = high.settle, high.end_sequence
        confirmations, endings = [], []

        def record_settle(service, request, ack):
            draft = settle(service, request, ack)
            facts = request.payload['source']['facts']
            if facts['ordinal'] != 4 or facts['changsheng_high_stage'] != 'apply':
                return draft
            install = draft.install

            def install_final():
                install()
                entry = service.entry
                channel = entry.state['career_semantics']['12']['statuses'].get('high_channel')
                cast_key = f'{ROOT}:{facts["flow"]}:{facts["generation"]}'
                leases = [row for row in entry.state['status']['career_effect_leases'].values()
                          if row.get('cast_key') == cast_key]
                phase_until = service.changsheng_high.phase['expires']
                confirmations.append((request.target.actor, len(service.changsheng_high.targets),
                                      bool(channel), bool(leases),
                                      bool(leases) and all(active(entry, row, entry.clock()) for row in leases),
                                      bool(leases) and all(not active(entry, row, phase_until) for row in leases),
                                      entry.clock()-request.created,
                                      phase_until-entry.clock()))

            return replace(draft, install=install_final)

        def record_end(entry, cast, phase):
            endings.append((len(confirmations), phase['ordinal']))
            return end(entry, cast, phase)

        with patch.object(high, 'settle', side_effect=record_settle), \
                patch.object(high, 'end_sequence', side_effect=record_end):
            _, jobs = self.cast_high(x, 1965, extra=(second,))

        self.assertEqual(len(jobs), 16)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        self.assertEqual([row[:6] for row in confirmations],
                         [(x.b.e.actor, 1, True, True, True, True),
                          (second.e.actor, 0, True, True, True, True)], confirmations)
        self.assertEqual(endings, [(2, 4)])
        self.assertNotIn('high_channel', x.a.state()['entry']['career_semantics']['12']['statuses'])


if __name__ == '__main__':
    unittest.main()
