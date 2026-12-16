"""太白按实际命中保存时刻计算重施、接续和移动速度。"""
import unittest
from unittest.mock import patch

import native_career_phase_bridge as bridge
import native_taibai_mechanics as tb
from static.skill_semantics import test_taibai_current_description as npc
from static.skill_semantics import test_player_combat_taibai_fenglei as wind
from static.skill_semantics import test_player_combat_taibai_canglong as dash
from static.skill_semantics import test_taibai_contact_shared as shared


def check_dash(test, state, committed):
    statuses = state['career_semantics']['1']['statuses']
    test.assertAlmostEqual(statuses['canglong_yuluo']['until'], committed + 1)
    test.assertAlmostEqual(statuses['canglong_fenglei']['until'], committed + 3)
    speed, = [v for key, v in state['status']['career_effect_leases'].items() if key.endswith(':longzhu.speed')]
    test.assertEqual(speed['modifiers']['speed_multiplier'], 1.5)
    test.assertAlmostEqual(speed['until'], committed + 5)


class NpcHitWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        npc.CurrentDescriptionTests.setUpClass()
        cls.profiles = npc.CurrentDescriptionTests.profiles

    ready = npc.CurrentDescriptionTests.ready
    cast = npc.CurrentDescriptionTests.cast
    pump = npc.CurrentDescriptionTests.pump
    hits = npc.CurrentDescriptionTests.hits

    def slow_hit(self, f):
        commit = f.store._commit
        times = []

        def save(draft):
            f.clock.advance(1.25)
            commit(draft)
            times.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=save):
            self.pump(f, .05)
        at, = times
        return at

    def test_delayed_canglong_still_strengthens_real_rain_second_stage(self):
        f, e = self.ready()
        self.cast(f, e, tb.YULUO, 6880)
        self.pump(f, .9)
        self.cast(f, e, tb.CANGLONG, 6881)
        at = self.slow_hit(f)
        check_dash(self, e.state, at)
        self.pump(f, .2)
        factors = []
        bind = bridge.bind_math

        def capture(values, **kwargs):
            result = bind(values, **kwargs)
            factors.append(result.damage_factor)
            return result

        with patch.object(bridge, 'bind_math', capture):
            self.cast(f, e, tb.YULUO, 6882)
            self.pump(f, .95)
        self.assertEqual(set(factors), {2.25})

    def test_delayed_qisha_starts_both_windows_and_never_renews_the_recast(self):
        f, e = self.ready((16107200,))
        f.r.boss['superarmor'] = True
        self.cast(f, e, tb.FENGLEI, 6883)
        deadline = f.r.cooldowns[tb.FENGLEI]
        at = self.slow_hit(f)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertAlmostEqual(statuses['fenglei_recast']['until'], at + 7)
        self.assertAlmostEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])
        self.assertEqual(statuses['jianshi']['layers'], 1)
        self.cast(f, e, tb.FENGLEI, 6884)
        again = self.slow_hit(f)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertNotIn('fenglei_recast', statuses)
        self.assertEqual(statuses['jianshi']['layers'], 2)
        self.assertAlmostEqual(statuses['jianshi']['until'], again + tb.LOCAL_RULES['fenglei_stack_seconds'])
        self.assertEqual(f.r.cooldowns[tb.FENGLEI], deadline)

    def test_qisha_original_admission_expires_exactly_seven_seconds_after_save(self):
        from native_career_sequence import allows_recast
        f, e = self.ready((16107200,))
        f.r.boss['superarmor'] = True
        self.cast(f, e, tb.FENGLEI, 6890)
        at = self.slow_hit(f)
        f.clock.advance(at + 6.999 - f.clock())
        self.assertTrue(allows_recast(e, e.scope, tb.FENGLEI))
        f.clock.advance(at + 7 - f.clock())
        self.assertFalse(allows_recast(e, e.scope, tb.FENGLEI))

    def test_delayed_other_hit_only_refreshes_jianshi(self):
        f, e = self.ready((16107200,))
        f.r.boss['superarmor'] = True
        self.cast(f, e, tb.FENGLEI, 6885)
        self.pump(f, 1)
        old = e.state['career_semantics']['1']['statuses']['fenglei_recast']['until']
        self.cast(f, e, tb.HUIFENG, 6886)
        f.clock.advance(.05)
        at = self.slow_hit(f)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertEqual(statuses['fenglei_recast']['until'], old)
        self.assertEqual(statuses['jianshi']['layers'], 2)
        self.assertAlmostEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])

    def near_expiry(self, root, layers, offset):
        f, e = self.ready((16107200,))
        self.cast(f, e, tb.FENGLEI, 6950)
        self.pump(f, 1)
        old = e.state['career_semantics']['1']['statuses']['jianshi']
        old['layers'] = layers
        deadline = old['until']
        reading = .05 if root == tb.HUIFENG else 0
        f.clock.advance(deadline - 1.25 + offset - reading - f.clock() - .05)
        self.pump(f, .05)
        f.r.boss['superarmor'] = True
        self.cast(f, e, root, 6951)
        f.clock.advance(reading)
        self.assertLess(f.clock(), deadline)
        return f, e, deadline

    def test_huifeng_can_reach_thirty_only_before_jianshi_expires(self):
        for offset in (-.001, 0, .75):
            with self.subTest(offset=offset):
                f, e, deadline = self.near_expiry(tb.HUIFENG, 29, offset)
                at = self.slow_hit(f)
                self.assertEqual(at, deadline + offset)
                self.assertEqual(len(self.hits(f, tb.HUIFENG)), 1)
                statuses = e.state['career_semantics']['1']['statuses']
                if offset < 0:
                    self.assertEqual(statuses['jianshi']['layers'], 30)
                    self.assertAlmostEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])
                else:
                    self.assertNotIn('jianshi', statuses)

    def test_fenglei_at_jianshi_expiry_restarts_one_and_keeps_armor_recast(self):
        f, e, deadline = self.near_expiry(tb.FENGLEI, 29, 0)
        at = self.slow_hit(f)
        self.assertEqual(at, deadline)
        statuses = e.state['career_semantics']['1']['statuses']
        self.assertEqual(statuses['jianshi']['layers'], 1)
        self.assertEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])
        self.assertEqual(statuses['fenglei_recast']['until'], at + 7)

    def test_fenglei_paid_with_thirty_keeps_its_npc_bonus_across_expiry(self):
        f, e, deadline = self.near_expiry(tb.FENGLEI, 30, .75)
        self.assertNotIn('jianshi', e.state['career_semantics']['1']['statuses'])
        factors = []
        bind = bridge.bind_math

        def capture(values, **kwargs):
            result = bind(values, **kwargs)
            factors.append(result.damage_factor)
            return result

        with patch.object(bridge, 'bind_math', capture):
            at = self.slow_hit(f)
        self.assertGreater(at, deadline)
        self.assertEqual(set(factors), {tb.LOCAL_RULES['fenglei_30_stack_damage_multiplier']})
        self.assertEqual(e.state['career_semantics']['1']['statuses']['jianshi']['layers'], 1)


