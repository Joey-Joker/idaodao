"""无痕剑意以真实道生压制验证初次解控与武曲二次施放。"""
import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import HUIFENG, WUHEN, YANXIA
from static.skill_semantics import test_player_combat_taibai_yanhui as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class WuhenPlayerControlTests(unittest.TestCase):
    setUp = fixture.YanhuiPlayerTests.setUp
    live = fixture.YanhuiPlayerTests.live
    suppress = fixture.YanhuiPlayerTests.suppress

    def cast(self, flow):
        x = self.x
        raw = request(WUHEN, flow, 0, actor=x.b.e.actor, direction=0.)
        x.b.dispatch(raw)
        x.flush(3)
        return raw

    def test_first_cast_clears_actual_player_suppression_once(self):
        x = self.x
        self.suppress()
        raw = self.cast(4510)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertEqual(self.live(), {})
        guard = x.b.state()['entry']['career_semantics']['1']['statuses']['wuhen']
        self.assertFalse(guard['counter_only'])
        before = x.b.state()
        x.b.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.b.state()['powers'], before['powers'])
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])

    def test_first_cast_store_failure_keeps_control_then_retry_clears(self):
        x = self.x
        self.suppress()
        before = self.live(), x.b.state()['powers'], x.b.store.path.read_bytes()
        with patch.object(x.b.store, '_commit', side_effect=OSError('无痕解控写盘暂缓')):
            self.cast(4511)
        self.assertEqual((self.live(), x.b.state()['powers'], x.b.store.path.read_bytes()), before)
        self.cast(4512)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertEqual(self.live(), {})

    def test_wuqu_second_cast_keeps_actual_suppression_and_initial_cooldown(self):
        x = self.x
        select_knack(x, 37002, 16122100, owner=x.b)
        self.cast(4513)
        first_cd = copy.deepcopy(x.b.state()['cooldowns'])
        x.advance(3.1)
        self.suppress()
        suppression = self.live()
        self.assertIn('suppression', suppression)
        raw = self.cast(4514)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertEqual(self.live(), suppression)
        self.assertEqual(x.b.state()['cooldowns'], first_cd)
        guard = x.b.state()['entry']['career_semantics']['1']['statuses']['wuhen']
        self.assertTrue(guard['counter_only'])
        self.assertAlmostEqual(guard['until']-x.now, 1.5)
        before = copy.deepcopy(x.b.state())
        x.b.dispatch(raw)
        x.flush(2)
        self.assertEqual(self.live(), suppression)
        self.assertEqual(x.b.state()['entry'], before['entry'])

    def test_original_wuqu_recast_keeps_one_paid_window_for_early_press_and_save_retry(self):
        from native_taibai_mechanics import WUHEN_SECOND, WUHEN_SECOND_BUFF
        from skill_cast_routines import DEFAULT, START
        from static.world_mobs.world_mob_packets import accepted_identity

        x = self.x
        select_knack(x, 37002, 16122100, owner=x.b)
        caster, target = x.b.e.actor, x.a.e.actor
        first = request(WUHEN, 4580, target, actor=caster, direction=0.)
        second = request(WUHEN_SECOND, 4581, target, actor=caster, direction=0.)

        def buffs(packets, opcode):
            offset = 24 if opcode == 0x161 else 28
            return [p for p in packets if int.from_bytes(p[4:8], 'big') == opcode
                    and int.from_bytes(p[offset:offset+4], 'big') == WUHEN_SECOND_BUFF]

        def casts(packets, flow):
            rows = (accepted_identity(p) for p in packets if int.from_bytes(p[4:8], 'big') == 0x15f)
            return [(row['skill_id'], row['routine']) for row in rows
                    if row['caster'] == caster and row['request_flow'] == flow]

        def failure(packets):
            return any(int.from_bytes(p[4:8], 'big') == 0x17d
                       and int.from_bytes(p[12:16], 'big') == WUHEN_SECOND for p in packets)

        self.assertTrue(failure(x.b.dispatch(second)))
        out = x.b.dispatch(first)
        mark, = buffs(out, 0x161)
        marker_serial = int.from_bytes(mark[36:40], 'big')
        self.assertEqual(int.from_bytes(mark[41:45], 'big'), 20000)
        self.assertEqual(casts(out, 4580), [(WUHEN, START), (WUHEN, START | DEFAULT)])
        before = x.b.state()
        actor_buffs = before['entry']['buffs'][str(caster)]
        self.assertAlmostEqual(actor_buffs[str(WUHEN_SECOND_BUFF)]['until'], x.now + 20)

        x.advance(1.49)
        early = x.b.dispatch(second)
        self.assertTrue(failure(early))
        self.assertFalse(buffs(early, 0x162))
        x.advance(1.62)
        self.suppress()
        live = self.live()
        pending = x.b.state()
        with patch.object(x.b.store, '_commit', side_effect=OSError('武曲二段写盘暂缓')) as save:
            refused = x.b.dispatch(second)
        self.assertEqual(save.call_count, 1)
        self.assertEqual(casts(refused, 4581), [])
        self.assertFalse(buffs(refused, 0x162))
        self.assertEqual(x.b.state()['entry'], pending['entry'])

        paid = x.b.dispatch(second)
        removed, = buffs(paid, 0x162)
        self.assertEqual(int.from_bytes(removed[24:28], 'big'), marker_serial)
        self.assertEqual(casts(paid, 4581), [(WUHEN_SECOND, START), (WUHEN_SECOND, START | DEFAULT)])
        self.assertEqual(self.live(), live)
        status = x.b.state()['entry']['career_semantics']['1']['statuses']
        self.assertTrue(status['wuhen']['counter_only'])
        self.assertAlmostEqual(status['wuhen']['until'], x.now + 1.5)
        self.assertNotIn('wuhen_recast', status)
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.call(lambda: x.b.c.fashion_summons.shared_group_sources[(caster, 5)][0]), WUHEN_SECOND)

        self.assertEqual(casts(x.b.dispatch(second), 4581), [])
        self.assertTrue(failure(x.b.dispatch(request(WUHEN_SECOND, 4582, target, actor=caster))))
        x.flush(4)
        self.assertEqual(casts(x.sent[caster], 4581), [])

    def test_guard_counters_actual_player_daosheng_damage_dingli_and_control_once(self):
        x = self.x
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        self.cast(4520)
        before = x.b.state()
        raw = x.cast(4521)
        job = x.settle(4521)
        self.assertTrue(job.ack.value['plan']['hits'][0]['hit'])
        after = x.b.state()
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][3], before['powers'][3])
        self.assertEqual(self.live(), {})
        self.assertEqual(after['powers'][9], (1, 5))
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['powers'], after['powers'])

    def test_slow_cast_save_keeps_guard_for_late_actual_player_attack(self):
        from native_player_combat_skills import HEGUANG

        x = self.x
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        original = x.b.store._commit

        def slow_save(draft):
            if save.call_count == 1:
                x.now += .8
            return original(draft)

        began = x.now
        raw = request(WUHEN, 4560, 0, actor=x.b.e.actor, direction=0.)
        with patch.object(x.b.store, '_commit', side_effect=slow_save) as save:
            x.b.dispatch(raw)
        self.assertEqual(save.call_count, 2)
        result = x.b.call(lambda: x.b.e.last_result)
        self.assertEqual((result['flow'], result['accepted']), (4560, True), result)
        installed = x.now
        self.assertAlmostEqual(installed - began, .8)
        self.assertAlmostEqual(x.b.state()['entry']['career_semantics']['1']['statuses']['wuhen']['until'],
                               installed + 3)
        x.flush(3)
        x.advance(2.22)
        before = x.b.state()
        x.a.dispatch(request(HEGUANG, 4561, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.65)
        x.flush(5)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.payload['source']['facts']['flow'] == 4561]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['plan']['hits'][0]['hit'])
        quoted_at = job.ack.value['plan']['quoted_at']
        self.assertGreater(quoted_at, began + 3)
        self.assertLess(quoted_at, installed + 3)
        after = x.b.state()
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][3], before['powers'][3])
        self.assertEqual(after['powers'][9], (1, 5))

    def test_counter_store_failure_keeps_resources_then_retry_grants_one_sword(self):
        from native_player_combat_skills import HEGUANG

        x = self.x
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        self.cast(4524)
        before = x.b.state()['powers'], x.b.store.path.read_bytes()
        with patch.object(x.b.store, '_commit', side_effect=OSError('玩家无痕拆招存档暂缓')):
            x.a.dispatch(request(HEGUANG, 4525, x.b.e.actor, actor=x.a.e.actor, direction=0.))
            x.advance(.65)
            x.flush(4)
            self.assertEqual((x.b.state()['powers'], x.b.store.path.read_bytes()), before)
            jobs = list(x.service.transfers.jobs.values())
            self.assertEqual(len(jobs), 1)
            self.assertFalse(jobs[0].target_committed)
        x.advance(.3)
        x.flush(5)
        self.assertEqual(jobs[0].status, 'settled')
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        after = x.b.state()['powers']
        self.assertEqual(after[0], before[0][0])
        self.assertEqual(after[3], before[0][3])
        self.assertEqual(after[9], (1, 5))
        x.flush(3)
        self.assertEqual(x.b.state()['powers'], after)

    def test_wuqu_second_guard_counters_player_hit_during_existing_suppression(self):
        from native_player_combat_skills import HEGUANG

        x = self.x
        select_knack(x, 37002, 16122100, owner=x.b)
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        self.cast(4526)
        x.advance(3.1)
        self.suppress()
        until = x.a.call(lambda: max(x.a.c.fashion_summons.cooldowns[(x.a.e.actor, group)]
                                    for group in (0, 9)))
        x.advance(max(0, until-x.now)+.01)
        self.cast(4527)
        active = self.live()
        before = x.b.state()['powers']
        cooldowns = copy.deepcopy(x.b.state()['cooldowns'])
        x.a.dispatch(request(HEGUANG, 4528, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
        x.advance(.65)
        x.flush(5)
        jobs = [j for j in x.service.transfers.jobs.values()
                if j.request.payload['source']['facts']['flow'] == 4528]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        self.assertEqual(self.live(), active)
        after = x.b.state()['powers']
        self.assertEqual(after[0], before[0])
        self.assertEqual(after[3], before[3])
        self.assertEqual(after[9], (1, 5))
        self.assertEqual(x.b.state()['cooldowns'], cooldowns)

    def test_guard_heguang_counter_includes_500cm_and_excludes_501cm(self):
        from native_player_combat_skills import HEGUANG

        for distance in (500, 501):
            with self.subTest(distance=distance):
                if distance == 501:
                    self.setUp()
                x = self.x
                x.b.x = x.a.x + distance
                x.b.call(x.b.sample)
                x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
                self.cast(4522)
                before = x.b.state()
                x.a.dispatch(request(HEGUANG, 4523, x.b.e.actor, actor=x.a.e.actor, direction=0.))
                x.advance(.65)
                x.flush(5)
                jobs = [j for j in x.service.transfers.jobs.values()
                        if j.request.payload['source']['facts']['flow'] == 4523]
                self.assertEqual(len(jobs), 1, x.a.events[-8:])
                self.assertEqual(jobs[0].status, 'settled')
                self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
                self.assertTrue(jobs[0].ack.value['plan']['hits'][0]['hit'])
                after = x.b.state()
                if distance == 500:
                    self.assertEqual(after['hp'], before['hp'])
                    self.assertEqual(after['powers'][3], before['powers'][3])
                    self.assertEqual(after['powers'][9], (1, 5))
                else:
                    self.assertLess(after['hp'][0], before['hp'][0])
                    self.assertEqual(after['powers'][9], (0, 5))


class WuhenPlayerBindTests(unittest.TestCase):
    def ready(self, attacker, distance, *, fusion=None):
        import struct

        from static.skill_semantics import test_player_combat_session as session

        duel = session.PlayerCombatSessionTests()
        self.addCleanup(duel.doCleanups)
        duel.setUp(careers=(attacker, 1), target_role_level=200 if fusion else 130, resource9=(None, 2))
        if fusion:
            duel.b.request(0x1b3b, struct.pack('>ii', fusion, 0))
            duel.flush(2)
            self.assertEqual(duel.b.call(lambda: duel.b.e.profile['_fusion']['effective_serial']), fusion)
        duel.b.x = duel.a.x + distance
        duel.advance(.1)
        duel.duel()
        return duel

    def cast(self, duel, owner, root, flow, target=0):
        owner.dispatch(request(root, flow, target, actor=owner.e.actor, direction=0.))
        self.assertTrue(owner.call(lambda: owner.e.last_result['accepted']), owner.events[-12:])
        duel.flush(2)

    def taibai_attack(self, root, *, distance=100, recast=False, retry=False, empowered=False):
        import struct
        from native_taibai_mechanics import CANGLONG, FEIYAN
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests

        duel = self.ready(1, distance)
        a, b = duel.a, duel.b
        HeguangDriverTests().set_target_health(b)
        if recast:
            select_knack(duel, 37002, 16122100, owner=b)
            self.cast(duel, b, WUHEN, 4585)
            duel.advance(3.1)
        if root == CANGLONG:
            a.request(0xc, struct.pack('>iiiB', a.x, a.y, 1500, 0))
        if empowered:
            self.cast(duel, a, WUHEN, 4586)
            duel.advance(1.1)
        if root == FEIYAN:
            a.call(lambda: a.effect.powers.update({9: (1, 5)}))
        self.cast(duel, b, WUHEN, 4587)
        before = b.state()
        with patch('native_dungeon_damage._roll', return_value=.8):
            if retry:
                with patch.object(b.store, '_commit', side_effect=OSError('拆招保存失败')):
                    self.cast(duel, a, root, 4588, b.e.actor)
                    duel.advance(.15)
                    self.assertTrue(any(not j.target_committed for j in duel.service.transfers.jobs.values()))
                    self.assertEqual(b.state()['powers'], before['powers'])
                    self.assertEqual(b.state()['file'], before['file'])
            else:
                self.cast(duel, a, root, 4588, b.e.actor)
            for _ in range(10):
                if root == CANGLONG:
                    PlayerWeimingTests.ground(duel)
                duel.advance(.05)
                duel.flush(2)
        jobs = [j for j in duel.service.transfers.jobs.values()
                if j.request.payload['source']['facts']['root'] == root]
        self.assertEqual(len(jobs), 2 if root == FEIYAN else 1, a.events[-8:])
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
        self.assertFalse(any(h['blocked'] for j in jobs for h in j.ack.value['plan']['hits']))
        after = b.state()
        if distance > 500:
            self.assertLess(after['hp'][0], before['hp'][0])
            self.assertEqual(after['powers'][9], before['powers'][9])
            return duel
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][3], before['powers'][3])
        self.assertEqual(after['powers'][9], (before['powers'][9][0] + len(jobs), 5))
        self.assertEqual(after['entry']['status'].get('player_control_layers', {}), {})
        self.assertNotIn(str(b.e.actor), after['entry']['status'].get('career_controls', {}))
        self.assertFalse(any(packet[4:8] == b'\0\0\x01\x61' and int.from_bytes(packet[12:20], 'big') == b.e.actor
            and int.from_bytes(packet[24:28], 'big') in (1004, 1005, 1050) for packet in duel.sent[b.e.actor]))
        return duel

    def test_wuhen_counters_empowered_poxue_seal_after_failed_receiver_save(self):
        from native_taibai_mechanics import POXUE
        duel = self.taibai_attack(POXUE, retry=True, empowered=True)
        duel.advance(.55)
        self.cast(duel, duel.b, HUIFENG, 4589)

    def test_wuhen_and_ordinary_poxue_record_the_hit_and_one_sword(self):
        from native_taibai_mechanics import POXUE
        from native_taibai_player_poxue import tag
        from native_taibai_player_poxue_effects import tag as conditions
        duel = self.taibai_attack(POXUE)
        leases = duel.b.state()['entry']['status']['career_effect_leases']
        self.assertIn(tag(duel.b.e.actor), leases)
        self.assertIn(conditions(duel.b.e.actor), leases)

    def test_wuhen_and_yuluo_record_longzhu_hit_and_one_sword(self):
        from native_taibai_mechanics import YULUO
        duel = self.taibai_attack(YULUO)
        leases = duel.b.state()['entry']['status']['career_effect_leases']
        self.assertIn(f'{duel.b.e.actor}:{YULUO}:longzhu.hit_rate', leases)

    def test_wuhen_counters_canglong_pressure_and_knockup(self):
        from native_taibai_mechanics import CANGLONG
        self.taibai_attack(CANGLONG)

    def test_wuqu_second_guard_counters_both_feiyan_controls(self):
        from native_taibai_mechanics import FEIYAN
        self.taibai_attack(FEIYAN, recast=True)

    def test_outside_guard_keeps_canglong_controls(self):
        from native_taibai_mechanics import CANGLONG
        duel = self.taibai_attack(CANGLONG, distance=501)
        buffs = duel.b.state()['entry']['buffs'][str(duel.b.e.actor)]
        self.assertTrue({'1004', '1005'} <= buffs.keys())

    def test_rumeng_bind_is_blocked_by_original_taibai_statuses_until_expiry(self):
        from native_player_combat_skills import RUMENG
        from native_taibai_fusion import POJUN, QISHA

        for case, root, fusion, blocked in (
            ('首次', WUHEN, None, True),
            ('武曲二次', WUHEN, None, True),
            ('已到期', WUHEN, None, False),
            ('剑荡七杀', QISHA, 3, True),
            ('剑荡破军', POJUN, 16, True),
        ):
            with self.subTest(case=case):
                duel = self.ready(9, 1500, fusion=fusion)
                if case == '武曲二次':
                    select_knack(duel, 37002, 16122100, owner=duel.b)
                    self.cast(duel, duel.b, WUHEN, 4580)
                    duel.advance(3.1)
                self.cast(duel, duel.b, root, 4581)
                if case == '已到期':
                    duel.advance(3)
                before = duel.b.state()
                self.cast(duel, duel.a, RUMENG, 4582, duel.b.e.actor)
                duel.advance(.95)
                duel.flush(3)
                job, = duel.service.transfers.jobs.values()
                self.assertTrue(job.target_committed and job.ack.accepted, job)
                self.assertIs(job.ack.value['applied'], not blocked)
                after = duel.b.state()
                self.assertIs('bind' in after['entry']['status'].get('player_control_layers', {}), not blocked)
                self.assertEqual([after['powers'][i] for i in (0, 3, 9)], [before['powers'][i] for i in (0, 3, 9)])
                self.doCleanups()

    def test_curtain_channel_reaches_completion_but_wuhen_blocks_its_bind_once(self):
        from native_player_combat_tianxiang_curtain import LEASE, STATUS
        from native_tianxiang_mechanics import CURTAIN

        duel = self.ready(7, 100)
        self.cast(duel, duel.a, CURTAIN, 4583, duel.b.e.actor)
        duel.advance(2.35)
        self.assertIn(LEASE, duel.b.state()['entry']['status']['career_effect_leases'])
        self.cast(duel, duel.b, WUHEN, 4584)
        before = duel.b.state()
        duel.advance(.95)
        duel.flush(3)
        self.assertGreater(duel.a.state()['entry']['status'][STATUS]['bind_until'], duel.now)
        after = duel.b.state()
        self.assertNotIn(LEASE, after['entry']['status']['career_effect_leases'])
        self.assertNotIn('bind', after['entry']['status'].get('player_control_layers', {}))
        self.assertEqual([after['powers'][i] for i in (0, 3, 9)], [before['powers'][i] for i in (0, 3, 9)])
        duel.advance(2.2)
        self.assertNotIn('bind', duel.b.state()['entry']['status'].get('player_control_layers', {}))


