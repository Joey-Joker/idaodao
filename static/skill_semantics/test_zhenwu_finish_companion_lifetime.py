"""取消迟到离渊阵末后，独立短控制不可继承其较长截止。"""
import copy
import unittest
from unittest.mock import patch

import native_career_effects as effects
from native_career_target_registry import bind
from native_entry_runtime import _snapshot
from static.skill_semantics import test_zhenwu_liyuan_finish_deadline as fixture


class FinishCompanionLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.LiyuanFinishDeadlineTests.setUpClass()
        cls.profiles = fixture.LiyuanFinishDeadlineTests.profiles

    ready = fixture.LiyuanFinishDeadlineTests.ready
    cast = fixture.LiyuanFinishDeadlineTests.cast
    prepare = fixture.LiyuanFinishDeadlineTests.prepare

    def test_expired_finish_does_not_extend_later_heguang_knockup(self):
        from native_player_combat_heguang import LAST_HITUP_MS
        owner, entry, actor, area, tag, lease = self.prepare(True)
        owner.clock.now = area['until'] + .75
        now = entry.clock()
        context = _snapshot(owner, dict(spell=18108001, flow=6747, target=0, observe_only=True))
        context.update(root=18108001, now=now, flow=6747)
        actions = [dict(kind='control', source_root=18106001, target=actor,
                        feature='liyuan.finish', control='knockup', seconds=2, delivery_until=area['until']+1),
                   dict(kind='control', source_root=18108001, target=actor,
                        feature='chongying.heguang_last', control='knockup', seconds=LAST_HITUP_MS[0]/1000)]
        proposal = effects.prepare(entry, actions, entry.fresh_state(context['scope']), context,
                                   registry=bind(owner, entry, context))
        effects.validate(proposal)
        owner.store._commit(copy.deepcopy(owner.store.state))
        owner.clock.now += .5
        packets = effects.install(proposal)
        expected = now + LAST_HITUP_MS[0]/1000
        control = entry.state['status']['career_controls'][str(actor)]
        self.assertEqual(control['source'], 18108001)
        self.assertAlmostEqual(control['until'], expected, msg='独立和光击飞继承了过期离渊的2秒截止')
        self.assertAlmostEqual(owner.boss['career_control_until'], expected)
        self.assertAlmostEqual(owner.boss['next_attack'], expected)
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
        floating = entry.state['buffs'][str(actor)]['1004']
        self.assertEqual(floating['career_effect_source'], 18108001)
        self.assertAlmostEqual(floating['until'], expected)
        launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                    and int.from_bytes(p[24:28], 'big') == 1004]
        self.assertEqual(len(launches), 1)
        self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), LAST_HITUP_MS[0]-500)


class ActualLiyuanHeguangLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics import test_career_driver_parent as driver
        driver.DriverParentTests.setUpClass()
        cls.profile = driver.DriverParentTests.profile

    def actual_finish(self, same_store):
        from static.skill_semantics import test_career_driver_parent as driver
        from static.skill_semantics import test_zhenwu_attack_contract as attacks
        from native_player_combat_heguang import LAST_HITUP_MS
        f, owner, entry = driver.DriverParentTests.ready(self)
        actor = owner.boss['actor']
        f.route(18106001, 6748)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        area = copy.deepcopy(entry.state['career_semantics']['0']['statuses']['liyuan_area'])
        attacks.ZhenwuAttackContractTests.settle(self, f, owner, entry)
        f.clock.now = area['until'] - (2.5 if same_store else 2)
        f.effect.powers[10] = (3, 3)
        driver.arm_chongying(f, 6749)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        attacks.ZhenwuAttackContractTests.settle(self, f, owner, entry)
        f.route(18108001, 6750)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertEqual(entry.last_result['stages'], 3)
        for _ in range(2):
            f.clock.advance(max(.001, entry.pending['next_at']-f.clock()+.00001))
            owner.accepted(f.skills.poll_replies())
        self.assertIsNotNone(entry.pending)
        self.assertLess(f.clock(), area['until'])
        if same_store:
            f.clock.advance(max(.001, entry.pending['next_at']-f.clock()+.00001))
            raw = f.skills.poll_replies()
            self.assertLess(f.clock(), area['until'])
        tag = str(actor)+':zhenwu.longzhu.external_defense'
        lease = copy.deepcopy(entry.state['status']['career_effect_leases'][tag])
        f.clock.now = area['until'] + (.5 if same_store else .75)
        now = f.clock()
        hp = owner.boss['hp'][0]
        commit = f.store._commit
        saved = []

        def slow_commit(draft):
            if draft.travel['instance']['hp'][str(actor)][0] < hp:
                saved.append(True)
                f.clock.advance(.75 if same_store else .5)
            return commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow_commit):
            if not same_store:
                raw = f.skills.poll_replies()
            packets = owner.accepted(raw)
        self.assertEqual(saved, [True], f.events[-8:])
        self.assertLess(owner.boss['hp'][0], hp)
        self.assertEqual(entry.pending['index'], 3)
        control = entry.state['status']['career_controls'][str(actor)]
        self.assertEqual(control['source'], 18108001)
        self.assertAlmostEqual(control['until'], now+(LAST_HITUP_MS[0]/1000 if same_store else 2))
        self.assertAlmostEqual(entry.state['buffs'][str(actor)]['1004']['until'], control['until'])
        if same_store:
            self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
        else:
            self.assertAlmostEqual(entry.state['status']['career_effect_leases'][tag]['until'], now+6)
        launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                    and int.from_bytes(p[24:28], 'big') == 1004]
        self.assertEqual(len(launches), 1)
        self.assertEqual(int.from_bytes(launches[-1][41:45], 'big'), LAST_HITUP_MS[0]-750 if same_store else 1500)
        before = copy.deepcopy((entry.state, owner.boss, f.effect.powers))
        owner.accepted(raw)
        self.assertEqual((entry.state, owner.boss, f.effect.powers), before)

    def test_actual_liyuan_then_empowered_heguang_last_hit_after_slow_save(self):
        self.actual_finish(True)

    def test_actual_committed_finish_survives_later_slow_heguang_save(self):
        self.actual_finish(False)


if __name__ == '__main__':
    unittest.main()
