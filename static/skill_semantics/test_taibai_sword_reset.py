"""太白剑意的属性结算和烟霞满天的首包调息、内息。"""
import contextlib
import copy
import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import native_career_damage_modifiers as math
import native_taibai_mechanics as tb
from native_skill_cooldowns import binding, build_skill_cooldown
from skill_support import build_cast_failure
from static.skill_semantics import test_career_damage_modifiers as damage
from static.skill_semantics import test_taibai_current_area as public
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics.test_career_neixi_production import sync1


class SwordAttributes(unittest.TestCase):
    def test_five_original_jianyi_steps_apply_to_both_external_bounds_and_crit_rate(self):
        data = json.loads(Path(__file__).with_name('taibai_sword_reset_source_20261212.json').read_bytes())
        steps = data['buff']['row']['functions']['PersistFunc']
        self.assertEqual((data['buff']['row']['dwBuffID'], len(steps)), (161130, 5))
        self.assertEqual(data['properties']['fields']['CritRate']['wire_index'], 39)
        u = damage.CareerDamageModifiersTests()
        u.setUp()
        base = replace(u.a.stats, internal_attack=(180, 240), external_attack=(100, 200), crit_rate=.25)
        for n, (condition, effects) in enumerate(steps, 1):
            self.assertEqual(condition, [['MatchRes', ['EventSource', 'Jianyi', '=', str(n), 'Number']]])
            self.assertEqual([(op, field, kind, float(scale)) for op, (field, kind, scale) in effects], [
                ('ModifyProperty', 'CritRate', 'Add', n/100),
                ('ModifyProperty', 'WaigongAtkMin', 'Mul', n/50),
                ('ModifyProperty', 'WaigongAtkMax', 'Mul', n/50)])
            modifier = u.bound(**tb.attack_passives({'skills': [tb.PASSIVE]}, {9: (n, 5)}))
            result = math.caster_stats(base, modifier)
            self.assertAlmostEqual(result.crit_rate, .25 + n/100)
            self.assertEqual(modifier.crit_add, 0)
            self.assertEqual(result.internal_attack, base.internal_attack)
            for old, new in zip(base.external_attack, result.external_attack):
                self.assertAlmostEqual(new, old * (1 + n/50))
        self.assertEqual(tb.attack_passives({'skills': []}, {9: (5, 5)}), {})
        self.assertEqual(math.caster_stats(base, u.bound(**tb.attack_passives(
            {'skills': [tb.PASSIVE]}, {9: (0, 5)}))), base)

    def test_sword_changes_rate_before_tenacity_and_cap_without_changing_final_crit_bonuses(self):
        u = damage.CareerDamageModifiersTests()
        u.setUp()
        passive = tb.attack_passives({'skills': [tb.PASSIVE]}, {9: (3, 5)})
        modifier = u.bound(**passive)
        for rate, tenacity, roll, chance, critical in (
                (.2, .3, .01, 0, False), (.19, .2, .025, .02, False), (.25, .2, .07, .08, True),
                (.79, 0, .81, .8, False), (.95, 0, .81, .8, False)):
            with self.subTest(rate=rate, tenacity=tenacity):
                u.a = replace(u.a, stats=replace(u.a.stats, crit_rate=rate))
                u.b = replace(u.b, stats=replace(u.b.stats, tenacity=tenacity))
                result = u.quote(modifier, rng=lambda: roll)
                hit, = result['hits']
                self.assertAlmostEqual(hit['crit_chance'], chance)
                self.assertEqual((hit['critical'], result['damage']), (critical, 200 if critical else 100))
        for option in ({'force_crit': True}, {'crit_add': .2}):
            self.assertTrue(u.quote(u.bound(**passive, **option))['hits'][0]['critical'])
        with self.assertRaises(ValueError):
            math.validate_binding(replace(modifier, crit_rate_add=float('nan')))


class SwordAndResetRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()
        public.CurrentAreaTests.setUpClass()

    def test_passive_uses_current_sword_on_nine_damage_roots_and_seventeen_hits(self):
        project = math.caster_stats
        for root, sword, hits in (
                (tb.POXUE, 3, 1), (tb.CANGLONG, 3, 1), (tb.TIANFENG, 3, 1), (tb.YUNTAI, 3, 1),
                (tb.HUIFENG, 4, 1), (tb.YULUO, 4, 1), (tb.FENGLEI, 4, 1), (tb.XP, 3, 6), (tb.FEIYAN, 0, 4)):
            with self.subTest(root=root), contextlib.ExitStack() as cleanup:
                g = private.CurrentDescriptionTests()
                cleanup.callback(g.doCleanups)
                f, e = g.ready(sword=3)
                if root == tb.XP:
                    g.powers(f, {4: (1000, 1000)})
                before = copy.deepcopy(e.profile)
                seen = []

                def capture(base, modifier):
                    value = project(base, modifier)
                    self.assertEqual(f.effect.powers[9], (sword, 5))
                    self.assertEqual(value.internal_attack, base.internal_attack)
                    self.assertEqual(value.external_attack, tuple(v * (1 + sword/50) for v in base.external_attack))
                    self.assertAlmostEqual(value.crit_rate, base.crit_rate + sword/100)
                    self.assertEqual(modifier.crit_add, 0)
                    seen.append(modifier.skill)
                    return value

                with patch.object(math, 'caster_stats', capture):
                    g.cast(f, e, root, 7010)
                    g.pump(f, 7.15 if root in (tb.FEIYAN, tb.XP) else 1.05)
                self.assertEqual(len(seen), hits)
                self.assertEqual(seen, [h['resolved'] for h in g.hits(f, root)])
                self.assertEqual(e.profile, before)

    def assert_smoke(self, f, e, owner, store, groups, now, cast):
        other = {tb.WUHEN, tb.TIANFENG, tb.CANGLONG, tb.YUNTAI, tb.FEIYAN, tb.FENGLEI,
                 tb.HUIFENG, tb.POXUE, tb.YULUO, tb.YANHUI, tb.XP}
        self.assertEqual(set(e.profile['skills']) & tb.ROOTS, other | {tb.YANXIA, tb.PASSIVE})
        resources = f.effect.powers
        pair = (10, resources[1][1])
        draft = copy.deepcopy(store.state)
        draft.powers[1] = pair
        store._commit(draft)
        resources[1] = pair
        sword = resources[9]
        for skill in other:
            owner.cooldowns[binding(skill)['cd_id']] = now + 123
        owner.cooldowns[1105013] = now + 59
        packets = cast()
        self.assertTrue(e.last_result['accepted'])
        for skill in other:
            cd = binding(skill)
            self.assertEqual(owner.cooldowns[cd['cd_id']], now)
            self.assertEqual(packets.count(build_skill_cooldown(cd, total_ms=0, remaining_ms=0)), 1)
        own = binding(tb.YANXIA)
        self.assertEqual(owner.cooldowns[own['cd_id']], now + 90)
        self.assertEqual(groups.shared_group_sources[e.actor, 95], (tb.YANXIA, now + 90, 90000))
        self.assertEqual(packets.count(build_skill_cooldown(own, total_ms=90000, remaining_ms=90000)), 1)
        self.assertEqual(owner.cooldowns[1105013], now + 59)
        self.assertNotIn(tb.PASSIVE, owner.cooldowns)
        self.assertEqual(sync1(packets, e.actor), [(250, pair[1])])
        self.assertEqual(f.effect.powers[1], store.state.powers[1])
        self.assertEqual(f.effect.powers[1], (250, pair[1]))
        self.assertEqual(f.effect.powers[9], sword)

    def test_yanxia_private_all_eleven_and_neixi_in_first_reply_own_and_other_school_unchanged(self):
        g = private.CurrentDescriptionTests()
        self.addCleanup(g.doCleanups)
        f, e = g.ready(sword=2)
        self.assert_smoke(f, e, f.r, f.store, f.r.c.fashion_summons, f.clock(),
                          lambda: f.route(tb.YANXIA, 7312))
        f.r.cooldowns[tb.POXUE] = f.clock() + 8
        before = f.store.path.read_bytes()
        for flow in (7312, 7313):
            packets = f.route(tb.YANXIA, flow)
            self.assertEqual(sync1(packets, e.actor), [])
            self.assertEqual(f.r.cooldowns[tb.POXUE], f.clock() + 8)
            self.assertEqual(f.store.path.read_bytes(), before)

    def test_yanxia_public_all_eleven_and_neixi_in_first_reply_own_and_other_school_unchanged(self):
        g = public.CurrentAreaTests()
        self.addCleanup(g.doCleanups)
        f, w, e, _ = g.ready()
        self.assert_smoke(f, e, w, w.store, f.c.fashion_summons, f.f.clock(),
                          lambda: w.accepted(g.request(f, w, e, tb.YANXIA, 7312)))

    def test_yanxia_private_slow_payment_uses_group_95_clock_and_reopens_at_its_deadline(self):
        g = private.CurrentDescriptionTests()
        self.addCleanup(g.doCleanups)
        f, e = g.ready()
        g.powers(f, {1: (10, f.effect.powers[1][1])})
        commit = f.store._commit
        start = f.clock()

        def slow(draft):
            if f.clock() == start:
                f.clock.advance(2.5)
            commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow):
            first = g.cast(f, e, tb.YANXIA, 7371)
        own = binding(tb.YANXIA)
        self.assertEqual(first.count(build_skill_cooldown(own, total_ms=90000, remaining_ms=90000)), 1)
        group = f.r.c.fashion_summons.shared_group_sources[e.actor, 95]
        self.assertEqual(group, (tb.YANXIA, start + 92.5, 90000))
        self.assertEqual(f.r.cooldowns[own['cd_id']], group[1])
        f.clock.advance(89.875)
        self.assertEqual(f.route(tb.YANXIA, 7372), [build_cast_failure(tb.YANXIA, 7372)])
        self.assertEqual(f.events[-1], ('dungeon_cast_rejected', dict(spell=tb.YANXIA, flow=7372, reason='cooldown')))
        self.assertEqual(f.effect.powers[1][0], 250)
        self.assertEqual(f.r.cooldowns[own['cd_id']], group[1])
        f.clock.advance(.125)
        second = g.cast(f, e, tb.YANXIA, 7373)
        self.assertEqual(sync1(second, e.actor), [(490, f.effect.powers[1][1])])
        self.assertEqual(f.r.cooldowns[own['cd_id']], f.clock() + 90)