class PlayerHitWindowTests(unittest.TestCase):
    def test_full_jianshi_neither_amplifies_player_damage_nor_spends_or_refreshes_layers(self):
        pair = wind.FengleiPlayerTests()
        self.addCleanup(pair.doCleanups)
        x = pair.ready(group=16107200, distance=500)
        initial = dict(layers=30, source=tb.YUNTAI, until=x.now + 25)

        def stacks():
            x.a.e.state['career_semantics']['1']['statuses']['jianshi'] = dict(initial)

        x.a.call(stacks)
        x.flush(2)
        hp = x.b.state()['hp'][0]
        raw = pair.dispatch(x, 6952)
        result = pair.settled(x, 6952)
        self.assertEqual(result['source_modifiers']['damage_factor'], 1)
        self.assertGreater(result['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'][0], hp - result['plan']['damage'])
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['entry']['career_semantics']['1']['statuses']['jianshi'], initial)
        self.assertEqual(x.b.state()['hp'][0], hp - result['plan']['damage'])

    def test_qisha_uses_successful_target_write_even_after_retry_and_delayed_ack(self):
        pair = wind.FengleiPlayerTests()
        self.addCleanup(pair.doCleanups)
        x = pair.ready(group=16107200, distance=500)

        def armor():
            x.b.e.state['status'].setdefault('career_effect_leases', {})['fenglei_test_armor'] = dict(
                target=x.b.e.actor, until=x.now+30, scope=x.b.e.scope, kind='superarmor', modifiers={})

        x.b.call(armor)
        x.flush(3)
        hp = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('风雷受方暂缓保存')):
            raw = pair.dispatch(x, 6887)
            x.advance(.9)
            x.flush(3)
        job, = [j for j in x.service.transfers.jobs.values() if j.request.key.startswith(f'player:{tb.FENGLEI}:6887:')]
        self.assertEqual(job.status, 'pending')
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertNotIn('fenglei_recast', x.a.state()['entry']['career_semantics']['1']['statuses'])
        deadline = x.a.state()['cooldowns'][tb.FENGLEI]
        save = x.b.store._commit
        times = []

        def slow(draft):
            if job.status == 'target_committing':
                x.now += .35
                times.append(x.now)
            save(draft)

        x.now += .3
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        with patch.object(x.b.store, '_commit', side_effect=slow):
            x.b.pump()
        at, = times
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertTrue(job.ack.value['target_facts']['target_super_armor'])
        self.assertEqual(job.ack.target_committed_at, at)
        self.assertLess(job.ack.value['plan']['quoted_at'], at)
        x.now += .15
        x.flush(4)
        statuses = x.a.state()['entry']['career_semantics']['1']['statuses']
        self.assertAlmostEqual(statuses['fenglei_recast']['until'], at + 7)
        self.assertNotIn('jianshi', statuses)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['entry']['career_semantics']['1']['statuses']['fenglei_recast'],
                         statuses['fenglei_recast'])
        pair.dispatch(x, 6888)
        pair.settled(x, 6888)
        self.assertNotIn('fenglei_recast', x.a.state()['entry']['career_semantics']['1']['statuses'])
        self.assertEqual(x.a.state()['cooldowns'][tb.FENGLEI], deadline)
        self.assertEqual(x.a.state()['powers'][9], (2, 5))

    def test_canglong_target_store_starts_all_three_effects(self):
        pair = dash.CanglongPlayerTests()
        self.addCleanup(pair.doCleanups)
        x = pair.prepare()
        save = x.b.store._commit
        times = []

        def slow(draft):
            if any(j.status == 'target_committing' for j in pair.jobs()):
                x.now += .35
                times.append(x.now)
            save(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow):
            pair.cast()
            pair.pump(.25)
        at, = times
        job, = pair.jobs()
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertLess(job.ack.value['plan']['quoted_at'], at)
        self.assertEqual(job.ack.target_committed_at, at)
        check_dash(self, x.a.state()['entry'], at)


