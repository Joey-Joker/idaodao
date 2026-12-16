"""真实切磋阵内控制，覆盖轻功、普通技能和移动输入。"""
import struct
import unittest

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class LiyuanSealTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)

    def liyuan(self):
        x = self.x
        x.a.dispatch(request(18106001, 1270, 0, actor=x.a.e.actor, direction=0.))
        x.flush(2)
        self.assertIn('liyuan_area', x.a.state()['entry']['career_semantics']['0']['statuses'])

    def roll(self, flow=1271):
        b = self.x.b
        b.dispatch(request(1107005, flow, 0, actor=b.e.actor, direction=0.))
        self.x.flush(2)
        return b.call(lambda: b.c.world_mobs.casts.get((1107005, flow), {}).get('charged') is True)

    def test_duel_roll_is_blocked_inside_then_works_one_centimeter_outside(self):
        x = self.x
        x.duel()
        self.liyuan()
        x.b.call(lambda: setattr(x.b, 'x', 10400))
        x.advance(.05)
        before = x.b.state()
        self.assertFalse(self.roll())
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['powers'][1], before['powers'][1])
        x.b.call(lambda: setattr(x.b, 'x', 10401))
        x.advance(.05)
        self.assertTrue(self.roll())

    def test_public_free_war_enemy_is_sealed_inside_liyuan(self):
        from native_player_combat_wuji import airborne

        x = self.x
        x.declare_public_war()
        self.assertFalse(x.b.c.instance_id)
        self.assertNotIn(x.b.c.team.lease.token, x.service.relations.members)
        self.liyuan()
        x.b.call(lambda: setattr(x.b, 'x', 10400))
        x.advance(.05)
        before = x.b.state()
        self.assertFalse(self.roll())
        self.assertFalse(self.heguang(1272))
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['powers'], before['powers'])
        x.b.call(lambda: setattr(x.b, 'x', 10401))
        x.advance(.05)
        self.assertTrue(self.roll(1273))
        x.b.call(lambda: setattr(x.b, 'x', 10399))
        x.advance(4.1)
        x.flush(3)
        b = x.b
        floating = b.call(lambda: airborne(b.e, b.e.state, b.e.scope, b.e.clock()))
        self.assertIsNotNone(floating)
        self.assertEqual(b.state()['entry']['buffs'][str(b.e.actor)]['1004']['source'], x.a.e.actor)

    def enter_in_counter_armor(self, contact_at):
        from native_player_combat_control import superarmor
        from native_player_combat_skills import DAFA, SHANGSHAN

        x = self.x
        a, b = x.a, x.b
        x.duel()
        center = a.x
        b.x = center + 401
        x.advance(.05)
        self.liyuan()
        field = a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        a.x = center + 150
        x.advance(contact_at)
        b.dispatch(request(SHANGSHAN, 1274, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        b.x = center + 399
        x.advance(.05)
        a.dispatch(request(DAFA, 1275, b.e.actor, actor=a.e.actor, direction=0.))
        x.flush(7)
        buffs = b.state()['entry']['buffs'].get(str(b.e.actor), {})
        self.assertIn('1023', buffs, (a.events[-10:], b.events[-10:]))
        armor = buffs['1023']
        self.assertEqual(armor['career_effect_source'], SHANGSHAN)
        self.assertEqual(armor['source'], b.e.actor)
        self.assertGreaterEqual(len(x.service.transfers.jobs), 2)
        self.assertIn('1002', buffs)
        self.assertEqual(b.x, center + 399)
        active = a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        self.assertEqual(active['cast_key'], field['cast_key'])
        self.assertLess(x.now, min(armor['until'], field['until']))
        self.assertTrue(b.call(lambda: superarmor(b.e, b.e.state, b.e.scope, x.now)))
        return armor['until'], field['until']

    def test_live_counter_armor_resists_liyuan_until_armor_ends(self):
        from native_player_combat_skills import DAFA
        from native_player_combat_wuji import airborne

        x = self.x
        armor_until, field_until = self.enter_in_counter_armor(.6)
        b = x.b
        guard = b.state()['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        x.advance(guard['until'] - x.now + .02)
        self.assertLess(x.now, min(armor_until, field_until))
        b.dispatch(request(DAFA, 1276, 0, actor=b.e.actor, direction=3.14))
        x.flush(3)
        self.assertTrue(b.call(lambda: b.c.world_mobs.casts.get((DAFA, 1276), {}).get('charged') is True),
                        b.events[-10:])
        x.advance(armor_until - x.now + .02)
        self.assertLess(x.now, field_until)
        before = b.state()
        self.assertFalse(self.heguang(1277))
        after = b.state()
        for pool in (1, 9, 10):
            self.assertEqual(after['powers'][pool], before['powers'][pool])
        self.assertEqual(after['cooldowns'], before['cooldowns'])
        x.advance(field_until - x.now + .03)
        x.flush(3)
        self.assertIsNotNone(b.call(lambda: airborne(b.e, b.e.state, b.e.scope, x.now)))

    def test_ruoshui_blocks_liyuan_pressure_and_ending_knockup_but_keeps_seal(self):
        x = self.x
        b = x.b
        x.duel()
        b.call(lambda: setattr(b, 'x', 10401))
        x.advance(.05)
        self.liyuan()
        field = x.a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        x.advance(field['until'] - x.now - .4)
        b.dispatch(request(18110001, 1276, 0, actor=b.e.actor, direction=0.))
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']))
        guard = b.state()['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        b.call(lambda: setattr(b, 'x', 10400))
        x.advance(.05)
        self.assertFalse(self.roll(1277))
        position = (10399, 20000, 1500, 0)
        b.dispatch(b.raw(0xc, struct.pack('>iiiB', *position)))
        self.assertEqual(b.call(lambda: b.c.movement.position), position)
        x.advance(field['until'] - x.now + .03)
        x.flush(3)
        self.assertIn('liyuan_finished', x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertLess(x.now, guard['until'])
        self.assertNotIn('1004', b.state()['entry']['buffs'].get(str(b.e.actor), {}))
        self.assertTrue(self.roll(1277))

    def test_live_counter_armor_blocks_liyuan_ending_knockup(self):
        from native_player_combat_control import superarmor
        from native_player_combat_wuji import airborne

        x = self.x
        armor_until, field_until = self.enter_in_counter_armor(2.2)
        x.advance(field_until - x.now + .03)
        x.flush(3)
        self.assertIn('liyuan_finished', x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertLess(x.now, armor_until)
        self.assertTrue(x.b.call(lambda: superarmor(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertIsNone(x.b.call(lambda: airborne(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertNotIn('1004', x.b.state()['entry']['buffs'][str(x.b.e.actor)])

    def test_live_counter_armor_does_not_lift_liyuan_lightness_seal(self):
        x = self.x
        armor_until, field_until = self.enter_in_counter_armor(2.2)
        before = x.b.state()
        self.assertLess(x.now, field_until)
        self.assertFalse(self.roll(1278))
        after = x.b.state()
        self.assertEqual(after['powers'][1], before['powers'][1])
        self.assertEqual(after['cooldowns'], before['cooldowns'])
        x.advance(field_until - x.now + .03)
        x.flush(3)
        self.assertLess(x.now, armor_until)
        self.assertTrue(self.roll(1279))

    def test_player_not_dueling_liyuan_owner_can_roll_inside(self):
        self.liyuan()
        self.assertTrue(self.roll())
        self.x.advance(4.2)
        b = self.x.b
        self.assertNotIn('1004', b.state()['entry']['buffs'].get(str(b.e.actor), {}))

    def test_seal_expires_at_end_of_the_actual_four_second_area(self):
        from native_player_combat_wuji import airborne
        x = self.x
        x.duel()
        self.liyuan()
        self.assertFalse(self.roll())
        x.advance(4.01)
        self.assertNotIn('liyuan_area', x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.flush(3)
        b = x.b
        floating = b.call(lambda: airborne(b.e, b.e.state, b.e.scope, b.e.clock()))
        self.assertIsNotNone(floating)
        x.advance(floating['until']-x.now+.05)
        self.assertTrue(self.roll())

    def heguang(self, flow):
        x = self.x
        x.b.dispatch(request(18108001, flow, x.a.e.actor, actor=x.b.e.actor, direction=180.))
        x.flush(3)
        return x.b.call(lambda: x.b.c.world_mobs.casts.get((18108001, flow), {}).get('charged') is True)

    def test_xiaoye_seals_both_enemy_players_then_knocks_them_up(self):
        from native_player_combat_wuji import airborne
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x = self.x
        enemy, ally = extra = DafaTests.xiaoye_enemies(self)
        x.a.dispatch(request(18106001, 1270, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=extra)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, enemy, ally)}
        for owner in (x.b, enemy, ally):
            owner.dispatch(request(1107005, 1271, 0, actor=owner.e.actor, direction=0.))
        x.flush(3, extra=extra)
        for owner in (x.b, enemy, ally):
            charged = owner.call(lambda: owner.c.world_mobs.casts.get((1107005, 1271), {}).get('charged') is True)
            self.assertEqual(charged, owner is ally)
        self.assertFalse(self.heguang(1272))
        x.advance(4.11, extra=extra)
        x.flush(3, extra=extra)
        for owner in (x.b, enemy, ally):
            floating = owner.call(lambda: airborne(owner.e, owner.e.state, owner.e.scope, owner.e.clock()))
            self.assertEqual(floating is None, owner is ally)
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
            status = owner.state()['entry']['status'].get('career_effect_leases', {})
            key = str(owner.e.actor)+':zhenwu.longzhu.external_defense'
            if owner is ally:
                self.assertNotIn(key, status)
            else:
                self.assertEqual(status[key]['modifiers'], {'external_defense_multiplier': .91})

    def test_xiaoye_overlapping_arrays_each_finish_while_covering_the_same_target(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x = self.x
        _, second = extra = DafaTests.xiaoye_enemies(self)
        target = x.b

        def floating_source():
            return target.state()['entry']['buffs'].get(str(target.e.actor), {}).get('1004', {}).get('source')

        x.a.dispatch(request(18106001, 1270, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=extra)
        first_until = x.a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']['until']
        x.advance(1.0, extra=extra)
        second.dispatch(request(18106001, 1270, 0, actor=second.e.actor, direction=0.))
        x.flush(3, extra=extra)
        second_until = second.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']['until']
        x.advance(first_until - x.now + .15, extra=extra)
        x.flush(3, extra=extra)
        self.assertIn('liyuan_area', second.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(floating_source(), x.a.e.actor, x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.advance(second_until - x.now + .15, extra=extra)
        x.flush(3, extra=extra)
        self.assertEqual(floating_source(), second.e.actor)

    def test_league_liyuan_seals_and_lifts_only_the_opposing_side(self):
        import family_league as league
        from native_player_combat_wuji import airborne

        x = self.x
        ally, week, wall, _, _, _ = x.prepare_league()
        wall[0] = week + league.FIRST_START
        x.advance(.05, extra=(ally,))
        x.a.dispatch(request(18106001, 1270, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=(ally,))
        area = x.a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        enemy_before = x.b.state()
        for owner in (x.b, ally):
            owner.dispatch(request(1107005, 1271, 0, actor=owner.e.actor, direction=0.))
        x.flush(3, extra=(ally,))
        for owner in (x.b, ally):
            charged = owner.call(lambda: owner.c.world_mobs.casts.get((1107005, 1271), {}).get('charged') is True)
            self.assertEqual(charged, owner is ally)
        self.assertEqual(x.b.state()['powers'][1], enemy_before['powers'][1])
        self.assertEqual(x.b.state()['cooldowns'], enemy_before['cooldowns'])

        x.advance(area['until'] - x.now + .1, extra=(ally,))
        x.flush(3, extra=(ally,))
        floating = x.b.call(lambda: airborne(x.b.e, x.b.e.state, x.b.e.scope, x.b.e.clock()))
        self.assertIsNotNone(floating)
        state = x.b.state()
        self.assertEqual(state['entry']['status']['player_control_layers']['knockup']['source_actor'], x.a.e.actor)
        self.assertEqual(state['hp'], enemy_before['hp'])
        key = f'{x.b.e.actor}:zhenwu.longzhu.external_defense'
        self.assertEqual(state['entry']['status']['career_effect_leases'][key]['modifiers'], {'external_defense_multiplier': .91})
        self.assertIsNone(ally.call(lambda: airborne(ally.e, ally.e.state, ally.e.scope, ally.e.clock())))

    def test_league_liyuan_protects_a_real_subteam_member_from_enemy_heguang(self):
        import family_league as league
        from native_player_combat_skills import HEGUANG

        x = self.x
        ally, week, wall, instance, _, _ = x.prepare_league()
        leader_team = x.a.c.team
        x.a.call(lambda: leader_team.registry.create(leader_team.lease))
        invite = x.a.call(lambda: leader_team.invite(ally.e.actor))
        ally.call(lambda: ally.c.team.answer(invite, True))
        x.b.x = x.a.x + 550
        wall[0] = week + league.FIRST_START
        x.advance(.05, extra=(ally,))
        x.flush(3, extra=(ally,))
        x.a.dispatch(request(18106001, 1270, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=(ally,))
        array = x.a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        before = ally.state()

        def strike(flow):
            x.b.call(lambda: x.b.c.world_mobs.rng.seed(42))
            x.b.dispatch(request(HEGUANG, flow, ally.e.actor, actor=x.b.e.actor, direction=180.))
            x.advance(.81, extra=(ally,))
            x.flush(4, extra=(ally,))
            job, = [job for job in x.service.transfers.jobs.values() if f':{flow}:' in job.request.key]
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            return job.ack.value['plan']['damage']

        self.assertEqual(strike(1272), 0)
        self.assertEqual(ally.state()['hp'], before['hp'])
        self.assertEqual(ally.state()['powers'][3], before['powers'][3])
        x.advance(array['until'] - x.now + 15, extra=(ally,))
        damage = strike(1273)
        self.assertGreater(damage, 0)
        self.assertEqual(ally.state()['hp'][0], before['hp'][0] - damage)
        ledger = ally.call(lambda: ally.store.state.social['league_hits'][str(instance)]['sources'])
        self.assertEqual(ledger[f'{x.b.e.actor:016x}'][0], damage)

    def test_live_liyuan_suppresses_ordinary_cast_and_permits_own_escape(self):
        x = self.x
        x.duel()
        self.liyuan()
        before = x.b.state()
        self.assertFalse(self.heguang(1272))
        self.assertFalse(self.roll(1271))
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['powers'][1], before['powers'][1])
        x.b.dispatch(request(18106001, 1273, 0, actor=x.b.e.actor, direction=180.))
        x.flush(2)
        self.assertIn('liyuan_area', x.b.state()['entry']['career_semantics']['0']['statuses'])
        ready = x.b.call(lambda: x.b.c.fashion_summons.cooldowns[(x.b.e.actor, 0)])
        x.advance(ready - x.now + .001)
        self.assertGreater(x.b.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']['until'], x.now)
        self.assertTrue(self.heguang(1274))
        self.assertTrue(self.roll(1275))

    def test_live_liyuan_blocks_movement_and_stop_sample_inside_only(self):
        x = self.x
        x.duel()
        self.liyuan()
        recipient = x.b
        movement_before = recipient.call(lambda: dict(vars(recipient.c.movement)))
        destination = (10480, 20000, 1500, 0)
        path = (struct.pack('>i', 2) + struct.pack('>iiiB', *destination)
                + struct.pack('>iiiB', 10600, 20000, 1500, 0)
                + struct.pack('>IBfIiB', 19, 0, 0., 450, 0, 0))
        stop = struct.pack('>iiiB', *destination)
        for opcode, body in ((4, path), (0xc, stop)):
            packets = recipient.dispatch(recipient.raw(opcode, body))
            self.assertTrue(packets)
            self.assertEqual(recipient.call(lambda: dict(vars(recipient.c.movement))), movement_before)
        recipient.call(lambda: setattr(recipient, 'x', 10401))
        x.advance(.05)
        recipient.dispatch(recipient.raw(4, path))
        self.assertEqual(recipient.call(lambda: recipient.c.movement.position), destination)

    def test_liyuan_finish_installs_one_real_knockup_on_opponent_in_area(self):
        from native_player_combat_wuji import airborne
        x = self.x
        x.duel()
        self.liyuan()
        b = x.b

        def floating():
            return b.call(lambda: airborne(b.e, b.e.state, b.e.scope, b.e.clock()))

        x.advance(3.95)
        self.assertIsNone(floating())
        before = b.state()
        x.advance(.16)
        x.flush(3)
        active = floating()
        self.assertIsNotNone(active)
        self.assertEqual(b.state()['hp'], before['hp'])
        self.assertEqual(b.state()['entry']['buffs'][str(b.e.actor)]['1004']['source'], x.a.e.actor)
        lease = b.state()['entry']['status']['career_effect_leases'][str(b.e.actor)+':zhenwu.longzhu.external_defense']
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .91})
        self.assertAlmostEqual(lease['until'], active['until'] + 4)
        x.flush(3)
        self.assertEqual(floating(), active)

    def test_liyuan_longzhu_refreshes_during_contact_and_no_finish_outside(self):
        from native_career_effects import modify_combatant
        from native_dungeon_damage import player_from_profile
        x = self.x
        x.duel()
        self.liyuan()
        b = x.b
        tag = str(b.e.actor)+':zhenwu.longzhu.external_defense'

        def defense():
            original = player_from_profile(b.e.profile, b.e.actor, position=(b.x, 20000, 3000, 0))
            return original.stats.external_defense, modify_combatant(b.e, original).stats.external_defense

        base, reduced = b.call(defense)
        self.assertGreater(base, 0)
        self.assertAlmostEqual(reduced, base * .91)
        first = b.state()['entry']['status']['career_effect_leases'][tag]['until']
        x.advance(1.15)
        x.flush(2)
        refreshed = b.state()['entry']['status']['career_effect_leases'][tag]['until']
        self.assertGreater(refreshed, first)
        b.call(lambda: setattr(b, 'x', 10401))
        x.advance(3.)
        x.flush(3)
        actual = b.state()['entry']
        self.assertNotIn('1004', actual['buffs'].get(str(b.e.actor), {}))
        self.assertEqual(actual['status']['career_effect_leases'][tag]['until'], refreshed)

    def test_crossing_into_expired_liyuan_before_delivery_does_not_apply_knockup(self):
        x = self.x
        x.duel()
        x.b.call(lambda: setattr(x.b, 'x', 10401))
        x.advance(.05)
        self.liyuan()
        x.advance(3.9)
        x.now += .15
        x.a.call(x.a.sample)
        for _ in range(3):
            x.a.pump()
        self.assertIn('liyuan_finished', x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.b.call(lambda: setattr(x.b, 'x', 10400))
        x.advance(.05)
        x.flush(3)
        self.assertNotIn('1004', x.b.state()['entry']['buffs'].get(str(x.b.e.actor), {}))
