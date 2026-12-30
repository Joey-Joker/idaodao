"""守中与冲盈的纯提案边界；由主线程串行运行，无完整角色或会话夹具。

依据：description_lua_audit.json 的 18109501/18109001；
knack_tail_material.json 的 18109501/18109601/18109701。
冲盈衰减用例表达长描述的“下一次强化后移除”，并验证消费后不补扣挂起期间的阳。
"""
import copy
import unittest

import native_zhenwu_mechanics as zw


class ZhenwuSupportDescriptionBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.profile = dict(id=0, level=130,
            skills=[18101001, 18103001, 18105001, 18108001, 18109001, 18109501, 18110001],
            _description_semantics_enabled=True, _knack_deco_groups=[], deco_ids=[])
        self.state = dict(career_semantics={})
        self.powers = {0: (1000, 1000), 1: (100, 100), 3: (0, 100),
                       9: (0, 100), 10: (0, 3)}
        self.flow = 0

    def evaluate(self, event, root=None, *, now=10., **facts):
        self.flow += 1
        context = dict(scope=(101, 10001, 'support-boundaries', 0), now=now,
            root=root, flow=self.flow, generation=1, ordinal=1,
            event_id=str(self.flow), powers=copy.deepcopy(self.powers),
            accepted=True, target=202, position=[0, 0, 0, 0], in_combat=True)
        context.update(facts)
        plan = zw.evaluate(event, self.profile, self.state, context)
        plan.validate(self.profile, self.state, context)
        self.state = plan.install(self.state)
        self.powers.update(plan.power_changes())
        return plan

    def test_early_ready_does_not_repeat_opening_or_reverse_new_injury(self):
        self.profile.update(_knack_deco_groups=[18109601], deco_ids=[18109601])
        self.evaluate('cast', 18109501)
        original = copy.deepcopy(self.state['career_semantics']['0']['statuses']['shouzhong_array'])
        plan = self.evaluate('cast', 18109501, now=11.,
            internal_injury_present=True, internal_injury_attack_delta=20,
            internal_injury_lease_keys=['new-injury'])
        array = self.state['career_semantics']['0']['statuses']['shouzhong_array']
        self.assertEqual((array['ready_at'], array['until']), (11., 31.))
        for field in ('cast_key', 'position', 'shadow_actor'):
            self.assertEqual(array[field], original[field])
        self.assertEqual(plan.power_changes(), {})
        self.assertEqual({a['kind'] for a in plan.actions}, {'zhenwu_array_ready', 'allow_recast'})
        self.assertNotIn('reversed_injury', self.state['career_semantics']['0']['statuses'])

    def test_ready_outside_stops_dingli_and_does_not_extend_wait(self):
        self.profile.update(_knack_deco_groups=[18109501], deco_ids=[18109501])
        self.evaluate('cast', 18109501)
        charging = self.evaluate('tick', now=19., position=[800, 0, 300, 0])
        self.assertEqual(charging.power_changes()[3], (13, 100))
        ready = self.evaluate('tick', now=20., position=[800, 0, 300, 0])
        self.assertEqual(ready.power_changes(), {})
        self.assertTrue(any(a.get('feature') == 'shouzhong.ready' for a in ready.actions))
        later = self.evaluate('tick', now=21., position=[800, 0, 300, 0])
        self.assertEqual(later.power_changes(), {})
        array = self.state['career_semantics']['0']['statuses']['shouzhong_array']
        self.assertEqual((array['ready_at'], array['until']), (20., 40.))

    def test_unknown_position_preserves_ready_array_until_owner_can_claim(self):
        self.evaluate('cast', 18109501)
        unknown = self.evaluate('tick', now=20., position=None)
        self.assertEqual(unknown.power_changes(), {})
        self.assertIn('shouzhong_array', self.state['career_semantics']['0']['statuses'])
        self.assertTrue(any(a.get('feature') == 'shouzhong.geometry' for a in unknown.actions))
        claim = self.evaluate('tick', now=20.1, position=[400, 0, 0, 0])
        self.assertEqual(claim.power_changes(), {9: (100, 100), 10: (3, 3)})
        self.assertNotIn('shouzhong_array', self.state['career_semantics']['0']['statuses'])

    def test_claim_is_consumed_even_when_yin_and_yang_are_already_full(self):
        self.powers.update({9: (100, 100), 10: (3, 3)})
        self.evaluate('cast', 18109501)
        claim = self.evaluate('tick', now=20.)
        self.assertEqual(claim.power_changes(), {})
        self.assertTrue(any(a.get('feature') == 'shouzhong.claim' for a in claim.actions))
        self.assertNotIn('shouzhong_array', self.state['career_semantics']['0']['statuses'])
        self.powers.update({9: (0, 100), 10: (0, 3)})
        later = self.evaluate('tick', now=20.1)
        self.assertNotIn(9, later.power_changes())
        self.assertNotIn(10, later.power_changes())

    def assert_armed_chongying_survives_decay_until_next_skill(self, root):
        self.powers[10] = (3, 3)
        self.evaluate('tick')
        decay = self.state['career_semantics']['0']['statuses']['yang_decay']
        self.evaluate('cast', 18109001, now=10.1)
        paused = self.evaluate('tick', now=decay['next_tick'])
        self.assertNotIn(10, paused.power_changes())
        self.assertEqual(self.powers[10], (3, 3))
        self.assertIn('chongying_armed', self.state['career_semantics']['0']['statuses'])
        self.assertNotIn('yang_decay', self.state['career_semantics']['0']['statuses'])
        resume_at = decay['next_tick'] + 120
        paused_again = self.evaluate('tick', now=resume_at)
        self.assertNotIn(10, paused_again.power_changes())
        self.assertNotIn('yang_decay', self.state['career_semantics']['0']['statuses'])
        # 长描述只在发动冲盈时要求三阳；LOCAL 衰减不能让已挂起强化的下一次技能报错。
        plan = self.evaluate('cast', root, now=resume_at + .1)
        self.assertEqual(plan.power_changes()[10], (0, 3))
        self.assertNotIn('chongying_armed', self.state['career_semantics']['0']['statuses'])
        self.assertTrue(any(a.get('feature') == 'chongying.consume' for a in plan.actions))
        # 用资源夹具表示消费强化后获得一层阳，核验旧期限不会立即补扣。
        self.powers[10] = (1, 3)
        restarted = self.evaluate('tick', now=resume_at + 1)
        self.assertNotIn(10, restarted.power_changes())
        next_tick = self.state['career_semantics']['0']['statuses']['yang_decay']['next_tick']
        self.assertEqual(next_tick, resume_at + 61)
        before_due = self.evaluate('tick', now=next_tick - .001)
        self.assertNotIn(10, before_due.power_changes())
        due = self.evaluate('tick', now=next_tick)
        self.assertEqual(due.power_changes()[10], (0, 3))

    def test_armed_chongying_daosheng_remains_castable_after_local_yang_decay(self):
        self.assert_armed_chongying_survives_decay_until_next_skill(18105001)

    def test_armed_chongying_weiming_remains_castable_after_local_yang_decay(self):
        self.assert_armed_chongying_survives_decay_until_next_skill(18103001)

    def test_armed_chongying_heguang_remains_castable_after_local_yang_decay(self):
        self.assert_armed_chongying_survives_decay_until_next_skill(18108001)

    def test_armed_chongying_does_not_start_a_new_yang_decay_timer(self):
        self.powers[10] = (3, 3)
        self.evaluate('cast', 18109001)
        plan = self.evaluate('tick', now=11.)
        self.assertNotIn(10, plan.power_changes())
        self.assertEqual(self.powers[10], (3, 3))
        self.assertNotIn('yang_decay', self.state['career_semantics']['0']['statuses'])

    def test_unarmed_yang_decay_keeps_sixty_seconds_in_and_out_of_combat(self):
        self.powers[10] = (2, 3)
        self.evaluate('tick', in_combat=True)
        self.assertEqual(self.state['career_semantics']['0']['statuses']['yang_decay']['next_tick'], 70.)
        due = self.evaluate('tick', now=70., in_combat=True)
        self.assertEqual(due.power_changes()[10], (1, 3))
        changed = self.evaluate('tick', now=71., in_combat=False)
        self.assertNotIn(10, changed.power_changes())
        self.assertEqual(self.state['career_semantics']['0']['statuses']['yang_decay']['next_tick'], 131.)
        due = self.evaluate('tick', now=131., in_combat=False)
        self.assertEqual(due.power_changes()[10], (0, 3))

    def test_unarmed_pojun_keeps_six_hundred_seconds_only_out_of_combat(self):
        self.profile.update(_knack_deco_groups=[18108300], deco_ids=[18108300])
        self.powers[10] = (2, 3)
        self.evaluate('tick', in_combat=False)
        self.assertEqual(self.state['career_semantics']['0']['statuses']['yang_decay']['next_tick'], 610.)
        before_due = self.evaluate('tick', now=609.999, in_combat=False)
        self.assertNotIn(10, before_due.power_changes())
        due = self.evaluate('tick', now=610., in_combat=False)
        self.assertEqual(due.power_changes()[10], (1, 3))
        changed = self.evaluate('tick', now=611., in_combat=True)
        self.assertNotIn(10, changed.power_changes())
        self.assertEqual(self.state['career_semantics']['0']['statuses']['yang_decay']['next_tick'], 671.)
        due = self.evaluate('tick', now=671., in_combat=True)
        self.assertEqual(due.power_changes()[10], (0, 3))


if __name__ == '__main__':
    unittest.main()