class SharedHitWindowTests(unittest.TestCase):
    def delayed(self, root):
        p = shared.SharedTaibaiContactTests()
        self.addCleanup(p.doCleanups)
        p.setUp()
        if root == tb.FENGLEI:
            p.select_knack(16107200)
        p.ready_floor()

        def armor():
            r = p.a.c.dungeon
            r.boss['superarmor'] = True
            r.shared_npc.publish()

        p.a.call(armor)
        p.flush(2)
        raw = p.prepare_skill_hit(root, 6889)
        job = p.a.call(lambda: p.a.c.shared_npc.encounter.combat_active)
        self.assertEqual(job['status'], 'prepared')
        save = p.a.store._commit
        times = []

        def slow(draft):
            if job['status'] == 'target_committing':
                p.now += 1.25
                times.append(p.now)
            save(draft)

        with patch.object(p.a.store, '_commit', side_effect=slow):
            p.record(p.a, p.a.pump())
        at, = times
        self.assertEqual(job['status'], 'committed')
        p.now += .15
        p.flush(4)
        self.assertEqual(job['status'], 'settled')
        state = p.b.dungeon_state()['entry']
        p.record(p.b, p.b.dispatch(raw))
        p.flush(3)
        self.assertEqual(p.b.dungeon_state()['entry']['career_semantics']['1']['statuses'],
                         state['career_semantics']['1']['statuses'])
        return at, state

    def shared_jianshi_hit(self, retry):
        p = shared.SharedTaibaiContactTests()
        self.addCleanup(p.doCleanups)
        p.setUp()
        p.select_knack(16107200)
        p.ready_floor()
        p.cast_skill(tb.FENGLEI, 6960)
        deadline = p.now + .6

        def shorten():
            p.b.e.state['career_semantics']['1']['statuses']['jianshi']['until'] = deadline

        def statuses():
            return p.b.dungeon_state()['entry']['career_semantics']['1']['statuses']

        p.b.call(shorten)
        raw = p.prepare_skill_hit(tb.YUNTAI, 6961)
        job = p.a.call(lambda: p.a.c.shared_npc.encounter.combat_active)
        self.assertLess(p.now, deadline)
        if retry:
            with patch.object(p.a.store, '_commit', side_effect=OSError('共享首领暂缓保存')):
                p.record(p.a, p.a.pump())
            self.assertEqual(job['status'], 'prepared')
            self.assertEqual(statuses()['jianshi']['layers'], 1)
            p.now += .65
        p.record(p.a, p.a.pump())
        self.assertEqual(job['status'], 'committed')
        at = job['target_committed_at']
        self.assertEqual(at >= deadline, retry)
        p.now += .65
        p.flush(4)
        self.assertGreater(p.now, deadline)
        self.assertEqual(job['status'], 'settled')
        installed = statuses()
        p.record(p.b, p.b.dispatch(raw))
        p.flush(3)
        self.assertEqual(statuses(), installed)
        return at, installed

    def test_shared_yuntai_hit_before_expiry_stacks_even_when_ack_arrives_late(self):
        at, statuses = self.shared_jianshi_hit(False)
        self.assertEqual(statuses['jianshi']['layers'], 2)
        self.assertAlmostEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])

    def test_shared_yuntai_retry_after_expiry_cannot_revive_jianshi(self):
        _, statuses = self.shared_jianshi_hit(True)
        self.assertNotIn('jianshi', statuses)

    def test_shared_fenglei_uses_npc_commit_even_at_hp_floor(self):
        at, state = self.delayed(tb.FENGLEI)
        statuses = state['career_semantics']['1']['statuses']
        self.assertAlmostEqual(statuses['fenglei_recast']['until'], at + 7)
        self.assertAlmostEqual(statuses['jianshi']['until'], at + tb.LOCAL_RULES['fenglei_stack_seconds'])
        self.assertEqual(statuses['jianshi']['layers'], 1)

    def test_shared_canglong_uses_npc_commit_even_at_hp_floor(self):
        at, state = self.delayed(tb.CANGLONG)
        check_dash(self, state, at)