class WuhenNpcDingliTests(unittest.TestCase):
    def test_paid_wuhen_guards_registered_npc_hits_after_other_skills_until_expiry(self):
        from static.skill_semantics import test_taibai_current_description as current

        helper = current.CurrentDescriptionTests()
        helper.setUpClass()
        self.addCleanup(helper.doCleanups)
        for follow, recast in ((YANXIA, False), (HUIFENG, False), (HUIFENG, True)):
            with self.subTest(follow=follow, recast=recast):
                f, e = helper.ready((16122100,) if recast else ())
                f.effect.powers[3] = (1, 110)
                if recast:
                    helper.cast(f, e, WUHEN, 4569)
                    helper.pump(f, .9)
                    f.clock.advance(2.2)
                helper.cast(f, e, WUHEN, 4570)
                generation = e.generation
                until = e.state['career_semantics']['1']['statuses']['wuhen']['until']
                helper.pump(f, .6)
                helper.cast(f, e, follow, 4571)
                helper.pump(f, .1)
                self.assertEqual(e.generation, generation + 1)
                guard = e.state['career_semantics']['1']['statuses']['wuhen']
                self.assertIs(guard['counter_only'], recast)
                self.assertEqual((guard['flow'], guard['generation'], guard['until']), (4570, generation, until))
                before = dict(f.effect.powers)
                f.clock.now = until - .001
                transition = helper.attack(f, e)
                self.assertGreater(transition.controller.attack_quote['dingli_damage'], 0)
                self.assertEqual(transition.damage_remaining, 0)
                self.assertEqual((f.effect.powers[0], f.effect.powers[3]), (before[0], before[3]))
                self.assertEqual(f.effect.powers[9], (before[9][0] + 1, 5))

                f.clock.now = until
                transition = helper.attack(f, e)
                self.assertGreater(transition.damage_remaining, 0)
                self.assertLess(f.effect.powers[0][0], before[0][0])
                self.assertEqual(f.effect.powers[3], (0, 110))
                self.assertEqual(f.effect.powers[9], (before[9][0] + 1, 5))

    def test_registered_non_counterable_npc_hit_still_damages_active_wuhen(self):
        from static.skill_semantics import test_taibai_current_description as current

        helper = current.CurrentDescriptionTests()
        helper.setUpClass()
        self.addCleanup(helper.doCleanups)
        f, e = helper.ready()
        f.effect.powers[3] = (1, 110)
        helper.cast(f, e, WUHEN)
        helper.pump(f, .6)
        helper.cast(f, e, YANXIA, 2)
        f.r.boss['counterable'] = False
        old_hp = f.effect.powers[0][0]
        transition = helper.attack(f, e)
        self.assertGreater(transition.damage_remaining, 0)
        self.assertLess(f.effect.powers[0][0], old_hp)
        self.assertEqual(f.effect.powers[3], (0, 110))
        self.assertEqual(f.effect.powers[9], (0, 5))

    def test_original_npc_attack_cannot_break_dingli_after_wuhen_counter(self):
        from static.skill_semantics import test_taibai_current_description as current

        helper = current.CurrentDescriptionTests()
        helper.setUpClass()
        self.addCleanup(helper.doCleanups)
        f, e = helper.ready()
        f.effect.powers[3] = (1, 110)
        helper.cast(f, e, WUHEN)
        before = f.effect.powers[0], f.effect.powers[3]
        transition = helper.attack(f, e)
        self.assertGreater(transition.controller.attack_quote['dingli_damage'], 0)
        self.assertEqual(transition.damage_remaining, 0)
        self.assertEqual((f.effect.powers[0], f.effect.powers[3]), before)
        self.assertEqual(f.effect.powers[9], (1, 5))

    def test_fused_counter_protects_dingli_and_non_counterable_hit_still_breaks(self):
        from static.skill_semantics import test_taibai_fusion_contract as fusion

        helper = fusion.FusionContractTests()
        helper.setUpClass()
        self.addCleanup(helper.doCleanups)
        f, e = helper.start(16)
        f.effect.powers[3] = (1, 110)
        before = f.effect.powers[0], f.effect.powers[3]
        transition = helper.attack(f, e)
        self.assertGreater(transition.controller.attack_quote['dingli_damage'], 0)
        self.assertEqual(transition.damage_remaining, 0)
        self.assertEqual((f.effect.powers[0], f.effect.powers[3]), before)
        f.r.boss['counterable'] = False
        transition = helper.attack(f, e)
        self.assertGreater(transition.damage_remaining, 0)
        self.assertLess(f.effect.powers[0][0], before[0][0])
        self.assertEqual(f.effect.powers[3][0], 0)


if __name__ == '__main__':
    unittest.main()
