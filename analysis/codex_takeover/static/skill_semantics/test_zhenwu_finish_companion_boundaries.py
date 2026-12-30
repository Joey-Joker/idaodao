"""离渊阵末与其他控制重叠时，按实际有效来源保留截止和浮空回包。"""
import copy
import unittest

import native_career_effects as effects
from native_career_target_registry import bind
from native_entry_runtime import _snapshot
from native_entry_world import snapshot
from static.skill_semantics import test_zhenwu_liyuan_finish_deadline as fixture


class FinishCompanionBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.LiyuanFinishDeadlineTests.setUpClass()
        cls.profiles = fixture.LiyuanFinishDeadlineTests.profiles

    ready = fixture.LiyuanFinishDeadlineTests.ready
    cast = fixture.LiyuanFinishDeadlineTests.cast
    prepare = fixture.LiyuanFinishDeadlineTests.prepare

    def finish(self, private, delay, *, existing=False, multiple=False):
        owner, entry, actor, area, tag, lease = self.prepare(private)
        owner.clock.now = area['until']+.75
        now = entry.clock()
        context = (_snapshot if private else snapshot)(owner,
            dict(spell=18108001, flow=6751, target=0, observe_only=True))
        context.update(root=18108001, now=now, flow=6751, target=actor)
        if existing:
            prior = effects.prepare(entry, [dict(kind='control', source_root=18105001,
                feature='daosheng.driver', control='knockup', target=actor, seconds=3)],
                entry.fresh_state(context['scope']), context, registry=bind(owner, entry, context))
            effects.validate(prior)
            owner.store._commit(copy.deepcopy(owner.store.state))
            effects.install(prior)
            owner.boss['next_attack'] = now+8
        actions = [dict(kind='control', source_root=18106001, target=actor,
            feature='liyuan.finish', control='knockup', seconds=2, delivery_until=area['until']+1),
            dict(kind='control', source_root=18108001, target=actor,
            feature='chongying.heguang_last', control='knockup', seconds=1.2)]
        if multiple:
            from native_player_combat_weiming import NATIVE, WEIMING, LEAVES
            context.update(root=WEIMING, phase=LEAVES[WEIMING][-1], ordinal=5, last_phase=True)
            context[NATIVE] = False
            actions.append(dict(kind='control', source_root=18103001, target=actor,
                feature='weiming.final_body', control='knockup', seconds=1.1))
        proposal = effects.prepare(entry, actions, entry.fresh_state(context['scope']), context,
                                   registry=bind(owner, entry, context))
        effects.validate(proposal)
        owner.store._commit(copy.deepcopy(owner.store.state))
        owner.clock.now += delay
        packets = effects.install(proposal)
        return owner, entry, actor, tag, lease, now, packets

    def test_exact_expiry_keeps_only_independent_control_deadline(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, tag, lease, now, packets = self.finish(private, .25)
                self.assertAlmostEqual(entry.state['status']['career_controls'][str(actor)]['until'], now+1.2)
                self.assertAlmostEqual(entry.state['buffs'][str(actor)]['1004']['until'], now+1.2)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                            and int.from_bytes(p[24:28], 'big') == 1004]
                self.assertEqual(len(launches), 1)
                self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), 950)
                self.doCleanups()

    def test_valid_finish_preserves_its_longer_deadline(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, tag, lease, now, packets = self.finish(private, .1)
                self.assertAlmostEqual(entry.state['status']['career_controls'][str(actor)]['until'], now+2)
                self.assertAlmostEqual(entry.state['buffs'][str(actor)]['1004']['until'], now+2)
                self.assertAlmostEqual(entry.state['status']['career_effect_leases'][tag]['until'], owner.clock()+6)
                launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                            and int.from_bytes(p[24:28], 'big') == 1004]
                self.assertEqual(len(launches), 1)
                self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), 1900)
                self.doCleanups()

    def test_expired_companion_does_not_publish_another_knockup(self):
        owner, entry, actor, tag, lease, now, packets = self.finish(True, 1.3)
        self.assertAlmostEqual(entry.state['status']['career_controls'][str(actor)]['until'], now+1.2)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x161
                             and int.from_bytes(p[24:28], 'big') == 1004 for p in packets))
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)

    def test_older_longer_control_and_attack_delay_survive_expired_finish(self):
        owner, entry, actor, tag, lease, now, packets = self.finish(True, .5, existing=True)
        self.assertAlmostEqual(entry.state['status']['career_controls'][str(actor)]['until'], now+3)
        self.assertAlmostEqual(entry.state['buffs'][str(actor)]['1004']['until'], now+3)
        self.assertAlmostEqual(owner.boss['career_control_until'], now+3)
        self.assertAlmostEqual(owner.boss['next_attack'], now+8)
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)

    def test_multiple_companions_keep_longest_independent_deadline(self):
        owner, entry, actor, tag, lease, now, packets = self.finish(True, .5, multiple=True)
        control = entry.state['status']['career_controls'][str(actor)]
        self.assertEqual(control['source'], 18103001)
        self.assertAlmostEqual(control['until'], now+1.2)
        self.assertAlmostEqual(entry.state['buffs'][str(actor)]['1004']['until'], now+1.2)
        self.assertAlmostEqual(owner.boss['career_control_until'], now+1.2)
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
        launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                    and int.from_bytes(p[24:28], 'big') == 1004]
        self.assertEqual(len(launches), 1)
        self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), 700)

    def test_public_return_discards_old_airborne_instance_and_trims_lifetime(self):
        from native_buff_protocol import build_buff_add
        owner, entry, actor, tag, lease, now, packets = self.finish(False, .5)
        floating = entry.state['buffs'][str(actor)]['1004']
        stale = build_buff_add(actor, 1004, entry.actor, floating['serial']-1, 2000)
        owner.clock.now += .1
        output = owner.accepted([*packets, stale])
        launches = [p for p in output if int.from_bytes(p[4:8], 'big') == 0x161
                    and int.from_bytes(p[24:28], 'big') == 1004]
        self.assertEqual(len(launches), 1)
        self.assertEqual(int.from_bytes(launches[0][36:40], 'big'), floating['serial'])
        self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), 600)
        owner.clock.now = floating['until']
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x161
                             and int.from_bytes(p[24:28], 'big') == 1004
                             for p in owner.accepted(launches)))


if __name__ == '__main__':
    unittest.main()
