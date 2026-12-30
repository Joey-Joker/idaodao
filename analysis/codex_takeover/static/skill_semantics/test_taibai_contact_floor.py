"""太白真实命中在NPC气血下限处仍结算长说明的命中效果。"""
import copy
from dataclasses import replace
import unittest
from unittest.mock import patch

import native_career_phase_bridge as bridge
import native_taibai_mechanics as tb
from native_skill_cooldowns import binding
from static.skill_semantics import test_taibai_current_description as description


class TaibaiContactFloorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.CurrentDescriptionTests.setUpClass()
        cls.profiles = description.CurrentDescriptionTests.profiles

    pump = description.CurrentDescriptionTests.pump
    cast = description.CurrentDescriptionTests.cast

    def ready(self, groups=(), *, miss=False):
        f, e = description.CurrentDescriptionTests.ready(self, groups)
        f.r.boss['row'] = dict(f.r.boss['row'], hp_floor=f.r.boss['hp'][0])
        original = f.r._npc
        if miss:
            def evading(*args, **kwargs):
                npc = original(*args, **kwargs)
                return replace(npc, stats=replace(npc.stats, evasion_rate=1000))
            self.enterContext(patch.object(f.r, '_npc', side_effect=evading))
        self.quotes = []
        quote = bridge.quote_player
        def capture(*args, **kwargs):
            result = quote(*args, **kwargs)
            self.quotes.append(result)
            return result
        self.enterContext(patch.object(bridge, 'quote_player', side_effect=capture))
        return f, e

    def contact(self, f, *, landed=True, store_failure=False):
        self.assertTrue(self.quotes, '必须经过原伤害报价')
        self.assertTrue(all(plan['damage'] == 0 for plan in self.quotes))
        self.assertTrue(all(any(hit['hit'] for hit in plan['hits']) == landed for plan in self.quotes))
        self.assertEqual(f.r.boss['hp'][0], f.r.boss['row']['hp_floor'])
        errors = [v for k, v in f.events if k == 'career_description_phase_exception']
        if store_failure:
            error, = errors
            self.assertEqual(error['error'], '云台气血下限末式保存失败')
            self.assertTrue(error['retry'] and error['store_unchanged'])
        else:
            self.assertFalse(errors)

    def test_yuntai_three_landed_inputs_at_floor_reduce_cd_and_grant_final_sword_once(self):
        f, e = self.ready()
        f.r.cooldowns[tb.HUIFENG] = 160
        for ordinal, reduction in enumerate((1, 2, 4), 1):
            self.cast(f, e, tb.YUNTAI, 6200 + ordinal)
            self.pump(f, .9)
            self.contact(f)
            self.assertEqual(f.r.cooldowns[tb.HUIFENG], 160 - reduction)
            self.assertEqual(f.effect.powers[9], (int(ordinal == 3), 5))
        before = copy.deepcopy((f.store.state, e.state, f.effect.powers, f.r.cooldowns))
        f.route(tb.YUNTAI, 6203)
        self.assertEqual((f.store.state, e.state, f.effect.powers, f.r.cooldowns), before)

    def test_canglong_landed_at_floor_grants_windows_speed_and_one_wuqu_reduction(self):
        f, e = self.ready((16103100,))
        self.cast(f, e, tb.CANGLONG, 6210)
        key = binding(tb.CANGLONG)['cd_id']
        deadline = f.r.cooldowns[key]
        self.pump(f, .5)
        self.contact(f)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertEqual(statuses['canglong_fenglei']['range_add_cm'], 500)
        self.assertEqual(statuses['canglong_yuluo']['damage_multiplier'], 1.5)
        speed, = [v for k, v in e.state['status']['career_effect_leases'].items() if k.endswith(':longzhu.speed')]
        self.assertEqual(speed['modifiers']['speed_multiplier'], 1.5)
        self.assertEqual(f.r.cooldowns[key], deadline - 2)
        before = copy.deepcopy((e.state, f.r.cooldowns, f.effect.powers))
        f.route(tb.CANGLONG, 6210)
        self.assertEqual((e.state, f.r.cooldowns, f.effect.powers), before)

    def test_tianfeng_landed_at_floor_keeps_first_suppression_and_last_launch(self):
        f, e = self.ready()
        for ordinal in range(1, 6):
            self.cast(f, e, tb.TIANFENG, 6220 + ordinal)
            self.pump(f, .1)
            self.contact(f)
            control = e.state['status']['career_controls'][str(f.r.boss['actor'])]
            self.assertEqual(control['control'], 'airborne' if ordinal == 5 else 'suppression')
            self.assertEqual(f.effect.powers[9], (int(ordinal == 5), 5))
            self.pump(f, .8)

    def test_fenglei_qisha_landed_at_floor_grants_armored_recast_and_jianshi(self):
        f, e = self.ready((16107200,))
        f.r.boss['superarmor'] = True
        self.cast(f, e, tb.FENGLEI, 6230)
        self.pump(f, 1.)
        self.contact(f)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertEqual(statuses['fenglei_recast']['remaining'], 1)
        self.assertEqual(statuses['jianshi']['layers'], 1)

    def test_yuluo_landed_at_floor_applies_hit_rate_debuff(self):
        f, e = self.ready()
        rate = f.r._npc().stats.hit_rate
        self.cast(f, e, tb.YULUO, 6240)
        self.pump(f, .9)
        self.contact(f)
        self.assertAlmostEqual(f.r._npc().stats.hit_rate, rate - .15)

    def test_actual_yuntai_miss_at_floor_grants_neither_cd_nor_sword(self):
        f, e = self.ready(miss=True)
        f.r.cooldowns[tb.HUIFENG] = 160
        for ordinal in range(1, 4):
            self.cast(f, e, tb.YUNTAI, 6250 + ordinal)
            self.pump(f, .9)
        self.contact(f, landed=False)
        self.assertEqual(f.r.cooldowns[tb.HUIFENG], 160)
        self.assertEqual(f.effect.powers[9], (0, 5))

    def test_yuntai_final_floor_store_failure_defers_reward_then_retries_once(self):
        f, e = self.ready()
        f.r.cooldowns[tb.HUIFENG] = 160
        for ordinal in (1, 2):
            self.cast(f, e, tb.YUNTAI, 6260 + ordinal)
            self.pump(f, .9)
        self.cast(f, e, tb.YUNTAI, 6263)
        for _ in range(20):
            raw = f.skills.poll_replies()
            if any((e.authorize(p) or {}).get('kind') == 'default' for p in raw):
                break
            f.r.accepted(raw)
            f.clock.advance(.05)
        else:
            self.fail('未收到云台第三式原伤害请求')
        before = copy.deepcopy((f.store.state, e.state, f.effect.powers, f.r.cooldowns, f.r.rng.getstate(), f.r.boss))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('云台气血下限末式保存失败')):
            self.assertEqual(f.r.accepted(raw), [])
        self.assertEqual((f.store.state, e.state, f.effect.powers, f.r.cooldowns, f.r.rng.getstate(), f.r.boss), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        f.clock.advance(.31)
        retry = f.skills.poll_replies()
        self.assertEqual(retry, raw)
        self.assertTrue(f.r.accepted(retry))
        self.contact(f, store_failure=True)
        self.assertEqual(f.r.cooldowns[tb.HUIFENG], 156)
        self.assertEqual(f.effect.powers[9], (1, 5))
        after = copy.deepcopy((f.store.state, e.state, f.effect.powers, f.r.cooldowns, f.r.rng.getstate(), f.r.boss))
        f.r.accepted(retry)
        self.assertEqual((f.store.state, e.state, f.effect.powers, f.r.cooldowns, f.r.rng.getstate(), f.r.boss), after)

    def test_floor_contact_keeps_superarmor_immunity_for_tianfeng(self):
        f, e = self.ready()
        f.r.boss['superarmor'] = True
        for ordinal in range(1, 6):
            self.cast(f, e, tb.TIANFENG, 6270 + ordinal)
            self.pump(f, .9)
        self.contact(f)
        self.assertNotIn(str(f.r.boss['actor']), e.state['status']['career_controls'])
        self.assertEqual(f.effect.powers[9], (1, 5))

    def test_floor_poxue_keeps_slow_and_empowered_seal(self):
        from native_career_target_conditions import values
        for empowered in (False, True):
            with self.subTest(empowered=empowered):
                f, e = self.ready()
                if empowered:
                    self.cast(f, e, tb.WUHEN, 6280)
                    self.pump(f, .4)
                self.cast(f, e, tb.POXUE, 6281)
                self.pump(f, .1)
                self.contact(f)
                if empowered:
                    self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'], 'seal_move_and_skills')
                    self.assertEqual(f.effect.powers[9], (5, 5))
                else:
                    effects = values(e, f.r.boss['actor'])
                    self.assertEqual(effects['movement_speed_percent'], -30)
                    self.assertTrue(effects['disable_qinggong'] and effects['disable_control_output'])
                self.doCleanups()

    def test_canglong_qisha_floor_contact_resets_fenglei_once(self):
        f, e = self.ready((16103200,))
        key = binding(tb.FENGLEI)['cd_id']
        f.r.cooldowns[key] = 160
        self.cast(f, e, tb.CANGLONG, 6290)
        self.pump(f, .5)
        self.contact(f)
        self.assertLessEqual(f.r.cooldowns[key], f.clock())
        deadline = f.r.cooldowns[key]
        f.route(tb.CANGLONG, 6290)
        self.assertEqual(f.r.cooldowns[key], deadline)

    def test_yuluo_floor_debuff_expires_at_original_four_seconds(self):
        f, e = self.ready()
        rate = f.r._npc().stats.hit_rate
        self.cast(f, e, tb.YULUO, 6291)
        self.pump(f, .1)
        self.contact(f)
        lease, = [v for k, v in e.state['status']['career_effect_leases'].items() if k.endswith(':longzhu.hit_rate')]
        self.assertAlmostEqual(f.r._npc().stats.hit_rate, rate - .15)
        f.clock.advance(lease['until'] - f.clock())
        self.assertEqual(f.r._npc().stats.hit_rate, rate)


if __name__ == '__main__':
    unittest.main(verbosity=2)
